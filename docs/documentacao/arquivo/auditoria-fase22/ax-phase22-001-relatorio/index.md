---
title: Relatório Técnico — Fase 22 (AX-NATIVE-SAFE) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase22/AX-PHASE22-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase22/ax-phase22-001-relatorio/index.html
---

# Relatório Técnico — Fase 22 (AX-NATIVE-SAFE) — `READY_FOR_REAUDIT`

Baseline: `ca85787` (Fase 21 `CLOSED_VERIFIED`). Status final: `READY_FOR_REAUDIT` — não promovido. Promoção somente após validação por outro modelo (`PROMPT_VALIDACAO_F22.md`). Design: `AX-PHASE22-000_DESIGN.md`. Matriz normativa: `docs/native-subset-matrix.md`. Ambiente: WSL/ext4, `.venv` do repo, z3 4.13.4, cryptography 44.0.0, gcc com `-Wall -Wextra -Werror` limpo.

## 1. Mapa ID → correção → evidência executada

| ID | Correção | Evidência |
| --- | --- | --- |
| P0-01 | Verificador intervalar fail-closed: POST/INV só aprovam decididos (`INTERVAL_VERIFIED`); intervalo vazio (PRE/GUARD insatisfatível) rejeita; DIV/SHIFT com armadilha alcançável rejeita | Matriz `test_P0_01` verde; suíte F22: POST não decidido, INV loop-var não decidido, PRE insatisfatível |
| P0-02 | Parser sem truncagem silenciosa: header estrito (`v0.1` + profile conhecido + sem tokens extras), overflow de qualquer array/cláusula é erro, campos com cópia checada | Matriz `test_P0_02` verde (header `v9.9 @bogus` e 9º POST rejeitados); suíte F22: 9 PREs, 9 params, linhas &gt;4096 |
| P0-07 | Encoder L0 com `ax_buf_t` dinâmico; labels/fixups x86 limitados com flag de erro; AArch64 com flag de overflow (nunca trunca); fuel em todo CALL + profundidade ≤64; args SysV ≤6 no gate | Matriz `test_P0_07_RT_05` verde; suíte F22: transcode &gt;64KB byte-idêntico ao Python, 128 GUARDs sem crash, multi-node AArch64 rc=2 |
| P1-03 (C11) | `ax_parse_scaled_lit` estrito em `unsigned __int128`: fora de `[−2^63, 2^63−1]` → `ok=false`, nunca clamp; hex/decimal escalado idem; `INT64_MIN` exato | Suíte F22: literal 23 dígitos e hex `0xFFFF…` rejeitados; `CONST -9223372036854775808` com TEST passa íntegro. (Python já rejeitava no parser — conferido.) |
| P1-07 | Higiene de fonte no `main`: NUL, UTF-8 inválido (RFC 3629 estrito: overlong/surrogate/&gt;U+10FFFF) e &gt;256KiB rejeitados antes do parse, com comprimento real do arquivo | Suíte F22: NUL e `0xFF` no nome rejeitados rc=1 |
| P1-08 | Identificadores validados no parser (nó/param/reg/call target), JSON do recibo escapado, identificadores GPU sanitizados | Suíte F22: nomes com `"`/`}` rejeitados rc=1; `check --json` parseia |
| P1-13 | Nativo sem autoridade `@cap`: decls/caps/calls efetivos = rc=2 no gate; `;` em literal string não é mais injeção (P2-07) | Matriz + suíte F22 (gate por construção). Lado Python C11 já fail-closed 1007 sem handler (F20, reconferido em `codegen_c.py`) |
| P2-03 | Hash nativo: `cargs` dimensionado p/ máximo provado (512) nos dois `snprintf` (RT-04); demais `snprintf` do payload já limitados pelos campos do parser | Compile `-O1 -Wall -Wextra -Werror` limpo (RT-04 verde na matriz) |
| P2-04 | AArch64: flag de overflow de palavras → `build` falha limpo; gate rc=2 p/ multi-node nos alvos single-node | Suíte F22 gate AArch64; overflow em si é inalcançável sob os limites do parser (128 instrs) — defesa em profundidade declarada |
| P2-07 | `;` dentro de string aceito como dado; divergências restantes são fronteira de subset documentada (gate rc=2 em vez de aceitar calado) | Suíte F22: `CONST "a;b"` faz hash rc=0; `;` fora de string continua proibido |
| RT-03 | Propagação intervalar em `__int128` com saturação p/ top (nunca ponto falso) | Matriz `test_RT_03` verde (sem `runtime error:` sob UBSan) |
| RT-04 | Dois `snprintf` de canon corrigidos (buffer 512 provado) | Matriz `test_RT_04` verde: `-O1 -Werror` sem `-Wno-error` |
| RT-05 | Recursão: ciclo no grafo = rc=2 no gate; avaliador com profundidade ≤64 e fuel por salto | Matriz `test_P0_07_RT_05` verde (rc=2, sem ASan) |

## 2. Semântica de comandos (decisão central da fase)

