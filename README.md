<p align="center">
  <img src="docs/assets/banner.svg" alt="AXIOM-0 — AI-Native Programming Language. Bit-Precise Formal Verification." width="100%">
</p>

<h1 align="center">AXIOM-0</h1>

<p align="center"><strong>Intent as Contract. Proof as Compiler.</strong></p>

<p align="center">
  <a href="#status"><img alt="Status: 0.9.0-alpha Research Preview" src="https://img.shields.io/badge/Status-0.9.0--alpha%20Research%20Preview-orange.svg"></a>
  <a href="#license"><img alt="License: Apache-2.0 OR MIT" src="https://img.shields.io/badge/License-Apache--2.0%20OR%20MIT-blue.svg"></a>
  <img alt="Verifier: Z3 QF_BV" src="https://img.shields.io/badge/Verifier-Z3%20QF__BV-informational.svg">
  <img alt="Runtime: C11 / WASM" src="https://img.shields.io/badge/Runtime-C11%20%2F%20WASM-informational.svg">
</p>

## Versions at a glance

- Syntax: !AXIOM v0.1
- Specification: SPEC v0.9 ([spec/SPEC_v0.9.md](spec/SPEC_v0.9.md))
- Package: 0.9.0-alpha (`0.9.0a1`)

1. Write a capsule
2. Ask for a check — `./axiom check <file>.ax`
3. Interpret the result (verdict in the receipt)

AXIOM-0 is an AI-native programming language and verifiable inter-agent
protocol, designed for the way language models actually work: generating
tokens under uncertainty, without persistent memory, inside a finite
context budget.

Instead of asking a model to write code and hope it is correct, AXIOM-0
makes the model declare a **contract** first — preconditions,
postconditions, effects, capabilities — and lets a bit-precise verifier
decide whether the capsule honors it. When it does not, the model gets a
structured repair delta, not a stack trace.

> **FUBU — For Us, By Us.** A language whose client is the AI: contracts
> instead of comments, uncertainty as a typed value instead of a hidden
> failure mode, and proof as a compiler pass instead of a review ritual.

## Why

LLM-generated code fails in ways human code does not: plausible-looking
arithmetic that overflows at the boundary, untrusted text flowing into
privileged actions, fabricated confidence, silent assumption drift
between agents. AXIOM-0 attacks those failure modes structurally:

- **Capsules, not files.** The unit of code is a small SSA capsule with a
  machine-checkable contract (`PRE` / `POST` / `TEST`) attached to the body.
- **Bit-precise proof.** `Int64` is verified as `BitVec(64)` in Z3
  (QF_BV), so overflow, division and shift semantics match the hardware
  exactly. `PROVED` means the postcondition holds for every input
  satisfying the precondition — with satisfiability and non-vacuity
  checked, never assumed.
- **Epistemic taint.** Data from the outside world or from a model
  carries its origin in the type. It reaches a capability only through a
  `GATE` whose predicate is proved against an Architect-signed policy.
  Tautologies do not declassify.
- **Capabilities, not ambient authority.** Effects are explicit `@cap`
  declarations governed by external policy, fail-closed without a handler.
- **Honest verdicts.** `PROVED`, `FUZZ_BOUNDED` and `RUNTIME_CHECKED` are
  disjoint statuses. Weaker tiers never print the stronger word.
- **Typed abstention.** A model that does not know can say so,
  structurally: `Escalated` results and `Union[Ok, Uncertain]` instead of
  invented confidence.

<p align="center">
  <img src="docs/assets/gate-taint.svg" alt="The GATE: untrusted data crosses into trusted territory only through a proved predicate" width="100%">
</p>

## A capsule

```text
!AXIOM v0.1 @verified
@node #increment
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=16]
  SPEC:
    PRE: x >= 0 AND x < 1000000
    POST: OUT == x + 1
  BODY:
    %next = ADD [x, 1]
    RET %next
```

Remove the `POST`, or make the `PRE` contradictory, and the verifier
rejects the capsule: vacuous proof is treated as a bug, not a feature.

## Status

> **Research preview — v0.9.0-alpha, under adversarial remediation.**
>
> An earlier internal baseline carried release labels it had not earned.
> An external red-team audit quarantined it, and the project is being
> rebuilt phase by phase. Each phase closes only after an independent
> re-audit re-executes the adversarial test matrix against the delivered
> artifact. Claims in this README are limited to what the phase gates
> have verified.

