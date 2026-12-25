# Workspace multipacote — `axiom pkg workspace` (Fase 40)

Superfície de projeto local e offline sobre o registry Merkle existente:
publicação verificada de pacotes, resolução por versão exata com lock
transitivo, composição provada de chamadas, prévia transacional de
edição/upgrade e snapshot imutável com ponteiro atômico único.

Uso: `axiom pkg workspace --root DIR <operação> [args]`. `DIR` é a **raiz do projeto**; todo o estado vive em `DIR/.axiom/workspace/` (`artifacts/`, `locks/`, `snapshots/`, `manifests/`, `current.json`, `history.json`, `writer.lock`). Caminhos locais
jamais iniciam cliente HTTP nem fallback remoto; publicação e leitura
usam apenas registry/cache locais. Um único escritor por vez e o mesmo
filesystem Linux são premissas da transação.

## Perfil piloto

Uma cápsula pura por pacote: header `@core`, exatamente um `@node`,
entradas/saída `Int64`, `CAPS: []`, orçamento explícito, sem
imports/tipos/externs/caps/holes/infers no módulo, sem ops de
efeito/infer/async/persistência. `CALL` só para o próprio nó ou para
alias declarado em `imports`. Declaração fora do perfil é recusada
(`UNSUPPORTED`, ou `EFFECTS_WIDENED` para caps/ops de efeito); não há
suporte experimental para fazê-la passar.

O vínculo é feito no linker/AST sobre o `CALL` atual: cada nó é
renomeado para escopo estável `#<pacote>__<versão>__<nó>` e cada alias
do manifesto é reescrito para o nome escopado do export resolvido.
Não há busca implícita de símbolo no registry nem_symbol por nome textual:
a identidade lógica é `pacote@versão:export` e prova/cache sempre
carregam também artefato e fronteira.

## Schemas fechados

JSON estrito (chaves duplicadas recusadas). Objetos que entram em hash
são serializados canonicamente: chaves ordenadas, separadores
compactos, UTF-8, LF terminal.

- Pacote `axiom.package.v1` (`package.json`): `schema`, `name`,
  `version` (tripla numérica exata, sem zeros à esquerda), `sources`
  (relativos, sem travessia/absolute/symlink para fora da raiz,
  existentes), `exports` (nome público → nó local existente),
  `imports` (alias → `{package,version,export}` exatos). Chave extra,
  nome duplicado, alias que colide com o nó local, fonte ausente ou
  export inexistente recusam. Import transitivo sem import direto
  declarado não resolve.
- Projeto `axiom.workspace.v1`: `schema`, `roots` (`{name,version}`
  exatos e únicos; uma versão por nome no snapshot — divergência é
  `VERSION_CONFLICT`, nunca a versão mais nova), `policy_sha256`
  (SHA-256 dos bytes do arquivo de política do operador).
- Lock `axiom.workspace.lock.v1`: `schema`, `manifest_sha256`
  (hash canônico do manifesto de projeto), `policy_sha256`,
  `packages` (`name`, `version`, `artifact_id`, `artifact_sha256`,
  `manifest_sha256`, ordenados), `edges` (consumidor `{name,version}`,
  `alias`, `package`, `version`, `export` resolvidos, ordenadas).
  O hash do lock (sobre sua serialização canônica) vincula
  reconstrução, proposta e recibo.
- Snapshot `axiom.workspace.snapshot.v1`: identidade = SHA-256 de
  `{schema,lock_sha256,policy_sha256,artifact_bindings,boundary_bindings}`
  canônico. O arquivo armazenado acrescenta recibos formais/por aresta,
  a política e o próprio SHA; métricas/tempo nunca entram na identidade.
- Proposta `axiom.workspace.proposal.v1`: `schema`, `expected_current`,
  `scope` (`implementation_only|contract_change`), `operation`
  (`bootstrap|replace_body|upgrade_package`), `target` (símbolo lógico
  ou `null` no bootstrap), `candidate_lock_sha256`,
  `affected_callers`, `cases` (`{target,input,expected,kind}`,
  kind `reference|regression`), `change` fechado por operação
  (bootstrap: `snapshot_sha256`; replace_body: `body_lines`+`ret`;
  upgrade: `old_version`+`new_version`).
- Autorização `axiom.workspace.authorization.v1` (arquivo local do
  operador, fora do canal do agente): `expected_current`,
  `proposal_sha256`, `allowed_scope`, `policy_sha256` — os quatro
  vínculos são conferidos. Custódia desse arquivo é hipótese explícita;
  nenhuma assinatura/login novo é introduzida.
