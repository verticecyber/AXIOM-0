# AGENTS.md — Operational Notes for Coding Agents (`0.9.0-alpha` Research Preview)

1. Read `spec/SPEC_v0.9_Semantic_Draft.md` for the normative `Int64`, `UInt*`, `Decimal<0..6>`, `Float32/64`, taint, and error-code (`1001..1021`) semantics.
2. Connect via `axiom mcp` for local capsule checking (`axiom_check`), C11 execution (`axiom_run`), scoped GBNF (`axiom_scoped_gbnf`), CEGIS constant synthesis (`axiom_synth`), and workspace graph operations (`axiom_graph_*`).
3. Experimental targets (`aarch64`, `wgsl`, `cuda`) live under `axiomc/experimental/` and require `--experimental-target` on the CLI (`experimental_ack=true` in MCP); they are not silicon-verified in CI.
4. Consult `REMEDIATION_STATUS_v0.9.0-alpha.md` and `tests/adversarial/test_p0_regression_matrix.py` for open security and soundness items under remediation in Phases 18–25.
