## What this changes

<!-- One logical change. Link the accepted issue for anything non-trivial. -->

## Track

- [ ] Trivial (docs, examples, typo-level)
- [ ] Non-trivial (accepted issue linked above)
- [ ] Core (verifier, taint, policy, decoder, identity, native) — delivered as `READY_FOR_REAUDIT`, closes only after independent re-audit

## Evidence

- [ ] Test that fails without this change (behavioral changes)
- [ ] Tests run: `python3 -B -m unittest discover -s tests -p "test_*.py" -v`
- [ ] No frozen adversarial test weakened or deleted
- [ ] Status claims match the phase gates (`REMEDIATION_STATUS_v0.9.0-alpha.md`)
- [ ] Docs updated in the same change (site is generated from the repo)

**Not verified:**

<!-- Declared limits are part of the evidence. Write "nothing" only if true. -->

## AI assistance disclosure

<!-- Model/tool used and to what extent, or "none". Whoever submits
answers for every line and can explain the change without consulting
the model. See CONTRIBUTING.md. -->
