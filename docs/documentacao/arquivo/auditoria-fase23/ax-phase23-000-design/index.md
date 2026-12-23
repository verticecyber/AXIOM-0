---
title: Fase 23 (AX-BACKEND-PARITY) — Design e Mapa de Implementação
tier: archive
lang: pt
source: docs/project/auditoria-fase23/AX-PHASE23-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase23/ax-phase23-000-design/index.html
---

# Fase 23 (AX-BACKEND-PARITY) — Design e Mapa de Implementação

Status: `READY_FOR_REAUDIT` ao final. Promoção somente após validação por outro modelo. Baseline: `2020de7` (F22 fechada).

## IDs (AX-PLAN-001 §10.7 + matriz congelada)

| ID | Defeito | Correção |
| --- | --- | --- |
| P0-18 | Wasm wrap em overflow onde C11/x86 trapam 1005 | Guardas de overflow em `codegen_wasm` para ADD/SUB/MUL (expr e statement), DADD/DSUB, DMUL exato via mul128, DDIV com guarda de scaling; DIV já guardava `INT64_MIN/-1` |
| P0-19 | AArch64: slots STUR simm9 envolvem p/ +248 (frame do chamador), `_start` ignora argv | Endereçamento SP-relativo unsigned scale12 (frame real dimensionado, sem cap 240); &gt;8 params/args rejeitado no codegen. Execução AArch64 segue experimental/bloqueada (sem qemu no ambiente) — paridade de execução não é reivindicada |
| P0-20 | WGSL trunca Int64→i32 calado; CUDA UB em overflow/shift; `ax_fuel` não declarado sem Steps | WGSL: Int64→i64, UInt64→u64, Float64→f64 (sem array p/ Int64); fuel sempre declarado quando LOOP presente. Execução GPU segue experimental/bloqueada (sem naga/nvcc) |
| P1-16 | Aridade divergente/insegura: C11 lê OOB do array ctypes, Wasm `IndexError` cru, x86 parse com wrap, &gt;6 params inconsistente | Contrato único de aridade nos pontos de entrada Python (`invoke_node`, `invoke_node_structured`, `WasmVM.invoke`): contagem exata de escalares, `ValueError` antes de executar; x86_64 codegen rejeita &gt;6 params/args em qualquer nó; parse de argv com detecção de overflow → trap 1005, nunca wrap |
| P1-19 | DDIV x86 sem checagem no scaling (≠ C11 `__int128`); SHR lógico consistente com a Spec (só observação) | DDIV/DMUL x86 exatos em 128 bits (mul/div unsigned em magnitudes + range-check 1005); SHR permanece lógico conforme Spec §2.2 |
| P2-08 | Wasm DDIV pode gerar trap de host não convertido; alcance de branch ARM/x86 sem checagem | `WasmVM`: traps de divisão (1006/1005) e step budget (1013) convertidos em resultado de erro tipado; OOB/unsupported continuam propagando (bug de VM/codegen deve ser ruidoso). Branches x86 já são rel32 via fixups (alcance ±2GB inatingível sob limites do parser) — documentado |

## Oráculo semântico (`axiomc/semantic_oracle.py`)

Interpretador independente sobre `ProgramAST` (compartilha só parser/AST): eval por instrução com traps `(tag, err)` idênticos ao runtime (`1005` overflow, `1006` div0, `1015` shift OOB, `1001` guard, `1013` fuel/depth, `1007` cap/effectful fora do subset → `OracleUnsupported`). Aritmética em inteiros Python exatos com checagem de faixa `[−2^63, 2^63−1]`; SHL wrap mod 2^W; SHR lógico; DMUL/DDIV exatos em 128 bits via bigint; LOOP com fuel por iteração; CALL com fuel por salto + profundidade ≤64. Retorna `(tag, err, val)` com `val` na interpretação signed64.

## Fuzz diferencial 4-vias

`tests/adversarial/test_phase23_backend_parity_suite.py`:

- Tabela de extremos (&gt;1.000 casos): ops aritméticas × operandos fronteira (`INT64_MIN/MAX`, ±1, 0, ±10^6, potências de 2) agrupados em programas multi-nós; compara Oráculo ≡ C11 (cache) ≡ Wasm (VM) ≡ x86_64 ELF (py emitter, executado). Divergência documentada única: DDIV no Wasm com intermediário `a*10^S` fora de Int64 mas quociente final dentro → Wasm trap 1005 conservador (MVP sem i128); nesses casos o harness exige trap no Wasm e valor exato nas outras vias.

- Gerados (≥2.000 casos, semente fixa): programas aleatórios SMT-provavéis (PRE limitado + GUARDs) em lotes de 20 nós/programa (100 builds C11), operandos de runtime incluindo extremos.

## Limites declarados

- Execução AArch64/WGSL/CUDA não reivindicada (sem qemu/naga/nvcc no ambiente): correções são de codegen (slots, tipos, fuel, guards emitidos), com paridade de execução coberta só onde há host real (C11, WasmVM, x86_64 ELF).

- DDIV Wasm conservador no intermediário (acima).

- Oráculo cobre o subset suportado pelo parser nativo da F22 (sem @cap/@extern/@infer/holes nos corpora de fuzz).
