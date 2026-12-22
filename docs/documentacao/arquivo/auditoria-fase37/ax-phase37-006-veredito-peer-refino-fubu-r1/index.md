---
title: Veredito peer R1 — refinamento FUBU do site
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-006_VEREDITO_PEER_REFINO_FUBU_R1.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-006-veredito-peer-refino-fubu-r1/index.html
---

# Veredito peer R1 — refinamento FUBU do site

Parecer independente: APROVADA. Sem bloqueadores. Registro do parecer recebido do dono do projeto para o fechamento da rodada.

- HEAD auditado: `2acad717e4500b7444ebfafc3d9fae61506c3738`, igual a `origin/main` na conferência do revisor.

- Base: `d5d296763a806491dea44f1c136dffd40a845be4`.

- Ambiente do revisor: Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4 e venv instalado com `requirements.lock --require-hashes`.

## Evidência reportada pelo revisor

- Pages: HTTP 200 para home, manual, Modo Agente, índice e raiz de exemplos, `llms.txt`, `agent-index.json` e os Markdown de contratos, Agents e Quickstart. `contracts.md` e `llms.txt` iguais ao commit pelo `cmp`.

- FUBU: First pass precede Holes, identifica os exemplos PT e indica o veredito esperado. A cápsula inédita `triplo_limitado` retornou `PROVED` com rc=0 e tier `SMT_PROVED`. A execução com entrada 7 retornou 21, rc=0. A variante que alterou só a POST para `OUT<=10` retornou `PARTIAL_REJECTED`, rc=1, com `POST[0]` violada, testemunha `x=5` e `OUT=15`, fatia de falha e proposta de reparo.

- Primer e MCP: primer rc=0 com cabeçalho `!AXIOM-PRIMER v0.1`. Inicialização MCP id=1, `serverInfo` igual a `axiom-mcp 0.9.0a0`.

- Markdown: na base, texto truncado em `x > 0 AND x`. No HEAD, comparador inteiro `x > 0 AND x < 0`, PRE/POST/INV/TEST completos e presentes no pacote normativo. Tabelas presentes em capsule, contracts, backends e status.

- Integridade: `agent-index.json`, `llms.txt` e `llms-normative.txt` iguais entre raiz e documentação por `cmp`. Manifesto com 279 documentos e ledger F17–37 `CLOSED_VERIFIED`, F38 `PLANNED`.

- Contraprova: a remoção da linha POST de `contracts.md` fez o gate falhar com rc=1 e ausência de `- POST`. O arquivo foi restaurado.

- Suítes: F36, F37 e gate do builder da F26, 33 testes OK, rc=0. Árvore limpa no checkout do revisor.

## Limites do parecer

O revisor não executou a inspeção visual desktop e estreita nem a leitura direta do clipboard, por indisponibilidade de navegador. A evidência dele para a interface consiste em bytes, rotas e testes. Não reexecutou a suíte do Quickstart no checkout separado do pin. O relato de navegação e cópia do executor consta de `AX-PHASE37-005_REFINO_FUBU.md` e tem origem distinta.

## Fechamento registrado pelo dono

Rodada de refinamento FUBU do site `CLOSED_VERIFIED` sobre `2acad717`, no escopo do parecer acima. Fase 37 mantém seu fechamento histórico sobre `59123bd4b9cef034b3802cd131a22e59484b53bf`. O parecer de refinamento não abre a Fase 38, que segue `PLANNED` no plano mestre.
