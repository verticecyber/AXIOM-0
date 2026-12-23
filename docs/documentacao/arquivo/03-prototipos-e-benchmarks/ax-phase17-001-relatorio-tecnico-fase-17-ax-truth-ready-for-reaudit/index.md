---
title: AX-PHASE17-001 | Relatório Técnico da Fase 17 (AX-TRUTH)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE17-001_Relatorio_Tecnico_Fase_17_(AX-TRUTH)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase17-001-relatorio-tecnico-fase-17-ax-truth-ready-for-reaudit/index.html
---

# AX-PHASE17-001 | Relatório Técnico da Fase 17 (AX-TRUTH)

## Metadados de Auditoria

- ID do Documento: AX-PHASE17-001

- Versão: 1.0 (v0.9.0-alpha.phase17)

- Data: 12 de Dezembro de 2026

- Fase Governada: Fase 17 (AX-TRUTH) do AX-PLAN-001 v5.1

- Status do Gate Não Auto-Certificável: READY_FOR_REAUDIT (aguardando reexecução independente pelo auditor externo para transição a CLOSED_VERIFIED)

- Baseline de Partida: AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip (SHA-256: ca801c9ec8ebc530b8e8676dec3256ba3c8652ef373a359c3e90a045f5610648, tag Git v2.0.0-quarantined-baseline, commit 655436962178bbd40dd3a10bbde821d0a3cab383)

- Artefatos Entregues da Fase 17:

- AX-PHASE17-001A_v0.9.0-alpha_AX-TRUTH.zip (1.309.588 bytes, 396 entradas incluindo repositório .git/ v2 completo com tags v2.0.0-quarantined-baseline e v0.9.0-alpha.phase17, commit bdffe2363f04, SHA-256: 2ddd147bbfebfd9fd8992a0479718465d2e4dfb07b485a50d0d5760ea1db87a0)

- AX-PHASE17-001B_v0.9.0-alpha_AX-TRUTH.patch (203.388 bytes, diff unificado completo diff -ruN contra a baseline, SHA-256: ffd9e15193846378e0f9a97e379a9306bcb3418c631afad39266bae3c8b995f0)

## 1. Escopo Estrito da Fase 17 (Zero Mistura de Escopo com Fases 18–25)

