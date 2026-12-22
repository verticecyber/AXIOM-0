---
title: AX-PHASE36-001 — Entrega da Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)
tier: archive
lang: pt
source: docs/project/auditoria-fase36/AX-PHASE36-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase36/ax-phase36-001-relatorio/index.html
---

# AX-PHASE36-001 — Entrega da Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)

Base: Fases 26–35 `CLOSED_VERIFIED` (F35 aprovada na reauditoria peer R2 sobre `348685d2d677a27aefa08cad8809c21df12c159e`, promoção em `befe87a9`) Estado: Fase 36 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 37 PLANNED. Escopo: decisão do dono em 2026-12-21 a partir da revisão editorial do site publicado. Zero dependências novas — `requirements.lock` intacto; só mkdocs-material/pygments já presentes e stdlib.

## Escopo entregue

- Fim dos 404 e do banner-muro (builder): `content.action.view` removido do tema gerado (sem links `raw/master/...` quebrados); override `partials/source.html` sem `data-md-component="source"` (zero fetch `releases/latest`, sem contadores de estrelas/forks; a cópia do override é purgada da saída). A faixa de status de ~6,2 KB repetida nas 223 páginas virou barra compacta única (≤220 chars, `data-search-exclude`) com selo, status, fonte real clicável (`blob/main/<path>`) e link AI-only; o ledger completo vive só em `comece/status/`.

- Verdade única live + AI-only: `docs/study/status.html` sincronizado (17–35 Closed (Verified), F36 READY_FOR_REAUDIT, F37 Planned; placeholder mobile encurtado para “Search”); `docs/llms.txt`, `llms.txt` de raiz e `AGENTS.md` atualizados; `llms.txt` gerado no build com mapa de seções (URLs HTML + raw) e os 30 casos do manifesto com comandos exatos.

- Busca/UX: separador do índice preservando `_`/`#` (`casos_de_uso`, `#h3_`, `DECREASES` buscáveis; `search_index.json` caiu de 3.952.130 para ~2,5 MB); lexer Pygments `.ax` embarcado aplicado em pós-processamento com texto preservado byte a byte (paridade assertada no build e travada pela suíte); badges PROVED/PARTIAL_REJECTED; paleta light+dark; tabelas/código sem corte mobile; exatamente um `<h1>` por página (inclusive 404); home sem nota interna e com links de seção reais para Taint/Governança/Projeto + linha dos 30 exemplos.

- Honestidade pós-F35: caso 29 com witness do parâmetro real (`base`) e variáveis shell válidas; caso 30 só promete integridade Merkle SHA-256 (o comando não assina Ed25519); journal do caso 27 com hashes SHA-256 válidos e fault_slices realistas mantendo os dois comportamentos de orçamento executados pela suíte; caso 08 sem fixar testemunha única do solver; `axiom run` de módulo não provado emite rejeição tipada rc=1 (sem traceback, com teste); notas de overflow confinado à PRE nos casos 01/02/06/09; POST `OUT == x` provado no canal (25); suíte F35 endurecida (comandos exatos + status do índice) e suíte F36 dedicada.

Sem redefinição das Fases 26–35. Fora de escopo: deploy no GitHub Pages (ato do dono; a árvore gerada é verificada byte a byte) e runs live sob AX-EVAL-PROTO-001.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega original foi `READY_FOR_REAUDIT`; a promoção não foi autoassinada.

## Rodada corretiva (BF36-PEER-01, veredito R1 arquivado)

A re-auditoria peer R1 sobre `946dd438` reprovou a rodada: os hrefs da barra compacta quebravam em 223 de 226 páginas (446 links) por off-by-one de profundidade — o builder contava separadores do caminho-fonte `.md`, mas a URL gerada tem um nível a mais por página. Correção aplicada nesta rodada, sobre `origin/main` (`4d3bdf79`, com ancestralidade conferida: `946dd438` e `4d3bdf79` contidos, nenhum commit além dos dois públicos):

- Profundidade pela URL de saída: nova `_url_depth` em `scripts/build_documentacao.py` computa a profundidade da URL gerada (home = 0; `index.md` no seu diretório; demais páginas = segmentos do destino + 1 pelo `directory_urls`) — nunca do caminho-fonte. Escolha declarada: href relativo calculado da URL de saída.

- Contraprova permanente total: `test_every_internal_href_resolves_against_filesystem` resolve todo href interno do site gerado contra o filesystem commitado (relativos a partir da URL da página; absolutos do site sob o prefixo `/AXIOM-0/documentacao/`), incluindo âncoras com caminho (path e id). Exclusões declaradas e contadas no teste: externos http(s), `mailto:`/`javascript:` e âncoras puras `#...`.

- Demonstração dos dois estados: antes da correção o resolvedor reportou 446 hrefs quebrados (ex.: `agentes/agents/index.html` → `../comece/status/` inexistente); depois da regeneração, zero quebrados em ~53,6 mil hrefs internos resolvidos.

- Varredura por categoria no builder: nenhum outro ponto monta href por contagem de profundidade/concatenação de `../` (navegação/badges/llms/sitemap são do próprio MkDocs); o resolvedor cobre a superfície inteira, não só a barra.

Veredito integral arquivado em `AX-PHASE36-002_VEREDITO_PEER_R1.md`. A fase permanece `READY_FOR_REAUDIT` sobre o novo HEAD corretivo; `CLOSED_VERIFIED` vedado até re-auditoria independente; Fase 37 PLANNED.

## Fechamento (reauditoria peer R2)

A Fase 36 foi aprovada por reauditoria peer independente (R2) sobre o HEAD `87422bc9f3132019be34397a1f5dee6047ceef29` sem correção obrigatória e fechada `CLOSED_VERIFIED` na promoção; veredito integral em `AX-PHASE36-002_VEREDITO_PEER_R2.md` (clone completo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4; resolvedor independente do peer: 52.976 hrefs internos, zero quebrados; suítes 165 OK; make test 478 + 345 OK; builder byte a byte idêntico). Limite declarado, sem suavização: deploy no GitHub Pages não verificado (a árvore gerada foi verificada byte a byte). Este relatório permanece como registro histórico da entrega `READY_FOR_REAUDIT` e da rodada corretiva — nada aqui foi reescrito.
