---
title: RT-02_unclosed_bracket.ax
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-02_unclosed_bracket.ax
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a-pocs/rt-02-unclosed-bracket/index.html
---

# RT-02_unclosed_bracket.ax

```
!AXIOM v0.1 @core
@node #unclosed_bracket
  IN: [n: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  SPEC:
    PRE: n >= 0
    POST: OUT >= 1
  BODY:
    %0 = ADD [n, 1
    RET %0
```