Em cumprimento à Seção 8.1 do AX-PLAN-001 v5.1, nenhuma correção pertencente às Fases 18–25 foi misturada na Fase 17 (em particular, native/axiom_native.c teve apenas #define AX_VERSION atualizado para "0.9.0-alpha", mantendo os bugs RT-03, RT-04 e RT-05 intactos para falharem demonstravelmente na matriz congelada até a Fase 22).

## IDs Alegados para Re-Auditoria na Fase 17

| ID | Descrição do Achado | Ação Executada e Evidência Verificável |
| --- | --- | --- |
| P0-28 | Claim falso de "130+ fuzz vectors" e "ASan/UBSan gate" sem flags no CI | Expurgado de README.md e docs/; .github/workflows/ci.yml agora compila e executa native/axiom_native.c com -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror (test_P0_28_honest_redteam_and_ci_sanitizer_claims: PASS). |
| P0-29 (parcial — spec) | Ausência de especificação semântica normativa unificada | Publicado o oráculo normativo spec/SPEC_v0.9_Semantic_Draft.md (134 linhas, cobrindo Int64, divisão truncada a zero, shifts, Decimal&lt;0..6&gt;, Float32/64 sem NaN/Inf, vereditos disjuntos por tier, lattice de taint, GATE governado por política, modelo de canais implícitos, códigos 1001..1021 e tetos anti-DoS). (Auto-geração do AXIOM_PRIMER.txt permanece rastreada em test_P0_29 para a Fase 25). |
| P0-30 (quarentena) | Rótulo prematuro v2.0.0 GA / checklists de lançamento público | Rebaixado para 0.9.0a0 / 0.9.0-alpha (Research Preview) em pyproject.toml, axiomc/init.py e axiom_native.c; removidos RELEASE_CHECKLIST_v2.0.0.md e RELEASE_CHECKLIST_v0.1.0-alpha.md; criado REMEDIATION_STATUS_v0.9.0-alpha.md bloqueando release público (test_P0_30_quarantine_notice_and_experimental_target_gate: PASS). |
| P1-20, P1-21 | Claims inflados sobre axiom-native ("zero-dependency" / "paridade formal total") e swarm "Multi-Model" | README.md, docs/v2-l0-native-evals.md, docs/autonomous-multi-backend.md e examples/zero_trust_swarm/run_showcase.py retificados para descrever honestamente axiom-native como compilador experimental de subconjunto escalar linkado dinamicamente à libc e o showcase local como callbacks Python determinísticos sem LLM. |
| P1-22 | Job asan-ubsan-redteam no GitHub Actions não passava flags de sanitizer | Corrigido em .github/workflows/ci.yml e Makefile (ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1, UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1 + compilação real GCC -fsanitize=address,undefined -Werror). |
| P1-24, P1-25, P1-28 | Claims de L0v2 ("40–65%"), "&lt; 5 ms on 50+ graphs", "~20-token cards", "keyless Ed25519 UCAN" | Todos corrigidos em README.md e docs/*.md para os valores reais medidos (~39% no grafo de 55 cápsulas, ~15–30 ms em Python, ~110–140 caracteres nos cards e aviso explícito de que axucan1. atual é macaroon HMAC-SHA256 simétrico em remediação na Fase 24). |
| P1-26 | ./axiom sem bit +x (PermissionError) e ax_telemetry_t tel; não inicializado em build_standalone_elf | Aplicado chmod 0755 axiom (mode 100755 preservado no .git e no .zip) e inicializado ax_telemetry_t tel = {0}; em axiomc/cli.py (test_phase4_suite.py: 5/5 PASS). |
| P1-29 (isolamento) | aarch64, wgsl e cuda expostos como backends de produção sem execução real no CI | Movidos codegen_aarch64.py e codegen_gpu.py para axiomc/experimental/; bloqueados na CLI com rc = 2 sem --experimental-target e bloqueados no axiom mcp sem experimental_ack=true. |
| P2-11..P2-14 | Seção Out of Scope ausente, string residual "Installed v1.0.0" em teste, docstrings desatualizadas | Adicionada seção explícita Out of Scope for the 0.9.x Series em README.md e spec/SPEC_v0.9_Semantic_Draft.md (Trava #14) e corrigida mensagem de test_phase5_packaging_suite.py. |
| RT-06 | Corrupção de indentação no snapshot plaintext do Drive | Trabalhado 100% sobre o binário original AX-V2-001A verificado por SHA-256; py_compile executado e aprovado em 67/67 arquivos Python (0 erros). |

## 2. Sumário git diff --stat (v2.0.0-quarantined-baseline -&gt; v0.9.0-alpha.phase17)

- Total: 47 arquivos tocados, +1.539 inserções, -987 remoções (792 linhas correspondem à movimentação limpa de codegen_aarch64.py e codegen_gpu.py para axiomc/experimental/).

- Arquivos Novos: spec/SPEC_v0.9_Semantic_Draft.md (+134 linhas), tests/adversarial/test_p0_regression_matrix.py (+394 linhas), tests/adversarial/init.py, axiomc/experimental/init.py, REMEDIATION_STATUS_v0.9.0-alpha.md.

- Arquivos Removidos da Raiz: RELEASE_CHECKLIST_v2.0.0.md, RELEASE_CHECKLIST_v0.1.0-alpha.md, axiomc/codegen_aarch64.py, axiomc/codegen_gpu.py.

## 3. Mapa ID -&gt; Teste Congelado e Log de Execução no Sandbox

Arquivo: tests/adversarial/test_p0_regression_matrix.py (34 métodos cobrindo P0-01..P0-30 e RT-01..RT-05):

- Passando hoje (fechados na Fase 17):

- test_P0_28_honest_redteam_and_ci_sanitizer_claims -&gt; ok

- test_P0_30_quarantine_notice_and_experimental_target_gate -&gt; ok

- Reproduzindo a falha real na baseline (expected failure = 32, bloqueando auto-certificação prematura):

- Fase 18: test_RT_01_P2_01_sympify_arbitrary_code_execution_blocked, test_RT_02_unclosed_operand_bracket_rejected_by_parser, test_P0_27_illusory_ascii_l2_surface_removed.

- Fase 19: test_P0_03_weak_tiers_never_emit_PROVED_and_zero_sample_fuzz_rejected, test_P0_04_vacuous_pre_and_empty_program_rejected, test_P0_05_int64_overflow_rejected_by_bit_precise_smt, test_P0_06_emit_c_and_emit_wat_reject_unverified_program.

- Fase 20: test_P0_08_tautological_and_zero_conf_gate_rejected, test_P0_09_helper_node_return_taint_laundering_blocked, test_P0_10_channel_send_recv_and_persist_load_taint_laundering_blocked, test_P0_11_type_alias_and_case_variant_origin_taint_preserved, test_P0_12_duplicate_cap_override_and_self_granted_cap_rejected.

- Fase 21: test_P0_13_merkle_hash_changes_when_callee_or_cap_changes, test_P0_14_string_literal_whitespace_collision_prevented, test_P0_15_cache_never_loads_preplanted_so_before_formal_verification, test_P0_16_registry_capsule_bundles_transitive_helper_dependencies, test_P0_17_registry_first_writer_wins_cap_squatting_blocked.

- Fase 22: test_P0_01_native_verifier_rejects_unbounded_false_post_and_unchecked_inv, test_P0_02_native_parser_rejects_unknown_header_and_9th_post_truncation, test_P0_07_RT_05_native_check_survives_deep_and_mutual_recursion_without_asan_crash, test_RT_03_native_interval_propagation_has_zero_ubsan_signed_overflow, test_RT_04_native_compiles_cleanly_at_O1_with_strict_Werror.

- Fase 23: test_P0_18_wasm_traps_on_int64_overflow_matching_c11, test_P0_19_aarch64_prototype_handles_40_ssa_registers_without_9bit_offset_wrap, test_P0_20_gpu_prototypes_preserve_64bit_and_declare_fuel_safely.

- Fase 24: test_P0_21_net_swarm_worker_rejects_unauthenticated_garbage_token_dispatch, test_P0_22_ucan_blocks_token_replay_and_verifier_cannot_mint_root_tokens, test_P0_23_replay_rejects_empty_or_unknown_targets_and_unsigned_forged_tape, test_P0_24_mcp_blocks_arbitrary_path_write_and_non_dict_stdio_crash, test_P0_25_worker_cannot_weaken_spec_or_strip_tests_as_body_only_change.

- Fase 25: test_P0_26_eval_harness_refuses_pass_at_2_claim_without_live_llm, test_P0_29_primer_matches_actual_opcode_and_profile_tables.

## Logs Brutos de Verificação

[RT-06 CHECK] py_compile verified 67 Python files with 0 syntax/indentation errors. [CI ASAN+UBSAN CHECK] gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -&gt; rc=0 axiom-native 0.9.0-alpha | PROVED ✓ #parse_ipv4_ihl_bytes (#h_d7252ae98d6d) [ADVERSARIAL MATRIX] python3 -B -m unittest tests/adversarial/test_p0_regression_matrix.py -v Ran 34 tests in 17.213s -&gt; OK (expected failures=32) [FULL DISCOVERY] python3 -B -m unittest discover -s tests -p "test_*.py" Ran 150 tests in 165.266s -&gt; OK (expected failures=32) 
