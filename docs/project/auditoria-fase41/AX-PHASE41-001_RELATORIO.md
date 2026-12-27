# AX-PHASE41-001 — Relatório de execução (AX-HOST-ABI)

**Estado ao entregar: candidato local `READY_FOR_REAUDIT`.** A fase permanece
`IN_PROGRESS` no ledger; o parecer independente e o aceite/merge do operador
vêm depois. Este relatório não declara `CLOSED_VERIFIED`.

## Linhagem e ambiente

- Worktree `/home/juan/work/AXIOM-0-f41`, branch `f41/exec`, sobre o commit de
  abertura `5c59dea79fbca5ea71c2dfecc7e261abef10a75b` (filho direto da base
  promovida `ca22d0b960b4039ecadfe52a366ac4f52036497f`, árvore
  `9b2541a788563f0bf81e926671ba21d94699a1cc`). Registro de abertura conferido
  por SHA-256 (`21c26ec2…`). Base F39 `6623317e…` ancestral confirmada.
- Ambiente: Linux x86_64 (WSL2), CPython 3.12.12, SQLite 3.50.4, gcc 15.2.0,
  Node v22.24.0, Z3 4.13.4; `pip check` limpo. Um job pesado por vez; logs em
  `/home/juan/axiom-f41-tmp` (fora da árvore).

## Entrega

- `axiomc/host_abi.py` — supervisor: política de host, identidade F40,
  confinamento, regras pinadas, ledger SQLite (WAL/FULL), envelope NDJSON
  estrito, workers/fila/deadline/cancelamento, máquina de estados, recibos
  `axiom.host.receipt.v1`, `serve` e migração v0→v1.
- `axiomc/host_abi_peer.py` — peer de referência em subprocesso real por
  `socketpair(AF_UNIX, SOCK_STREAM)`, um por worker, `RLIMIT_AS` de
  256 MiB, modos `reconcilable`/`opaque`, knobs de harness só por ambiente.
- `axiomc/host_abi_ndjson.py` — framing compartilhado (teto de 16.384
  bytes com LF nas duas fronteiras, parse estrito sem chaves duplicadas).
- `axiomc/cli.py` — despacho `axiom host serve|migrate` espelhando
  `_workspace_cli`.
- `examples/fubu_phase41/` — políticas de exemplo, fixture `ledger_v0.sql`
  e manifesto de casos.
- `tests/adversarial/test_phase41_host_abi_suite.py` (18 testes),
  `scripts/check_phase41.sh`, manual `docs/host-abi.md` (estagiado como
  `agentes/host-abi.md` no builder).

## Gates (comando, rc, esperado, observado)

Gate canônico: `bash scripts/check_phase41.sh` rc 0 — log
`bfcc11053ffd5a32dcfeeb9bb2fe2e009353730e42deb7092ae0b8d52cd1f26a`
(materialização F40 pela CLI, prova das duas cápsulas, fluxo `k-7`,
readbacks independentes de ledger/peer, migração do fixture e suíte 18 OK).

