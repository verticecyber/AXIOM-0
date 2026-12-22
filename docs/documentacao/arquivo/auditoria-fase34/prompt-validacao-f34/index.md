---
title: Prompt de validação — Fase 34 (AX-NEGOTIATE-MP)
tier: archive
lang: pt
source: docs/project/auditoria-fase34/PROMPT_VALIDACAO_F34.md
html: documentacao/arquivo/auditoria-fase34/prompt-validacao-f34/index.html
---

# Prompt de validação — Fase 34 (AX-NEGOTIATE-MP)

Reauditoria independente sobre o HEAD publicado declarado no relatório de entrega da Fase 34. Escopo fechado (PLAN §14): negociação entre processos separados sobre mTLS TCP real, com PKI do operador e binding cunhado nas duas pontas. Fases 26–33 `CLOSED_VERIFIED` herdadas sem redefinição — não reabrir.

- Confirme HEAD publicado igual a `origin/main`, árvore limpa; use clone completo ou `--unshallow` (o builder deriva `<lastmod>` do histórico git; clone shallow pode divergir só no sitemap).

- Execute a suíte dedicada: `.venv/bin/python -B -m unittest tests.adversarial.test_phase34_multiproc_suite`. Deve cobrir processos reais separados via `axiom negotiate`: challenge (contradição reprovada no Z3 do arquiteto, proposta revisada aceita), counter (fill reprovado PRE⇒POST, envelope ampliado aceito) e escalate (pergunta estruturada + esclarecimento assinado) entre processos; journal do servidor assinado e verificável com `generator.channel` mTLS = fingerprint do worker; journal do cliente com o canal do arquiteto; pin de certificado do peer divergente (CA distinta) rejeitado tipado nas duas pontas (rc=2, `MtlsChannelError`) sem nenhum journal escrito.

- Reexecute por conta própria, fora da suíte: suba o servidor com PKI própria (`--port 0`, leia a linha LISTENING), rode um cliente challenge válido e confira resumos/journals; repita com o pin do certificado do servidor trocado e confirme falha tipada sem journal; tente um bluff (challenge sem prova) via cliente e confirme recusa pelo arquiteto.

- Execute F26–F33 isoladas, F24+F26+F33+F34 sob `-W error::ResourceWarning` e `make test` com Node disponível; registre comandos, contagens brutas, versões (Python/Node/gcc/Z3) e skips com motivo no mesmo ambiente — nunca transfira verde de outro ambiente.

- Execute o builder strict e confira a igualdade byte a byte das docs geradas (gate da F26).

- Confira README (linha 34), REMEDIATION_STATUS (bullet + seção da Fase 34), PLAN (§14 Fase 34), GOV (nota de entrega), SITE_BLUEPRINT (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado: todos dizem Fase 34 `READY_FOR_REAUDIT`, Fases 26–33 `CLOSED_VERIFIED` herdadas e Fase 35 PLANNED.

- Estado final desta rodada: Fase 34 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 35 PLANNED. Nenhum gate local do executor promove a fase.
