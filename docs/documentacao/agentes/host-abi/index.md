---
title: Host ABI (F41 AX-HOST-ABI) — manual
tier: normative
lang: pt
source: docs/host-abi.md
html: documentacao/agentes/host-abi/index.html
---

# Host ABI (F41 AX-HOST-ABI) — manual

Piloto local: capability, execução estruturada e estado recuperável sobre um workspace F40 ativado. Um efeito (`reserve.local.v1`), SQLite local e peer em subprocesso real com perfis `reconcilable`/`opaque`. Fora: rede externa, hosted, gravadores arbitrários, novas ops DSL.

## Comandos

```
axiom host serve --workspace DIR --workspace-policy FILE --host-policy FILE
axiom host migrate --workspace DIR --workspace-policy FILE --host-policy FILE
```

`serve` fala NDJSON em stdin/stdout (logs em stderr); NDJSON válido vindo de arquivo regular em stdin é processado e drenado no EOF dentro dos deadlines admitidos. `migrate` emite uma resposta NDJSON (`id: null`) e retorna 0 também quando já está na v1.

## Política e abertura

```
{"schema":"axiom.host.policy.v1","capabilities":["reserve.local.v1"],"peer_mode":"reconcilable","workers":2,"budget_limit":10}
```

Chaves exatas. `peer_mode` ∈ {`reconcilable`,`opaque`}; `workers` inteiro 1–2; `budget_limit` inteiro 1..1.000.000; `capabilities` com no máximo uma vez a capacidade registrada (lista vazia é válida, mas recusa a abertura com `CAPABILITY_DENIED`, rc 1, antes de criar estado ou abrir o peer). `bool` não é inteiro nesta ABI.

A abertura valida pelos caminhos da F40 o token ativo, o snapshot completo (vínculos/recibos/results), o lock em cache e a política do workspace (SHA-256 dos bytes, contra o snapshot). Identidade do host = token, snapshot, lock, SHA da política F40 e SHA da política de host; divergência → `WORKSPACE_MISMATCH` sem atualizar o ledger. Ledger v0 → `MIGRATION_REQUIRED`. Persistência só em `DIR/.axiom/host/ledger.sqlite3` e `peer.sqlite3`; esses caminhos, seus diretórios e `DIR/rules/` não podem ser symlinks (`STATE_INVALID` antes de escrever). Preparo das regras (operador/gate): copiar `reserve_budget.ax`/`reconcile_delta.ax` de `examples/fubu_phase38/` para `DIR/rules/`; o supervisor confere os pins `6253daf7…`/`ec9a7d15…` a cada abertura.

## Mensagens

NDJSON estrito UTF-8; teto de 16.384 bytes/frame com LF nas duas fronteiras, aplicado na leitura (descarte limitado até o próximo LF). Duplicatas, bytes inválidos, chaves extras, coerção de tipos e inteiros fora do domínio recusam. `id`/`key`: ASCII 1–64 em `[A-Za-z0-9._-]`; `id` correlaciona a tentativa, `key` o pedido. Nenhum campo controla argv, destino, path, relógio, tetos ou identidade.

| Operação | Chaves |
| --- | --- |
| `submit` | `schema,id,op,key,amount` (inteiro 1..1.000.000) |
| `resume` / `status` | `schema,id,op,key` |

Resposta `axiom.host.reply.v1`: `schema,id,status,result,error,receipt`; status ∈ {`OK`,`PENDING`,`DENIED`,`ERROR`}; `result` (com chave admitida) = `key,sequence,state,amount,limit,spent,reserved,effect_id`; `receipt` é `null` antes da vinculação. Erro de mensagem afeta só ela; erro de inicialização emite uma resposta e retorna rc 1.

| `code` | Situação |
| --- | --- |
| `BAD_REQUEST`/`FRAME_TOO_LARGE` | envelope inválido / frame acima do teto |
| `CAPABILITY_DENIED`/`WORKSPACE_MISMATCH` | autoridade ausente / vínculo divergente |
| `QUEUE_FULL`/`DEADLINE_EXCEEDED`/`CANCELLED` | backpressure / prazo / cancelamento |
| `KEY_CONFLICT`/`KEY_NOT_FOUND`/`BUDGET_EXCEEDED` | reuso divergente / chave inexistente / cápsula recusou |
| `MIGRATION_REQUIRED`/`STATE_INVALID`/`BACKEND_ERROR` | migrar antes / conteúdo ou versão inválida / backend |
| `PEER_REJECTED`/`PEER_PROTOCOL_ERROR` | recusa explícita sem efeito / confirmação inválida |

