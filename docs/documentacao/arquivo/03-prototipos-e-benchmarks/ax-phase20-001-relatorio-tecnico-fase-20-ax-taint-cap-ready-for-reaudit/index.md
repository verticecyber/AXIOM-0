---
title: AX-PHASE20-001 — Relatório Técnico Fase 20 (AX-TAINT-CAP)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-001_Relatorio_Tecnico_Fase_20_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase20-001-relatorio-tecnico-fase-20-ax-taint-cap-ready-for-reaudit/index.html
---

# AX-PHASE20-001 — Relatório Técnico Fase 20 (AX-TAINT-CAP)

Status: READY_FOR_REAUDIT (não CLOSED_VERIFIED; fechamento exige re-auditoria externa) Baseline: tag v0.9.0-alpha.phase19, commit 270b2a3 Entrega: tag anotada v0.9.0-alpha.phase20, zip AX-PHASE20-001A, patch AX-PHASE20-001B

## IDs alegados fechados

| ID | Fechamento | Teste |
| --- | --- | --- |
| P0-08 | GATE tautológico/Conf=0 rejeitado (Z3 anti-tautologia + piso) | matriz test_P0_08 + suíte F20 |
| P0-08b | Conf&gt;=0.0/0.5/0.94 abaixo do piso @infer rejeitado; 0.95 passa | test_p0_08b_conf_below_infer_floor_rejected_and_good_gate_passes |
| P0-09 | Taint de retorno interprocedural (helper/@extern) bloqueado; RET tainted sem OUT origin = erro | matriz test_P0_09 |
| P0-10 | SEND/RECV canal tainted; PERSIST_LOAD nasce External; slot tainted bloqueado | matriz test_P0_10 + test_persist_load_born_external_and_slot_taint |
| P0-11 | Alias @type expande origem; grafia inválida de Origin = erro de sintaxe; campo Record granular | matriz test_P0_11 + test_record_field_taint_granular + test_malformed_origin_spelling_is_syntax_error |
| P0-12 | @cap duplicado rejeitado (primeira declaração vence); com policy, @cap auto-concedido/fora do grant rejeitado | matriz test_P0_12 + test_policy_governs_cap_and_gate_bounds_with_audit_log |
| P1-11 | Sem cap_handler em modo estrito: callback NULL =&gt; AX_ERR_CAP_DENIED (1007) no C gerado | test_cap_handler_strict_mode_denies_1007 |
| P1-12 | Sem logprobs reais =&gt; conf_bps=0 (removidos logprobs fabricados); prompt com envelope nonce por requisição | test_infer_no_logprobs_zero_conf_and_nonce_envelope |
| P1-15 | PC-taint GUARD/MATCH/LOOP, slot, tamanho canal/Fill/slice, tag union via CONSTRUCT/MATCH | test_pc_taint_guard_match_and_sizes |

Propagação também cobre SPAWN/AWAIT, MAP/PAR_MAP/FILTER/FOLD e ?hole/@fill (summaries de retorno por fixpoint): test_spawn_await_map_hole_return_taint. Abstenção tipada sem novos opcodes (RET Escalated, Union[Ok, Uncertain]): test_abstention_escalated_and_union_uncertain.

## Slice 1 — propagação/estrutura

Origem estrutural (regex exata, case-sensitive) no parser e no analisador; expansão transitiva de aliases @type; taint por campo de Record (projetar campo limpo é limpo, passar o record inteiro a efeito é lavagem); summaries interprocedurais de retorno por fixpoint para @node/?hole; canal SEND/RECV tainted; PERSIST_LOAD External; duplicatas de @cap/@type/@node/@extern/ @infer/?hole rejeitadas; RET tainted sem origem declarada no OUT rejeitado.

## Slice 2 — policy/GATE/log/PC-taint/abstenção

Novo axiomc/policy.py: schema estrito de policy.axpolicy.json (caps allow/deny, gate.min_confidence_bps, gate.required_bounds, architect_did, assinatura opcional). GATE verificado com Z3: predicado deve constranger o valor tainted, ser satisfatível e não-tautológico (SAT(¬pred)), Conf&gt;=piso max(@infer, policy), implicar required_bounds da policy, ELSE RET Rejected/Escalated obrigatório; fora do fragmento de comparações AND = fail-closed. Cada GATE aprovado emite registro !AXIOM-DECLASSIFY-AUDIT (capsule_hash, node, reg, taint_source, gate_predicate, authorizing_policy_sha256, architect_did) via audit_log, exposto em axiom check --json e no MCP axiom_check. CLI: --policy e --require-policy em axiom check; MCP: policy + require_policy em axiom_check. PC-taint e tamanhos implícitos bloqueados. Modelo de ameaça (dentro/fora: timing, terminação, err_code ao host) já documentado em spec/SPEC_v0.9_Semantic_Draft.md §4 e no cabeçalho do analisador. Exemplos legados que usavam GUARD como validação de PERSIST_LOAD migrados para GATE (hybrid_pipeline, lru_counter_service, stream_pipeline) e tarefa de eval E03 para ELSE RET Rejected(0).

## Correção de governança — requirements.lock

O lock da baseline não instalava com --require-hashes (hashes não batiam com o wheel real; um era o hash do .zip nativo). Corrigido para o hash real do wheel manylinux x86_64 do z3-solver 4.13.4.0 obtido do PyPI (2fb8a857...f37), verificado com pip download --require-hashes. Outras plataformas precisam do hash do seu wheel acrescentado.

## Desvios e limites (sem maquiagem)

- Fronteira de policy/handler (compatibilidade): exigir policy para todo @cap/GATE e handler para todo CALL de cap quebraria programas legados legítimos da suíte (ex.: escrow via CLI, invoke_node sem handler). Desenho adotado: soundness estrutural (tautologia, piso de Conf, propagação, duplicata) é sempre obrigatória; a autoridade da policy é obrigatória quando fornecida (--policy/MCP/API) ou exigida (--require-policy); runtime fail-closed sem handler é o modo estrito (require_cap_handler=True, callback NULL =&gt; 1007 no C gerado). Sem policy e sem modo estrito, a declaração @cap continua sendo apenas forma de pedido e o handler identidade legado permanece — isto é um bypass residual conhecido fora do modo estrito, a fechar quando os chamadores legados migrarem (recomendado antes da F25).

- Assinatura Ed25519: cryptography ainda não é dependência pinada (entra na F21). Policy assinada é verificada via Ed25519 se cryptography estiver disponível e recusada se não puder ser verificada (fail-closed, zero cripto caseira). Policy não assinada é aceita apenas como arquivo fornecido pelo operador (canal do Arquiteto), com SHA-256 registrado no log de auditoria. Trust store/revogação completos: pendência explícita da F21.

- GATE aceita apenas predicados de comparação ligados por AND (fragmento decidível checado no Z3); predicados com OR/funções falham fechado.

- Log de desclassificação é emitido em tempo de compilação (audit_log); registro runtime no tape/telemetria fica para a F24 (replay assinado).

## Números reais da suíte

- Matriz adversarial + F18 + F19 + F20: 64 testes OK, expected failures=20 (caíram de 25 para 20: P0-08..P0-12 fechados; asserções congeladas intactas, só os decoradores @expectedFailure foram removidos).

- Suíte completa (unittest discover -s tests): 180 testes, 20 expected failures, 4 erros pré-existentes de ambiente confirmados idênticos na baseline phase19 limpa: phase3/phase4 invocam python3 do sistema sem z3 via subprocesso; phase5 exige setuptools ausente no venv. Nenhuma regressão nova.
