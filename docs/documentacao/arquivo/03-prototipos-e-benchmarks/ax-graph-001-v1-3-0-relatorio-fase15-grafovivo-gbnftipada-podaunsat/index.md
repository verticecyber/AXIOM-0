---
title: AX-GRAPH-001: Relatório Técnico da Fase 15 — Workspace de Grafo Semântico Transacional Vivo, GBNF Tipada até o Operando & Poda Precoce UNSAT (AXIOM-0 v1.3.0)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-GRAPH-001_v1.3.0_Relatorio_Fase15_GrafoVivo_GBNFTipada_PodaUNSAT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-graph-001-v1-3-0-relatorio-fase15-grafovivo-gbnftipada-podaunsat/index.html
---

# AX-GRAPH-001: Relatório Técnico da Fase 15 — Workspace de Grafo Semântico Transacional Vivo, GBNF Tipada até o Operando & Poda Precoce UNSAT (AXIOM-0 v1.3.0)

## Metadados de Auditoria

| Campo | Especificação |
| --- | --- |
| ID do Documento | AX-GRAPH-001 |
| Versão do Toolchain | v1.3.0 (AX-GRAPH, Ciclo Evolucionário v2.0 AI-First) |
| Data de Emissão | 12/12/2026 |
| Status | CONCLUÍDO & VALIDADO EMPIRICAMENTE ✓ (108/108 Testes Verdes em 128,07s \| 0 Warnings -Werror \| 0 Vazamentos ASan/UBSan/LSan) |
| Gap Fechado | Gap 22 (conforme AX-ADR-001 — ADR-001.6) |
| Governança & Roadmap | AX-GOV-001 \| AX-PLAN-001 |
| Artefatos Companheiros | AX-GRAPH-001A_v1.3.0_AXIOM0_Monorepo.zip (335.107 bytes, 114 arquivos, 100% auditados em Inglês) e AX-GRAPH-001B_v1.3.0_Source_Snapshot_Plaintext.md (1.217.006 bytes, snapshot completo em texto puro para leitura direta por agentes/LLMs) |

## 1. Resumo Executivo

A Fase 15 (release v1.3.0 — AX-GRAPH) fecha o Gap 22 sob a perspectiva AI-as-the-Client, encerrando a dependência de arquivos-texto inteiros durante a síntese iterativa por agentes autônomos. O servidor persistente axiom mcp agora mantém um workspace vivo de grafo Merkle-DAG transacional em RAM (expandido para 21 ferramentas MCP) aceitando patches cirúrgicos de declaração única (~60 tokens) com re-verificação restrita ao cone reverso de dependências e rollback atômico; a gramática GBNF escopada elimina completamente o curinga [^\n;]+ e impõe tipagem estrita até o nível do operando com isolamento epistêmico de taint na máscara de logits; e o verificador incremental axiom step-check poda imediatamente ramos mortos UNSAT, estouros de orçamento e divisões por zero passo a passo.

## 2. Arquitetura Implementada (Fechamento do Gap 22 — ADR-001.6)

## 2.1. Workspace de Grafo Semântico Transacional Vivo (axiomc/graph_workspace.py)

- Grafo Merkle-DAG em Memória: AxiomGraphWorkspace e GraphWorkspaceManager indexam declarações (@type, @cap, @extern, @infer, ?hole, @node, @fill, @equiv) e mantêm um cache de provas indexado pela tupla (merkle_hash_do_no, assinatura_dos_contratos_dependentes).

- Diferenciação Automática BODY_ONLY_CHANGE vs CONTRACT_CHANGE:

- Em BODY_ONLY_CHANGE (ex.: mudança interna na implementação de #base_fee preservando IN/OUT/CAPS/PRE/POST), o verificador re-prova apenas 1/55 cápsulas (54 cápsulas permanecem no cache com 0 chamadores invalidados).

- Em CONTRACT_CHANGE (ex.: alteração de POST), o verificador computa o cone reverso exato de dependentes diretos e transitivos e re-prova apenas os nós afetados (2/55 no grafo de 55 cápsulas, poupando 53 nós intocados).

- Rollback Atômico e Commit Fail-Closed: Qualquer falha estática, quebra de contrato em chamador ou violação SMT desfaz o slot afetado em O(1), preservando a raiz Merkle anterior bit-a-bit (#g_...). O método commit() grava arquivos .ax e .l0 atomicamente via rename apenas se 100% do grafo estiver PROVED.

## 2.2. GBNF Escopada Estritamente Tipada até o Operando & Sensível a Taint (axiomc/gbnf_gen.py)

- Eliminação Total do Curinga [^\n;]+: Todas as produções de pure-instr e call-instr agora fixam aridade e categoria de tipo (int-atom, verified-int-atom, float-atom, str-atom, map-atom, slice-atom, stream-reg, task-reg, len-atom).

- Isolamento Epistêmico de Taint na Máscara de Logits: infer_scope_types_and_taint() rastreia propagação direta e transitiva de registradores oriundos de (INFER) e (@extern/parâmetros). Operadores com efeito colateral (CALL, SPAWN, SEND, PERSIST_STORE, PERSIST_DELTA) aceitam exclusivamente verified-atom / verified-int-atom, tornando gramaticalmente impossível vazar dados não validados por GATE.

- Validador Determinístico (validate_line_against_scoped_gbnf): Rejeita imediatamente Str em ADD, Int em CONCAT, aridade incorreta, opcodes fora do domínio e uso de registradores com taint direto ou transitivo antes de GATE.

## 2.3. Poda Precoce UNSAT & Verificação Incremental Passo a Passo (axiomc/step_checker.py)

- Motor check_partial_step(): Aceita um prefixo parcial de cápsula mais uma candidate_line (suportando arquivos multi-nó direcionados por --node) e aplica validação em 3 camadas: (1) conformidade estrita à GBNF tipada e taint-aware; (2) envelope cumulativo de orçamentos (Calls&lt;=N, Tasks&lt;=N, Queue&lt;=K, Latency&lt;=Mms); e (3) factibilidade incremental via SMT (PRE + @type RULE: + GUARDs anteriores).

- Recibo !AXIOM-STEP-PRUNE v0.1: Retorna STEP_OK (com testemunha concreta, orçamento restante e próxima GBNF escopada) ou poda imediatamente com PRUNE_UNSAT_DEAD_BRANCH, PRUNE_BUDGET_EXCEEDED, PRUNE_DIV_BY_ZERO, PRUNE_TAINT_OR_CAP ou PRUNE_SYNTAX.

- CLI & MCP (21 Ferramentas): Novos subcomandos axiom step-check e axiom graph impact/upsert em axiomc/cli.py, e 5 novas ferramentas MCP (axiom_graph_open, axiom_graph_upsert, axiom_graph_impact, axiom_graph_commit, axiom_step_check) em axiomc/mcp_server.py.

## 3. Resultados Empíricos de Validação & Showcase

| Dimensão Verificada | Resultado Medido | Status |
| --- | --- | --- |
| Suíte Completa Acumulada (Fases 2 a 15 + Red-Team) | 108 / 108 testes aprovados em 128,07s (0 warnings -Werror) |  |
| Novos Testes da Fase 15 (test_phase15_graph_gbnf_prune_suite.py) | 8 / 8 testes aprovados (grafo 55 cápsulas, rollback atômico + L0, GBNF zero-wildcard, taint direto/transitivo, poda UNSAT, orçamento/DIV0, MCP 21 tools + CLI, Showcase v1.3.0) |  |
| Harness Anti-Slop (evals/run_evals.py) | AXIOM-0 = 100,0% vs Rust = 20,0% vs Python = 0,0% \| pass@2 = 100,0% \| C11 = 100,0% |  |
| Showcase examples/graph_workspace/run_phase15_showcase.py | Grafo 55 nós: BODY_ONLY 1/55 (54 pulados), CONTRACT 2/55 (53 pulados), commit L0=10.980 B (#g_a4f1299bfbf7ec2d); bloqueio de CALL com taint e Str em ADD; PRUNE_UNSAT_DEAD_BRANCH em 12,36 ms |  |
| Empacotamento & Auditoria Open-Source | 114 arquivos auditados 100% em Inglês \| Wheel v1.3.0 verificado out-of-tree |  |

## 4. Conclusão e Próximo Marco (Fechamento do Ciclo v2.0.0)

A Fase 15 (v1.3.0 — AX-GRAPH) fecha integralmente o Gap 22. Resta apenas o marco final do Ciclo Evolucionário v2.0 AI-First: a Fase 16 (v2.0.0 — AX-V2), dedicada à paridade completa da toolchain autônoma zero-Python/zero-GCC (native/axiom_native.c) para os novos recursos v1.1–v1.3, ao benchmark empírico de síntese autônoma v2.0 (pass@1, tokens/reparo, latência incremental em grafo 50+ cápsulas e zero-slop) e ao pacote final de publicação open-source v2.0.0 GA.
