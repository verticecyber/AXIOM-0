---
title: F40 — abertura da Fase 40 (AX-WORKSPACE)
tier: archive
lang: pt
source: docs/project/auditoria-fase40/AX-PHASE40-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase40/ax-phase40-000-abertura/index.html
---

# F40 — abertura da Fase 40 (AX-WORKSPACE)

## Decisão e base

- Juan autorizou expressamente a abertura + execução da F40 em 2026-12-25 (resposta à pergunta de autorização nesta sessão), após o fechamento da F39.

- Base exigida e confirmada por `git ls-remote origin refs/heads/main`: `6623317eb90eb2280a4633e0dc45a9e018943592` — coincide com o SHA do prompt de abertura (`AX-PHASE40-PROMPT-ABERTURA.md`, estado `PLANNED` até esta autorização; a entrega do prompt e o fechamento da F39 não abriram a fase).

- F39 `CLOSED_VERIFIED` no candidato auditado `125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69`, promovida pelo PR #3 (registro: `AX-PHASE39-003_FECHAMENTO.md`; dispensa da amostra fria cobriu só a F39 e não se aplica à F40).

- Worktree de execução `/home/juan/work/AXIOM-0-f40`, branch `f40/exec`, criada de `origin/main` somente após a autorização. Checkout principal, worktrees e branches históricas preservados; `main` avançada não é resetada nem reaproveitada sem observação de linhagem.

- Limite do executor: `READY_FOR_REAUDIT` no máximo; `CLOSED_VERIFIED` só pelo processo independente. Push, PR, aceitação, merge, publicação e abertura de fase seguinte exigem autorizações próprias. Teto de cinco rodadas corretivas submetidas a revisão, contadas em registro (esta abertura é a rodada 0).

## Estado registrado na abertura

- Fases 17–39 `CLOSED_VERIFIED`; F40 `IN_PROGRESS` (promovida de `PLANNED` nesta abertura, nas superfícies canônicas atualizadas junto da regeneração); F41–44 `PLANNED`.

- Ambiente limpo: CPython 3.12.12 em venv nova do worktree, `pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock` + `pip install --no-deps --no-build-isolation -e .`, `pip check` limpo; Node v22.24.0 standalone no PATH (tarball conferido por SHA-256); gcc 15.2.0; Z3 4.13.4 / cryptography 44.0.0 do lock.

- Baseline antes do primeiro diff, sem alterar fixtures: suíte F39 Ran 18 OK; replay do corpus F39 rc=0, 6/6 `match`.

## Perfil e decisões fechadas (prompt §§2–4)

- Uma única fatia local: fronteira por símbolo, versão exata, reconstrução offline, prova de chamadas e substituição, publicação transacional de snapshot. Perfil piloto: cápsula pura `@core`, só `Int64`, `CAPS: []`, sem efeitos/inferência/persistência/rede.

- Estender `axiom pkg workspace` reusando registry local, grafo/contexto, edit algebra e verificador; sem segundo resolvedor/verificador/álgebra e sem estender a gramática — vínculo de imports no linker/AST sobre o CALL atual. F39 continua recusando mudança contratual como reparo (`UPGRADE_REQUIRED`).

- Schemas fechados: pacote `axiom.package.v1`, projeto `axiom.workspace.v1`, lock `axiom.workspace.lock.v1`, snapshot `axiom.workspace.snapshot.v1`, proposta `axiom.workspace.proposal.v1`, plano `axiom.workspace.plan.v1`, autorização `axiom.workspace.authorization.v1`, corrente `axiom.workspace.current.v1`, resultado `axiom.workspace.result.v1`.

- Identidades por JSON canônico (chaves ordenadas, separadores compactos, LF terminal) nos objetos novos que entram em hash; cache transacional sob `.axiom/workspace/` (`artifacts/`, `locks/`, `snapshots/`, `writer.lock`, `current.json` como única autoridade ativa).

- Gates na ordem: G40-RESOLVE, G40-COMPOSE, G40-EDIT, G40-UPGRADE, G40-CONTEXTO (100 cápsulas) e G40-CONTEXTO-LIVE. Esta última exige sessão fria real separada: sem autorização/acesso, a execução local termina com o gate pendente e a fase permanece `IN_PROGRESS` (sem a dispensa concedida à F39).

## Controles por gate (resumo executável)

- G40-RESOLVE: lock v1 + republicação de versão nova na origem sem trocar a resolvida; build offline com mesmo lock/bytes/snapshot; byte adulterado, política divergente, artefato ausente, conflito de versão, import desconhecido, símbolo privado e ciclo recusam; artefato ausente não vira versão mais nova.

- G40-COMPOSE: três CALLs do projeto de referência provados a partir das PRE dos chamadores, recibos por aresta; caller temporário com domínio até 101 → recusa apontando a chamada.

- G40-EDIT: `inc5` `x+5`→`(x+2)+3` com mesma fronteira; cone/reprovados/reusados/casos separados; preview+apply no mesmo token; plano consumido, autorização ausente/errada, falha antes do rename e dois escritores recusam sem mover o ponteiro; rollback reconstrói a versão antiga pelo lock.

- G40-UPGRADE: `base@1.1.0` amplia PRE para `0 ≤ x ≤ 110` preservando garantia no domínio antigo; revalida consumidores; negativos separados (PRE estreitada, POST enfraquecida, efeitos ampliados, `UNKNOWN` com orçamento reduzido em harness) com hashes inalterados.

- G40-CONTEXTO: fixture de 100 cápsulas (inc5 + 5 chamadores nomeados + 94 independentes), defeito `x+4` em cópia candidata com regressão `7→12` aceita no patch, cold/warm com mesma entrada/política (mínimo 1 base + 3 por modo, mediana), negativo omitindo `row` recusado.

- G40-CONTEXTO-LIVE: baseline congelada antes da sessão de aceite; limites `ceil(1,25 × baseline)` (mín. 1), recibo registrado antes da tarefa; métrica indisponível = `unavailable` com causa, nunca zero. Sem sessão real autorizada: gate pendente declarado.
