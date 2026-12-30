"""Testes do coletor. Nenhum acessa a rede: as respostas são simuladas com MockTransport."""

import asyncio
import csv
import hashlib
import json
import ssl

import httpx
import pytest

from ofmonitor import cobertura_apis as c

URL = "https://banco.exemplo/open-banking/admin/v2/metrics"


@pytest.fixture
def pausas(monkeypatch):
    """Troca a espera por um registro das pausas pedidas, para o teste não demorar."""
    pedidas = []

    async def sem_espera(segundos):
        pedidas.append(segundos)

    monkeypatch.setattr(c.asyncio, "sleep", sem_espera)
    return pedidas


def pagina(ids, total=None, paginas=1, seguinte=None):
    corpo = {"data": [{"id": i} for i in ids]}
    if total is not None:
        corpo["meta"] = {"totalRecords": total, "totalPages": paginas}
    if seguinte:
        corpo["links"] = {"next": seguinte}
    return corpo


def coletar(tratador, url=URL, max_paginas=100, pausa=1.0):
    async def rodar():
        async with httpx.AsyncClient(transport=httpx.MockTransport(tratador)) as cliente:
            return await c.consultar_com_paginas(
                cliente, url, 5, pausa, asyncio.Semaphore(1), max_paginas
            )

    return asyncio.run(rodar())


def servidor(marca="Marca", familia="admin", urls=(URL,), **extra):
    api = {
        "ApiFamilyType": familia,
        "ApiVersion": "2.0.0",
        "ApiDiscoveryEndpoints": [{"ApiEndpoint": u} for u in urls],
    }
    return {
        "AuthorisationServerId": marca,
        "CustomerFriendlyName": marca,
        "ApiResources": [api],
        **extra,
    }


def organizacao(*servidores, nome="Banco", status="Active"):
    return {
        "OrganisationId": nome,
        "OrganisationName": nome,
        "RegistrationNumber": "00",
        "Status": status,
        "AuthorisationServers": list(servidores),
    }


# ---------------------------------------------------------------- diretório


def test_extrair_alvos_ignora_inativos_urls_com_id_e_repetidos():
    diretorio = [
        organizacao(servidor(urls=(URL, URL, "https://x/{id}", ""))),
        organizacao(servidor("inativo", Status="Inactive"), nome="B"),
        organizacao(servidor(), nome="C", status="Withdrawn"),
    ]
    alvos = c.extrair_alvos(diretorio, dados_abertos=False)
    assert [(a.organizacao, a.url) for a in alvos] == [("Banco", URL)]


def test_extrair_alvos_inclui_dados_abertos_so_quando_pedido():
    diretorio = [
        organizacao(
            *(servidor(f, f) for f in ("admin", "opendata-loans", "channels_branches", "accounts"))
        )
    ]
    familias = lambda abertos: [a.familia for a in c.extrair_alvos(diretorio, abertos)]  # noqa: E731
    assert familias(False) == ["admin"]
    assert familias(True) == ["admin", "opendata-loans", "channels_branches"]


# ---------------------------------------------------------------- leitura das respostas


@pytest.mark.parametrize(
    "corpo, esperado",
    [
        ({"data": [1, 2]}, 2),
        ({"data": []}, 0),
        ({"data": {"status": [1, 2, 3]}}, 3),
        ({"data": {"nome": "x"}}, 1),
        ({"data": {}}, 0),
        ({"data": "texto"}, None),
        ({"erro": 1}, None),
        ([], None),
    ],
)
def test_contar_registros(corpo, esperado):
    assert c.contar_registros(corpo) == esperado


def test_identidade_ignora_hora_do_pedido_e_dia_corrente():
    def item(hora, hoje, ontem):
        return {
            "endpoint": "/a",
            "requestTime": hora,
            "invocations": {"currentDay": hoje, "previousDays": [ontem]},
        }

    assert c.identidade(item("10h", 1, 5)) == c.identidade(item("11h", 2, 5))
    assert c.identidade(item("10h", 1, 5)) != c.identidade(item("10h", 1, 6))


