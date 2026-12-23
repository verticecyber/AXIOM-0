---
title: AX-PHASE20-004 — Relatório da Rodada 4 (AX-TAINT-CAP)
tier: normative
lang: pt
source: docs/project/auditoria-fase20/AX-PHASE20-004_RELATORIO.md
html: documentacao/taint/ax-phase20-004-relatorio/index.html
---

# AX-PHASE20-004 — Relatório da Rodada 4 (AX-TAINT-CAP)

Status máximo do executor: `READY_FOR_REAUDIT` (rodada 4). Fase 20 não fechada, não `CLOSED_VERIFIED`; Fase 21 bloqueada. Quem fecha é a re-auditoria externa reexecutando a matriz.

## Veredito que motivou a rodada

Re-auditoria externa da rodada 3 (validação local do mantenedor a partir do clone público, 2026-12-13): REPROVADA. Avanços reconhecidos: autoridade MCP centralizada, `AUTHORITY_FROM_CALLER`, `conf_floor` por `max()`, `gbnf_gen` delegando ao `static_analyzer`. Três bypasses estruturais executáveis com 0 erros, uma ressalva (`_tool_scoped_gbnf` não repassava `policy=self.policy`), julgamento de governança sobre o default `max_declassify_width=1e9` e divergências de suíte no clone público.

Os três PoCs foram reproduzidos contra a árvore da rodada 3 antes de qualquer correção: todos retornaram 0 erros, como o veredito afirmou.

## Correções estruturais

### 1. Largura de desclassificação do GATE uniforme (P0-08)

Causa-raiz: a checagem de largura para campos de Record era regex só para `>= <int>`/`<= <int>` e a chamada Z3 recebia `max_width=None` para records. `<`/`>` e limites simbólicos escapavam.

Correção: a largura é provada por Z3 por nome desclassificado — escalar `val` e cada campo numérico tainted de Record — com todos os operadores e limites literais ou simbólicos. A segunda cópia da prova renomeia só o nome sob prova; símbolos de limite são compartilhados, então intervalo simbólico só passa se PRE/policy provarem que ele é estreito. Não existe caminho `max_width=None` que desclassifique. Campo numérico tainted sem intervalo é erro. Campo não-numérico tainted (ex.: `vendor: Str` External) não é desclassificado pelo intervalo numérico: retém o taint no resultado do GATE e `PROJECT` dele continua tainted; campo `Origin:Model` só desclassifica com `Conf` no piso. A origem do GATE sobre Record agora junta todos os campos (antes pegava só o primeiro, escondendo Model atrás de External).

### 2. Join de metadados em ordem superior (P0-08b)

Causa-raiz: em `MAP`/`PAR_MAP`/`FILTER`/`FOLD`, taint consumido sobrescrevia o resultado e o `return_taint`/`return_meta` do callee nunca eram unidos — `Origin:Model` e `conf_floor=0.99` sumiam e o GATE seguinte passava sem `Conf`.

Correção: join como no `CALL` — origem unida (Model+External), `conf_floor` por `max()` entre operandos consumidos e summary do callee, tipo do callee no `FOLD`.

### 3. Policy no scoped GBNF

`_tool_scoped_gbnf` repassa `policy=self.policy`; `generate_scoped_gbnf` falha fechado sem policy em programa `@cap`/`GATE` (mesma fronteira de `validate_line_against_scoped_gbnf`), o CLI `grammar --scoped` aceita `--policy` e `net_swarm` repassa a policy do operador. Callers de teste/eval migrados para policy explícita do operador, asserções intactas.

### 4. Default de `max_declassify_width`: 1e9 → 1_000_000

Decisão: apertar o default para `1_000_000` em vez de exigir definição explícita (que quebraria toda policy existente sem o campo). Impacto: GATEs com intervalo mais largo que 1e6 sob policy não configurada agora rejeitam; operador pode alargar explicitamente na policy assinada. Três exemplos `.ax` que usavam `val <= 1000000000` foram ajustados para `1000000`. Teste de fronteira cobre 1_000_000 aceito / 1_000_001 rejeitado, escalar e Record, e o alargamento explícito.

### 5. Divergências de suíte do clone público

- `cryptography==44.0.0` entrou nas dependências e nos extras `smt`/`dev`: o quickstart documentado instala o verificador Ed25519 em vez de pular o teste em silêncio.

- `z3-solver` pinado exato `==4.13.4.0` (o `>=` deixou o z3 5.5.0 entrar no clone); teste da Fase 19 atualizado para assertar o pin.

- Extra `dev` inclui `setuptools`/`wheel` para o build de wheel da suíte de packaging num venv limpo.

- Testes de CI verificam o conteúdo canônico onde ele estiver (`.github/workflows/ci.yml` ou a cópia de referência `docs/project/ci-workflows/ci.yml.txt` pendente de ativação pelo mantenedor) — sem fingir que CI está ativo.

- Auditoria "100% inglês" escopada a código + docs normativos; `docs/project/` é o arquivo histórico PT-BR e fica fora explicitamente.

## Números brutos (executor, árvore-fonte)

- Adversariais r2+r3+r4+taint-cap: 58 testes, OK.

- Suíte completa: 227 testes, OK (expected failures=19), sem skips (cryptography presente), z3 4.13.4.

- Clone público simulado (árvore de publicação, sem workflows reais, com `docs/project/`): 227 testes, 2 failures sob carga na corrida completa — timeout SMT (`UNKNOWN_TIMEOUT` em vez de `REJECTED`) e cache-hit de 7,8 ms contra teto de 5 ms — ambos verdes isolados (2 testes, OK). Flakiness de timing declarada, não escondida.

## Limitações declaradas

- Linhagem/hashes dos zips do Drive e tags locais não são verificáveis a partir do clone público (histórico comprimido) — inalterado.

- `.cache_secret`/memo não atacados em runtime nesta rodada.

- Workflows de CI no caminho real continuam dependendo de ativação pelo mantenedor (o App de publicação não tem permissão `workflows`).

## Para re-auditar

`PROMPT_REAUDITORIA_F20_R4.md` nesta pasta: os três PoCs, variantes e ressalvas para reexecução independente. Executor não fecha a fase.

## Desfecho

Re-auditoria externa executada sobre `c89b6b7` em 2026-12-13: APROVADA — Fase 20 `CLOSED_VERIFIED`, Fase 21 liberada (ressalva operacional única de latência de cache-hit em WSL `/mnt/c`). Veredito integral em `AX-PHASE20-004_VEREDITO_R4.md` nesta pasta.
