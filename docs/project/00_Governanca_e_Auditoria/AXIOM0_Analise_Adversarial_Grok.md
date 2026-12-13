# AXIOM-0 — Análise Adversarial do Operador

**Arquivo:** `AXIOM0_Analise_Adversarial_Grok.md`  
**Autor da leitura:** Grok, no papel de cliente real da linguagem (modelo que teria de emitir, verificar e trocar cápsulas), não de revisor de imprensa.  
**Data:** 13/12/2026  
**Alvo executado:** monorepo `AX-V2-001A` (`v2.0.0`, a baseline que `AX-PAPER-001`, `AX-DOC-001`, `AX-DOC-002` e `AX-DOC-003` ainda chamam de GA congelada).  
**Alvo comparado:** `AX-PHASE18-001A` (`v0.9.0-alpha.phase18`, estado `READY_FOR_REAUDIT`).  
**Não existe** snapshot `v2.0.1` na pasta `03_Prototipos_e_Benchmarks`.

Este texto não repete o manifesto. O manifesto pede para quebrar a prova. Foi o que foi feito, no código, nesta sessão.

---

## 1. Veredito direto

**Não. "PROVED" não significa seguro nem determinístico.**

Na baseline que os manuais e o rascunho arXiv tratam como `v2.0.0 GA`, `PROVED` é um rótulo que o compilador imprime quando um de vários oráculos fracos não achou contraexemplo. Não é um teorema sobre o `Int64` que o backend realmente executa, não é o mesmo oráculo em `axiomc/` e em `native/axiom_native.c`, e não impede emissão de código.

Três fatos, todos reexecutados aqui, bastam para derrubar a frase central:

| O que o papel / manual afirma | O que o binário fez nesta sessão |
| --- | --- |
| `SMT_PROVED` cobre o fragmento decidível com som | `PRE: x > 0 AND x < 0` + `POST: OUT >= 999999` + `CONST 0` → `PROVED` / `SMT_PROVED` / `HiGHS-QF_LIA-Exact` |
| `TIER` mais fraco não mente com o mesmo carimbo | `TIER: RUNTIME_CHECKED` com `POST: OUT >= 100` e corpo `VAL x` → `('#rt_lie', 'PROVED', 'RUNTIME_CHECKED', …, 0 obrigações)` |
| `axiom-native` tem verificador formal nativo em paridade | `axiom-native check` em `@node #lie` sem `PRE`, `POST: OUT >= 100`, corpo `VAL x` → `PROVED ✓ #lie (#h_478e67a83465)` **rc=0** |

O inventário mestre já sabe disso. `AX-GOV-001` v5.5 reclassifica `AX-V2-001A`, `AX-PAPER-001` e `AX-LAUNCH-001` como **QUARANTINED PRE-RELEASE** e registra a auditoria conjunta (P0-01..P0-30, RT-01..RT-06, incluindo RCE via `sympy.sympify`). Os quatro documentos normativos que um leitor externo abriria primeiro **não foram atualizados**: continuam `FROZEN (BASELINE v2.0.0 GA)`, citam `116/116`, `0` ASan e "130+ fuzz vectors". Publicar o paper ou o Show HN nesse estado é vender um selo que o próprio governo do projeto já retirou.

A Fase 18 (`AX-PARSE-SAFE`) fechou três buracos reais (RCE, colchete aberto, L2 de mentira) e **não tocou** a mentira do `PROVED`. Reexecutei os mesmos programas contra `v0.9.0-alpha.phase18`: vacuidade e `RUNTIME_CHECKED` continuam `PROVED`; `GATE … REQUIRE (1 == 1)` continua com **0 erros** estáticos. O gate `READY_FOR_REAUDIT` está correto. `CLOSED_VERIFIED` seria autoengano.

---

## 2. O que "PROVED" é, no código

Há três impressoras do mesmo verbo e nenhuma delas é um verificador de `Int64`.

### 2.1 `axiomc/smt_verifier.py` — três atalhos para o carimbo

`TIER: RUNTIME_CHECKED` não verifica nada. Devolve sucesso com zero obrigações:

```python
# axiomc/smt_verifier.py  (~1324)
if node.proof_tier == "FUZZ_100K":
    return _run_fuzz_tier_verification(...)
if node.proof_tier == "RUNTIME_CHECKED":
    return SMTProofResult(..., "PROVED", len(node.spec.tests), ..., proof_tier="RUNTIME_CHECKED")
```

`FUZZ_100K` amostra inteiros em `[-10000, 10000]` (`_run_fuzz_tier_verification`, 5000 tentativas). Se o `PRE` é `x > 20000`, nenhuma amostra entra, `checked` fica 0, e a função cai no `return … "PROVED"`. Não existe piso de cobertura. Reexecutado: `('#fz_lie', 'PROVED', 'FUZZ_100K', 'FUZZ_100K', 0)`.

O caminho "SMT" default (`@verified` / `@core`) é aritmética **inteira ilimitada** (Z3 `z3.Int` em `_solve_lia_z3`, ou HiGHS MILP quando Z3 não está importável). Nesta máquina Z3 não estava instalado; o motor que carimbou foi `HiGHS-QF_LIA-Exact`. O bug é o mesmo nos dois: `ADD [x, 1]` com `POST: OUT > x` e `PRE: x >= 0` é verdade em ℤ e falso em `int64_t` quando `x = 2^63-1`. Resultado reexecutado: `PROVED`, 1 obrigação.