- Plano `axiom.workspace.plan.v1`: proposta canônica + digest, token
  esperado, digest da autorização, política, lock/snapshot candidatos,
  escopo, cone (`impact_cone`), `reproved`/`reused`, casos executados e
  resultado. Só é gravado (arquivo novo) se a prévia aceitar.
- Corrente `axiom.workspace.current.v1`: única autoridade ativa —
  `{generation, snapshot_sha256, previous_snapshot_sha256}`.
- Resultado `axiom.workspace.result.v1`: `{schema,operation,status,
  diagnostic,subject,receipt,result}` fechado para toda operação.

## Cache sob `.axiom/workspace/`

- `artifacts/<artifact_sha256>/`: `manifest.json` canônico,
  `artifact.l0` (blob do registry) ou `artifact.bin` (artefato local
  editado), cópias das fontes e `meta.json` de vínculo. Para pacote
  publicado, `artifact_sha256` é o SHA-256 dos bytes L0 e
  `artifact_id` é o `#pkg3_…` do registry; para artefato editado,
  SHA-256 dos bytes da fonte candidata e `artifact_id`
  `local-sha256:<digest>`. Bytes diferentes sob o mesmo nome-versão
  publicado são recusados (`IDENTITY_MISMATCH`); republicação
  byte-idêntica é idempotente. Conteúdo divergente no mesmo endereço
  recusa — nunca vira versão alternativa. Na edição, todos os
  componentes candidatos são comparados integralmente com os bytes
  esperados. Componente ausente ou divergente em endereço preexistente
  recusa com `CANDIDATE_ARTIFACT_INCOMPLETE` ou
  `CANDIDATE_ARTIFACT_DIVERGED` e conserva o ativo.
  Um artefato novo passa por staging e readback. A instalação e a
  reutilização sincronizam os diretórios que contêm os componentes,
  inclusive fontes aninhadas, dos pais mais internos até a raiz.
- `locks/<lock_sha256>.json`: locks candidatos (o passo `lock` também
  abastece o cache a partir do registry local). A admissão é imutável
  como a de snapshots: bytes idênticos no endereço são idempotentes;
  bytes diferentes, inválidos ou truncados recusam com
  `IDENTITY_MISMATCH` (`LOCK_BYTES_DIVERGED`) e são preservados sem
  sobrescrita. Vale para o lock de projeto, para o candidato de
  `replace_body` (prévia e apply) e para `manifests/<sha>.json`: a
  instalação usa staging exclusivo sincronizado e link sem substituição
  no mesmo filesystem, com readback dos bytes canônicos — leitores só
  observam ausência ou conteúdo integral.
- `manifests/<manifest_sha256>.json`: manifesto canônico do workspace gravado
  pelo passo `lock`; build e leituras de snapshot reverificam as raízes a
  partir dele — o conjunto de pacotes do lock nunca vira lista de raízes.
  Lock sem esse manifesto em cache é evidência incompleta explícita:
  recusa com `IDENTITY_MISMATCH`, nunca promove snapshot antigo.
- `snapshots/<snapshot_sha256>/snapshot.json`: snapshots imutáveis.
- `writer.lock`: exclusão mútua entre processos (`flock`) em
  `apply`/`rollback`; `current.json` é trocado por rename atômico no
  mesmo filesystem, com fsync de arquivo e diretório. Falha de I/O é
  tipada (`INFRA_ERROR`): antes do rename o ponteiro fica intacto;
  depois do rename, a resposta é `DURABILITY_UNCERTAIN` com o estado
  observado no readback (`new`, `previous` ou `unavailable`). A
  publicação só retorna sucesso depois de sincronizar e reler. O
  apply valida o snapshot por seus bytes persistidos, pelo mesmo
  caminho de graph/context, antes de preparar a geração. O histórico
  aceito são registros
  imutáveis por geração (`history/<g>-<snapshot>.json`), gravados em
  staging exclusivo, sincronizados e conferidos por readback antes de
  mover o ponteiro. Uma nova tentativa confirma a sincronização de
  lock, snapshot e registro de geração mesmo quando os bytes já estão
  visíveis no cache. Os bytes de cada registro dependem só de
  (geração, snapshot, predecessor). Antes de `apply`/`rollback`
  avançar, a cadeia inteira até G1 é provada sob o lock do escritor:
  registros legíveis, legado `history.json` contínuo e verificável
  (migrado sem mudar o token), ou o caso legado de geração única
  (ponteiro em G1, predecessor nulo, snapshot validado). Qualquer
  lacuna recusa com `HISTORY_INCOMPLETE` antes de preparar nova
  geração — o predecessor observado no ponteiro nunca substitui a
  cadeia inteira, e nenhuma aceitação é fabricada para gerações sem
  prova.
  Bootstrap é o primeiro apply e só opera sem ativo; rollback exige
  ativo e alvo no histórico aceito verificável sob a política atual
  (snapshot só construído recusa `TARGET_NOT_ACCEPTED`). Artefato
  órfão de falha antes do rename pode ficar para limpeza; leitores
  veem sempre uma versão íntegra. Recusa nunca move ponteiro, lock
  ativo nem snapshot anterior.

