# Relatório da emenda — Roadmap Fases 26–29 (pareceres Muse + Luna)

> **HEAD de partida:** `01dd067afbc28c9332992a17ac9b39a5ee5a38b0`
> ("Roadmap: add corrective Phases 26-29 (PLANNED)…").
> **Natureza:** somente docs/governança — nenhum código de produção
> alterado. Fases 26–29 seguem **PLANNED**; a Fase 26 abre somente
> após aprovação do dono desta emenda.
> **Fontes (lidas inteiras):** `PARECER_PEER_ROADMAP_F26-29_MUSE.md`
> (aprovado com ressalvas) e `VALIDACAO_ROADMAP_F26_29.md` (Luna,
> reprovado para abertura; B-01–B-04), arquivados nesta pasta.

## Reprodução pré-emenda (executável, neste HEAD)

Probes ad-hoc em `/tmp` sobre `01dd067` (saídas resumidas):

- **Varredura `PROVED`:** ocorrências em `axiomc/` incluem, além das
  já mapeadas, `synth.py` (`SYNTHESIZED_PROVED`), `swarm.py:129` e
  `net_swarm.py:560` (`PROVED`/`ALL_GATES_PROVED` gated por
  `is_accepted_verdict`), `lens.py` (badges gated em `status ==
  "PROVED"`, sítios a verificar um a um) e ecos no CLI.
- **`synth.py`:** `synthesize_program_cegis` em cápsula **sem holes e
  com POST falso** (`OUT >= 100`, identidade) ⇒
  `SYNTHESIZED_PROVED`, `bindings={}` — só análise estática.
- **`graph_commit`:** workspace runtime com POST falso ⇒
  `OPEN_PROVED` (1 nó) e commit `COMMITTED`, arquivo L0 de 209 B
  gravado; descrição da tool: *"Verify 100% proved workspace
  integrity…"*.
- **`axiom_build_wasm`:** cápsula runtime com POST falso ⇒
  `status=BUILT`, `tier=None`, `assurance_kind=None`,
  `proof_tier=None` (compilação sem garantia de verificação).
- **`proofs[]`:** `axiom_check` runtime/fuzz ⇒ `proofs[0].smt2` com
  4 linhas, **zero `(assert`** (só `declare-const` + `check-sat`) —
  artefato sem obrigação, rotulado como prova.
- **Resíduos de numeração (B-01):** PLAN campo Status (linha 10:
  "FASES 26–28 CONGELADAS…", texto pré-F20), PLAN §8.6 (itens 1–2:
  "(Fases 18 a 28)" / "Fases 26 a 28 constroem a Camada Cognitiva"),
  GOV §5 célula do AX-PLAN-001 (status v5.3 antigo), ADR-002 linha 10
  ("Trilha Cognitiva v0.10 (Fases 26–28)") — todos confirmados.
- **Docs gerada:** `docs/documentacao/` contém a numeração antiga
  (PLAN/ADR/GOV gerados) e **não** contém `AX-TIER-FIDELITY` — atraso
  confirmado.
- **Exemplos (Fase 28):** inventário `examples/**/*.ax` = 11 arquivos,
  todos com registradores numéricos (stream_pipeline `%0`–`%14`,
  invoice `%0`–`%13`, hybrid 10, lru 8, escrow 7, ledger 6, demais
  1–3); nenhum isento por natureza.
- **TLS `ResourceWarning`:** observado em execuções desta sessão na
  suíte F24 (`unclosed <ssl.SSLSocket …>`), teste verde com warning.
- **F-03 herdado:** timeout continua sondagem sintética de adaptador
  (sem timeout real de solver) — reproduzido na rodada anterior e
  assim mantido no aceite da Fase 26.

Nenhum item dos pareceres deixou de reproduzir no executável; onde a
sondagem é sintética (F-03) ou qualitativa (F-08), está declarado.

## Item a item (o que mudou, onde)

### A. Varredura `PROVED` completa + três casos Luna

- PLAN §10 item 10 reescrito: inventário da varredura nomeado
  (`synth.py`, `swarm.py`, `net_swarm.py`, `lens.py`, CLI, graph,
  MCP, equivalência) com regra "SMT-gated ou renomeado" e **teste de
  varredura automatizado** (literais `PROVED` em `axiomc/*.py` contra
  tabela allowlist justificada no teste; ocorrência nova reprova).
