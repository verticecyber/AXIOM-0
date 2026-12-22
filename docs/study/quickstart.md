---
title: Quickstart
tier: normative
lang: en
source: docs/study/quickstart.html
html: study/quickstart.html
---

Start

    Normative3 min

# Quickstart

Install the toolchain, check one capsule, and run the test suite that the phase gates actually use.

Source · README.md · docs/quickstart.md

    - Expected output
- What to read first

    shell
git clone https://github.com/verticecyber/AXIOM-0.git cd AXIOM-0 pip install -e ".[smt,dev]" python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00 python3 -B -m unittest discover -s tests -p "test_*.py" -v ## What to read first axiom primer prints a short boot card: header, capsule shape, and the rule that tainted data does not reach a capability without a GATE. It is a map, not the ISA. The grammar the sampler would enforce lives in spec/axiom0_v0.1.gbnf and axiom grammar --scoped.

axiom mcp exposes check, run, scoped grammars, and constant synthesis to an agent loop. Proof still happens in the toolchain. This website never prints PROVED.

## Expected output

Copyable output from a local toolchain (the website itself never proves anything; the browser playground only validates shape). Success exits 0:

check succeeds (exit 0)
python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax PROVED ✓ #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343) [SMT_PROVED/Z3-QF_BV-Decimal128, 5 obligations, 2 TESTs] run (exit 0; CACHE and LATENCY vary, OUTCOME is stable)python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00 !AXIOM-TELEMETRY v0.1 TARGET: @node #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343) OUTCOME: OK(value=115.00, raw=11500, err=NONE) A correct rejection exits 1 and carries a structured witness delta:

check rejects overflow (exit 1)`python3 -m axiomc.cli check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax REJECTED ✓ #soma_transbordante (#h3_23109711b7934501e05655e15a10c400) [SMT_PROVED/Z3-QF_BV, 2 obligations, 0 TESTs] !AXIOM-DELTA v0.2 STATUS: REJECTED TARGET: @node #soma_transbordante (#h3_23109711b7934501e05655e15a10c400) STAGE: SMT_ARITH_OVERFLOW_CHECK (Z3-QF_BV) VIOLATED: Int64 ADD overflow reachable (trap 1005) AT_REG: %soma = ADD [a, b] WITNESS: {'a': 6899514627776313310, 'b': 6953558821021546021}`

    [PreviousStatus](status.html)
    [NextAnatomy of a capsule](capsule.html)