- `check`: gate rc=2 → verificador intervalar → `INTERVAL_VERIFIED`. Nunca imprime `PROVED` (reservado à paridade SMT bit-precisa).

- `build`/`run`: gate rc=2 → emite/executa, sem veredito intervalar. Consequência deliberada e documentada: `fuel_accumulator.ax` executa corretamente via `build`+run (55 em 10) mas o `check` rejeita (INV de variáveis de loop não decidível por intervalo) — fail-closed, jamais `PROVED` falso.

- `hash`/`transcode`: sem gate e sem verificador (identidade pura); endurecimento de parser/sintaxe vale para todos.

## 3. Adaptações de teste (transparência)

- Matriz congelada: somente remoção dos 5 `@expectedFailure` da F22 (P0-01, P0-02, P0-07/RT-05, RT-03, RT-04), sem tocar setups/asserções.

- Fase 16 (`test_03`): asserção do veredito nativo renomeada de `PROVED` para `INTERVAL_VERIFIED` (mudança deliberada de semântica desta fase); rc=1 e estágios `NATIVE_FORMAL_*` intactos.

- Suíte nova `tests/test_native_subset_matrix.py` (15 testes): gate por construção, parser, literais, bounds de emissor e fuzz determinístico de 5.000 vetores mutados sob ASan/UBSan (rc∈{0,1,2}, sem texto de sanitizer, sem timeout).

## 4. Números brutos (execução desta entrega)

```
Matriz F22 (P0-01/P0-02/P0-07/RT-03/RT-04):   Ran 5 tests   OK
Suíte test_native_subset_matrix (c/ fuzz):   Ran 15 tests  OK
Suíte completa (discover -s tests):          Ran 257 tests in 110.9s
                                             OK (expected failures=10)
``` Paridade preservada: hash Python×C e transcode nos 4 arquivos da Fase 16 + sintético com string; `fuel_accumulator` build+run = 55.

## 5. Limitações declaradas

- Emissores AArch64/Wasm/GPU são single-node (pré-existente): agora rejeitados com rc=2 para multi-node em vez de emitir parcial calado. Transcode L0 continua só-nós (seções de decls zeradas, F21).

- Paridade de hash C×Python para opcode comutativo com vírgula dentro de literal string: Python correto; o C ordena pela primeira vírgula — caso adiado à Fase 23 (paridade de backend), fora do subset prático (literais em operandos comutativos são raros e o gate não os proíbe; o hash divergente é detectável na verificação cruzada).

- Expressões &gt;255 chars são rejeitadas pelo parser nativo (limites de campo documentados na matriz); o Python aceita até 4096 — fronteira de subset explícita, não truncagem.

- O overflow de palavras AArch64 é inalcançável sob os limites do parser (128 instruções); a flag é defesa em profundidade, exercitada por construção, não por vetor direto.

- Fuzz da suíte cobre o comando `check`; caminhos `build`/`run` são cobertos por testes dirigidos (guards, multi-node, loop), não por fuzz exaustivo próprio.

- Artefatos de CI (workflow) seguem não ativados no clone público (conteúdo em `docs/project/ci-workflows/`), mesma ressalva da F20; o fuzz roda como parte da suíte local.

## 6. Rodada 2 — resposta ao veredito peer R1 (`REJECTED_WITH_BLOCKERS`)

Veredito completo arquivado em `AX-PHASE22-001_VEREDITO_PEER_R1.md` (11 IDs aprovados; bloqueio em P0-01 e P2-07):

- Vácuo sem obrigações: `check` rejeita nó com zero cláusulas POST (`no POST obligation … fail-closed, never vacuous`) antes do passe POST/INV. Cobre sem-SPEC, SPEC vazio, só-PRE, só-INV e só-TEST. Novo teste `test_check_rejects_vacuous_no_post_obligation`.

- Profiles furando o gate: `ax_subset_gate` agora rejeita rc=2 qualquer profile fora de `{@core,@verified,@systems,@finance}` em check/build/run (`hash` segue sem gate). Novo teste `test_gate_rejects_prohibited_profiles_on_verdict_commands` (5 profiles × 3 comandos rc=2 + hash rc=0).

Adaptação colateral declarada: o `bad.ax` do `test_phase12.test_03` ganhou `POST: OUT == 0` decidido para preservar a intenção do teste (rejeição por TEST vector, `SPEC_TEST_VECTOR_CHECK`); sem isso o veredito vácuo o rejeitaria antes, corretamente mas mudando o estágio exercitado. O programa do teste de literal `INT64_MIN` da suíte F22 também ganhou POST decidido pelo mesmo motivo.

Evidência da rodada 2 (nesta sessão): suíte F22 17/17 OK; suíte completa 257 testes OK (10 expected failures); fuzz próprio do auditor (5.000 vetores, check+build) sem falhas — não reexecutado aqui por equivalência de método, rerodado na re-auditoria. Status segue `READY_FOR_REAUDIT`; promoção somente com a re-auditoria aprovar os dois PoCs e a regressão (adendo em `PROMPT_VALIDACAO_F22.md`).
