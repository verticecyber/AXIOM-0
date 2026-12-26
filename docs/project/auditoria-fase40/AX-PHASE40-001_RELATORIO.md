# F40 — relatório de execução (AX-WORKSPACE)

**Estado ao entregar: `IN_PROGRESS`.** As rodadas R1–R5 estão
registradas abaixo. O candidato R5 está em `f40/exec` com gates locais
registrados. G40-CONTEXTO-LIVE permanece pendente da disponibilidade
de uma sessão fria real autorizada. A promoção exige a evidência do
gate e o parecer independente previstos no plano.

**Encerramento posterior.** A rodada extra autorizada aprovou o Live e a F40 foi fechada em `AX-PHASE40-003_FECHAMENTO.md`. O estado de entrega e as tentativas abaixo são registros históricos.

## 1. Revisão e ambiente

- Worktree: `/home/juan/work/AXIOM-0-f40`, branch `f40/exec`; base da fase
  `6623317eb90eb2280a4633e0dc45a9e018943592` (ancestral confirmada no HEAD auditado
  `a6ad8d32`, árvore limpa ao iniciar a rodada). Autorização de abertura registrada em
  `AX-PHASE40-000_ABERTURA.md`; push/PR/merge/publicação dependem de autorizações próprias.
- Ambiente limpo no TMPDIR da fase (fora de `/tmp`): CPython **3.12.12** (uv, cache novo),
  `pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock` rc=0 +
  `pip install --no-deps --no-build-isolation -e .` rc=0, `pip check` limpo;
  Node **v22.24.0** standalone (SHA-256 do tarball conferido contra `SHASUMS256.txt`);
  gcc 15.2.0; Z3 4.13.4 / cryptography 44.0.0 do lock.
- Baseline pré-diff da fase: suíte F39 **Ran 18 OK**; replay F39 rc=0, 6/6 `match`.
  A rodada R2 reexecutou a mesma baseline sobre `99a4022b` antes das correções
  (F39 18 OK, replay 6/6), preservando esses contratos.
- Sessão executora única: modelo Muse Ember 1.1 Free via OpenCode
  (tokens da sessão: unavailable — o harness não expõe telemetria ao agente).

## 2. Implementação (rodada inicial + correções R1)

- `axiomc/workspace.py`: domínio do workspace — manifestos estritos, linker por
  escopo sobre o CALL atual, publicação fina sobre o registry, lock por versão
  exata, build offline com snapshot imutável, grafo/contexto, prévia transacional
  (bootstrap/replace_body/upgrade) e apply/rollback com lock de escritor.
- `axiomc/smt_verifier.py`: sink de call-sites (contextvar, inativo por padrão)
  registrando cada consulta real à PRE do callee no ponto de chamada.
- `axiomc/cli.py`: dispatch `axiom pkg workspace --root DIR <op>` (parser legado intacto).
- `docs/workspace.md` (manual), `examples/fubu_phase40/` (projeto de referência +
  fixture de contexto de 100 cápsulas gerada deterministicamente +
  `context100/defect_inc5.ax`), `scripts/check_phase40.sh`,
  `scripts/generate_phase40_context100.py`, suíte dedicada
  `tests/adversarial/test_phase40_workspace_suite.py` (20 testes).
- Superfícies de status F40 `IN_PROGRESS` e asserts correspondentes nas suítes
  históricas; inventário F26 ampliado para os sítios novos do workspace/verificador.
- `axiomc/workspace_worker.py` (R2): provas do workspace em worker descartável
  supervisionado por pedido (padrão F39), com validação de schema, contagens e
  configuração efetiva da resposta antes de qualquer uso.

## 3. Correções R1 por bloqueador (contraprova → corrigido)

### BF40-01 · Lock, grafo e armazenamento verificados

- O lock é vinculado ao manifesto canônico do workspace: o passo `lock` grava
  `manifests/<manifest_sha256>.json` no cache e o build relê as raízes **dele**
  (nunca da lista de pacotes do lock), rederivando fechamento, bindings e arestas
  dos manifestos dos artefatos e comparando exatamente com o lock (omissão,
  duplicação, excesso, versão, alias ou export divergente →
  `IDENTITY_MISMATCH` antes de materializar). Relação de manifesto (lock) e
  relação de CALL (recibos/grafo/cone, dos sítios linkados) são distintas e conferidas.
