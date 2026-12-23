---
title: Fase 22 (AX-NATIVE-SAFE) — Design e Mapa de Implementação
tier: archive
lang: pt
source: docs/project/auditoria-fase22/AX-PHASE22-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase22/ax-phase22-000-design/index.html
---

# Fase 22 (AX-NATIVE-SAFE) — Design e Mapa de Implementação

Status: `READY_FOR_REAUDIT` ao final desta fase. Promoção somente após validação por outro modelo (prompt ao final). Baseline: `ca85787` (Fase 21 `CLOSED_VERIFIED`).

## IDs alocados (AX-PLAN-001 §9/§10, auditoria AXIOM-0 v2.0.0)

| ID | Defeito | Correção |
| --- | --- | --- |
| P0-01 | Verificador intervalar aprova POST falso (intervalo top pula a checagem; INV nunca checado) | POST/INV só aprovam se decididos pelo intervalo (`INTERVAL_VERIFIED`); forma não suportada = não decidido = rejeita |
| P0-02 | Parser trunca em silêncio (9º POST, linha&gt;255, header `v9.9 @bogus` aceito, decls ignorados) | Toda truncagem/overflow de array vira erro de sintaxe; header validado (versão `v0.1`, profile da tabela); decls fora do subset registrados p/ gate rc=2 |
| P0-07 | Corrupção de memória (encoder 64KB fixo, labels x86 sem bound, `SYSV_REGS[7]`, recursão mútua sem fuel) | Buffer dinâmico `ax_buf_t` no encoder L0; bounds em labels/fixups x86 e em palavras AArch64 (erro, nunca truncar); args SysV máx. 6 no gate; fuel decrementa em todo CALL + profundidade máx. 64 no avaliador; ciclo no grafo = rc=2 no gate |
| P1-03 (C11) | Literais clampados (`strtoll` sem ERANGE), `INT64_MIN` executa como `+1`, overflow decimal com UB | `ax_parse_scaled_lit` estrito via `unsigned __int128`: fora de `[−2^63, 2^63−1]` → `ok=false` (nunca clamp) |
| P1-07 | Aceita UTF-8 inválido e NUL (até `PROVED` com hash vazio) | Leitura com comprimento: NUL, UTF-8 inválido (RFC 3629 estrito) e &gt;256KB rejeitados antes do parse |
| P1-08 | Injeção em JSON de recibo e em GPU gerado (nome cru) | Validação de identificadores no parser (`#nome`, params, regs) + escape JSON no recibo + sanitização de identificadores GPU |
| P1-13 | Sem taint/GATE/cap-allow no nativo: qualquer CAPS autoriza qualquer op | Subset exclui `@cap`/calls efetivos no nativo (rc=2); lado Python C11 já é fail-closed 1007 sem handler (F20, conferido) — documentado na matriz |
| P2-03 | `payload[8192]` do hash sem checar `off` (underflow) | Canon/hash com checagem de espaço em cada `snprintf` (retorno &lt;0 ou truncado → erro); buffer do payload com guarda |
| P2-04 | AArch64 descarta instruções além de 2048 palavras em silêncio | Flag de overflow: excedeu → `build` falha rc=1 (nunca ELF truncado silencioso) |
| P2-07 | Divergências menores (`;` em string, `*` em VAL/PRE) | `;` dentro de literal string não é mais token proibido; VAL com `*`/`a*b` já desugara no hash canon — paridade de veredito é o gate: fora do subset, rc=2 em vez de aceitar calado |
| RT-03 | Overflow assinado UBSan na propagação intervalar (INT64_MAX) | Aritmética intervalar em `__int128` com saturação `±10^12` |
| RT-04 | `-O1 -Werror` quebra (format-truncation) | Corrigir os `snprintf` apontados (buffers dimensionados p/ saída máxima provada); compilar limpo sem `-Wno-error` |
| RT-05 | Stack-overflow ASan em recursão (ver P0-07) | Gate de ciclo + profundidade ≤64 no avaliador |

## Subset nativo (resumo; normativo em `docs/native-subset-matrix.md`)

- Gate por comando: `check`/`build`/`run` aplicam o gate de subset (rc=2 `UNSUPPORTED_IN_NATIVE_SUBSET: <motivo>`). `hash`/`transcode` não emitem veredito e seguem sem gate (só endurecimento de parser). Desconhecido ≠ proibido silencioso: opcode conhecido do Python mas fora do nativo vira `OP_UNSUPPORTED` registrado (rc=2 no gate); opcode realmente desconhecido continua erro de sintaxe rc=1.

- Declarações: só `@node` + header. `@type/@cap/@extern/@infer/ ?hole/@fill/@import/@equiv` presentes = fora do subset.

- Opcodes suportados: CONST, VAL, ADD, SUB, MUL, DIV, EQ, LT, GT, BAND, BOR, BXOR, BNOT, SHL, SHR, DADD, DSUB, DMUL, DDIV, GUARD, LOOP, CALL (alvo `#node` interno).

- Tipos: Int64, UInt8/32/64, Decimal escalado. Fora: Float32/64, Str, Bytes, Stream/Task/Persist, Record/Union/List/Map.

- Performas: ≤8 params declarados (parser), ≤6 args efetivos em CALL/params p/ build/run (registradores SysV), CAPS vazio, CALL só p/ `#node` interno, grafo de chamadas acíclico, tier SMT_PROVED (ou omitido) para `check`; `RUNTIME_CHECKED`/FUZZ_* = fora do subset de `check` (não decidível por intervalo).

- LOOP é suportado em build/run (avaliador com fuel); em `check`, POST/INV sobre variáveis de loop não são decididos pelo intervalo → rejeitados como não decididos (fail-closed), sem mascarar como provados.

## Fuzz

`tests/test_native_subset_matrix.py` inclui fuzz determinístico (semente fixa) com ≥5.000 vetores mutados (flips, truncamentos, inserções) contra o binário ASan/UBSan: todo vetor deve terminar em rc∈{0,1,2} sem texto de sanitizer e sem timeout.
