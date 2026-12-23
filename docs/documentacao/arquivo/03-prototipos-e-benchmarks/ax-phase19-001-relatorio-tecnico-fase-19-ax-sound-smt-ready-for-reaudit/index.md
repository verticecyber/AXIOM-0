---
title: AX-PHASE19-001 | Relatório Técnico da Fase 19 (AX-SOUND-SMT)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001_Relatorio_Tecnico_Fase_19_(AX-SOUND-SMT)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase19-001-relatorio-tecnico-fase-19-ax-sound-smt-ready-for-reaudit/index.html
---

# AX-PHASE19-001 | Relatório Técnico da Fase 19 (AX-SOUND-SMT)

## Metadados de Auditoria

- ID do Documento: AX-PHASE19-001

- Versão: 1.0 (v0.9.0-alpha.phase19)

- Data: 13 de Dezembro de 2026

- Fase Governada: Fase 19 (AX-SOUND-SMT) do AX-PLAN-001 v5.2

- Status do Gate Não Auto-Certificável: READY_FOR_REAUDIT (aguardando reexecução independente pelo auditor externo para transição a CLOSED_VERIFIED)

- Baseline Predecessora Imediata: AX-PHASE18-001A_v0.9.0-alpha_AX-PARSE-SAFE.zip (tag Git v0.9.0-alpha.phase18, commit 69ab590ba4342e06d22b727f4cb460d73150cca3)

- Linhagem Git Preservada: c0=655436962178 (v2.0.0-quarantined-baseline) -&gt; c1=bdffe2363f04 (v0.9.0-alpha.phase17) -&gt; c2=69ab590ba434 (v0.9.0-alpha.phase18) -&gt; c3=270b2a3e43cf79bc9b0b2549a748bd41bc432279 (tag anotada v0.9.0-alpha.phase19, SHA-1 c9175727c811b2f720b44bee0e653b417ce45851)

- Artefatos Entregues da Fase 19:

- AX-PHASE19-001A_v0.9.0-alpha_AX-SOUND-SMT.zip — 1.220.324 bytes (421 entradas limpas sem pycache, com repositório .git/ intacto), SHA-256: 468e52aee52bc00f061627542cc420cc4e50a227de0fe4f281a6f8050365ed30

- AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT.patch — 346.287 bytes (diff unificado completo diff -ruN contra v0.9.0-alpha.phase18), SHA-256: 6ce1cf391478da55ffc6521774d9827ef11442e50f8ccf824b21024e765cfc4d

## 1. Escopo Estrito da Fase 19 (Zero Mistura de Escopo com Fases 20–25)

Em cumprimento estrito ao AX-PLAN-001 v5.2, a Fase 19 (AX-SOUND-SMT) foca exclusivamente na solidez matemática do verificador formal, na substituição definitiva do fallback HiGHS/MILP pelo solver obrigatório Z3 4.13.4 QF_BV bit-preciso, na honestidade dos vereditos por tier e no gate obrigatório de verificação nos emissores. Os 25 testes adversariais das Fases 20–25 permanecem intactos como expected failures=25 em tests/adversarial/test_p0_regression_matrix.py.

## 2. Mapa de IDs Fechados para Re-Auditoria (Fase 19)