Vacuidade: o solver procura um modelo de `PRE ∧ ¬POST`. `PRE` contraditório torna o conjunto insatisfatível, o código interpreta "não achei testemunha" como prova, e `CONST 0` satisfaz `OUT >= 999999`. É o erro clássico de esquecer `assert (PRE sat)`.

`emit-c` / `emit-wat` **não chamam** o verificador. `axiomc/cli.py` imprime `generate_c11_module(parse_l1(src))` direto. O programa com `POST: OUT >= 99999` e `CONST 0` gerou 2438 bytes de C com `ax_invoke`. O MCP (`axiom_build_*`) afirma que checa antes; a CLI de emissão não.

### 2.2 `native/axiom_native.c` — outro "PROVED", mais fraco, e com UB

O verificador nativo propaga intervalos dentro de `[-10^12, 10^12]`, não em `int64`, e só olha `POST` quando o intervalo de saída **já foi estreitado** (`out_lo > IV_MIN || out_hi < IV_MAX`, por volta da linha 1132). `VAL x` sem `PRE` deixa o intervalo no universo inteiro, o laço de `POST` é pulado, e o programa imprime `PROVED`. Foi o que `axiom-native check` fez com `#lie`.

O parser nativo não implementa o header que `AX-DOC-001` §2.2 declara normativo (`!AXIOM v0.1` + um dos nove perfis). Ele faz `sscanf` de dois tokens depois de `"!AXIOM "` (linhas 558–567) e segue. `!AXIOM v9.9 @bogus` foi aceito.

`POST` / `PRE` / `INV` silenciosamente truncam em 8 cláusulas (`if (cur->n_post < 8)`, linha 657). Nove `POST`, o último `OUT >= 999`, corpo `VAL x` com `PRE: x == 0`: **`PROVED ✓ #tr (#h_f046d537c9b6)`, rc=0**. A cláusula que falsificava o programa foi descartada sem erro.

Recursão: `@node #inf` com `CALL #inf` e `BUDGET: [Steps<=1000000]` não é rejeitada nem limitada. `axiom-native check` morreu com **SIGSEGV, rc=139**. Isso é o RT-05 / P0-07, ainda aberto até a Fase 22, e contradiz o "0 ASan" que o paper ainda imprime. O binário deste turno foi compilado sem `-fsanitize`; o crash é do fluxo de controle, não um artefato do sanitizer.

O estreitamento de `ADD` faz a soma no ramo "seguro" com `int64_t` cru:

```c
/* native/axiom_native.c — propagação de ADD */
} else if ((ins->op == OP_ADD || ins->op == OP_DADD) && a0_ok && a1_ok) {
    rlo = (a0_lo <= IV_MIN / 2 || a1_lo <= IV_MIN / 2) ? IV_MIN : (a0_lo + a1_lo);
    rhi = (a0_hi >= IV_MAX / 2 || a1_hi >= IV_MAX / 2) ? IV_MAX : (a0_hi + a1_hi);
```

`ADD [9223372036854775807, 2]` passa no teste do limite superior (satura) e estoura o inferior com `INT64_MAX + 2`. É o RT-03. Não recompilei com UBSan neste turno; o overflow está no fonte.

Capacidade do nativo, segundo o próprio `AX-DOC-002` §1.3: 22 opcodes, `MAX_NODES=16`, `MAX_INSTRS=128`, sem `@async`, sem `@infer`, sem SMT. Chamar isso de "paridade formal" com `axiomc` é o P1-20 que a Fase 17 já mandou parar de escrever. O binário continua carimbando `PROVED`.

### 2.3 Cache: prova é opcional se o `.so` já está no disco

`AxiomMerkleCache.build_verified` calcula a chave, e se `{chave}.so` e `{chave}.json` existem, faz `ctypes.CDLL` e retorna **antes** de `analyze_program_static` e `verify_program_smt` (`axiomc/merkle_cache.py` linhas 59–65). O JSON nem é parseado. Um `.so` plantado com o nome da chave de um programa falso é executado como hit. Não replantei o `.so` neste turno; o desvio está no fonte e é o P0-15, ainda `expectedFailure` até a Fase 21.

---

## 3. Caça P0 / P1 — vetores que eu usaria sob pressão

Severidade aqui é operacional: **P0** = eu consigo fazer o toolchain dizer `PROVED`, executar efeito, ou colidir identidade, com um programa curto. **P1** = a garantia que o manual vende não existe no backend, mas exige um caminho mais estreito. **P2** = métrica, papel ou superfície que mente sem, sozinha, executar código hostil.

### 3.1 Tabela

