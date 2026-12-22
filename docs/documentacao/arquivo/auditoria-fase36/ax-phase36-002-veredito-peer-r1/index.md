---
title: Veredito peer — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase36/ax-phase36-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-21, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

REPROVADA — Fase 36 permanece READY_FOR_REAUDIT sobre 946dd4384c165114f7a78ca1b91e33f578c34cfe; CLOSED_VERIFIED vedado. Fase 37 PLANNED. Ambiente: clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado.

## Bloqueador — BF36-PEER-01: links da barra de status quebrados em 223 de 226 páginas

A claim central da fase é "zero links reais quebrados" e a barra compacta nova é a superfície entregue. PoC do peer, resolvendo cada href contra o filesystem do site gerado (commitado e rebuild): 226 páginas com ax-status-bar; 446 links quebrados (status + AI-only/llms.txt em cada página aninhada). Ex.: agentes/agents/index.html traz href="../comece/status/", que resolve para agentes/comece/status/ — inexistente. Páginas a 3 níveis trazem ../../ onde a URL exige ../../../. Só home/404 e arquivo/index.html resolvem.

Causa raiz em scripts/build_documentacao.py:103: depth = dst_rel.count("/") conta separadores do caminho-fonte .md (agentes/agents.md = 1), mas a URL gerada tem um nível a mais (agentes/agents/ = 2). Off-by-one sistemático.

A suíte F36 não pega: test_compact_status_bar_everywhere_and_small só assert substring "comece/status/" e "llms.txt" no texto, nunca resolve o href. Mesma família dos gates frouxos F35-POST-03 que a fase declara ter fechado.

Correção exigida: profundidade calculada pela URL de saída (ou href absoluto do site, declare qual no relatório) — nunca pelo caminho-fonte .md. Contraprova permanente na suíte resolvendo todo href interno do site gerado contra o filesystem, não só os da barra: cada href relativo resolvido a partir da URL da página tem que apontar para arquivo ou diretório-com-index.html existente. O teste tem que falhar sobre a árvore atual (446 quebrados) antes da correção e passar depois — demonstre os dois estados no relatório. Exclusões declaradas, não silenciosas: href externo, mailto: e âncora pura (#...) ficam fora da resolução, mas contados e nomeados no teste; âncora com caminho (pagina/#id) resolve o caminho e, se o id for verificável no HTML gerado, o id também. Regenerar docs pelo builder strict, byte a byte, incluindo o refresh de README/examples de 38ab981e já publicado.

## Aprovado e reexecutado pelo peer (R1)

Suítes dedicadas 164 OK; make test principal 477 + adversarial 344 OK zero skips; ResourceWarning 100 OK; builder strict 225 páginas-fonte/271 arquivos byte a byte; sem href raw/master real, sem fetch releases/latest, exatamente um por página, barra compacta, search_index com os 6 tokens (casos_de_uso, journal_exemplo, #h3_, DECREASES, PARTIAL_REJECTED, TRUNCATED), claims sincronizadas, caso 27 (1000 → TRUNCATED:, 50 → fail-closed) e axiom run do caso 08 com rejeição tipada rc=1 sem traceback.

## Limites declarados que seguem

Deploy no GitHub Pages não verificado; runs live sob AX-EVAL-PROTO-001 pendentes de endpoint/chaves. Fase 36 permanece READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até a rodada corretiva fechar BF36-PEER-01 e passar em re-auditoria independente; Fase 37 PLANNED.
