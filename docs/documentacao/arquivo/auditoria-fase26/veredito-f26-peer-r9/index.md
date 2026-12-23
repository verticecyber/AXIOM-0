---
title: Veredito peer — Fase 26, rodada corretiva 9
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R9.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r9/index.html
---

# Veredito peer — Fase 26, rodada corretiva 9

REPROVADA — HEAD 796c5de30d1f8c9af5296b58dc30e43abe002533 sobre 471a1e9, clone limpo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, z3 4.13.4. Executor Luna; validador independente Muse. Nada editado no repo.

## Números brutos

- Suíte completa com Node: 348 testes, OK, 0 skipped (418s).

## O que fechou

- Tensor: verify_tensor_intervals só minta após Z3 QF_LRA unsat sobre envelope, regras do tipo de saída na consulta, SPEC INV fail-closed, sem POST rejeita.

- Evidência: SmtEvidence com proof_kind + subject_digest, fábricas privadas _formal_verdict/_formal_equiv_verdict/_derived_formal_status validando kind e subject; reuso cruzado de escopo fechado nos consumidores.

- Sweep: aliases e formas declaradas R8 geram sítio: V.PROVED, alias de módulo, axiomc.tiers.VerdictStatus.PROVED, rebind simples/encadeado, chr(), members, getattr e mint aliasado.

## Bloqueadores

### BF26-R9-PEER-01 — badge por bool segue público

axiomc/lens.py:35-37: render_node_lens(node, verify_badge=True) publica [FORMALLY PROVED] por bool do chamador, sem solver. PoC executado: nó com POST result &gt; 999999 e retorno x — caminho solver publica [REQUIRES RESYNTHESIS / UNPROVED], com verify_badge=True publica [FORMALLY PROVED]. Caminho público emitindo claim formal sem solver, fora do resíduo in-process. Correção: remover/privatizar o parâmetro ou exigir evidência.

### BF26-R9-PEER-02 — sweep cego a bindings novos

Formas executando PROVED com zero sítios no coletor: tuple unpack _X, = (VerdictStatus,), list unpack, default arg def f(_V=VerdictStatus), for _X in (VerdictStatus,), with nullcontext(VerdictStatus) as _X. Claim de inventário completo não se sustenta. Correção exigida: coletor resolver unpacking, default args, for/with bindings; cinco formas travadas como contraprova.

### BF26-R9-PEER-03 — claims públicas falsas no HEAD publicado

README linha 103 e REMEDIATION_STATUS afirmavam que R9 estava local e sem commit/push — falso em 796c5de, o commit publicado da R9. Exigida sincronização também nas docs geradas e STATUS_LINE.

## Decisão

Fase 26 segue READY_FOR_REAUDIT; CLOSED_VERIFIED vedado; Fase 27 PLANNED. Correções localizadas: badge, bindings do sweep, claims. Reexecutar contraprovas e suíte completa com Node.