## Operações, status e rc

| Operação | Args centrais | Sucesso (rc 0) |
|---|---|---|
| `publish` | `--package F --registry DIR --policy F` | `PUBLISHED` |
| `lock` | `--manifest F --registry DIR --policy F --output F` | `LOCKED` |
| `build` | `--lock F --offline --policy F` | `BUILT` (snapshot materializado, ativo intacto) |
| `graph` | `--snapshot SHA` | `GRAPH_READY` |
| `context` | `--snapshot SHA --target SYM --budget-tokens N` | `CONTEXT_READY` |
| `preview` | `--proposal F --authorization F --policy F --output F` | `PREVIEW_ACCEPTED` (grava plano novo) |
| `apply` | `--plan F --authorization F --policy F --expected-current TOK` | `APPLIED` |
| `rollback` | `--snapshot SHA --policy F --expected-current TOK` | `ROLLED_BACK` |

Token de revisão: `generation:snapshot_sha256` (`none` no bootstrap).
Recusas (sempre sem publicação): rc 1 `DEPENDENCY_CYCLE`,
`VERSION_CONFLICT`, `OFFLINE_MISSING`, `IDENTITY_MISMATCH`,
`UNRESOLVED_IMPORT`, `SCOPE_VIOLATION`, `CONE_MISMATCH`,
`CALL_PRE_UNPROVED`, `PRE_NARROWED`, `POST_WEAKENED`,
`EFFECTS_WIDENED`, `ABI_INCOMPATIBLE`, `ERROR_CONTRACT_CHANGED`,
`BUDGET_CHANGED`, `CASE_MISMATCH`; rc 2 `INVALID_REQUEST`,
`UNSUPPORTED`; rc 3 `POLICY_MISMATCH`, `REVISION_MISMATCH`;
rc 4 `INCONCLUSIVE`, `INFRA_ERROR`.

## Prova

Resolução e ordem topológica precedem o solver; ciclo reporta o
caminho fechado. Cada nó do programa linkado é verificado pelo verificador real em
QF_BV com a configuração F39 **aplicada** via obligation sink
compartilhado (`random_seed=0`, `rlimit=1000000`, `timeout_ms=3000`,
Z3 do lock); só aceita prova formal com evidência mintada pelo
verificador. O ponto real de consulta à PRE do callee é instrumentado:
cada cláusula de PRE submetida ao solver vira um registro com sítio
inequívoco (caller/callee, registrador, índice no corpo e entre CALLs),
argumentos simbólicos (parâmetro, tipo, expressão-fonte e digest do
termo), digest das hipóteses de caminho, seq/digest SMT2 da consulta
capturada, resultado/motivo e testemunha quando houver. O recibo é
por **sítio de CALL** (não por aresta do lock): dois CALLs do mesmo par
geram dois recibos distinguíveis, e alias declarado sem CALL não gera
recibo. As relações de manifesto (lock) e de chamadas
(recibos/grafo/cone) são distintas e ambas conferidas. Falha
classificada pelo estágio real: PRE do callee refutada naquele sítio →
`CALL_PRE_UNPROVED`; POST do próprio caller → diagnóstico
`POST_UNPROVED` com a cláusula (status `INVALID_REQUEST`); `UNKNOWN`/prazo →
`INCONCLUSIVE`, nunca verde.

- **Composição**: para cada chamada, o programa linkado exige
  `hipóteses do chamador ⇒ PRE do callee` antes de usar a `POST` dele
  (assume-guarantee do verificador existente).
