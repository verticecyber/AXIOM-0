# Serviço privado de verificação (F43)

Piloto privado em Linux x86_64: um supervisor expõe um socket Unix
local; clientes autenticados submetem fontes puras `@core` para
verificação pelo oráculo F39 (`axiom.local-oracle.v1/check`) em
processos worker descartáveis. Não há transporte público, UI,
execução de código compilado, efeitos/host, preview, reparo ou
deploy neste piloto.

## Provisionamento (fora do Git)

O operador cria um diretório privado por instância e três arquivos:

- config (`config.json`, sem segredos):

  ```json
  {"schema":"axiom.verify-service.config.v1","key_id":"minha-chave-1",
   "signing_key_file":"signing.pem","secrets_file":"secrets.json"}
  ```

- segredos (`secrets.json`, modo `0600`): credenciais aleatórias
  distintas por principal, cada uma com seu conjunto de projetos
  admitidos (`principal_id`, `credential`, `projects[]`).
- chave de assinatura Ed25519 (`signing.pem`, modo `0600`, PEM PKCS8
  sem senha, gerada com `cryptography`). Só o supervisor a lê. A
  chave pública correspondente (32 bytes brutos em Base64, ou PEM)
  circula para verificação offline de recibos.

Caminhos relativos na config resolvem a partir do diretório dela.
Credencial ou chave com modo diferente de `0600` recusa a subida.

## Subir e encerrar

```bash
axiom service serve --config config.json --socket srv.sock --state-dir state/
```

- `state/` é criado com `0700`; o socket nasce com `0600`.
- Um supervisor por estado: lock exclusivo (`flock`) é adquirido
  antes do bind; o segundo processo sai com `SUPERVISOR_BUSY` sem
  tocar socket/processo existentes. Socket órfão de um titular morto
  (lock detido) é removido e recriado.
- O supervisor imprime uma linha JSON `SERVING` quando publica o
  socket. `SIGTERM`/`SIGINT` encerram fila e workers (grupo de
  processos) com teto de 3 s a partir do sinal, inclusive com cliente
  que não drena a saída e sob espera de persistência (timeouts de
  DB limitados ao saldo do orçamento); tarefas em voo viram
  `CANCELED/SHUTDOWN`. Cada instância registra a identidade
  (device/inode) do socket que adquiriu e o cleanup remove somente
  esse recurso: uma inicialização recusada (socket de outra
  instância, caminho ocupado por arquivo regular) nunca altera
  recurso alheio.
- Reinício (inclusive após `SIGKILL`) marca pedidos não terminais
  como `FAILED/INTERRUPTED`, conserva identidade e quotas, emite o
  recibo terminal e **nunca reexecuta** tarefas.

## Protocolo do cliente

Um frame NDJSON UTF-8 por conexão, terminado por LF, medido com LF.
Regra determinística de fim de entrada: o frame termina no primeiro
LF; o servidor drena até o half-close do cliente (`shutdown(WR)`)
ou o prazo de leitura de 2 s. Qualquer byte após o LF na sequência
drenada é dado extra e recusa `BAD_REQUEST`, independentemente de
como os bytes foram segmentados entre leituras. Clientes devem
meio-fechar a escrita após enviar o frame (a resposta continua
legível); sem half-close, um frame LF-terminado sem dados extras é
aceito ao expirar o prazo de leitura (compatibilidade legada).

Pedido (`axiom.verify-service.request.v1`):

| campo | regra |
|---|---|
| `id` | 1–64 chars `[A-Za-z0-9_-]` |
| `op` | `submit` (só `source` extra), `status`/`cancel` (só `task_id`) |
| `project_id` | projeto admitido do principal autenticado |
| `credential` | segredo do principal (comparação em tempo constante) |

Resposta (`axiom.verify-service.response.v1`):
`{schema,id,status,error,result}` com `null` quando inaplicável.
Erros nunca carregam entrada, detalhes internos ou pilha. Códigos:
`BAD_REQUEST`, `FRAME_TOO_LARGE`, `DENIED`, `TASK_NOT_FOUND`
(idêntico para tarefa alheia ou inexistente), `IDENTITY_MISMATCH`,
`RATE_LIMITED`, `QUEUE_FULL`, `UNSUPPORTED`, `DEADLINE_EXCEEDED`,
`WORKER_ERROR`, `CANCELED`.

Repetição idêntica de `submit` (mesmo principal/projeto/id/fonte/
config) devolve o último estado e os recibos, sem novo débito nem
worker; colisão com fonte diferente é `IDENTITY_MISMATCH`.

## Limites fixos do piloto

| limite | valor |
|---|---|
| frame do pedido (com LF) | 131.072 B |
| `source` em UTF-8 | 65.536 B |
| resultado F39 | 524.288 B |
| frame de resposta | 1.048.576 B |
| conexões simultâneas | 8 (excesso fecha cedo e conta em `connections_rejected_total`) |
| leitura / escrita | 2 s / 2 s por conexão |
| workers ativos / fila FIFO | 2 / 4 |
| por par principal+projeto | 1 ativo, 2 esperando |
| admissões por principal | 8 por janela alinhada UTC de 60 s |
| admissões por projeto | 5 por janela alinhada UTC de 60 s |
| deadline absoluto desde a admissão | 12 s (fila + spawn + escrita + leitura + validação/publicação) |
| teto do worker | menor saldo entre o deadline global e 10 s contados do despacho |
| worker | processo novo por tarefa, CWD temporário exclusivo, env mínimo, CPU 6 s, endereço 1 GiB, core dumps desligados, stderr descartado sem persistência |

