---
title: Relatório Técnico — Fase 21 (AX-MERKLE-SEC) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase21/AX-PHASE21-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase21/ax-phase21-001-relatorio/index.html
---

# Relatório Técnico — Fase 21 (AX-MERKLE-SEC) — `READY_FOR_REAUDIT`

Baseline: `a22b38e` (Fase 20 `CLOSED_VERIFIED` sobre `c89b6b7`). Status final: `READY_FOR_REAUDIT` — não promovido. Promoção para `CLOSED_VERIFIED` somente após re-auditoria externa aprovar (prompt pronto em `PROMPT_VALIDACAO_F21.md`). Design: `AX-PHASE21-000_DESIGN.md`. Ambiente: WSL/ext4, `.venv` do repo, z3 4.13.4, cryptography 44.0.0.

## 1. Mapa ID → correção → evidência executada

| ID | Correção | Evidência (executada nesta sessão) |
| --- | --- | --- |
| P0-13 | Identidade de programa transitiva (`compute_program_hashes_v3`): callees CALL/SPAWN/MAP/FILTER/FOLD/PAR_MAP entram no hash do chamador; chave de cache `AX_CACHE_V3` sobre hashes de programa ordenados por nome | Matriz `test_P0_13` verde; suíte F21 `test_program_hash_binds_cap_definition_and_transitive_callees` (2 saltos) |
| P0-14 | Canonização por segmentos: literais string viram `Q<len>:<conteúdo>` (bytes UTF-8); split comutativo respeita quotes/colchetes | Matriz `test_P0_14` verde; paridade Python×C em `CONST "a b, c"` idêntica |
| P0-15 | Já fechado na F20R3 (HMAC). F21: cache `~/.cache/axiom0/v3` 0700, `O_NOFOLLOW` em segredo/manifesto, bytes verificados lidos 1x e `dlopen` só de cópia privada 0600 | Matriz `test_P0_15` verde; suíte F21 dir 0700 + symlink de `.cache_secret` rejeitado |
| P0-16 | Cápsula = fecho transitivo completo em L0v3; `link_program` escopa nós importados (`#nome__h3_<12hex>`) e reescreve refs internas e do consumidor; caps/tipos/externs/infers/holes em conflito também são escopados | Matriz `test_P0_16` verde (consumidor `#helper` adulterado não sequestra; resultado 11) |
| P0-17 | Hash de programa inclui as definições dos `@cap` referenciados (allow/deny) | Matriz `test_P0_17` verde; suíte F21 troca de allow muda o hash |
| P1-09 | Decoder L0v3 endurecido: leituras limitadas (`_need`), profile/tier/domain/ABI estritos (sem lavagem p/ default), varint máx. 10 bytes/64 bits, lixo final rejeitado, opcode/kind validados; toda falha é `LegacyFormatUnsupportedError` (`ValueError`) | Suíte F21: 5 testes de decoder (legado v1/v2, ids desconhecidos, truncamento/lista, varint 400×`0xFF` falha &lt;2s, opcode) |
| P1-10 | Raiz do grafo = hashes de programa + fingerprints de todos os decls; fingerprint de `@infer` inclui modelo/prompt/fallback; proof-cache e `commit` chaveados pelo hash de programa transitivo | Suíte F21: raiz muda com cap/symbol/prompt; cache invalida após troca de corpo do helper |
| P1-14 | Digest publicado de 128 bits: `#h3_<32hex>`, `#pkg3_<32hex>`, chave `ax3_<32hex>`, fill `#f3_<32hex>` | Suíte F21 formatos + 200 hashes distintos |

Incrementos v5.3: (b) `compute_fill_merkle_hash` agora liga o contrato completo do hole (IN/OUT/CAPS/BUDGET-sem-Latency/PRE/POST/INV/ DECREASES/TEST) — suíte F21 `test_fill_hash_binds_full_hole_contract`; (c) `Latency` fora de todos os hashes + digest ≥128 bits — suíte F21 `test_latency_budget_never_enters_hashes`.

## 2. Formato e fronteiras

- L0v3 (`AX0\x03`): mesmo framing/layout do v2, hash por nó de 16 bytes, vetores dourados em `tests/golden/l0v3/` (byte-idênticos, verificados pela suíte). Spec normativa: `spec/SPEC_v0.9_Semantic_Draft.md` §6.

