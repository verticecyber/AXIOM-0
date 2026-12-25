# F40 — relatório de execução (AX-WORKSPACE)

**Estado ao entregar: `IN_PROGRESS`** — candidato local em `f40/exec` sobre
`6623317eb90eb2280a4633e0dc45a9e018943592`, com o gate **G40-CONTEXTO-LIVE
pendente** por depender de sessão fria real autorizada (ver §6). O executor não
declara `READY_FOR_REAUDIT` enquanto esse gate obrigatório estiver aberto, e
nenhum status de fase é promovido por este relatório.

## 1. Revisão e ambiente

- Worktree: `/home/juan/work/AXIOM-0-f40`, branch `f40/exec`, base
  `6623317eb90eb2280a4633e0dc45a9e018943592` (= `origin/main` confirmado por
  `git ls-remote` e `git fetch`; checkout principal e demais worktrees preservados).
- Autorização expressa do operador para abertura + execução registrada em
  `AX-PHASE40-000_ABERTURA.md`; sem push/PR/merge/publicação (autorizações próprias).
- Ambiente limpo no TMPDIR da fase (fora de `/tmp`): CPython **3.12.12** (uv, cache novo),
  `pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock` rc=0 +
  `pip install --no-deps --no-build-isolation -e .` rc=0, `pip check` limpo;
  Node **v22.24.0** standalone (SHA-256 do tarball conferido contra `SHASUMS256.txt`);
  gcc 15.2.0; Z3 4.13.4 / cryptography 44.0.0 do lock.
- Baseline antes do primeiro diff: suíte F39 **Ran 18 OK**; replay F39 rc=0, 6/6 `match`.
- Sessão executora: agente único, modelo Muse Ember 1.1 Free via OpenCode
  (contagem de tokens da sessão: unavailable — o harness não expõe telemetria ao agente).

## 2. O que foi implementado

- `axiomc/workspace.py` (novo): domínio do workspace — manifestos estritos com
  rejeição de duplicatas/travessia/symlink, linker por escopo sobre o CALL atual,
  publicação fina sobre o registry verificado (prova formal prévia do programa
  linkado), lock transitivo por versão exata, build offline com snapshot imutável,
  grafo/contexto sobre o snapshot, preview transacional
  (bootstrap/replace_body/upgrade_package) e apply/rollback com `writer.lock`,
  fsync e rename atômico do ponteiro único.
- `axiomc/cli.py`: dispatch `axiom pkg workspace --root DIR <op>` (intercepta antes
  do parser legado, que permanece intacto); o dispatch só traduz argumentos.
- `docs/workspace.md`: manual da superfície, schemas, identidades, prova e limites.
- `examples/fubu_phase40/`: projeto de referência (`base@1.0.0:inc5` `x+5`,
  `tarifa@1.0.0:quote`, `venda@1.0.0:checkout`, `lote@1.0.0:row`, todos
  `0 ≤ x ≤ 100`, `CAPS: []`, `Steps<=32`) e fixture de contexto
  (`context100/`: 100 cápsulas geradas deterministamente por
  `scripts/generate_phase40_context100.py`, com manifesto versionado).
- `scripts/check_phase40.sh`: fluxo canônico CLI em temporário (publish×4 → lock →
  build → graph → context → bootstrap preview/apply) + suíte dedicada; rc≠0 se
  qualquer oráculo falhar; não altera arquivos versionados nem abre a fase.
- `tests/adversarial/test_phase40_workspace_suite.py`: 14 testes dos gates.
- Transição de status F40 `PLANNED → IN_PROGRESS` nas superfícies canônicas
  (ledger `scripts/agent_mode.py`, `STATUS_LINE`/`STATUS_COMPACT`, `AGENTS.md`,
  `README.md`, `REMEDIATION_STATUS`, `llms.txt`, study status + `site.js` com
  revisão propagada) e asserts correspondentes nas suítes F26/F31/F36/F37 e nas
  suítes históricas que travam a STATUS_LINE (F27–F30, F32–F35, pós-ciclo).
- Inventário F26 (`_EXPECTED_PROVED_SITES`): 18 sítios novos do workspace/cli
  classificados um a um (leitura/validação de vereditos do verificador real;
  nenhum nascimento de tier neste módulo).

## 3. Gates locais (comando → positivo / contraprova → rc/status)

### G40-RESOLVE

- Positivo: publish×4 na ordem, lock (4 pacotes, 3 arestas), build offline
  `BUILT`, rebuild idêntico ao mesmo snapshot
  (`3423d1900124e992b73c94e00657d106ace440804b707d623add0b08a5690804`, lock
  `15789d4ff4d5a41091c79840a07ca5000d1ab999431a01ca01576d4d785c45a1` no root
  temporário do executor), republicação idempotente (`idempotent: true`).
