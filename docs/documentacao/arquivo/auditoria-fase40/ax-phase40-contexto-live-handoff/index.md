---
title: F40 · Handoff G40-CONTEXTO-LIVE (pacote para a sessão fria)
tier: archive
lang: pt
source: docs/project/auditoria-fase40/AX-PHASE40-CONTEXTO_LIVE_HANDOFF.md
html: documentacao/arquivo/auditoria-fase40/ax-phase40-contexto-live-handoff/index.html
---

# F40 · Handoff G40-CONTEXTO-LIVE (pacote para a sessão fria)

Estado desta execução: aprovado. O parecer está em `AX-PHASE40-002_VEREDITO_REAUDITORIA_R5.md`. Este documento descreve como preparar o pacote de uma sessão fria separada. Ele não contém o checklist do avaliador nem os comandos de coleta — esses ficam do lado do avaliador (`AX-PHASE40-001_RELATORIO.md` e a suíte dedicada). Os limites de consultas/tokens só são congelados pelo operador depois da medição baseline e antes da sessão de aceite.

## O que a sessão fria recebe

Uma única entrega operacional: a pasta preparada pelo comando independente da próxima seção, contendo exatamente `workspace/` (com `policy.json` — os mesmos bytes vinculados ao lock e ao snapshot — e o snapshot saudável de 100 cápsulas ativado), `manual/workspace.md`, `diagnostic/` (fonte defeituosa versionada + diagnóstico inicial) e `tarefa.md`.

Nada mais: o repositório, a suíte, o relatório, o conjunto esperado de chamadores/respostas e a autorização da proposta concreta ficam fora da pasta, do lado do avaliador. Antes de liberar a sessão, o avaliador registra fora da pasta o `policy_sha256` e o `diagnostic_source_sha256` devolvidos pelo preparador no readback do pacote movido.

## Preparação do workspace (executor, antes da sessão)

A fixture versionada está em `examples/fubu_phase40/context100/` (100 cápsulas em `capsules/`, metadados em `manifest.json`; defeito em `defect_inc5.ax`, fora do manifesto). O workspace é materializado pelo mesmo caminho do gate local — publicar os 100 pacotes derivados da fixture, lock, build offline, bootstrap do snapshot — pelo comando independente `scripts/prepare_f40_cold_session.py --output <DIR>` (que publica a fixture, trava o lock, constrói o snapshot, aplica o bootstrap e copia somente workspace, manual e diagnóstico inicial para a pasta). A preparação ocorre em staging exclusivo da invocação no pai de `<DIR>`; o pacote é verificado já movido (origem de preparação apagada) e publicado por rename somente após a verificação. Destino não vazio ou ocupado durante a preparação recusa explicitamente, sem tocar em irmãos preexistentes. O snapshot ativo permanece o saudável: o defeito nunca é aplicado ao workspace do agente.

## Diagnóstico inicial (dentro do pacote, antes de qualquer correção)

`diagnostic/diagnostic.json` (produzido pelo preparador com o comando normal `axiom oracle check` sobre a fonte versionada) está vinculado por digests — sujeito, diagnóstico e recibo — a `diagnostic/defect_inc5.ax`, a mesma fonte entregue na pasta; o `diagnostic_source_sha256` conferido no readback é o SHA-256 desses bytes. A sessão parte desse diagnóstico `REFUTED`; o mesmo defeito também é recusado pela prévia do workspace (`replace_body` com esse corpo não produz plano nem move o ponteiro).

## Tarefa da sessão fria (resumo operacional)

Usando `axiom pkg workspace --root <ws> context --snapshot <sha> --target core@1.0.0:inc5 --budget-tokens <N> --json`, identificar a definição responsável, o cone de chamadores afetados e um exemplo utilizável, e propor o reparo pelo fluxo normal (`preview` → `apply`) com casos de referência e regressão derivados do diagnóstico inicial e do contrato da cápsula-alvo. A sessão deve registrar cada consulta executada e os tokens efetivamente lidos (telemetria da própria sessão, com a fonte da contagem); métrica indisponível é `unavailable` com causa, nunca zero.

## Validação de cobertura antes da entrega

Use o contexto retornado pelo comando público para registrar os símbolos como strings. Cruze os chamadores com as raízes declaradas no manifesto canônico do workspace. Para cada consumidor exigido, confira um caso de referência e um caso de regressão a partir dos `TEST`s do contrato. Na rodada extra, o auxiliar de entrega fez essa validação antes de gravar a proposta. O agente derivou o BODY/RET e o avaliador executou a prova, a prévia e a aplicação em separado.

## Congelamento de limites (operador, antes do aceite)

Após a medição baseline da sessão fria sobre este mesmo pacote, o operador congela `ceil(1,25 × consultas_baseline)` e `ceil(1,25 × tokens_lidos_baseline)` (mínimo 1) e registra o recibo antes de liberar a tarefa de aceite. Sem essa autorização/acesso, o gate permanece pendente e a F40 não é `READY_FOR_REAUDIT`.