- Layout aprovado: `--root` é a raiz do projeto e o estado vive em
  `.axiom/workspace/`; snapshot carrega `policy_canonical_sha256` e sua leitura
  revalida política (parse + digest canônico), hashes de nó, fronteiras e
  vínculos dos recibos (lock/política/snapshot) antes de expor o objeto.
  Bytes armazenados divergentes no mesmo endereço → `IDENTITY_MISMATCH`;
  staging de materialização é exclusivo por tentativa (nome único por processo).
- Contraprova do parecer (lock com 0 arestas aceito) agora recusa; novos controles:
  aresta removida/duplicada/divergente, pacote duplicado, raízes adulteradas no
  manifesto cacheado, artefato faltante sem fallback, duas materializações
  concorrentes em processos CLI com o mesmo snapshot e árvore limpa.
  Evidência: `test_lock_edges_exact_and_tamper_controls` e suítes de resolve anteriores.

### BF40-02 · Prova real por sítio de CALL

- Instrumentado o ponto real `SMT_NODE_CALL_PRE_CHECK` em `_execute_qfbv_capsule`:
  cada cláusula de PRE submetida ao solver gera um registro (caller/callee,
  registrador, índice no corpo e entre CALLs, argumentos simbólicos com
  parâmetro/tipo/expressão/digest do termo, digest das hipóteses de caminho,
  seq e digest SMT2 da consulta capturada via obligation sink, resultado/motivo,
  testemunha). A configuração F39 é **aplicada** ao solver via esse sink
  (antes era só declarada no recibo).
- Classificação pelo estágio real do delta, não pela mera presença de CALL:
  PRE do callee refutada naquele sítio → `CALL_PRE_UNPROVED` com a aresta do
  sítio e a testemunha da cláusula; POST do próprio caller →
  `POST_UNPROVED` no diagnóstico com a cláusula (`POST[0]`, testemunha do
  delta), status `INVALID_REQUEST`; `UNKNOWN`/prazo → `INCONCLUSIVE`.
  A compatibilidade de upgrade registra as consultas efetivas (sentido,
  resultado, configuração aplicada, testemunha) no relatório do plano.
- Controles: 3 recibos do projeto canônico (cláusulas `unsat`, digests e
  configuração observada conferidos); dois CALLs do mesmo par (regs `%a1`/`%a2`
  distinguíveis); alias declarado sem CALL (presente no lock, ausente nos
  recibos); `x=101` refutando a PRE do callee; caller com POST falsa
  (`OUT == x + 7`, corpo/domínio idênticos) classificado como POST, não como CALL;
  `UNKNOWN` real com rlimit reduzido em harness (consulta da reserva a `rlimit=1`).
  Evidência: `test_call_sites_two_calls_and_unused_alias`,
  `test_post_false_caller_classification`, `test_compose_receipts_and_call_pre_gate`.

### BF40-03 · Escopo, impacto e casos

- Alvo localizado pelo export literal com vínculo nos dois snapshots (inexistente →
  `TARGET_NOT_FOUND` antes de aceitar); `replace_body` compara a fronteira completa
  por diff AST e só deriva como uma operação da álgebra existente.
- Upgrade confere o delta completo entre locks: pacotes fora do cone idênticos,
  raízes do manifesto canônico e arestas normalizadas só mudam por retarget de
  versão; consumidores do cone só mudam a versão do import (fontes/fronteiras
  idênticas) — pacote independente agregado ou corpo de chamador além do retarget
  → `SCOPE_VIOLATION`/`UPGRADE_DELTA_OUT_OF_SCOPE`, com ponteiro/lock intactos.
- Casos: cobertura obrigatória por **consumidor-raiz do cone** com referência e
  regressão (`CASES_INCOMPLETE`); fixture canônica executa `0,7,100` para
  checkout (`8,15,108`) e row (`6,13,106`).
- Reuso real: fora do cone, um nó só é reutilizado com hash revalidado, recibos
  de sítio no formato novo presentes e vínculos rederiváveis; nesses itens o
  solver não é chamado (contadores no retorno do build). `reproved`/
  `reused` vêm das chamadas efetivas ao solver e dos registros carregados,
  não de rótulos pré-declarados. Chave de reuso adulterada (hash do registro
  antigo divergente) força reprova.
  Evidência: `test_scope_target_delta_and_reuse_controls`,
  `test_upgrade_delta_independent_package_and_body_beyond_retarget`,
  `test_edit_flow_cone_apply_rollback`, `test_context100_cone_and_defect_patch`.

