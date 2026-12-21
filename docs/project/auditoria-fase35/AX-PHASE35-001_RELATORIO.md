# AX-PHASE35-001 — Entrega da Fase 35 (AX-DOC-EXAMPLES)

**Base:** Fases 26–34 `CLOSED_VERIFIED` (F34 aprovada na reauditoria peer R1 sobre `5c2fda961913719a1f7f291a340bd925374d3794`, promoção em `d48c7577`)
**Estado:** Fase 35 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 36 PLANNED.
**Escopo:** decisão do dono em 2026-12-20 — atualizar a documentação completamente, inclusive no site, construindo dezenas de exemplos práticos reais, um caso de uso por ponto da linguagem (não apenas documentação técnica de referência).

## Escopo entregue

- **Trinta casos de uso executáveis** em `examples/casos_de_uso/`,
  dirigidos pelo `manifest.json` (id, arquivo, título, grupo, pontos
  da linguagem, status esperado, problema real, garantia provada e
  variação para experimentar): fundamentos inteiros (01–06),
  limites/overflow (07–11, incluindo a soma transbordante rejeitada
  com testemunha SMT), fluxo e laços (12–16, máscaras GT/LT,
  INV/DECREASES), tipos (17–21, Record, união, Decimal, bits),
  composição/sistema (22–26, CALL, @cap, ?hole, canal, TESTs) e
  ferramentas (27–30, contexto+journal, edição cirúrgica,
  negociação anti-bluff, registro `#h3_`).
- **Documentação viva no site:** seção “Exemplos práticos” em
  `docs/project/04_Exemplos_e_Casos_de_Uso/` (índice + 6 páginas de
  grupo) gerada a partir do manifesto e dos fontes `.ax` — o código
  exibido é o arquivo exato, travado por teste anti-drift.
- **Verificação automatizada:** a suíte dedicada parseia e verifica
  os 30 casos no pipeline SMT real com o status declarado no
  manifesto (28 PROVED; 08 REJECTED por overflow alcançável; 29
  REJECTED como módulo só com ?hole contraditório, negociável via
  driver da Fase 34) e confere que cada fonte aparece literal nas
  páginas.

Sem novos opcodes e sem redefinição das Fases 26–34. Fora de escopo:
runs live sob AX-EVAL-PROTO-001 (pendentes de endpoint/chaves) e
publicação do Pages (ato do dono; o gate verifica o gerado local).

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc
15.2.0, Z3 4.13.4. Os números finais da árvore publicada são
reportados no relatório de entrega da rodada.

A entrega não promove a fase.
