---
title: AX-PHASE18-001 | Relatório Técnico da Fase 18 (AX-PARSE-SAFE)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE18-001_Relatorio_Tecnico_Fase_18_(AX-PARSE-SAFE)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase18-001-relatorio-tecnico-fase-18-ax-parse-safe-ready-for-reaudit/index.html
---

# AX-PHASE18-001 | Relatório Técnico da Fase 18 (AX-PARSE-SAFE)

## Metadados de Auditoria

- ID do Documento: AX-PHASE18-001

- Versão: 1.0 (v0.9.0-alpha.phase18)

- Data: 12 de Dezembro de 2026

- Fase Governada: Fase 18 (AX-PARSE-SAFE) do AX-PLAN-001 v5.2 + AX-ADR-002 (ADR-002.1)

- Status do Gate Não Auto-Certificável: READY_FOR_REAUDIT (aguardando reexecução independente pelo auditor externo para transição a CLOSED_VERIFIED)

- Baseline Predecessora Imediata: AX-PHASE17-001A_v0.9.0-alpha_AX-TRUTH.zip (SHA-256: 2ddd147bbfebfd9fd8992a0479718465d2e4dfb07b485a50d0d5760ea1db87a0, tag Git v0.9.0-alpha.phase17, commit bdffe2363f041b580f6ddff1f5b2a38c86a7c882)

- Artefatos Entregues da Fase 18:

- AX-PHASE18-001A_v0.9.0-alpha_AX-PARSE-SAFE.zip (1.028.534 bytes, 364 entradas limpas sem pycache, incluindo repositório .git/ v2 completo com linhagem v2.0.0-quarantined-baseline -&gt; v0.9.0-alpha.phase17 -&gt; v0.9.0-alpha.phase18, commit 69ab590ba434, SHA-256: 12d760d72b9257bfd35a89cc47cb430ec0628affdc6205583e8e7222150152e0)

- AX-PHASE18-001B_v0.9.0-alpha_AX-PARSE-SAFE.patch (150.642 bytes, diff unificado completo diff -ruN contra v0.9.0-alpha.phase17, SHA-256: 243c41978bd9aac3cfab381eb6af1589cd9fc9956aa1f5012f3cd52c716f5ba9)

## 1. Escopo Estrito da Fase 18 (Zero Mistura de Escopo com Fases 19–25)

Em cumprimento à Seção 8.1 e Subseção 8.6 do AX-PLAN-001 v5.2, nenhum novo opcode foi adicionado e nenhuma correção pertencente às Fases 19–25 foi misturada na Fase 18 (os 29 testes adversariais das Fases 19–25 em test_p0_regression_matrix.py continuam falhando demonstravelmente como expected failures = 29).

## IDs Alegados para Re-Auditoria na Fase 18

