---
title: AX-DATA-001: Relatório Técnico da Fase 13 — ABI Algébrica de Primeira Classe, Coleções de Ordem Superior & Fronteiras Estruturadas (AXIOM-0 v1.1.0)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-DATA-001_v1.1.0_Relatorio_Fase13_ABI_Algebrica_HigherOrder_Structured_IO.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-data-001-v1-1-0-relatorio-fase13-abi-algebrica-higherorder-structured-io/index.html
---

# AX-DATA-001: Relatório Técnico da Fase 13 — ABI Algébrica de Primeira Classe, Coleções de Ordem Superior & Fronteiras Estruturadas (AXIOM-0 v1.1.0)

## Metadados de Auditoria

| Campo | Especificação |
| --- | --- |
| ID do Documento | AX-DATA-001 |
| Versão do Toolchain | v1.1.0 (AX-DATA, Ciclo Evolucionário v2.0 AI-First) |
| Data de Emissão | 12/12/2026 |
| Status | CONCLUÍDO & VALIDADO EMPIRICAMENTE ✓ (92/92 Testes Verdes em 111,28s \| 0 Warnings -Werror \| 0 Vazamentos ASan/UBSan/LSan) |
| Gaps Fechados | Gaps 17 e 18 (conforme AX-ADR-001 — ADR-001.1 e ADR-001.2) |
| Governança & Roadmap | AX-GOV-001 \| AX-PLAN-001 |
| Artefatos Companheiros | • AX-DATA-001A_v1.1.0_AXIOM0_Monorepo.zip (297.422 bytes, 104 arquivos, 100% auditados em Inglês)• AX-DATA-001B_v1.1.0_Source_Snapshot_Plaintext.md (1.087.837 bytes, snapshot completo em texto puro para leitura direta por agentes/LLMs) |

## 1. Resumo Executivo

