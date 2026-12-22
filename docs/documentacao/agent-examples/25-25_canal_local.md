---
title: Canal local CHAN/SEND/RECV
tier: example
lang: pt
source: examples/casos_de_uso/25_canal_local.ax
html: documentacao/agent-examples/25-25_canal_local/index.html
---

# Canal local CHAN/SEND/RECV

Expected: PROVED; group: composicao.

```axiom
!AXIOM v0.1 @async

@node #eco_via_canal
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB, Queue<=4]
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT == x
    TEST: [42] => 42
  BODY:
    %canal = CHAN_NEW [2]
    %enviado = SEND [%canal, x]
    %recebido = RECV [%canal]
    RET %recebido
```
