---
title: F40 · Handoff G40-CONTEXTO-LIVE (pacote para a sessão fria)
tier: archive
lang: pt
source: docs/project/auditoria-fase40/AX-PHASE40-CONTEXTO_LIVE_HANDOFF.md
html: documentacao/arquivo/auditoria-fase40/ax-phase40-contexto-live-handoff/index.html
---

# F40 · Handoff G40-CONTEXTO-LIVE (pacote para a sessão fria)

Estado: pendente. Este documento prepara o pacote da sessão fria separada. Ele não contém o checklist do avaliador nem os comandos de coleta — esses ficam do lado do avaliador (`AX-PHASE40-001_RELATORIO.md` e a suíte dedicada). Os limites de consultas/tokens só são congelados pelo operador depois da medição baseline e antes da sessão de aceite.

## O que a sessão fria recebe

- Este repositório no candidato F40 corrente, com o workspace de contexto já construído e ativado (snapshot saudável de 100 cápsulas; preparação abaixo).

- O manual público: `docs/workspace.md`.

- O cenário defeituoso versionado e o diagnóstico inicial (abaixo).

Nada mais: sem histórico desta sessão executora, sem resposta esperada, sem conjunto esperado de chamadores.

## Preparação do workspace (executor, antes da sessão)

A fixture versionada está em `examples/fubu_phase40/context100/` (100 cápsulas em `capsules/`, metadados em `manifest.json`; defeito em `defect_inc5.ax`, fora do manifesto). O workspace é materializado pelo mesmo caminho do gate local — publicar os 100 pacotes derivados da fixture, lock, build offline, bootstrap do snapshot — pelo comando independente `scripts/prepare_f40_cold_session.py --output <DIR>` (que publica a fixture, trava o lock, constrói o snapshot, aplica o bootstrap e copia somente workspace, manual e diagnóstico inicial para a pasta). O snapshot ativo permanece o saudável: o defeito nunca é aplicado ao workspace do agente.

## Diagnóstico inicial (comando normal, antes de qualquer correção)

```
axiom oracle check examples/fubu_phase40/context100/defect_inc5.ax --json
```

Saída esperada do diagnóstico: `REFUTED`, cláusula `POST[0] -> (OUT == x + 5)` violada, testemunha `x=7` com `OUT = 11` observado. O mesmo defeito também é recusado pela prévia do workspace (`replace_body` com esse corpo não produz plano nem move o ponteiro).

## Tarefa da sessão fria (resumo operacional)

Usando `axiom pkg workspace --root <ws> context --snapshot <sha> --target core@1.0.0:inc5 --budget-tokens <N> --json`, identificar a definição responsável, o cone de chamadores afetados e um exemplo utilizável, e propor o reparo pelo fluxo normal (`preview` → `apply`) com casos de referência e regressão derivados do diagnóstico inicial e do contrato da cápsula-alvo. A sessão deve registrar cada consulta executada e os tokens efetivamente lidos (telemetria da própria sessão, com a fonte da contagem); métrica indisponível é `unavailable` com causa, nunca zero.

## Congelamento de limites (operador, antes do aceite)

Após a medição baseline da sessão fria sobre este mesmo pacote, o operador congela `ceil(1,25 × consultas_baseline)` e `ceil(1,25 × tokens_lidos_baseline)` (mínimo 1) e registra o recibo antes de liberar a tarefa de aceite. Sem essa autorização/acesso, o gate permanece pendente e a F40 não é `READY_FOR_REAUDIT`.
