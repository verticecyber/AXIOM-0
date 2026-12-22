---
title: Publicação endereçada por conteúdo (#h3_)
tier: example
lang: pt
source: examples/casos_de_uso/30_registro_publicacao.ax
html: documentacao/agent-examples/30-30_registro_publicacao/index.html
---

# Publicação endereçada por conteúdo (#h3_)

Expected: PROVED; group: ferramentas.

```axiom
!AXIOM v0.1 @core

@node #carimbo_publicacao
  IN: [versao: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: versao >= 1 AND versao <= 1000000
    POST: OUT >= 1 AND OUT <= 2000000
    TEST: [7] => 14
  BODY:
    %dobro = ADD [versao, versao]
    RET %dobro
```
