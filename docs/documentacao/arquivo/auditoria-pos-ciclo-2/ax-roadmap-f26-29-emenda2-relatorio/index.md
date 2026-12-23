---
title: Relatório da 2ª emenda — Roadmap F26–29 (pareceres sobre `946eee5`)
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/AX-ROADMAP-F26-29_EMENDA2_RELATORIO.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/ax-roadmap-f26-29-emenda2-relatorio/index.html
---

# Relatório da 2ª emenda — Roadmap F26–29 (pareceres sobre `946eee5`)

HEAD de partida: `946eee52536e02dc3c255dc26a6f5e1908101881`. Natureza: emenda mínima cirúrgica, somente docs/governança — nenhum código de produção tocado, nenhuma fase renumerada de novo. Fases 26–29 seguem PLANNED; a Fase 26 abre somente após aprovação do dono desta emenda. Fontes (lidas inteiras): `PARECER_PEER_EMENDA_946EEE5_MUSE.md` (aprovado com ressalvas menores; nota posterior reconhecendo a régua mais dura do Luna) e `AX-ROADMAP-F26-29_VALIDACAO_EMENDA_946EEE5.md` (Luna: reprovado para abertura, B-01–B-06, 15 probes), arquivados nesta pasta. Régua adotada: a mais dura (Luna), por decisão do dono.

## Reprodução pré-emenda (executável, neste HEAD)

Probes ad-hoc sobre `946eee5` (resumo):

- B-01: fuzz sem propriedade ⇒ verifier `FUZZ_BOUNDED_5K_OK` (5000 amostras, 0 testes), MCP `status=PROVED`, registry `PUBLISHED` — janela 26→27 real e publicável.

- B-02: lote homogêneo runtime×2 via MCP ⇒ agregado `PROVED` hoje; a regra escrita na emenda 1 chamaria homogêneo de `VERIFIED_MIXED_TIERS` e ordenaria "tier mais fraco" sem definir ordem fuzz×runtime.

- B-03: runtime ⇒ `RUNTIME_CHECKED_ONLY` com `obligations_checked=0`; a definição anterior contava predicados compilados como avaliados.

- B-04: varredura recursiva confirma que hoje C/data só têm tokens de tier `SMT_PROVED` (categoria ii) — o defeito é do teste prometido (glob de 1º nível), não de emissor atual oculto.

- B-05: cauda antiga confirmada na descrição viva do registro (GOV L139: "…Fases 26–28 congeladas até Fases 19–22 em CLOSED_VERIFIED"); a mesma frase no changelog v5.7 (L28) é histórica e foi preservada. Nota do ADR-002 sem mapa individual.

- B-06: defeito de plano (aceite por presença de ação, códigos com sufixo aberto) — confirmado por leitura do item 13.

## Item a item (o que mudou, onde)

### B-01 — Guard `NO_OUTPUT_PROPERTY` entra na Fase 26

PLAN §10 item 10 ganha o subitem (d2): antes de qualquer aceitação/publicação, `FUZZ_BOUNDED` sem propriedade de saída (POST+INV+regras do OUT vazios) é recusado com `NO_OUTPUT_PROPERTY` (stage `FUZZ_NO_OUTPUT_PROPERTY`, fora de `ACCEPTED_VERDICTS`) em API, CLI, MCP, graph e Registry; publish recusado; consumidor legado nunca lê sucesso. A Fase 27 herda guard/status/campos sem redefini-los e completa a semântica F-02 (item 11 reescrito nesse sentido). A antiga "barreira de promoção" foi substituída pela regra "sem janela insegura" (não há intervalo de aceitação/publicação a bloquear) — item 10 e linha 26 da §9 atualizados. Aceite da 26 inclui recusa nas cinco superfícies.

### B-02 — Agregados homogêneo/misto fechados

Item 10 (e)/(g) reescritos: todas `formal` ⇒ `PROVED`; homogêneo `bounded_sampling` ⇒ `VERIFIED_FUZZ_BOUNDED`; homogêneo `runtime_check` ⇒ `VERIFIED_RUNTIME_CHECKED`; &gt;1 garantia distinta ⇒ `VERIFIED_MIXED_TIERS`. Equivalente no graph (`OPEN_PROVED`/`OPEN_VERIFIED_FUZZ_BOUNDED`/ `OPEN_VERIFIED_RUNTIME_CHECKED`/`OPEN_VERIFIED_MIXED_TIERS`/ `OPEN_WITH_ERRORS`). "Tier mais fraco" eliminado: graph_commit carrega `assurances_present` (conjunto ordenado) + `aggregate_status` pela regra acima + instrumentação/checagem por nó; fuzz e runtime não são ordenados entre si.

