---
title: AX-PHASE44-000 — Abertura dos pilotos dogfood e decisão técnica de v1
tier: archive
lang: pt
source: docs/project/auditoria-fase44/AX-PHASE44-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase44/ax-phase44-000-abertura/index.html
---

# AX-PHASE44-000 — Abertura dos pilotos dogfood e decisão técnica de v1

F44 `IN_PROGRESS`, rodada 0 (limite de 6). Juan autorizou a abertura pela ordem F44 entregue sobre o fechamento local da F43, designando esse fechamento expressamente como base.

- Branch `f44/exec`, worktree `/home/juan/work/AXIOM-0-f44`.

- Base: fechamento local F43 `c6c25ffb65c3a3bb9c448c79cf9e4bdd1b335ced`, árvore `e4fdd1a605e72e4f11f91b7144d991f48592573f` (filho direto da entrega documental auditada `06b3c832`; delta executável vazio). A F43 permanece `CLOSED_VERIFIED` localmente (aceite expresso de Juan em 2026-12-29 e dispensa expressa da evidência live); promoção à `main` depende de autorização própria e não foi executada. Candidato F43 aceito: `641c200b82aa5e6b1f90ebf0f53113f472b5a803`.

- Janela: sessões de execução registradas em UTC a cada gate; ambiente Linux x86_64 privado, CPython 3.11/3.12, processos reais, corpus sintético, gasto externo zero. A única fronteira HTTP é um fixture do operador em loopback com porta configurada.

## Escopo admitido

- Piloto A (proxy): `axiom dogfood proxy serve` sobre MCP stdio anunciando `f44_record`, `f44_status`, `f44_resume`; fixture HTTP privado `POST/GET /v1/record` em 127.0.0.1; autorização de ferramenta, quota (3 admissões novas/janela UTC de 60 s) e reserva de orçamento (total 10) como decisões distintas e observáveis sobre o ledger F41/workspace F40; `disable` e `export` do operador; perfis consultável e opaco.

- Piloto B (lote): `axiom dogfood batch ingest/migrate/report` sobre store SQLite v1→v2 com agregados global e por lote, idempotência por `(batch_id, sequence)`, política de domínio em cápsula de workspace (0..1000 → upgrade 0..1100; downgrade para 999 recusa `PRE_NARROWED`).

- Mudança verificada nos dois pilotos: upgrade de pacote de política via F40 (preview/apply, snapshot/revisão, rollback), contraprova de estreitamento com testemunha e ponteiro intacto.

- Sessões frias obrigatórias: F44-POLITICA-FRIA (agente novo cria e prova política inédita pelo CLI) e F44-MANUTENCAO (agente B independente corrige a variante cega de contagem em retomada; pacote cego sem solução, com hash de entrada).

- Empacotamento dos dois workspaces no wheel candidato, builds reproduzíveis, installs frios fora do checkout em 3.11/3.12 via mirror local e locks por hash; gates, mutações dirigidas, reauditoria adversarial em checkout separado na mesma missão e decisão técnica de v1 (`RECOMMEND_V1` só com pilotos, mudança, recuperação, migração, desativação e aceites frios demonstrados; senão `DEFER_V1`).

## Fora de escopo

Endpoint público, dados reais ou de terceiros, plugins, multi-tenant, integrações financeiras, plataformas adicionais, alterações de ISA/verificador F39 e promoção/publicação sem autorização própria.