| Gate | Caso | Esperado | Observado |
|---|---|---|---|
| G41-ABI positivo | `submit k-7=7` (limit 10) + `axiom check` das regras | `OK/COMPLETED`, seq 1, spent 7; recibo completo vinculado (token/snapshot/lock/políticas/regra/autoridade/limites); ambas `PROVED/SMT_PROVED` | confere; reenvio idempotente sem segunda emissão; `k-8=8` → `BUDGET_EXCEEDED` (cápsula), `k-3=3` → seq 2, spent 10 |
| G41-ABI negativos | capability vazia; chave JSON duplicada; schema desconhecido; campo extra; `true` em amount; op inválido; amount 0/1000001; chave inválida; frame 16385; frame 16384 com padding; política F40 divergente; ACK com fingerprint trocado | recusa tipada no estágio certo, sem efeito pré-emissão; ACK inválido pós-emissão conserva reserva e `UNCERTAIN` | todos observados; após cada recusa de mensagem o servidor segue operando; ACK corrompido → `PENDING/PEER_PROTOCOL_ERROR`, efeito persistido no peer, reserva retida |
| G41-LEDGER | 2 supervisores reais (1 worker cada), mesma raiz/política/chave `k-7`=7, barreiras explícitas (checkpoint pré-eleição nos dois + ACK retido no peer) | antes da confirmação `spent=0,reserved=7`, 1 intenção, seq 1; no fim `spent=7,reserved=0`, **um** EMIT, um efeito de 7; reenvio pós-restart preserva estado e `effect_id` | confere; `k-4` durante a reserva → `BUDGET_EXCEEDED` sem sequência/efeito; `k-7` com 8 → `KEY_CONFLICT` |
| G41-LEDGER recusa | peer de recusa explícita (fixture nova) | `FAILED_KNOWN`, liberação única, zero efeito | `spent=0,reserved=0`, intenção `RELEASED`, peer sem efeitos; `status` posterior não libera de novo |
| G41-RECOVERY A | corte após COMMIT `PREPARED` (SIGKILL do supervisor no checkpoint) | `resume` emite uma vez; `COMPLETED`, spent 7, 1 efeito | confere (0 EMIT no corte; 1 EMIT após retomada) |
| G41-RECOVERY B reconcilable | peer persiste e retém ACK; supervisor morto | `LOOKUP FOUND` vinculado finaliza; sem segundo EMIT | confere: EMIT=1, LOOKUP=1, 1 efeito, `COMPLETED` |
| G41-RECOVERY B opaque | idem, modo opaque | 2 retomadas `PENDING/UNCERTAIN`, `spent=0,reserved=7`, 1 EMIT original, 1 efeito local, **zero LOOKUP/reenvio** | confere nas duas retomadas e no `status` |
| G41-RECOVERY C | corte após persistir confirmação, antes de finalizar | `resume` finaliza da confirmação; zero nova emissão/consulta | confere: EMIT=1, LOOKUP=0 |
| G41-RECOVERY D | corte após COMMIT `ISSUED`, antes do write | pendência conservadora; nenhum caminho emite a partir de `ISSUED` | confere: EMIT=0 para sempre; LOOKUP conservador por retomada, reserva retida |
| G41-BOUNDS fila | 2 slots travados no peer, 4 em espera, 5ª espera | `QUEUE_FULL` sem gravar pedido/sequência/efeito; drena ao soltar | confere: ledger só com os 2 ativos durante a espera; 6 drenados `OK` |
| G41-BOUNDS prazo | peer sem resposta (drop) | deadline real de 5 s → `PENDING/DEADLINE_EXCEEDED` + `UNCERTAIN` | confere (4–10 s observados no harness); relógio de replay parado (tick 0) não impede o prazo de parede |
| G41-BOUNDS cancelamento | SIGTERM com peer retido em barreira | cleanup ≤3.000 ms com reap/EOF por PID | confere: supervisor rc 0, pids do peer desaparecidos dentro do orçamento; reserva **não** liberada |
| G41-BOUNDS memória | alocação de 257 MiB no peer | falha sob `RLIMIT_AS`, sem efeito | `REJECTED` pré-persistência do peer; `/proc/<pid>/limits` = 268435456 e log de prontidão do peer confere |
| G41-MIGRATE | fixture v0 do prompt via `axiom host migrate`; reabrir; corromper; versão desconhecida; interrupção pré-commit | prévio (10,7,2) preservado; próxima sequência 3; novo pedido 1 → `spent=8,reserved=2`; repetir migrate idempotente; recusas deixam v0 íntegro legível | confere em todos os casos; `serve` sobre v0 → `MIGRATION_REQUIRED` |

Matriz de interrupção (processos reais mortos por SIGKILL no checkpoint,
retomada em supervisor novo, readback do peer por conexão nova em processo
separado): A/B/C/D conferem conforme a tabela acima, com contagens de
EMIT/LOOKUP/efeitos e saldos observados no ledger e no peer separadamente.

## Mutação dirigida (10/10)

Driver em `/home/juan/axiom-f41-tmp/mutation_driver41.py`; log do driver
SHA-256 `06e4b5aaa3a7c32b25d76534bf3e142adaaed5335d08911c0288f1ac1adf9dc5`.
Controle sem mutação executado antes (rc 0). Restauração conferida por
SHA-256 de `axiomc/host_abi.py`
`70c99335a34e7a56866b7e774e41ddffba3b5b8b1d4268c4f57482d2795e6feb` e de
`axiomc/host_abi_peer.py`
`97b1b22992f866e401ab848b348c441fb90c96856977fcc25b0008da35751fd9`.

