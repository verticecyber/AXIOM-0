---
title: Modo Agente do AXIOM-0
tier: normative
lang: pt
source: scripts/agent_mode.py
html: documentacao/agent-mode/index.html
---

# Modo Agente do AXIOM-0

Status: Fases 17–37 CLOSED_VERIFIED · Fase 38 PLANNED

Leia primeiro o manifesto e selecione documentos por tier e orçamento. O pacote normativo contém o estudo, as referências ativas e os 30 exemplos; o arquivo de auditoria histórica fica fora do pacote.

## Superfícies

- `/study/` é a rota canônica do manual em inglês para agentes e humanos.
- `/documentacao/` é o arquivo completo em português (gerado, com espelhos Markdown).
- Extractos do navegador só validam forma; prova real só no toolchain local. Não há playground hospedado que prove, pacote estável publicado nem I/O geral: efeitos só via `@extern`/`@cap` do hospedeiro.

## Endpoints

- [Manifesto JSON](../agent-index.json)
- [Pacote normativo](../llms-normative.txt)
- [Roteador llms.txt](../llms.txt)
- [Manual de estudo](https://verticecyber.github.io/AXIOM-0/study/overview.md)
- [Quickstart de estudo](https://verticecyber.github.io/AXIOM-0/study/quickstart.html)
- [Documentação completa](../)

## Instrução para outro agente

Leia llms.txt; use agent-index.json para selecionar páginas por tier, idioma e orçamento; carregue o espelho Markdown da página necessária; consulte llms-normative.txt para o núcleo atual. Trate os relatórios arquivados como evidência histórica e não como estado vigente.