- `synth.py`: `SYNTHESIZED_PROVED` só com prova SMT da cápsula
  sintetizada; estática-only ⇒ `SYNTHESIZED_STATIC_ONLY` (nome
  fechado). `swarm`/`net_swarm`: registro com status real do tier e
  stage fechado `ALL_GATES_PASSED`.
- **graph_commit (decisão registrada):** commit **permitido com
  garantia explícita** — resposta com `assurance_kind` por nó,
  `properties_checked` do workspace e garantia = tier mais fraco;
  descrição da tool corrigida (teste reprova substring
  `100% proved`); runtime com POST falso commita como
  `runtime_check` declarado, nunca "proved".
- **Build tools:** `BUILT` separado de `verification_status`/
  `assurance_kind`/records por cápsula nas quatro tools de build/run
  wasm/x86_64/aarch64.
- **`proofs[]`:** só obrigação SMT provada entra em `proofs`
  (digest conferível preservado); não-SMT vai para
  `verification_artifacts[]` com `proved=false`,
  `kind=obligation_script_unproved`.
- Agregado **misto** SMT+runtime na mesma chamada entra no aceite
  (`VERIFIED_MIXED_TIERS` com records distintos).

### B. Renumeração residual + documentação gerada

- Corrigidas as referências **ativas**: campo Status do PLAN (linha
  10, reescrito para o estado 17–25 closed / 26–29 planned / 30–32
  congelado), PLAN §8.6 itens 1–2 (18–32; 30–32 constroem o v0.10),
  célula de registro do AX-PLAN-001 na tabela do GOV §5, e Evidência
  de Validação do ADR-002 (linha 10 → 30–32 com remissão à nota).
  Changelogs históricos (PLAN v5.2/v5.3, GOV v5.4/v5.7, ADR v1.0)
  **preservados** como registro.
- **Docs gerada:** atraso **declarado no PLAN §11** com dono e
  momento — dono: executor da Fase 26; momento: entrega
  `READY_FOR_REAUDIT` da Fase 26, via `scripts/build_documentacao.py`
  a partir das fontes corrigidas. Até lá, `docs/documentacao/` está
  declarado atrasado para numeração/status e não deve ser citado
  como referência corrente (fontes em `docs/project/` prevalecem).
  (Não regenerada neste commit: a árvore gerada inteira é artefato
  da Fase 26, não desta emenda de plano.)
- **Listagem pública:** sem decisão registrada do dono, **proponho
  listar** — aplicado como proposta marcada: README e
  REMEDIATION_STATUS ganham as Fases 26–29 como ☐/⏳ PLANNED com a
  nota "(emenda aguardando aprovação do dono)". Se o dono preferir
  não listar, a remoção é cosmética e reversível; o silêncio, não.

### C. Dependência `properties_checked`

Resolvido no plano: **a Fase 26 define o campo e sua semântica**
(contagem de cláusulas de saída avaliadas: POST+INV+regras do OUT,
por motor de tier; valores fechados de `assurance_kind`:
`formal`/`bounded_sampling`/`runtime_check`). A Fase 27 **não
redefine** — apenas recusa `properties_checked == 0` por ausência de
propriedade. Escrito no item 10 (definição) e no item 11 (herança).

### D. Compatibilidade de `PUBLISHED` (decisão registrada)

Estratégia aditiva com depreciação, escrita no item 10: campos
novos `publish_status` (valores fechados `PUBLISHED_SMT_PROVED`,
`PUBLISHED_FUZZ_BOUNDED`, `PUBLISHED_RUNTIME_CHECKED`) +
`assurance_kind` como status primário em CLI/MCP; campo legado
`status="PUBLISHED"` **mantido nesta fase** (asserts antigos de
F11/CLI/MCP seguem verdes **sem reescrita**); remoção do legado só
em mudança versionada futura anunciada. Aceite cobre consumidor
legado e novo na API Registry, CLI e MCP, nos três tiers. Ajustar
assert para nome novo **não** é o aceite.

### E. Barreira de promoção 26 → 27 (regra escrita)

