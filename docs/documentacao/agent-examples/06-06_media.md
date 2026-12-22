---
title: Média inteira de dois valores
tier: example
lang: pt
source: examples/casos_de_uso/06_media.ax
html: documentacao/agent-examples/06-06_media/index.html
---

# Média inteira de dois valores

Expected: PROVED; group: fundamentos.

```axiom
!AXIOM v0.1 @core

@node #media_de_dois
  IN: [a: Int64, b: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [10, 20] => 15
  BODY:
    %soma = ADD [a, b]
    %media = DIV [%soma, 2]
    RET %media
```