| Mutante | Detector | Observado |
|---|---|---|
| omitir checagem de capability | G41-ABI lista vazia | detectado (rc 1 no teste) |
| ignorar vínculo do retorno do peer | ACK com fingerprint trocado | detectado |
| contornar recusa da cápsula (7+4) | G41-ABI/G41-LEDGER `BUDGET_EXCEEDED` | detectado |
| remover eleição condicional `PREPARED→ISSUED` | G41-LEDGER dois supervisores, 1 EMIT | detectado (barreira pré-eleição nos dois processos) |
| emitir antes da intenção durável | G41-RECOVERY B: estado `ISSUED` no readback do momento da emissão | detectado |
| reenviar após perda opaque | G41-RECOVERY B opaque: zero reenvio/LOOKUP | detectado |
| liberar reserva em incerteza | G41-RECOVERY B opaque: `reserved=7` | detectado |
| permitir 5ª espera em fila | G41-BOUNDS `QUEUE_FULL` | detectado |
| omitir liberação do peer no cancelamento | G41-BOUNDS reap/EOF/prazo por PID | detectado |
| migrar sem validar totais legados | G41-MIGRATE `reserved_amount=3` | detectado |

## Regressões e descobertas

- `bash scripts/check_phase40.sh` rc 0 (**35 testes**) — log
  `e663cc534220bd66c9aa55ef5771c9f640be42b393674307eeb1e4bfeb33a33a`.
- F31 (14), F36 (9), F37 (23, com Node no PATH), F39 (18), Phase10 (8),
  Phase11 e Phase15: rc 0 cada.
- Replay F39 6/6 `match`, SHA-256
  `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`
  (idêntico ao da abertura/reauditoria F40).
- Registry/grafo: exercitados pelo fluxo CLI canônico do
  `check_phase40.sh` e pelo materializador F40 da suíte F41.
- `make test` descoberta 1 (`tests/`): **Ran 581 OK** (referência F40
  promovida 563 + 18 novos da suíte F41) — log
  `1742d308d380f3ed3acfc9eadb2e5be379732d133a16275f420014ede5f672fc`.
- `make test` descoberta 2 (`tests/adversarial/`): **Ran 448 OK**
  (430 + 18) — log
  `7433ccab8de84f932b4f57cb8a5b8fb1d3b27aa14338272af524154cf91b33fc`.
  Sem skips de gate obrigatório; divergência de Node no PATH desta sessão
  (binário provisionado reutilizado) é registrada como ambiente, não como
  resultado de teste.

## Projeções afetadas (históricos)

- **F26 sweep**: 37 entradas novas auditadas no inventário exato
  (`host_abi.py`, `host_abi_peer.py`, `cli.py:_host_cli`): vocabulário de
  protocolo do peer (`REJECTED`), knobs de harness por ambiente e
  construções de spawn/parser — nenhum status de tier/verdict é construído
  fora de `tiers.py`.
- **F36 search index**: o teto era 2.800.000 sobre uma baseline de abertura
  de 2.797.249 bytes (folga de 2.751). Manual + relatório navegáveis
  obrigatórios não cabem nessa folga; o manual foi condensado e o teto foi
  recalibrado para 2.900.000 como projeção afetada, com o tamanho final
  conferido no build commitado. O guarda continua vinculante.

## Rodada R1 (reauditoria adversarial)

O parecer R1 recusou o candidato inicial (`FAIL`, oito bloqueadores
confirmados com CLI real, processos e SQLite descartável). As correções
abaixo foram aplicadas sobre `a6557db4` preservando os dois commits como
histórico; cada vermelho foi reproduzido em fixture descartável e virou
controle verde na suíte (18 → **24 testes**).

- **BF41-R1-01** — `_finalize` condicional ao estado persistido na
  transação: terminais (`COMPLETED`/`FAILED_KNOWN`) devolvem a projeção
  sem tocar saldo/intenção/confirmação; subtração além da reserva recusa
  com estado preservado. Controle: dois supervisores, o primeiro pausado
  após a confirmação `REJECTED` persistida, o segundo resume
  (`reserved` 7→0 uma vez); ao retomar, o primeiro devolve
  `FAILED_KNOWN` com `reserved=0` (nunca −7), uma confirmação, uma
  intenção `RELEASED`, zero efeito e pedido seguinte aceito.
