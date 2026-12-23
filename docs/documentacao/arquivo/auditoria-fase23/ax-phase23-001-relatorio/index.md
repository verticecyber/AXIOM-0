---
title: Relatório Técnico — Fase 23 (AX-BACKEND-PARITY) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase23/AX-PHASE23-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase23/ax-phase23-001-relatorio/index.html
---

# Relatório Técnico — Fase 23 (AX-BACKEND-PARITY) — `READY_FOR_REAUDIT`

Baseline: `2020de7` (Fase 22 `CLOSED_VERIFIED`), sobre `71eab72`. Status final: `READY_FOR_REAUDIT` — não promovido. Promoção somente após validação por outro modelo (`PROMPT_VALIDACAO_F23.md`). Design: `AX-PHASE23-000_DESIGN.md`. Ambiente: WSL/ext4, `.venv` do repo, z3 4.13.4, cryptography 44.0.0.

## 1. Mapa ID → correção → evidência executada

| ID | Correção | Evidência |
| --- | --- | --- |
| P0-18 | Guards de overflow Int64 em `codegen_wasm` (ADD/SUB/MUL de instrução e de expressão, DADD/DSUB): trap `(1,1005)` idêntico ao C11; DIV já guardava `INT64_MIN/-1` | Matriz `test_P0_18` verde; suíte F23 tabela de extremos |
| P0-19 | AArch64: slots SP-relativos unsigned scale12 (sem wrap simm9, sem cap de frame 240), frame dimensionado aos slots, guardas &gt;8 params/args | Matriz `test_P0_19` verde (40 registradores sem `STUR +248`); suíte Fase 16 verde |
| P0-20 | WGSL: tipos 64-bit (`i64`/`u64`/`f64`, nada de `array<i32>` p/ Int64), `ax_fuel` sempre declarado; CUDA idem no fuel | Matriz `test_P0_20` verde; suíte Fase 16 GPU verde |
| P1-16 | Aridade estrita: `invoke_node`/`invoke_node_structured` (cache) e `WasmVM.invoke` validam a contagem exata de escalares (Union/Enum = 2 slots) com `ValueError` antes de executar; x86_64 rejeita &gt;6 params/args em qualquer nó; parse de argv com detecção de overflow → trap 1005 (nunca wrap) | Suíte F23 `test_arity_contract_all_backends`; suítes F6/F8 verdes após correção da fórmula Union |
| P1-19 | DDIV/DMUL x86_64 exatos em 128 bits (`mul`/`div` unsigned em magnitudes + range-check); DMUL Wasm exato via `mul128` em limbs + divisão pela escala | Suíte F23: DMUL fronteiras `INT64_MAX×101`→trap, `INT64_MIN×100`→valor, conferidos nas 3 vias executáveis |
| P2-08 | `AxiomWasmVM`: `DIV_U`/`REM_S`/`REM_U`/`SHR_S`/comparações unsigned implementados; traps de divisão (1006/1005) e step budget (1013) convertidos em resultado tipado via `WasmTrapError.err_code`; branches x86 já eram rel32 | Suíte F23 (extremos nos dois sentidos de sinal/shift) + suíte Fase 14 verde |
| Oráculo | `axiomc/semantic_oracle.py` novo: interpretador independente da Spec (só compartilha parser/AST), traps idênticos ao runtime, fuel por CALL + profundidade ≤64, LOOP com fuel | `fuel_accumulator`: 55 em n=10, trap 1013 em n=60 — igual aos backends |

## 2. Fuzz diferencial 4-vias

`tests/adversarial/test_phase23_backend_parity_suite.py`:

- Tabela de extremos:cross de pool de 12 valores fronteira (`0, ±1, ±2, ±100, ±2^31, 3037000499, INT64_MAX, INT64_MIN`) para ADD/SUB/MUL/DIV/EQ/LT/GT/BAND/BOR/BXOR/SHL/SHR (144 pares/op), BNOT unitário e DADD/DSUB/DMUL/DDIV em `Decimal<2>` (pool escalada) — &gt;1.700 casos.

- Gerados: 2.000 programas/nós com corpos de 1–5 instruções (aritmética + DIV guardado), PRE limitado p/ SMT, operandos de runtime sorteados entre pequenos e extremos.

- LOOP/CALL: soma com INV/DECREASES (forma do `fuel_accumulator`) e cadeia A→B→C, conferidos nas 4 vias.

- Comparação: `(tag, err)` exatos em todas as vias; `val` exato em sucesso. Em trap, o `val` de detalhe diverge por convenção legítima (x86_64 ELF = 0; C11/Wasm = índice do GUARD) — o harness compara `(tag, err)` nesses casos.

- Perna C11 do fuzz compila o módulo direto (`generate_c11_module` + gcc, sem gate SMT) para medir paridade de execução, não tempos de prova QF_BV (multiplicação limitada estoura o timeout de 2s do Z3 em escala); o caminho governado com SMT segue coberto pela matriz e suítes anteriores. Retry de `UNKNOWN_TIMEOUT` só no leg do cache.

## 3. Adaptações de teste (transparência)

- Matriz: removidos os 3 `@expectedFailure` da F23; P0-18 com PRE limitado (setup) para o gate SMT da F19 aprovar o programa — asserções intactas, runtime segue nos extremos de Int64.

- Nenhuma asserção enfraquecida nas suítes legadas; a fórmula de aridade do cache precisou contar Union/Enum como 2 slots (convenção C11 pré-existente), corrigida após regressão aparecer na F6/F8.

## 4. Números brutos (execução desta entrega)

```
Matriz F23 (P0-18/P0-19/P0-20):          Ran 3 tests   OK
Suíte test_phase23_backend_parity_suite: Ran 6 tests   OK (~100s)
Suíte completa (discover -s tests):      Ran 265 tests OK
                                         (expected failures=7)
``` Divergência única documentada: DDIV no Wasm com intermediário `a*10^S` fora de Int64 mas quociente final dentro (ex.: `a=INT64_MAX, b=100, S=2`) → Wasm trap `(1,1005)` conservador; C11/x86_64/oráculo devolvem o valor exato. O harness da suíte exige exatamente esse comportamento nas duas direções.

## 5. Limitações declaradas

- Execução AArch64/WGSL/CUDA não reivindicada (sem qemu/naga/nvcc no ambiente): as correções são de codegen (slots, tipos, fuel, guards emitidos), com paridade executável coberta só onde há host real (C11, WasmVM, x86_64 ELF).

- DDIV Wasm conservador no intermediário (seção 4) — fail-closed, nunca valor errado.

- Oráculo cobre o subset executável dos corpora (sem @cap/@extern/@infer/holes e sem opcodes não suportados); fora dele levanta `OracleUnsupported` em vez de chutar semântica.

- Emissores de alvo único (AArch64/Wasm/GPU) continuam single-node com rejeição rc=2 p/ multi-node (gate da F22); o x86_64 cobre multi-nó.

- Timeouts SMT em multiplicação limitada seguem classe de flake conhecida sob carga (declarada já na R1 da F22); o fuzz não depende deles pela perna direta.
