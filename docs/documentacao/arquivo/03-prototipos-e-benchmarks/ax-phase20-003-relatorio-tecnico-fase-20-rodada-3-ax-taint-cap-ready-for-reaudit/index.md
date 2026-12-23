---
title: AX-PHASE20-003 — Relatório Técnico Fase 20 (AX-TAINT-CAP) Rodada Corretiva 3
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-003_Relatorio_Tecnico_Fase_20_Rodada_3_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase20-003-relatorio-tecnico-fase-20-rodada-3-ax-taint-cap-ready-for-reaudit/index.html
---

# AX-PHASE20-003 — Relatório Técnico Fase 20 (AX-TAINT-CAP) Rodada Corretiva 3

- Status alegado pelo executor: READY_FOR_REAUDIT (rodada 3) — máximo permitido; fechamento exige re-auditoria externa (Carbon) reexecutando PoCs.

- Base: commit ce1ca9b (tag v0.9.0-alpha.phase20-r2, REPROVADA pelo Carbon com 25 novos bypasses).

- Commit r3: 9cb61bf, tag v0.9.0-alpha.phase20-r3, sobre ce1ca9b sem reescrita de histórico.

- Método: cada PoC da reprovação r2 foi reproduzido antes da correção (script de reprodução: 18/18 bypasses confirmados executáveis na base r2) e ganhou teste de regressão em tests/adversarial/test_phase20_round3_suite.py (21 testes).

## Lição estrutural aplicada

Correção de sintoma a sintoma foi abandonada. As quatro causas-raiz foram atacadas:

- Fonte única de verdade: static_analyzer decide taint/conf/union/PC. gbnf_gen.validate_line_against_scoped_gbnf constrói programa baseline (prefixo) e candidato (prefixo+linha), roda o analisador nos dois e rejeita se a linha introduz erro novo. Opcode desconhecida e programa com @cap/GATE sem policy do operador = rejeitar. Não existe caminho default-True.

- Autoridade nunca vem do chamador: MCP lê policy/trusted keys só de config do operador no servidor (construtor do processo ou env AXIOM_POLICY_PATH/AXIOM_TRUSTED_KEYS_PATH/AXIOM_ALLOW_UNSIGNED_POLICY=1 lidos na inicialização). Args policy/trusted_pubkeys/allow_unsigned_policy/require_policy/policy_path/trusted_keys_path em qualquer tool = erro AUTHORITY_FROM_CALLER. Memo _check_memo: chave = SHA-256(source + hash da policy do operador + hash trusted + allow_unsigned).

- Todos os entrypoints fechados: analyze_program_static sem policy em programa com @cap/@extern/GATE/hole-com-caps = erro POLICY_REQUIRED (sem default permissivo). Como todos delegam ao analisador, fecham junto: CLI (emit-c/wat/wit/wgsl/cuda, pkg publish, graph, equiv, smt2, synth, step-check, lens, record, replay, mcp, lsp — todos declaram --policy/--allow-unsigned-policy/--trusted-keys), MCP (check/run/builds/pkg/graph/step/synth/lens/replay com policy do servidor), AxiomGraphWorkspace/GraphWorkspaceManager (policy no construtor; load/upsert/commit), AxiomMerkleRegistry.publish, build_verified/invoke_node, swarm/net_swarm, lens/reanchor, LSP, synth, step-check, replay.

- Metadados uniformes por registrador: origem (join, nunca sobrescrita), conf_floor (combina por MAX, nunca some) e tipo Union propagam por todas as instruções — aritmética, VAL, EQ, DIV, SEND/RECV (canal carrega metadados), SPAWN/AWAIT (task carrega), CALL/HOLE/MAP/FOLD/FILTER (summary interprocedural com taint+floor+tipo via fixpoint), SELECT/SLICE etc.

## ID a ID

### P0-08 — GATE (intervalo de desclassificação limitado de verdade)

- PRE-masking: cláusula PRE não parseável = fail-closed; pre_exprs nunca é descartado. Termos lineares (x + 0, 2*val - 1) são suportados no parser Z3 do GATE.

- Intervalo degenerado [INT64_MIN+1, INT64_MAX-1] e simbólico sem bound provado sob PRE+policy: rejeitados. Intervalo simbólico com bound provado sob PRE (a&gt;=0, b&lt;=100) continua aceito.

- Nova largura máxima via policy: gate.max_declassify_width, default conservador 1_000_000_000 (documentado em axiomc/policy.py); operador pode alargar na policy assinada, cápsula nunca. Prova Z3 com duas cópias aceitas sob mesmo PRE/policy: largura do conjunto aceito ≤ limite e conjunto ⊆ required_bounds.

- required_bounds de um lado só (["val &gt;= 0"]): insuficiente, erro explícito.

- Origin:Model exige Conf e intervalo; Conf&gt;=0.95 AND val != c rejeitado. Record: cada campo referenciado exige intervalo próprio (lo+hi ou igualdade) com largura ≤ limite.

### P0-08b — conf_floor / origem

- min(_floors) → MAX: combinar infer 0.99+0.10 via EQ/ADD/DIV não rebaixa o piso; GATE Conf&gt;=0.50 rejeitado.

