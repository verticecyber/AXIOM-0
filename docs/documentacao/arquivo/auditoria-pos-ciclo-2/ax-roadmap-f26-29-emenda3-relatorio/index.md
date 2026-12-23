---
title: Relatório da 3ª emenda — Roadmap F26–29 (pareceres sobre `ccced89`)
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/AX-ROADMAP-F26-29_EMENDA3_RELATORIO.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/ax-roadmap-f26-29-emenda3-relatorio/index.html
---

# Relatório da 3ª emenda — Roadmap F26–29 (pareceres sobre `ccced89`)

HEAD de partida: `ccced8985b6686734a8f16dac1500e422c7865e9`. Natureza: emenda mínima cirúrgica, somente docs/governança — nenhum código de produção tocado, nenhuma renumeração nova. Fases 26–29 seguem PLANNED; a Fase 26 abre somente após aprovação do dono desta emenda. Fontes: parecer Luna V2 (`AX-ROADMAP-F26-29_VALIDACAO_EMENDA2_CCCED89.md`, arquivado aqui) + as três ressalvas do Muse conforme o prompt do dono (nenhum arquivo separado do Muse desta rodada foi recebido; aplicado a partir do texto do prompt, declarado na §Divergências).

## Reprodução pré-emenda (executável, neste HEAD)

Probes ad-hoc sobre `ccced89`:

- Lote misto (V2-01): programa SMT-válido + fuzz sem propriedade via MCP ⇒ top-level `PROVED` com os dois nós em `capsules` — o agregado atual esconde a cápsula sem propriedade. Lote SMT + `UNKNOWN_TIMEOUT` sintético ⇒ `REJECTED`/`SMT_SPEC_CHECK` genérico (sem precedência nomeada nem parcial explícito).

- `proofs[]` (V2-02): cápsula SMT válida via MCP ⇒ `proofs[0].smt2` com 4 linhas (`declare-const` + `check-sat`), zero `(assert` — nem a obrigação provada está codificada no artefato exportado hoje.

- Runtime (V2-03): verifier ⇒ `RUNTIME_CHECKED_ONLY`, `obligations_checked=0` (nenhuma propriedade avaliada sem run).

- Guard (B-01 herdado): fuzz sem propriedade segue `FUZZ_BOUNDED_5K_OK` + `PUBLISHED` (baseline inalterado, como esperado antes da Fase 26).

## Item a item

### V2-01 — Guard no gate externo da 26 + precedência de lote

- Gate de `CLOSED_VERIFIED` da Fase 26 (item 10) agora lista F-02 com os cinco caminhos (API, CLI, MCP, graph, Registry) e controles positivos (fuzz-com-propriedade e SMT aceitos).

- Regra de lote escrita como norma (novo subitem e2): status por cápsula sempre preservado; qualquer recusado ⇒ agregado `PARTIAL_REJECTED`; qualquer inconclusivo ⇒ `INCONCLUSIVE_PARTIAL` (precedência recusado &gt; inconclusivo &gt; homogêneo/misto de sucesso); proibido selecionar só a formal e responder `PROVED`; cápsula afetada nunca publicada; publish de lote com item recusado/inconclusivo recusado como um todo. Aceite inclui os dois lotes adversariais (SMT+fuzz-sem-propriedade; SMT+`UNKNOWN_TIMEOUT`), nos dois top-level não-sucesso.

- §9 linha da Fase 26: IDs passam a incluir "F-02 (guard mínimo, conclusão na 27)".

- Regressões exigidas da 26 nomeiam o PoC do guard nas cinco superfícies com controles positivos (ressalva Muse incluída).

### V2-02 — Validade do artefato em `proofs[]`