@pytest.mark.parametrize(
    "status, esperado",
    [
        (301, "redirecionamento"),
        (400, "outro_http"),
        (401, "acesso_negado"),
        (403, "acesso_negado"),
        (404, "nao_encontrado"),
        (429, "limite_de_requisicoes"),
        (503, "erro_servidor"),
    ],
)
def test_erro_http_e_classificado_e_nao_e_repetido(pausas, status, esperado):
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido)
        return httpx.Response(status, json={})

    r = coletar(tratador)
    assert (r.resultado, r.http_status, r.corpo) == (esperado, status, None)
    assert len(pedidos) == 1


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("<html>", "nao_e_json"),
        ('{"a": 1}', "json_inesperado"),
        ('{"data": []}', "ok_vazio"),
        ('{"data": [1]}', "ok"),
    ],
)
def test_resposta_200_e_classificada_pelo_conteudo(pausas, texto, esperado):
    assert coletar(lambda _: httpx.Response(200, text=texto)).resultado == esperado


def test_url_sem_https_nao_e_consultada(pausas):
    def tratador(_):
        raise AssertionError("não deveria consultar")

    assert coletar(tratador, url="http://banco.exemplo/x").resultado == "url_invalida"


def test_resposta_grande_demais_e_interrompida(pausas, monkeypatch):
    monkeypatch.setattr(c, "MAX_BYTES", 10)
    r = coletar(lambda _: httpx.Response(200, text="x" * 11))
    assert (r.resultado, r.corpo) == ("resposta_grande_demais", None)


# ---------------------------------------------------------------- falhas de rede


@pytest.mark.parametrize(
    "erro, esperado, tentativas",
    [
        (httpx.ConnectError("sem rota"), "erro_conexao", 2),
        (httpx.ReadTimeout("lento"), "tempo_esgotado", 2),
        (ssl.SSLError("certificado"), "erro_tls", 1),
    ],
)
def test_falha_de_rede_tenta_no_maximo_mais_uma_vez(pausas, erro, esperado, tentativas):
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido)
        raise erro

    assert coletar(tratador).resultado == esperado
    assert len(pedidos) == tentativas


def test_erro_tls_e_reconhecido_pela_causa():
    erro = httpx.ConnectError("")
    erro.__cause__ = ssl.SSLError("certificado inválido")
    assert c.erro_de_tls(erro)
    assert "certificado inválido" in c.descrever_erro(erro)
    assert not c.erro_de_tls(httpx.ConnectError("sem rota"))


def test_verificacao_tls_fica_sempre_ligada():
    contexto = c.contexto_tls("sistema")
    assert contexto.verify_mode == ssl.CERT_REQUIRED
    assert contexto.check_hostname
    assert c.contexto_tls("certifi") is True


# ---------------------------------------------------------------- paginação


def test_paginas_usam_a_url_publica_e_nao_o_links_next(pausas):
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido.url)
        n = int(pedido.url.params.get("page", 1))
        return httpx.Response(
            200,
            json=pagina(
                [n], total=3, paginas=3, seguinte="https://mtls.interno/metrics?page=2&page-size=50"
            ),
        )

    r = coletar(tratador)
    assert {u.host for u in pedidos} == {"banco.exemplo"}
    assert [u.params.get("page") for u in pedidos] == [None, "2", "3"]
    assert pedidos[1].params["page-size"] == "50"
    assert (r.registros, r.paginas, r.completo, len(r.corpos_extras)) == (3, 3, True, 2)
    assert pausas == [1.0, 1.0]  # uma pausa antes de cada página extra


def test_limite_de_uma_pagina_nao_gera_pedidos_extras(pausas):
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido)
        return httpx.Response(200, json=pagina([1], total=9, paginas=9))

    r = coletar(tratador, max_paginas=1)
    assert (len(pedidos), r.completo) == (1, False)


def test_nao_pede_pagina_2_quando_a_primeira_ja_trouxe_tudo(pausas):
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido)
        return httpx.Response(200, json=pagina([1, 2], total=2, paginas=2))

    assert coletar(tratador).completo is True
    assert len(pedidos) == 1


def test_pagina_repetida_leva_ao_pedido_em_pagina_unica(pausas):
    pedidos = []

    def tratador(pedido):
        p = dict(pedido.url.params)
        pedidos.append(p)
        ids = [1, 2, 3, 4] if p.get("page-size") == "4" else [1, 2]
        return httpx.Response(200, json=pagina(ids, total=4, paginas=2))

    r = coletar(tratador)
    assert pedidos[-1] == {"page": "1", "page-size": "4"}
    assert (len(pedidos), r.registros, r.completo) == (3, 4, True)