| ID | Descrição do Achado | Correção Executada e Evidência Verificável |
| --- | --- | --- |
| RT-01 / P2-01 (P0) | RCE e DoS via sympy.sympify / eval em smt_verifier.py e synth.py | Eliminação 100% de sympify e eval(/exec( em toda a árvore axiomc/ (auditada via ast.walk + texto em test_01). Novo módulo axiomc/safe_expr.py constrói sympy.Expr exclusivamente a partir de nós ast.parse(..., mode="eval") whitelisted (Constant[int], Name declarado, UnaryOp[UAdd\|USub], BinOp[Add\|Sub\|Mult]). test_RT_01_P2_01_sympify_arbitrary_code_execution_blocked: PASS. |
| RT-02 | %0 = ADD [n, 1 (colchete não fechado) aceito silenciosamente por .strip("[]") | _validate_opcode_syntax + _parse_bracket_list + check_balanced_delimiters exigem delimitadores [], (), "" estritamente balanceados e aridade exata para 100% dos opcodes e RET. test_RT_02_unclosed_operand_bracket_rejected_by_parser e test_03: PASS. |
| P0-27 | Formato textual L2 ilusório ("single-token") inflando métricas | Removidos definitivamente encode_l2_stream, decode_l2_stream, L2_TOK_TO_L1, --to l2 da CLI e to="l2" do axiom mcp. test_P0_27_illusory_ascii_l2_surface_removed e test_09: PASS. |
| ADR-002.1 | Registradores SSA semânticos nomeados na superfície L1 + De Bruijn restrito ao binário | Adotados registradores SSA semânticos (%[a-z][a-z0-9_]{0,31}, ex.: %gross_after_fee, %net_payout) em lexer_parser.py, gbnf_gen.py e step_checker.py, com equivalência alfa comprovada (#h_ idêntico a %0/%1) e execução bit-a-bit idêntica em C11, Wasm e x86_64 ELF64 (test_02: PASS). |
| P1-03 (Python) | Constantes fora de Int64/UInt64 (ex.: 26 dígitos) aceitas no frontend Python e quebrando codegen | check_int_literal_range rejeita estaticamente qualquer literal fora de [-2^63, 2^63 - 1] (ou [0, 2^64 - 1] em @systems), preservando INT64_MIN exato (-9223372036854775808). (Hardening C11 axiom_native.c permanece alocado à Fase 22). test_04: PASS. |
| P1-04 | Identificador indefinido (ADD [y, 1]), tipo desconhecido, lixo em OUT: e @node duplicado aceitos | Novo validador completo validate_wellformed_ast(prog) executado ao final de parse_l1, SwarmOrchestrator e AxiomGraphWorkspace.upsert, validando tabela completa de tipos, duplicidade de declarações e escopo estrito de símbolos em SPEC:, BODY: e RET. test_05: PASS. |
| P1-06 | DoS do verificador sem limites de tamanho, aninhamento ou conjunções (10107, 3.000 parênteses) | Aplicados tetos normativos da SPEC v0.9-draft (MAX_SOURCE_BYTES = 262.144, MAX_LINE_BYTES = 4.096, MAX_AST_DEPTH = 32, MAX_AST_NODES = 256, MAX_CONJUNCTS = 128) com travessia iterativa sem RecursionError (&lt; 250 ms). test_06: PASS. |
| P2-05 | step_checker.py vulnerável a injeção de \\n em candidate_line e fail-open (SMTUnknownError =&gt; feasible=True) | Bloqueio imediato PRUNE_SYNTAX para \\n/\\r/\\x00 em candidate_line e transição fail-closed STEP_UNKNOWN_FAIL_CLOSED (path_feasible=False) sempre que o solver levantar SMTUnknownError. test_07: PASS. |
| P2-06 | Decoder binário L0v2 (decode_l0_v2_binary) construindo AST sem higiene léxica nem checagem de símbolos | decode_l0_v2_binary agora rejeita bytes residuais (pos != len(payload)) e executa obrigatoriamente validate_wellformed_ast(prog) sobre o AST reconstruído antes de retorná-lo. test_08: PASS. |

## 2. Sumário git diff --stat (v0.9.0-alpha.phase17 -&gt; v0.9.0-alpha.phase18)

- Total: 24 ficheiros tocados, +1.465 inserções, -406 remoções.

- Ficheiros Novos: axiomc/safe_expr.py (+328 linhas), tests/adversarial/test_phase18_parse_safe_suite.py (+242 linhas).

- Principais Módulos Endurecidos: axiomc/lexer_parser.py (+754 / -73), axiomc/ir.py (+30 / -231, remoção integral de L2 e gate validate_wellformed_ast em L0v2), axiomc/step_checker.py (+32 / -8), axiomc/smt_verifier.py (+10 / -7), axiomc/synth.py (+4 / -8), axiomc/graph_workspace.py (+9 / -2), axiomc/gbnf_gen.py (+7 / -4), axiomc/swarm.py (+7 / -2).

## 3. Mapa ID -&gt; Teste e Logs Brutos de Execução no Sandbox

- Matriz Adversarial P0 Congelada (tests/adversarial/test_p0_regression_matrix.py — 34 testes):

- Passando agora (5 testes — Fases 17 + 18): test_P0_28, test_P0_30, test_RT_01_P2_01_sympify_arbitrary_code_execution_blocked, test_RT_02_unclosed_operand_bracket_rejected_by_parser, test_P0_27_illusory_ascii_l2_surface_removed.

- Congelados para Fases 19–25: expected failures = 29 (0 falhas inesperadas, 0 sucessos prematuros).

- Suíte Dedicada da Fase 18 (tests/adversarial/test_phase18_parse_safe_suite.py — 9 testes): test_01 a test_09 100% OK. t [RT-06 CHECK] py_compile verified 69 Python files with 0 syntax/indentation errors. [GIT] Lineage c0=655436962178 -&gt; c1=bdffe2363f04 (phase17) -&gt; c2=69ab590ba434 (v0.9.0-alpha.phase18) [P0 REGRESSION MATRIX] python3 -B -m unittest tests/adversarial/test_p0_regression_matrix.py -v Ran 34 tests in 16.398s -&gt; OK (expected failures=29) [PHASE 18 DEDICATED SUITE] python3 -B -m unittest tests/adversarial/test_phase18_parse_safe_suite.py -v Ran 9 tests -&gt; OK [FULL DISCOVERY UNDER ASAN/UBSAN] python3 -B -m unittest discover -s tests -p "test_*.py" Ran 159 tests in 170.084s -&gt; OK (expected failures=29)
