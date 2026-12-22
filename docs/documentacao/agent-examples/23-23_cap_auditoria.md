---
title: Efeito auditado via @cap
tier: example
lang: pt
source: examples/casos_de_uso/23_cap_auditoria.ax
html: documentacao/agent-examples/23-23_cap_auditoria/index.html
---

# Efeito auditado via @cap

Expected: PROVED; group: composicao.

```axiom
!AXIOM v0.1 @core

@cap #AuditLog
  ALLOW: [Record]
  DENY: [Delete, NetworkExternal]

@node #registrar_total
  IN: [total: Int64, log: @cap#AuditLog]
  OUT: Int64
  CAPS: [#AuditLog]
  BUDGET: [Latency<=5ms, Calls<=1, Mem<=4KB]
  SPEC:
    PRE: total >= 0 AND total <= 1000000
    POST: OUT >= 0 AND OUT <= 1000000
    TEST: [42] => 42
  BODY:
    %registrado = CALL log.Record [total]
    RET total
```
