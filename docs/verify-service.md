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
  que não drena a saída; tarefas em voo viram `CANCELED/SHUTDOWN`.
- Reinício (inclusive após `SIGKILL`) marca pedidos não terminais
  como `FAILED/INTERRUPTED`, conserva identidade e quotas, emite o
  recibo terminal e **nunca reexecuta** tarefas.

## Protocolo do cliente

Um frame NDJSON UTF-8 por conexão, terminado por LF, medido com LF.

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
| deadline absoluto desde a admissão | 12 s (fila + spawn + espera + leitura; teto F39 de 10 s prevalece no saldo) |
| worker | processo novo por tarefa, CWD temporário exclusivo, env mínimo, CPU 6 s, endereço 1 GiB, stderr 16 KiB |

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

```bash
axiom service verify-receipt --receipt recibo.json --public-key public.b64
```

A verificação é offline, usa somente a chave pública confiável do
operador (nunca a do documento) e divulga apenas identidade,
estado e digests. CPU do worker vem do `wait4` do filho, segregada
do tempo de fila.

## Retenção

Persistido com retenção zero: fonte, payload, AST, SMT2, resposta
bruta, dumps, core, credenciais e stderr do worker. Em SQLite
(`WAL`, `FULL`, esquema v1) ficam só recibos e metadados mínimos de
admissão (identidade, digests, tempos, CPU, estados) por 24 h; o
expurgo é transacional, com checkpoint/truncamento do WAL e
`VACUUM`. O resultado F39 íntegro vive só em memória por até 120 s
no mesmo processo. `metrics-snapshot.json` no estado guarda
contadores agregados sem IDs (admitidos, concluídos, rejeitados por
motivo, cancelados, picos, p50/p95 de espera/execução/CPU) por até
24 h. Sem backup automático, exportador externo ou telemetria.

## Avaliação live

Trilha separada (`evals/run_phase43_live.py`), padrão
`UNAVAILABLE` rc 2 com zero tentativas enquanto não houver
admissão congelada do operador (modelo/snapshot exato, endpoint
exato, janela, teto de requisições que cubra o desenho AX-EVAL-
PROTO-001, teto de custo e retenção do provedor). Simulação nunca
é classificada como live; credenciais de modelo vivem só no
adaptador, jamais no worker.
