---
title: Correção das fricções do site — rodada 2
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-004_FRICCOES_SITE_R2.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-004-friccoes-site-r2/index.html
---

# Correção das fricções do site — rodada 2

Rodada pronta para reauditoria (READY_FOR_REAUDIT). Base e ancestralidade local verificadas em `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`, referência local `origin/main` no início. Sem reset ou promoção de fase por esta entrega.

## Antes e depois

| Ponto | Evidência antes | Correção e verificação |
| --- | --- | --- |
| Exemplos | `git cat-file -e fc2d7e12:docs/documentacao/exemplos/index.html` devolveu 128. Nessa base, tanto o Modo Agente quanto `llms.txt` já apontavam para o filho `exemplos/00-indice/`. | A rota curta também passou a existir. No navegador local, o link “Trinta exemplos” abriu “Casos de uso reais” com HTTP 200. |
| Endpoints | O site oferece os dois mounts, na raiz do Pages e em `/documentacao/`. | A raiz foi declarada canônica. As três cópias no subdiretório têm igualdade byte a byte com seus canônicos. O mesmo teste rejeitou, em arquivos temporários, uma mutação em cada espelho. A instrução copiável usa a URL-base absoluta. |
| Quickstart | O bloco PT parava no exemplo escrow com `REJECTED / POLICY_REQUIRED`; havia ainda um argumento iniciado por `#` sem aspas e um MCP em modo interativo. O índice de busca não continha a revisão que introduziu o pin. | As duas línguas usam o exemplo financeiro e documentam pré-requisitos, venv, pin e resultado esperado. O handshake usa entrada finita. A busca incorpora o conteúdo do Quickstart e usa o hash atual de `site.js`. |
| Orçamento e categorias | Os números de superfície e tier podiam ser somados indevidamente. | `approx_tokens_md` usa `ceil(caracteres Unicode/4)`, heurística sem tokenizador BPE. Há duas partições independentes de 277 entradas: 234 documentação + 13 estudo + 30 exemplos, ou 42 normativas + 18 referências + 179 arquivo + 38 exemplos. |
| Espelhos | Havia navegação aglutinada, incluindo rótulos Previous/Next. | Removedores e testes conferem os espelhos, a ausência de navegação de interface e a estrutura de exemplos e blocos de código de estudo. |
| Status e idioma | A apresentação precisava identificar o estado da faixa F17–25 e a mudança de idioma. | As fases 17–25 aparecem como Closed (Verified), conforme o registro canônico. Runs live seguem como pendência separada. `/study/` é a rota canônica EN, `/documentacao/` é a rota PT, e a troca é indicada na instrução para agentes. |

## Execução

WSL Ubuntu, Python 3.14.4, Node v22.20.0. Os dois Quickstarts foram extraídos dos blocos publicados e rodados com `bash -ex`, cada um em um diretório novo, via clone HTTPS, venv criado do zero e checkout no pin. EN mostrou 17 testes em 35,324 s, OK. PT mostrou 17 testes em 17,040 s, OK. Ambos retornaram `PROVED` no check financeiro, `OK(value=115.00, raw=11500, err=NONE)` no run, o cabeçalho `!AXIOM-PRIMER v0.1` e o MCP `protocolVersion=2024-11-05`, `serverInfo=axiom-mcp/0.9.0a0`.

O resolvedor separado dos testes do projeto leu os HTMLs com `HTMLParser`, aplicou `urljoin` a partir da raiz do Pages e verificou arquivos ou `index.html` no filesystem. Conferiu 94.180 hrefs HTML, 84 referências nos dois roteadores, 554 caminhos em cada índice e 6 referências na tabela Markdown. Ausentes na árvore real: 0. A contraprova acrescentou um destino inexistente e o resolvedor rejeitou exatamente essa referência. O teste permanente também substituiu o destino anunciado do índice de exemplos e exigiu falha do gate.

Dois builds strict consecutivos produziram a mesma árvore: 232 páginas-fonte, 576 arquivos gerados, 42,84 MiB, com os hashes dos 838 arquivos em `docs/` idênticos antes de arquivar este relatório.

A interface foi conferida no navegador integrado do Codex, com o site servido localmente no prefixo do Pages. O Chrome externo não estava disponível. A navegação principal retornou 200. O servidor local registrou duas requisições auxiliares não anunciadas como links (o favicon implícito e um sitemap relativo pedido pelo tema), fora do resultado de zero destinos anunciados ausentes. Não houve conferência de deploy remoto.

## Suíte completa

Resultado de make test com o Python do venv e Node no PATH:

```
Ran 500 tests in 386.694s
OK
Ran 367 tests in 301.962s
OK
```