- SEND/RECV carrega conf_floor no canal; RECV restaura.

- CALL #helper/HOLE: join de origens — argumento External não sobrescreve Origin:Model+floor do callee (nem o inverso). GATE sem cláusula Conf sobre valor Model derivado: rejeitado.

### P0-09 — fluxo implícito standalone

- Nó standalone PERSIST_LOAD -&gt; GUARD ELSE RET 0 -&gt; RET 1 com OUT limpo: EPISTEMIC_TAINT_CHECK no próprio nó (antes só contaminava o summary do chamador).

### P0-10 — GBNF delega ao analisador

- SPAWN #fetch(External)-&gt;AWAIT-&gt;CALL v.Pay: rejeitado. Helper de 2 saltos até PERSIST_LOAD: rejeitado. MAP/FOLD closure PERSIST_LOAD: rejeitado (summaries do analisador no infer_scope). PERSIST_STORE [0, u] tainted: rejeitado (antes (True, "OK") default). Opcode desconhecida: rejeitada.

### P0-11 — fechado na r2, mantido (ressalva GBNF resolvida pela delegação).

### P0-12 — autoridade e entrypoints

- MCP forge (allow_unsigned_policy=True + policy forjada, ou trusted_pubkeys=[evil] auto-assinada): erro AUTHORITY_FROM_CALLER, nunca PROVED.

- Cache poisoning do memo: chave inclui authority do operador; chamada estrita após forge não recebe cache_hit PROVED.

- analyze_program_static sem policy, AxiomGraphWorkspace.upsert/load, AxiomMerkleRegistry.publish com @cap #Root auto-concedido: rejeitados, sem APPLIED_PROVED/OPEN_PROVED/publicação.

- CLI emit-c --policy ... --allow-unsigned-policy: funciona (rc=0); sem policy em programa @cap/GATE: rc=1. Flags declaradas em todos os comandos com veredito/execução.

### P1-11 — handler fail-closed mantido; regressão de latência corrigida (abaixo).

### P1-12 — infer sem backend abstém, mock opt-in marcado (mantido da r2).

### P1-15 — HOLE na lista PC-taint: GUARD (u&gt;0) ELSE RET Rejected(0) + HOLE #do_pay [x] com CAPS e fill executando CALL v.Pay = PC_TAINT_CHECK. Lista de ops com efeito auditada (CALL, HOLE, SPAWN, SEND, PERSIST_STORE, @extern).

### ADR-002.2 — abstention

- RET Escalated em qualquer posição (RET final, GUARD ELSE, MATCH arm, GATE ELSE) com OUT escalar: ABSTENTION_CHECK.

- Tipo Union propaga por VAL/ADD/SEND/RECV/CALL; uso como escalar em cap/@extern/aritmética sem MATCH: ABSTENTION_CHECK. MATCH continua sendo a separação legítima.

### Latência phase3 test_03

- Cache hit não reexecuta análise: chave inclui hash da policy; manifest grava policy_hash + HMAC (segredo privado por cache-dir, 0600) ligando chave+policy+hash do .so. Hit em memória e em disco pulam analyze_program_static; análise roda uma vez só no miss. Medido solo: test_03 passa nas 3 execuções (assert build_ms &lt; 5.0 sem afrouxamento).

- Efeito colateral: P0-15 (cache plant pré-plantado) fechou antes da Fase 21 pelo HMAC do manifest; teste promovido de expectedFailure para teste normal, plantando na chave real atual.

## Migrações de legado (sem afrouxar asserções)

- GATEs Conf-only / risk&lt;=N de um lado só em testes/exemplos/evals/benchmarks migrados para Conf+intervalo (val&gt;=0 AND val&lt;=100, risk&gt;=0 AND risk&lt;=N, invoice risk&gt;=0).

- Chamadores legados de analyze/GBNF/step/graph/registry/swarm/lens/synth/record/replay passaram a fornecer policy do operador explicitamente (fixtures tests/operator_fixture.py / examples/operator_policy.py; caps adversariais #R DeleteEverything e vault.ExportRawKeys continuam NÃO concedidos).

- Fixture r1 com required_bounds=["val &gt;= 0"] migrada para dois bounds.

## Números brutos

- Suíte completa: 213 testes, OK, expected failures=19 (192 da r2 + 21 novos da r3; expected failures 20→19 pela promoção do P0-15). Comando: python -B -m unittest discover -s tests -p "test_*.py" no venv (z3 4.13.4), 110,8s.

- Suíte r3 isolada: 21 testes OK.

- phase3 test_03 solo: OK 3/3.

## Limites declarados

- Executor não fecha a própria fase: status é READY_FOR_REAUDIT r3 até o Carbon reexecutar os PoCs r2 + novos vetores.

- Zip/patch gerados do repo local; conferência de SHA no Drive é do agente principal/Carbon.

- max_declassify_width default 1e9 é escolha conservadora do executor; operador pode alargar via policy — decisão de governança a confirmar na re-auditoria.

- HMAC de cache usa segredo local por cache-dir (fecha plant local); trust store Ed25519/registry assinado continua Fase 21.

- Instalação limpa --require-hashes não reexecutada offline nesta rodada.
