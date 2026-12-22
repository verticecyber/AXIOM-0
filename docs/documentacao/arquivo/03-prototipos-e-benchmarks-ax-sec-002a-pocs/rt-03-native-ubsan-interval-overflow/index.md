---
title: RT-03_native_ubsan_interval_overflow.ax
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-03_native_ubsan_interval_overflow.ax
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a-pocs/rt-03-native-ubsan-interval-overflow/index.html
---

# RT-03_native_ubsan_interval_overflow.ax

```
!AXIOM v0.1 @core
@node #ub_interval_overflow
  IN: [x: Int64, y: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=4]
  SPEC:
    PRE: x >= 9223372036854775807 AND y <= 2
    POST: OUT >= 0
    TEST: [9223372036854775807, 2] => 0
  BODY:
    %0 = ADD [x, y]
    %1 = ADD [9223372036854775807, 2]
    RET %1
```
