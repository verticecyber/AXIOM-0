---
title: AX-SEC-002A (v1.1) — Consolidated Adversarial Audit Evidence Archive
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/MANIFEST_AX_SEC_002A.md
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a/manifest-ax-sec-002a/index.html
---

# AX-SEC-002A (v1.1) — Consolidated Adversarial Audit Evidence Archive

- Artifact ID: `AX-SEC-002A`

- Version: `v1.1`

- Date: `12/12/2026`

- Target Baseline: `AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip` (`sha256: ca801c9ec8ebc530b8e8676dec3256ba3c8652ef373a359c3e90a045f5610648`)

## Included Audit Artifacts

- `MUSE_META_AUDITORIA_ADVERSARIAL_v2.0.0.md` — Full external red-team report (`P0-01..P0-30`, `P1-01..P1-29`, `P2-01..P2-14`).

- `redteam_v2_deep_audit.py` — Executable zero-modification regression & red-team harness (`python3 -B redteam_v2_deep_audit.py --repo <unpacked_v2.0.0_zip>`).

- `live_c11_asan_ubsan_RT03_RT04_RT05_RT06.log` — Live GCC `-fsanitize=address,undefined -Wall -Wextra -Werror` raw `stdout`/`stderr` proving `RT-03` (`UBSan` signed overflow), `RT-04` (`-Werror=format-truncation`), `RT-05` (`ASan` stack-overflow), and `RT-06` (plaintext-export indentation corruption).

- `transcript_session1_RT01_RT02_raw.log` — Captured raw sandbox `stdout`/`stderr` proving `RT-01` (`sympy.sympify` RCE writing `/tmp/ax_sympify_rce` + `9**9**7` DoS, elevating Muse `P2-01` to `P0`) and `RT-02` (`%0 = ADD [n, 1` accepted through codegen), explicitly labeled with provenance so external re-auditors can re-verify against the clean `AX-V2-001A` archive.

- `pocs/*.ax` — Standalone frozen `.ax` PoC inputs.