`COMPLETED`→`OK`; `PREPARED`/`ISSUED`/`UNCERTAIN`→`PENDING`; `CAPABILITY_DENIED`,`QUEUE_FULL`,`KEY_CONFLICT`,`BUDGET_EXCEEDED`, `PEER_REJECTED`→`DENIED`; restante sem estado recuperável→`ERROR`. Prazo/cancelamento sobre pedido gravado mantém o estado e retorna `PENDING`.

## Peer

O supervisor controla argv e spawna um peer por worker ativo (`axiomc/host_abi_peer.py`) via `socketpair(AF_UNIX, SOCK_STREAM)`, frames NDJSON. Pedido `{schema,id,op,key,amount,request_sha256}` (`axiom.host.peer.request.v1`, ops `EMIT`/`LOOKUP`); resposta `axiom.host.peer.reply.v1` com status `APPLIED`,`FOUND`,`NOT_FOUND`, `REJECTED`,`UNSUPPORTED`, sempre vinculada (id/chave/amount/fingerprint conferidos; divergência = confirmação inválida). O peer persiste o efeito em SQLite próprio (WAL/FULL) antes de confirmar e registra emissões/consultas. `reconcilable` deduplica `EMIT` por chave dentro da mesma transação de escrita que grava o efeito (dois peers concorrentes convergem para um único efeito e ID) e responde `LOOKUP` por identidade; `opaque` não oferece consulta nem idempotência: cada `EMIT` deliberado grava um efeito material independente com identidade própria, `LOOKUP` responde `UNSUPPORTED` e `resume` nunca consulta nem reemite incerto nesse modo. `RLIMIT_AS` soft+hard = 268.435.456 bytes no subprocesso (257 MiB alocado pelo gate falha sem efeito). A prontidão do peer é um byte no descritor dedicado: EOF antes dele encerra a espera imediatamente como falha de abertura (`BACKEND_ERROR`), com processos e descritores liberados; um descritor aberto sem dados continua sujeito ao prazo real de espera.

## Ledger e transições

SQLite `foreign_keys=ON`, WAL, `synchronous=FULL`, `user_version=1`; tabelas `identity`, `balance`, `requests`, `intents` (PK pela chave: uma intenção por pedido), `confirmations`, `supervisors` (heartbeat). Reserva, chave, sequência (a partir de 1, só pedido novo admitido) e intenção entram numa transação; em `BEGIN IMMEDIATE` confere-se o saldo e executa-se `reserve_budget(limit, spent, reserved, amount)` com PRE garantida pelo chamador; `-1` recusa sem gravar pedido/sequência. Fingerprint = SHA-256 do JSON canônico `{"amount":…,"key":…}`+LF (`id` fora). Mesma chave/payload diferente → `KEY_CONFLICT` antes de efeito ou saldo. I/O do peer só após o commit; esperas consomem o mesmo deadline de 5.000 ms, que é conferido de novo imediatamente antes de cada escrita e recomeça em nenhum retry de camada (start/respawn de peer inclusive). A recepção de um frame fragmentado consome o mesmo deadline absoluto: fragmentos intermediários não renovam o prazo e uma confirmação só é consumida se o frame completar dentro dele. O prazo também atravessa as transições duráveis: cada aquisição de escrita no ledger limita a espera ao saldo restante e é reconferida após adquirir o lock, antes de gravar — com o saldo esgotado, nenhuma escrita nova é solicitada (a marcação de incerteza de um resultado já decidido ainda pode ser registrada se o lock estiver livre). Trabalho que expira na fila termina sem linha, sequência ou intenção. Quando uma chamada expira ou falha no transporte, a sessão do peer é invalidada antes de qualquer escrita no ledger — um ACK tardio nunca é lido como resposta da chamada seguinte (mesmo sob lock externo do ledger), e a sessão seguinte nasce sob o deadline do novo pedido.

| Estado | Regra |
| --- | --- |
| `PREPARED` | reserva+intenção persistidas. Só quem vence `PREPARED→ISSUED` condicional envia; o commit antecede o primeiro write. |
| `ISSUED` | reserva aberta; confirmação gravada antes de finalizar; sem ela, `LOOKUP` reconcilable pode recuperar. |
| `UNCERTAIN` | mantém reserva; causa registrada; só `LOOKUP` reconcilable recupera. Nenhum reenvio — inclusive a janela commit→write, conservadora. |
| `COMPLETED` | uma transação consome a reserva, soma ao gasto, vincula o efeito e fecha a intenção; reenvio devolve o material existente. |
| `FAILED_KNOWN` | só recusa explícita pré-efeito: libera uma vez e fecha a intenção. |

