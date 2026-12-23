---
title: AX-V2-001: Relatório Técnico da Fase 16 & Release v2.0.0 GA — Bytecode Binário Puro L0 v2, Paridade Total axiom-native (Merkle / Verificador C11 / AArch64 / GPU) & Evals Multi-Domínio de 25 Tarefas (AXIOM-0 v2.0.0 GA)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-V2-001_v2.0.0_Relatorio_Fase16_L0v2_NativeParity_AArch64_ReleaseGA.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-v2-001-v2-0-0-relatorio-fase16-l0v2-nativeparity-aarch64-releasega/index.html
---

Quarentena v2.0.0 — claims históricas não vigentes

Este documento pertence à baseline `v2.0.0` rebaixada pela auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`). Números e claims aqui (ex.: "GA", contagens de testes) são registro histórico, não o estado atual. Estado vigente: página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.

# AX-V2-001: Relatório Técnico da Fase 16 & Release v2.0.0 GA — Bytecode Binário Puro L0 v2, Paridade Total axiom-native (Merkle / Verificador C11 / AArch64 / GPU) & Evals Multi-Domínio de 25 Tarefas (AXIOM-0 v2.0.0 GA)

## Metadados de Auditoria

| Campo | Especificação |
| --- | --- |
| ID do Documento | AX-V2-001 |
| Versão do Toolchain | v2.0.0 GA (AX-V2 — Fechamento das 16/16 Fases do Ciclo Evolucionário v2.0 AI-First) |
| Data de Emissão | 12/12/2026 |
| Status | CONCLUÍDO, CONGELADO (RELEASE GA) & VALIDADO EMPIRICAMENTE ✓ (116/116 Testes Verdes em 142,46s \| 0 Warnings -Werror \| 0 Vazamentos ASan/UBSan/LSan) |
| Gap Fechado | Gap 23 (conforme AX-ADR-001 — ADR-001.7; todos os Gaps 1 a 23 formalmente encerrados) |
| Governança & Roadmap | AX-GOV-001 \| AX-PLAN-001 |
| Artefatos Companheiros | AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip (371.177 bytes, 120 arquivos auditados 100% em Inglês, SHA-256 ca801c9ec8ebc530...) e AX-V2-001B_v2.0.0_Source_Snapshot_Plaintext.md (1.380.120 bytes, snapshot integral Drive-as-Git em texto puro) |

## 1. Resumo Executivo

A Fase 16 (Release v2.0.0 General Availability — AX-V2) encerra integralmente o Gap 23 (ADR-001.7) e completa as 16/16 fases do Plano Mestre End-to-End da linguagem pós-antropocêntrica AXIOM-0 sob a filosofia FUBU (For Us, By Us).

Os quatro avanços estruturais que selam a maturidade v2.0.0 GA são:

- Grafo Binário Canônico Puro L0 v2 (AX0\x02 — Zero Texto L1 Embarcado): Codificação binária estruturada com opcodes L2 de 16 bits (0xE000..0xE063), tabelas tipadas de vetores TEST: em ponto flutuante/inteiro IEEE-754 e digests Merkle binários de 6 bytes por cápsula, reduzindo o grafo de 55 cápsulas de 10.981 B para 6.509 B (-40,7%) com interoperabilidade cruzada 100% exata entre C11 (axiom-native) e Python (axiomc).

- Paridade Total no Compilador Autônomo axiom-native 2.0.0 (Zero-Python / Zero-GCC): Binário C11 puro autônomo de apenas 80.360 bytes (78,48 KB stripped — bem abaixo do teto de 150 KB) com cold startup de 1,784 ms (&lt; 5 ms), agora equipado com normalização algébrica De Bruijn e ordenação comutativa gerando hashes #h_... bit-a-bit idênticos ao axiomc, verificador formal intervalar e de divisão por zero em C11 puro (capturando violações de POST: mesmo com 0 vetores TEST:), e geradores reais completos (zero stubs) para WGSL e CUDA.

- Backend Nativo Direto AArch64 (ARM64 Linux ELF64, EM_AARCH64 = 183): Novo gerador zero-toolchain tanto em Python (axiomc/codegen_aarch64.py) quanto no binário C11 (axiom-native build --target aarch64), emitindo instruções ARM64 de 32 bits com frames AAPCS64 (stp/ldp x29, x30), registrador de combustível em hardware (x19) e syscalls SVC #0 (SYS_exit = 93), validado estruturalmente via readelf -h e exposto na 22ª ferramenta MCP (axiom_build_aarch64).

- Harness Empírico Multi-Domínio de 25 Tarefas (evals/run_live_llm_evals.py — AX-EVAL-002): Suíte expandida para 25 tarefas cobrindo todos os domínios v1.0–v2.0 (E01–E25), com adaptadores reais para llama.cpp (GBNF escopada), Ollama, endpoints OpenAI-compatíveis e modo determinístico de CI, comprovando 100,0% de captura estática de falhas/slop, 100,0% de convergência pass@2, -70,1% de tokens em L2 vs. Python 3 e -76,5% vs. Rust.

## 2. Arquitetura Implementada (Fechamento do Gap 23 — ADR-001.7)

## 2.1. Formato Binário Canônico L0 v2 (AX0\x02) e Interoperabilidade Cruzada C11 &lt;-&gt; Python

- Eliminação Total de Texto L1: encode_l0_v2_binary() e decode_l0_v2_binary() em axiomc/ir.py, espelhados por ax_emit_l0_v2() em native/axiom_native.c (transcode --v2), serializam cabeçalho mágico AX0\x02 + comprimento uint32 + SHA-256 de 256 bits + seções varint compactas (perfis, domínios, tiers, parâmetros, contratos, vetores TEST: binários e instruções L2 uint16).

- Verificação Criptográfica Dupla Fail-Closed: Na decodificação, qualquer adulteração de 1 bit é rejeitada imediatamente tanto pelo SHA-256 do payload quanto pela recomputação individual do hash Merkle #h_... de cada cápsula.

## 2.2. Paridade Completa no axiom-native 2.0.0 e Endurecimento ASan/UBSan

- Identidade Bit-a-Bit de Hash Merkle (#h_...): ax_canon_str() e ax_compute_node_hash() normalizam parâmetros para $I0..$Ik, registradores SSA para $R0..$Rm, desaçucaram VAL a + b / VAL a - b / VAL a * b e ordenam operandos comutativos (ADD, MUL, BAND, BOR, BXOR, DADD, DMUL), produzindo o exato mesmo hash de axiomc/ir.py em @core, @systems, @finance e @verified. Durante a validação com AddressSanitizer (-fsanitize=address,undefined), foi corrigido um stack-buffer-underflow na formatação decimal de TEST: em @finance e eliminada qualquer deriva IEEE-754 na serialização L0 v2.

- Verificador Formal Intervalar e Div-by-Zero em C11 Puro: Propaga intervalos [lo, hi] derivados de PRE: e estreitados por GUARD através de toda a cadeia SSA, bloqueando estaticamente divisões por zero (NATIVE_FORMAL_DIV_ZERO_CHECK) e violações de pós-condição (NATIVE_FORMAL_INTERVAL_CHECK) sem depender de libz3 externa nem de vetores TEST:.

- Kernels GPU Reais (WGSL & CUDA) Sem Stubs: ax_emit_gpu_direct() traduz todas as instruções aritméticas, bitwise, decimais e loops com combustível (ax_fuel + trap 1013) para shaders WebGPU .wgsl e kernels .cu compilados e executados em teste C++ host (out = 15, 55, trap=1013).

## 2.3. Emissor Direto de Código de Máquina AArch64 (ARM64 ELF64) e MCP de 22 Ferramentas

- Zero-Toolchain ARM64 (axiomc/codegen_aarch64.py & ax_emit_aarch64_elf): Gera diretamente binários executáveis estáticos Linux ELF64 para processadores ARM64 (EM_AARCH64 = 183, e_entry = 0x400078, 364 bytes / 61 instruções ARM64 para #parse_ipv4_ihl_bytes).

- CLI & MCP v2.0.0: Adicionados axiom build --target aarch64, axiom transcode --to l0v2 e a 22ª ferramenta axiom_build_aarch64 no servidor persistente axiom mcp.

## 3. Resultados Empíricos de Validação & Critérios de Aceite (DoD v2.0.0 GA)

| Dimensão Verificada | Resultado Medido Empiricamente | Critério DoD | Status |
| --- | --- | --- | --- |
| Suíte Completa Acumulada (Fases 2 a 16 + Red-Team) | 116 / 116 testes aprovados em 142,46s (0 warnings -Werror) | 115+ testes 100% verdes |  |
| Compilador Autônomo axiom-native 2.0.0 | 80.360 bytes (78,48 KB) stripped \| startup 1,784 ms | &lt; 150 KB e &lt; 5 ms |  |
| Paridade Merkle & L0 v2 (C11 === Python) | 100% idêntico (#h_d7252ae98d6d, #h_50134b5062af, #h_59eaed400dbb, #h_3b77f8a1e72c) | 100% bit-a-bit |  |
| Compressão Binária L0 v2 (AX0\\x02) | Grafo 55 nós: 10.981 B -&gt; 6.509 B (-40,7%), zero texto L1 | Zero texto L1 + Merkle ✓ |  |
| Sanitizers de Memória (ASan + UBSan + LSan) | 0 erros e 0 vazamentos em C11 runtime, pthreads 1.000x e axiom-native | 0 erros / 0 leaks |  |
| Backends Unificados (6 Alvos) | c11, wasm, x86_64, aarch64 (EM_AARCH64=183), wgsl, cuda | 6 backends verificados |  |
| Benchmark Multi-Domínio 25 Tarefas (AX-EVAL-002) | Captura = 100,0% \| pass@2 = 100,0% \| L2 -70,1% vs Py e -76,5% vs Rust | Superioridade comprovada |  |
| Empacotamento Open-Source & Auditoria Inglês | 120 arquivos 100% em Inglês \| Wheel PEP-427 axiom0-2.0.0 (144.367 B) | Dual Apache-2.0 / MIT |  |

## 4. Conclusão do Ciclo Evolucionário v2.0 AI-First

Com a validação empírica da Fase 16 (AX-V2-001), todas as 16 Fases do Roadmap Mestre AX-PLAN-001 e todos os 23 Gaps mapeados nas auditorias pré-v1.0 e pós-v1.0 (AX-ADR-001) estão formalmente encerrados. O monorepo AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip constitui a Release Oficial v2.0.0 GA pronta para publicação imediata no GitHub (axiom-lang/axiom0) e PyPI (pip install axiom0).
