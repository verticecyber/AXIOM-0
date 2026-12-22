---
title: AX-PHASE35-001 — Entrega da Fase 35 (AX-DOC-EXAMPLES)
tier: archive
lang: pt
source: docs/project/auditoria-fase35/AX-PHASE35-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase35/ax-phase35-001-relatorio/index.html
---

# AX-PHASE35-001 — Entrega da Fase 35 (AX-DOC-EXAMPLES)

Base: Fases 26–34 `CLOSED_VERIFIED` (F34 aprovada na reauditoria peer R1 sobre `5c2fda961913719a1f7f291a340bd925374d3794`, promoção em `d48c7577`) Estado: Fase 35 `CLOSED_VERIFIED` por reauditoria peer independente R2 do HEAD `348685d2d677a27aefa08cad8809c21df12c159e` (veredito: `AX-PHASE35-002_VEREDITO_PEER_R2.md`); Fase 36 PLANNED. Escopo: decisão do dono em 2026-12-20 — atualizar a documentação completamente, inclusive no site, construindo dezenas de exemplos práticos reais, um caso de uso por ponto da linguagem (não apenas documentação técnica de referência).

## Escopo entregue

- Trinta casos de uso executáveis em `examples/casos_de_uso/`, dirigidos pelo `manifest.json` (id, arquivo, título, grupo, pontos da linguagem, status esperado, problema real, garantia provada e variação para experimentar): fundamentos inteiros (01–06), limites/overflow (07–11, incluindo a soma transbordante rejeitada com testemunha SMT), fluxo e laços (12–16, máscaras GT/LT, INV/DECREASES), tipos (17–21, Record, união, Decimal, bits), composição/sistema (22–26, CALL, @cap, ?hole, canal, TESTs) e ferramentas (27–30, contexto+journal, edição cirúrgica, negociação anti-bluff, registro `#h3_`).

- Documentação viva no site: seção “Exemplos práticos” em `docs/project/04_Exemplos_e_Casos_de_Uso/` (índice + 6 páginas de grupo) gerada a partir do manifesto e dos fontes `.ax` — o código exibido é o arquivo exato, travado por teste anti-drift.

- Verificação automatizada: a suíte dedicada verifica os 30 casos pelo caminho completo da CLI (`axiom check`, gates estático/policy/perfil + SMT) com o status agregado declarado no manifesto — o status exibido é o que a CLI devolve: 28 PROVED (o caso @cap com a policy entregue em `examples/casos_de_uso/audit_policy.axpolicy.json` e o canal com perfil `@async` + `Queue<=4`); 08 PARTIAL_REJECTED (overflow alcançável com testemunha); 29 PARTIAL_REJECTED como módulo só com ?hole contraditório, negociável via driver da Fase 34. Cada fonte e cada campo exibido do manifesto (título, problema, garantia, pontos, try, esperado) é travado por teste anti-drift, e as páginas de ferramentas trazem os comandos reais executáveis (context, edit+check, negotiate, pkg publish/resolve). Rodada obrigatória da promoção (R2): o caso 27 reproduz os dois comportamentos de orçamento com o journal de exemplo entregue (1000 tokens → ledger `TRUNCATED:` 974/1000; 50 → `ERR_CONTEXT_BUDGET_TOO_SMALL`), executados pela suíte, e os comandos de fluxo exatos (27–30) mais a linha de status de cada caso no índice são travados contra o manifesto.

Sem novos opcodes e sem redefinição das Fases 26–34. Fora de escopo: runs live sob AX-EVAL-PROTO-001 (pendentes de endpoint/chaves) e publicação do Pages (ato do dono; o gate verifica o gerado local).

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega original foi `READY_FOR_REAUDIT`; a promoção não foi autoassinada.

## Fechamento (reauditoria peer R2)

A Fase 35 foi aprovada por reauditoria peer independente (R2) sobre o HEAD `348685d2d677a27aefa08cad8809c21df12c159e` e fechada `CLOSED_VERIFIED` nesta publicação; veredito integral arquivado em `AX-PHASE35-002_VEREDITO_PEER_R2.md` (clone completo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Evidência do peer sobre `348685d2`: suítes F35+F34+F33+F32+F31+F30+F29+F26+F27+F28 154 OK; make test 467 + 334 OK, zero skips; F24+F26+F33+F34+F35 90 OK sob `-W error::ResourceWarning`; builder byte a byte idêntico. A promoção carrega as duas correções obrigatórias do R2: o caso 27 reproduz o ledger `TRUNCATED:` real (974/1000 com o journal de exemplo; `ERR_CONTEXT_BUDGET_TOO_SMALL` em budget 50), ambos executados pela suíte, e os comandos de fluxo exatos (27–30) mais a linha de status de cada caso no índice são travados contra o manifesto — tudo com contraprovas aditivas na suíte F35 (contagens acima das do veredito R2 vêm só dessas contraprovas).

Limites declarados do veredito R2, sem suavização: deploy no GitHub Pages não verificado (a árvore gerada é verificada byte a byte); o fluxo 29 (negotiate) foi conferido como comando exibido, com o par multi-processo já coberto pela suíte F34.