### BF40-04 · Histórico, rollback e durabilidade

- Bootstrap é o primeiro apply e exige ausência de ativo; rollback exige ativo
  (`NO_ACTIVE_SNAPSHOT`) e alvo no histórico aceito verificável sob a política
  atual (`TARGET_NOT_ACCEPTED` para snapshot apenas construído;
  `TARGET_ALREADY_ACTIVE` para o corrente). Registros imutáveis por geração são
  gravados e sincronizados antes do rename, sob o lock de escritor, e a cadeia
  aceita é a alcançável pelo ponteiro; roots legados são convertidos sob o lock
  quando a cadeia é contínua e verificável, e geração sem prova devolve
  `HISTORY_INCOMPLETE` com a recuperação documentada (nunca promover em silêncio).
- Sincronização de arquivos/diretórios é tipada (`INFRA_ERROR`): falha antes do
  rename mantém ponteiro/ativo byte-idênticos; falha depois do rename devolve
  `DURABILITY_UNCERTAIN` com `pointer_published: true` após readback — nunca
  sucesso durável sem sync. Rollback legítimo publica nova geração (inclusive
  reativando SHA anterior, donde token antigo volta a recusar).
  Evidência: `test_rollback_requires_accepted_history`,
  subcasos de persistência/depois-do-rename em
  `test_edit_negatives_cone_auth_persistence_writers`, dois escritores em processos.

### BF40-05 · Contexto local utilizável e preparação do Live

- Cenário versionado reproduzível: `context100/defect_inc5.ax` (corpo `x+4` só em
  `x=7`, POST `x+5`) + diagnóstico inicial por comando normal acumulando as duas
  recusas independentes — `axiom oracle check` → `REFUTED`, testemunha `x=7`,
  `OUT=11`; prévia do workspace com esse corpo recusada sem mover o ativo.
  O reparo esperado, os cinco chamadores e o oráculo ficam do lado do avaliador.
- Contexto: exemplo obtido de um caso TEST válido do contrato de um chamador
  direto (qualquer aridade, confirmado por execução); orçamento insuficiente →
  recusa tipada `ERR_CONTEXT_BUDGET_TOO_SMALL` (o exemplo nunca é descartado
  para caber). `tokens_read`/`read_bytes` medem o payload de leitura entregue
  (JSON canônico de context_pack+definição+chamadores+exemplo+cone) com fonte
  rotulada; tokens de sessão real só existem na telemetria do Live.
- Medições locais persistidas (1 baseline separada em subprocesso novo, fora das
  medianas, + 3 cold em subprocessos novos + 3 warm no mesmo processo, mesma
  entrada/política; arquivo `context_measurements.json` da execução do executor:
  tokens **3871** (`cl100k_base-estimated`), medianas cold **1,235s** / warm
  **0,850s** (baseline: 1,221s), 404 obrigações de solver no snapshot, sha256 do arquivo
  `56c19bcbfc18590b10260bc9f4f3ceb967718feb9fc39f3a0df90df21c211587`).
  O mesmo avaliador reprova o controle negativo omitindo `row` dentro do orçamento.
- Handoff do Live em `AX-PHASE40-CONTEXTO_LIVE_HANDOFF.md` (pacote do agente:
  workspace, manual e diagnóstico inicial; checklist/comandos do avaliador
  permanecem deste lado). Sem sessão fria autorizada, limites ficam por calcular
  e o gate permanece pendente (§6).

### Rodada R2 (BF40-R2-01…04, sobre `99a4022b`)

