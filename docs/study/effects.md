---
title: Capabilities
tier: normative
lang: en
source: docs/study/effects.html
html: study/effects.html
---

Trust

    Normative5 min

# Capabilities

An effect is a name on a policy the operator signed. The capsule does not grant itself that policy.

Source · Phase 20 · axiomc/policy.py

    policy, not a second declaration
@cap #Vault ALLOW: [Read] DENY: [ExportRawKeys] @node #settle IN: [id: Int64, v: @cap#Vault] OUT: Int64 CAPS: [#Vault] BUDGET: [Calls= 0 BODY: %bal = CALL v.Read [id] RET %bal ALLOW and DENY come from the operator policy, not from a second @cap later in the file. A duplicate capability is a parse error.DENY wins. An operation in both lists is denied.Without a host handler, the call is denied. There is no default-allow.A capsule cannot sign its own authority. MCP tools reject authority passed in the call arguments. Latency budgets are declared, and some tests measure them, but a millisecond ceiling is not a proof. Steps, calls, and memory are the bounds the language can actually refuse.

    [PreviousTaint](taint.html)
    [NextAbstention](abstention.html)
