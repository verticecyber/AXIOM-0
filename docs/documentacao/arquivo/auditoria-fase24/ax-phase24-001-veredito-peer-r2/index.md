---
title: Veredito Peer R2 — Fase 24 (AX-PROTO-ZERO-TRUST) — APROVADA
tier: archive
lang: pt
source: docs/project/auditoria-fase24/AX-PHASE24-001_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase24/ax-phase24-001-veredito-peer-r2/index.html
---

# Veredito Peer R2 — Fase 24 (AX-PROTO-ZERO-TRUST) — APROVADA

Arquivado em 2026-12-14 a partir do veredito de re-auditoria peer (rodada 2), sobre `794aeed60e0221adace02d369924413e31c6c0c4` ("Phase 24 round 2 READY_FOR_REAUDIT"), sobre `c3f5b76` (R1 `REJECTED_WITH_BLOCKERS`, um bloqueador P0-25). Diff R1→R2 conferido pelo auditor: exatamente 3 arquivos (`axiomc/mcp_server.py`, `tests/adversarial/test_phase24_zero_trust_suite.py`, `docs/project/auditoria-fase24/PROMPT_VALIDACAO_F24.md`); GOV/PLAN/REMEDIATION intocados na rodada. Ambiente: venv zerado com `--require-hashes` OK; Python 3.12.3, z3 4.13.4, cryptography 44.0.0, gcc 13.3.0. Auditor não editou código de produção nem commitou. Mesma família de modelo do executor — independência de processo e execução; confirmação cross-family desejável como nota.

VEREDITO FINAL: APROVADA — recomendada `CLOSED_VERIFIED`, liberando a Fase 25.

## Números brutos (reexecutados, confiança zero)

- Suíte F24: 14/14 OK em 5,0s (11 da R1 + 3 novos da R2).

- Suíte completa: 279 testes OK, 2 expected failures (F25) em 354s — confere com o declarado pelo executor.

- Fuzz próprio ASan/UBSan: semente 20261216, 2.000 vetores mutados, metade `check` metade `build` — 0 falhas, rc∈{0,1,2} (94/1866/40), zero texto de sanitizer, zero timeout.

- Regressões confirmadas: F22 (subset) e F23 (paridade) verdes na completa; matriz congelada 34 OK / 2 expected failures.

## P0-25 (bloqueador R1) — FECHADO

Correção semântica conferida no diff: `_resolve_role` só concede architect se `token.iss ∈ architect_dids` (configuração do operador) e o cap `architect` está nas caveats efetivas. Sem blacklist. Grep confirma só dois consumidores de `_current_role` (upsert `CONTRACT_CHANGE` e `axiom_pkg_publish`), sem terceiro caminho.

PoCs próprios executados (workspace fresco, tokens novos por caso — replay guard não mascara resultado):

| Caso | Resultado |
| --- | --- |
| Worker autoemitido `iss=did:work caps=["architect"]` → upsert | REJECTED |
| Worker autoemitido → `axiom_pkg_publish` | REJECTED |
| Architect legítimo (iss ∈ architect_dids + cap) → upsert | APPLIED_PROVED |
| Architect legítimo → publish | PUBLISHED |
| `architect_dids` vazio → architect upsert/publish | REJECTED / REJECTED |
| `architect_dids=None` com pubkeys → architect upsert/publish | REJECTED / REJECTED |
| Emissor não configurado (`did:mallory`) upsert/publish | REJECTED / REJECTED |

Variantes próprias fora do roteiro, todas REJECTED no upsert: `iss=did:arch` sem cap; cap com caixa errada (`Architect`); DID parecido `did:arch2`; caixa `DID:ARCH`; espaço final `did:arch`; token architect expirado; audiência errada; worker `caps=[]`; sem token; token lixo.

Cadeias delegadas (isoladas por caso):

- Raiz do worker (`iss=did:work`, cap architect) atenuada com assinatura do architect → REJECTED. Assinatura de passo do architect não promove emissor worker.

- Raiz do worker atenuada por ele mesmo → REJECTED.

- Raiz do architect (`iss=did:arch`, cap architect, aud=worker) atenuada pelo worker até o servidor → APPLIED_PROVED. Observação, não bloqueio: é delegação explícita do emissor architect configurado, que cunhou o cap; a autoridade deriva do emissor, como a correção manda. Operador que não quer delegação não cunha cap architect para audiência worker.

- Operador configurar `did:work` em `architect_dids` concede architect ao worker — por desenho, é a config do operador.

## Veredito por ID

- P0-25: APROVADO (bloqueador R1 fechado nos dois caminhos).

- P0-21, P0-22, P0-23, P0-24, P1-17, P1-18, P2-09, P2-10: aprovados na R1, sem reabertura; regressão completa verde confirma não-regressão.

## Limitações desta auditoria (declaradas)

- Escopo R2 conforme adendo: PoC P0-25 + variantes + regressão completa; grupos da R1 não reexecutados um a um nesta rodada.

- Rede só localhost; mesma família de modelo do executor (confirmação cross-family desejável como nota, não bloqueio).

- Canal legado sem `role_pubkeys` segue architect por desenho documentado (local-operator); com pubkeys, fail-closed provado.

## Promoção

Fase 24 promovida a `CLOSED_VERIFIED` com base neste veredito (2026-12-14, sobre `794aeed`), registrando a R1 rejeitada por auto-promoção P0-25 e as ressalvas acima. Fase 25 (`AX-EVAL-REAL`) liberada.
