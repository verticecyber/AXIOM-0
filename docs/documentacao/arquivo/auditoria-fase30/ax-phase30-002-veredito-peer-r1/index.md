---
title: Veredito peer — Fase 30 (AX-CONTEXT-JOURNAL), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase30/ax-phase30-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 30 (AX-CONTEXT-JOURNAL), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-17, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 30 elegível a CLOSED_VERIFIED, HEAD 1ed7f85ea11072268841b601761b01b628e9ef79, clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Fase 31 PLANNED.

## Reexecutado com PoCs próprios

Budget/truncamento: sweep de orçamento 1–599 sobre o exemplo híbrido: zero truncamento silencioso, zero estouro de orçamento; toda omissão P1/P2 nomeada no ledger TRUNCATED:. Orçamento ínfimo, zero, negativo e None falham fechado com ERR_CONTEXT_BUDGET_TOO_SMALL. Cabeçalho declara TOKENIZER: cl100k_base-estimated sem tiktoken neste ambiente; hf_path inexistente falha fechado com ValueError.

Journal: assinatura Ed25519 verifica; adulteração de capsule_merkle_id, context_sha256, rejected_attempts, signer_did, generator, format e campo extra, todas rejeitadas. Não assinado, sem trust e chave errada rejeitados. Revogação e ortogonalidade Merkle cobertas pela suíte da fase, reexecutada verde.

Migrate: exemplo próprio migrado para !AXIOM v1.0, hashes de programa idênticos, idempotente; corpus completo lossless travado pela suíte (hashes, bytes AX0x03, status).

## Números brutos (este ambiente)

Suítes F30+F29+F26+F27+F28: 84 OK

make test principal: 397 OK, zero skips

make test adversarial: 264 OK, zero skips

F24+F26 sob -W error::ResourceWarning: 54 OK

Flake de timing Merkle (test_03, fase 3): verde isolado, não reproduziu na suíte completa aqui

Claims sincronizadas contra o HEAD (README linha 30 READY_FOR_REAUDIT, Fase 31 PLANNED); docs byte a byte pelo gate da F26 dentro das suítes verdes

## Correções obrigatórias na promoção

Nenhuma. Promoção é só claims, veredito arquivado e docs regeneradas byte a byte, sem código de produção novo.

## Limites

sem tiktoken neste ambiente (estimador declarado exercitado, caminho tiktoken não); Pages não verificado.