| ID | Descrição do Achado | Correção Executada e Evidência Verificável |
| --- | --- | --- |
| P0-03 | Tiers fracos (RUNTIME_CHECKED, FUZZ_100K com 0 amostras) emitiam status == "PROVED" | Implementados vereditos estritamente disjuntos (PROVED, FUZZ_BOUNDED_5K_OK, RUNTIME_CHECKED_ONLY, UNKNOWN_TIMEOUT, REJECTED), exigência mínima de 1.000 amostras válidas em FUZZ_BOUNDED/FUZZ_100K e emissão de trap AX_ERR_POST_VIOLATED (1010) em axiomc/codegen_x86_64.py para cápsulas RUNTIME_CHECKED. test_P0_03 e test_05: PASS. |
| P0-04 | Pré-condições contraditórias (PRE: x &gt; 0 AND x &lt; 0), módulos vazios e cápsulas @verified sem POST: passavam por vacuidade | Checagem obrigatória de não-vacuidade SAT(PRE) via Z3 QF_BV, rejeição EMPTY_MODULE_REJECTED para módulos sem @node executável e MISSING_POST_IN_VERIFIED_CAPSULE em @verified. test_P0_04 e test_04: PASS. |
| P0-05 | Aritmética inteira modelada em Z ilimitado aceitava overflows de Int64 (ADD/SUB/MUL/NEG/DIV INT64_MIN/-1) | Motor único bit-preciso Z3 QF_BV sobre BitVec(64) com obrigações explícitas BVAddNoOverflow/BVSubNoOverflow/BVMulNoOverflow/BVSNegNoOverflow/BVSDivNoOverflow, e BitVec(128) exato para Decimal (DMUL/DDIV) sem multiplicação simbólica 128-bit custosa. test_P0_05, test_02 e test_03: PASS. |
| P0-06 | Subcomandos emit-c, emit-wat, emit-wit, emit-wgsl e emit-cuda emitiam código sem verificação SMT | Gate fail-closed obrigatório via check_source em todos os emissores da CLI (axiomc/cli.py), bloqueando emissão com código de saída != 0 para qualquer programa não verificado. test_P0_06 e test_08: PASS. |
| P1-01 | z3-solver opcional com fallback silencioso para HiGHS/MILP em ponto flutuante (scipy.optimize.milp) | z3-solver&gt;=4.13.4.0 tornado dependência obrigatória em pyproject.toml, lockfile requirements.lock pinado por SHA-256 (z3-solver==4.13.4.0), remoção total de scipy.optimize e HAS_Z3 = False em smt_verifier.py, multi_theory.py e synth.py. test_01: PASS. |
| P1-02 | Ausência de prova de terminação (DECREASES:) para loops indutivos (Steps &gt; 32) e autorrecursão, além de timeout sem fail-closed | Adicionada cláusula DECREASES: na gramática .gbnf, parser, AST e roundtrip binário L0v2; verificação SMT de decrescimento estrito e limite de combustível (Steps&lt;=N); teto de timeout por obrigação (2.000 ms) e por cápsula (5.000 ms) retornando UNKNOWN_TIMEOUT fail-closed. test_06 e test_09: PASS. |
| P1-05 | Composição Assume-Guarantee permitia cápsula SMT_PROVED assumir contrato de callee RUNTIME_CHECKED ou não provado | Ordenação topológica de verificação em verify_program_smt e bloqueio SMT_ASSUME_GUARANTEE_TIER_CHECK sempre que uma cápsula SMT_PROVED invoca callee de tier inferior ou ainda não PROVED. test_07: PASS. |
| P2-02 | Síntese CEGIS (axiomc/synth.py) e @systems (axiomc/multi_theory.py) dependiam de MILP em float (scipy.optimize) | _solve_holes_milp substituído integralmente por _solve_holes_z3 e verify_systems_qfbv reescrito nativamente em z3.SolverFor("QF_BV") com Z3-QF_BV-Systems. test_01 e test_phase9: PASS. |

## 3. Evidência Empírica Completa (ASan/UBSan)

- Compilação Estática (py_compile): 70/70 arquivos Python compilados com 0 erros.

- Execução Integral da Suíte (tests/**/test_*.py sob ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 e UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1, 4 workers em paralelo):

- Total: 168/168 testes OK em 19 arquivos de teste em 103,42s (0 falhas, 0 erros, 0 vazamentos/erros de sanitizer).

- Matriz P0 Congelada (tests/adversarial/test_p0_regression_matrix.py): 34 testes — 9 PASS (Fases 17, 18 e os 4 descongelados da Fase 19: test_P0_03, test_P0_04, test_P0_05, test_P0_06) + expected failures=25 intactos (Fases 20–25).

- Suíte Dedicada da Fase 19 (tests/adversarial/test_phase19_sound_smt_suite.py): 9/9 PASS (test_01 a test_09).

## 4. Sumário de Alterações (diff --stat contra v0.9.0-alpha.phase18)

- Totais: 41 files changed, +1646 insertions(+), -2036 deletions(-)

- Novos arquivos: requirements.lock (+9), tests/adversarial/test_phase19_sound_smt_suite.py (+135).

- Principais módulos modificados: axiomc/smt_verifier.py (+1073/-1189), axiomc/multi_theory.py (+230/-688), axiomc/synth.py (+35/-37), axiomc/cli.py (+24/-18), axiomc/lexer_parser.py (+19/-3), axiomc/codegen_x86_64.py (+16/-0), axiomc/ir.py (+8/-6), axiomc/mcp_server.py (+8/-8), axiomc/graph_workspace.py (+5/-5), spec/axiom0_v0.1.gbnf (+5/-5), axiomc/data/axiom0_v0.1.gbnf (+5/-5), pyproject.toml (+3/-3), tests/adversarial/test_p0_regression_matrix.py (+0/-4), além dos ajustes de limites superiores explícitos de Int64 e DECREASES: nos exemplos, evals e testes legados para adequação à semântica bit-precisa QF_BV.

## 5. Declaração de Estado do Gate

Este pacote encontra-se em estado READY_FOR_REAUDIT (tag v0.9.0-alpha.phase19, commit 270b2a3e43cf79bc9b0b2549a748bd41bc432279). A transição para CLOSED_VERIFIED permanece bloqueada até validação independente pelo auditor externo.
