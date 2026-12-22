---
title: União Approved/Rejected tipada
tier: example
lang: pt
source: examples/casos_de_uso/18_uniao_aprovado.ax
html: documentacao/agent-examples/18-18_uniao_aprovado/index.html
---

# União Approved/Rejected tipada

Expected: PROVED; group: tipos.

```axiom
!AXIOM v0.1 @core

@node #aprovar_limite
  IN: [valor: Int64]
  OUT: Union[Approved: Int64, Rejected: Enum[ForaDoLimite]]
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: valor >= 0 AND valor <= 1000000
    POST: (OUT is Approved(v)) => (v >= 0 AND v <= 1000000)
  BODY:
    %guard = GUARD (valor <= 10000) ELSE RET Rejected.ForaDoLimite
    RET Approved(valor)
```
