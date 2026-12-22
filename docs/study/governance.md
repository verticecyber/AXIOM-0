---
title: How a phase closes
tier: normative
lang: en
source: docs/study/governance.html
html: study/governance.html
---

Project

    Evidence4 min

# How a phase closes

The person who writes the patch does not grade it. That rule is the only reason the status table is worth reading.

Source · README.md · Governance

    - The executor delivers a commit, a patch, and a report, at most READY_FOR_REAUDIT.
- An external auditor re-runs the previous bypasses and writes new ones against the structure of the fix.
- Any surviving bypass keeps the phase rejected. The next phase stays blocked.
- Approval names the commit. Claims in READMEs that race ahead of that commit are historical.

Phase 20 is the example. Three rounds failed in public: tautological gates, confidence floors lowered by arithmetic and channels, authority smuggled through tool arguments. Round 4 on c89b6b7 is the published close. The verdict file in the repository is the record; this page is the summary.

    [PreviousAgents](agents.html)
    [NextLimits of 0.9.x](limits.html)