- **BF40-R2-01 — decisão durável única**: registros imutáveis por geração
  (`history/<generation>-<snapshot>.json`, bytes independentes de instante/tentativa)
  são gravados, sincronizados e validados **antes** do rename do ponteiro, sob o
  lock de escritor; o ponteiro é o único commit point e a cadeia aceita é a
  alcançável por ele (registro preparado fora da cadeia não conta). Falha antes do
  rename preserva ponteiro/cadeia byte a byte; falha de sync/readback depois do
  rename devolve `DURABILITY_UNCERTAIN` com readback reportado e, restaurado o I/O,
  o token ativo opera normalmente (rollback e novo apply sem edição manual do
  estado). Roots R1 são convertidos sob o lock quando a cadeia é contínua e
  verificável (histórico contínuo + campos do ponteiro); geração sem prova devolve
  `HISTORY_INCOMPLETE` com a recuperação documentada, sem fabricar aceite.
  Controles: falha ao persistir a geração, antes do rename e de sync após rename,
  dois escritores, leitor concorrente sob o lock e candidato órfão.
- **BF40-R2-02 — evidência completa**: a leitura de snapshot exige correspondência
  exata de símbolos/fronteiras/nós/sítios e recibos (sem omissão/duplicata/extra),
  com vínculos de política (digest canônico), configuração efetiva, snapshot,
  caller/callee, artefato, fronteira, sítio, cláusula e digest rederivados dos
  artefatos; grafo/cone só são servidos após essa conferência. A admissão compara
  os **bytes canônicos completos** no endereço (inclusive corrida de dois builds);
  telemetria de reuso fica fora dos bytes. O mesmo snapshot construído integral ou
  com reuso tem os mesmos bytes. Controles: evidência íntegra (3 sítios),
  incompleta/duplicada recusada por build/graph/context (e preview/rollback via a
  mesma leitura), bytes divergentes na corrida recusados, reconstrução offline idêntica.
- **BF40-R2-03 — worker por pedido**: as provas do workspace rodam no worker
  descartável supervisionado no padrão F39 (envelope/resultados com tetos,
  deadline cumulativo por pedido, rlimits CPU/AS, env sanitizado, cwd/TMPDIR
  temporários), reusando a configuração congelada (`seed 0`, `rlimit 1000000`,
  `timeout 3000` por consulta) sem alterar descriptor/replay da F39. A resposta
  é validada (schema, contagens, configuração por consulta, conjuntos de nós/sítios)
  antes de qualquer uso; término, exaustão ou `UNKNOWN` recusam sem publicar,
  pelo mapa público. Sítio sem registro não vira `PROVED` pelo status do caller:
  PRE ausente e sítio inalcançável são registrados como o verificador os determinou
  (visita sem cláusulas × nenhuma visita), sem contabilizar consulta não ocorrida.
  Controles: prazo externo determinístico com harness privado do worker, `UNKNOWN`
  real por consulta, volume agregado de 100 cápsulas sob o teto por pedido,
  terminação de worker/filhos conferida, recibos conferidos contra os eventos
  registrados (contagem/status/digest) e reuso fora do cone preservado.
- **BF40-R2-04 — amostras e handoff cego**: baseline separada (1 chamada, fora das
  medianas) + 3 cold em subprocessos novos + 3 warm no mesmo processo, mesma
  entrada/política; o teste confere contagens por modo, separação da baseline e
  recalcula as medianas dos valores brutos persistidos. Pasta da sessão fria
  preparada por comando independente (`scripts/prepare_f40_cold_session.py`)
  contendo somente workspace necessário, manual e diagnóstico inicial executado;
  corpus de avaliação, checklist, regressão esperada, relatório e suíte ficam
  fora dela e a árvore preparada é conferida no teste. Cold local é denominado
  subprocesso; “sessão fria” fica reservado ao Live (pendente, §6).

### Rodada R3 (BF40-R3-01…03, sobre `99a4022b`)

- **BF40-R3-01 — retry de geração preparada**: os bytes do registro imutável da
  geração dependem só de `(generation, snapshot_sha256, predecessor)` — a operação
  da tentativa saiu da identidade (um rollback interrompido e um apply posterior
  para a mesma transição convergem para o mesmo registro). O registro é gravado em
  staging exclusivo no mesmo diretório, sincronizado, instalado por rename e
  conferido por readback **antes** de mover o ponteiro; falha nessa escrita não
  deixa registro final parcial. Em falha após o rename, o caminho de sync lê de
  volta o ponteiro e reporta o estado observado (`new`/`previous`/`unavailable`)
  sem afirmar publicação ou durabilidade por inferência; com o I/O restaurado, o
  token ativo opera normalmente. Legados R1/R2 convertem sob o lock quando a cadeia
  é contínua e verificável; sem prova de uma geração, `HISTORY_INCOMPLETE` com a
  recuperação documentada. Controle-espelho executado: bootstrap G1 → edição G2 →
  rollback G3 → falha pré-rename no rollback para G2 → nova prévia/apply da mesma
  edição de G3 para G2 **G4 com o mesmo SHA candidato**, sem edição manual do estado;
  espelhos com falha na escrita do registro, no rename e no readback, dois escritores
  e leitor concorrente sob o lock.
