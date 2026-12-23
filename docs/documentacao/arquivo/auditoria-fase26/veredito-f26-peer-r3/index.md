---
title: Veredito peer — Fase 26 rodada corretiva 2 (R3)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R3.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r3/index.html
---

# Veredito peer — Fase 26 rodada corretiva 2 (R3)

HEAD: `9db85dfe345d7ce7ce44fa6663d19fe6b3341a3c` (origin/main, fetch executado com autorização do dono após aviso de segurança) Ambiente: cópia limpa via `git archive`, venv zerado `--require-hashes -r requirements.lock`, Python 3.12.3, z3 4.13.4, gcc 13.3.0, Node v24.22.1 presente. MkDocs em venv separado (fora do lock), fluxo oficial.

## Veredito: REPROVADA — `REJECTED_WITH_BLOCKERS`

Um bloqueador, o mesmo do Luna (BF26-R2-01), reproduzido e ampliado. `CLOSED_VERIFIED` vedado, Fase 27 PLANNED.

## Números brutos (executados do zero)

| Gate | Resultado |
| --- | --- |
| Suíte F26 sob `-W error::ResourceWarning` | 30 OK, 9,3 s, sem warnings |
| F24 sob `-W error::ResourceWarning` | 14 OK, 5,3 s |
| Matriz congelada `test_p0_regression_matrix` | 34 OK |
| Suíte completa COM Node | 343 executados, 343 OK, 0 skipped, 0 failures, 436 s |
| Harness JS isolado (B-R2-02) | `test_playground_detector_generic_and_executable` OK com Node |
| MkDocs strict (fluxo oficial) | OK, 162 páginas-fonte, 207 arquivos |

O verde-com-Node que faltava está fechado: B-R2-02 resolvido, skip zero.

## Bloqueador — BF26-R2-01: emissor dinâmico de PROVED escapa do inventário

Reproduzido em cópia temporária com o próprio coletor da suíte (baseline: 60 sítios, unexpected=[] stale=[]):

- `axiomc/experimental/concat_probe.py` com `return "PRO" + "VED"`: executa e retorna `PROVED`; inventário idêntico, `new_sites=[]`.

- Dentro da função autorizada `synthesize_program_cegis`: `_x = 'SYNTHESIZED_' + 'PRO' + 'VED'` também escapa.

- Variantes próprias, todas retornando `PROVED` sem sítio novo: `"".join(["PRO","VED"])`, `chr(80)+"ROVED"`, `"{}VED".format("PRO")`, f-string com fragmento, `bytes([80,82,79,86,69,68]).decode()`.

- Concatenação implícita `"PRO" "VED"` é detectada (parser dobra a constante).

Julgamento pelo critério do plano: bloqueador. O item 10(a) exige "varredura completa em `axiomc/` por status com `PROVED`", teste recursivo incluindo `experimental/`, "cada ocorrência ou é SMT-gated ou é renomeada" e "ocorrência nova fora do inventário reprova o gate". Um emissor que produz `PROVED` sem gate, fora do inventário, dentro do escopo recursivo declarado, viola o aceite como escrito — não é extrapolação: é a mesma classe dos bypasses aceitos como bloqueadores nas rodadas anteriores (arquivo autorizado → mesma função → agora composição dinâmica). Aprovar com bypass conhecido reproduzido contradiz a regra do dono de nenhuma ressalva sem correção.

Correção mínima sugerida: coletor com constant-folding de expressões de string estaticamente avaliáveis (BinOp `+`, JoinedStr, `%`, `.format`/`.join` sobre constantes, `chr`/`bytes(...).decode()` sobre constantes) — valor dobrado contendo `PROVED` vira sítio e reprova fora do inventário; mutações de regressão para cada forma acima, incluindo dentro de função autorizada. Alternativa estrutural aceitável: centralizar status em enum/valores tipados e proibir composição dinâmica de token reservado, com o gate provando a proibição.

## Aprovado nesta rodada (PoCs próprios + suíte)

- BF26-01 literal: same-function/same-literal vira sítio novo (ordinal 2) e reprova; função nova em arquivo autorizado reprova; literal novo em `experimental/` reprova; literais longos com prefixo comum &gt;80 chars são sítios distintos (sem truncamento).

- BF26-02: marcador em `axiomc/.docs-build/` detectado; staging da raiz excluído sem reprovar (teste da suíte + completa verde).

- B-R2-02: harness JS verde com Node, isolado e na completa.

- Swarm: recibo tier fraco `STATUS: CONVERGED` neutro, sem `PROVED`; `CONVERGED_VERIFIED` só com arquiteto SMT e tentativas aceitas todas `PROVED` (código + testes runtime/fuzz/SMT).

- Regressões: guard `NO_OUTPUT_PROPERTY`, lote `PARTIAL_REJECTED`, proofs com assert/hash/reexecução UNSAT, upsert não-nó `APPLIED_VALIDATED` neutro — suíte F26 30 OK cobre, sem regressão.

## Ressalvas menores (correção obrigatória)

- Claims ainda dizem "second corrective round in progress" em README (linha da Fase 26), REMEDIATION e `docs/study/status.html`, embora a R2 esteja publicada neste HEAD. `READY_FOR_REAUDIT` e promoção vedada estão corretos; sincronizar para "correção R2 publicada; re-auditoria dupla reprovada (BF26-R2-01)".

- Pareceres do Muse (R1/R2 e este R3) e do Luna sobre `9db85df` ainda não arquivados como arquivos em `docs/project/auditoria-fase26/` (só Luna R1/R2 constam).

## Limitações

Timeout SMT sintético; swarm loopback; mesma família de modelo do executor (cross-family é o Luna, que reprovou pelo mesmo bloqueador).
