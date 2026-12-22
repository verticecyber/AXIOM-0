---
title: Agents
tier: normative
lang: en
source: docs/study/agents.html
html: study/agents.html
---

# Agents

Write a capsule, check its contract, and read the result. Use the CLI first or call the same verifier from an MCP client.

## First pass

- Write a complete capsule, starting with the input types and contract. Use this [accepted example (PT)](../documentacao/agent-examples/01-01_soma_limitada.md) as a template.

- Run `axiom check` or call the same verifier via MCP. The [Quickstart](quickstart.md#expected-output) shows the commands and MCP handshake.

- If rejected, read the delta: identify the failed clause, witness and register chain. The [overflow example (PT)](../documentacao/agent-examples/08-08_soma_transbordante_rejeitada.md) shows what to look for.

Scoped GBNF can restrict generated syntax when the operator loads it in the sampler. Verification still runs in the toolchain.

## Holes

`?hole` is an unimplemented contract. `@fill` is a body offered against it. A fill received over the network is authenticated only when the worker verifies its axucan2 token (Ed25519 delegation chain, single-use `jti`) before execution; unauthenticated dispatches are refused fail-closed. Legacy HMAC macaroons (axucan1.) verify for compatibility only and grant no public-key delegation.

Prefer a file plus `axiom check` over any message envelope. Read the reported tier and verdict. The delta explains a rejection.
