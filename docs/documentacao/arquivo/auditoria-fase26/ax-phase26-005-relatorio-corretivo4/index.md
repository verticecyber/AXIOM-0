---
title: Relatório corretivo 4 — Fase 26 (bloqueadores BF26-R2-01 + BF26-R3-02)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-005_RELATORIO_CORRETIVO4.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-005-relatorio-corretivo4/index.html
---

# Relatório corretivo 4 — Fase 26 (bloqueadores BF26-R2-01 + BF26-R3-02)

Baseline: `2f8b61b` (R3 publicada sobre `e5b110e`). Pareceres: peer Muse R4 (resumo no prompt do dono; suíte completa com Node verde 343 OK registrada por ele) e Luna (`AX-PHASE26-REAUDIT_2F8B61B.md`, arquivado aqui) — ambos REPROVADOS por emissores dinâmicos de `PROVED` fora do inventário. Status público sincronizado: correção R3 publicada; re-auditoria dupla reprovada; rodada 4 em curso; `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## Bloqueadores reproduzidos → correção → trava

| ID | Reprodução (pré-correção, neste HEAD) | Correção (opção a: folding genérico seguro) | Teste que trava |
| --- | --- | --- | --- |
| BF26-R2-01 (Muse) | 13 formas executam `PROVED` e escapam do coletor v3 (só `translate` vazou pelo literal interno): `%` com tupla, `[::-1]`, `replace`, `upper`, variável intermediária, rot13, `getattr`, `bytes.fromhex`, `bytearray`, `join(map(chr))`, `eval`, sufixo variável | Coletor v4→v5: avaliador de constantes com whitelist fechada (+,%,, subscript/slice, JoinedStr, chr/ord/bytes/bytearray/str/int, `bytes.fromhex`, métodos str join/format/format_map/replace/translate/upper/lower/title/capitalize/casefold/swapcase/strip/removeprefix/removesuffix/encode/decode, `codecs` rot13/utf-8/latin-1/ascii, `map(chr)`, `getattr` sobre valores dobrados, `eval` de constante via parse+fold sem executar) + propagação de constantes locais (assigns sequenciais por escopo) + regra de fragmentos (BinOp/JoinedStr/Call não-dobrável cujos fragmentos constantes juntados contêm `PROVED` vira sítio) | `test_sweep_dynamic_forms_detected` (11 formas novas executadas e detectadas) + same-function concat + contraprovas anteriores |
| BF26-R3-02 (Luna) | `probe.c` com `"PRO" "VED"` e `probe.h` com `"PROVED"` compilam e imprimem `PROVED`; coletor retorna zero sítios | Scan C v2: literais com decoding de escapes (hex/octal/standard), concatenação adjacente (só whitespace/comentários entre literais) antes de criar sítios, `.h` incluídos (`axiomc/**`, `native/`, `runtime/`), macros `#define` por valor concatenado + sítios de uso | `test_sweep_dynamic_forms_detected` seção C: concat `.c` e literal `.h` detectados como sítios inesperados + probes compilados executam `PROVED` (gcc presente) |

Resíduo declarado (opção a): composição a partir de valores não-constantes entre fronteiras (variáveis vindas de outras funções/módulos, chamadas, subscripts dinâmicos) não é dobrada — exceto fragmentos constantes de JoinedStr, juntados e registrados. Emissor que monta `PROVED` só de valores runtime sem nenhum fragmento constante contíguo escapa do sweep estático; nenhum caminho de produção atual o faz (inventário regenerado: 60 sítios, todos justificados). Forma constante nova descoberta pelos validadores reprova a rodada — risco nomeado, não escondido. Em C, token-pasting de macros (`##`) e arrays char a char ficam fora do scan (declarado); escapes hex/octal são decodificados.

## Ressalvas

- R26-DOC-01 (rodada 4): README, REMEDIATION, PLAN §9, GOV e `docs/study/status.html` sincronizados para o estado factual acima; docs gerada regenerada neste commit.

- Arquivamento integral: Luna R1 (`..._C592887.md`), R2 (`..._9EF7FF5.md`), R3 (`..._9DB85DF.md`) e R4 (`..._2F8B61B.md`) arquivados como arquivos em `docs/project/auditoria-fase26/`. Muse: roadmap/emendas em `auditoria-pos-ciclo-2/` e R3 (`VEREDITO_F26_PEER_R3.md`) aqui; os pareceres das corretivas R1/R2/R4 do Muse não foram recebidos como arquivos (aplicados a partir dos textos/prompt do dono) — ausência declarada nominalmente.

- ResourceWarning suítes antigas: corrigidos os 6 `open()` crus em `test_phase3`, `test_phase4` (leitura incluída) e `test_phase14` (viraram `with`); completa sob `-W error::ResourceWarning` nas suítes F24+F26 limpa (ver Números). Warnings residuais de outras suítes antigas na completa comum são pré-existentes e não mascaram os gates F24/F26.

- Recibo swarm / upsert / guard / lotes / proofs: mantidos (aprovados nas rodadas anteriores, não reabertos).

## Números brutos (execução desta rodada)

```
Suíte F26 (test_phase26_tier_fidelity_suite):     Ran 31 tests OK
Suíte completa (discover -s tests):               Ran 344 tests OK (skipped=1)
  skip ID: test_playground_detector_generic_and_executable (Node ausente NESTE ambiente)
F24+F26 sob -W error::ResourceWarning:           Ran 45 tests OK, 0 warnings
Docs gerada:                                      mkdocs build --strict OK (165 págs-fonte)
Ambiente: Python 3.14 (.venv), z3 4.13.4, gcc presente, Node AUSENTE, rustc ausente
```

A completa com Node (343 OK, 0 skipped) consta do parecer do Muse sobre `2f8b61b` (ambiente dele); neste ambiente o mesmo caso JS é o único skip nomeado acima. Nada promovido: entrega `READY_FOR_REAUDIT`; fechamento exige reexecução independente dos dois validadores, incluindo formas constantes novas e probes C (adendo da rodada 4 em `PROMPT_VALIDACAO_F26.md`).