- **BF41-R1-02** — deadline monotônico propagado ao transporte:
  conferido na saída da fila, nas transições pré-efeito e imediatamente
  antes de cada escrita; start/respawn de peer preguiçoso sob o deadline
  do job. Corte D vencido (release aos 5,25 s): pendência conservadora
  tipada com zero EMIT/efeito após o encerramento; expiração em fila
  termina sem linha, sequência ou intenção.
- **BF41-R1-03** — entrega a stdout por thread escritora dedicada com
  escrita não-bloqueante; cancelamento abandona a fila com orçamento
  global único de 3.000 ms (joins compartilham o restante; reap dos
  peers dentro da janela). Controle: pipe de 4.096 bytes saturado,
  consumidor conectado sem ler, SIGTERM → supervisor rc 0 e peers
  colhidos dentro do prazo; frames drenados íntegros após a saída.
  Consumidor lendo continua coberto por toda a suíte.
- **BF41-R1-04** — `submit` de chave já vinculada com mesmo payload é
  somente leitura (sem transição, consulta ou emissão); só `resume`
  conduz. Legado `PREPARED` migrado fica `PENDING/PREPARED` com saldo e
  sequência intactos e zero EMIT/LOOKUP; `UNCERTAIN` idem.
- **BF41-R1-05** — chave/ID com `fullmatch` (LF não valida); inteiro
  gigante vira `BAD_REQUEST` tipado e o frame seguinte é atendido (teto
  de dígitos da runtime preservado); ACK do peer com tipos estritos
  antes de comparar (`bool`/`float` em amount recusam → `UNCERTAIN`
  com reserva); stdin de arquivo regular drena no EOF dentro dos
  deadlines; exceção de worker vira resposta tipada e o encerramento
  está sob `finally`.
- **BF41-R1-06** — peer opaque sem deduplicação: cada EMIT deliberado
  grava efeito material independente com identidade própria (schema do
  peer v2, com migração v1→v2); `LOOKUP` segue `UNSUPPORTED`.
  Controle direto por socketpair: 2 EMITs idênticos → 2 efeitos em
  opaque, 1 em reconcilable. Corte B opaque inalterado (1 EMIT
  original, 1 efeito, zero LOOKUP/reenvio, reserva retida).
- **BF41-R1-07** — o builder compacta `search_index.json` na emissão
  (mesmo objeto JSON, verificado por releitura); o teto histórico de
  2.800.000 bytes foi **restaurado** no F36 e o índice final ficou
  abaixo dele com manual e relatório navegáveis.
- **BF41-R1-08** — driver v2: preflight de compilação do mutante,
  baseline verde obrigatório, classificação por asserção semântica
  observada (SyntaxError/startup/`TypeError` de harness não contam),
  diff e log por caso. Detector M3 tornado seguro (status antes de
  `error`); M5 com readback da intenção (`ISSUED`) no momento da
  emissão. Matriz final **14/14 semanticamente detectados** (10
  originais corrigidos + 4 da rodada: segunda liberação de rejeição,
  checagem final de prazo no envio, escrita bloqueante no
  cancelamento, submit duplicado dirigindo). Log do driver
  `b7a81ae5821b808743166c451831ef53d1cf7eade9fc71bb0658ef07e9de42ae`;
  restauração por SHA-256 de `axiomc/host_abi.py`
  `7297f18520cb5ab017acca10e554640211243432cf62c4c14478b3f87fdf7b7e`
  e de `axiomc/host_abi_peer.py`
  `78ef19ddc4d746999d06ca55889af34aeda5cd31dc1cbafeb37fd3e922737250`.