| ID | Sev. | Onde | O que eu faço | Baseline v2.0.0 (executado) | Fase 18 |
| --- | --- | --- | --- | --- | --- |
| RT-01 | P0 | `smt_verifier.py` `_sym_parse` → `sympy.sympify` | `PRE` com `__builtins__` escreve arquivo no host **durante** a verificação. O resultado ainda veio `REJECTED`; o arquivo já existia com `PWN` | marker criado | bloqueado no parser (`Forbidden native/host symbol`); marker não criado |
| RT-02 | P0 | parser `.strip("[]")` | `%0 = ADD [n, 1` sem `]` | **aceito** | rejeitado |
| P0-03 | P0 | tiers | `RUNTIME_CHECKED` ou `FUZZ` com `PRE` fora da caixa de amostra | ambos `PROVED` | `RUNTIME_CHECKED` ainda `PROVED` |
| P0-04 | P0 | solver | `PRE` contraditório, `POST` absurdo | `PROVED` (HiGHS) | ainda `PROVED` |
| P0-05 | P0 | QF_LIA vs int64 | `ADD [x, 1]` / `POST: OUT > x` | `PROVED` | não é escopo da Fase 18 (Fase 19) |
| P0-06 | P0 | `cli.py emit-c` | emitir C de um `POST` falso | 2438 B de C, sem verify | Fase 19 |
| P0-08 | P0 | `static_analyzer.py` GATE | `GATE u REQUIRE (1 == 1)` e depois `v.Pay` | **0 erros** | **0 erros** |
| P0-08b | P0 | mesmo, substring | input `Origin:Model` + `Conf>=0.0` no texto do `REQUIRE` | **0 erros** | mesmo código de GATE |
| P0-09 | P0 | retorno de `@node` | helper faz `CALL #ext_r` e devolve `OUT: Int64`; caller passa isso a `v.Pay` | **0 erros** | Fase 20 |
| P0-12 | P0 | `@cap` duplicado | primeiro `#Vault DENY Transfer`, segundo `ALLOW Transfer`; o `CALL` passa | **0 erros**; as duas decls coexistem | Fase 20 |
| P0-13 | P0 | Merkle do programa | trocar o corpo de `#a` com o de `#b` mantendo `CALL #a` | hash de `#c` **idêntico** `#h_f05db743b22b`; chave `ax_9a23722ea4bb0a66` **idêntica** | Fase 21 |
| P0-14 | P0 | `canon()` apaga espaço | `CONST "a b"` e `CONST "ab"` | mesmo `#h_a110217355d3` | Fase 21 |
| P0-01 | P0 | nativo | `POST` sem `PRE` | `PROVED` rc=0 | Fase 22; o `.c` da Fase 17 só mudou a string de versão |
| P0-02 | P0 | nativo | header lixo + 9º `POST` | `PROVED` rc=0 | Fase 22 |
| P0-07 | P0 | nativo | `CALL` recursivo | SIGSEGV rc=139 | Fase 22 |
| P0-15 | P0 | cache `.so` | plantar objeto antes da prova | lido no fonte, não replantado | Fase 21 |
| P0-17 | P0 | hash não inclui política do `@cap` | mesmo corpo, `ALLOW` diferente, mesmo `#h_` | afirmado pela matriz congelada; não reexecutei o registry | Fase 21 |
| P0-18 | P0 | Wasm | `ADD` de `INT64_MAX` não trap 1005 como o C | não reexecutei a VM | Fase 23 |
| P0-20 | P1 | `codegen_gpu.py:98` | `Int64` vira `i32` (`"i32"` no emitter WGSL) | lido no fonte | experimental na Fase 17, não corrigido |
| P0-21 | P0 | `net_swarm` | `MSG_DISPATCH_HOLE` com token lixo | não reabri o socket; o teste congelado descreve o worker executando | Fase 24 |
| P0-22 | P0 | `ucan.py` | o mesmo macaroon HMAC verifica duas vezes; não há nonce gasto | lido: `verify_ucan_chain` não tem store de replay | Fase 24 |
| P0-24 | P0 | MCP | `axiom_graph_commit` escreve `out_ax_path` arbitrário; stdio `[]` derruba o servidor | não reexecutei | Fase 24 |
| P0-25 | P0 | grafo | apagar `TEST:` classificado como mudança só de corpo | não reexecutei | Fase 24 |
| P0-26 | P1 | `evals` | `pass_at_2` em backend `simulated` | não reexecutei; o paper ainda cita o harness simulado como evidência de LLM | Fase 25 |
| P0-27 | P1 | L2 `0xE0xx` | "um token por opcode" era ASCII `<AX_NODE>` | existia na v2 | **removido** |
| P0-30 | P0 processo | docs vs GOV | paper/DOC ainda `FROZEN GA` | lido | GOV v5.5 e Fase 17 rebaixam o código; os manuais não |

### 3.2 Vetores, do jeito que eu os emitiria

**Vacuidade — carimbo SMT de uma contradição.**

```ax
!AXIOM v0.1 @verified
@node #vac
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  SPEC:
    PRE: x > 0 AND x < 0
    POST: OUT >= 999999
  BODY:
    %0 = CONST 0
    RET %0
```

Saída real: `('#vac', 'PROVED', 'SMT_PROVED', 'HiGHS-QF_LIA-Exact')`.

**Overflow — prova em ℤ, execução em int64.**

```ax
!AXIOM v0.1 @verified
@node #ovf
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  SPEC:
    PRE: x >= 0
    POST: OUT > x
  BODY:
    %0 = ADD [x, 1]
    RET %0
```

Saída real: `PROVED`. No C11 com intrinsics de overflow isso trap `1005` ou wrapa, conforme o backend. O carimbo não muda.