A fila é FIFO global estrita: só a cabeça é elegível a despacho;
se o par da cabeça estiver ocupado, os demais aguardam sua
liberação, cancelamento ou expiração — nunca há ultrapassagem.
Falha ao instalar os rlimits do worker é pré-condição recusada
sem executar a prova. A captura da saída do worker impõe o teto
durante a leitura, nunca apenas depois de acumular bytes.

Estados: `QUEUED → RUNNING → FINISHED|FAILED|CANCELED|TIMEOUT` e
`QUEUED → CANCELED|TIMEOUT`. `FINISHED` não implica `VERIFIED`: o
resultado preserva estado/veredito/tier do oráculo F39.

## Recibos

`axiom.verify-service.receipt.v1`: campos fechados
(`schema,key_id,task_id,request_id,principal_id,project_id,
source_sha256,config_sha256,kind,state,reason,admitted_utc,
finished_utc,elapsed_ms,quota_charge,worker_cpu_ms,result_sha256,
obligation_digests,signature`). `kind=admission` cobra quota 1;
`kind=terminal` cobra 0. Assinatura Ed25519 sobre o JSON canônico
sem `signature` (chaves ordenadas, separadores compactos,
`ensure_ascii=False`, NaN/Infinity recusados) prefixado pelo
domínio literal `axiom.verify-service.receipt.v1` + NUL.

O `config_sha256` vincula a configuração efetiva: `key_id` e o
fingerprint da chave pública de assinatura (sem segredo), a
configuração do oráculo F39 e sua revisão de codificação, os
limites do serviço, as janelas de retenção e o vínculo não secreto
principal→projetos, em forma canônica estável sob reordenação
equivalente. Trocar o par de chaves sob o mesmo `key_id` muda o
digest. Recibos preservam o digest da admissão mesmo após rotação
de chave e restart; a política de rotação é manter as chaves
públicas históricas dos operadores para verificar recibos antigos
(o `key_id` identifica a chave lógica do recibo).

```bash
axiom service verify-receipt --receipt recibo.json --public-key public.b64
```

A verificação é offline, usa somente a chave pública confiável do
operador (nunca a do documento) e divulga apenas identidade,
estado e digests. CPU do worker vem do `wait4` do filho, segregada
do tempo de fila.

## Retenção

Persistido com retenção zero: fonte, payload, AST, SMT2, resposta
bruta, dumps, core (desligado no worker), credenciais e stderr do
worker (descartado diretamente, sem arquivo temporário). Em
SQLite (`WAL`, `FULL`, esquema v1) ficam só recibos e metadados
mínimos de admissão (identidade, digests, tempos, CPU, estados)
por 24 h; o expurgo é transacional, com checkpoint/truncamento
do WAL e `VACUUM`. Uma thread de manutenção periódica, durante a
ociosidade e sem novas requisições, expira resultados em memória
(120 s), linhas além de 24 h e o snapshot de métricas vencido.
O resultado F39 íntegro vive só em memória por até 120 s no mesmo
processo; depois resta apenas o recibo. `metrics-snapshot.json`
no estado guarda contadores agregados sem IDs por até 24 h:
admitidos/concluídos/cancelados/falhos/timeouts reconciliam com as
linhas duráveis dentro da janela (no expurgo e no restart);
rejeições por motivo, spawns, duplicados, rejeições de conexão,
picos e percentis são observações em processo com timestamp
próprio, limitadas em memória (deques de até 4096/8192) e expiram
pela idade do dado — nunca republicadas pela idade do arquivo.
Sem backup
automático, exportador externo ou telemetria. Com o supervisor
parado, o expurgo é disparado na próxima subida (antes do bind)
ou por `purge_expired` sob controle do operador no diretório de
estado autorizado.

## Avaliação live

Trilha separada (`evals/run_phase43_live.py`), padrão
`UNAVAILABLE` rc 2 com zero tentativas enquanto não houver
admissão congelada do operador (modelo/snapshot exato, endpoint
exato, janela, teto de requisições que cubra o desenho AX-EVAL-
PROTO-001 incluindo a sonda, teto de custo com teto por chamada
verificável, caps efetivos de tokens de saída e caracteres de
entrada impostos no adaptador, manifesto do corpus sob custódia e
retenção do provedor). A sonda fria roda em processo separado e
só libera a bateria se a resposta for um programa puro provado
que também computa a soma pedida nos vetores do avaliador.
Janela, caps e ambos os orçamentos são reconferidos e reservados
antes de cada chamada — sonda incluída — e uma violação é
`UNAVAILABLE` tipado, jamais um resultado de capacidade do
modelo. Valores monetários são decimais exatos (sem ponto
flutuante binário) na validação, multiplicação, reserva e
relatório: o teto igual ao plano cabe no teto. Custo reservado
(pior caso por chamada) é distinto de custo observado (só quando
o provedor o devolve). A origem do transporte é relatada
separadamente do backend declarado (`injected` vs
`http_adapter`), e falhas de transporte contam como execuções
indisponíveis — nunca como falha de capacidade nem evidência
empírica. Simulação nunca é classificada como live; credenciais
de modelo vivem só no adaptador, jamais no worker.