- Contraprovas: artefato removido com versão mais nova publicada na origem →
  `OFFLINE_MISSING` (rc 1, nunca a versão nova); byte alterado no blob →
  `IDENTITY_MISMATCH`; política divergente → `POLICY_MISMATCH` (rc 3); raízes com
  duas versões → `VERSION_CONFLICT`; import de pacote não publicado e import de
  símbolo não exportado → `UNRESOLVED_IMPORT` com a aresta no diagnóstico;
  bytes válidos diferentes sob o mesmo nome-versão (TEST extra) →
  `IDENTITY_MISMATCH` no vínculo, binding original preservado; ciclo A↔B no
  preflight topológico compartilhado → `DEPENDENCY_CYCLE` com o caminho fechado.
- Evidência: `test_lock_build_graph_canonical`,
  `test_offline_missing_even_with_newer_available`,
  `test_identity_tamper_and_policy_mismatch`,
  `test_version_conflict_unresolved_and_private`,
  `test_cycle_preflight_shared_domain`,
  `test_publish_idempotent_and_name_version_conflict`,
  `test_manifest_strict_rejections` (extra/duplicada/travessia/absoluto/ausente/
  versão/export/alias/symlink).

### G40-COMPOSE

- Positivo: 3 arestas do projeto de referência com recibo `PROVED` formal,
  fronteira do callee e lock vinculados em cada recibo.
- Contraprova: caller temporário com domínio `x ≤ 101` chamando `inc5`
  (PRE `x ≤ 100`) → publish `CALL_PRE_UNPROVED` (rc 1), testemunha `x=101`,
  nenhum binding criado para o caller. O callee não foi enfraquecido.
- Evidência: `test_compose_receipts_and_call_pre_gate`.

### G40-EDIT

- Positivo: bootstrap (preview+apply, geração 1) → proposal `replace_body` de
  `inc5` para `(x+2)+3` → `PREVIEW_ACCEPTED` com cone
  `{quote, checkout, row}`, `reproved` = alvo+cone (4), `reused` = [],
  casos dos dois consumidores verdes → `APPLIED` geração 2 → contexto do novo
  snapshot mostra o corpo novo → rollback ao snapshot inicial: `ROLLED_BACK`
  geração 3, mesmo SHA, ponteiro anterior registrado.
- Contraprovas: cone omitindo `row` → `CONE_MISMATCH` (rc 1, sem plano);
  autorização ausente → `INVALID_REQUEST`; autorização com digest de proposta
  divergente → `POLICY_MISMATCH` (rc 3); plano já consumido (token velho) →
  `REVISION_MISMATCH` (rc 3); falha injetada antes do rename (hook interno de
  teste) → `INFRA_ERROR` (rc 4) com bytes do ponteiro idênticos;
  dois processos CLI com o mesmo plano/token → exatamente um `APPLIED` (rc 0) e
  um `REVISION_MISMATCH` (rc 3), geração final 2.
- Evidência: `test_edit_flow_cone_apply_rollback`,
  `test_edit_negatives_cone_auth_persistence_writers`,
  `test_two_writers_one_wins`.

### G40-UPGRADE

- Positivo: conjunto 1.1.0 publicado localmente (base com PRE ampliada para
  `0 ≤ x ≤ 110`, consumidores 1.1.0), lock+build do candidato,
  preview `contract_change` → `PREVIEW_ACCEPTED` com relatório de
  compatibilidade (`pre_implication` e `post_implication` provadas, ABI
  compatível, migração de dados explicitamente fora de escopo) → `APPLIED`.
- Contraprovas separadas: PRE estreitada para `x ≤ 99` →
  `PRE_NARROWED`, testemunha `x=100`; POST enfraquecida para `OUT >= 5`
  (corpo correto) → `POST_WEAKENED`, testemunha `x=4, OUT=121`;
  efeitos ampliados (`CAPS` não vazio) → `EFFECTS_WIDENED` (e o carregamento
  do pacote também recusa caps fora do piloto); consulta real da reserva com
  `rlimit=1, timeout_ms=1` em harness de teste → `INCONCLUSIVE`/`SMT_UNKNOWN`
  (nunca verde — nenhum modo público de forjar solver foi introduzido);
  preview com cone omitido → `CONE_MISMATCH` com hashes de lock/ponteiro
  inalterados antes/depois.
- Evidência: `test_upgrade_flow_and_boundary_negatives` (fluxo + gate de
  compatibilidade compartilhado usado pelo preview).

### G40-CONTEXTO (local)

- Fixture versionada de exatamente 100 cápsulas (`core/inc5`, diretos
  `quote_a`/`quote_b`, transitivos `checkout_a`/`checkout_b`/`row`, 94
  independentes; arestas nomeadas do prompt), publicada e construída em
  temporário pela suíte; bootstrap aplicado.
