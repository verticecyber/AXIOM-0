---
title: Quickstart
tier: normative
lang: en
source: docs/study/quickstart.html
html: study/quickstart.html
---

# Quickstart

Install the toolchain, check one capsule, and run the test suite that the phase gates actually use.

The current version requires Python 3.11 or newer (`requires-python >=3.11` in `pyproject.toml`); the pinned lockfiles target CPython 3.11/3.12 on linux-x86_64 (`requirements-f38-linux-x86_64-py311.lock` / `-py312.lock`), while newer interpreters resolve the unpinned dependencies from `pyproject.toml` directly. The dedicated suite also requires Node.js on `PATH`. Stay on the checkout you cloned: do not check out a historical commit to follow this page — the expected outputs below were measured at `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`, so hash strings may differ on newer checkouts; statuses and shapes are the contract. On Windows, use WSL or activate the venv with `.venv\Scripts\Activate.ps1` instead of the POSIX line.

```
git clone https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[smt,dev]"
python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax
python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00
python3 -B -m unittest tests.adversarial.test_phase37_agent_mode_suite
```

## What to read first

`axiom primer` prints a short boot card: header, capsule shape, and the rule that tainted data does not reach a capability without a `GATE`. It is a map, not the ISA. The grammar the sampler would enforce lives in `spec/axiom0_v0.1.gbnf` and `axiom grammar --scoped`.

`axiom mcp` exposes check, run, scoped grammars, and constant synthesis to an agent loop. Proof still happens in the toolchain. This website never prints `PROVED`.

## Expected output

Copyable output from a local toolchain (the website itself never proves anything; the browser playground only validates shape). Success exits 0:

```
python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax
PROVED ✓  #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343) [SMT_PROVED/Z3-QF_BV-Decimal128, 5 obligations, 2 TESTs]
```

```
python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00
!AXIOM-TELEMETRY v0.1
TARGET:     @node #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343)
OUTCOME:    OK(value=115.00, raw=11500, err=NONE)
```

A correct rejection exits 1 and carries a structured witness delta:

```
python3 -m axiomc.cli check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax
REJECTED ✓  #soma_transbordante (#h3_23109711b7934501e05655e15a10c400) [SMT_PROVED/Z3-QF_BV, 2 obligations, 0 TESTs]
!AXIOM-DELTA v0.2
STATUS:   REJECTED
TARGET:   @node #soma_transbordante (#h3_23109711b7934501e05655e15a10c400)
STAGE:    SMT_ARITH_OVERFLOW_CHECK (Z3-QF_BV)
VIOLATED: Int64 ADD overflow reachable (trap 1005)
AT_REG:   %soma = ADD [a, b]
WITNESS:  {'a': 6899514627776313310, 'b': 6953558821021546021}
```

Primer and MCP (measured at the commit above):

```
python3 -m axiomc.cli primer
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand.
AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions, no hidden mutation outside CAPS).
```

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | python3 -m axiomc.cli mcp
{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": "axiom-mcp", "version": "1.0.0rc1"}}}
```

```
python3 -B -m unittest tests.adversarial.test_phase37_agent_mode_suite
Ran 23 tests (elapsed time varies)
OK
```

The suite needs Node.js on `PATH` (one copy-control smoke test shells out to `node`).
