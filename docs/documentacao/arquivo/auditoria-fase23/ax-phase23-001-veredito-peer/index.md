---
title: Veredito Peer — Fase 23 (AX-BACKEND-PARITY) — APROVADA
tier: archive
lang: pt
source: docs/project/auditoria-fase23/AX-PHASE23-001_VEREDITO_PEER.md
html: documentacao/arquivo/auditoria-fase23/ax-phase23-001-veredito-peer/index.html
---

# Veredito Peer — Fase 23 (AX-BACKEND-PARITY) — APROVADA

Arquivado em 2026-12-14 a partir do veredito de re-auditoria peer independente (executor: Muse Ember; o auditor não escreveu o código). HEAD auditado: `3d034100d2c67186ee43d8aeffbb4e61ef1aa771` (sobre `2020de7`, F22 fechada). Ambiente: Python 3.12.3, z3 4.13.4, cryptography 44.0.0, gcc 13.3.0; venv zerado com `--require-hashes` (instalou). Auditor não editou nem commitou. Autorização explícita do dono para executar o clone registrada em 2026-12-14.

VEREDITO FINAL: APROVADA — recomendada `CLOSED_VERIFIED`, liberando a Fase 24.

## Números brutos (reexecutados, confiança zero)

- Matriz congelada: 34 OK, 7 expected failures (F24/F25), 14,9s. Diff da matriz: só saem os 3 `@expectedFailure` da F23; P0-18 ganhou PRE limitado como setup, asserções intactas, runtime nos extremos.

- Suíte F23 `test_phase23_backend_parity_suite`: 6/6 OK, 128,6s.

- Suíte completa: exit 0 em 8m04s, 265 testes descobertos pelo loader, 7 `@expectedFailure` restantes (o tail do auditor cortou a linha `Ran/OK` do unittest; contagem conferida via loader + grep).

- Regressões: F21 15/15 OK; F22 `test_native_subset_matrix` 17/17 OK.

- Fuzz diferencial próprio do auditor: semente 20261223, 600 casos 4-vias, 0 divergências.

## PoCs próprios (634 casos, variantes fora do roteiro)

- Overflow 4 vias: ADD/SUB/MUL/DIV fronteiras (`INT64_MAX+1`, `INT64_MIN−1`, `INT64_MIN×−1`, `3037000500²`, `INT64_MIN/-1`, div/0) e `VAL` expressão (`a+b`, `-a` com `INT64_MIN`, `a*b`, `a-b`) — `(tag,err,val)` idênticos Oráculo≡C11≡Wasm≡x86_64.

- SHR lógico @systems: `SHR[-8,1]`, `SHR[INT64_MIN,63]`; shift 64 e −1 ⇒ `(1,1015)` nas 4 vias; SHL fronteira idem.

- Decimal @finance escalas 0/2/4/6: DMUL/DDIV extremos, divisor negativo, `INT64_MIN/-1`, div/0. Ex.: DMUL s6 `INT64_MIN×1000000` = valor exato nas 4 vias; DMUL s6 `INT64_MAX×1000001` trap 1005 nas 4.

- Divergência DDIV-Wasm julgada: fail-closed documentado, não paridade quebrada. Testada nas duas direções e em escalas 2/4/6: quando o intermediário `a*10^S` estoura mas o quociente cabe, Wasm trap `(1,1005)` e C11/x86/oráculo devolvem o valor exato (ex. s6 `DDIV[INT64_MAX,1000000]`: exato `INT64_MAX`, Wasm trap). Nunca valor errado no Wasm; nunca trap espúrio nas outras vias; quando o quociente também estoura, todas trapam 1005. Aceita como ressalva registrada, não bloqueio.

- Aridade: cache e WasmVM com 0/1/3 args para nó de 2 ⇒ `ValueError` de aridade antes de executar; x86_64 com 7 params rejeita no codegen; ELF com argv `99999999999999999999` e negativo extremo ⇒ `ERR err=1005`, sem wrap.

- AArch64: 40/100/300 registradores geram ELF, offsets unsigned scale12 máximos 320/800/2400, sem wrap simm9. Não executado (sem qemu) — codegen por construção.

- GPU: WGSL/CUDA para Int64/UInt64/Float64/Decimal&lt;2&gt;: `ax_fuel` declarado, nenhum `array<i32>` para 64 bits. Não executado (sem naga/nvcc).

- VM traps tipados: DIV/0 → `(1,1006)`, `INT64_MIN/-1` → `(1,1005)`, sem exceção crua.

- Oráculo independente: imports só parser/AST (`ast_nodes`, `ir._split_top_level_commas`) + stdlib; aritmética exata própria, nenhum backend importado.

## Observação não bloqueante

Parse de argv do ELF x86_64 não-numérico é leniente pré-existente: `abc`→0, `12abc`→12, `5.5`→5 (hex `0x10`→16 é intencional). Fora do critério do prompt (overflow de argv, que trapa 1005 corretamente); registrar como endurecimento futuro, não bloqueia P1-16.

## Veredito por ID

P0-18 APROVADA · P0-19 APROVADA · P0-20 APROVADA · P1-16 APROVADA · P1-19 APROVADA · P2-08 APROVADA · oráculo+fuzz APROVADA.

## Limitações desta auditoria (declaradas)

- AArch64/WGSL/CUDA não executados (sem qemu/naga/nvcc); paridade executável é C11≡Wasm≡x86_64≡oráculo.

- DDIV-Wasm conservador aceito como divergência declarada.

- Mesma família de modelo executor/auditor: independência de processo e execução, confirmação cross-family desejável como nota.

## Promoção

Fase 23 promovida a `CLOSED_VERIFIED` com base neste veredito (2026-12-14, sobre `3d03410`). Fase 24 (`AX-PROTO-ZERO-TRUST`) liberada.