- Contexto de `core@1.0.0:inc5`: cone direto `{quote_a, quote_b}`, transitivos
  `{checkout_a, checkout_b, row}` — conjunto exato congelado pelo teste;
  total 100 cápsulas, tokens idênticos em 4 chamadas (1 fria + 3 quentes no
  mesmo processo; latências medidas com `perf_counter`, mediana registrada
  pela suíte sem valor fixado), fonte de contagem no resultado
  (`cl100k_base-estimated` neste ambiente, sem tiktoken no lock).
  Controle negativo do avaliador: conjunto sem `row` ≠ cone retornado (recusa).
- Candidata defeituosa com o corpo `x+4` em `x=7` recusada na prévia (sem plano);
  patch `(x+2)+3` aceito com regressão `7→12` e aplicado.
- Evidência: `test_context100_cone_and_defect_patch`.
  Limite local declarado: cold/warm aqui são primeira/subsequentes chamadas no
  mesmo processo sobre o mesmo snapshot/política — a medição de sessão fria
  real é o gate seguinte.

### G40-CONTEXTO-LIVE — PENDENTE (externo)

Sem autorização/acesso a uma sessão fria real separada, este gate **não** foi
executado e nenhuma métrica live é alegada. Ação mínima externa: o operador
autoriza e disponibiliza a sessão fria (workspace + `docs/workspace.md` +
diagnóstico inicial, sem resposta/conjunto esperado); o executor então congela
baseline e limites `ceil(1,25 × consultas)` / `ceil(1,25 × tokens)` (mín. 1) com
recibo registrado **antes** de liberar a tarefa de aceite. A dispensa da F39 não
se aplica. Com este gate aberto, a fase permanece `IN_PROGRESS`.

## 4. Verificação final (candidato local)

Sequência executada, um job pesado por vez (CPython 3.12.12, Node 22.24.0 no PATH):

| Verificação | Resultado |
|---|---|
| Suíte dedicada F40 | **Ran 14 OK** |
| `scripts/check_phase40.sh` (fluxo CLI + suíte) | rc=0, `ALL GATES PASS` |
| F31 edit algebra | Ran 14 OK |
| F39 local oracle | Ran 18 OK |
| Replay F39 (`f39_replay.py`) | rc=0, 6/6 `match` |
| Registry (Phase 11) | rc=0 |
| Grafo (Phase 15) | rc=0 |
| F26 tier fidelity | Ran 40 OK |
| F36 site truth | Ran 9 OK |
| F37 agent mode | Ran 23 OK |
| `make test` descoberta 1 (`tests/`) | **Ran 542 OK** (466,7s) |
| `make test` descoberta 2 (`tests/adversarial/`) | **Ran 409 OK** (331,5s) |
| Docs builder strict | rc=0; contagens finais no `agent-index.json` commitado (ver §5) |

Mutação dirigida executada sobre `axiomc/workspace.py` (backup restaurado,
SHA-256 idêntico ao final, `7aeee741f0ba9a45090ee2202c8143c5debca1845be1ab8f18c6afcbb8b0f1cb`):

- A — remover a checagem de cone: `test_edit_negatives…` **detecta** (FAILED).
- B — ignorar `CALL_PRE_UNPROVED` no `_prove_linked`: `test_compose…` **detecta** (FAILED).
- C — aceitar PRE estreitada na implicação: `test_upgrade…` **detecta** (FAILED).

As demais classes da matriz têm contraprovas nomeadas na suíte (fechamento
transitivo/cone, identidade/política, POST enfraquecida, controle de revisão,
publicar antes de provar, `UNKNOWN` como verde), mas não foram mutadas ao vivo
nesta rodada além de A/B/C — o peer pode mutá-las sobre este HEAD.

## 5. Docs gerados e entrega local

- Builder strict sobre o candidato **incluindo este relatório**: 248 páginas-fonte,
  608 arquivos gerados; `agent-index.json` com total **293** (archive 194),
  fase 40 `IN_PROGRESS`. Segunda execução sobre o HEAD commitado deve deixar a
  árvore limpa (verificado antes do commit; reauditoria pode repetir).
- Entrega: commits locais em `f40/exec` (código/fixtures/testes; docs e gerados),
  worktree limpo, sem push/PR/merge/publicação. Reprodução mínima:
  `scripts/check_phase40.sh` e as suítes da tabela acima, com o ambiente do §1.

## 6. Limites por gate

- RESOLVE: resolução só por bindings locais já publicados; registry remoto,
  ranges e opcionais fora de escopo por decisão do prompt.
- COMPOSE: piloto puro `Int64`/`CAPS: []`; tipos/efeitos/erros fora do perfil
  são recusados na fronteira, não suportados experimentalmente.
- EDIT/UPGRADE: um escritor, mesmo filesystem; custódia do arquivo de
  autorização é hipótese explícita do operador (sem assinatura nova).
- CONTEXTO: medição local cold/warm em processo; **LIVE pendente** (ação externa acima).
- Fase: `IN_PROGRESS`; `READY_FOR_REAUDIT` exige os gates obrigatórios,
  inclusive o live salvo decisão expressa sobre a F40. Rodadas corretivas
  submetidas a revisão até aqui: **0** (esta é a entrega inicial para revisão).