Item 10(i) reescrito: cada entrada de `proofs[]` codifica PRE e a obrigação correspondente (POST/INV/regra de saída) com asserts da obrigação, é reexecutável pelo auditor (z3 aceita o script) e tem `sha256` conferido sobre os bytes exatos — com controle SMT válido no aceite. Saída sem assert/obrigação é rejeitada ou movida a `verification_artifacts` com `proved=false`; status interno `PROVED` não valida o payload e digest de script vazio não é evidência. (Baseline reproduzido: hoje nem a cápsula SMT válida tem assert no artefato.)

### V2-03 — Runtime sem execução não se chama verificado

- Homogêneo runtime: `VERIFIED_RUNTIME_CHECKED` só com `properties_checked > 0` observado em todas as cápsulas; sem execução avaliada ⇒ `RUNTIME_GUARDED` (nome fechado único, nunca "verificado"), aplicado a agregado MCP/CLI, graph (`OPEN_RUNTIME_GUARDED` vs `OPEN_VERIFIED_RUNTIME_CHECKED`) e `publish_status` (`PUBLISHED_RUNTIME_GUARDED` vs `PUBLISHED_RUNTIME_CHECKED`).

- Contadores por garantia e por cápsula em campos separados (`obligations_checked` SMT, `samples_checked` fuzz, `properties_checked` runtime/avaliados) — proibido somar unidades distintas num único inteiro comparável no agregado.

### Ajustes menores (Luna)

- Fase 29: frase curinga antiga apagada (códigos por família com "sufixo fixado no teste" + presença-em-`codeAction`); ficam só os códigos exatos fechados e o aceite por efeito (B-06, já registrado como obrigatório antes de executar/fechar a Fase 29).

- TLS `ResourceWarning`: mantido como subentrega separada e não-mascarável da Fase 26 (coluna própria no relatório da fase) — confirmado, sem mudança de mapeamento.

- Docs gerada: mantida fora de exposição como referência pública de roadmap até a regeneração (dono/momento já declarados: executor da Fase 26, na entrega `READY_FOR_REAUDIT`), com a regra de que a regeneração antecede qualquer publicação pública dela dependente — confirmado, sem mudança.

### Ressalvas do Muse (correção obrigatória)

- Texto stale do "Fora de escopo" da Fase 26 apagado/substituído: "exigir propriedade no fuzz (Fase 27)" → "completar a semântica F-02 além do guard mínimo (Fase 27 herda guard/status/campos sem redefini-los)" — sem contradição com o guard na própria fase.

- Parágrafo antigo de fixtures da Fase 29: a frase do sufixo aberto + presença-em-`codeAction` foi apagada/substituída por códigos exatos + aplicação por efeito; fica só o texto novo (ranges das fixtures A/B/C preservados como definição, códigos e aceite pelo parágrafo B-06).

- Regressões + gate da Fase 26 nomeiam explicitamente o PoC do guard (cinco superfícies + controles positivos) — ver V2-01.

## Divergências declaradas

- O arquivo anexo indicado no prompt (`VALIDACAO_ADVERSARIAL_USO_AXIOM0.md`) é byte-idêntico à validação UX anterior (baseline `8382273`, já arquivada); o parecer V2 recebido é `AX-ROADMAP-F26-29_VALIDACAO_EMENDA2_CCCED89.md` (baseline `ccced89`), arquivado aqui. Nenhum arquivo separado do parecer do Muse desta rodada foi recebido — suas três ressalvas foram aplicadas a partir do texto do prompt do dono, como registrado.

- O timeout continua sondagem sintética de adaptador (sem timeout real do solver), como declarado nos pareceres anteriores.

## Arquivos deste commit (docs-only)

- `AX-PLAN-001`: §9 linha 26; §10 itens 10 (d/e/e2/g/i/k, regressões e gate), 13 (frase de fixtures).

- `docs/project/auditoria-pos-ciclo-2/`: parecer Luna V2 arquivado + este relatório.

Nenhum código de produção tocado; nenhum teste declarado como rodado além dos probes de reprodução acima. Fases 26–29 seguem PLANNED; a Fase 26 abre somente após aprovação do dono desta terceira emenda.
