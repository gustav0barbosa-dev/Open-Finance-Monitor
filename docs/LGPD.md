# Dados pessoais e uso responsável

## Que dados o projeto usa

O diretório descreve pessoas jurídicas: nome, CNPJ, endereço da sede, APIs e certificações. Nos dois
trechos do arquivo inspecionados em 22/12/2026 (cerca de 5% do total) não havia nome, e-mail ou
telefone de pessoas. **A conferência do arquivo completo ainda precisa ser feita na primeira coleta.**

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