| Phase | Scope | State |
| :--- | :--- | :--- |
| 17 · AX-TRUTH | Quarantine, claim revocation, honest status | ✅ Closed (externally re-audited) |
| 18 · AX-PARSE-SAFE | Parser safety, no silent truncation | ✅ Closed (externally re-audited) |
| 19 · AX-SOUND-SMT | Bit-precise QF_BV semantics, non-vacuous proof | ✅ Closed (externally re-audited) |
| 20 · AX-TAINT-CAP | Taint lattice, GATE, capability policy | ✅ Closed (externally re-audited, Round 4 on `c89b6b7`; Rounds 1–3 rejected on the way) |
| 21 · AX-MERKLE-SEC | Content-addressed identity, signed registry | ✅ Closed (peer re-audited 2026-12-14 on `65d479f`) |
| 22 · AX-NATIVE-SAFE | Native runtime memory safety | ✅ Closed (peer re-audited 2026-12-14, round 2 on `71eab72`; round 1 rejected on the way) |
| 23 · AX-BACKEND-PARITY | Differential backend parity | ✅ Closed (peer re-audited 2026-12-14 on `3d03410`) |
| 24 · AX-PROTO-ZERO-TRUST | Authenticated inter-agent protocol | ✅ Closed (peer re-audited 2026-12-14, round 2 on `794aeed`; round 1 rejected on the way) |
| 25 · AX-EVAL-REAL | Live multi-LLM evaluation, real BPE accounting | ✅ Closed (peer re-audited 2026-12-14, round 2 on `8103b9c`; round 1 rejected on the way) — live runs remain pending external execution, fail-closed unavailable until then |
| 26 · AX-TIER-FIDELITY | Tier fidelity across MCP/graph/registry/LSP/equivalence | CLOSED_VERIFIED — independent re-audit passed on published HEAD 72d9a2960f06ae21e040cca13798c457bb50283f. Evidence: F26 40/40; make test 353 + 220, zero failures and skips; F24+F26 54/54 under -W error::ResourceWarning; strict builds with SOURCE_DATE_EPOCH=0 and 1893456000 reproduced committed sitemap.xml byte-for-byte (SHA-256 895510de6317db26b56405ce206ed0b3ae2770686bb208abecd6efcc87c2e2aa). See docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. Phase 27 closed as CLOSED_VERIFIED in this publication (next row). |
| 27 · AX-FUZZ-PROPERTY | Fuzz requires an output property | ✅ CLOSED_VERIFIED — independent peer re-audit passed on published HEAD 24abd7e95567764ebd880d17c78b354cded1df7a. Inheritance: the Phase 26 minimum guard (`NO_OUTPUT_PROPERTY` at the source, five surfaces) kept without redefinition; Phase 27 completed the semantics (guard precedes vacuous-PRE, `obligations_checked` counts only real property obligations, `properties_checked` counts clauses actually evaluated) with POST/INV/OUT-type-rule acceptance and registry refusal/publish locked by the dedicated suite. Evidence (peer environment Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4): F27 suite 13 OK; adversarial discovery 233 OK; F24+F26 54 OK under -W error::ResourceWarning; main discovery 366 green after --unshallow (shallow-clone sitemap condition declared by the auditor, not a HEAD defect). See docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md. Phase 28 closed as CLOSED_VERIFIED in this publication (next row). |
| 28 · AX-FIRST-CONTACT | Executable quickstart, typed receipts, semantic-SSA examples | ✅ CLOSED_VERIFIED — independent peer re-audit passed on published HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5 (complete clone, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Evidence: F28 suite 7 OK; `./axiom` git mode 100755 with checks PROVED on the four domain examples (system Python without dependencies fails import — the quickstart installs dependencies first and the venv PATH runs); `format_typed_value` PoCs (Decimal scale/negative/zero, Float64 −0.0 sign, Int64/empty `value == raw`, Origin suffix) and real receipts verified; no `%<d>` in the domain examples; version-map line/labels/link verified; make test 373 + 240 OK; F24+F26 54 OK under -W error::ResourceWarning. See docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md. Phase 29 closed as CLOSED_VERIFIED in this publication (next row). |
| 29 · AX-DIAGNOSTICS | Localized LSP diagnostics | ✅ CLOSED_VERIFIED — independent peer re-audit passed on published HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f. Scope: real source spans on every diagnostic class (syntax token range, unknown Record field token range in `PROJECT`/`CONSTRUCT`, whole `POST:`/`PRE:` clause ranges for SMT errors), stable closed codes (`AX-LSP-SYN-001`, `AX-LSP-STATIC-001`, `AX-LSP-SMT-001`, `AX-LSP-SMT-002`), structured witness data on SMT diagnostics, and the closed named code-action set applied by effect. Fixtures A–G lock ranges, codes and actions applied to the fixture text with re-diagnosis. Evidence (peer environment Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4): F29+F26+F27+F28 suites 72 OK; make test 385 + 252 OK zero skips; F24+F26 54 OK under -W error::ResourceWarning. See docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md. Phase 30 closed as CLOSED_VERIFIED in this publication (next row). |
| 30 · AX-CONTEXT-JOURNAL | Deterministic context briefing, signed journal, unified v1.0 header | ✅ CLOSED_VERIFIED — independent peer re-audit passed on published HEAD 1ed7f85ea11072268841b601761b01b628e9ef79 (complete clone, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Scope delivered: deterministic `!AXIOM-CONTEXT v0.1` briefing compiler (`axiom context` / MCP `axiom_context_pack`) with strict P0–P3 priority layers, `ERR_CONTEXT_BUDGET_TOO_SMALL` fail-closed when P0 alone exceeds the budget, and a mandatory `TRUNCATED:` ledger (zero silent truncation, swept 1–599 tokens by the peer); signed Ed25519 `.axjournal.json` provenance sidecar stored by the Registry/Workspace with #h3 invariance by construction; unified `!AXIOM v1.0` header with per-capsule `THEORY:` declarations plus deterministic `axiom migrate --to v1.0` proven lossless over the whole examples corpus (program hashes, AX0x03 bytes and verifier statuses identical). Evidence: F30+F29+F26+F27+F28 suites 84 OK; make test 397 + 264 OK zero skips; F24+F26 54 OK under -W error::ResourceWarning. See docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md. Phase 31 closed as CLOSED_VERIFIED in this publication (next row). |
| 31 · AX-EDIT-ALGEBRA | Surgical edit algebra, semantic diff, shadow execution | ✅ CLOSED_VERIFIED — independent peer re-audit passed on published HEAD 6164fcd74b519910e2fab93360af87148f65d949 (complete clone, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Scope delivered: six typed edit operators over the AST (`replace_instr`, `add_guard`, `replace_body`, `swap_callee`, `tighten_post`, `weaken_pre`) gated by well-formedness, static analysis, a Z3 semantic-diff engine (`!AXIOM-SEMANTIC-DIFF v0.1`: input-domain delta, output equivalence on the shared domain, contract-strength delta, budget delta) and regression checks (reverse cone for `weaken_pre`, which also requires an Ed25519 architect role token; worker `tighten_post` only when strictly stronger); `SUGGESTED_EDIT_OP: add_guard(...)` on div-by-zero deltas; deterministic shadow execution (`axiom simulate` / MCP `axiom_simulate`) against a simulated host with real handlers disconnected, ordered `!AXIOM-SHADOW-EFFECTS` intents, session invariants and a signed `shadow_clearance` bound to target hash + policy digest. Evidence: F31+F30+F29+F26+F27+F28 suites 97 OK; make test 410 + 277 OK zero skips; F24+F26 54 OK under -W error::ResourceWarning. See docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md. Phase 32 delivered READY_FOR_REAUDIT in this publication (next row). |
| 32 · AX-NEGOTIATE | Z3-assisted typed negotiation protocol | ✅ CLOSED_VERIFIED — independent peer re-audit R2 passed on published HEAD `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2` (corrective round on `941e543`): typed negotiation state machine (`axiomc/negotiation.py`, `!AXIOM-MSG v0.3` in-process; authenticated channel modelled by flag `authenticated_channel=True`, axucan2 Ed25519 frames verified against the trust store; real mTLS transport (TLS handshake/certificate validation) out of scope for Phase 32) with five auditable frames (`MSG_PROPOSE_SPEC`, `MSG_CHALLENGE_SPEC`, `MSG_COUNTER_BUDGET`, `MSG_ESCALATE_UNCERTAIN`, `MSG_ACCEPT_POLICY`, wire types 0x30–0x34); zero-trust challenge re-verification in the architect's own Z3 (≤2s) for `WITNESS_OVERFLOW_REQUIRED`, `PRE_POST_CONTRADICTION` and `BUDGET_LOWER_BOUND_UNSAT`, with invalid proofs rejected as `ERR_INVALID_CHALLENGE_PROOF` against the worker quota (anti-bluff); counter-budget fills proven PRE⇒POST before quoting a larger envelope; structured `?ask` escalation; signed accept-policy revisions recorded in the provenance journal. Deterministic internal benchmark (`evals/run_negotiation_evals.py`) measures detection and token economy vs blind retries (no LLM claim). Acceptance locked by the dedicated Phase 32 suite; R2 re-executed suites 113 OK and make test 426 + 293 OK on `69a8cb8` (additive complement counterproofs in the promotion HEAD). Declared limits: no real mTLS channel (in-process session); GitHub Pages not verified; declared residuals out of criterion. See docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md. Phase 33 delivered READY_FOR_REAUDIT in this publication (next row). |
| 33 · AX-TRANSPORT-REAL | Real mTLS transport and real MCP client | ✅ CLOSED_VERIFIED — independent peer re-audit R2 passed on published HEAD `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d` (corrective rounds on `c68d5dc`/`cc17962`/`4425ad3`): real mTLS channel (`axiomc/mtls_channel.py`, TLS >= 1.3 with mandatory peer certificates, handshake over TCP before any frame, peer binding by SHA-256 fingerprint of the DER certificate tied to the expected DID via `verify_peer_binding` — no certificate, foreign CA or mismatched fingerprint fails closed before any `!AXIOM-MSG` frame) carrying the Phase 32 negotiation bilaterally over the TLS socket (`receive_frame`: signature, closed envelope, sender DID and state verified before any transition; the binding is recorded in the journal `generator.channel`); real MCP client (`axiomc/mcp_client.py`) spawning `axiom mcp` as a subprocess and speaking JSON-RPC 2.0 over stdio (`initialize`/`tools/list`/`tools/call`), no in-process calls. Acceptance locked by the dedicated Phase 33 suite; R2 re-executed suites 139 OK and make test 452 + 319 OK on `4c30ed3` (the five mandatory promotion corrections and their counterproofs land in this publication; counts above R2's are additive only). Declared limits: ephemeral loopback PKI (production PKI is operator configuration), TLS pair in threads on one machine, MCP against this repo's own server, GitHub Pages not verified, live runs pending endpoint/keys. See docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md. Phase 34 delivered READY_FOR_REAUDIT in this publication (next row). |
| 34 · AX-NEGOTIATE-MP | Real multi-process negotiation over mTLS | ✅ CLOSED_VERIFIED — independent peer re-audit R1 passed on published HEAD `5c2fda961913719a1f7f291a340bd925374d3794` (corrective rounds on `03ac51b`/`1e8c68e`): separate-process architect/worker driver (`axiom negotiate --role server|client`, `axiomc/negotiation_mp.py`) over real mTLS TCP with operator PKI files and the peer certificate pinned by fingerprint bound to the expected DID (`verify_peer_binding` on both ends before any frame); full bilateral exchange propose→challenge/counter/escalate→signed accept over the wire with target/context binding, closed envelopes and quota strikes from Phases 32–33; architect journal signed Ed25519 carrying the minted `generator.channel` binding, client journal unsigned with the peer channel recorded; typed CLI failures (stderr JSON, rc=2, no journal written). Acceptance locked by the dedicated Phase 34 suite; R1 re-executed suites 148 OK and make test 461 + 328 OK on `5c2fda9` (the three mandatory promotion corrections and their counterproofs land in this publication; counts above R1's are additive only). Declared freshness limit: frames carry no nonce or cross-session binding beyond target — cross-session replay of a challenge for the same spec and replay of an accept are accepted (the signer is already authenticated on the mTLS channel, so no privilege gain, but no freshness guarantee); minted-binding repointing via `object.__setattr__` fails snapshot validation, while private-token/introspection forgery remains the declared in-process residual. Declared limits: separate processes on one machine over loopback TCP, operator PKI, GitHub Pages not verified, live runs pending endpoint/keys. See docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md. Phase 35 delivered READY_FOR_REAUDIT in this publication (next row). |
| 35 · AX-DOC-EXAMPLES | Complete documentation and real use cases | ✅ CLOSED_VERIFIED — independent peer re-audit R2 passed on published HEAD `348685d2d677a27aefa08cad8809c21df12c159e` (corrective round on `b7c38f1d`): complete documentation refresh including the generated site, with a new “Exemplos práticos” section and thirty real, executable use-case capsules in `examples/casos_de_uso/` (manifest-locked, each verified by the real SMT pipeline with its declared status — proved examples and intentional rejections), covering point by point integer arithmetic, limits/overflow, flow and loops with invariants, record/union/Decimal/bit types, composition/capabilities/holes/channels/embedded tests, and the agent workflows (context + signed journal, verified surgical edit, negotiation anti-bluff, content-addressed registry). Documentation pages carry the exact `.ax` sources, locked against drift by the dedicated Phase 35 suite (every case verified through the full `axiom check` CLI path; exact flow commands and index status lines locked against the manifest; the case-27 `TRUNCATED:` ledger reproduced for real with the shipped example journal). R2 re-executed suites 154 OK and make test 467 + 334 OK on `348685d2` (additive counterproofs in the promotion HEAD). Declared limits: GitHub Pages deploy not verified (the generated tree is byte-verified); the negotiate flow is covered for real by the Phase 34 suite. See docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md. Phase 36 delivered READY_FOR_REAUDIT in this publication (next row). |
| 36 · AX-SITE-TRUTH-AND-AI-FIRST | Single truth on the live site, AI-only surface, post-F35 hardening | ✅ CLOSED_VERIFIED — independent peer re-audit R2 passed on published HEAD `87422bc9f3132019be34397a1f5dee6047ceef29` (corrective round on `946dd438`; R1 PoC found 446 broken status-bar hrefs, fixed by deriving bar depth from the output URL and locked by a full-site href resolver — peer independently resolved 52,976 internal hrefs, zero broken): the generated site no longer ships 223 broken `raw/master` view links or the `releases/latest` fetch (source override without `data-md-component="source"`); the 6.2KB status wall per page is replaced by a compact one-line status/provenance bar (full ledger only on the status page); search tokenizes `_`/`#` correctly and the index shrank from 3.95MB to ~2.5MB; `.ax` blocks get an embedded Pygments lexer with byte-for-byte text parity; status badges, light+dark palette, mobile-safe tables/code, exactly one `<h1>` per page; the long-standing live surfaces (`docs/study/status.html`, `docs/llms.txt`, root `llms.txt`, `AGENTS.md`) now tell the same truth, and the build emits an AI-only `llms.txt`. Post-F35 honesty pass: cases 08/12/27/29/30 corrected (real journal hashes, real witness parameter, Merkle-only integrity claim, no fixed solver witness), `axiom run` on unproved modules fails typed (rc=1, no traceback), overflow-domain notes and a proved `OUT == x` channel post. Zero new dependencies (`requirements.lock` untouched). Acceptance locked by the dedicated Phase 36 suite; R2 re-executed suites 165 OK and make test 478 + 345 OK on `87422bc9`. Declared limit: GitHub Pages deploy not verified (the generated tree is byte-verified). See docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md. Phase 37 is READY_FOR_REAUDIT; independent re-audit is pending. |
| 37 · AX-AGENT-MODE | Agent-first documentation surfaces and clean Markdown mirrors | ✅ CLOSED_VERIFIED — independent peer re-audit R2 passed on published HEAD `59123bd4b9cef034b3802cd131a22e59484b53bf` (corrective round on `6d6278c7`; R1 blockers BF37-PEER-01/02 closed: idempotent study injection with exactly one alternate/CSS/nav/script per page, sitemap regenerated on the published base). Agent reading mode in four generated layers — compact `llms.txt` routing, structured `agent-index.json` manifest (275 documents with tier/lang/hash/budget metadata), clean per-page Markdown mirrors discovered via `<link rel="alternate">`, and the normative-only `llms-normative.txt` bundle — plus progressive-copy UI controls on the landing, study and documentation surfaces. Zero new dependencies. R2 re-executed suites 177 OK and make test 490 + 357 OK on `59123bd4`. Declared limits: GitHub Pages deploy not verified (generated tree byte-verified); OS clipboard and assistive technologies out of reach, as declared. See docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md. At that verdict Phase 38 remained PLANNED; it closed as CLOSED_VERIFIED in this publication (next row). |
| 38 · AX-ADOPTION | Reproducible adoption track: pinned install on CPython 3.11/3.12, PR CI, agent documentation track, two pure pilots | ✅ CLOSED_VERIFIED — independent peer re-audits R4/R5 passed on candidate `c15ddfd094547e6be5f9235e6741a464cbc628fc` published byte-identical on main as `5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060` (verdict archived in `docs/project/auditoria-fase38/AX-PHASE38-002_VEREDITO_PEER_R5.md`). Remote CI run 51333307421 green (smoke 3.11/3.12 + full 3.12); cold-agent baseline real and validated (TTFP 66s, POST-repair with PRE identical, tokens unavailable with cause); candidate Pages verified 10/10 HTTP 200 with matching hashes. BF38-PEER-01 (post-squash sitemap drift) corrected in this promotion by regenerating over current main history. Nothing was promoted with pendings — cold-agent, remote-CI and candidate-Pages evidence were all observed before this promotion. At that publication, Phase 39 was IN_PROGRESS. |
| 39 · AX-LOCAL-ORACLE | Local agent loop and minimal proof provenance (oracle worker, obligation receipts, scoped repair preview) | ✅ CLOSED_VERIFIED on audited candidate `125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69`. Corrective review verified target binding, mandatory repair cases, complete replay and the descriptor. Juan waived the G39-FUBU cold sample. Phase 40 was PLANNED at that closure. Record: `docs/project/auditoria-fase39/AX-PHASE39-003_FECHAMENTO.md`. |
| 40 · AX-WORKSPACE | Multipackage workspace, contract composition, local transactions and compatible upgrade | ✅ CLOSED_VERIFIED on audited candidate `b692956ff34642652219223289e48b850f399d4d`. Real cold-session acceptance passed with verified repair and application. Promoted as `ca22d0b960b4039ecadfe52a366ac4f52036497f` via PR #4. Record: `docs/project/auditoria-fase40/AX-PHASE40-003_FECHAMENTO.md`. |
| 41 · AX-HOST-ABI | Versioned host capabilities, structured execution and recoverable state | ✅ CLOSED_VERIFIED. Audited candidate `20439b94`; promoted by [PR #5](https://github.com/verticecyber/AXIOM-0/pull/5) on `main` at `cc507f1028b4be0171b2b621437d035e011a942a`. |
| 42 · AX-STDLIB-RELEASE | Minimal standard library, clean installation and reproducible release candidate | 🔄 IN_PROGRESS on `f42/exec`. Opening: `docs/project/auditoria-fase42/AX-PHASE42-000_ABERTURA.md`. |

Words like "zero-trust" and "bit-for-bit parity" were revoked once.
They return only with evidence, phase by phase.

## Backend maturity

| Target | Maturity in `0.9.0-alpha` | Notes |
| :--- | :--- | :--- |
| **C11** (`codegen_c.py` + `axiom_rt.h`) | Primary reference runtime | Checked 64-bit two's-complement arithmetic, bounded linear arena, structured concurrency |
| **x86_64 ELF64** (`codegen_x86_64.py`) | Active scalar subset | Up to 6 scalar parameters, local `@node` calls; differential parity in Phase 23 |
| **WebAssembly** (`codegen_wasm.py`) | Active (Phase 23) | `Int64` overflow/div-by-zero guards trap like C11; one documented fail-closed divergence: Wasm DDIV traps 1005 when the intermediate leaves `Int64` even if the final quotient fits. No bit-for-bit parity claim beyond the differential evidence |
| **`axiom-native`** (standalone C11) | Experimental subset | 22-opcode scalar subset, interval checking; hardening in Phase 22 |
| **aarch64 / WGSL / CUDA** | Quarantined prototypes | Behind `--experimental-target`; not silicon-verified in CI |

<p align="center">
  <img src="docs/assets/merkle-dag.svg" alt="Content-addressed Merkle-DAG identity (Phase 21)" width="100%">
</p>

## Quickstart

```bash
git clone https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
pip install -e ".[smt,dev]"
python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax
python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

## Practical examples (30 real use cases)

Thirty executable capsules in
[`examples/casos_de_uso/`](https://github.com/verticecyber/AXIOM-0/tree/main/examples/casos_de_uso)
— one per language point — each verified through the full
`axiom check` CLI path (static/policy/profile gates + Z3) and indexed
by [`manifest.json`](https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/manifest.json):

- **Fundamentals:** bounded add/sub/div/max/clamp/mean with contracts.
- **Limits & overflow:** bounded multiply, an overflow-rejected sum
  with its SMT witness, absolute value, monotonic accumulator.
- **Flow & loops:** sign/age-band/discount selection by arithmetic
  masks, loops with `INV`/`DECREASES` termination proofs.
- **Types:** `Record` CONSTRUCT/PROJECT, Approved/Rejected unions,
  fixed-scale `Decimal<2>` money, bit-field extraction.
- **Composition:** `CALL` between proved nodes, `@cap` audit effects,
  `?hole` contracts, local channels, embedded `TEST` vectors.
- **Agent workflows:** context briefing + signed journal, verified
  surgical edits, Z3-assisted negotiation (anti-bluff), and the
  content-addressed `#h3_` registry.

Try one:

```bash
axiom check examples/casos_de_uso/01_soma_limitada.ax --json
axiom run examples/casos_de_uso/15_soma_ate_n.ax --ints 10
axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json   # correct rejection, with witness
```

The [generated documentation](https://verticecyber.github.io/AXIOM-0/documentacao/exemplos/00-indice/)
presents every case with its real problem, exact source, verification
command and proved guarantee.

The toolchain also exposes an MCP server (`axiom mcp`) so agents can
check capsules, run them, generate scoped GBNF grammars and synthesize
constants without leaving their loop.

The [project site](https://verticecyber.github.io/AXIOM-0/) carries a
short study path and the complete searchable documentation. Its
playground validates capsule shape in the browser only — real proof
runs in the toolchain, never in JavaScript, and the page will never
print `PROVED` for you.

## Explicitly out of scope for the 0.9.x series

1. **Not a replacement for Python, Rust or C++.** AXIOM-0 targets small,
   contract-critical capsules: policy checks, bounded arithmetic and
   fixed-point kernels, FFI/LLM boundary validation. Not CRUD, not web
   servers, not general software engineering.
2. **No debugger, no REPL, no broad standard library, no ambient I/O.**
   All external I/O crosses explicit `@extern` / `@cap` handlers in the
   host application.
3. **Side channels** (timing, cache, power, host-observable exit codes)
   are outside the 0.9.x threat model.
4. **Live LLM evaluation is pre-registered, not yet executed.** Protocol
   `AX-EVAL-PROTO-001` (Phase 25) is frozen with independent held-out
   tasks, executed Python/Rust baselines where a toolchain exists,
   total-loop BPE accounting and raw JSONL logs. No live-LLM results
   are claimed: real-endpoint runs remain pending external execution
   and the harness reports `unavailable` fail-closed until an endpoint
   exists. The in-repo harnesses are deterministic fault-injection
   checks, not live evaluations.

## Governance

This project is developed under an adversarial protocol: whoever
implements a phase does not close it. The executor's maximum status is
`READY_FOR_REAUDIT`; `CLOSED_VERIFIED` requires an external auditor to
re-execute the attack matrix against the delivered artifact. Rounds 1,
2 and 3 of Phase 20 were rejected by the external auditor — 19
working bypasses in Round 1, 25 new bypasses in Round 2 (P0-11, P1-11
and P1-12 closed) and 3 structural bypasses in Round 3. The structural
Round 4 remediation was then approved by external re-audit on commit
`c89b6b7` (2026-12-13): the 3 Round 3 bypasses re-executed and closed,
variants beyond the script found no new bypass, and Phase 20 is
`CLOSED_VERIFIED`. Phase 21 (AX-MERKLE-SEC: L0v3 transitive identities,
hardened decoder, private v3 cache, signed transitive registry) was
delivered as `READY_FOR_REAUDIT` and closed by peer re-audit approval
on 2026-12-14 over commit `65d479f` (242 tests OK; verdict archived in
`docs/project/auditoria-fase21/AX-PHASE21-001_VEREDITO_PEER.md`, with
the auditor's declared caveats). Phase 22 (AX-NATIVE-SAFE) was
delivered as `READY_FOR_REAUDIT` (native subset gate with explicit
`rc=2` rejection, hardened parser, fail-closed `INTERVAL_VERIFIED`
verifier, dynamic emitter buffers, 5,000-vector ASan/UBSan fuzz) and
closed by peer re-audit approval, round 2, on 2026-12-14 over commit
`71eab72` (round 1 rejected on the way; verdicts in
`docs/project/auditoria-fase22/AX-PHASE22-001_VEREDITO_PEER_R1.md` and
`_R2.md`). Phase 23 (AX-BACKEND-PARITY) has since
was delivered as `READY_FOR_REAUDIT` (semantic oracle, Wasm/x86_64
overflow guards, strict arity, 4-way differential fuzzing) and closed
by peer re-audit approval on 2026-12-14 over commit `3d03410`
(verdict in `docs/project/auditoria-fase23/AX-PHASE23-001_VEREDITO_PEER.md`).
Phase 24 (AX-PROTO-ZERO-TRUST) was delivered as `READY_FOR_REAUDIT`
(authenticated mTLS-capable swarm protocol, axucan2 Ed25519 with
anti-replay, signed tapes with SMT pre-replay, MCP sandbox/roles/proof
artifacts) and closed by peer re-audit approval, round 2, on
2026-12-14 over commit `794aeed` (round 1 rejected on the way;
verdict in `docs/project/auditoria-fase24/AX-PHASE24-001_VEREDITO_PEER_R2.md`).
Phase 25 (AX-EVAL-REAL) was delivered as `READY_FOR_REAUDIT` (honest
simulated mode with no pass@k claim, primer auto-generated from compiler
tables, frozen SPEC v0.9, pre-registered AX-EVAL-PROTO-001 held-out
protocol with executed baselines and total-loop BPE accounting, paper
rewritten) and closed by peer re-audit approval, round 2, on 2026-12-14
over commit `8103b9c` (round 1 rejected on the way; verdicts in
`docs/project/auditoria-fase25/AX-PHASE25-001_VEREDITO_PEER_R1.md` and
`_R2.md`). No live-LLM results are claimed: real-endpoint runs, the
rustc Rust arm and tiktoken counting remain pending external execution,
fail-closed unavailable until then. The remediation cycle Phases 17–25
is complete. After the cycle closed, a full adversarial audit of
`81b0af4` (2026-12-14) confirmed three P0 soundness defects — SMT
`PROVED` without a postcondition, `PROVED` with no feasible normal
exit, and C11 truncation acceptance — plus cache/site findings; all
were reproduced, fixed and peer-re-validated on `8382273`/`cf26092`
(see `docs/project/auditoria-pos-ciclo/`). Corrective Phases 26–29
(tier fidelity, fuzz property, first contact, diagnostics) are
planned and amended in `946eee5`/`ccced89`/`9b09cc2`; Phase 26 opened
2026-12-15 after owner approval; Phases 26–39 are now
`CLOSED_VERIFIED`. Phase 40 is `CLOSED_VERIFIED` and promoted on `main` at `ca22d0b960b4039ecadfe52a366ac4f52036497f`. Phase 41 is `CLOSED_VERIFIED` and promoted on `main` at `cc507f1028b4be0171b2b621437d035e011a942a` through [PR #5](https://github.com/verticecyber/AXIOM-0/pull/5). Phase 42 is `CLOSED_VERIFIED` on audited delivery `217ffcf439e484fe07b1d933cf36f440df8cd64b`; see the `docs/project/auditoria-fase42/AX-PHASE42-003_FECHAMENTO.md`. Phase 42 was squash-promoted to `main` as `59b76566859f467b8b4cd8b6619a8099a00013a1` in PR #6. Phase 43 is `CLOSED_VERIFIED` on audited candidate `641c200b82aa5e6b1f90ebf0f53113f472b5a803` with operator acceptance and an explicit live-evidence waiver (`docs/project/auditoria-fase43/AX-PHASE43-006_FECHAMENTO.md`). Phase 44 is `CLOSED_VERIFIED` on `4b54b1c8`. The audited candidate and the live-gate evidence are recorded in `docs/project/auditoria-fase40/AX-PHASE40-003_FECHAMENTO.md`.
Declared caveats from the verdict: one operational latency
failure in `test_phase3_suite.test_03` on WSL `/mnt/c` (5.78ms against
a 5.0ms ceiling, declared as-is), Drive zip/patch
lineage not verifiable from the public clone, CI workflows not yet
activated in `.github/workflows/`, and no runtime attack on the
`.cache_secret` file. Verdict archived at
`docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md`. That is
the system working
as designed.

Full project documentation — master plan, governance, language
reference, paper, manifesto, phase reports, adversarial audit and
re-audit prompts — lives in [`docs/project/`](docs/project/README.md).
To continue validation locally: clone this repository, install the
pinned SMT dependency from `requirements.lock`, and run
`python3 -B -m unittest discover -s tests -p "test_*.py" -v`.

## Documentation

- **Complete project documentation** — master plan, governance, language
  reference, paper, manifesto, phase reports, adversarial audit and
  re-audit prompts: [`docs/project/`](docs/project/README.md)
- **Technical documentation** — quickstart, ISA, MCP/LSP, backends,
  security: [`docs/`](docs/index.md)
- **Normative spec** — [`spec/SPEC_v0.9_Semantic_Draft.md`](spec/SPEC_v0.9_Semantic_Draft.md)
- **Site + playground blueprint** — the executable plan for the GitHub
  Pages site, full documentation navigation and playground phases:
  [`docs/project/SITE_BLUEPRINT.md`](docs/project/SITE_BLUEPRINT.md)
- **Phase 20 closing verdict** — external re-audit approval of Round 4:
  [`docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md`](docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md)
- **Phase 21–25 peer verdicts** — closing verdicts index: [`docs/project/`](docs/project/README.md) (`auditoria-fase21/` … `auditoria-fase25/`)
- **For agents** — [`AGENTS.md`](AGENTS.md) and [`llms.txt`](llms.txt)

## Contributing and security

See [`CONTRIBUTING.md`](CONTRIBUTING.md),
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) and
[`SECURITY.md`](SECURITY.md). Whoever implements a phase does not close
it; see Governance above.

## License

Dual-licensed under [Apache-2.0](LICENSE-APACHE) OR [MIT](LICENSE-MIT),
at your option.
