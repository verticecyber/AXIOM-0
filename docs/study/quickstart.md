---
title: Quickstart
tier: normative
lang: en
source: docs/study/quickstart.html
html: quickstart.html
---

Start

    Normative3 min

# Quickstart

Install the toolchain, check one capsule, and run the test suite that the phase gates actually use.

Source · README.md · docs/quickstart.md

    - What to read first

    shell
git clone https://github.com/verticecyber/AXIOM-0.git cd AXIOM-0 pip install -e ".[smt,dev]" python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00 python3 -B -m unittest discover -s tests -p "test_*.py" -v ## What to read first axiom primer prints a short boot card: header, capsule shape, and the rule that tainted data does not reach a capability without a GATE. It is a map, not the ISA. The grammar the sampler would enforce lives in spec/axiom0_v0.1.gbnf and axiom grammar --scoped.

axiom mcp exposes check, run, scoped grammars, and constant synthesis to an agent loop. Proof still happens in the toolchain. This website never prints PROVED.

    [PreviousStatus](status.html)
    [NextAnatomy of a capsule](capsule.html)