### B-03 — Instrumentado ≠ avaliado

Definição do item 10 (d) separada em dois campos: `properties_instrumented` (predicados compilados como assertivas/guardas emitidas) e `properties_checked` (predicados efetivamente avaliados: SMT = obrigações descarregadas pelo prover; fuzz = cláusulas avaliadas por amostra; runtime = só assertivas executadas em run observado). Graph open/commit e build tools sem invocação informam `properties_instrumented` e `properties_checked=0` explicitamente — compilação nunca conta como avaliação. A Fase 27 continua sem redefinir campos (só recusa `properties_checked == 0` por ausência de propriedade, via guard).

### B-04 — Varredura recursiva de verdade

Item 10 (a): o teste varre recursivamente `axiomc/**` (incl. `experimental/` e `data/`), os geradores/backends emissores de status/recibos e o backend C (`native/axiom_native.c` + cópia em `axiomc/data/`), classificando cada ocorrência em (i) status emitido, (ii) token de tier solicitado/declarado, (iii) nome de stage de erro. Allowlist por ocorrência/contexto com justificativa (não lista de strings únicas); ocorrência nova fora do inventário reprova o gate. Reproduzido hoje: hits no C/data são só tokens de tier (ii).

### B-05 — Referências de governança restantes

- GOV §5, descrição viva do registro AX-PLAN-001 (L139): cauda antiga substituída por "Fases 17–25 CLOSED_VERIFIED; corretivas 26–29 PLANNED; ciclo v0.10 (30–32) congelado até as corretivas fecharem". A mesma frase no changelog v5.7 (L28) é histórica e foi preservada.

- ADR-002: a nota de renumeração agora escreve o mapa individual 26→30 (AX-CONTEXT-JOURNAL), 27→31 (AX-EDIT-ALGEBRA), 28→32 (AX-NEGOTIATE). Changelogs históricos intactos.

### B-06 — Aceite LSP pelo efeito (registrado para a Fase 29)

Item 13 reescrito no aceite: códigos estáveis exatos e fechados no plano — `AX-LSP-SYN-001`, `AX-LSP-STATIC-001`, `AX-LSP-SMT-001`, `AX-LSP-SMT-002` (sem sufixo a fixar no teste); para cada code action, o teste aplica o WorkspaceEdit à fixture, compara o texto resultante ao esperado fixado (incl. `PINNED_TEST` com witness numérico da fixture C e linha exata inserida após o `POST:`) e reexecuta diagnóstico/checagem afirmando o desaparecimento/ mudança do diagnóstico. Presença em `codeAction` sem aplicação não conta. Registrado como obrigatório antes de executar/fechar a Fase 29.

### Ajustes associados

- UNKNOWN_TIMEOUT exato: item 10 (f) fixa `status=UNKNOWN_TIMEOUT`

- stage `SMT_TIMEOUT_FAIL_CLOSED`, fora de `ACCEPTED_VERDICTS` e sem sucesso em nenhuma superfície (CLI/MCP/graph/build/ Registry; publish/build recusam). Sondagem sintética aceita como evidência de mapeamento — sem alegar timeout real do solver.

- Legado `PUBLISHED`: item 10 (k) ganha o assert explícito — `status="PUBLISHED"` significa somente "publicado", nunca "verificado"; cliente antigo e novo leem o mesmo pacote nos três tiers.

- TLS `ResourceWarning`: isolado como subentrega separada e não-mascarável da Fase 26 (item 10m): coluna própria no relatório da fase, aceite próprio (suíte F24 sem warning), nunca somado às conclusões de tier.

- Docs gerada: §11 ganha a regra de exposição — árvore atrasada fora de exposição como referência pública de roadmap até a regeneração (dono/momento já declarados: executor da Fase 26, na entrega `READY_FOR_REAUDIT`); nenhuma publicação pública nova a cita como estado corrente e a regeneração antecede qualquer publicação que dela dependa.

## Arquivos deste commit (docs-only)

- `AX-PLAN-001`: §9 linha 26; §10 itens 10 (subitens a/d/d2/e/f/g/k/m

- regra sem-janela), 11 (herança do guard) e 13 (aceite por efeito); §11 exposição da docs gerada.

- `AX-GOV-001`: cauda viva do registro (L139).

- `AX-ADR-002`: mapa individual na nota de renumeração.

- `docs/project/auditoria-pos-ciclo-2/`: os dois pareceres desta rodada arquivados + este relatório.

Nenhum código de produção tocado; nenhum teste declarado como rodado além dos probes de reprodução acima. Fases 26–29 seguem PLANNED; a Fase 26 abre somente após aprovação do dono desta segunda emenda.
