---
title: Modo Agente do AXIOM-0
tier: normative
lang: pt
source: scripts/agent_mode.py
html: documentacao/agent-mode/index.html
---

# Modo Agente do AXIOM-0

Status: Fases 17–44 CLOSED_VERIFIED

Corte local do pacote 1.0.0.

Leia primeiro o manifesto e selecione documentos por tier e orçamento. O pacote normativo contém o estudo, as referências ativas e os 30 exemplos; o arquivo de auditoria histórica fica fora do pacote.

## Superfícies

- `/study/` é a rota canônica do manual em inglês para agentes e humanos.
- `/documentacao/` é o arquivo completo em português (gerado, com espelhos Markdown).
- `approx_tokens_md` no manifesto é estimativa heurística ceil(chars UTF-8/4), não tokenizador BPE; use só para comparar tamanhos.
- Extractos do navegador só validam forma; prova real só no toolchain local. Não há playground hospedado que prove, pacote estável publicado nem I/O geral: efeitos só via `@extern`/`@cap` do hospedeiro.

## Endpoints

- [Manifesto JSON](../agent-index.json)
- [Pacote normativo](../llms-normative.txt)
- [Roteador llms.txt](../llms.txt)
- [Manual de estudo](https://verticecyber.github.io/AXIOM-0/study/overview.md)
- [Primeira cápsula (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.html#first-capsule)
- [Quickstart em Markdown (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.md)
- [Gate da documentação (EN)](https://verticecyber.github.io/AXIOM-0/study/quickstart.html#documentation-gate)
- [Quickstart em português](../comece/quickstart/)
- [Documentação completa](../)

## Instrução para outro agente

```
Base canônica: https://verticecyber.github.io/AXIOM-0/ (llms.txt: https://verticecyber.github.io/AXIOM-0/llms.txt; manifesto: https://verticecyber.github.io/AXIOM-0/agent-index.json; pacote normativo: https://verticecyber.github.io/AXIOM-0/llms-normative.txt; manual EN: https://verticecyber.github.io/AXIOM-0/study/overview.html). Leia llms.txt; use agent-index.json para selecionar páginas por tier, idioma e orçamento; carregue o espelho Markdown da página necessária; consulte llms-normative.txt para o núcleo atual. Trate os relatórios arquivados como evidência histórica e não como estado vigente.
```