Ordem mantida 26→27→28→29. Regra no item 10 e na nota do GOV: **a
Fase 26 pode implementar e chegar a `READY_FOR_REAUDIT`, mas não pode
ser promovida a `CLOSED_VERIFIED` enquanto F-02 estiver aberto** —
até lá, fuzz sem propriedade segue aceito/publicável, agora rotulado
honestamente. Promoção exige a Fase 27 fechada, salvo emenda do dono
trazendo a recusa para a 26. (Não adoto puxar a recusa para a 26:
manteria a ordem defendida pelos dois pareceres, com o custo
declarado — janela em que o tier vácuo existe rotulado, sem o nome
PROVED.)

### F. Política de ambiente e skips

Escrita no gate integral de cada fase (item 10–13): Z3 presente onde
a matriz SMT roda; gcc presente onde build/run nativo é exercitado;
Node presente **ou** skip explícito apenas do teste JS do playground
com ID registrado no parecer da fase; toda contagem de skips é
reportada numericamente e "suíte verde com skip" nunca é resumida
como execução de todos os testes. Re-auditoria roda no ambiente
declarado e reporta skips.

### G. Vaguezas menores

- **Fase 28:** lista fechada dos **11** exemplos de domínio (paths
  explícitos no item 12) com **allowlist vazia declarada** (exceção
  futura só por emenda simultânea à lista + justificativa); mapa
  F-08 na **primeira página `README.md`**, subseção "Versions at a
  glance" após os badges e antes do quickstart, com rótulos exatos
  (`Syntax: !AXIOM v0.1`, `Specification: SPEC v0.9` →
  `spec/SPEC_v0.9.md`, `Package: 0.9.0-alpha` (`0.9.0a0`)) e teste de
  que os links relativos da subseção resolvem.
- **Fase 29:** quatro code actions **nomeadas e fechadas**
  (`REPAIR_HOLE` mantido; replace-opcode por distância ≤2; rename de
  campo de Record; insert PINNED_TEST from witness) e **fixtures
  A/B/C com ranges numéricos esperados** (linha 0-based, character
  em UTF-16, end exclusivo por construção de token/cláusula),
  códigos `AX-LSP-SYN-*`/`AX-LSP-STATIC-*`/`AX-LSP-SMT-*`.
- **Nomes de status:** todos os nomes em aceite são **fechados**
  (`VERIFIED_MIXED_TIERS`, `OPEN_VERIFIED_MIXED_TIERS`,
  `APPLIED_FUZZ_BOUNDED`, `APPLIED_RUNTIME_CHECKED`,
  `EQUIV_FUZZ_BOUNDED`, `NO_OUTPUT_PROPERTY`,
  `SYNTHESIZED_STATIC_ONLY`, `ALL_GATES_PASSED`,
  `publish_status`×3) — nenhum "ex.:" no texto emendado; somado à
  regra "nenhuma renomeação pode esconder tier fraco" (item 10).
- **TLS `ResourceWarning`:** mapeado para a **Fase 26** (higiene do
  teste mTLS da suíte F24; aceite sem warning na suíte F24).
- **Gates replicados por extenso** nos itens 10–13 (sem "idem"):
  cada fase tem seu parágrafo de gate integral com ambiente/skips.

## Arquivos deste commit (docs-only)

- `AX-PLAN-001`: campo Status; §8.6 itens 1–2; §9 linhas 26–29;
  §10 itens 10–13 reescritos; §11 nota de renumeração + declaração
  de atraso da docs gerada.
- `AX-GOV-001`: célula do AX-PLAN-001 na tabela de registro (§5) +
  nota de emenda pós-ciclo (26–29 PLANNED, decisões A–G).
- `AX-ADR-002`: Evidência de Validação (linha 10) para 30–32.
- `README.md` / `REMEDIATION_STATUS_v0.9.0-alpha.md`: Fases 26–29
  listadas como PLANNED (proposta desta emenda, aguardando aprovação).
- `docs/project/auditoria-pos-ciclo-2/`: os dois pareceres arquivados
  + este relatório.

Nenhum código de produção tocado; nenhum teste declarado como
rodado além dos probes de reprodução acima (ad-hoc, `/tmp`).
**Fases 26–29 seguem PLANNED; a Fase 26 abre somente após aprovação
do dono desta emenda.**
