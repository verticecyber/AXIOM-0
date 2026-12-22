---
title: Parecer peer — Emenda do roadmap F26–29 (946eee5)
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/PARECER_PEER_EMENDA_946EEE5_MUSE.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/parecer-peer-emenda-946eee5-muse/index.html
---

# Parecer peer — Emenda do roadmap F26–29 (946eee5)

Data: 14/12/2026 Baseline conferido: `946eee52536e02dc3c255dc26a6f5e1908101881` sobre `01dd067` Veredito: EMENDA APROVADA COM RESSALVAS MENORES — Fase 26 pode abrir após aprovação do dono.

Diff de exatamente 8 arquivos, só docs/governança (README, REMEDIATION_STATUS, PLAN, GOV, ADR-002, relatório da emenda e os dois pareceres arquivados em `docs/project/auditoria-pos-ciclo-2/`). Nenhum código de produção tocado, fases 26–29 seguem PLANNED em todas as superfícies, nada promovido.

## Item a item

- A — Varredura PROVED: OK. Inventário nomeado (`synth.py`, `swarm.py`, `net_swarm.py`, `lens.py`, CLI, graph, MCP, equivalência), regra SMT-gated-ou-renomeado e teste de varredura automatizado com allowlist justificada. `SYNTHESIZED_STATIC_ONLY` e `ALL_GATES_PASSED` fechados; agregado misto SMT+runtime no aceite; build tools com `verification_status`/`assurance_kind` separados do `BUILT`; `proofs[]` só com obrigação SMT provada, não-SMT em `verification_artifacts[]` com `proved=false`; `graph_commit` com garantia explícita por tier e descrição sem "100% proved".

- B — Renumeração: OK. Referências ativas corrigidas; grep de resíduos só encontra changelogs históricos e notas de renumeração. Docs gerada declarada atrasada com dono e momento. README e REMEDIATION listam 26–29 PLANNED como proposta ao dono.

- C — `properties_checked`: OK. Definido na 26 com semântica fechada e `assurance_kind` com valores fechados; 27 herda.

- D — Compatibilidade: OK. `publish_status` aditivo qualificado como primário, `status="PUBLISHED"` legado depreciado, aceite com consumidor legado e novo nos três tiers.

- E — Barreira: OK com ressalva. Ordem mantida; regra escrita.

- F — Ambiente/skips: OK. Gate integral nos 4 itens, sem "idem", skips reportados.

- G — Vaguezas: OK. Lista fechada dos 11 exemplos, mapa F-08 no README, 4 code actions nomeadas, sem "ex.:", ResourceWarning mapeado para a Fase 26.

## PoCs reexecutados

- `synthesize_program_cegis` sem holes, POST falso ⇒ `SYNTHESIZED_PROVED` — confirmado.

- MCP `_tool_check` runtime com POST falso ⇒ agregado `PROVED`, `proofs[0].smt2` sem nenhum `(assert` — confirmado.

- MCP `_tool_build_wasm` mesmo caso ⇒ `BUILT` sem campo de tier — confirmado.

## Ressalvas menores

- Barreira E é de promoção, não de publicação/merge. O plano escreveu só "não promovível a `CLOSED_VERIFIED` enquanto F-02 aberto". Risco avaliado como baixo na prática do projeto, mas aprovar significa aceitar conscientemente essa janela.

- Fixtures da Fase 29 formulaicas, não numéricas fechadas. Falsificável, executor fixa os números no teste.

- Resíduo cosmético numa célula do GOV: frase histórica dentro de célula ativa.

Nota posterior (14/12/2026, após validação do Luna sobre o mesmo HEAD): o parecer do Luna reprovou a abertura com bloqueadores B-01 a B-06. Reconheço que B-01 endurece corretamente a minha ressalva 1 (fuzz sem propriedade publicável no intervalo 26→27 não é risco baixo; o guard mínimo deve entrar na 26) e que B-02 a B-06 são achados reais fora da minha análise. Este parecer fica arquivado como registro da rodada; a decisão de abertura deve seguir a régua mais dura.
