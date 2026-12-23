---
title: Veredito peer — Fase 31 (AX-EDIT-ALGEBRA), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase31/ax-phase31-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 31 (AX-EDIT-ALGEBRA), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-17, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 31 elegível a CLOSED_VERIFIED, HEAD 6164fcd74b519910e2fab93360af87148f65d949, clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Fase 32 PLANNED.

## Reexecutado

Suítes F31+F30+F29+F26+F27+F28: 97 OK. F24+F26 sob -W error::ResourceWarning: 54 OK.

make test: principal 410 OK, adversarial 277 OK, zero falhas/skips, exit 0.

PoCs próprios de rejeição, todos corretos: tighten_post worker com cláusula mais fraca e equivalente reformulada (OUT &gt; -1) rejeitado por não ser estritamente mais forte; cláusula falsa rejeitada por regressão; replace_body/replace_instr quebrando POST rejeitados; add_guard insatisfatível e com variável não declarada rejeitados; weaken_pre com token de outro alvo e de outra PRE rejeitado; weaken que quebra POST rejeitado mesmo com token architect válido.

Shadow: efeitos ordenados ReadBalance → WriteDebit, valor 95, clearance verifica; adulteração de todos os campos do payload (target_hash, node, policy_sha256, inputs, intents), campo extra no payload, signer e assinatura rejeitados. Overdraw: violação EFFECT_ON_REJECTED_PATH, sem clearance.

Claims sincronizadas contra o HEAD (README linha 31, REMEDIATION, Fase 32 PLANNED), docs byte a byte pelo gate F26.

## Correção obrigatória na promoção

verify_shadow_clearance aceita campo extra no nível externo do envelope (fora do payload assinado). Nenhum consumidor lê esse campo hoje, mas envelope assinado deve rejeitar campo desconhecido, como o journal da F30 já faz. Rejeitar chaves externas fora de {payload, signature, signer_did, intents_sha256} e travar como contraprova no commit de promoção, com docs regeneradas.

## Limites

Sem cliente MCP real (protocolo in-process via suíte), Pages não verificado. Resíduos declarados seguem: forja in-process, fluxo opaco/reexportação.
