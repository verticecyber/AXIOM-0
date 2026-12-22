---
title: AX-PHASE37-000 — Inventário da Fase 37
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-000_INVENTARIO.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-000-inventario/index.html
---

# AX-PHASE37-000 — Inventário da Fase 37

HEAD examinado: 0431300f4916589b34abdf598ce207157140ce18. Árvore já continha alterações locais em scripts/build_documentacao.py, scripts/agent_mode.py e 13 docs/study/*.md.

Medição Python 3.14 sobre 241 HTML sem 404: 67 normativas (6.921.714 bytes, 3.538.454 caracteres visíveis, ceil(chars/4)=884.614 tokens); 174 de arquivo (28.528.191 bytes, 14.323.082 caracteres, 3.580.771 tokens). docs/study: 14 HTML/13 MD; exemplos/casos_de_uso: 30 AX. llms.txt existe em raiz e docs; agent-index e llms-normative ausentes antes do build.

Governança: Fases 26–36 CLOSED_VERIFIED, Fase 37 PLANNED. docs/documentacao é gerada e tem gate byte a byte; fontes prevalecem. Makefile docs usa MkDocs strict; nenhum workflow em .github/workflows. Testes de documentação por nome: F35 examples, F36 site truth e postcycle regression.

Implementação local preexistente: conversor HTML-Markdown, entradas de índice/bundle e hook no builder. Gaps lidos: study MD tratado como fonte manual; 30 exemplos apontam para um único HTML/MD e os metadados descrevem os bytes AX; artefatos finais ainda não gerados; UI/gates permanentes não concluídos.
