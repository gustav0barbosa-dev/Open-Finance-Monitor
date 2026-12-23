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

## Ao publicar resultados

A nota de qualidade é um critério deste projeto, e não uma avaliação oficial. Em publicações
abertas, prefira números agregados a um ranking com nomes. Antes de publicar dados reais, confira
os termos de uso do portal do Open Finance Brasil.

Este documento descreve práticas do projeto e não é um parecer jurídico.
