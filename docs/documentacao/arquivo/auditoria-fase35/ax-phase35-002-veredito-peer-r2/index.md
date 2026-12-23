---
title: Veredito peer — Fase 35 (AX-DOC-EXAMPLES), re-auditoria R2
tier: archive
lang: pt
source: docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase35/ax-phase35-002-veredito-peer-r2/index.html
---

# Veredito peer — Fase 35 (AX-DOC-EXAMPLES), re-auditoria R2

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-21, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 35 elegível a CLOSED_VERIFIED sobre 348685d2d677a27aefa08cad8809c21df12c159e, com correções obrigatórias na promoção (abaixo). Fase 36 PLANNED. Ambiente: clone completo de verticecyber/AXIOM-0, HEAD conferido, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado (PoCs de drift em cópia).

## Bloqueador da R1 fechado

BF35-PEER-01 fechado. Os 30 casos executados pelo comando exato das páginas (CLI completa, todos os gates): 28 PROVED rc=0 — incluindo o caso 23 com --policy examples/casos_de_uso/audit_policy.axpolicy.json --allow-unsigned-policy e o caso 25 com perfil @async/Queue&lt;=4 — e os casos 08 e 29 PARTIAL_REJECTED rc=1, como exibido. A suíte F35 agora verifica pelo subprocesso axiom check, não só verify_program_smt. Fluxos de ferramentas 28 (edit add_guard + re-check) e 30 (pkg publish/resolve) executados de verdade; drift de garantia/título/problema/try/points do manifesto agora é detectado pela suíte.

## Correções obrigatórias na promoção

- Caso 27: o ledger TRUNCATED: prometido não reproduz. A página/manifesto mandam rodar axiom context ... --budget-tokens 50 e "veja o ledger TRUNCATED: em vez de corte silencioso". Executado: ERR_CONTEXT_BUDGET_TOO_SMALL: P0 plus header alone needs 176 tokens &gt; budget 50, rc=1. Varredura de orçamentos: o pack inteiro custa 176 tokens, então nenhum orçamento produz TRUNCATED: neste exemplo — abaixo de 176 é erro fail-closed, acima inclui tudo. Corrigir o exemplo para reproduzir o ledger de verdade (ex.: journal/fonte maior que force poda P1–P3) ou corrigir a claim para o comportamento real (ERR_CONTEXT_BUDGET_TOO_SMALL fail-closed), no manifesto e na página, travado por contraprova que execute o comando exibido e confira a saída prometida.

- Drift de comando de fluxo e de status no índice não é detectado. PoC em cópia: trocar o status do caso 08 no índice (PARTIAL_REJECTED → PROVED) e mutar o comando de fluxo do caso 27 (--budget-tokens 50 → 9999) ⇒ test_docs_pages_carry_exact_sources passa. A suíte trava presença de tokens de fluxo e o id no índice, não o comando exato nem o status exibido no índice. Travar os comandos de fluxo exatos (27–30) e a linha de status de cada caso no índice contra o manifesto.

Nenhuma das duas reabre o bloqueador: os 30 casos verificam pelo caminho completo com status/rc corretos. Promoção só fecha com as duas aplicadas e contraprovadas; regenerar docs byte a byte.

## Aprovado e reexecutado

Suítes F35+F34+F33+F32+F31+F30+F29+F26+F27+F28 154 OK; F24+F26+F33+F34+F35 sob -W error::ResourceWarning 90 OK; make test principal 467 OK + adversarial 334 OK, rc=0, zero skips — batendo com o declarado. Builder strict rc=0, 222 páginas-fonte / 267 arquivos, árvore limpa após rebuild (byte a byte). Claims sincronizadas: README linha 35, REMEDIATION, PLAN §15, GOV, STATUS_LINE e relatório em READY_FOR_REAUDIT, CLOSED_VERIFIED vedado, Fase 36 PLANNED.

## Limites

Pages deploy não verificado; fluxo 29 (negotiate) conferido como comando exibido, par multi-processo já coberto pela suíte F34.