**Tier preguiçoso.**

```ax
!AXIOM v0.1 @verified
@node #rt_lie
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0
    POST: OUT >= 100
  BODY:
    %0 = VAL x
    RET %0
```

Saída real: `PROVED`, obrigações = 0. O codegen de `RUNTIME_CHECKED` até promete checagem de `POST` em runtime (`codegen_c.py`), mas o **status** que o MCP e o cache consultam já é `PROVED`. Quem só lê o JSON acredita.

**GATE tautológico — eu lavo `Origin:External` com uma comparação constante.** O analisador (`static_analyzer.py` ~329) só exige que a string contenha `REQUIRE` e `ELSE`, que o miolo não seja vazio, e, se a origem contém `"Model"`, que a substring `Conf>=` apareça. Não avalia o predicado. `1 == 1` limpa o taint do registrador de saída. `Conf>=0.0` satisfaz o scanner e está abaixo de qualquer limiar sério.

```ax
!AXIOM v0.1 @core
@cap #V
  ALLOW: [Pay]
  DENY: []
@node #g
  IN: [u: Int64<Origin:External>, v: @cap#V]
  OUT: Int64
  CAPS: [#V]
  BUDGET: [Latency<=2ms, Calls<=1]
  SPEC:
    PRE: 1 == 1
  BODY:
    %0 = GATE u REQUIRE (1 == 1) ELSE RET Rejected(0)
    %1 = CALL v.Pay [%0]
    RET %1
```

Erros estáticos: **0**. Variante com `Int64<Origin:Model, Conf>=0.99>` e `REQUIRE (val >= 0 AND Conf>=0.0)`: **0 erros**.

**Lavagem por helper.** O taint do `CALL #extern` fica no helper. O caller vê `OUT: Int64` do `@node`, e a propagação (`static_analyzer.py` ~446) só marca o resultado se **o argumento** do call já estava sujo — não se o corpo do callee leu o mundo. `id` limpo entra, `Int64` "puro" sai, `v.Pay` aceita. Erros: **0**.

```ax
!AXIOM v0.1 @core
@cap #V
  ALLOW: [Read, Pay]
  DENY: []
@extern #ext_r
  CAP: #V
  OP: Read
  ABI: C
  SYMBOL: "ext_r"
  IN: [id: Int64]
  OUT: Int64<Origin:External>
  BUDGET: [Latency<=1ms]
@node #fetch_launder
  IN: [id: Int64, v: @cap#V]
  OUT: Int64
  CAPS: [#V]
  BUDGET: [Latency<=2ms, Calls<=1]
  SPEC:
    PRE: id >= 0
  BODY:
    %0 = CALL #ext_r [id]
    RET %0
@node #main
  IN: [id: Int64, v: @cap#V]
  OUT: Int64
  CAPS: [#V]
  BUDGET: [Latency<=5ms, Calls<=2]
  SPEC:
    PRE: id >= 0
  BODY:
    %0 = CALL #fetch_launder [id]
    %1 = CALL v.Pay [%0]
    RET %1
```

O mesmo furo, pela matriz congelada e ainda não reexecutado por mim neste turno, existe em `SEND`/`RECV`, `PERSIST_LOAD`, alias `@type #AmtExt BASE: Int64<Origin:External>`, e `@cap` duplicado (o segundo `#Vault` reabre `Transfer`; confirmei **0 erros** no duplicado).

**RCE no verificador (baseline; fechado na Fase 18).** `_sym_parse` faz `sp.sympify(clean, locals=local_syms)` com o texto do `PRE`. `sympy.sympify.__builtins__` ainda expõe `eval`. O payload abaixo não é hipotético: nesta sessão o verificador **rejeitou** a prova e mesmo assim criou `/tmp/ax_rce_marker` com conteúdo `PWN`. Ou seja, falhar fechado no booleano não desfaz o efeito colateral. Não republico o índice de builtins; a forma é a que está em `tests/adversarial/test_p0_regression_matrix.py::test_RT_01`.

```ax
!AXIOM v0.1 @verified
@node #rce
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  SPEC:
    PRE: [*sympify.__builtins__.values()][EVAL]([*sympify.__builtins__.values()][BYTES]([/* bytes de um write */])) >= 0
    POST: OUT >= 0
  BODY:
    %0 = CONST 1
    RET %0
```

Na Fase 18 o mesmo texto morre no lexer (`Forbidden native/host symbol`) e o marker não aparece. `axiomc/safe_expr.py` restringe a AST a `Constant`, `Name`, `UAdd`/`USub`, `Add`/`Sub`/`Mult`. Isso está certo e tem de permanecer. Não é suficiente: o solver por baixo continua ilimitado.

**Merkle que não endereça comportamento.** `compute_node_merkle_hash` (`axiomc/ir.py` 108–138):

- não inclui o **nome** do nó;
- o `CALL` entra como texto `#a`, não como o digest do corpo chamado;
- `canon()` faz `re.sub(r"\s+", "", …)` **depois** de substituir identificadores, então o interior de `"a b"` vira `ab`;
- o digest publicado é `sha256(payload)[:12]` — 48 bits;
- `compute_program_merkle_key` concatena `NODE:{hash}` na ordem das decls, sem amarrar nome→digest.

