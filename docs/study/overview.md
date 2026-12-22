---
title: What AXIOM-0 is
tier: normative
lang: en
source: docs/study/overview.html
html: study/overview.html
---

Start

    Normative4 min

# What AXIOM-0 is

A small language whose client is a language model: contracts first, a verifier second, effects only through named capabilities.

Source · README.md

    - The client
- What it is not

AXIOM-0 is not a general-purpose language. It is a capsule language for the places models fail in ways reviewers miss: boundary arithmetic, untrusted data reaching a privileged action, and confidence invented to fill a gap.

The unit of work is a capsule. A capsule declares inputs, an output, the effects it may perform, a resource budget, and a contract (PRE, POST, optional TEST). The body is flat SSA. A verifier accepts or rejects the capsule. Weaker checks never borrow the word PROVED.

## The client

The design premise is FUBU — for us, by us. Indentation, nested braces, and multi-file mutable state are friction for an autoregressive model. A line-oriented grammar, a contract glued to the body, and a structured rejection are not.

- Capsules, not directory trees, are the unit you emit and review.
- Uncertainty is a type (Origin:External, Origin:Model), not a comment.
- Effects require a capability. There is no ambient authority.
- A model that does not know can return Escalated instead of a fabricated value.

## What it is not

It is not a replacement for Python, Rust, or C++. The 0.9.x series has no debugger, no REPL, no broad standard library, and no ambient I/O. Side channels are outside the threat model. Current evals are fault-injection fixtures, not live multi-model benchmarks.

This manual is a study path. The repository still publishes the full AX-* archive, phase reports, and re-audit prompts. Those pages are evidence, not the way to learn the language.

This /study/ manual is the canonical agent route. The complete Portuguese archive lives at /documentacao/; neither surface is a hosted proof service — check capsules with a local axiom check.

    [NextStatus](status.html)
