# 5-Minute Quickstart

## Instale o compilador

Use Python 3.11 ou mais recente (requisito do projeto: `>=3.11`) e um shell POSIX, como Bash no Linux ou WSL. Um clone raso é suficiente para este exercício. Se já tem um checkout da versão que quer estudar, comece pelo ambiente virtual.

``` {.bash data-search-exclude="true"}
git clone --depth 1 https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[smt]"
```

## Escreva sua primeira cápsula

Neste exemplo, cada lote vale oito créditos e cada unidade avulsa vale um. Salve estes bytes como `creditos.ax`. `PRE` limita as entradas. `POST` descreve o resultado para essas entradas. `TEST` traz exemplos executáveis. O corpo calcula um intermediário e devolve a soma, sem efeitos (`CAPS: []`).

``` {.bash data-search-exclude="true"}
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

``` {.bash data-search-exclude="true"}
axiom check creditos.ax
axiom check creditos.ax --json
axiom run creditos.ax --ints "2,3"
axiom run creditos.ax --ints "50,7"
```

O check termina com código 0 e `PROVED`, com cinco obrigações e três testes aprovados. No JSON, `status` é `PROVED`, `assurance_kind` é `formal` e `capsules[0].tests_passed` é `3`. Os valores nas linhas `OUTCOME` dos dois runs são `19` e `407`. Passe os dois argumentos na ordem de `IN`, separados por vírgula.

**Exercite a fronteira de PRE.** A entrada `51,0` está fora do domínio. Neste exemplo, `run` ainda termina com código 0 e `OK(value=408, raw=408, err=NONE)`. Esse `OK` significa que a execução devolveu um valor. A prova de `POST` vale apenas sob `PRE`. Valide o domínio no chamador antes de invocar a cápsula.

``` {.bash data-search-exclude="true"}
axiom run creditos.ax --ints "51,0"
```

**Peça uma prova que deve falhar.** Gere um segundo arquivo com limite de saída reduzido a 406, mantendo a implementação.

``` {.bash data-search-exclude="true"}
sed 's/OUT <= 407/OUT <= 406/' creditos.ax > creditos-incorreto.ax
axiom check creditos-incorreto.ax
```

O check termina com código 1 e `REJECTED`. O delta aponta `POST[0]`, com testemunha `lotes=50, avulsos=7` e `OUT=407`. A entrada satisfaz `PRE` e viola o novo limite.

## Gate da documentação para mantenedores

Use um checkout separado com o histórico Git completo para reproduzir as datas do sitemap e verificar a ancestralidade do commit de referência. Use Node.js 22 no `PATH` e CPython 3.12 em Linux x86-64, como no perfil completo da CI. Para CPython 3.11, use `python3.11` e `requirements-f38-linux-x86_64-py311.lock`.

``` {.bash data-search-exclude="true"}
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
bash scripts/check_documentacao.sh
```

O gate executa o builder estrito e as suítes F26, F36 e F37. Na saída conjunta, encontre `Ran 23 tests` e `OK` para a suíte F37. Para aprender e executar a primeira cápsula, a instalação rasa da seção inicial basta.

## Referências executadas

As saídas históricas de primer, MCP e exemplos abaixo foram medidas em `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`. Execute os comandos no seu checkout e use os estados e formatos esperados como referência. Os hashes podem variar.

No exemplo financeiro, `axiom check examples/numeric_fuel_domains/finance_settlement.ax` termina em `PROVED` e `axiom run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00` devolve `115.00`. Primer e handshake MCP executados:

``` {.text data-search-exclude="true"}
!AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand.
```

``` {.bash data-search-exclude="true"}
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | axiom mcp
```

``` {.text data-search-exclude="true"}
{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}, "resources": {}}, "serverInfo": {"name": "axiom-mcp", "version": "1.0.0rc1"}}}
```

## Exemplos práticos reais

Trinta casos de uso executáveis — um por ponto da linguagem (aritmética com contrato, overflow rejeitado com testemunha, laços com invariante, registros/uniões/Decimal, composição, capabilities e os fluxos de contexto, edição, negociação e registro) — ficam em `examples/casos_de_uso/` com manifesto em `examples/casos_de_uso/manifest.json`:

``` {.bash data-search-exclude="true"}
axiom check examples/casos_de_uso/01_soma_limitada.ax --json
axiom run examples/casos_de_uso/15_soma_ate_n.ax --ints 10
axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json   # rejeição correta, com testemunha
```

A seção **Exemplos práticos** deste site apresenta cada caso com problema real, código-fonte exato, comando de verificação e a garantia provada.

## Saída esperada (copiável)

Sucesso — `axiom check examples/casos_de_uso/01_soma_limitada.ax --json` termina com código 0:

``` {.text data-search-exclude="true"}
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

``` {.text data-search-exclude="true"}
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

``` {.text data-search-exclude="true"}
!AXIOM-TELEMETRY v0.1
TARGET:     @node #soma_limitada (#h3_deeef012a7c114a003a5ecca2f64c2a1)
OUTCOME:    OK(value=42, raw=42, err=NONE)
```
