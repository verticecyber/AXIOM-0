---
title: Oráculo local do agente — `axiom.local-oracle.v1` (Fase 39)
tier: normative
lang: pt
source: docs/local-oracle.md
html: documentacao/agentes/local-oracle/index.html
---

# Oráculo local do agente — `axiom.local-oracle.v1` (Fase 39)

Fluxo local descobrir → verificar → interpretar → propor → autorizar → revalidar, sem rede e sem escrever o projeto: o oráculo só verifica e propõe prévia; quem grava é o operador. O executor não promove esta página a garantia: `PROVED` só aparece com recibo formal SMT capturado no verificador real.

## Operações

```
axiom oracle describe --json
axiom oracle check ARQUIVO.ax --json
axiom oracle preview ARQUIVO.ax --proposal PROPOSTA.json --task TAREFA.json --json
```

Via MCP (stdio): recurso `axiom://oracle/v1/descriptor` e ferramentas `axiom_oracle_check_v1` / `axiom_oracle_preview_v1` (a fonte entra como texto; a prévia recebe também os objetos `proposal` e `task`, sem paths). O descriptor declara schema, limites, perfil, configuração do solver e o digest da gramática existente (`axiom://grammar`); não há sampler novo — contexto com alvo continua sendo `axiom grammar --scoped` / `axiom_scoped_gbnf`.

Pedido mínimo de check: `{"schema":"axiom.local-oracle.v1","operation":"check","source":"<texto completo>"}`. Campos extras ou schema divergente são recusados (`INVALID_REQUEST`, rc=2 na CLI).

## Exemplo válido

```
axiom oracle check examples/fubu_phase38/reserve_budget.ax --json
```

Retorna `status: VERIFIED`, `verification_status: PROVED`, `assurance_kind: formal`, 9 obrigações capturadas nos pontos reais de consulta ao Z3 (a primeira é a prova de satisfatibilidade da PRE) e o recibo com hashes SMT2 por obrigação.

## Delta acionável

Uma POST falsa retorna `status: REFUTED` com `diagnostic` estruturado: código estável, estágio, testemunha concreta, valor observado e o delta completo do núcleo preservado. Exemplo medido no corpus: reserva com `OUT == reserved + request + 1` é refutada com testemunha; nunca vira `PROVED`.

## Prévia de reparo (F39-REPARO)

A prévia recebe o original, uma tarefa do operador (`target`, `base_sha256`, `scope`, casos de referência/regressão) e uma proposta completa. O alvo declarado na proposta deve coincidir com o da tarefa. Cada caso admite um campo textual opcional `note`, apenas para documentação. Ordem executada:

- `base_sha256` divergente → `REVISION_MISMATCH` (nada é aplicado).

- Mudança fora de BODY/RET do alvo em escopo `implementation_only` → `SCOPE_VIOLATION`, mesmo se o candidato passar isolado no verificador (o controle B estreita a PRE excluindo `x=7` e é barrado aqui, com a entrada excluída reportada a partir do fixture da tarefa).

- Mudança de fronteira sob `contract_change` → `UPGRADE_REQUIRED` (upgrade é assunto da F40; nada é aprovado nem publicado).

- Aceito somente se derivável como uma operação `replace_body` (conferida por comparação de AST), com verificação formal do candidato e execução bem-sucedida de pelo menos um caso de referência e um de regressão → `PREVIEW_ACCEPTED`. Lista ausente ou vazia impede o aceite. Patch aceito só é proposto: o payload traz o texto candidato e seu hash para revisão humana; os arquivos de entrada ficam byte-idênticos.

## Limites e garantia

- Perfil piloto: uma cápsula pura `@core`, só `Int64`, `CAPS: []`, tier formal; imports, tipos, efeitos, inferência e múltiplos nós retornam `UNSUPPORTED`.

- Worker descartável por pedido (subprocesso JSON, sem shell): fonte ≤ 64 KiB, envelope ≤ 128 KiB, resultado ≤ 512 KiB, parede 10 s, CPU 6 s, AS 1 GiB; entrada acima do teto é recusada antes do spawn. Isso é supervisão local, não isolamento contra código hostil no mesmo UID.

- Solver F39: Z3 `4.13.4.0` do lock, `random_seed=0`, `rlimit=1000000`, `timeout=3000` ms por consulta (decisão medida registrada no relatório da fase: 200000 abria `UNKNOWN` na reserva). `UNKNOWN`/limite nunca vira `PROVED` (`INCONCLUSIVE` honesto).

- O corpus reproduzível fica em `tests/fixtures/f38_f39/f39/` e roda com `python -B scripts/f39_replay.py --corpus tests/fixtures/f38_f39/f39 --json`. O replay exige os seis IDs canônicos, cada um exatamente uma vez, antes de comparar os sujeitos, as obrigações e os resultados.
