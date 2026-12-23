---
title: Relatório corretivo 2 — Fase 26 (re-auditorias sobre `9ef7ff5` REPROVADAS)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-003_RELATORIO_CORRETIVO2.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-003-relatorio-corretivo2/index.html
---

# Relatório corretivo 2 — Fase 26 (re-auditorias sobre `9ef7ff5` REPROVADAS)

Baseline: `9ef7ff5` (sobre o commit do site do dono `8f6287e`). Pareceres: peer Muse (B-R2-01/B-R2-02 + ressalvas, via prompt do dono) e Luna integral (`AX-PHASE26-REAUDIT_9EF7FF5.md`, arquivado aqui; o R1 `AX-PHASE26-REAUDIT_C592887.md` também arquivado). Status público honesto em todas as superfícies: correção publicada em `9ef7ff5`; re-auditoria dupla reprovada (BF26-01 residual, BF26-02, B-R2-02); `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## Bloqueador reproduzido → correção → trava

| ID | Reprodução (pré-correção) | Correção | Teste que trava |
| --- | --- | --- | --- |
| BF26-01 residual | Injeção de `"SYNTHESIZED_PROVED"` dentro de `synthesize_program_cegis` (mesma função/literal): sítios 3→3, sweep aceita | Inventário por ocorrência individual: chave `(arquivo, contexto AST/função-C, literal completo sem truncamento, ordinal por contexto)`; allowlist por ocorrência justificada | `test_proved_sweep_sites_exact` + `test_sweep_counterproof_injected_emissions_fail` (same-function/same-literal, função nova em arquivo autorizado, literal novo em arquivo não autorizado — todos detectados) |
| BF26-02 (Luna) | Marcador `Rascunho` em `axiomc/.docs-build/hidden_source.md`: `test_03` Phase 5 passou auditando como se nada houvesse (exclusão por nome em qualquer profundidade) | Exclusão só do staging na raiz (`.docs-build` no topo, como `build/`); marcador aninhado volta a ser auditado. Dívida original segue corrigida (staging da raiz presente não reprova) | `test_phase5_nested_docs_build_not_excluded` (fixture aninhada detectada via `AssertionError`; staging da raiz excluído) |
| B-R2-02 (Muse) | Inspeção do mount do `site.js` novo (commit do site): `doc.addEventListener` incondicional no mount; stub do harness não tinha `addEventListener` ⇒ `TypeError` com Node (invisível sem Node) | Stub completo no harness: `document.{addEventListener,removeEventListener,activeElement}` além de querySelector(All)/location | `test_playground_detector_generic_and_executable` — neste ambiente sem Node o caso é SKIP nomeado (ver Números); declaração verde-com-Node é do ambiente do validador, não alegada aqui |

## Ressalvas (obrigatórias, sem exceção)

- R26-DOC-01: README (linha 26), REMEDIATION (bullet 26), PLAN §9 (status da linha 26), GOV (nota de correção rodada 2) e `docs/study/status.html` (linha da Fase 26 + callout) sincronizados para o estado factual acima; docs gerada regenerada a partir dessas fontes neste commit.

- R26-HYG-01: coletor do sweep reescrito com handles fechados (`with open(...)` em todos os caminhos); suíte F26 e F24 sob `-W error::ResourceWarning` limpas nela mesma (ver Números).

- Arquivamento integral: pareceres Luna R1+R2 arquivados como arquivos nesta pasta. Os pareceres do Muse (rodadas da emenda e corretiva) não foram recebidos como arquivos — suas ressalvas foram aplicadas a partir do texto dos prompts do dono e estão registradas nos relatórios das rodadas; nada foi fabricado.

- Recibo swarm `CONVERGED_VERIFIED`: alinhado à regra V2-03 — `STATUS: CONVERGED_VERIFIED` só com arquiteto provado e todas as tentativas aceitas `PROVED`; convergência com tier fraco vira `STATUS: CONVERGED` (neutro). Testes de recibo runtime/fuzz/SMT travam os três casos.

## Ramos já aprovados (não reabertos)

Recibo swarm sem `PROVED` p/ tier fraco (mantido), upsert não-nó neutro, exporter vazio sem prova falsa, `graph_commit` SMT-falso recusado sem arquivo, equivalência fuzz sem propriedade recusada, guard/lote/proofs/registry das rodadas anteriores — todos seguem verdes na suíte F26 desta rodada (30 testes).

## Números brutos (execução desta rodada)

```
Suíte F26 (test_phase26_tier_fidelity_suite):     Ran 30 tests OK
Suíte completa (discover -s tests):               Ran 343 tests OK (skipped=1)
  skip ID: test_playground_detector_generic_and_executable (Node ausente NESTE ambiente)
F24 sob -W error::ResourceWarning:               Ran 14 tests OK, 0 warnings
F26 sob -W error::ResourceWarning:               limpa (coletor sem handles abertos)
Docs gerada:                                      mkdocs build --strict OK (159 págs-fonte)
Ambiente: Python 3.14 (.venv), z3 4.13.4, gcc presente, Node AUSENTE, rustc ausente
```

Condição de ambiente declarada: a suíte completa não foi executada com Node neste ambiente; o verde-com-Node do B-R2-02 é verificação do validador com Node (stub completo aplicado). Nenhum "342 OK" incondicional é alegado a partir daqui sem essa condição.

## Limitações

- Timeout segue sondagem sintética de adaptador; swarm só loopback.

- Inventário do sweep é sensível a qualquer edição nos sítios `PROVED` (intenção do gate): nova ocorrência exige entrada justificada na allowlist na mesma mudança.

- Nada promovido: entrega `READY_FOR_REAUDIT`; fechamento exige reexecução independente dos dois validadores (prompt atualizado com adendo da rodada 2 em `PROMPT_VALIDACAO_F26.md`).
