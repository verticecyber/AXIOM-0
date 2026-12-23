---
title: F38/F39 — abertura da Fase 39 (AX-LOCAL-ORACLE)
tier: archive
lang: pt
source: docs/project/auditoria-fase39/AX-PHASE39-000_ABERTURA.md
html: documentacao/arquivo/auditoria-fase39/ax-phase39-000-abertura/index.html
---

# F38/F39 — abertura da Fase 39 (AX-LOCAL-ORACLE)

## Decisão e base

- Juan autorizou a execução da F39 por reenvio do prompt executor em 2026-12-23, após o registro de fechamento da F38 (peer R6 aprovada sobre o HEAD de promoção `1a16e44106344303d18f82a241ace4d4ca22dfd7`, arquivado em `docs/project/auditoria-fase38/AX-PHASE38-003_VEREDITO_PEER_R6.md`).

- Base de implementação: `main`/`origin/main` = `f4e905a0daf918b6c5062f9cba5be1f84a060806` (HEAD autorizado posterior; não os SHAs históricos `07f1678d` nem o candidato F38 `19e73a6d`).

- Worktree isolado `/home/juan/work/AXIOM-0-f39`, branch local `f39/exec`. `main` e `f38/exec` preservadas. Commits locais; push/PR/Pages dependem de autorização específica posterior. Um executor, um job pesado por vez, sem subagentes. Teto do executor: `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` somente pelo processo independente.

## Estado registrado na abertura

- Fases 17–38 `CLOSED_VERIFIED`; F39 `IN_PROGRESS` (promovida de `PLANNED` nesta abertura); F40–44 `PLANNED`.

- Ambiente de execução: WSL Ubuntu x86_64, Python 3.14.4 (venv novo do worktree com `pip install --require-hashes -r requirements.lock` + `pip install --no-build-isolation --no-deps -e .`), Node v22.20.0 no PATH quando exigido, gcc 15.2.0, Z3 do lock (4.13.4).

- Baseline F38 sem alterar fixtures: `axiom check examples/fubu_phase38/reserve_budget.ax --json` → `PROVED`; `python examples/fubu_phase38/run_demo.py --fixture examples/fubu_phase38/cases.json` → rc=0 (todas as fixtures conferem). Negativo: cópia adulterada do fixture em `/tmp/cases_tamper.json` (expected 45→999) → rc=1 `reserve result differs`. Fixtures originais intactos.

- Contratos pré-mudança registrados: `axiom check --json` (status/verification_status/assurance_kind/capsules/proofs, como em F26); MCP `tools/list` com 30 ferramentas (`axiom_check`, `axiom_run`, `axiom_lens`, …), resources `axiom://primer` e `axiom://grammar`, `serverInfo.name=axiom-mcp`, versão `0.9.0a0`.

## Perfil e limites (decisões fechadas do prompt)

- Piloto: uma cápsula pura `@core`, somente `Int64`, `CAPS: []`, tier formal, sem imports/efeitos/FFI/inferência/estado. Verificador legado inalterado fora do sink opcional de captura.

- Worker local descartável por pedido via subprocesso JSON stdio; tetos fixos no descriptor (fonte 64 KiB, envelope 128 KiB, resultado 512 KiB, stderr 16 KiB, parede 10 s, CPU 6 s, AS 1 GiB). Sem rede, sem shell, sem paths do modelo no worker.

- Config F39 do solver: Z3 4.13.4.0 do lock, `random_seed=0`, `rlimit=200000`, `timeout=3000` ms por consulta quando aplicável, teoria `QF_BV`.

- Reparo permitido: apenas `replace_body` (BODY/RET do alvo). Contrato (PRE/POST/TEST/assinatura/CAPS/orçamento/imports/outros sujeitos) congelado em `implementation_only`; mudança contratual com `contract_change` → `UPGRADE_REQUIRED` (F40).

## Controles por gate (resumo executável)

- G39-INTERFACE: descriptor/CLI/MCP concordantes; schema fechado rejeita extras e versão errada; gramática existente com digest.

- G39-CONTAINMENT: oversized rejeitado antes do spawn; worker lento/tagarela recolhido e classificado sem veredito.

- G39-RECEIPT: obrigações reais capturadas nos pontos de consulta; adulterar SMT2/sujeito/obrigação reprova o replay; `UNKNOWN` nunca vira `PROVED`.

- G39-REPARO: fixture x+5 (defeito em x=7): Patch A aceito; Patch B (PRE estreitada, verde isolado) barrado por escopo; Patch C `REVISION_MISMATCH`; Patch D `UPGRADE_REQUIRED`; originais byte-idênticos ao final.

- G39-FUBU: ensaio local rotulado fixture; amostra live somente com sessão fria separada autorizada (pendente declarado se não houver).

- G39-REGRESSAO: suíte dedicada F39, regressões F20/F26/F29/F30/F31/F38 aplicáveis, `make test` e builder idempotente, números por ambiente.

## Decisão medida de solver (2026-12-23, para ratificação)

Com rlimit=200000 (valor inicial do prompt), a obrigação seq=8 de reserve_budget retorna unknown (reason "canceled", rlimit esgotado; também com timeout de 5000 ms). Medido: rlimit 500000 ainda unknown; 1000000 VERIFIED. reconcile_delta e 01_soma_limitada passam já em 200000. Configuração F39 adotada: rlimit=1000000, timeout_ms=3000, random_seed=0 (registrada em axiomc/oracle_contracts.py), sem determinismo de tempo/witness prometido. Decisão de dono/peer: ratificar ou ajustar o teto.