- **BF40-R3-02 — prazo agregado**: um único deadline monotônico por operação
  pública com prova, estabelecido na entrada e propagado pelos estágios
  (compatibilidade → verificação do candidato); cada worker recebe no máximo o
  saldo restante e sem saldo a resposta é `INCONCLUSIVE`/`WORKER_TIMEOUT` antes
  do spawn, sem publicar. Cada resposta é validada contra o digest canônico do
  pedido realmente enviado (sujeito, política, configuração, espécie e inputs).
  Controle determinístico com relógio injetado só no harness: compat consome 7s
  dos 10s e o verify recebe no máximo 3s; com o orçamento consumido, a etapa
  seguinte nem spawna. Positivo real, `UNKNOWN` real, resposta de pedido divergente
  e ausência de publicação ao exceder o prazo foram exercitados; no positivo de
  100 cápsulas o prazo observado do pedido inteiro fica nos logs da suíte.
- **BF40-R3-03 — handoff portátil**: o preparador preserva sob `workspace/` a
  política com os mesmos bytes do lock/snapshot (conferidos por SHA no readback),
  valida rc/JSON/`REFUTED` do diagnóstico antes de concluir e faz readback do
  pacote **movido** (origem de preparação apagada) antes de entregar. O ativo frio
  usa a fonte saudável versionada `inc5_active.ax` (`(x+2)+3`, mesmos PRE/POST/casos);
  o contexto não entrega a implementação esperada do reparo — a fonte defeituosa
  está identificada no pacote de diagnóstico e a saudável no contexto como
  referência de composição. O aceite vincula o diff ao rascunho defeituoso, exige
  regressão real, plano válido e mudança efetiva de geração/snapshot (repetir o
  corpo ativo não satisfaz). A autorização da proposta concreta é entregue pelo
  avaliador fora da pasta/sessão, vinculada a proposta/política/token observado;
  casos e checklist seguem fora do pacote. Controle local ponta a ponta a partir
  do pacote movido exercita diagnóstico ausente/inválido, política divergente,
  exemplo/cone de cinco e a tentativa de repetir o corpo ativo.

### Rodada R4 (BF40-R4-01…04, sobre `f447c514`)

- **BF40-R4-01 — lock imutável em build e apply**: a admissão de
  `locks/<sha>.json` (lock de projeto, candidato de `replace_body` em
  prévia/apply) e de `manifests/<sha>.json` segue o regime dos
  snapshots. Endereço existente com bytes idênticos é idempotente;
  bytes diferentes, inválidos ou truncados recusam rc 1
  `IDENTITY_MISMATCH`/`LOCK_BYTES_DIVERGED` sem sobrescrita, com
  ponteiro, lock ativo e snapshot ativo preservados. A instalação usa
  staging exclusivo no mesmo diretório, sincronizado e ligado por
  hardlink (sem substituir bytes de um escritor concorrente — o link
  falha atomicamente se o endereço foi publicado e o vencedor é
  conferido por readback); o mesmo regime vale para o registro de
  geração. No apply, a cadeia aceita é provada e o lock candidato é
  admitido antes de gravar artefato/snapshot, de modo que a recusa não
  publica nada. Controles executados: prévia válida + candidato
  truncado/divergente no cache → apply recusa e preserva ambos os
  arquivos; bytes idênticos → apply verde; dois escritores em corrida
  (idênticos: ambos ok; divergentes: exatamente um vence, o perdedor
  recusa e os bytes do vencedor ficam); falha injetada antes da
  instalação → erro tipado, sem arquivo final nem staging residual.
