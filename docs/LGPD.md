# Dados pessoais e uso responsável

## Que dados o projeto usa

O diretório descreve pessoas jurídicas: nome, CNPJ, endereço da sede, APIs e certificações.

## Conferência do arquivo completo (23/12/2026)

Arquivo da primeira coleta real: 104 instituições, 4.483.976 bytes. Um script percorreu **todos os
campos e todas as instituições**, inclusive os que a prata descarta (104 caminhos de campo distintos).

| Verificação | Resultado |
|---|---|
| E-mail em qualquer valor de texto | Nenhum |
| Telefone no formato brasileiro (com DDD ou +55) | Nenhum |
| CPF formatado (000.000.000-00) | Nenhum |
| 11 dígitos seguidos (possível CPF sem máscara) | 65 ocorrências, todas dentro de UUID (`ApiResourceId`, `ApiDiscoveryId`, `OrganisationId`, `AuthorisationServerId`, `CertificationId`): falso positivo |
| Nomes de campos de contato ou de pessoa (e-mail, telefone, contato, CPF, nascimento) | Nenhum. Os campos com "name" são nomes de empresas e de domínios |
| Nomes de instituição que não parecem empresa | 15 de 312 valores, todos conhecidos como empresa, confederação ou marca (por exemplo PicPay, Sicredi, Sicoob) |

**Conclusão:** não há dado pessoal no arquivo desta coleta. Os campos de endereço (`AddressLine1`,
`AddressLine2`, `Postcode`) são da sede de pessoas jurídicas e a prata os descarta. O CNPJ de uma
instituição não é dado pessoal.

**Limite da conferência:** ela vale para esta coleta. A detecção de nome de pessoa é por heurística,
e não por lista. Se a fonte passar a publicar campos novos, repita o script e siga a seção abaixo.

A LGPD protege dados de pessoas físicas, então dados só de empresas ficam em geral fora dela. Se
aparecer um contato pessoal, a lei passa a valer, mesmo que o dado seja público.

## Medidas adotadas

- **Minimização:** a prata só recebe as colunas listadas em `flatten.py`. Campo novo não passa sozinho.
- **Quarentena segura:** guarda o registro já filtrado, e não o JSON original.
- **Acesso:** o bronze contém o arquivo original e deve ficar em bucket privado.
- **Segredos:** ficam no `.env`, que não vai para o Git.

## Se surgir dado pessoal no bronze

1. Pausar a coleta e identificar o campo.
2. Remover o campo antes da gravação e regravar as partições afetadas.
3. Registrar o ocorrido em `DECISOES.md`.

## Termos de uso da fonte (lidos em 28/12/2026)

**Documento lido:** os "Termos e Condições de Uso" do Portal do Cidadão (`openfinancebrasil.org.br`),
propostos pela Associação Open Finance no Brasil. Eles valem para o portal e para o portal dos
desenvolvedores (cláusula 1.2). O site bloqueia acesso automático, então o texto foi copiado no
navegador. A data de revisão, que fica no topo da página (cláusula 4.2), não veio na cópia: confira se
ela mudou antes de cada publicação.

**Até onde eles valem para este projeto.** O arquivo coletado vem de outro endereço, o Diretório de
Participantes (`data.directory.openbankingbrasil.org.br/participants`). Esse endereço é um arquivo
JSON público, servido com `Cache-control: public`, sem `robots.txt` e sem aviso de licença, e o site
do Diretório exige login. Os termos do portal não citam o Diretório. O projeto os segue mesmo assim,
porque são o que mais se aproxima de uma regra da Associação sobre o próprio conteúdo.

**O que eles dizem e o que o projeto faz:**

| Cláusula | O que diz | Como o projeto cumpre |
|---|---|---|
| 6.2.1 | Proíbe violar a lei, violar sigilo e privacidade de terceiros e causar prejuízo à Associação, ao Open Finance ou a terceiros | Só dados de pessoas jurídicas (conferência acima). Duas requisições por dia ao Diretório, cerca de 4 MB cada (uma por workflow de coleta). As APIs públicas das instituições são consultadas uma vez por dia, com um pedido por vez em cada servidor e pausa de 1 segundo. Os termos de uso de cada instituição não foram analisados |
| 7.1 | Textos, marcas, logomarcas e demais elementos do site pertencem à Associação | O repositório e o painel não usam marca nem logomarca do Open Finance. O nome aparece só para identificar a fonte |
| 7.2.1 | Reproduzir conteúdo do site exige autorização por escrito, a não ser para uso exclusivamente pessoal | O arquivo original (bronze) e a prata ficam em bucket privado, para uso do projeto. O repositório não tem nenhum arquivo de dados (`git ls-files` sem `.json`, `.gz`, `.parquet` ou `.csv`) |
| 5.1 e 5.2 | A Associação não garante que as informações estejam completas, precisas ou sempre disponíveis | Por isso o projeto mede a qualidade do cadastro e trata dia sem coleta como lacuna, não como saída |
| | Não há cláusula sobre acesso automático, coleta periódica nem licença de dados | A coleta não fere nenhuma proibição escrita, mas também não tem autorização expressa |

**Conclusão.** Coletar o arquivo uma vez por dia e guardar o histórico em local privado é compatível
com os termos. Publicar números agregados, achados e o método também é, porque isso é análise feita
sobre o conteúdo, e não reprodução dele. O que **não** se publica sem autorização por escrito da
Associação (cláusula 7.2.1): o arquivo original, a prata, extrações de linhas do cadastro, a base
histórica como conjunto de dados, e marcas ou logomarcas do Open Finance.

## Ao publicar resultados

- Só números agregados e achados, sem ranking com nomes de instituições e sem extratos do cadastro.
  Nomes de famílias de API (como `payments-pix`) são do padrão técnico público e podem aparecer.
- A nota de qualidade é um critério deste projeto, e não uma avaliação oficial: diga isso sempre
  que ela aparecer.
- Cite a fonte (Diretório de Participantes do Open Finance Brasil) e a data da coleta.
- Imagens do painel só com dados fictícios ou sem nomes de instituições (item 5.1).
- Para publicar algo além disso, por exemplo a base histórica, peça autorização por escrito à
  Associação Open Finance no Brasil.

Este documento descreve práticas do projeto e não é um parecer jurídico.
