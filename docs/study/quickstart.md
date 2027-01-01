---
title: Quickstart
tier: normative
lang: en
source: docs/study/quickstart.html
html: study/quickstart.html
---

# Quickstart

Install the toolchain, write your first capsule, and see what the proof guarantees.

## Install the toolchain

Use Python 3.11 or newer (`requires-python >=3.11`) and a POSIX shell, such as Bash on Linux or WSL. A shallow checkout is enough for the lesson. If you already have the checkout you want to study, start at virtual environment creation.

```
git clone --depth 1 https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[smt]"
```

## Write your first capsule

Each batch earns eight credits and each loose unit earns one. Save this source as `creditos.ax`. `PRE` defines allowed inputs. `POST` describes the result for those inputs. `TEST` gives executable examples. The body computes an intermediate value and returns the sum without effects (`CAPS: []`).

```
cat > creditos.ax <<'AXIOM'
!AXIOM v0.1 @verified
@node #creditos_oficina
  IN: [lotes: Int64, avulsos: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=16]
  SPEC:
    PRE: lotes >= 0 AND lotes <= 50 AND avulsos >= 0 AND avulsos <= 7
    POST: OUT == lotes * 8 + avulsos AND OUT <= 407
    TEST: [2, 3] => 19
    TEST: [0, 0] => 0
    TEST: [50, 7] => 407
  BODY:
    %em_lotes = MUL [lotes, 8]
    %total = ADD [%em_lotes, avulsos]
    RET %total
AXIOM
```

```
axiom check creditos.ax
axiom check creditos.ax --json
axiom run creditos.ax --ints "2,3"
axiom run creditos.ax --ints "50,7"
```

The check exits 0 and prints `PROVED`, with five obligations and three passing tests. In JSON, `status` is `PROVED`, `assurance_kind` is `formal`, and `capsules[0].tests_passed` is `3`. The values in the two `OUTCOME` lines are `19` and `407`. Pass the two arguments in `IN` order, separated by a comma.

Try an input outside PRE. The input `51,0` is outside the domain. Here `run` still exits 0 with `OK(value=408, raw=408, err=NONE)`. That `OK` means execution returned a value. The proof of `POST` applies only under `PRE`. Check the domain in the caller before invoking the capsule.

```
axiom run creditos.ax --ints "51,0"
```

Ask for a proof that must fail. Save a separate copy with its output bound lowered to 406, keeping the implementation unchanged.

```
sed 's/OUT <= 407/OUT <= 406/' creditos.ax > creditos-incorreto.ax
axiom check creditos-incorreto.ax
```

The check exits 1 and prints `REJECTED`. The delta identifies `POST[0]`, with witness `lotes=50, avulsos=7` and `OUT=407`. The input satisfies `PRE` and violates the new bound.

## Documentation gate for maintainers

Use a separate checkout with full Git history to reproduce sitemap dates and verify ancestry of the reference commit. Put Node.js 22 on `PATH` and use CPython 3.12 on Linux x86-64, as in the full CI profile. For CPython 3.11, use `python3.11` and `requirements-f38-linux-x86_64-py311.lock`.

```
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
bash scripts/check_documentacao.sh
```

The gate runs the strict builder and suites F26, F36, and F37. The F37 portion reports `Ran 23 tests` and `OK`. The shallow installation above is enough to learn and run the first capsule.

## What to read next

`axiom primer` prints a short boot card: header, capsule shape, and the rule that tainted data does not reach a capability without a `GATE`. It is a map, not the ISA. The grammar the sampler would enforce lives in `spec/axiom0_v0.1.gbnf` and `axiom grammar --scoped`.

`axiom mcp` exposes check, run, scoped grammars, and constant synthesis to an agent loop. Proof still happens in the toolchain. This website never prints `PROVED`.

## Reference outputs

These reference outputs were measured at `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`. Run the commands on your own checkout. Hashes may differ. Proof runs in the local toolchain; the browser playground validates shape. Success exits 0:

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