- **BF40-R4-02 — histórico ausente/incompleto recusa antes de avançar**:
  antes de apply/rollback preparar nova geração, a cadeia inteira até
  G1 é provada sob o lock do escritor (registros imutáveis legíveis,
  legado completo verificado com ponta idêntica ao ponteiro migrado
  sem mudar o token, ou legado de geração única com ponteiro em G1,
  predecessor nulo e snapshot validado). Restaurado parcialmente
  (ponteiro G3 e snapshots íntegros, sem registros nem `history.json`),
  rollback para G2 e apply autorizado recusam rc 1 `HISTORY_INCOMPLETE`
  conservando G3 byte a byte — o predecessor do ponteiro não substitui
  a cadeia e nenhuma aceitação é fabricada. Legado truncado recusa;
  legado contínuo migra; falha injetada no fsync do diretório de
  registros recusa antes do rename e o retry com I/O restaurado
  conclui a mesma transição.
- **BF40-R4-03 — reparo sem alteração não passa**: `replace_body` com
  AST de BODY/RET igual ao ativo recusa antes do solver e do plano com
  rc 1 `SCOPE_VIOLATION`/`NO_OP_REPAIR`, registrando
  `changed_fields: []` no resultado; nova geração/endereço não contam
  como reparo. Do lado do avaliador (fora do pacote frio), o controle
  vincula o diagnóstico inicial ao digest da fonte defeituosa entregue
  (sujeito/diagnóstico/recibo), reaplica a proposta BODY/RET àquela
  fonte conservando a fronteira (`changed_fields == [target.BODY]`) e
  rejeita diagnóstico de outra fonte. No pacote movido com política
  conferida por SHA: repetir literalmente o corpo ativo é recusado sem
  plano nem avanço; o corpo defeituoso segue refutado na prévia
  (`PROOF_FAILED`, sem plano); a alteração correta aprova e produz
  BODY/RET, snapshot e geração efetivamente novos (conferidos na fonte
  do candidato). A autorização da proposta concreta continua com o
  avaliador, fora da pasta/sessão.
- **BF40-R4-04 — preparação preserva caminhos e o handoff fica cego**:
  o preparador não remove mais nenhum irmão de nome fixo. Ele constrói
  e verifica o pacote em staging exclusivo da invocação no pai do
  destino, faz o readback sobre a cópia movida (origem apagada) e
  publica por rename somente após a verificação; destino não vazio ou
  ocupado durante a preparação recusa explicitamente, e em falha só o
  staging da invocação é limpo. O readback confere inventário exato
  (`workspace/`, `manual/`, `diagnostic/`, `tarefa.md`), 100 cápsulas e
  cone de cinco chamadores, política entregue == lock/snapshot e
  diagnóstico `REFUTED` vinculado à fonte; `policy_sha256` e
  `diagnostic_source_sha256` voltam no resultado para o avaliador.
  Instrução operacional única (aqui e no handoff): a sessão recebe
  somente a pasta preparada — nunca o repositório; suíte, relatório,
  resultados esperados e autorização ficam fora dela. Controles:
  irmão preexistente sob o antigo nome destrutivo byte-idêntico após a
  preparação, destino ocupado preservado, falha de diagnóstico sem
  pacote entregue, sucesso independente e reparo positivo após mover
  o pacote.

### Rodada R5 (BF40-R5-01 e BF40-R5-02, sobre `c72766da`)

- **Integridade antes da ativação.** Um artefato local de edição é
  admitido com todos os componentes esperados, staging e readback. Se
  o retry encontra fonte ou binário ausente ou divergente, recusa e
  preserva a geração ativa. Antes de preparar o registro de geração,
  o apply valida o snapshot pelos bytes persistidos usados por
  graph/context. Os testes fizeram graph/context de outro processo
  sobre o candidato completo e verificaram a preservação dos bytes
  do ativo diante das recusas.
- **Durabilidade de diretórios e retry.** Arquivos com caminhos
  aninhados têm seus pais sincronizados do mais profundo à raiz do
  artefato, na instalação e na reutilização. O teste com
  `lib/core/inc5.ax` injetou falha no sync do diretório interno,
  confirmou ausência de artefato final e ponteiro intacto, e registrou
  a ordem de sync antes do rename na publicação e no retry. Locks,
  snapshots e registros de geração já visíveis também confirmam o
  sync. O teste de histórico injetou falha duas vezes antes de
  confirmar sync de histórico → rename → sync do ponteiro.

