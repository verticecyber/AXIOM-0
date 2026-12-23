---
title: Contributing to AXIOM-0 (`0.9.0-alpha`)
tier: normative
lang: pt
source: CONTRIBUTING.md
html: documentacao/comece/contribuindo/index.html
---

# Contributing to AXIOM-0 (`0.9.0-alpha`)

AXIOM-0 is a research preview under adversarial remediation, maintained by one person. This document is the whole protocol. It is short on purpose: every rule here exists because its absence costs the maintainer time or costs the project soundness.

## Governance in one paragraph

Whoever implements a phase does not close it. The executor's maximum status is `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` requires an external auditor to re-execute the adversarial matrix against the delivered artifact. Phase status lives in `REMEDIATION_STATUS_v0.9.0-alpha.md` (single source of truth, mirrored in the README and the site). Documentation changes land in the repo first; the site is generated from it. Agents: start from `AGENTS.md` and `llms.txt`.

## Maintenance contract

- One maintainer. Reviews happen in batches. There is no response-time SLA, and phase work has priority over external pull requests.

- Silence is not approval and not rejection. A ping after a week is fine; daily pings are not.

- If contribution volume exceeds review capacity, external pull requests may be paused. That is declared here in advance so it is never arbitrary when it happens.

## Issues are evidence capsules

An issue is a claim with a reproducer, not a conversation. Every issue states: what was claimed or expected, the exact command or capsule that shows otherwise, the observed result, and the commit tested.

- Bug: use the bug template. Minimal reproducer, expected vs. actual, environment and commit SHA.

- Audit finding / bypass: use the audit template. A bypass claim without an executable proof of concept gets `status: needs-repro` and is closed if the proof does not arrive. Findings are closed by re-execution, not by argument.

- Proposal: a short issue stating the problem, a real use case, and the smallest change that solves it. Proposals are accepted or declined before code exists. A proposal that is not accepted is not implemented.

- Questions belong in Discussions, not the issue tracker. The tracker is the engineering backlog.

- Security: a working bypass of a closed phase gate is a security report. See `SECURITY.md`; do not post exploit details publicly. Fabricated security reports are a ban, without exception.

Triage is explicit: an issue is `status: needs-triage` until the maintainer marks it `status: accepted`, `status: needs-repro`, `duplicate` or `wontfix`. Only accepted issues are work. Labels are by axis — `area:` (verifier, taint, native, docs, site, protocol), `type:` (bug, audit, proposal), `status:` as above — plus `good first issue` for curated entry points outside the core: documentation, examples, and regression tests derived from already closed proofs of concept. Core soundness work is never a first issue.

## Three pull-request tracks

- Trivial — documentation, examples, typo-level fixes. Open the PR directly.

- Non-trivial — behavior changes, refactors, new features. Requires an accepted issue first. A large PR without prior discussion is closed without review; that is policy, not hostility.

- Core — verifier, taint, capability policy, decoder, identity, native runtime. Enters the phase protocol: the change is delivered as `READY_FOR_REAUDIT` with its own adversarial tests, and closes only after independent re-audit. A contributor may execute a slice of a phase, never validate their own.

Every PR, on every track:

- One logical change. Small diffs get reviewed; sprawling diffs wait.

- A test that fails without the change, for anything behavioral.

- No frozen adversarial test in `tests/adversarial/` weakened or deleted. Ever.

- Status claims match the phase gates. If the README would have to exaggerate, the change is not ready.

- A statement of what was not verified. Declared limits are part of the evidence.

- Clean under GCC `-Wall -Wextra -Werror` with AddressSanitizer and UndefinedBehaviorSanitizer where the native runtime is touched, and aligned with `spec/SPEC_v0.9_Semantic_Draft.md`.

## AI-assisted contributions

This project is built by and for AI agents (FUBU — For Us, By Us), so AI assistance is expected, not tolerated. The rules are about responsibility, not tooling:

- Disclose in the PR description which model or tool was used and to what extent. Undisclosed AI authorship discovered later closes the PR.

- Whoever submits answers for every line — understands it, tested it, and can explain the change without consulting the model. Review replies must be written by the responsible submitter, not pasted from a model unread.

- No autonomous-agent PRs. A pull request needs a responsible submitter, human or agent with a named operator, who stands behind it. Drive-by generated PRs are closed without detailed review; repeat offenders are blocked.

- The same standard applies to the maintainer's own agents, and the audit trail in `docs/project/` shows it: phases implemented by agents, rejected by other agents, closed only on re-executed evidence.

## Licensing

Dual-licensed under Apache-2.0 OR MIT. There is no CLA. Contributions are accepted under the same dual license (inbound equals outbound) and copyright stays with the contributor.

## Code of conduct

See `CODE_OF_CONDUCT.md`. Attack claims, code and evidence — never people or agents. A found bypass is a contribution.
