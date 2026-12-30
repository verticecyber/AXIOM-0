---
title: 5-Minute Quickstart
tier: normative
lang: pt
source: docs/quickstart.md
html: documentacao/comece/quickstart/index.html
---

# 5-Minute Quickstart

A versão atual requer Python 3.11 ou mais novo (`requires-python >=3.11` no `pyproject.toml`); os lockfiles pinados miram CPython 3.11/3.12 em linux-x86_64 (`requirements-f38-linux-x86_64-py311.lock` / `-py312.lock`), e interpretadores mais novos resolvem as dependências não pinadas do `pyproject.toml` diretamente. A suíte dedicada também requer Node.js no PATH. Permaneça no checkout clonado: não faça checkout de um commit histórico para seguir esta página — as saídas abaixo foram medidas em `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`, então hashes podem diferir em checkouts mais novos; status e forma são o contrato. No Windows, use WSL ou ative o venv com `.venv\Scripts\Activate.ps1`.

```
git clone https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[smt,dev]"
axiom primer
axiom check examples/numeric_fuel_domains/finance_settlement.ax
axiom run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00
python3 -B -m unittest tests.adversarial.test_phase37_agent_mode_suite
```

No exemplo financeiro, o check termina em `PROVED` e o run devolve `115.00`.

Saída esperada da suíte dedicada (tempo varia): `Ran 23 tests` seguido de `OK`. A suíte exige Node.js no PATH (um smoke test de cópia usa `node`). Primer e handshake MCP executados:

```
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand.
```

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | axiom mcp
```

```
{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": "axiom-mcp", "version": "1.0.0rc1"}}}
```

## Exemplos práticos reais

Trinta casos de uso executáveis — um por ponto da linguagem (aritmética com contrato, overflow rejeitado com testemunha, laços com invariante, registros/uniões/Decimal, composição, capabilities e os fluxos de contexto, edição, negociação e registro) — ficam em `examples/casos_de_uso/` com manifesto em `examples/casos_de_uso/manifest.json`:

```
axiom check examples/casos_de_uso/01_soma_limitada.ax --json
axiom run examples/casos_de_uso/15_soma_ate_n.ax --ints 10
axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json   # rejeição correta, com testemunha
```

A seção Exemplos práticos deste site apresenta cada caso com problema real, código-fonte exato, comando de verificação e a garantia provada.

## Saída esperada (copiável)

Sucesso — `axiom check examples/casos_de_uso/01_soma_limitada.ax --json` termina com código 0:

```
{
  "status": "PROVED",
  "verification_status": "PROVED",
  "assurance_kind": "formal",
  "capsules": [
    {
      "target": "#soma_limitada",
      "hash": "#h3_deeef012a7c114a003a5ecca2f64c2a1",
      "engine": "Z3-QF_BV",
      "tier": "SMT_PROVED",
      "obligations": 4,
      "tests_passed": 1,
      "status": "PROVED",
      "assurance_kind": "formal",
      "properties_checked": 1,
      "properties_instrumented": 1,
      "samples_checked": 0
    }
  ],
  "declassify_audit": []
}
```

Rejeição correta — `axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json` termina com código 1, `status` `PARTIAL_REJECTED` no lote e uma testemunha de overflow no delta:

```
{
  "status": "PARTIAL_REJECTED",
  "stage": "BATCH_PARTIAL_REJECTED",
  "target": "#soma_transbordante",
  "hash": "#h3_23109711b7934501e05655e15a10c400",
  "delta": "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   @node #soma_transbordante (#h3_23109711b7934501e05655e15a10c400)\nSTAGE:    SMT_ARITH_OVERFLOW_CHECK (Z3-QF_BV)\nVIOLATED: Int64 ADD overflow reachable (trap 1005)\nAT_REG:   %soma = ADD [a, b]\nWITNESS:  {'a': 6899514627776313310, 'b': 6953558821021546021}\nFAULT_SLICE: ['%soma = ADD [a, b]']\nPINNED_TEST: TEST: [6899514627776313310, 6953558821021546021] => <EXPECTED_OUT> /* observed failing OUT=SMT_ARITH_OVERFLOW_CHECK; replace with expected */",
  "capsules": [
    {
      "target": "#soma_transbordante",
      "hash": "#h3_23109711b7934501e05655e15a10c400",
      "engine": "Z3-QF_BV",
      "tier": "SMT_PROVED",
      "obligations": 2,
      "tests_passed": 0,
      "status": "REJECTED",
      "assurance_kind": "formal",
      "properties_checked": 0,
      "properties_instrumented": 0,
      "samples_checked": 0
    }
  ]
}
```

Execução — `axiom run examples/casos_de_uso/01_soma_limitada.ax --ints "40,2"` termina com código 0. A linha `OUTCOME` é estável; `CACHE` e `LATENCY` variam entre execuções:

```
!AXIOM-TELEMETRY v0.1
TARGET:     @node #soma_limitada (#h3_deeef012a7c114a003a5ecca2f64c2a1)
OUTCOME:    OK(value=42, raw=42, err=NONE)
```
