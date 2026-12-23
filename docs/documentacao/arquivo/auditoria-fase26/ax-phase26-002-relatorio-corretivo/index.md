---
title: Relatório corretivo — Fase 26 (re-auditoria Luna `c592887` REPROVADA)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-002_RELATORIO_CORRETIVO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-002-relatorio-corretivo/index.html
---

# Relatório corretivo — Fase 26 (re-auditoria Luna `c592887` REPROVADA)

Baseline: `c592887`. Pareceres: Luna (`AX-PHASE26-REAUDIT_C592887.md`, arquivado aqui) REPROVADO (BF26-01..03) e peer Muse aprovado (331 OK no ambiente dele, 31 PoCs; ressalvas menores tratadas abaixo). Status público honesto: Fase 26 — `READY_FOR_REAUDIT`. Reauditoria externa em `c592887`: REPROVADA, bloqueadores BF26-01, BF26-02 e BF26-03. `CLOSED_VERIFIED` vedado até correção e reexecução independente. Fase 27 PLANNED. (README, REMEDIATION, PLAN §9 e GOV atualizados neste commit.)

## Bloqueador reproduzido → correção → trava

| ID | Reprodução (pré-correção) | Correção | Teste que trava |
| --- | --- | --- | --- |
| BF26-01 | Sweep por par (arquivo, literal): nova emissão de `SYNTHESIZED_PROVED` numa função nova dentro de `synth.py` passava (contraprova do Luna em cópia) | Inventário por sítio estável (arquivo + contexto AST/função C + literal truncado), recursivo `axiomc/**` + backend C, classificação status/token/stage, allowlist por ocorrência justificada | `test_proved_sweep_sites_exact` (47 sítios) + `test_sweep_counterproof_injected_emission_fails` (literal permitido injetado em função nova sem gate falha; literal novo em arquivo não autorizado também falha) |
| BF26-02 | `format_swarm_receipt` emitia `PROVED_MODULAR_ASSUME_GUARANTEE` incondicional; `architect_proved=True` hardcoded nos dois caminhos | Garantia real do arquiteto transportada: resultados por nó coletados nos dois executores, `architect_status`/`architect_assurance` no relatório, `architect_proved` só com agregado `PROVED`; recibo escreve o tier real em tier fraco | Loopback com arquiteto `RUNTIME_CHECKED` ⇒ recibo sem nenhum `PROVED`, `RUNTIME_GUARDED`; `FUZZ_BOUNDED` ⇒ `VERIFIED_FUZZ_BOUNDED` sem `PROVED`; SMT ⇒ rótulo mantido |
| BF26-03 | Upsert `@type` não relacionado ⇒ `APPLIED_PROVED` + `assurance_kind="formal"`, `reverified=[]` | Não-nó ⇒ `APPLIED_VALIDATED` neutro, `assurance_kind=""`, sem prova; `APPLIED_PROVED` só com cone recém-verificado completo todo SMT-`PROVED` (senão o status do agregado) | Upserts `@type` sem dependente e com dependente runtime reverificado ⇒ `APPLIED_VALIDATED`; nó SMT ⇒ `APPLIED_PROVED` |

## Ramos pendentes da matriz (executados nesta rodada)

- Exporter vazio: `axiom_check` com exporter forçado a `""` (resultado `PROVED` sintético) ⇒ `proofs == []`, nenhum artefato falso; entradas não-provadas só em `verification_artifacts` com `proved=false`.

- `graph_commit` SMT-falso: open `OPEN_WITH_ERRORS`, commit `REJECTED_UNPROVED`, arquivo não gravado.

- Equivalência fuzz sem propriedade: API e MCP ⇒ `REJECTED` (`NO_OUTPUT_PROPERTY` nos dois nós exigido pelo guard).

- `properties_checked` — conjunto declarado: SMT/fuzz avaliam POST+INV+regras do OUT; runtime instrumenta só predicados POST compilados. Declarado na docstring de `output_property_clauses` e no PLAN item 10(d); MCP reflete os campos do verificador sem reinterpretar. Teste trava os dois contadores (SMT=2 com POST+regra; runtime instrumented=1, checked=0).

## Achados do Muse

- Equivalência runtime→`EQUIV_PROVED`: comportamento real confirmado (par runtime equivalente ⇒ `EQUIV_PROVED` via Z3-QF_BV; par não-equivalente ⇒ `NOT_EQUIVALENT` com witness). Documentado no código (docstring de `verify_equivalence`: a prova é da relação de igualdade, não do tier declarado) e no PLAN item 10(j). Nenhuma renomeação (nome honesto, agora explícito).

- Claim do commit `8f6287e`: o commit não existe neste histórico local (`git log --all` sem match — provável commit do repo do site). As superfícies deste repo que afirmavam o estado (`READY_FOR_REAUDIT` com veredito pendente) foram corrigidas para o estado real de reprovação (README linha 26, bullet da REMEDIATION, PLAN §9). Os fixes de site da auditoria anterior, validados item a item neste repo: tabela de status F21–F25 `Closed` (`docs/study/status.html`, grep confere), texto de agentes axucan2 (`agents.html`), detector genérico de PRE (`site.js`, suíte pós-ciclo — execução JS pulada só por Node ausente neste ambiente, ID registrado abaixo).

- README 27–29: já listadas como Planned desde a 1ª emenda (linhas conferidas no HEAD); nada órfão.

## Dívida de baseline (Phase 5)

A falha `Rascunho em mkdocs.yml` reproduziu só com o staging `.docs-build/` presente (resíduo da regeneração de docs desta sessão; o `mkdocs.yml` versionado na raiz é idêntico entre `9b09cc2` e HEAD). Correção na raiz: `.docs-build` (saída de build gerada, como `build/`) excluído da varredura do teste de inglês e resíduo removido do checkout — `test_03` verde com evidência (5101 arquivos auditados, 0 marcadores). Com exceção formal registrada aqui até esta correção, nenhuma alegação de suíte completa verde foi feita na entrega anterior sem essa ressalva (ver §Números: a anterior reportou 331 OK em ambiente onde o staging não existia no momento do teste; o Luna, com staging gerado pelo build dele, obteve 329 OK + 1 failure).

## Números brutos (execução desta rodada)

```
Suíte F26 (test_phase26_tier_fidelity_suite):     Ran 29 tests OK
Suíte completa (discover -s tests):               Ran 342 tests OK (skipped=1)
  skip ID: test_playground_detector_generic_and_executable (Node ausente)
F24 sob -W error::ResourceWarning:               Ran 14 tests OK, 0 warnings
Docs gerada:                                      mkdocs build --strict OK (159 págs-fonte)
```

## Limitações declaradas

- Timeout continua sondagem sintética de adaptador (sem timeout real do solver); swarm só loopback; sem endpoint externo.

- O commit `8f6287e` não é verificável neste histórico (provável repo do site) — validação feita sobre as superfícies deste repo.

- Nada promovido: entrega `READY_FOR_REAUDIT`; fechamento exige re-auditoria independente reexecutando BF26-01..03 + ramos (prompt atualizado em `PROMPT_VALIDACAO_F26.md`, adendo).