`submit` de chave já vinculada com o mesmo payload é somente leitura (devolve o estado persistido sem transição, consulta ou emissão — só `resume` retoma intenção preexistente); payload divergente continua `KEY_CONFLICT`. `resume` conduz pelas transições; `status` é leitura pura. A finalização (consumir ou liberar a reserva) é condicional ao estado persistido na mesma transação: uma confirmação muda saldo e intenção uma vez só, inclusive na rejeição conhecida sob dois supervisores. Divergência é medida com `reconcile_delta(expected, observed)` sobre observação válida do peer. Dois supervisores na mesma raiz: unicidade é do ledger (transação + eleição condicional + heartbeat), não da memória. F41 só finaliza efeito confirmado e só libera recusa conhecida; o resto fica pendente com reserva retida.

## Limites

| Recurso | Teto |
| --- | --- |
| Workers/fila | 2 workers; 4 esperando além dos ativos (em fila não há reserva; a 5ª espera → `QUEUE_FULL` sem gravar) |
| Frame | 16.384 bytes com LF (16.384 passa, 16.385 recusa antes de interpretar) |
| Memória do peer | `RLIMIT_AS` = 268.435.456 (próprio processo e `/proc/<pid>/limits`) |
| Deadline | 5.000 ms monotônicos desde a admissão; esgotado, não emite de novo |
| Cancelamento | `SIGINT`/`SIGTERM`: para admissão, cancela fila, preserva emitidos, libera filhos/sockets em ≤3.000 ms (readback por PID), independentemente de o cliente drenar stdout (entrega não-bloqueante por thread escritora dedicada, com abandono gracioso da fila no cancelamento) |
| Relógios | parede monotônico (deadline/cancel) separado do replay injetado (ticks determinísticos por admissão) |

## Migração

`migrate` valida o v0 (uma linha de saldo, sequências/chaves/estados válidos, totais reconstruídos das linhas) e grava a v1 com os vínculos correntes numa transação, sem confirmação retroativa (`effect_id: null` nos legados). Interrupção → rollback ao v0 íntegro. Repetir sobre v1 é idempotente; `serve` sobre v0 exige migrar antes. O banco do peer é separado (schema v2) e sua criação/migração v1→v2 decide a versão dentro da transação de escrita, com releitura após adquiri-la: aberturas concorrentes convergem e os dados legados se preservam. A inicialização v0 só acontece sobre schema de usuário vazio (qualquer tabela/view/trigger alheio recusa, preservando dados e `user_version`); a migração v1 valida antes de qualquer DDL as restrições de que depende (chave primária `key` e unicidade global de `effect_id`). A abertura v2 valida o layout persistido de fato usado pelas consultas (tabelas, colunas exatas com tipos declarados e NOT NULL — `amount` inteiro, ou SQLite devolveria texto para um inteiro do protocolo — chaves primárias e unicidade de `effect_id`) dentro dessa transação, antes de sinalizar prontidão: schema incompatível recusa com diagnóstico e rc não-zero, sem reparar nem mutar os dados. A unicidade exigida é global: um índice único não-parcial sobre exatamente `effect_id` (parcial, composto ou por expressão não prova). Layouts legados incompatíveis também recusam de forma controlada (rc 2, sem traceback), preservando dados e `user_version`; erros de I/O e contenção não são reclassificados como incompatibilidade de schema.

## Recibo

Com chave admitida: `axiom.host.receipt.v1` com `workspace_token`, `workspace_snapshot_sha256`, `workspace_lock_sha256`, `workspace_policy_sha256`, `host_policy_sha256`, `rule_sha256`, `request_sha256`, `sequence`, `state`, `authority` (capability verificada), `origin` (rota local), `ownership` (quem abre/fecha processo, endpoint e bancos), `bounds` (workers, fila, frame, AS, deadline, cancelamento), `wall_elapsed_ms`, `replay_ticks_ms`, `peer_evidence_sha256` (`null` antes da confirmação). Não observado ⇒ `unavailable` com causa na evidência, nunca zero por omissão.

## Hooks de harness e limites

Falhas são selecionadas por ambiente do processo, nunca por campos da ABI: `AXIOM_HOST_BARRIER_DIR` (alias `AXIOM_HOST_PEER_BARRIER_DIR`), `AXIOM_HOST_PAUSE_AFTER_PREPARED_COMMIT`, `…_BEFORE_ISSUED_TRANSITION`, `…_AFTER_ISSUED_COMMIT`, `…_AFTER_CONFIRM_PERSIST`, `…_BEFORE_MIGRATE_COMMIT`, `AXIOM_HOST_REPLAY_STOPPED` e, no peer, `AXIOM_HOST_PEER_REJECT_ALL|_CORRUPT_ACK|_DROP|_SLEEP_MS|_ALLOC_MIB|_BARRIER_*`. Sincronização por barreiras explícitas, nunca atraso estimado. A garantia formal cobre as cápsulas puras provadas; crash/concorrência/cancelamento são evidência de integração local. Serviço externo e queda física de energia estão fora.