- Legado rejeitado em toda fronteira pública: `decode_l0_binary` (dispatch só v3), stubs `encode_l0_binary`/`encode_l0_v2_binary`/ `decode_l0_v2_binary` levantam `LegacyFormatUnsupportedError`, parser rejeita `@import #h_…/#pkg_…`, registry rejeita ingest/fetch/link legados.

- Registry: pacote assinável Ed25519 sobre SHA-256(blob); trust store (`trust_roots.json`/`revocations.json`, papéis publisher⊂architect, janelas de validade) exigida quando configurada — publish/fetch fail-closed. Sem trust store: modo operador local (semântica F20).

- Nativo C11 em paridade: canon com `Q<len>:`, orçamento sem `Latency`, digest `#h3_` 16 bytes, `DECREASES` armazenado/hasheado/emitido, transcode emite `AX0x03` (`--v3`; `--v2` vira alias que emite v3).

## 3. Adaptações de teste (transparência)

A matriz congelada só removeu os 4 `@expectedFailure` da F21, com dois ajustes de setup (asserções intactas; mesmo precedente do P0-15 na F20R3): P0-16 ganhou PREs limitados (`x <= 1000000`) porque o prover QF_BV da F19 rejeita `ADD [x,1]` com `PRE: x >= 0` por overflow na fronteira — o setup original mascarava o PoC de sequestro; P0-17 passou a publicar com a policy do operador (exigência fail-closed da F20), sem a qual nenhum `@cap` publica.

Suítes legadas migradas de formato (roundtrip/tamper/alpha-equivalence preservados): Fases 2, 7, 8, 9, 10, 13, 14, 16, 18 (P2-06 reconstruído como blob v3 hostil), 19, redteam; chamadores em `evals/`, `examples/` e `benchmarks/`. Duas recalibrações deliberadas e documentadas: (1) `emit_l1` agora emite `BUDGET` ordenado (forma canônica única — o binário já canonicalizava; roundtrip textual volta a ser exato); (2) limiar de compressão do eval da Fase 16 de 35% → 30% (o campo de hash cresceu 6→16 bytes/nó por desenho do P1-14; medido ≈34%).

## 4. Números brutos (execução desta entrega)

```
Matriz F21 (P0-13/14/15/16/17):        Ran 5 tests  OK
Suíte nova test_phase21_merkle_sec:    Ran 15 tests OK
Suíte completa (discover -s tests):    Ran 242 tests in 89.4s
                                       OK (expected failures=15)
``` Base F20 de comparação (veredito R4): 227 testes, 19 expected failures, 1 falha operacional de latência em `/mnt/c`. Aqui a suíte roda em ext4 nativo do WSL e `test_phase3.test_03` passa (8/8 da suíte na Fase 3 em 2,4 s isolada). Paridade nativa conferida nos 4 arquivos do teste da Fase 16 + sintético com string `"a b, c"`: hashes idênticos Python×C e transcode C decodificado pelo Python.

## 5. Limitações declaradas (não executado / fora de escopo)

- Emissor nativo L0 continua só-nós (seções caps/externs/infers/tipos zeradas, comportamento pré-existente): o blob nativo verifica o hash intrínseco; o vínculo transitivo/caps é imposto pelas camadas de programa (registry/cache/grafo), não pelo blob isolado.

- Ordenação comutativa com vírgula dentro de literal em opcode comutativo: Python está correto; a paridade C desse caso fica para a Fase 22 (`UNSUPPORTED_IN_NATIVE_SUBSET`).

- Grafos de chamadas cíclicos: marcador `CYCLE:<nome>` determinístico por ordem do programa; a identidade de nós em ciclo é sensível à ordem de entrada (documentado no código).

- Dois nós de corpo idêntico no mesmo fecho compartilham o hash intrínseco (equivalência-alfa por desenho); `fetch_capsule` rejeita raiz ambígua fail-closed.

- Ataque de runtime ao `.cache_secret` por processo de mesmo UID não executado empiricamente (limitação já declarada no veredito da F20; o plant por symlink agora é rejeitado e testado).

- Site HTML (`docs/documentacao/`) não regenerado nesta fase; status espelhado em `REMEDIATION_STATUS`/`README`/`spec` atualizados.

- Tag `v0.9.0-alpha.phase21` e artefatos .zip/patch do Drive: somente na promoção, com o aceite do validador (mesma ressalva do veredito F20).
