---
title: AX-PHASE42-002 — Parecer independente da F42
tier: archive
lang: pt
source: docs/project/auditoria-fase42/AX-PHASE42-002_VEREDITO_INDEPENDENTE.md
html: documentacao/arquivo/auditoria-fase42/ax-phase42-002-veredito-independente/index.html
---

# AX-PHASE42-002 — Parecer independente da F42

PASS no escopo executado. Parecer fornecido por Juan e registrado em 2026-12-28. HEAD documental auditado `217ffcf439e484fe07b1d933cf36f440df8cd64b`. Candidato executável `5eb19ae39e1cc667a05a966a302632bcf0c7ac40`, árvore `d10e6e9160f6b751d28d24b11d086e2081d9612f`.

| Verificação | Resultado reportado pelo validador |
| --- | --- |
| Custódia | ZIP `4a0a5c3c09c138cb2c318ede01c8d517d48f52ec610c2e3ba456169235337df7`, 348.152.874 bytes. 192/192 entradas conferidas após extração |
| Linhagem | Candidato ancestral do HEAD auditado. Delta de execução vazio entre ambos |
| Wheel | SHA-256 `2ca2a6822868053ca6a31589f56edf810bd5c69aa5db911d51120a7da8aac972`. Rebuild byte a byte a partir do candidato com seu SOURCE_DATE_EPOCH. O gate fresco no HEAD documental usa a época daquele commit, que produz outro SHA reproduzível |
| Proveniência e OCI | Verificação do pacote extraído aprovada. OCI carregado e executado sem rede como UID/GID 65534, com versão e saída esperadas |
| Logs e site | Hashes dos gates e regressões conferidos. Dois manifestos idênticos de 632 arquivos, SHA-256 `189974bccbb58c95a1a83ef565977cabd959b7abfd4526f16f7e933c8812759e` |
| Matriz | 12/12 mutações específicas da F42. Hashes de log e diff recalculados. Restauração conferida contra fontes. A matriz de 29 casos da F41 pertence a outra fase |
| Reexecução | Suíte F42 15/15 e gate completo rc 0 no HEAD documental. Instalações frias 3.11/3.12, VCs, OCI, upgrade/restore, SBOM e proveniência aprovados |

O validador conferiu os logs e hashes das duas descobertas de `make test` (611 + 478) entregues pelo executor. A execução independente rodou o gate de release, a suíte dedicada, o rebuild do wheel, a imagem OCI e a verificação de proveniência.

O recibo original `delivery42.json` e o ZIP da candidata permanecem preservados como evidência histórica da entrega.