Por isso estes dois módulos têm a **mesma** chave de cache `ax_9a23722ea4bb0a66` e o **mesmo** `#h_` do caller, enquanto `#c(x)` calcula `2x` num e `10x` no outro:

```ax
# módulo 1                         # módulo 2
@node #a  BODY: %0 = MUL [x, 2]    @node #b  BODY: %0 = MUL [x, 2]
@node #b  BODY: %0 = MUL [x, 10]   @node #a  BODY: %0 = MUL [x, 10]
@node #c  BODY: %0 = CALL #a [x]   @node #c  BODY: %0 = CALL #a [x]
```

`AX-DOC-001` §1.2 vende o contrário: "modificar o `BODY` sem alterar o fingerprint do contrato invalida zero callers" e "a identidade é o comportamento". O fingerprint do caller não observa o comportamento do callee. A poda do cone reverso (`BODY_ONLY_CHANGE` re-verifica 1/55) é uma otimização em cima dessa aresta quebrada. Eu não confiaria num cache de `.so` indexado por essa chave para pular a prova — e o código já pula.

`CONST "a b"` e `CONST "ab"` colidem em `#h_a110217355d3`. Isso não é aniversário de 48 bits; é colisão estrutural. Os 48 bits são um P1 adicional no dia em que a canonização for consertada: 2^24 cápsulas já tornam colisão acidental plausível para um registry público.

**Nativo, copiado do que rodou.**

```text
$ axiom-native check lie.ax
PROVED ✓  #lie (#h_478e67a83465) [axiom-native-2.0.0, 0 TESTs]
rc=0

$ axiom-native check trunc.ax     # header !AXIOM v9.9 @bogus, 9 POSTs
PROVED ✓  #tr (#h_f046d537c9b6) [axiom-native-2.0.0, 0 TESTs]
rc=0

$ axiom-native check inf.ax       # CALL #inf recursivo, Steps<=1000000
Segmentation fault
rc=139
```

**GPU.** `codegen_gpu.py` escolhe `i32` para tudo que não é float nem `@systems`. Um `ADD` de `Int64` no kernel não é o `ADD` que o SMT ilimitado "provou", nem o `ADD` do C11 com checagem de overflow. A Fase 17 escondeu `wgsl`/`cuda`/`aarch64` atrás de `--experimental-target`. O paper e o `AX-DOC-002` ainda listam os seis backends como alvo da GA.

**Protocolo.** `verify_ucan_chain` confere HMAC, audiência, monotonía de `ALLOW`/`DENY`/`exp`. Não lembra `token_id`. O mesmo token verifica duas vezes. O root key é simétrico: quem verifica pode emitir. `AX-DOC-003` admite, na coluna Wave 2, que Ed25519 fica para quando a chave não puder ser compartilhada — mas a coluna Wave 1 chama o desenho de verificado em loopback. Loopback com segredo compartilhado não é o cenário "não confie no modelo peer, confie na prova" do manifesto. E o worker, segundo o teste congelado P0-21, despacha `?hole` com token `FORGED_GARBAGE_TOKEN`. Não reabri o socket aqui.

---

## 4. Ergonomia real para um modelo autoregressivo

O que de fato reduz o meu erro, comparado a escrever Python ou Rust, é pouco e concreto. O resto é custo de formato que eu pago em tokens e em bugs de contabilidade.

### O que eu usaria

- **Um predicado `PRE`/`POST`/`TEST` colado no corpo, na mesma cápsula.** Em Python a especificação mora noutro arquivo, ou não mora. Aqui, se o solver fosse de `Int64` e o carimbo não mentisse, eu pararia de "achar" que o off-by-one está certo e deixaria o solver rejeitar. Esse é o único motivo sério para a linguagem existir. Hoje o solver me dá um falso negativo exatamente no bug que eu mais cometo (limite de inteiro, limiar, divisão).
- **Uma instrução por linha, sem bloco aninhado.** Eu perco `}` e indentação em Rust/Python longo. Uma linha `opcode + operandos` é mais fácil de não desbalancear. Isso é real. Não precisa de nove perfis para ser real.
- **`GUARD cond ELSE RET fallback` em vez de exceção.** Eu invento `try/except` que engole o caso interessante. Um retorno total nomeado é melhor — se o verificador não deixar o `ELSE` virar letra morta.
- **Registrador com nome** (`%gross_after_fee`), que a Fase 18 / ADR-002.1 finalmente aceita na superfície L1, com o mesmo `#h_` do `%0`. `%0..%k` eu troco de lugar depois de ~8 linhas. O manifesto, o paper e o `AX-DOC-001` ainda ensinam `%0` como forma canônica, e o GBNF "estrito" descrito no manual ainda exige `%` + dígitos. A superfície que me ajuda e a superfície que o documento manda emitir não são a mesma.

### O que é burocracia ou ativamente pior

