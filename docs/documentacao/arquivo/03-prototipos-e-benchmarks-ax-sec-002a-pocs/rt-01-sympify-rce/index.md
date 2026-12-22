---
title: RT-01_sympify_rce.ax
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-01_sympify_rce.ax
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a-pocs/rt-01-sympify-rce/index.html
---

# RT-01_sympify_rce.ax

```
!AXIOM v0.1 @verified
// Frozen PoC RT-01: Arbitrary Python eval via sympify.__builtins__ in PRE:
// (Index resolved dynamically in redteam_v2_deep_audit.py across CPython builds)
@node #rt01_dos
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=1ms]
  SPEC:
    PRE: 9**9**7 >= 0
    POST: OUT >= 0
  BODY:
    %0 = CONST 1
    RET %0
```