**Evidência local R5 sobre `dc2200efb1fc992c49f4fa929a41a8bd4dac8aa0`.** CPython 3.12.12,
Z3 4.13.4, Node 22.20.0, gcc 15. `make test` registrou **563 +
430 OK**. `scripts/check_phase40.sh` registrou **35 OK**
e fluxo canônico verde. Na primeira descoberta passaram Registry/F11
(8), Grafo/F15 (8), F26 (40), F31
(14), F36 (9), F37 (23) e F39 (18).
Replay F39 **6/6**, SHA-256 `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`. Os logs, medições locais e
a matriz de mutações estão no diretório local de evidências `/home/juan/work/AXIOM-0-f40-r5-execution`.

A matriz anterior e os três controles novos detectaram **23/23** em
checkout descartável. Cada mutação teve rc 1 e restauração conferida
por SHA-256. M21 cobre reuso de artefato incompleto, M22 cobre o retry
sem sync de histórico e M23 cobre a ausência de sync nos pais aninhados.

| Mutação | Detector | rc | SHA-256 do log (prefixo) |
|---|---|---:|---|
| M01 | `test_transitive_lock_roundtrip` | 1 | `1a901548d813` |
| M02 | `test_identity_tamper_and_policy_mismatch` | 1 | `5854b6b3dca7` |
| M03 | `test_compose_receipts_and_call_pre_gate` | 1 | `81c6f95a3fc5` |
| M04 | `test_upgrade_flow_and_boundary_negatives` | 1 | `fdd1abfc1755` |
| M05 | `test_upgrade_flow_and_boundary_negatives` | 1 | `b832523037a6` |
| M06 | `test_edit_flow_cone_apply_rollback` | 1 | `7ca320dcd8f2` |
| M07 | `test_edit_flow_cone_apply_rollback` | 1 | `b2c0eee387d8` |
| M08 | `test_edit_negatives_cone_auth_persistence_writers` | 1 | `b6b0ce7355a6` |
| M09 | `test_upgrade_flow_and_boundary_negatives` | 1 | `8f30157fb567` |
| M10 | `test_snapshot_evidence_completeness` | 1 | `7f92a9f27a8c` |
| M11 | `test_rollback_requires_accepted_history` | 1 | `b6642af8cc72` |
| M12 | `test_worker_external_deadline` | 1 | `9ee29de70772` |
| M13 | `test_context100_cone_and_defect_patch` | 1 | `26d6cbad85e8` |
| M14 | `test_rollback_retry_after_interrupted_rollback` | 1 | `396c65383db0` |
| M15 | `test_aggregate_deadline_slices` | 1 | `f5f5951f6f2d` |
| M16 | `test_context100_cone_and_defect_patch` | 1 | `403603ae7868` |
| M17 | `test_lock_immutable_admission` | 1 | `b802fba9323c` |
| M18 | `test_history_missing_refuses_advance` | 1 | `d51869dbda0c` |
| M19 | `test_noop_repair_refused_in_flow` | 1 | `54c2b7061669` |
| M20 | `test_context100_cone_and_defect_patch` | 1 | `5ed60fb557af` |
| M21 | `test_candidate_artifact_retry_checks_persisted_components` | 1 | `e5d37378244a` |
| M22 | `test_history_record_fsync_retry` | 1 | `0b6cf5c4ea48` |
| M23 | `test_candidate_artifact_fsyncs_nested_sources_on_install_and_retry` | 1 | `ea252a6bbe38` |

Hashes de restauração de `workspace.py` (`d6d960af84c3`),
`smt_verifier.py` (`de2f11718158`), suíte
(`24973f337bea`) e
preparador (`8453718b3586`).
O operador autorizou a sessão fria real. O preflight da CLI Codex
autenticada foi recusado por limite de uso, antes de receber o pacote
da F40. A baseline e os tokens reais ficaram `unavailable` e nenhum
limite foi congelado. O recibo está em `live/blocker.json` e o trace
em `live/preflight.jsonl`. G40-CONTEXTO-LIVE permanece pendente e a fase
continua `IN_PROGRESS`.

## 4. Gates G40-RESOLVE/COMPOSE/EDIT/UPGRADE (resumo executável)

- **RESOLVE**: publish×4 → lock (4 pacotes/3 arestas de manifesto) → build offline
  idêntico (snapshot `3423d190…`, lock `15789d4f…` no root temporário do executor);
  negativos de identidade/política/versão/import/ciclo acima.