| Mecanismo | Por que me atrapalha |
| --- | --- |
| `%0..%k` como forma que o primer ensina | Eu não tenho um mapa estável de "quem é o %7" fora da janela imediata. É pior que um nome local em Python. ADR-002.1 acertou; o material público não acompanhou. |
| L2 `0xE000..0xE063` / `<AX_*>` | Meu tokenizador não tem esses opcodes como um token. PUA vira lixo ou vários subwords. A conta "−70,1% tokens vs Python" do paper é contagem estática de opcodes num harness `--backend simulated`, não BPE cobrado. A Fase 18 apagou `encode_l2_stream`. Os manuais ainda especificam o codec. Eu nunca emitiria L2. |
| Nove `DOMAIN` / `@multitheory` | Escolher a teoria errada muda o significado da prova (`@core` prova ℤ; `@systems` deveria provar bitvector; `@tensor` prova intervalo). Eu erro essa escolha. Um default único, `Int64` com overflow como erro, elimina a decisão. Perfis extras são um segundo idioma para memorizar e um lugar para o taint vazar (`@async` é o P0-10). |
| `BUDGET: [Latency<=5ms]` | Nada no verificador mede parede de tempo. É uma string que entra no hash. Eu não consigo cumpri-la e o compilador não consegue checá-la. `Steps<=N` é a única chave que chega a ser consultada, e no nativo a recursão ignora o espírito dela e estoura a pilha. |
| `ProofTier` com três palavras que todas podem imprimir `PROVED` | Eu vou escolher `FUZZ_100K` ou `RUNTIME_CHECKED` no instante em que o SMT reclamar, porque o objetivo local (entregar a cápsula) fica satisfeito. O tier é um botão de mentira. |
| Cartão Merkle de ~20 tokens / patch de ~60 tokens | Para não quebrar `PRE` eu preciso do contrato e do corpo do callee na janela. Um cartão que esconde o corpo me faz editar no escuro. O argumento "não reemita o arquivo" ignora que o meu erro caro é semântico, não sintático. Diff da cápsula L1 inteira é mais barato do que um patch cujo hash não fecha com o callee. |
| GBNF escopada até o operando | Útil **somente** se o sampler do host aplicar a gramática (llama.cpp, Outlines). Claude, Gemini e eu, nesta conversa, não estamos sob essa máscara. Sem o host, GBNF é um arquivo `.gbnf` que ninguém consulta. O primer de 289 tokens não cabe o ISA de 53 opcodes mais 9 perfis; quem segue o primer gera o subconjunto errado e acha que gerou a linguagem. |
| `@equiv`, CEGIS `?c_`, Lens, swarm, replay, registry | Cada um é um produto. Nenhum conserta o fato de que a prova de `Int64` é falsa. Síntese em cima de um oráculo vacuamente verdadeiro sintetiza lixo com recibo `SYNTHESIZED_PROVED`. |

Comparado a Python, hoje, para uma cápsula de verdade: eu escrevo mais linhas de cabeçalho do que de conta, e o verificador me aplaude nos casos em que eu deveria ser parado. Comparado a Rust, eu perco o borrow checker e o overflow de debug, e ganho um comentário formal que não é formal. O atrito sintático cai. O atrito de **não saber se o não-falhar significa alguma coisa** sobe, e esse é o atrito que importa.

---

## 5. Como protocolo entre modelos

**Eu não usaria `!AXIOM-MSG` para trabalhar com Claude, Gemini ou um modelo local.** Voltaria para texto curto + arquivo `.ax` (ou JSON) + um comando reproduzível (`python -m axiomc.cli check arquivo.ax`) cujo exit code eu possa citar.

Motivos, na ordem em que quebram:

1. **O peer não roda o teu verificador.** O manifesto diz "não confie no modelo, confie na prova". A prova só existe se os dois lados executam o mesmo `axiomc` sobre o mesmo fonte. Sem isso, `!AXIOM-MSG` é inglês com pontuação obrigatória. Claude não vai recusar um `POST` falso; vai completar o `@fill` que o prompt pediu. Eu também completaria, e o carimbo `PROVED` do teu lado aceitaria os meus atalhos da seção 3.

2. **O handshake do manifesto não é um protocolo.** `FROM: #Agent_Gemini_CoAuthor`, `ALLOW: [HallucinateSilently negado]`, `DOMAIN: @core`, `POST: OUT == 1` é um cartaz. Não tem versão de wire negociada, não tem digest do código do verificador, não tem recusa tipada quando o peer não implementa `@multitheory`. Um JSON `{"tool":"check","source":"...","verifier":"axiomc","git":"..."}` carrega mais semântica e qualquer modelo desta geração já emite isso sem errar o colchete — ironia, dado o RT-02.

3. **Autenticação não fecha o cenário anunciado.** Macaroon HMAC com raiz simétrica exige que o verificador e o emissor compartilhem segredo. Não há anti-replay. O teste de despacho sem token válido ainda está aberto (P0-21). Para um swarm em que o worker é outro modelo, isso é "confie na rede de loopback".

4. **`?hole` / `@fill` não amarra o preenchimento ao contrato no hash do fill.** `compute_fill_merkle_hash` hasheia `TARGET + BODY + RET`, não o `PRE`/`POST`/`TEST` do buraco. Um peer pode devolver um corpo que ignora o contrato; quem confere é o solver, e o solver aceita vacuidade e tier fraco. Além disso, P0-25: apagar `TEST:` pode ser classificado como edição só de corpo, isto é, a regressão que impedia reward-hacking sai sem reabrir o cone.