Evidência R1: `bash scripts/check_phase41.sh` rc 0 (24 testes; log
`c99a84b43085b22795bc05025d0b27fe22b4fc30cc3ed8dd2bf32827298bf6e9`);
`check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40, F31 14,
F36 9, F37 23, F39 18, Phase10 8, Phase11/15 rc 0; `make test`
**587 + 454 OK** (= 563+24 e 430+24 sobre a referência promovida;
logs `e8e8fbbf…` e `33b4e7c2…`). O inventário F26 ganhou +2 entradas
dos knobs de ACK tipado na R1 (39 sítios F41 no total).

## Rodada R2 (segunda reauditoria)

O parecer R2 recusou o candidato R1 (`FAIL`, três bloqueadores com
processos reais e SQLite compartilhado). Correções sobre `5c0f7f1f`,
preservando as oito correções R1; suíte dedicada 24 → **27 testes**.

- **BF41-R2-01** — o deadline absoluto agora atravessa a recepção do
  frame: `FrameReader.next_frame` recebe deadline/cancelamento e os
  confere antes de cada leitura e antes de consumir o frame completo;
  fragmentos intermediários nunca renovam o prazo. ACK fragmentado em
  peças de 5 bytes com o LF após o deadline →
  `PENDING/DEADLINE_EXCEEDED`, pedido `UNCERTAIN` com reserva retida,
  nenhuma confirmação gravada, sessão descartada; `resume` reconcilia
  por `LOOKUP FOUND` sem novo EMIT. Fragmentação dentro do prazo
  continua `COMPLETED`; corte D vencido segue com zero emissão.
- **BF41-R2-02** — deduplicação reconcilable decidida dentro da mesma
  transação de escrita que grava o efeito: dois peers concorrentes no
  mesmo SQLite devolvem o mesmo `effect_id` com um único efeito e duas
  emissões registradas; conteúdo divergente na mesma chave recebe
  `REJECTED` sem efeito adicional. Opaque mantém duas materializações
  independentes e `LOOKUP=UNSUPPORTED`.
- **BF41-R2-03** — a decisão de schema do peer (criação v0 e migração
  v1→v2) é tomada dentro da transação de escrita, com releitura da
  versão após adquiri-la; aberturas concorrentes convergem (rc 0 nos
  dois processos, `user_version=2`, ID legado preservado, `LOOKUP
  FOUND` em cada processo). Interrupção pré-commit deixa o estado
  anterior recuperável por conexão nova. O ledger do supervisor e sua
  migração explícita permanecem sob os controles R1.

Evidência R2: `bash scripts/check_phase41.sh` rc 0 (27 testes; log
`c29af71b4eb7b3f31b9b0fa4e37e79d6a1a8cb75239b45f968223461c5cc9151`);
`check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40 (inventário
+4 sítios R2 e −1 obsoleto do `emit` reescrito), F31 14, F36 9 (teto
histórico de 2.800.000 mantido, índice compactado pelo builder),
F37 23, F39 18, Phase10 8, Phase11/15 rc 0; `make test` **590 + 457
OK** (= 563+27 e 430+27; logs `64878a31…` e `a9492692…`). Matriz de
mutação v3: **17/17 semanticamente detectados** (14 anteriores + 3 da
R2: leitura que renova timeout por fragmento, consulta de dedupe
pré-transação e decisão de migração por versão lida fora da
transação), com preflight de compilação, baseline verde, diff/log
por caso e restauração por SHA-256 (`host_abi.py 8270e9ab…`,
`host_abi_peer.py 49f8ab27…`; log do driver `9f5056fa…`).

## Rodada R3 (terceira reauditoria)

O parecer R3 recusou o candidato R2 (`FAIL`, dois bloqueadores). Correções
sobre `609f8f4a`, preservando o histórico:

- **BF41-R3-01** — o deadline monotônico agora atravessa as transições
  duráveis: cada `BEGIN IMMEDIATE` do pedido tem a espera limitada ao
  saldo restante (recalculado por transição, não no `_process`) e é
  reconferido após adquirir o lock, antes de gravar. Com o saldo
  esgotado, nenhuma escrita nova é solicitada; a marcação de incerteza
  de um resultado já decidido ainda pode ser registrada com o lock
  livre. Controle: ACK recebido aos ~4,0 s com o lock do ledger segurado
  por conexão externa até 6,2 s → resposta `PENDING/DEADLINE_EXCEEDED`
  ainda com o escritor bloqueado, `ISSUED` preservado, `spent=0`,
  `reserved=7`, zero confirmações e um efeito no peer, inclusive após
  soltar o lock; `resume` conclui uma vez por `LOOKUP FOUND` mantendo
  um só EMIT. Liberação do escritor dentro do prazo conclui normalmente.
- **BF41-R3-02** — a abertura v2 do peer valida o layout persistido de
  fato usado (tabelas, colunas exatas, chaves primárias e unicidade de
  `effect_id`) dentro da transação de decisão, antes de emitir `R`:
  coluna renomeada e ausência de unicidade recusam com diagnóstico de
  schema, rc 2 e dados/versão preservados (SHA do banco inalterado).
  Criação v0, migração v1→v2, reabertura válida e concorrência seguem
  verdes.