A Fase 13 (release v1.1.0 — AX-DATA) inaugura o Ciclo Evolucionário v2.0 AI-First do AXIOM-0 removendo o teto escalar (int64_t) da ABI e das fronteiras cognitivas/externas. Cápsulas @node agora constroem, manipulam e retornam valores algébricos compostos na Arena Zero-GC (Record aninhados, Union, List, Map, Str e Bytes), executam transformações de ordem superior (MAP, PAR_MAP, FILTER, FOLD) parametrizadas por qualquer @node puro com prova composicional Assume-Guarantee e decodificam saídas neurais estruturadas (OUT: #Record=0.95&gt;) mediante derivação automática de gramáticas .gbnf.

## 2. Arquitetura Implementada (Fechamento dos Gaps 17 e 18)

## 2.1. ABI Algébrica Polimórfica Zero-GC na Arena (Gap 17A)

- Runtime C11 (runtime/axiom_rt.h & axiomc/data/axiom_rt.h): Introdução de ax_val_kind_t, ax_struct_out_t, ax_map_t (ax_map_new, ax_map_put_inplace, ax_map_find_i64), ax_extern_struct_fn_t, códigos de erro AX_ERR_PARSE_SYNTAX (1020) e AX_ERR_KEY_NOT_FOUND (1021), mantendo 100% de compatibilidade binária com ax_invoke_ext_*.

- Codegen C11 & WebAssembly (axiomc/codegen_c.py, axiomc/codegen_wasm.py, axiomc/wasm_vm.py, axiomc/merkle_cache.py): Structs C11 de Record passam a emitir campos realmente tipados (ax_str_t, ax_bytes_t, ax_i64_slice_t, ax_map_t, sub-ax_rec_t, ax_union_t). Novo ponto de entrada ax_invoke_data e método AxiomMerkleCache.invoke_node_structured() retornam estruturas aninhadas sem alocação no heap global. Em WebAssembly 1.0, Map[k: v] e Records são alocados na Arena Linear com paridade bit-a-bit.

## 2.2. Primitivas Totais de String e Bytes (0xE05A–0xE05F, Gap 17B)

- Novos Opcodes L2 e Parser LL(1) (axiomc/lexer_parser.py, axiomc/ir.py, axiomc/gbnf_gen.py):

- LEN (0xE05A / ): comprimento em bytes UTF-8 para Str, elementos para Slice/Bytes/Map.

- SLICE (0xE05B / ): fatiamento seguro com clamping de limites na Arena.

- CONCAT (0xE05C / ): concatenação total para Str, Bytes e Slice na Arena com trap AX_ERR_MEM_BUDGET_EXCEEDED em estouro.

- FIND (0xE05D / ): busca de substring em Str ou lookup de chave em Map (retorna -1 quando ausente).

- PARSE_INT (0xE05E / ): conversão decimal estrita total retornando Union[Ok: Int64, Err: Int64] (detectando sintaxe inválida e overflow de 64 bits sem exceções), exigindo MATCH exaustivo (Ok/Err).

- BYTES_VIEW (0xE05F / ): projeção de janela segura de bytes (ax_bytes_t).

- Round-Trip Sem Perdas: Todos os 6 novos opcodes preservam identidade criptográfica exata no round-trip L0 &lt;-&gt; L1 &lt;-&gt; L2 (ex.: #h_012086f2ca8e).

## 2.3. Coleções Determinísticas de Ordem Superior (#node como Operador, Gap 17C)

- Verificação Estática (axiomc/static_analyzer.py): MAP, PAR_MAP, FILTER e FOLD aceitam qualquer @node puro (CAPS: []), bloqueando estaticamente nós com efeitos (HIGHER_ORDER_PURITY_CHECK), aridade incorreta (HIGHER_ORDER_ARITY_CHECK, 1 argumento para MAP/PAR_MAP/FILTER e 2 para FOLD) e nós inexistentes (HIGHER_ORDER_NODE_CHECK).

- Prova SMT Assume-Guarantee (axiomc/smt_verifier.py): Verifica que cada elemento satisfaz PRE: do @node aplicado (SMT_HIGHER_ORDER_PRE_CHECK com emissão de WITNESS em caso de violação) e propaga suas garantias POST: para o redutor FOLD, além de modelar simbolicamente EQ/LT/GT no domínio [0, 1].

- Paridade C11 === WebAssembly 1.0 + FBIP: Execução in-place zero-copy via liveness estática em C11 e loop call nativo em Wasm 1.0 com resultados bit-a-bit idênticos.

## 2.4. Fronteira @infer Estruturada & GBNF Derivada de Tipo (Gap 18)

- Compilador Automático de Schema para GBNF (axiomc/infer_bridge.py): generate_return_gbnf() converte automaticamente tipos #Record, #Union e #Enum declarados em OUT: de @infer em gramáticas .gbnf estritas para Constrained Decoding em llama.cpp/HTTP local.

- Transporte Multi-Campo & GATE Estruturado (runtime/axiom_rt.h, axiomc/telemetry.py, axiomc/codegen_c.py): ax_infer_res_t transporta até 8 campos escalares + buffer UTF-8 (str_buf) com calibração conservadora de certeza pelo menor exp(logprob) entre os tokens. O GATE valida múltiplos predicados sobre campos (Conf&gt;=0.95 AND risk&lt;=40 AND amount&lt;=10000) antes de promover o Record para Origin:Verified.

- CLI & MCP (15 Ferramentas): Novo subcomando axiom infer-gbnf e 15ª ferramenta MCP axiom_infer_gbnf no servidor persistente axiom mcp.

## 3. Resultados Empíricos de Validação & Showcase

| Dimensão Verificada | Resultado Medido | Status |
| --- | --- | --- |
| Suíte Completa Acumulada (Fases 2 a 13 + Red-Team) | 92 / 92 testes aprovados em 111,28s (0 warnings -Werror) |  |
| Novos Testes da Fase 13 (test_phase13_algebraic_data_suite.py) | 8 / 8 testes aprovados (ABI aninhada, Map, Strings/L2, HO-SMT, Segurança HO, HTTP @infer estruturado, ASan/UBSan, CLI+MCP 15 tools) |  |
| Harness Anti-Slop (evals/run_evals.py) | AXIOM-0 = 100,0% vs Rust = 20,0% vs Python = 0,0% \| pass@2 = 100,0% \| C11 = 100,0% |  |
| Showcase examples/structured_data_infer/run_phase13_showcase.py | Record aninhado [693, 77, 770] + tag='INV:ACME-BR' em 0,1744 ms, Arena 192 / 16.384 B (1,17%), 100,0% FBIP zero-copy |  |
| Paridade C11 Nativo vs WebAssembly 1.0 (Map & Higher-Order) | Map lookups (100, 250, 500, -1) e pipeline PAR_MAP -&gt; FILTER -&gt; FOLD (75 e 390) bit-a-bit idênticos |  |
| Sanitizadores de Memória (500x carga contínua) | 0 erros e 0 leaks sob AddressSanitizer + UndefinedBehaviorSanitizer |  |
| Auditoria Open-Source & Empacotamento | Wheel axiom0-1.1.0-py3-none-any.whl out-of-tree funcional \| 104 arquivos 100% em Inglês |  |

## 4. Conclusão e Próximo Marco

A Fase 13 (v1.1.0 — AX-DATA) cumpre 100% dos critérios de aceite definidos em AX-PLAN-001 e AX-ADR-001. O próximo marco do Ciclo v2.0 AI-First é a Fase 14 (v1.2.0 — AX-SYNTH): composição multi-teoria por cápsula, síntese simbólica de constantes ?const via CEGIS, Fault-Slice causal com auto-pinning de TEST: e diagnóstico zero-overhead !AXIOM-TRAP-TRACE.
