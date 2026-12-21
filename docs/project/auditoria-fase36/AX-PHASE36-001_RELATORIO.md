# AX-PHASE36-001 — Entrega da Fase 36 (AX-SITE-TRUTH-AND-AI-FIRST)

**Base:** Fases 26–35 `CLOSED_VERIFIED` (F35 aprovada na reauditoria peer R2 sobre `348685d2d677a27aefa08cad8809c21df12c159e`, promoção em `befe87a9`)
**Estado:** Fase 36 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 37 PLANNED.
**Escopo:** decisão do dono em 2026-12-21 a partir da revisão editorial do site publicado. **Zero dependências novas** — `requirements.lock` intacto; só mkdocs-material/pygments já presentes e stdlib.

## Escopo entregue

- **Fim dos 404 e do banner-muro (builder):** `content.action.view`
  removido do tema gerado (sem links `raw/master/...` quebrados);
  override `partials/source.html` sem `data-md-component="source"`
  (zero fetch `releases/latest`, sem contadores de estrelas/forks;
  a cópia do override é purgada da saída). A faixa de status de
  ~6,2 KB repetida nas 223 páginas virou barra compacta única
  (≤220 chars, `data-search-exclude`) com selo, status, fonte real
  clicável (`blob/main/<path>`) e link AI-only; o ledger completo
  vive só em `comece/status/`.
- **Verdade única live + AI-only:** `docs/study/status.html`
  sincronizado (17–35 Closed (Verified), F36 READY_FOR_REAUDIT,
  F37 Planned; placeholder mobile encurtado para “Search”);
  `docs/llms.txt`, `llms.txt` de raiz e `AGENTS.md` atualizados;
  `llms.txt` gerado no build com mapa de seções (URLs HTML + raw) e
  os 30 casos do manifesto com comandos exatos.
- **Busca/UX:** separador do índice preservando `_`/`#`
  (`casos_de_uso`, `#h3_`, `DECREASES` buscáveis; `search_index.json`
  caiu de 3.952.130 para ~2,5 MB); lexer Pygments `.ax` embarcado aplicado
  em pós-processamento com texto preservado byte a byte (paridade
  assertada no build e travada pela suíte); badges
  PROVED/PARTIAL_REJECTED; paleta light+dark; tabelas/código sem
  corte mobile; exatamente um `<h1>` por página (inclusive 404);
  home sem nota interna e com links de seção reais para
  Taint/Governança/Projeto + linha dos 30 exemplos.
- **Honestidade pós-F35:** caso 29 com witness do parâmetro real
  (`base`) e variáveis shell válidas; caso 30 só promete integridade
  Merkle SHA-256 (o comando não assina Ed25519); journal do caso 27
  com hashes SHA-256 válidos e fault_slices realistas mantendo os
  dois comportamentos de orçamento executados pela suíte; caso 08
  sem fixar testemunha única do solver; `axiom run` de módulo não
  provado emite rejeição tipada rc=1 (sem traceback, com teste);
  notas de overflow confinado à PRE nos casos 01/02/06/09; POST
  `OUT == x` provado no canal (25); suíte F35 endurecida (comandos
  exatos + status do índice) e suíte F36 dedicada.

Sem redefinição das Fases 26–35. Fora de escopo: deploy no GitHub
Pages (ato do dono; a árvore gerada é verificada byte a byte) e
runs live sob AX-EVAL-PROTO-001.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc
15.2.0, Z3 4.13.4. Os números finais da árvore publicada são
reportados no relatório de entrega da rodada.

A entrega não promove a fase.
