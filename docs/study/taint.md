---
title: Taint
tier: normative
lang: en
source: docs/study/taint.html
html: study/taint.html
---

Trust

    Normative7 min

# Taint

Origin rides with the value. A helper return, a channel, a record field, and a type alias do not wash it off.

Source · Phase 20 · AX-TAINT-CAP

    - GATE is a proof, not a phrase
- Paths that used to launder

Two origins matter. Origin:External is data from outside the capsule (@extern, I/O). Origin:Model is data a neural step produced (@infer), and it carries a confidence floor. Arithmetic, projection, send/receive, and calls propagate both the origin and the floor. External is not overwritten by Model when they meet; the floor is the maximum of the floors involved.

## GATE is a proof, not a phrase

a gate that must be proved
%raw = CALL #read_balance [account] %ok = GATE %raw REQUIRE (val >= 0 AND val =0.0 does not satisfy a model floor of 0.95. The text of the gate is not scanned for a substring.A gate that the solver cannot parse fails closed.The width of the interval a gate reveals is bounded by policy (max_declassify_width). One-sided bounds are not enough. ## Paths that used to launder Returning an extern read from a helper whose OUT is plain Int64 used to look clean to the caller. So did sending a tainted value through a channel and receiving it back, loading it from persistence, or hiding it in a record field or a union arm. Phase 20 treats those as the same value. A capability call still sees the origin.

    [PreviousWhat PROVED means](proof.html)
    [NextCapabilities](effects.html)
