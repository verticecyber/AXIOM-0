---
title: 5-Minute Quickstart
tier: normative
lang: pt
source: docs/quickstart.md
html: comece/quickstart/index.html
---

# 5-Minute Quickstart

```
pip install .
axiom primer
axiom check examples/zero_trust_swarm/escrow_architect.ax --json
axiom query examples/ --caps #EscrowVault
axiom mcp
```

## Exemplos práticos reais

Trinta casos de uso executáveis — um por ponto da linguagem (aritmética com contrato, overflow rejeitado com testemunha, laços com invariante, registros/uniões/Decimal, composição, capabilities e os fluxos de contexto, edição, negociação e registro) — ficam em examples/casos_de_uso/ com manifesto em examples/casos_de_uso/manifest.json:

```
axiom check examples/casos_de_uso/01_soma_limitada.ax --json
axiom run examples/casos_de_uso/15_soma_ate_n.ax --ints 10
axiom check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax --json   # rejeição correta, com testemunha
```

A seção Exemplos práticos deste site apresenta cada caso com problema real, código-fonte exato, comando de verificação e a garantia provada.