- **COMPOSE**: 3 sítios de CALL do projeto canônico provados por cláusula com
  recibos por sítio; contracaso `x=101` e POST-falsa classificados corretamente.
- **EDIT**: bootstrap→replace_body `(x+2)+3`→apply→rollback com gerações 1→2→3;
  negativas de cone/autorização/revisão/persistência/corrida acima.
- **UPGRADE**: `base@1.1.0` (PRE `0..110`) aceito com implicações provadas e
  relatório separado contrato/observado/ABI; negativos de PRE estreitada,
  POST enfraquecida, efeitos, ABI/orçamento (unidade) e `UNKNOWN` real,
  todos com hashes de ativo/lock inalterados nas recusas de prévia.

## 5. Verificação histórica no candidato R4

Sequência executada sobre este HEAD (um job pesado por vez; reexecutar após o
builder final):

| Verificação | Resultado |
|---|---|
| `scripts/check_phase40.sh` | rc=0 (fluxo CLI canônico + suíte) |
| Suíte dedicada F40 | **Ran 32 OK** na R4 (26 na R3, 22 na R2, 20 na R1) |
| F31 edit algebra | Ran 14 OK |
| F39 local oracle + replay | Ran 18 OK; replay 6/6 `match` |
| Registry (Phase 11) / Grafo (Phase 15) | rc=0 (8 testes cada por contagem estática) |
| F26 tier fidelity | Ran 40 OK |
| F36 site truth / F37 agent mode | Ran 9 OK / Ran 23 OK |
| `make test` descoberta 1 (`tests/`) | **Ran 560 OK** na R4 (554 na R3, 550 na R2, 548 na R1, 542 na rodada inicial) |
| `make test` descoberta 2 (`tests/adversarial/`) | **Ran 427 OK** na R4 (421 na R3, 417 na R2, 415 na R1, 409 na rodada inicial) |
| Builder strict (2× sobre o HEAD) | rc=0 nas duas; segunda com árvore limpa; 249 páginas/610 arquivos, agent-index total 294 |

Mutação dirigida (9 mutantes do prompt original + 4 controles R2 + 3 controles
R3 + 4 controles R4 sobre o código/suíte finais, restauração conferida por
SHA-256 de `axiomc/workspace.py` `60ad2c089a53…`, da suíte `522e8f4e0946…` e
do preparador `8453718b3586…`):
M1 fechamento transitivo, M2 identidade/política, M3 PRE de CALL,
M4 PRE estreitada, M5 POST enfraquecida, M6 chamador omitido,
M7 revisão, M8 publicar antes da prova, M9 `UNKNOWN` como sucesso,
M10 ausência da lista completa de recibos, M11 histórico commitado depois
do ponteiro (sem preparar a geração), M12 limite externo ausente,
M13 baseline contada como cold, M14 registro com operação nos bytes,
M15 prazo reiniciado por worker, M16 política ausente do pacote,
M17 sobrescrever lock imutável, M18 avançar com histórico incompleto,
M19 aceitar reparo sem alteração, M20 excluir irmão preexistente no
preparador —
**todos os 20 detectados** pelos testes nomeados na suíte F40 (logs em
TMPDIR do executor). `git diff --check` limpo no código (EOFs corrigidos;
o whitespace em HTML gerado é saída literal do builder).

## 6. Limites registrados à entrega

- **G40-CONTEXTO-LIVE pendente.** O operador autorizou a sessão fria.
  A CLI autenticada recusou o preflight por limite de uso. Assim que
  houver sessão real disponível, o avaliador mede a baseline com o
  pacote do handoff e congela `ceil(1,25 × baseline)` (mín. 1) com
  recibo antes da sessão de aceite. A decisão da F39 não se aplica.
- Com esse gate aberto a fase permanece `IN_PROGRESS`; `READY_FOR_REAUDIT` exige
  todos os gates obrigatórios ou decisão expressa de Juan sobre o Live da F40.
- Push, PR, aceite, merge e publicação (inclusive o manifesto live, que serve
  `main`) dependem de autorizações próprias; nenhum foi executado nesta rodada.
- Lock integral py312 aplicado no ambiente do executor (3.12.12); suíte completa
  executada nas duas descobertas acima. Tokens da sessão executora: unavailable
  (harness sem telemetria) — registrado, nunca zero.