- **`replace_body`**: o alvo é localizado pelo export literal e
  vinculado ao nó no snapshot ativo e no candidato; a edição é
  derivada na álgebra existente e comparada por AST (BODY/RET do
  sujeito); qualquer outro campo de fronteira sob
  `implementation_only` é `SCOPE_VIOLATION` (com entradas excluídas
  quando observadas). BODY/RET com AST igual ao ativo recusa antes do
  solver e de gerar o plano com `SCOPE_VIOLATION`/`NO_OP_REPAIR` (o
  resultado registra os `changed_fields` efetivamente modificados);
  nova geração ou novo endereço de artefato/snapshot não substituem a
  mudança de código. O lock candidato é derivado do lock corrente com
  o artefato editado local; o cone reverso transitivo é calculado dos
  recibos de sítio de CALL do snapshot e conferido exatamente contra
  `affected_callers`. Os casos precisam cobrir cada consumidor-raiz
  do cone com referência e regressão. O reuso é real: itens fora do
  cone só são reutilizados com hash de nó revalidado e recibos de
  sítio presentes no formato novo, sem nova chamada ao solver para
  eles; `reproved` lista os símbolos efetivamente submetidos ao
  solver e `reused` os efetivamente carregados (revinculados ao novo
  lock/snapshot).
- **`upgrade_package`**: o delta entre locks atual/candidato é conferido
  por completo — pacotes, raízes do manifesto canônico e arestas — e só
  admite versão nova do pacote alvo e dos consumidores do cone, com
  fontes idênticas nos consumidores (retarget mecânico de import; corpo
  ou fronteira divergente é `SCOPE_VIOLATION`). Todas as exportações do
  pacote alvo são comparadas (assinatura idêntica, efeitos puros iguais,
  orçamento igual, sob pena de
  `ABI_INCOMPATIBLE`/`EFFECTS_WIDENED`/`BUDGET_CHANGED`) e as implicações
  `PRE_antiga ⇒ PRE_nova` e `PRE_antiga ∧ POST_nova ⇒ POST_antiga` são
  provadas com o encoder QF_BV existente, registrando cada consulta
  efetiva (sentido, resultado, configuração, testemunha). Reportam-se
  separadamente compatibilidade de contrato, comportamento observado
  (casos) e ABI; migração de dados não é declarada (fora de escopo, F41).

## Contexto

`context` usa o context pack existente (`build_context_pack`) sobre o
programa linkado do snapshot e acrescenta definição completa do alvo,
fontes dos chamadores do cone reverso transitivo (calculado dos
recibos de sítio de CALL) e um exemplo utilizável obtido de um caso
TEST válido do contrato de um chamador direto (entrada/esperado do
próprio contrato, qualquer aridade, confirmado por execução). O
exemplo nunca é descartado para caber no orçamento: se o pacote
mínimo não cabe, a resposta é recusa tipada
`ERR_CONTEXT_BUDGET_TOO_SMALL`. `tokens_read` e `read_bytes` medem o
payload de leitura efetivamente entregue (JSON canônico de
`context_pack`+definição+chamadores+exemplo+cone) pela mesma função de
contagem do pack (`cl100k_base` com tiktoken, ou estimador determinístico
rotulado `cl100k_base-estimated` quando ausente — a fonte vai no
resultado; tokens de sessão real só existem na telemetria do Live).

## Pacote da sessão fria (preparação local)

`scripts/prepare_f40_cold_session.py --output DIR` constrói o pacote
cego dentro de staging exclusivo criado pela invocação no pai do
destino, verifica o pacote já movido (origem de preparação apagada:
ponteiro ativo, política entregue com os mesmos bytes do
lock/snapshot, contexto de 100 cápsulas com cone de cinco chamadores,
diagnóstico `REFUTED` vinculado por digests à fonte defeituosa
entregue) e só então publica por rename. Destino não vazio ou ocupado
durante a preparação recusa explicitamente; em falha, somente o
staging da própria invocação é removido — irmãos preexistentes no pai
nunca são tocados. A sessão recebe somente essa pasta (`workspace/`,
`manual/`, `diagnostic/`, `tarefa.md`), e o retorno do preparador
registra `policy_sha256` e `diagnostic_source_sha256` para o avaliador;
suíte, relatório, resultados esperados e a autorização da proposta
concreta ficam fora dela.

## Limites

Registry remoto, ranges, opcionais, autoridades concorrentes, MCP novo,
ABI nova, migração de dados e F41 estão fora. Snapshot/lock sem manifesto canônico em cache é evidência incompleta explícita (`IDENTITY_MISMATCH`), nunca promovida em silêncio. Política é arquivo local
do operador vinculado por SHA (inclusive nos vínculos de
autorização/plano); a sessão fria de aceite G40-CONTEXTO-LIVE não faz
parte da entrega local sem autorização/acesso próprios — sem isso o
gate fica pendente e a fase não é `READY_FOR_REAUDIT`.
