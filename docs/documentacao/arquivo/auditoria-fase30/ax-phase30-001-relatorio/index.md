---
title: AX-PHASE30-001 — Entrega da Fase 30 (AX-CONTEXT-JOURNAL)
tier: archive
lang: pt
source: docs/project/auditoria-fase30/AX-PHASE30-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase30/ax-phase30-001-relatorio/index.html
---

# AX-PHASE30-001 — Entrega da Fase 30 (AX-CONTEXT-JOURNAL)

Base: Fases 26–29 `CLOSED_VERIFIED` (F29 em `c9be9b4fdf2b80882329795c46de15c5adcaf06f`, promoção em `4a8d772`) Estado: Fase 30 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 31 PLANNED.

## Escopo entregue

- Briefing determinístico (`axiomc/context_pack.py`; CLI `axiom context`; MCP `axiom_context_pack`): documento `!AXIOM-CONTEXT v0.1` com cabeçalho normativo (`BUDGET_TOKENS`, `TARGET_HASH`, `POLICY_DIGEST`, `DECLARATION_CHECKSUMS`) e camadas de prioridade estrita — P0 (assinatura/caps/budget/theory/SPEC do alvo + digest de política), P1 (assinaturas de callees/tipos diretos sem BODY), P2 (vetores TEST:), P3 (entradas do journal). P0 acima do orçamento falha fechado com `ERR_CONTEXT_BUDGET_TOO_SMALL`; todo item P1–P3 podado é nomeado na seção `TRUNCATED:` com sua contagem — zero truncamento silencioso sob qualquer `--budget-tokens`. Contagem via tiktoken quando instalado; sem a biblioteca, estimador determinístico declarado no cabeçalho (`-estimated`); tokenizers `hf_path` exigem a biblioteca `tokenizers` e falham fechado sem ela.

- Journal assinado (`axiomc/journal.py`): envelope JSON canônico Ed25519 (`capsule_merkle_id`, metadados do gerador, `context_sha256`, tentativas rejeitadas com stage/witness/fault slice, linhagem de pinned tests), verificado contra trust roots/revogações. Registry grava o sidecar `.axjournal.json` ao lado do pacote (fail-closed sob trust store configurado) e o Workspace anexa via `attach_journal`; o journal nunca entra no payload Merkle — publicar com ou sem journal produz o mesmo `package_id` e hashes.

- Cabeçalho unificado v1.0: parser aceita `!AXIOM v1.0` (perfil opcional; programas de domínio único inferem o perfil para identidade L0), `THEORY:` por @node/?hole (omitido = default puro Int64), dispatch com precedência para teorias Decimal/Float explícitas e emissão canônica v1.0. `axiom migrate --to v1.0` deriva THEORY deterministicamente por cápsula; migração travada lossless em todo o corpus de exemplos (hashes de programa, bytes AX0x03 e status do verificador idênticos antes/depois).

Fora de escopo (sem redefinição): álgebra de edição/diff semântico e execução sombra (Fase 31), negociação multi-agente (Fase 32), spans LSP (Fase 29, fechada).

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Suíte dedicada: `tests/adversarial/test_phase30_context_journal_suite.py` (pack determinístico/orçamento/truncamento explícito, journal assinar/verificar/adulterar/revogar, ortogonalidade no Registry, migração lossless do corpus, CLI/MCP). Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega não promove a fase.