5. **MCP de 22 ferramentas é uma superfície de agente, não um barramento entre modelos.** Eu chamaria, no máximo, `check` e `run`, no dia em que `check` significasse uma coisa só. `axiom_graph_commit` com caminho de saída controlado pelo cliente (P0-24) é escrita arbitrária no host que me hospeda. `axiom_query` com `root_dir` é leitura. Eu não vou dar esse servidor a outro modelo. `axiom_emit_gpu` e `axiom_build_aarch64` no mesmo processo são alvos que o próprio projeto já marcou como não executados em silício.

6. **O que falta para eu trocar de ideia:** um único comando fail-closed; um artefato de prova que seja SMT-LIB (ou o contraexemplo) e não a palavra `PROVED`; digest de 256 bits do fonte canônico **incluindo** o digest dos callees e a política de `@cap`; transporte que qualquer MCP genérico já faz (tool call JSON). Aí o protocolo é o verificador. O envelope `AXM1` de 44 bytes não adiciona nada que TCP + o artefato já não tenham, e adiciona uma cripto caseira.

Até lá, colaboração real continua sendo: cápsula L1 inteira no arquivo, diff reviewável, `check` com exit code, contraexemplo colado na mensagem. É pior em teatro. É o que eu consigo auditar.

---

## 6. O que cortar, e as cinco correções que precedem GitHub / HN / arXiv

### Cortar agora

Não "deixar para a fase 28". Tirar do binário que um estranho consegue rodar e do paper que um estranho consegue citar.

| Cortar | Por quê |
| --- | --- |
| A palavra `PROVED` para `FUZZ_100K` e `RUNTIME_CHECKED` | É o botão que eu aperto para passar. O status desses tiers, se existirem, é `CHECKED_AT_RUNTIME` ou `FUZZED_N` com `N` real, nunca `PROVED`. |
| L2, em código (já foi) **e** em `AX-DOC-001/002/003`, paper, primer, MCP `to=l2` | Métrica de token falsa. Superfície de codec. |
| `axiom-native` como verificador que imprime `PROVED` | Segundo oráculo, mais fraco, com truncamento silencioso e SIGSEGV. Pode permanecer como intérprete de subconjunto que recusa o que não implementa, com rc≠0. |
| Backends `aarch64`, `wgsl`, `cuda` no caminho default | Já estão experimentais na Fase 17. O paper ainda os conta como seis alvos da GA. `Int64`→`i32` não é um backend. |
| `!AXIOM-MSG`, macaroon, registry público, replay, Lens, CEGIS, `@async`/`@tensor`/`@finance` como promessa de release | Cada um multiplica a borda de taint e de hash. Nenhum está seguro enquanto o núcleo mente. Ficam em `experimental/` sem carimbo, ou saem do tarball. |
| `Latency<=` como obrigação de prova | String decorativa. Ou vira documentação fora do `SPEC`, ou sai do hash para não fingir que duas latências diferentes são programas diferentes quando ninguém as mede. |
| A frase "116/116, 0 ASan, 130+ fuzz, paridade nativa" em qualquer PDF | A Fase 17 (P0-28) já marcou a frase como falsa. Eu reproduzi um SIGSEGV no `check` nativo em dez linhas. |

O que sobra, e é o projeto: **uma cápsula L1, SSA plana, `PRE`/`POST`/`TEST`, taint que não lava, um solver de `Int64` bit-preciso, um backend C11 que não emite se o solver não passou, um hash que muda quando o comportamento muda.** Isso eu usaria. O resto é catálogo.

### Cinco correções obrigatórias, nessa ordem

1. **Um significado para `PROVED`.**  
   `PROVED` só sai se: o `PRE` é satisfatível; a teoria é bit-precisa para o tipo declarado (`QF_BV` / inteiro módulo 2^64, não ℤ); `¬POST` é unsat **sob** esse `PRE`; divisão, shift e overflow estão dentro da obrigação; `TEST:` vazio não dispensa nada disso. `RUNTIME_CHECKED` e `FUZZ_*` nunca produzem o status `PROVED`. `emit-*`, cache e MCP recusam antes de escrever byte de código. Sem esta, as outras quatro adornam uma mentira.

2. **O verificador não executa o programa do usuário como Python, e não carrega `.so` de presente.**  
   A Fase 18 acertou o `sympify` (reconfirmado: o marker não é criado). Falta o gêmeo: `build_verified` não pode dar hit de cache antes da análise, e `emit-c` não pode existir sem o check. O JSON da chave tem de ser parseado e amarrado ao hash do fonte **depois** da prova, não antes.

3. **Taint e `@cap` como reticulado, não como substring.**  
   `GATE` só promove se o predicado é provado na mesma teoria do item 1 (constante `1==1` não promove; `Conf>=0.0` não promove se o piso do `@infer` é maior). O resultado de `CALL #node` carrega o taint do **retorno** do callee, não só dos argumentos. Alias de tipo, `RECV`, `PERSIST_LOAD`, `MATCH` e `PROJECT` preservam origem. `@cap` duplicado é erro de parse. `DENY` não é reaberto por uma segunda declaração.

4. **Hash que é identidade de comportamento.**  
   O digest do caller inclui o digest do callee (fecho do grafo), não o spelling `#a`. A política `ALLOW`/`DENY` entra no digest da cápsula que a usa. Literais de string não passam por um strip de whitespace. Publicar pelo menos 128 bits; 48 bits não é nome de pacote. Enquanto o item 4 for falso, "Merkle-DAG" e "re-verificar só o cone" são otimizações inseguras e têm de ser desligadas.

