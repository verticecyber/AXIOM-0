---
title: Prompt de Re-auditoria Adversarial — Fase 20 (AX-TAINT-CAP) Rodada 4
tier: normative
lang: pt
source: docs/project/auditoria-fase20/PROMPT_REAUDITORIA_F20_R4.md
html: documentacao/taint/prompt-reauditoria-f20-r4/index.html
---

# Prompt de Re-auditoria Adversarial — Fase 20 (AX-TAINT-CAP) Rodada 4

Você é o re-auditor externo independente da Fase 20 do AXIOM-0. Quem implementou a rodada 4 não fecha a fase: seu veredito decide entre `CLOSED_VERIFIED` e nova reprovação com bypasses executáveis. Fase 21 permanece bloqueada até seu veredito aprovar.

Postura: verdade e qualidade, sem educação corporativa. Trate cada afirmação do relatório da rodada 4 (`docs/project/auditoria-fase20/AX-PHASE20-004_RELATORIO.md`) como falsa até o código provar. Execute de verdade a partir de um clone limpo; declare o que não executou.

## Setup

```
git clone https://github.com/verticecyber/AXIOM-0.git
cd AXIOM-0
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[smt,dev]"
python3 -B -m unittest discover -s tests -p "test_*.py" -v
```

Registre números brutos (testes, failures, errors, skipped, expected failures) e versões de z3/cryptography. Divergência com o relatório é achado, não detalhe.

## Reexecute obrigatoriamente

### Os três bypasses da rodada 3 (devem rejeitar com erro)

- GATE em campo Record com `<`/`>`: `GATE r REQUIRE (amount > -9999999999999999 AND amount < 9999999999999999)`

- `PROJECT amount` + `CALL v.Pay` — era 0 erros.

- GATE Record com limites simbólicos: `amount >= a AND amount <= b` sem PRE que prove estreiteza — era 0 erros.

- `MAP [#score, xs: Slice<Origin:External>]` com `#score` retornando `Int64<Origin:Model, Conf>=0.99>`, depois `GATE %0 REQUIRE (val >= 0 AND val <= 100)` sem `Conf` — era 0 erros. Repita para `PAR_MAP`, `FILTER` e `FOLD` (reducer 2-args Model).

### Variantes para atacar a correção, não só o PoC

- Record: limites invertidos (`0 <= amount AND N >= amount`), um campo numérico tainted sem bound enquanto outro é limitado, campo `Str` External projetado para CALL após GATE numérico, campo Model atrás de campo External no mesmo Record, intervalo simbólico parcial (`amount >= a AND amount <= 100`), simbólico provado sob PRE (deve aceitar), fronteira do default novo (largura 1_000_000 aceita, 1_000_001 rejeita) e alargamento explícito via policy.

- Ordem superior: callee Model com input limpo, callee limpo com input Model, `Conf` abaixo do piso do callee, cadeia MAP→FILTER→FOLD.

- Scoped GBNF: `axiom_scoped_gbnf` via MCP sem policy do operador em programa `@cap`/`GATE` (deve rejeitar `POLICY_REQUIRED`), com policy (deve gerar), e argumentos de autoridade vindos do caller (devem rejeitar `AUTHORITY_FROM_CALLER`). Idem CLI `grammar --scoped` sem `--policy`.

- Regressão do que segurava na r3: autoridade MCP, `conf_floor` por `max()` com 3 fontes, Union via RECORD, CHAN SEND/RECV, GBNF com erro pré-existente, largura escalar no limite.

### Ataque além do roteiro

Procure bypass novo nas mesmas classes: qualquer caminho de desclassificação sem prova de largura, qualquer op que apague origem/`conf_floor`/tipo, qualquer entrypoint sem policy do operador. Bypass executável com 0 erros reprova a rodada, mesmo fora da lista.

## Limitações conhecidas (confirme ou conteste)

- Workflows de CI no caminho real dependem de ativação pelo mantenedor; conteúdo canônico em `docs/project/ci-workflows/*.yml.txt`.

- Linhagem/hashes de zips do Drive não verificáveis pelo clone.

- `.cache_secret`/memo: ataque em runtime se conseguir; se não, declare.

## Formato do veredito

`APROVADA` (promover `CLOSED_VERIFIED`, liberar Fase 21) ou `REPROVADA` com cada bypass: PoC executável completo, saída observada, causa-raiz com arquivo/função. Inclua números brutos da suíte, o que segurou, julgamento sobre o default `max_declassify_width=1_000_000` e limitações declaradas do que não foi executado.