def test_coleta_fica_incompleta_quando_a_pagina_unica_nao_resolve(pausas):
    # Caso real, visto em três fontes na coleta 2026-12-30T133829Z
    pedidos = []

    def tratador(pedido):
        pedidos.append(pedido)
        return httpx.Response(200, json=pagina([1, 2], total=4, paginas=9))

    r = coletar(tratador)
    assert len(pedidos) == 3  # para na página 2, repetida, e tenta a página única uma vez
    assert (r.resultado, r.registros, r.registros_declarados, r.completo) == ("ok", 2, 4, False)
    assert r.corpos_extras == []


def test_erro_no_meio_da_paginacao_preserva_o_que_ja_foi_lido(pausas):
    def tratador(pedido):
        if "page" in pedido.url.params:
            return httpx.Response(500)
        return httpx.Response(200, json=pagina([1], total=2, paginas=2))

    r = coletar(tratador)
    assert (r.resultado, r.registros, r.completo) == ("ok", 1, False)
    assert r.detalhe == "parou na página 2: erro_servidor"


# ---------------------------------------------------------------- carga sobre as APIs


def test_um_pedido_por_vez_em_cada_host():
    ativos, maximo = {}, {}

    async def tratador(pedido):
        host = pedido.url.host
        ativos[host] = ativos.get(host, 0) + 1
        maximo[host] = max(maximo.get(host, 0), ativos[host])
        await asyncio.sleep(0.01)
        ativos[host] -= 1
        return httpx.Response(200, json={"data": [1]})

    urls = [f"https://{h}.exemplo/{i}" for h in "ab" for i in range(4)]

    async def rodar():
        async with httpx.AsyncClient(transport=httpx.MockTransport(tratador)) as cliente:
            return await c.consultar_todas(cliente, urls, 10, 0, 5, dict.fromkeys(urls, 1))

    assert set(asyncio.run(rodar())) == set(urls)
    assert maximo == {"a.exemplo": 1, "b.exemplo": 1}


def test_pausa_entre_urls_do_mesmo_host(pausas):
    urls = [f"https://a.exemplo/{i}" for i in range(3)]

    async def rodar():
        transporte = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": [1]}))
        async with httpx.AsyncClient(transport=transporte) as cliente:
            await c.consultar_todas(cliente, urls, 10, 1.5, 5, dict.fromkeys(urls, 1))

    asyncio.run(rodar())
    assert pausas == [1.5, 1.5]


def test_pausa_padrao_e_de_um_segundo():
    assert c.ler_argumentos([]).pausa == 1.0


# ---------------------------------------------------------------- execução completa


def test_executar_grava_a_coleta(tmp_path):
    negada = "https://negado.exemplo/metrics"
    diretorio = [
        organizacao(servidor("M1"), servidor("M2"), nome="Órgão A"),  # duas marcas, mesma URL
        organizacao(servidor("M3", urls=(negada,)), nome="B"),
    ]
    arquivo = tmp_path / "diretorio.json"
    arquivo.write_text(json.dumps(diretorio), encoding="utf-8")
    pedidos = []

    def tratador(pedido):
        pedidos.append(str(pedido.url))
        if pedido.url.host == "negado.exemplo":
            return httpx.Response(403)
        return httpx.Response(200, json=pagina([1], total=1))

    args = c.ler_argumentos(
        ["--diretorio", str(arquivo), "--saida", str(tmp_path / "saida"), "--pausa", "0"]
    )
    pasta = asyncio.run(c.executar(args, httpx.MockTransport(tratador)))

    assert sorted(pedidos) == sorted([URL, negada])  # URL compartilhada é pedida uma vez só
    nome = hashlib.sha256(URL.encode()).hexdigest()[:16] + ".json"
    assert [p.name for p in pasta.glob("bruto/*/*.json")] == [nome]
    bruto = json.loads((pasta / "bruto" / "admin" / nome).read_text(encoding="utf-8"))
    assert set(bruto) == {"url", "consultado_em", "corpo", "paginas_extras"}
    assert bruto["url"] == URL

    with (pasta / "resultados.csv").open(encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert [(x["organizacao"], x["marca"], x["resultado"]) for x in linhas] == [
        ("Órgão A", "M1", "ok"),
        ("Órgão A", "M2", "ok"),
        ("B", "M3", "acesso_negado"),
    ]
    assert linhas[0]["arquivo_bruto"] == f"bruto/admin/{nome}"
    assert linhas[2]["arquivo_bruto"] == ""

    admin = json.loads((pasta / "resumo.json").read_text(encoding="utf-8"))["familias"]["admin"]
    assert (admin["instituicoes_que_declaram"], admin["instituicoes_com_dados"]) == (2, 1)
    assert (admin["cobertura_pct"], admin["urls_unicas"]) == (50.0, 2)
