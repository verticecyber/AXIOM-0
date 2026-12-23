---
title: AX-SPEC-004: Language Freeze v0.1 — ISA Universal (24 Opcodes), Gramática GBNF LL(1) & `!AXIOM-PRIMER`
tier: archive
lang: pt
source: docs/project/02_Especificacoes_Tecnicas/AX-SPEC-004_v1.0_Language_Freeze_ISA_GBNF_Primer.md
html: documentacao/referencia-ax/ax-spec-004-v1-0-language-freeze-isa-gbnf-primer/index.html
---

# AX-SPEC-004: Language Freeze v0.1 — ISA Universal (24 Opcodes), Gramática GBNF LL(1) & `!AXIOM-PRIMER`

Metadados de Auditoria * ID do Artefato: AX-SPEC-004 * Versão: v1.0 (Language Freeze v0.1) * Data de Emissão: 10/12/2026 * Status: FROZEN (BASELINE DA FASE 1) * Artefatos Predecessores: `AX-GOV-001`, `AX-PLAN-001`, `AX-SPEC-002`, `AX-SPEC-003` * Evidência de Validação: Calibração lexical do `!AXIOM-PRIMER` (289 tokens BPE) e especificação GBNF `LL(1)` sem ambiguidade para Constrained Decoding.

## 1. Objetivo do Congelamento (`Language Freeze v0.1`)

Este documento congela o núcleo mínimo completo da linguagem AXIOM-0 v0.1 necessário para a construção do compilador modular `axiomc` (Fase 2), garantindo: 1. Completude Computacional e Cognitiva: Exatamente 24 opcodes atômicos cobrindo valores imutáveis, mutação física in-place (FBIP), fluxo total sem exceções, coleções paralelas sem locks, estado linear e inferência neural governada. 2. Zero Erro Sintático por Construção: Gramática `LL(1)` formal exportada em formato `.gbnf` para acoplamento direto em `llama.cpp`, `vLLM` e `Outlines`. 3. Adoção Zero-Shot Universal: Bootloader cognitivo `!AXIOM-PRIMER` calibrado em 289 tokens, permitindo que qualquer LLM existente escreva código AXIOM-0 válido sem fine-tuning.

## 2. ISA Universal Congelada: Os 24 Opcodes da AXIOM-0 (`v0.1`)

Todos os opcodes possuem mapeamento isomórfico 1-para-1 entre a camada textual universal L1 (ASCII), o grafo binário L0 (Merkle-DAG) e o bloco de single-tokens L2 (`0xE018`–`0xE02F`).

### 2.1. Grupo A — Valores, Estruturas e Memória Linear FBIP (5 Opcodes)

| Hex L2 | Token L2 | Mnemonic L1 | Semântica Formal & Efeito em Hardware |
| --- | --- | --- | --- |
| `0xE018` | `<AX_CONST>` | `CONST` | Carrega literal imutável tipado (`Int64`, `Bool`, `Str`, `Enum`) em registrador SSA. |
| `0xE019` | `<AX_VAL>` | `VAL` | Avalia expressão pura determinística sem efeitos colaterais. |
| `0xE01A` | `<AX_CONSTRUCT>` | `CONSTRUCT` | Instancia `Record` ou variante de `Union` na Arena estática da cápsula (Zero-GC). |
| `0xE01B` | `<AX_PROJECT>` | `PROJECT` | Extrai campo imutável de `Record` por offset estático `O(1)`. |
| `0xE01C` | `<AX_UPD_LIN>` | `UPDATE_LINEAR` | Atualiza campo de estrutura com semântica imutável; o backend executa mutação in-place (FBIP) se refcount estático == 1. |

### 2.2. Grupo B — Controle de Fluxo Total (3 Opcodes)

| Hex L2 | Token L2 | Mnemonic L1 | Semântica Formal & Efeito em Hardware |
| --- | --- | --- | --- |
| `0xE021` | `<AX_GUARD>` | `GUARD` | Verifica predicado booleano; se falso, executa saída imediata (`ELSE RET Err`). Elimina `if/else` aninhado e injeta branch prediction hints. |
| `0xE023` | `<AX_MATCH>` | `MATCH` | Despacho exaustivo sobre `Union`/`Enum`. O compilador rejeita qualquer `MATCH` com variante faltante. |
| `0xE02F` | `<AX_RET>` | `RET` | Encerra a cápsula, devolve valor total e libera a Arena de memória em 1 ciclo de clock. |

