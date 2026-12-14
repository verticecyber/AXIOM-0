# Relatório da tarefa — Roadmap de correções Fases 26–29 (pós-ciclo)

> **HEAD de partida:** `cf2609256da22222666cf9dd01589cff2646d31d`
> ("Fix Node test harness stub…", sobre `8382273` pós-correções Luna).
> **Natureza:** somente roadmap/governança — **nenhum código de
> produção alterado** neste commit. Fases novas nascem **PLANNED**;
> nada promovido, nada fechado. A Fase 26 só abre após aprovação do
> dono do roadmap.
> **Fontes (lidas inteiras):**
> `VALIDACAO_ADVERSARIAL_USO_AXIOM0.md` (F-01–F-09, baseline `8382273`)
> e `AXIOM-0_NOVOS_ACHADOS_COLAPSO_DE_TIER.md` (N-01–N-04, baseline
> `cf26092`), arquivados nesta pasta.

## 1. Reprodução no HEAD atual (confiança zero)

Cada achado foi reexecutado em `cf26092` (probes ad-hoc em `/tmp`,
saídas abaixo resumidas) **antes** de planejar a fase dele:

| ID | Reproduz | Evidência executada |
|---|---|---|
| F-01 | **Sim** | MCP `axiom_check` de cápsula `RUNTIME_CHECKED` ⇒ agregado `status=PROVED`; idem `FUZZ_BOUNDED` sem propriedade. Records trazem `tier`/`engine`/`obligations`, mas **sem campo `status` por cápsula**. Controle CLI: `check --json` ⇒ `RUNTIME_CHECKED_ONLY` (CLI honesto) |
| F-02 | **Sim** (c/ PRE ampla) | `verify_program_smt` de fuzz sem POST/INV/regra ⇒ `FUZZ_BOUNDED_5K_OK`, `obligations_checked=5000`, `tests_passed=0`. Com propriedade ⇒ mesmo status, `tests_passed=1`. MCP eleva a `PROVED`; registry publica |
| F-03 | **Sim** (sondagem de adaptador) | Servidor MCP fresco + `verify_program_smt` substituído por `UNKNOWN_TIMEOUT` ⇒ resposta `REJECTED`/`SMT_SPEC_CHECK`. Declarado: sondagem sintética de contrato, **sem** timeout real do solver (como no relatório) |
| F-04 | **Sim** | `git ls-files -s axiom` ⇒ modo `100644`; arquivo `-rw-r--r--` no checkout |
| F-05 | **Sim** | Recibo (`format_axiom_telemetry`, `axiomc/telemetry.py:89` imprime `res.val` cru): Decimal ⇒ `val=1235`; Float64 4.5 ⇒ `val=4616752568008179712` (bits). `steps=` é `steps_executed/fuel_budget` (linha 81) |
| F-06 | **Sim** | LSP: sintaxe ⇒ linha/col corretos (10:4); estático ⇒ linha 0, char 0–80; SMT ⇒ linha do nó, char 0–80 fixo; única code action = scaffold `REPAIR_HOLE` (`lsp_server.py:57–67`) |
| F-07 | **Sim** | `stream_pipeline.ax` usa registradores `%0`–`%14` (15 numéricos) |
| F-08 | **Sim** (inspeção) | Três versões coexistem sem mapa de entrada: superfície `!AXIOM v0.1`, spec v0.9 (`spec/SPEC_v0.9.md`), pacote `0.9.0-alpha` (badge README:10, `pyproject 0.9.0a0`). Confiança média (qualitativo), como no relatório |
| F-09 | **Sim** (ausência) | Busca em `axiomc/*.py` por `semantic_diff`/`shadow`/`def patch` ⇒ 0 hits; só step-check/graph-impact textuais existem |
| N-01 | **Sim** | `axiom_graph_open` de cápsula `RUNTIME_CHECKED` com POST falso (`OUT >= 100`, identidade) ⇒ `OPEN_PROVED`, `verified_nodes=1` |
| N-02 | **Sim** | `verify_equivalence` de dois nós `FUZZ_BOUNDED` ⇒ `status=EQUIV_PROVED`, `engine=FUZZ_BOUNDED_5K` |
| N-03 | **Sim** | `publish` de fuzz-sem-propriedade e de runtime-com-POST-falso ⇒ `PUBLISHED`; meta já carrega `proof_tier` correto — o defeito é o status do ato não qualificar o tier |
| N-04 | **Sim** | LSP `_compute_diagnostics` de cápsula runtime e de fuzz-sem-propriedade (tier verde) ⇒ `[]` (silêncio) |

**Nenhum achado deixou de reproduzir.** Nenhum defeito novo foi
encontrado além dos relatórios (o timeout de fuzz com PRE estreita,
abaixo, é comportamento correto pré-existente, não defeito novo).

## 2. Conflitos e divergências declarados (reprodução vence)

1. **Numeração (principal):** o prompt pressupunha "25 fases" no plano,
   mas o `AX-PLAN-001` §11/§12 já alocava **26/27/28 ao ciclo v0.10**
   (AX-CONTEXT-JOURNAL, AX-EDIT-ALGEBRA, AX-NEGOTIATE, detalhadas) e o
   ADR-002 registrava decisões "Na Fase 26/27/28". Resolução adotada:
   as corretivas ocupam **26–29** conforme a ordem pedida, e o ciclo
   v0.10 (congelado, nunca iniciado) é **renumerado para 30–32** no
   PLAN §11/§12 e nas referências de fase do ADR-002 (conteúdo
   inalterado), com nota de renumeração nos dois documentos e mapa
   26→30, 27→31, 28→32 no GOV. Changelogs históricos (GOV v5.4/v5.7)
   foram preservados como registro — leem-se com esse mapa.