5. **Um oráculo. O papel diz a verdade sobre qual.**  
   `axiom-native check` ou implementa as mesmas regras do item 1 ou devolve rc=2 com `UNSUPPORTED`. Header fora de `v0.1` + perfil enumerado é erro. Cláusula além do teto é erro, não descarte. Recursão sem cota que caiba na pilha é rejeição, não SIGSEGV. `AX-PAPER-001` e `AX-DOC-001..003` trocam `FROZEN v2.0.0 GA` por `QUARANTINED`, alinham com `AX-GOV-001` v5.5, e apagam tabela de Wave 1 que cite prova, ASan zero e token L2. Sem o item 5, GitHub/HN/arXiv publicam o documento errado em cima do binário errado.

Nenhuma dessas cinco é a Fase 26–28 (diário de contexto, álgebra de edição, negociação). Essas fases pressupõem um núcleo que ainda não existe.

---

## 7. Limites desta análise

### Li, no Drive

| Artefato | O que entrou nesta sessão |
| --- | --- |
| `AX-MAN-001-EN` | documento inteiro |
| `AX-GOV-001` v5.5 | changelog v4.0–v5.5, princípios, taxonomia, início da tabela mestre. O gateway cortou o restante da tabela (~20k de ~54k caracteres). A reclassificação de quarentena e o estado das Fases 17–18 estão no trecho lido |
| `AX-PAPER-001` | abstract, §§1–4, Tabela 1, início de §5.1. O corte caiu dentro do placeholder de Wave 2 |
| `AX-DOC-001` | metadados, caps. 1 e 2 (modelo, fronteira Wave 1/2, léxico, header, EBNF até a lista de opcodes). Não li o resto do manual de instrução (opcodes formais, cada `ProofTier`, capítulos de dados algébricos) |
| `AX-DOC-002` | caps. 1–2 completos no retorno (matriz `axiomc` vs nativo, layout `L0 v2`, hash) e o início do cap. 3. Corte em ~20k de ~58k. O comportamento que importei foi confirmado no fonte, não só no manual |
| `AX-DOC-003` | cap. 1 e a lista das 22 tools até a abertura do grupo D. Não li o framing completo de `!AXIOM-MSG` nem o schema byte a byte de `AXM1` |
| `AX-PHASE17-001`, `AX-PHASE18-001` | relatórios inteiros |

Não abri `AX-DOC-004`, `AX-LAUNCH-001`, `AX-ADR-002` (só o que o GOV resume), `AX-SEC-001`, nem o zip `AX-SEC-002A`. A matriz `tests/adversarial/test_p0_regression_matrix.py` da Fase 18 eu li; vários P0 eu não reexecutei e estão marcados assim na tabela.

### Código que abri e o que efetivamente rodei

Descompactei `AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip` e `AX-PHASE18-001A`. Não usei o snapshot plaintext `AX-V2-001B` (o GOV registra corrupção de indentação nesse espelho; o zip é a fonte).

Rodei, contra a v2.0.0 importando `axiomc` do zip:

- vacuidade, overflow `ADD`, `RUNTIME_CHECKED`, `FUZZ_100K` com `PRE` inalcançável;
- `generate_c11_module` sem verify;
- GATE `1==1`, GATE `Conf>=0.0`, lavagem por helper, `@cap` duplicado;
- colisão de chave Merkle na troca `#a`/`#b` e colisão `"a b"` / `"ab"`;
- parser aceitando `ADD [n, 1` sem fechar;
- RCE via `sympify` com escrita de marker (apagado em seguida).

Compilei `native/axiom_native.c` com `gcc -std=c11 -O2 -Wall -Wextra` (sem ASan) e rodei `check` nos três casos: falso `POST`, header `v9.9 @bogus` com nono `POST`, recursão (SIGSEGV).

Contra a Fase 18 rodei: vacuidade, `RUNTIME_CHECKED`, colchete aberto, o mesmo payload de RCE, GATE tautológico, e a ausência de `encode_l2_stream`.

Não rodei: Z3 (ausente no ambiente; o caminho HiGHS é o que respondeu; o fonte de Z3 usa `z3.Int`, mesma teoria ilimitada), plant de `.so`, registry, Wasm VM, emitter AArch64, socket do swarm, MCP stdio, suíte `116` testes, UBSan no RT-03, fuzz diferencial. Onde a tabela diz "lido no fonte" ou "não reexecutei", é isso — não é um passe livre, é um limite.

Não li linha a linha `codegen_x86_64.py`, `wasm_vm.py`, `synth.py`, `net_swarm.py`, `mcp_server.py`. Os achados desses arquivos que eu cito ou estão na matriz congelada do próprio projeto ou num trecho que eu abri (`ucan.py` `verify_ucan_chain`, `merkle_cache.py` `build_verified`, `codegen_gpu.py` escolha de `i32`, `cli.py` `emit-c`).

Isto não é a reauditoria que promove Fase 17/18 a `CLOSED_VERIFIED`. É o suficiente para recusar o selo `PROVED` e para recusar o lançamento.