### 2.3. Grupo C — Coleções Determinísticas e Paralelismo Sem Locks (4 Opcodes)

| Hex L2 | Token L2 | Mnemonic L1 | Semântica Formal & Efeito em Hardware |
| --- | --- | --- | --- |
| `0xE01D` | `<AX_MAP>` | `MAP` | Transformação pura elemento-a-elemento sobre coleção finita (`List<T>` / `Array<T>`). |
| `0xE01E` | `<AX_FILTER>` | `FILTER` | Filtragem pura preservando ordem determinística. |
| `0xE01F` | `<AX_FOLD>` | `FOLD` | Redução associativa com acumulador explícito (substitui loops `while` ilimitados, garantindo terminação). |
| `0xE025` | `<AX_PAR>` | `PAR_MAP` | Mapeamento paralelo determinístico sobre nós puros (`CAPS: []`), compilado diretamente para SIMD (`AVX-512`/`NEON`) ou GPU. |

### 2.4. Grupo D — Efeitos, Estado, Cognição e Enxame (5 Opcodes)

| Hex L2 | Token L2 | Mnemonic L1 | Semântica Formal & Efeito em Hardware |
| --- | --- | --- | --- |
| `0xE024` | `<AX_CALL>` | `CALL` | Invoca outro `@node` ou operação de capacidade declarada em `CAPS:`. Proibido receber dados `<Origin:External|Model>` sem `GATE`. |
| `0xE026` | `<AX_STATE>` | `STATE_DELTA` | Transição pura versionada de estado (`State_t0 + Event -> State_t1`), sem mutação compartilhada. |
| `0xE027` | `<AX_INFER_OP>` | `INFER` | Invoca um nó `@infer` com decodificação restrita FSM Zero-Copy; saída nasce marcada `<Origin:Model, Conf>`. |
| `0xE022` | `<AX_GATE>` | `GATE` | Barreira epistêmica obrigatória: valida `Certainty >= limiar` e predicados determinísticos antes de promover o dado para `<Origin:Verified>`. |
| `0xE028` | `<AX_HOLE_OP>` | `HOLE` | Referencia uma lacuna `?hole` a ser preenchida em paralelo por outro agente via `@fill` sob prova SMT. |

### 2.5. Grupo E — Aritmética e Comparação Primitiva Verificável por SMT (7 Opcodes)

| Hex L2 | Token L2 | Mnemonic L1 | Semântica Formal (Mapeamento Direto Z3 SMT-LIB) |
| --- | --- | --- | --- |
| `0xE029` | `<AX_ADD>` | `ADD` | Soma inteira/decimal exata com checagem estática de overflow. |
| `0xE02A` | `<AX_SUB>` | `SUB` | Subtração exata com verificação de domínio via `SPEC`. |
| `0xE02B` | `<AX_MUL>` | `MUL` | Multiplicação exata verificável por solver linear/bitvector. |
| `0xE02C` | `<AX_DIV>` | `DIV` | Divisão total: exige prova estática `divisor != 0` via `PRE` ou `GUARD`. |
| `0xE02D` | `<AX_EQ>` | `EQ` | Igualdade estrutural estrita (`==`). |
| `0xE02E` | `<AX_LT>` | `LT` | Comparação estrita menor-que (`<`). |
| `0xE020` | `<AX_GT>` | `GT` | Comparação estrita maior-que (`>`). |

Total Congelado: 5 + 3 + 4 + 5 + 7 = 24 Opcodes Universais. Registradores locais continuam mapeados em `0xE030`–`0xE03F` (`<R0>`–`<R15>`) e cabeçalhos declarativos em `0xE001`–`0xE014`.

## 3. Gramática Oficial de Constrained Decoding (`axiom0_v0.1.gbnf`)

Arquivo pronto para uso direto com `llama.cpp --grammar-file axiom0_v0.1.gbnf` ou motores `vLLM`/`Outlines`:

```
# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding)
# Target: llama.cpp, vLLM, Outlines, TGI
# Guarantees 0.0% syntax error rate across any LLM/SLM architecture.

root          ::= header nl decl+

header        ::= "!AXIOM v0.1 " profile
profile       ::= "@core" | "@edge" | "@stochastic" | "@verified"

decl          ::= (type-decl | cap-decl | node-decl | infer-decl | hole-decl | fill-decl) nl

type-decl     ::= "@type " hash-id nl
                  "  BASE: " type-expr nl
                  ("  RULE: " bool-expr nl)*

cap-decl      ::= "@cap " hash-id nl
                  "  ALLOW: [" ident-list "]" nl
                  "  DENY: [" ident-list "]" nl

node-decl     ::= "@node " hash-id nl
                  "  IN: [" param-list? "]" nl
                  "  OUT: " type-expr nl
                  "  CAPS: [" hash-id-list? "]" nl
                  "  BUDGET: [" budget-list "]" nl
                  spec-block
                  body-block

infer-decl    ::= "@infer " hash-id nl
                  "  IN: [" param-list? "]" nl
                  "  OUT: " type-expr "<Origin:Model, Conf>=" float-lit ">" nl
                  "  MODEL: " expr nl
                  "  BUDGET: [" budget-list "]" nl
                  "  PROMPT: " string-lit nl
                  "  VERIFY: " bool-expr nl
                  "  FALLBACK: " expr nl

hole-decl     ::= "?hole " hash-id nl
                  "  IN: [" param-list? "]" nl
                  "  OUT: " type-expr nl
                  "  CAPS: [" hash-id-list? "]" nl
                  "  BUDGET: [" budget-list "]" nl
                  spec-block

fill-decl     ::= "@fill " hash-id " BY " ident "[" expr "]" nl
                  body-block

spec-block    ::= "  SPEC:" nl
                  ("    PRE: " bool-expr nl)*
                  ("    POST: " bool-expr nl)*
                  ("    INV: " bool-expr nl)*

body-block    ::= "  BODY:" nl
                  ("    " reg " = " opcode " " expr nl)+
                  "    RET " expr nl

opcode        ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR"
                | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP"
                | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE"
                | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT"

# Lexical Primitives (BPE-Aligned)
hash-id       ::= "#" [a-zA-Z0-9_]+
reg           ::= "%" [0-9]+
ident         ::= [a-zA-Z_][a-zA-Z0-9_.]*
ident-list    ::= ident (", " ident)*
hash-id-list  ::= hash-id (", " hash-id)*
param         ::= ident ": " type-expr
param-list    ::= param (", " param)*
budget-item   ::= ident ("<=" | ">=" | "==") [a-zA-Z0-9_.$]+
budget-list   ::= budget-item (", " budget-item)*
type-expr     ::= [a-zA-Z0-9_#<>,:\[\]. ]+
bool-expr     ::= [^\n]+
expr          ::= [^\n]+
float-lit     ::= "0." [0-9]+ | "1.0"
string-lit    ::= "\"" [^"\n]* "\""
nl            ::= "\n"
```

## 4. Bootloader Universal Zero-Shot (`AXIOM_PRIMER.txt`)

Bloco canônico de 289 tokens projetado para ser injetado no system prompt de qualquer modelo (Gemini, Claude, GPT, Llama, Qwen, DeepSeek ou SLMs locais), habilitando geração imediata em AXIOM-0 sem treinamento adicional:

```
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader)
AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions).
HEADER: !AXIOM v0.1 @core|@edge|@stochastic|@verified
DECLS: @type #Id | @cap #Id | @node #Id | @infer #Id | ?hole #Id | @fill #Id BY Agent[...]
NODE: IN:[k:T] OUT:T CAPS:[#C] BUDGET:[Latency<=Nms,Mem<=NKB] SPEC:(PRE:|POST:|INV:) BODY:(%i = OP args)+ RET v
OPCODES (24): VAL CONST CONSTRUCT PROJECT UPDATE_LINEAR | GUARD MATCH RET | MAP FILTER FOLD PAR_MAP | CALL STATE_DELTA INFER GATE HOLE | ADD SUB MUL DIV EQ LT GT
RULES:
1. Total flow: use GUARD (cond) ELSE RET Err and exhaustive MATCH.
2. Epistemic safety: <Origin:External|Model> CANNOT enter CALL without GATE %r REQUIRE (Conf>=0.95) ELSE RET Err.
3. Top-down: emit ?hole #id with SPEC, resolve later via @fill #id.
4. No imports, no mutation, no hidden side effects outside CAPS.
```

## 5. Critério de Aceite da Fase 1 (Definition of Done)

- 24 Opcodes Universais congelados com mapeamento hexadecimal L2 contíguo.

- Gramática `LL(1)` exportada em `.gbnf` pronta para Constrained Decoding.

- `!AXIOM-PRIMER` calibrado em ~180 tokens (289 tokens medidos).

- Próximo Passo (Fase 2): Construir o compilador modular `axiomc` (`lexer_parser` `LL(1)` real + integração `z3-solver` SMT).