Evidência R3: `bash scripts/check_phase41.sh` rc 0 (29 testes; log
`891096f2f82c7ecc52be085d96b0c952b2abca999a14308478d2b08a5942d471`);
`check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40, F31 14,
F36 9 (índice compactado sob o teto histórico), F37 23, F39 18,
Phase10 8, Phase11/15 rc 0; `make test` **592 + 459 OK** (logs
`cb723bfe…` e `0b4e4d03…`). Matriz de mutação v4: **19/19
semanticamente detectados** (17 anteriores + timeout fixo após ACK e
aceitação de v2 por nomes), restauração por SHA-256 de
`axiomc/host_abi.py` `9f7a06da…` e de `axiomc/host_abi_peer.py`
`547225c7…` (log do driver `930ea7f3…`).

## Rodada R4 (quarta reauditoria)

O parecer R4 recusou o candidato R3 (`FAIL`, dois bloqueadores de
composição). Correções sobre `9b5db2b8`, preservando o histórico:

- **BF41-R4-01** — a sessão de transporte é invalidada **antes** de
  qualquer escrita no ledger em todos os caminhos de falha
  (timeout/EOF/inválido): shutdown do socket e marcação de morta
  independem de adquirir a escrita; reinício preguiçoso sob o deadline
  do próximo pedido. Semântica R3 preservada sob lock externo
  (`PENDING/DEADLINE_EXCEEDED`, `ISSUED` recuperável com reserva
  intacta). Controle ponta a ponta com um worker: ACK retido e lock
  externo até depois da resposta de prazo; ao soltar ambos, o ACK
  antigo nunca é lido como resposta — `k-1` conclui `OK/COMPLETED` na
  primeira resposta, em peer de sessão distinta (PID distinto no
  recibo), um EMIT por chave, `spent=1,reserved=7` antes do `resume`
  e `spent=8,reserved=0` ao retomar `k-7` por `LOOKUP FOUND`.
- **BF41-R4-02** — a abertura v2 prova unicidade **global** de
  `effect_id`: índice único, não-parcial, sobre exatamente essa coluna
  (parcial/composto/expressão não prova), com introspecção por
  metadados e identificadores escapados. Layouts legados incompatíveis
  são validados antes de qualquer DDL e erros de schema na criação/
  migração viram recusa controlada (rc 2, diagnóstico de schema sem
  traceback, dados e `user_version` preservados), sem transformar
  erros de I/O/contenção em incompatibilidade. Regressões: índice
  parcial só-negativos, v0 com tabela alheia, v1 fora do formato,
  coluna renomeada e ausência de unicidade (R3), além do positivo
  canônico com `LOOKUP FOUND` e rejeição SQLite de ID repetido em
  transação revertida.

Evidência R4: `bash scripts/check_phase41.sh` rc 0 (31 testes; log
`9024dc92b3ebf5fd08fc105f5e808e60bbe7872ecd42917f8aac717f8e6e213a`);
`check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40, F31 14,
F36 9 (índice sob o teto histórico), F37 23, F39 18, Phase10 8,
Phase11/15 rc 0; `make test` **594 + 461 OK** (logs `e419b5be…` e
`050cb878…`). Matriz de mutação v5: **22/22 semanticamente
detectados** (19 anteriores + descarte tardio de sessão, aceite de
índice parcial e ausência de recusa tipada de schema legado), com
preflight, baseline verde, diff/log por caso e restauração por
SHA-256 (`host_abi.py efd11a8f…`, `host_abi_peer.py 221a8a2f…`; log
do driver `76775ee1…`).

## Rodada R5 (quinta reauditoria)

O parecer R5 recusou o candidato R4 (`FAIL`, admissão de banco
incompatível do peer). Correções sobre `7689603d`, preservando o histórico:

