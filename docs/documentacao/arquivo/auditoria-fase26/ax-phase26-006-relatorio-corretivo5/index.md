---
title: Relatório corretivo 5 — Fase 26 (bloqueadores BF26-R3-01/R4-01/R4-02)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-006_RELATORIO_CORRETIVO5.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-006-relatorio-corretivo5/index.html
---

# Relatório corretivo 5 — Fase 26 (bloqueadores BF26-R3-01/R4-01/R4-02)

Baseline: `7812593` (R4 sobre o commit do site `8f6287e`). Pareceres: peer Muse R4 e Luna (`AX-PHASE26-REAUDIT_7812593.md`, arquivado aqui) — ambos REPROVADOS por emissores dinâmicos de `PROVED` fora do inventário (formas Python constantes novas; concatenação/continuação C e headers) + drift da docs gerada. Status público sincronizado: correção R4 publicada em `7812593`; re-auditoria dupla reprovada (BF26-R2-01 dinâmico, BF26-R3-02 C, BF26-R4-01 continuação C, BF26-R4-02 docs); rodada corretiva 5 em curso; `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## Bloqueadores reproduzidos → correção → trava

| ID | Reprodução (pré-correção, neste HEAD) | Correção | Teste que trava |
| --- | --- | --- | --- |
| BF26-R3-01 (Muse) | 13 formas constantes novas executam `PROVED` e escapam do coletor v3 (só `translate` vazou pelo literal interno): `%`tupla, `[::-1]`, `replace`, `upper`, variável intermediária, rot13, `getattr`, `fromhex`, `bytearray`, `join(map(chr))`, `eval` | Opção (a) — folding genérico seguro: avaliador de constantes com whitelist fechada (BinOp +/%/, subscript/slice, JoinedStr, chr/ord/bytes/bytearray/str/int, `bytes.fromhex`, métodos str join/format/format_map/replace/translate/upper/lower/title/capitalize/casefold/swapcase/strip/removeprefix/removesuffix/encode/decode, `codecs` rot13/utf-8/latin-1/ascii, `map(chr)`, `getattr` sobre valores dobrados, `eval` de constante via parse+fold sem executar) + propagação sequencial de constantes locais + regra de fragmentos para JoinedStr/BinOp/Call não-dobráveis | `test_sweep_dynamic_forms_detected` (19 formas Python executadas e detectadas) + same-function concat |
| BF26-R4-01 (Luna) | Probe C `"PRO" \` + newline + `"VED"` compila, imprime `PROVED`, coletor retorna zero sítios | Normalização da continuação de linha C (`\`+`\n`/`\r\n` → espaço) antes do agrupamento, preservando contexto; decoding de escapes incl. `\uXXXX`/`\UXXXXXXXX`; trigrafs declarados resíduo abaixo | `test_sweep_dynamic_forms_detected` seção C (continuação compilada executa `PROVED` e gera sítio) |
| BF26-R3-02 (Luna) | `probe.c` concat adjacente e `probe.h` literal: compilam `PROVED`, inventário vazio | Scan C com concatenação adjacente (whitespace/comentários entre literais) decidida sobre o texto normalizado; `.h` incluídos (`axiomc/**`, `native/`, `runtime/`); macros `#define` concatenadas inventariadas na definição e nos usos | Mesma seção C do teste (`.c` adjacente, `.h`, macro define+uso, hex/octal — compilados e detectados) |
| BF26-R4-02 (Luna) | Builder oficial × árvore commitada: 166 caminhos diferem (212 arquivos em cada lado); banner commitado dizia R2 rejeitada/R3 em curso em 165 páginas; builder não tinha linha R4; PLAN §11 declarava lag confirmando contradição; relatório R4 dizia 165 págs, builder media 167 | Estado corrente definido na fonte do builder (`STATUS_LINE` em `scripts/build_documentacao.py`, única fonte do banner); PLAN §11 atualizado para o fato (regenerado + gate de igualdade); `docs/documentacao/` regenerada pelo builder; gate executável compara árvore commitada × rebuild (conjuntos + sha256) | `test_generated_docs_match_builder_output` (roda o builder oficial para tmp e exige igualdade byte a byte; skip nomeado só se mkdocs ausente) |

Resíduo declarado (opção a): composição a partir de valores não-constantes entre fronteiras (variáveis de outras funções/módulos, chamadas, subscripts dinâmicos) não é dobrada — fragmentos constantes de JoinedStr são juntados e registrados, mas `emit(suffix) -> "PRO" + suffix` chamado com `"VED"` continua fora do fold (confirmado pelo Luna como limitação declarada, não novo bloqueador). Em C, token-pasting `##` e arrays char-a-char seguem resíduo nomeado; trigrafs não são normalizados (nomeado aqui). Forma constante nova descoberta pelos validadores reprova a rodada.

## Ressalva (duplicação do teste)

`test_sweep_dynamic_forms_detected` estava definido duas vezes (linhas ~579 e ~641); a segunda definição substituía a primeira e a efetiva não travava `translate`, macro `#define` concatenado nem escapes hex/octal. Consolidação: uma única definição com todas as mutações anunciadas (19 formas Python + same-function concat + C adjacente/.h/continuação/macro/hex compilados), provada por contagem de testes descobertos (`grep -c` = 1 definição; suíte F26 = 32 testes, todos executados).

## Números brutos (execução desta rodada)

```
Suíte F26:                                      Ran 32 tests OK
Suíte completa (discover -s tests):             Ran 345 tests OK (skipped=1)
  skip ID: test_playground_detector_generic_and_executable (Node ausente NESTE ambiente)
F24+F26 sob -W error::ResourceWarning:          Ran 45 tests OK, 0 warnings (reexecutado)
Docs gerada:                                      mkdocs build --strict OK (págs/arquivos do build final)
Ambiente: Python 3.14 (.venv), z3 4.13.4, gcc presente, Node AUSENTE, rustc ausente
```

A completa com Node (343 OK, 0 skipped no HEAD anterior) consta do parecer do Muse; neste ambiente o caso JS é o único skip nomeado — nenhum verde incondicional é alegado a partir daqui. Pareceres arquivados como arquivos nesta pasta: Luna R1/R2/R3/R4; Muse R3. Os pareceres das corretivas R1/R2/R4 do Muse não foram recebidos como arquivos (aplicados a partir dos prompts do dono, declarado nominalmente). Nada promovido: entrega `READY_FOR_REAUDIT`; fechamento exige reexecução independente dos dois validadores, incluindo formas constantes novas de qualquer lado e a comparação builder×commitado.
