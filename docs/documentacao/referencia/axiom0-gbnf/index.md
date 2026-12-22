---
title: axiom0_v0.1.gbnf
tier: reference
lang: pt
source: spec/axiom0_v0.1.gbnf
html: documentacao/referencia/axiom0-gbnf/index.html
---

# axiom0_v0.1.gbnf

```
# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding — v0.9.0-alpha Phase 19)
root ::= header nl decl+
header ::= "!AXIOM v0.1 " profile
profile ::= "@core" | "@edge" | "@stochastic" | "@verified" | "@systems" | "@tensor" | "@finance" | "@async" | "@multitheory"
decl ::= (type-decl | cap-decl | node-decl | infer-decl | hole-decl | fill-decl | equiv-decl) nl
type-decl ::= "@type " hash-id nl " BASE: " type-expr nl (" RULE: " bool-expr nl)*
cap-decl ::= "@cap " hash-id nl " ALLOW: [" ident-list "]" nl " DENY: [" ident-list "]" nl
node-decl ::= "@node " hash-id nl " IN: [" param-list? "]" nl " OUT: " type-expr nl " CAPS: [" hash-id-list? "]" nl " BUDGET: [" budget-list "]" nl (" DOMAIN: " profile nl)? (" TIER: " tier nl)? spec-block body-block
infer-decl ::= "@infer " hash-id nl " IN: [" param-list? "]" nl " OUT: " type-expr "<Origin:Model, Conf>=" float-lit ">" nl " MODEL: " expr nl " BUDGET: [" budget-list "]" nl " PROMPT: " string-lit nl " VERIFY: " bool-expr nl " FALLBACK: " expr nl
hole-decl ::= "?hole " hash-id nl " IN: [" param-list? "]" nl " OUT: " type-expr nl " CAPS: [" hash-id-list? "]" nl " BUDGET: [" budget-list "]" nl (" DOMAIN: " profile nl)? (" TIER: " tier nl)? spec-block
fill-decl ::= "@fill " hash-id " BY " ident "[" expr "]" nl body-block
equiv-decl ::= "@equiv " hash-id " " hash-id nl
tier ::= "SMT_PROVED" | "FUZZ_BOUNDED" | "FUZZ_100K" | "RUNTIME_CHECKED"
spec-block ::= " SPEC:" nl (" PRE: " bool-expr nl)* (" POST: " bool-expr nl)* (" INV: " bool-expr nl)* (" DECREASES: " expr nl)* (" TEST: " expr nl)*
body-block ::= " BODY:" nl (" " reg " = " opcode " " expr nl)+ " RET " expr nl
opcode ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR" | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP" | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE" | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "LOOP" | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW" | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"
hash-id ::= "#" [a-zA-Z_][a-zA-Z0-9_]*
reg ::= "%" ([a-z][a-z0-9_]* | [0-9]+)
ident ::= [a-zA-Z_][a-zA-Z0-9_.]*
ident-list ::= ident (", " ident)*
hash-id-list ::= hash-id (", " hash-id)*
param ::= ident ": " type-expr
param-list ::= param (", " param)*
budget-item ::= ident ("<=" | ">=" | "==") [a-zA-Z0-9_.$]+
budget-list ::= budget-item (", " budget-item)*
type-expr ::= [a-zA-Z0-9_#<>,:\[\]. ]+
bool-expr ::= [^\n]+
expr ::= [^\n]+
float-lit ::= "0." [0-9]+ | "1.0"
string-lit ::= "\"" [^"\n]* "\""
nl ::= "\n"
```