2. **F-02/fuzz:** com PRE estreita (`±1000`) meu primeiro probe deu
   `REJECTED/FUZZ_INSUFFICIENT_SAMPLES` (913 < 1000 amostras válidas) —
   comportamento correto do gate de amostras, não o defeito. Com PRE
   ampla (`±100000`, como na contraprova do relatório) reproduz
   `FUZZ_BOUNDED_5K_OK` sem propriedade. Sem impacto no achado.
3. **F-01 (precisão):** o record MCP já expõe `tier`, mas não `status`
   por cápsula; o defeito é o agregado `PROVED` + ausência do status.
4. **F-03:** timeout real de solver **não** reproduzido (sondagem
   sintética de adaptador, declarada nos dois relatórios).
5. **Pack da manhã superado:** o material de contexto do prompt
   (F21 não iniciada etc.) descreve a manhã de 14/12; o estado real
   no HEAD é pós-F25 + correções pós-ciclo Luna. Nada do desenho da
   F21 foi reutilizado como premissa.

## 3. Fases criadas (todas PLANNED, com gate de re-auditoria)

| Fase | Codinome | IDs | Entrega central |
|---|---|---|---|
| **26** | AX-TIER-FIDELITY | F-01, F-03, N-01, N-02, N-03, N-04 | Status/tier por cápsula em MCP/graph/registry/LSP/equivalência; agregado honesto; `UNKNOWN_TIMEOUT` inconclusivo; publish qualificado; LSP informa tier fraco |
| **27** | AX-FUZZ-PROPERTY | F-02 | Fuzz sem propriedade recusado na fonte (`NO_OUTPUT_PROPERTY`); `properties_checked` ≠ amostras; registry não publica sem propriedade |
| **28** | AX-FIRST-CONTACT | F-04, F-05, F-07, F-08 | `./axiom` executável/quickstart verificado; recibos por tipo com cru separado; exemplos SSA semântico; mapa de versões na entrada |
| **29** | AX-DIAGNOSTICS | F-06 | Spans/códigos/witness/ações LSP localizados por classe |

Detalhe executável por fase (escopo fechado, arquivos prováveis,
aceite por ID, regressões exigidas, fora de escopo): PLAN §9 (linhas
26–29) e §10 itens 10–13; registro de governança no GOV-001.

**Ordem e dependências recomendadas:** sequencial **26 → 27 → 28 → 29**
(como pedida). Dependências reais: a Fase 27 usa o status qualificado
de publicação da 26 no seu aceite de registry; a 26 usa
fuzz-**com**-propriedade nos seus PoCs para não depender da 27; a 29
não depende da 26 para spans (o diagnóstico informativo de tier da 26
e os spans da 29 são complementares no mesmo arquivo). A 28 é
independente (pode intercalar após a 27 sem risco).

## 4. Fora das fases (justificado)

- **F-09 + rumo de linguagem** (patch estruturado AST, diff semântico
  + shadow run, pacote de contexto com orçamento, negociação com
  abstenção): **backlog sem fase**, com casa futura nas renumeradas
  **30** (contexto), **31** (álgebra de edição/diff/sombra) e **32**
  (negociação) do ciclo v0.10 — sem data prometida, sem duplicar o
  `OLHAR_DE_USUARIO_IA_AXIOM0.md` arquivado; abertura exige métricas
  justificadoras (custo total do loop BPE do AX-EVAL-PROTO-001).
- **Runtime sem POST:** fora da Fase 27 por decisão de produto já
  declarada (relatório Luna §4): `RUNTIME_CHECKED_ONLY` é válido
  **desde que** as superfícies parem de chamá-lo de prova (Fase 26).
- **Completion no LSP:** fora da Fase 29 (não pedida nos achados;
  hover atual mantido).
- **Unificação `!AXIOM v1.0`:** é a Fase 30 renumerada, não parte da
  Fase 28 (que só documenta o mapa das versões atuais).
- Nenhum achado ficou sem fase: F-01–F-09 e N-01–N-04 têm cobertura
  acima; F-09 é o único deliberadamente em backlog.

## 5. Arquivos deste commit (docs-only)

- `AX-PLAN-001`: §9 linhas 26–29, §10 itens 10–13 + título, §11/§12
  renumerados para 30–32 com nota e pré-requisito atualizado.
- `AX-GOV-001`: nota de roadmap pós-ciclo (26–29 PLANNED, gates,
  renumeração, backlog) após o fechamento da Fase 25.
- `AX-ADR-002`: referências de fase 26/27/28 → 30/31/32 + nota.
- `docs/project/auditoria-pos-ciclo-2/`: os dois relatórios-fonte
  arquivados + este relatório.

Nenhum arquivo de código de produção tocado; nenhum teste novo
declarado (probes de reprodução foram ad-hoc em `/tmp`, saídas
resumidas na §1). Status final das fases novas: **PLANNED** — a
primeira fase abre somente após aprovação do dono do roadmap.
