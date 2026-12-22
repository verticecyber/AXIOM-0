---
title: RT-05_native_asan_stack_overflow.ax
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-05_native_asan_stack_overflow.ax
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a-pocs/rt-05-native-asan-stack-overflow/index.html
---

# RT-05_native_asan_stack_overflow.ax

```
!AXIOM v0.1 @core
@node #inf_rec
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=1000000]
  SPEC:
    TEST: [1] => 0
  BODY:
    %0 = CALL #inf_rec [x]
    RET %0
```
