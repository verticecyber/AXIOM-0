# Security Policy (`0.9.0-alpha` Research Preview)

AXIOM-0 `0.9.0-alpha` is an experimental research preview undergoing active post-audit remediation (`AX-PLAN-001 v5.1`, Phases 17–25).
Do **not** expose `axiom mcp`, `AxiomWorkerNodeServer` (`!AXIOM-MSG`), `AxiomRegistryHTTPServer`, or untrusted `.ax`/`.l0` inputs to untrusted networks or multi-tenant hosts until Phases 18–24 are marked `CLOSED_VERIFIED`.
All known red-team P0 findings are tracked as executable tests in `tests/adversarial/test_p0_regression_matrix.py`.
