---
title: Standalone Subset Compiler & Codegen Backends (0.9.0-alpha)
tier: reference
lang: pt
source: docs/autonomous-multi-backend.md
html: documentacao/runtime/autonomous-multi-backend/index.html
---

# Standalone Subset Compiler & Codegen Backends (0.9.0-alpha)

- C11 (codegen_c.py + runtime/axiom_rt.h): Primary production reference backend with checked Int64/Decimal arithmetic.

- Direct x86_64 ELF64 (codegen_x86_64.py): Freestanding scalar Linux x86_64 emitter (
