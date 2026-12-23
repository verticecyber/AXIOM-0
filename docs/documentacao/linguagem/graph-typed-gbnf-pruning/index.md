---
title: Graph Workspace, Operand-Typed GBNF & Step Pruning (`0.9.0-alpha`)
tier: reference
lang: pt
source: docs/graph-typed-gbnf-pruning.md
html: documentacao/linguagem/graph-typed-gbnf-pruning/index.html
---

# Graph Workspace, Operand-Typed GBNF & Step Pruning (`0.9.0-alpha`)

- `axiomc/graph_workspace.py`: In-memory transactional capsule graph re-verifying reverse dependency cones on contract edits (~15–30 ms on a 55-node synthetic graph in Python).

- `axiomc/gbnf_gen.py`: Scoped GBNF generator restricting operand types and direct register taint.

- `axiomc/step_checker.py`: Partial-body constraint feasibility check (hardening against `SMTUnknown` fail-open scheduled in Phase 18).
