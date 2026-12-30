#!/usr/bin/env python3
"""Mede quantas instituições do Open Finance Brasil expõem APIs públicas que respondem.

Lê o diretório público de participantes, extrai as URLs de métricas, status e
outages (e, se pedido, as de dados abertos), consulta cada URL e salva:

  <saida>/<data-hora UTC>/
    diretorio.json    cópia do diretório usado
    resultados.csv    uma linha por instituição + servidor + família + URL
    resumo.json       cobertura por família
    bruto/<família>/  resposta original de cada API que devolveu JSON

Uso:
  pip install -e .
  python -m ofmonitor.cobertura_apis --limite 20        # teste rápido
  python -m ofmonitor.cobertura_apis                    # métricas, status e outages
  python -m ofmonitor.cobertura_apis --dados-abertos    # inclui produtos e canais

Métricas, status e outages são lidos até a última página. Produtos e canais leem
só a primeira, a menos que se use --paginas-dados-abertos N: são milhares de páginas.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import ssl
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import httpx

try:
    import truststore
except ImportError:
    truststore = None

URL_DIRETORIO = "https://data.directory.openbankingbrasil.org.br/participants"
FAMILIAS_OPERACIONAIS = ("admin", "discovery_status", "discovery_outages")
PREFIXOS_DADOS_ABERTOS = ("opendata-", "channels_")
MAX_PAGINAS = 100  # trava de segurança para as famílias operacionais
MAX_PAGE_SIZE = 1000
MAX_BYTES = 20 * 1024 * 1024
COM_RESPOSTA_VALIDA = {"ok", "ok_vazio"}


@dataclass(frozen=True)
class Alvo:
    organizacao_id: str
    organizacao: str
    cnpj: str
    servidor_id: str
    marca: str
    familia: str
    versao: str
    url: str


@dataclass
class Resposta:
    resultado: str
    http_status: int | None = None
    tempo_ms: int | None = None
    bytes: int = 0
    registros: int | None = None
    detalhe: str = ""
    consultado_em: str = ""
    paginas: int = 0
    registros_declarados: int | None = None
    completo: bool | None = None  # None = a API não informa o total
    corpo: object = None
    corpos_extras: list = field(default_factory=list)  # páginas 2 em diante


def agora() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- diretório


def extrair_alvos(diretorio: list[dict], dados_abertos: bool) -> list[Alvo]:
    """Percorre instituição > servidor > API > endpoint e devolve as URLs públicas."""
    alvos: dict[Alvo, None] = {}  # dict preserva a ordem e remove repetidos
    for org in diretorio:
        if org.get("Status") != "Active":
            continue
        for servidor in org.get("AuthorisationServers") or []:
            if servidor.get("Status", "Active") != "Active":
                continue
            for api in servidor.get("ApiResources") or []:
                familia = api.get("ApiFamilyType") or ""
                interessa = familia in FAMILIAS_OPERACIONAIS or (
                    dados_abertos and familia.startswith(PREFIXOS_DADOS_ABERTOS)
                )
                if not interessa or api.get("Status", "Active") != "Active":
                    continue
                for endpoint in api.get("ApiDiscoveryEndpoints") or []:
                    url = (endpoint.get("ApiEndpoint") or "").strip()
                    if not url or "{" in url:  # precisa de um id: não é consultável
                        continue
                    alvos[
                        Alvo(
                            organizacao_id=org.get("OrganisationId") or "",
                            organizacao=org.get("OrganisationName") or "",
                            cnpj=org.get("RegistrationNumber") or "",
                            servidor_id=servidor.get("AuthorisationServerId") or "",
                            marca=servidor.get("CustomerFriendlyName") or "",
                            familia=familia,
                            versao=api.get("ApiVersion") or "",
                            url=url,
                        )
                    ] = None
    return list(alvos)


# ---------------------------------------------------------------- consulta


def contar_registros(corpo: object) -> int | None:
    """Conta itens em `data`. None = o JSON não tem o formato esperado.

    Aceita `data` como lista, `data` como objeto com uma lista dentro
    (ex.: data.status) e `data` como objeto único.
    """
    if not isinstance(corpo, dict) or "data" not in corpo:
        return None
    dados = corpo["data"]
    if isinstance(dados, list):
        return len(dados)
    if isinstance(dados, dict):
        listas = [v for v in dados.values() if isinstance(v, list)]
        if listas:
            return sum(len(v) for v in listas)
        return 1 if dados else 0
    return None


def inteiro(valor: object) -> int | None:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def ler_meta(corpo: object) -> tuple[int | None, int | None]:
    """(totalRecords, totalPages) declarados, quando existem."""
    meta = corpo.get("meta") if isinstance(corpo, dict) else None
    if not isinstance(meta, dict):
        return None, None
    return inteiro(meta.get("totalRecords")), inteiro(meta.get("totalPages"))


def identidade(item: object) -> str:
    """Texto que identifica um registro, para achar repetições entre páginas.

    Em métricas, requestTime e o dia atual mudam a cada pedido; por isso só entram
    o endpoint e os dias já fechados.
    """
    if isinstance(item, dict) and "endpoint" in item:
        fechados = {
            k: v.get("previousDays")
            for k, v in item.items()
            if isinstance(v, dict) and "previousDays" in v
        }
        if fechados:
            item = {"endpoint": item["endpoint"], **fechados}
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def itens_de(corpo: object) -> list:
    """Registros de uma página, com `data` em lista ou em objeto que contém listas."""
    dados = corpo.get("data") if isinstance(corpo, dict) else None
    if isinstance(dados, dict):
        return [i for v in dados.values() if isinstance(v, list) for i in v]
    return dados if isinstance(dados, list) else []


def url_da_pagina(url: str, numero: int, corpo: dict, tamanho: int | None = None) -> str:
    """Monta a página N sobre a URL do diretório.

    `links.next` não é seguido: em vários bancos ele aponta para um host mTLS ou
    interno, que não responde ao público. Dele só se aproveitam os parâmetros.
    """
    links = corpo.get("links")
    seguinte = links.get("next") if isinstance(links, dict) else None
    p = urlsplit(url)
    consulta = {"page-size": ["25"]} | parse_qs(p.query)
    if isinstance(seguinte, str):
        consulta |= parse_qs(urlsplit(seguinte).query)
    consulta["page"] = [str(numero)]
    if tamanho:
        consulta["page-size"] = [str(tamanho)]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(consulta, doseq=True), ""))


def classificar_http(status: int) -> str:
    if status in (401, 403):
        return "acesso_negado"
    if status == 404:
        return "nao_encontrado"
    if status == 429:
        return "limite_de_requisicoes"
    if 300 <= status < 400:
        return "redirecionamento"
    if status >= 500:
        return "erro_servidor"
    return "outro_http"


def erro_de_tls(erro: BaseException | None) -> bool:
    while erro is not None:
        if isinstance(erro, ssl.SSLError):
            return True
        erro = erro.__cause__ or erro.__context__
    return False


def contexto_tls(certificados: str) -> ssl.SSLContext | bool:
    """Escolhe a lista de autoridades confiáveis. A verificação fica sempre ligada.

    "sistema" usa as do Windows/macOS/Linux; "certifi" usa a lista do httpx.
    """
    if certificados == "certifi":
        return True
    if truststore is None:
        raise ValueError(
            "instale o truststore (pip install truststore) ou use --certificados certifi"
        )
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def descrever_erro(erro: BaseException) -> str:
    """Mensagem do erro; se vier vazia, usa a da causa original."""
    nome, atual = type(erro).__name__, erro
    while atual is not None:
        if str(atual):
            return f"{nome}: {atual}"[:300]
        atual = atual.__cause__ or atual.__context__
        if atual is not None:
            nome += f" < {type(atual).__name__}"
    return nome[:300]


async def consultar(cliente: httpx.AsyncClient, url: str, prazo: float) -> Resposta:
    """Uma consulta GET. Nunca lança erro de rede: devolve a classificação dele."""
    partes = urlsplit(url)
    if partes.scheme != "https" or not partes.hostname:
        return Resposta("url_invalida", detalhe="esperado https://", consultado_em=agora())

    r = Resposta("outro_erro", consultado_em=agora())
    inicio = time.perf_counter()
    try:
        async with asyncio.timeout(prazo):
            async with cliente.stream("GET", url) as http:
                r.http_status = http.status_code
                conteudo = bytearray()
                async for pedaco in http.aiter_bytes():
                    conteudo += pedaco
                    if len(conteudo) > MAX_BYTES:
                        r.resultado, r.detalhe = "resposta_grande_demais", f"> {MAX_BYTES} bytes"
                        return r
        r.tempo_ms = round((time.perf_counter() - inicio) * 1000)
        r.bytes = len(conteudo)
        if r.http_status != 200:
            r.resultado = classificar_http(r.http_status)
            return r
        try:
            r.corpo = json.loads(conteudo)
        except (ValueError, RecursionError):
            r.resultado = "nao_e_json"
            return r
        r.registros = contar_registros(r.corpo)
        if r.registros is None:
            r.resultado = "json_inesperado"
        else:
            r.resultado = "ok" if r.registros else "ok_vazio"
    except (TimeoutError, httpx.TimeoutException):
        r.resultado, r.detalhe = "tempo_esgotado", f"limite de {prazo:g}s"
    except (httpx.HTTPError, httpx.InvalidURL, ssl.SSLError) as erro:
        r.resultado = "erro_tls" if erro_de_tls(erro) else "erro_conexao"
        r.detalhe = descrever_erro(erro)
    return r


async def consultar_com_paginas(
    cliente: httpx.AsyncClient,
    url: str,
    prazo: float,
    pausa: float,
    vagas: asyncio.Semaphore,
    max_paginas: int,
) -> Resposta:
    """Consulta a URL e, se houver, as páginas seguintes (até max_paginas)."""

    async def pedir(endereco: str) -> Resposta:
        async with vagas:
            r = await consultar(cliente, endereco, prazo)
        if r.resultado in ("erro_conexao", "tempo_esgotado"):
            await asyncio.sleep(max(pausa, 1))  # uma nova tentativa, só p/ falha de rede
            async with vagas:
                r = await consultar(cliente, endereco, prazo)
        return r

    resposta = await pedir(url)
    if resposta.resultado not in COM_RESPOSTA_VALIDA:
        return resposta
    resposta.paginas = 1
    total, total_paginas = ler_meta(resposta.corpo)
    if total is None:
        return resposta
    resposta.registros_declarados = total

    vistos = {identidade(i) for i in itens_de(resposta.corpo)}

    def juntar(pagina: Resposta) -> int:
        """Guarda a página e devolve quantos registros dela são novos."""
        chaves = [identidade(i) for i in itens_de(pagina.corpo)]
        novos = sum(c not in vistos for c in chaves)
        vistos.update(chaves)
        if novos:
            resposta.corpos_extras.append(pagina.corpo)
            resposta.paginas += 1
            resposta.registros += novos
            resposta.bytes += pagina.bytes
        return novos

    for numero in range(2, min(total_paginas or 1, max_paginas) + 1):
        if resposta.registros >= total:
            break  # há APIs que devolvem tudo na página 1 e declaram 2 páginas
        await asyncio.sleep(pausa)
        pagina = await pedir(url_da_pagina(url, numero, resposta.corpo))
        if pagina.resultado != "ok":
            resposta.detalhe = f"parou na página {numero}: {pagina.resultado}"
            break
        if not juntar(pagina):
            resposta.detalhe = f"parou na página {numero}: repetida"
            break

    # Há APIs que sorteiam a ordem a cada pedido: as páginas se repetem e faltam
    # registros. Um único pedido com tudo numa página só resolve esses casos.
    if max_paginas > 1 and 0 < resposta.registros < total <= MAX_PAGE_SIZE:
        await asyncio.sleep(pausa)
        tudo = await pedir(url_da_pagina(url, 1, resposta.corpo, tamanho=total))
        if tudo.resultado == "ok" and (novos := juntar(tudo)):
            resposta.detalhe = f"{novos} registros vieram do pedido em página única"
    resposta.completo = resposta.registros >= total
    return resposta


async def consultar_todas(
    cliente: httpx.AsyncClient,
    urls: list[str],
    simultaneas: int,
    pausa: float,
    prazo: float,
    max_paginas: dict[str, int],
) -> dict[str, Resposta]:
    """Consulta todas as URLs: um pedido por vez em cada host, com pausa entre eles."""
    por_host: dict[str, list[str]] = defaultdict(list)
    for url in urls:
        por_host[urlsplit(url).netloc.lower()].append(url)

    vagas = asyncio.Semaphore(simultaneas)
    respostas: dict[str, Resposta] = {}

    async def percorrer_host(lista: list[str]) -> None:
        for i, url in enumerate(lista):
            if i:
                await asyncio.sleep(pausa)
            respostas[url] = await consultar_com_paginas(
                cliente, url, prazo, pausa, vagas, max_paginas[url]
            )
            if len(respostas) % 25 == 0 or len(respostas) == len(urls):
                print(f"  {len(respostas)}/{len(urls)} URLs", file=sys.stderr)

    await asyncio.gather(*(percorrer_host(lista) for lista in por_host.values()))
    return respostas


# ---------------------------------------------------------------- saída


def resumir(diretorio: list[dict], alvos: list[Alvo], respostas: dict[str, Resposta]) -> dict:
    ativas = sum(org.get("Status") == "Active" for org in diretorio)
    familias = {}
    for familia in sorted({a.familia for a in alvos}):
        grupo = [a for a in alvos if a.familia == familia]
        urls = {a.url for a in grupo}
        declaram = {a.organizacao_id for a in grupo}
        validas = {
            a.organizacao_id for a in grupo if respostas[a.url].resultado in COM_RESPOSTA_VALIDA
        }
        com_dados = {a.organizacao_id for a in grupo if respostas[a.url].resultado == "ok"}
        lidas = [respostas[u] for u in urls if respostas[u].resultado in COM_RESPOSTA_VALIDA]
        familias[familia] = {
            "instituicoes_que_declaram": len(declaram),
            "instituicoes_com_resposta_valida": len(validas),
            "instituicoes_com_dados": len(com_dados),
            "cobertura_pct": round(100 * len(validas) / len(declaram), 1),
            "urls_unicas": len(urls),
            "registros_lidos": sum(r.registros for r in lidas),
            "urls_incompletas": sum(r.completo is False for r in lidas),
            "resultados_por_url": dict(Counter(respostas[u].resultado for u in urls).most_common()),
        }
    return {"instituicoes_ativas_no_diretorio": ativas, "familias": familias}


def salvar(pasta: Path, alvos: list[Alvo], respostas: dict[str, Resposta], resumo: dict) -> None:
    arquivos: dict[str, str] = {}
    familia_da_url = {a.url: a.familia for a in alvos}
    for url, r in respostas.items():
        if r.corpo is None:
            continue
        nome = hashlib.sha256(url.encode()).hexdigest()[:16] + ".json"
        destino = pasta / "bruto" / familia_da_url[url] / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        envelope = {
            "url": url,
            "consultado_em": r.consultado_em,
            "corpo": r.corpo,
            "paginas_extras": r.corpos_extras,
        }
        destino.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
        arquivos[url] = destino.relative_to(pasta).as_posix()

    campos_alvo = list(Alvo.__dataclass_fields__)
    campos_resposta = [c for c in Resposta.__dataclass_fields__ if not c.startswith("corpo")]
    # utf-8-sig: o Excel abre os acentos corretamente
    with (pasta / "resultados.csv").open("w", newline="", encoding="utf-8-sig") as f:
        saida = csv.DictWriter(f, [*campos_alvo, *campos_resposta, "arquivo_bruto"])
        saida.writeheader()
        for alvo in alvos:
            r = respostas[alvo.url]
            linha = asdict(alvo) | {c: getattr(r, c) for c in campos_resposta}
            saida.writerow(linha | {"arquivo_bruto": arquivos.get(alvo.url, "")})

    (pasta / "resumo.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def imprimir(resumo: dict) -> None:
    print(f"\nInstituições ativas no diretório: {resumo['instituicoes_ativas_no_diretorio']}\n")
    print(
        f"{'Família':<44}{'Declaram':>9}{'Válidas':>9}{'C/ dados':>10}"
        f"{'Cobertura':>11}{'Registros':>11}{'Incompl.':>10}"
    )
    for familia, d in resumo["familias"].items():
        print(
            f"{familia:<44}{d['instituicoes_que_declaram']:>9}"
            f"{d['instituicoes_com_resposta_valida']:>9}{d['instituicoes_com_dados']:>10}"
            f"{d['cobertura_pct']:>10}%{d['registros_lidos']:>11}{d['urls_incompletas']:>10}"
        )
        print("    " + ", ".join(f"{k}: {v}" for k, v in d["resultados_por_url"].items()))


# ---------------------------------------------------------------- execução


async def executar(
    args: argparse.Namespace, transporte: httpx.AsyncBaseTransport | None = None
) -> Path:
    cabecalhos = {
        "User-Agent": f"open-finance-monitor/0.1 ({args.contato or 'estudo de cobertura'})",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(
        headers=cabecalhos,
        timeout=args.prazo,
        follow_redirects=False,
        transport=transporte,
        verify=contexto_tls(args.certificados),
    ) as cliente:
        if args.diretorio:
            diretorio = json.loads(Path(args.diretorio).read_text(encoding="utf-8"))
        else:
            print("Baixando o diretório...", file=sys.stderr)
            http = await cliente.get(URL_DIRETORIO, timeout=120)
            http.raise_for_status()
            diretorio = http.json()
        if not isinstance(diretorio, list) or not diretorio:
            raise ValueError("o diretório veio vazio ou em formato inesperado")

        alvos = extrair_alvos(diretorio, args.dados_abertos)
        urls = list(dict.fromkeys(a.url for a in alvos))
        if args.limite:
            urls = urls[: args.limite]
            escolhidas = set(urls)
            alvos = [a for a in alvos if a.url in escolhidas]
        if not urls:
            raise ValueError("nenhuma URL encontrada para as famílias escolhidas")

        print(f"Consultando {len(urls)} URLs únicas...", file=sys.stderr)
        max_paginas = {
            a.url: MAX_PAGINAS if a.familia in FAMILIAS_OPERACIONAIS else args.paginas_dados_abertos
            for a in alvos
        }
        respostas = await consultar_todas(
            cliente, urls, args.simultaneas, args.pausa, args.prazo, max_paginas
        )

    pasta = Path(args.saida) / datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    pasta.mkdir(parents=True)
    (pasta / "diretorio.json").write_text(
        json.dumps(diretorio, ensure_ascii=False), encoding="utf-8"
    )
    resumo = resumir(diretorio, alvos, respostas)
    resumo["certificados"] = args.certificados
    resumo["amostra_limitada_a_urls"] = args.limite or None
    salvar(pasta, alvos, respostas, resumo)
    imprimir(resumo)
    if args.limite:
        print("\nAtenção: amostra limitada; os números não representam o ecossistema.")
    print(f"\nArquivos em: {pasta}")
    return pasta


def ler_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Cobertura das APIs públicas do Open Finance Brasil")
    p.add_argument("--dados-abertos", action="store_true", help="inclui APIs de produtos e canais")
    p.add_argument(
        "--paginas-dados-abertos",
        type=int,
        default=1,
        metavar="N",
        help="máximo de páginas por API de produtos e canais (padrão: 1)",
    )
    p.add_argument("--limite", type=int, default=0, help="consulta só as N primeiras URLs")
    p.add_argument("--diretorio", help="usa um diretorio.json já salvo em vez de baixar")
    p.add_argument("--saida", default="saida", help="pasta de saída (padrão: saida)")
    p.add_argument("--simultaneas", type=int, default=10, help="pedidos ao mesmo tempo, no total")
    p.add_argument("--pausa", type=float, default=1.0, help="segundos entre pedidos ao mesmo host")
    p.add_argument("--prazo", type=float, default=20.0, help="segundos até desistir de uma URL")
    p.add_argument(
        "--certificados",
        choices=("sistema", "certifi"),
        default="sistema",
        help="lista de autoridades TLS confiáveis (padrão: a do sistema)",
    )
    p.add_argument("--contato", default="", help="e-mail ou site enviado no User-Agent")
    args = p.parse_args(argv)
    if args.paginas_dados_abertos < 1:
        p.error("use paginas-dados-abertos >= 1")
    if args.limite < 0 or args.simultaneas < 1 or args.pausa < 0 or args.prazo <= 0:
        p.error("use limite >= 0, simultaneas >= 1, pausa >= 0 e prazo > 0")
    return args


def main() -> int:
    try:
        asyncio.run(executar(ler_argumentos()))
    except (httpx.HTTPError, OSError, ValueError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompido; nada foi salvo.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
