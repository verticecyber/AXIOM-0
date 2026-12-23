---
title: AX-PHASE19-001 | Relatório Técnico da Fase 19 (AX-SOUND-SMT)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001_Relatorio_Tecnico_Fase_19_(AX-SOUND-SMT)___READY_FOR_REAUDIT_2026-12-13.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase19-001-relatorio-tecnico-fase-19-ax-sound-smt-ready-for-reaudit-2026-12-13/index.html
---

# AX-PHASE19-001 | Relatório Técnico da Fase 19 (AX-SOUND-SMT)

## Metadados de Auditoria

- ID do Documento: AX-PHASE19-001

- Versão: 1.0 (v0.9.0-alpha.phase19)

- Data: 13 de Dezembro de 2026

- Fase Governada: Fase 19 (AX-SOUND-SMT) do AX-PLAN-001 v5.2 (Travas #4, #5, #7 e #9)

- Status do Gate Não Auto-Certificável: READY_FOR_REAUDIT (aguardando reexecução independente pelo auditor externo para transição a CLOSED_VERIFIED)

- Baseline Predecessora Imediata: AX-PHASE18-001A_v0.9.0-alpha_AX-PARSE-SAFE.zip (SHA-256: 12d760d72b9257bfd35a89cc47cb430ec0628affdc6205583e8e7222150152e0, tag Git v0.9.0-alpha.phase18, commit 69ab590ba4342e06d22b727f4cb460d73150cca3)

- Solver Formal Validado no Sandbox: Z3 4.13.4 nativo x86_64 (z3-4.13.4-x64-glibc-2.35.zip, SHA-256: 93f91f9c6f4a00a041c19fc7a74adc1f441c8244ce70d486e19abcd89c6a014b)

- Artefatos Entregues da Fase 19:

- AX-PHASE19-001A_v0.9.0-alpha_AX-SOUND-SMT.zip — 1.221.968 bytes, 421 entradas limpas (zero pycache, com repositório .git/ v2 completo preservando a linhagem v2.0.0-quarantined-baseline -&gt; v0.9.0-alpha.phase17 -&gt; v0.9.0-alpha.phase18 -&gt; v0.9.0-alpha.phase19, commit 507c5d20568a9122ee90b99e8f4d60521439b5a1, tag anotada 3cbae168dab0), SHA-256: e1ba5df2aa0f9ef4ec081af8c2182d53205e5dc8e46730d04513e0f88154b148

- AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT.patch — 348.320 bytes, diff unificado completo diff -ruN contra v0.9.0-alpha.phase18, SHA-256: 7b17ded6daccd227e52822382ba98c794a580eb25a7dfab67b78fa828085de42

## 1. Escopo Estrito da Fase 19 (Zero Novos Opcodes; Zero Mistura com Fases 20–25)

Em cumprimento à Seção 8.1, Subseção 8.6 e Travas #4, #5, #7 e #9 do AX-PLAN-001 v5.2, nenhum novo opcode foi adicionado e nenhuma correção pertencente às Fases 20–25 foi misturada na Fase 19 (os 25 testes adversariais das Fases 20–25 em tests/adversarial/test_p0_regression_matrix.py continuam falhando demonstravelmente como expected failures = 25).

## IDs Alegados para Re-Auditoria na Fase 19

| ID | Descrição do Achado | Correção Executada e Evidência Verificável |
| --- | --- | --- |
| P1-01 / P2-02 | z3-solver opcional com fallback HiGHS/float-MILP e ausência de lockfile pinado por hash | Promoção de z3-solver&gt;=4.13.4.0 para dependência obrigatória em pyproject.toml, criação de requirements.lock pinado com --hash=sha256: para z3-solver==4.13.4.0 e remoção 100% de HAS_Z3 = False e de scipy.optimize.milp em axiomc/smt_verifier.py, axiomc/multi_theory.py e axiomc/synth.py (test_01: PASS). |
| P0-03 | Tiers fracos (RUNTIME_CHECKED / FUZZ_100K com 0 amostras) emitindo status=="PROVED" e ausência de asserção POST: em x86_64 | Vereditos estritamente disjuntos (PROVED, FUZZ_BOUNDED_5K_OK exigindo &gt;= 1.000 amostras válidas que satisfazem PRE:, RUNTIME_CHECKED_ONLY com 0 obrigações estáticas alegadas e UNKNOWN_TIMEOUT fail-closed). Emissão de asserções POST: em runtime sob TIER: RUNTIME_CHECKED em axiomc/codegen_x86_64.py com trap AX_ERR_POST_VIOLATED = 1010 (paridade com C11 e Wasm). test_P0_03_weak_tiers_never_emit_PROVED_and_zero_sample_fuzz_rejected e test_05: PASS. |
| P0-04 | Provas vácuas (PRE contraditório x &gt; 0 AND x &lt; 0), módulos vazios (0 @nodes) e @verified sem POST: aceitos | Checagem obrigatória SAT(PRE) == SAT (VACUOUS_PRE_REJECTED), rejeição de módulos sem @nodes executáveis (EMPTY_MODULE_REJECTED) e rejeição de cápsulas @verified sem POST: ou regra de tipo de saída (MISSING_POST_IN_VERIFIED_CAPSULE). test_P0_04_vacuous_pre_and_empty_program_rejected e test_04: PASS. |
| P0-05 / P1-02 | Aritmética QF_LIA sobre inteiros matemáticos ignorando overflow de Int64 e Decimal | Motor único Z3 QF_BV em BitVec(64) com obrigações explícitas BVAddNoOverflow/BVAddNoUnderflow, BVSubNoOverflow/BVSubNoUnderflow, BVMulNoOverflow/BVMulNoUnderflow, BVSDivNoOverflow, BVSNegNoOverflow e divisor != 0; aritmética intermediária exata BitVec(128) (SignExt(64, ...)) para @finance (DMUL/DDIV/INT_TO_DEC) e predicados de contrato SPEC:. test_P0_05_int64_overflow_rejected_by_bit_precise_smt, test_02 e test_03: PASS. |
| P1-05 | Suporte booleano parcial (descarte silencioso de átomos não-relacionais / falta de OR/NOT) e ausência de teto de timeout fail-closed | Tradutor booleano recursivo completo (AND, OR, NOT, =&gt;, INV:) sobre AST segura rejeitando átomos não-relacionais; tetos de timeout 2.000 ms por obrigação e 5.000 ms por cápsula retornando UNKNOWN_TIMEOUT fail-closed. test_04 e test_09: PASS. |
| Trava #7 (Terminação & Assume-Guarantee) | Ausência de DECREASES: para loops indutivos (Steps &gt; 32) e auto-recursão; Assume-Guarantee sem checar tier do callee | Suporte formal a DECREASES: em ast_nodes.py, lexer_parser.py, ir.py (incluindo round-trip L0v2) e .gbnf + TIER: FUZZ_BOUNDED; prova Z3 de medida não-negativa estritamente decrescente limitada por Steps; bloqueio de chamadores SMT_PROVED assumindo contratos de callees RUNTIME_CHECKED/não-provados. test_06 e test_07: PASS. |
| P0-06 | Emissores emit-c, emit-wat, emit-wit, emit-wgsl e emit-cuda gerando código sem gate de verificação formal | Conexão obrigatória de is_accepted_verdict(res.status) e check_source(...) == 0 antes de todos os emissores em cli.py, merkle_cache.py, mcp_server.py, step_checker.py, graph_workspace.py, lsp_server.py, swarm.py, net_swarm.py e registry.py. test_P0_06_emit_c_and_emit_wat_reject_unverified_program e test_08: PASS. |

## 2. Sumário git diff --stat (v0.9.0-alpha.phase18 -&gt; v0.9.0-alpha.phase19)

- Total: 41 ficheiros tocados, +1.761 inserções, -1.994 remoções.

- Ficheiros Novos: requirements.lock (+9 linhas), tests/adversarial/test_phase19_sound_smt_suite.py (+135 linhas).

- Principais Módulos Reescritos/Endurecidos: axiomc/smt_verifier.py (+1161 / -1163), axiomc/multi_theory.py (+251 / -670), axiomc/synth.py (+35 / -37), axiomc/cli.py (+25 / -18), axiomc/lexer_parser.py (+19 / -3), axiomc/codegen_x86_64.py (+16 / -0), axiomc/mcp_server.py (+13 / -11), axiomc/ir.py (+8 / -6), axiomc/graph_workspace.py (+6 / -5), pyproject.toml (+3 / -3), tests/adversarial/test_p0_regression_matrix.py (+0 / -4 — descongelamento exato dos 4 testes da Fase 19).

## 3. Mapa ID -&gt; Teste e Logs Brutos de Execução no Sandbox (ASan/UBSan)

- Matriz Adversarial P0 Congelada (tests/adversarial/test_p0_regression_matrix.py — 34 testes):

- Passando agora (9 testes — Fases 17 + 18 + 19): test_P0_28, test_P0_30, test_RT_01_P2_01, test_RT_02, test_P0_27, test_P0_03_weak_tiers_never_emit_PROVED_and_zero_sample_fuzz_rejected, test_P0_04_vacuous_pre_and_empty_program_rejected, test_P0_05_int64_overflow_rejected_by_bit_precise_smt, test_P0_06_emit_c_and_emit_wat_reject_unverified_program.

- Congelados para Fases 20–25: expected failures = 25 (0 falhas inesperadas, 0 sucessos prematuros).

- Suíte Dedicada da Fase 19 (tests/adversarial/test_phase19_sound_smt_suite.py — 9 testes): test_01 a test_09 100% OK.

- Logs Brutos:

[RT-06 CHECK] py_compile verified 70 Python files with 0 syntax/indentation errors. [GIT] Lineage c0=655436962178 -&gt; c1=bdffe2363f04 (phase17) -&gt; c2=69ab590ba434 (phase18) -&gt; c3=507c5d20568a9122ee90b99e8f4d60521439b5a1 (v0.9.0-alpha.phase19, tag=3cbae168dab0) [P0 REGRESSION MATRIX] python3 -B -m unittest tests/adversarial/test_p0_regression_matrix.py -v -&gt; Ran 34 tests in 16.660s -&gt; OK (expected failures=25) [PHASE 19 DEDICATED SUITE] python3 -B -m unittest tests/adversarial/test_phase19_sound_smt_suite.py -v -&gt; Ran 9 tests in 8.140s -&gt; OK [FULL DISCOVERY UNDER ASAN/UBSAN] python3 -B -m unittest discover -s tests -p "test_*.py" -&gt; Ran 168 tests in 151.721s -&gt; OK (expected failures=25) 
