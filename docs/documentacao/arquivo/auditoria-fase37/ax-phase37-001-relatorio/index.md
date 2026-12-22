---
title: AX-PHASE37-001 — Entrega do modo de leitura para agentes
tier: archive
lang: pt
source: docs/project/auditoria-fase37/AX-PHASE37-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase37/ax-phase37-001-relatorio/index.html
---

# AX-PHASE37-001 — Entrega do modo de leitura para agentes

## Veredito de implementação

Entrega técnica pronta para reauditoria independente. A Fase 37 fica em `READY_FOR_REAUDIT`; não foi promovida a `CLOSED_VERIFIED`.

## Base e escopo

- HEAD de base: `0431300f4916589b34abdf598ce207157140ce18`.

- Trabalho: superfície de leitura de documentação para agentes, geração de espelhos Markdown, índice com metadados e hashes, bundles de contexto, controles de cópia progressiva, gates de consistência e sincronização do estado público.

- Nenhum arquivo de produção em `axiomc/` ou `.ax/` foi alterado.

- Nenhuma dependência foi adicionada. Nenhum deploy do GitHub Pages foi feito.

## O que foi entregue

- `docs/agent-index.json` (publicado na raiz do Pages) com 274 entradas: 231 de documentação, 13 páginas de estudo e 30 exemplos. A distribuição por tier é: 42 normativas, 18 de referência, 37 exemplos e 177 de arquivo histórico. O índice de `docs/documentacao/` contém 273 entradas; o índice raiz acrescenta a página de entrada do site.

- Espelhos Markdown das páginas, rotas Markdown explícitas e navegação para o índice e bundles. Os 30 espelhos de exemplos preservam exatamente os bytes do respectivo exemplo `.ax` dentro do bloco de código.

- `llms-normative.txt` com 296.918 bytes, incluindo estudo, referências ativas e exemplos, sem conteúdo de arquivo histórico.

- Cópias iguais de `llms.txt` na raiz, em `docs/` e em `docs/documentacao/`, cada uma com 11.466 bytes.

- CSS/JS locais com controles progressivos: os links Markdown permanecem utilizáveis sem JavaScript e os botões de cópia só aparecem quando a ação está disponível. A navegação e os estados de cópia usam rótulos acessíveis.

- Estado `Fase 37 READY_FOR_REAUDIT` sincronizado nas superfícies públicas e no material gerado.

## Revisão adversarial feita durante a implementação

- Estado público: encontrei texto vivo que ainda dizia `Fase 37 PLANNED` no blueprint do site e expectativas antigas nos testes de status. Corrigi as fontes e as asserções para exigir o estado atual nas superfícies ativas.

- Auditoria de idioma: a verificação da Fase 5 classificava cópias geradas multilíngues como fontes inglesas. Ajustei o escopo para ignorar as cópias geradas de `docs/documentacao/` e o bundle, cujos idiomas são declarados pelo manifesto; a auditoria continuou examinando as fontes elegíveis.

- Rebuild repetido: a injeção da barra de agente na página de entrada acumulava tags em rebuilds. O builder agora remove as injeções anteriores e escreve uma única forma canônica. A suíte testa determinismo em árvores temporárias e igualdade entre a saída gerada e a árvore commitada.

- Ambiente Node: uma execução isolada sem o diretório do Node no `PATH` falhou antes do smoke test, pois o teste exige Node. Reexecutei com o Node instalado explicitamente no `PATH`; passou. As execuções finais registradas abaixo tiveram Node disponível e nenhum skip.

- Conferência local: no Chrome com servidor local, a página mostrou o estado acessível `Copiado.` após acionar a cópia. A automação não disponibilizou leitura direta do clipboard do host; o teste Node também verificou o texto entregue ao callback de cópia. O viewport observado pelo navegador foi 487 CSS px de largura e não apresentou overflow horizontal. Não declaro validação em viewport de 390 px.

## Validação e números brutos

Ambiente WSL: Python 3.14.4, Node v22.20.0, gcc 15.2.0, Z3 4.13.4.

- Suíte principal via `make test`: 488 testes, OK.

- Suíte adversarial via `make test`: 355 testes, OK.

- Suítes F24 + F26 + F37 com `-W error::ResourceWarning`: 64 testes, OK, sem warnings e sem skips.

- Suíte dedicada F37: 10 testes, OK. Inclui manifesto, links, rotas, ausência de chrome HTML, bundle/tier, equivalência exata dos exemplos, cópia via Node, determinismo e sincronização de status.

- Gate de idioma da Fase 5: 5.140 arquivos-fonte elegíveis verificados, zero marcadores não ingleses indevidos.

- Builder MkDocs strict: rc=0, 229 páginas-fonte, 570 arquivos gerados, 41,72 MiB.

- Builds com `SOURCE_DATE_EPOCH=0` e `SOURCE_DATE_EPOCH=1893456000` produziram a árvore gerada byte a byte igual. O gate determinístico também passa na suíte.

- As diferenças de whitespace observadas estão restritas a linhas em branco indentadas emitidas pelo template MkDocs nas páginas HTML geradas; a igualdade byte a byte é verificada pelo gate da Fase 26.

## Limites

A reauditoria independente ainda está pendente. Não validei um deploy remoto do GitHub Pages, leitura direta do clipboard do sistema operacional, nem comportamento em todos os navegadores/tecnologias assistivas. A observação visual local e os testes automatizados não substituem essa reauditoria.

## Estado final requerido

Fase 37: `READY_FOR_REAUDIT`. `CLOSED_VERIFIED` permanece vedado até reauditoria independente. Nenhuma fase posterior foi promovida por esta entrega.

## Rodada corretiva (BF37-PEER-01/02, veredito R1 arquivado)

A re-auditoria peer R1 sobre `6d6278c7` reprovou a rodada com dois bloqueadores, ambos reproduzidos e corrigidos nesta rodada corretiva sobre o `origin/main` então atual (`4d3bdf79` público + entrega F37, ancestralidade conferida):

- BF37-PEER-01 (builder não-idempotente): `generate_study_mirrors` removia o `<link rel="alternate">` anterior, mas não o `<link rel="stylesheet" ...agent-mode.css>` — cada build acumulava mais um link por página de estudo (40 commitados × 13 páginas). Correção: a regex de remoção anterior agora cobre também o stylesheet (e nav/script já eram removidos); regeneração deixa exatamente 1 link de CSS, 1 alternate, 1 nav e 1 script por página. Contraprovas permanentes: `test_study_pages_carry_exactly_one_agent_injection` (contagens exatas) e `test_builder_twice_leaves_tree_clean` (duas execuções do builder sobre a árvore commitada exigindo snapshot idêntico — zero drift).

- BF37-PEER-02 (sitemap lastmod): o `<lastmod>` de `comece/visao-geral/` vinha do commit que tocou a fonte, posterior ao build do executor — o gate F26 falhava sobre clone limpo do HEAD publicado. Correção: regeneração já sobre a base publicada (o commit corretivo carrega o sitemap com a data do último toque real da fonte); travado ao reexecutar a suíte completa sobre o HEAD final (gate F26 verde em clone limpo é o critério da re-auditoria).

Veredito integral arquivado em `AX-PHASE37-002_VEREDITO_PEER_R1.md`. A fase permanece `READY_FOR_REAUDIT` sobre o novo HEAD corretivo; `CLOSED_VERIFIED` vedado até re-auditoria independente; Fase 38 PLANNED.