- **BF41-R5-01** — a inicialização v0 só acontece sobre schema de
  usuário vazio: qualquer objeto de usuário persistido (`notes`, views,
  triggers) recusa antes de qualquer DDL, preservando dados e
  `user_version`. A migração v1 valida antes de promover as restrições
  de que depende (PK `key` e unicidade global de `effect_id`); falhas
  de integridade ligadas à migração viram diagnóstico de schema
  controlado após rollback, sem reclassificar I/O/contenção. A v2
  valida também tipos declarados e NOT NULL das colunas de que as
  consultas dependem (`effects.amount INTEGER` ⇔ inteiro no protocolo,
  nunca texto), mantendo PKs e a unicidade global não-parcial.
  Regressões com peer real: v0 alheio (somente `notes` após a recusa),
  v1 sem unicidade com IDs duplicados (duas linhas preservadas), v2 com
  `amount TEXT` (efeito/histórico preservados, sem aceitar trabalho),
  além dos casos R3/R4 e do positivo canônico com `LOOKUP FOUND` e
  rejeição SQLite de ID repetido em transação revertida.

Evidência R5: `bash scripts/check_phase41.sh` rc 0 (32 testes; log
`7100971d725f71c916d7a75a95b42eba6ce600610e963776707b237cf7c888fd`);
`check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40, F31 14,
F36 9 (índice sob o teto histórico), F37 23, F39 18, Phase10 8,
Phase11/15 rc 0; `make test` **595 + 462 OK** (logs `38cd36dd…` e
`950b19e9…`). Matriz de mutação v6: **25/25 semanticamente
detectados** (22 anteriores + aceitação de v0 alheio, perda da recusa
tipada na origem legada e aceitação de afinidade incompatível), com
preflight, baseline verde, diff/log por caso e restauração por
SHA-256 (`host_abi.py efd11a8f…`, `host_abi_peer.py 506ef3c0…`; log
do driver `af1e2034…`).

## Rodada R6 (verificação de prontidão e fechamento)

A reauditoria R6 deu **PASS** no candidato `2f4030f3` (BF41-R5-01
resolvido; gate 32/32, mutação 25/25, F36 9/9, replay 6/6, builds
idênticos), deixando fora do veredito apenas o controle de EOF na
prontidão do peer, inconclusivo na preparação da R5. A ordem de
fechamento do operador exigiu liquidá-lo nesta execução.

- **Verificação executada (nova regressão)**: peer real com
  `user_version=163` encerra o descritor de prontidão sem enviar `R`.
  Na abertura a frio, o supervisor sai com `BACKEND_ERROR` em menos de
  5 s (não consome a janela de prontidão), sem criar pedido, saldo
  reservado, intenção, confirmação ou efeito. No respawn em serviço
  pronto (peer morto pelo harness e banco corrompido), a primeira
  chamada falha no socket descartado (`PENDING/PEER_PROTOCOL_ERROR`,
  `UNCERTAIN` com reserva) e a tentativa de respawn encontra EOF →
  `BACKEND_ERROR` rápido, sem EMIT nem alteração do pedido concluído;
  restaurada a versão, `resume` reconcilia conservadoramente sem novo
  EMIT. Descritor aberto sem dados (peer pausado na migração) segue
  aguardando legitimamente até ser liberado e então conclui.
- **Correção mínima**: `PeerSession.start` distingue EOF (`b""`) de
  descritor aberto sem dados — EOF antes de `R` quebra a espera
  imediatamente como falha conhecida de abertura; os demais caminhos
  (deadline absoluto, restart preguiçoso, descarte de sessão,
  cancelamento) inalterados. Mutante M26 reintroduz a espera cega e é
  detectado pela asserção temporal do controle.
- **Evidência**: gate F41 **33 testes** rc 0; mutação **26/26**
  semanticamente detectados (driver `4865bdac…`, restaurações
  `host_abi.py 64d57143…`/`host_abi_peer.py 506ef3c0…`);
  `check_phase40.sh` 35 OK; replay 6/6 `dfd5efaa…`; F26 40, F31 14,
  F36 9, F37 23, F39 18, Phase10 8, Phase11/15 rc 0; `make test`
  **596 + 463 OK**. O fechamento formal está em
  `AX-PHASE41-003_FECHAMENTO.md` (veredito portável em
  `AX-PHASE41-002_VEREDITO_REAUDITORIA_R6.md`).

## Limites da garantia

Formalmente, só as cápsulas puras (`reserve_budget`, `reconcile_delta`)
provadas pela CLI. Crash, concorrência de SQLite, cancelamento e fronteira
são evidência de integração do perfil local; equivalência em serviço
externo ou queda física de energia está fora. Pendências externas: parecer
independente e aceite/merge do operador; push, PR e publicação não foram
executados.
