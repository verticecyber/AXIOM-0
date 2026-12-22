---
title: Refinamento do site e leitura FUBU
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-005_REFINO_FUBU.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-005-refino-fubu/index.html
---

# Refinamento do site e leitura FUBU

Rodada: READY_FOR_REAUDIT. Base `d5d296763a806491dea44f1c136dffd40a845be4`. O registro histórico de fases segue conforme os pareceres independentes.

## Correções

- O HTML de contratos continha as quatro cláusulas, mas o Markdown cortava `x > 0 AND x < 0` e eliminava POST, INV e TEST. O pacote normativo reproduzia o corte. O conversor agora protege o texto já decodificado até terminar os passes sobre HTML. Também preserva código inline, gera o separador das tabelas e conserva os links do manual de estudo.

- A home regenera seu espelho antes de o MkDocs consumir a visão geral, evitando divergência entre o primeiro build e o segundo.

- O Modo Agente usa o cabeçalho, a tipografia e a paleta do manual. Há uma única linha de status, e a lista de endpoints substitui a barra redundante.

- A barra de leitura da home fica alinhada ao cabeçalho, após a marca, com rótulos em inglês e indicação nas rotas em português.

- O capítulo Agents abre com um caso aceito, um caso rejeitado e o Quickstart com MCP. A busca local reflete o texto atualizado.

## Validação própria

- WSL, Python 3.14.4 e Node v22.20.0. 33 testes passaram nas suítes F36 e F37 mais a igualdade do builder da F26. A regressão exige as quatro cláusulas completas, comparadores preservados, separadores nas tabelas e o mesmo capítulo dentro do pacote normativo.

- No navegador integrado, a margem inicial do cabeçalho e da barra da home mediram 57 CSS px no viewport observado de 1.265 CSS px. Na prévia gerada, a cópia retornou “Copiado.”, o índice de exemplos abriu e os três atalhos do capítulo Agents apareceram. O teste Node verificou o texto passado à operação de cópia.

- Exercício em cápsula temporária com PRE de 7 a 100 e corpo `SUB [x, 7]`. O verificador retornou PROVED e a execução com 12 devolveu 5. Uma variante exigindo `OUT == x - 8` saiu com código 1. O delta apontou POST[0], com testemunha `x = 10` e `OUT = 3`.
