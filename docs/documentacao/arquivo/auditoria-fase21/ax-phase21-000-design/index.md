---
title: Fase 21 (AX-MERKLE-SEC) — Design e Mapa de Implementação
tier: archive
lang: pt
source: docs/project/auditoria-fase21/AX-PHASE21-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase21/ax-phase21-000-design/index.html
---

# Fase 21 (AX-MERKLE-SEC) — Design e Mapa de Implementação

Status: `READY_FOR_REAUDIT` ao final desta fase. Promoção para `CLOSED_VERIFIED` somente após validação por modelo externo (prompt em `PROMPT_VALIDACAO_F21.md`). Baseline: `a22b38e` (Fase 20 `CLOSED_VERIFIED` sobre `c89b6b7`).

## IDs alocados (AX-PLAN-001 §9/§10)

| ID | Defeito (evidência) | Correção |
| --- | --- | --- |
| P0-13 | Hash do chamador não inclui o corpo do callee: trocar `#a`/`#b` mantém `#c` e a chave de cache | Hash de programa transitivo: cada nó liga os `#h3_` dos callees (CALL/SPAWN/MAP/FILTER/FOLD/PAR_MAP); chave de cache usa esses hashes |
| P0-14 | `canon()` apaga espaços dentro de literais string (`"a b"` = `"ab"`) | Canonização por segmentos: literais viram `Q<len>:<conteúdo>` (length-prefixed, bytes UTF-8); substituição de registradores e remoção de espaços só fora de strings; split de operandos comutativos respeita quotes |
| P0-15 | Cache executava `.so` pré-plantado | Já fechado na Rodada 3 da F20 (HMAC de manifesto). Na F21: cache migra para `~/.cache/axiom0/v3` (0700, `O_NOFOLLOW`, cópia privada verificada antes do `dlopen`) |
| P0-16 | Cápsula publicada sem dependências; `#helper` do consumidor sequestra o import | Cápsula = fecho transitivo completo em L0v3; `link_program` renomeia nós importados com sufixo do hash (`#nome__h3_<12hex>`) e reescreve as referências internas e do consumidor |
| P0-17 | Hash não inclui a definição do `@cap` (allow/deny) | Hash de programa inclui as definições dos `@cap` referenciados pelo nó |
| P1-09 | Decoder L0v2 lava profile/tier/abi, aceita lixo, exceções não-`ValueError`, varint sem teto (DoS quadrático) | Decoder L0v3 endurecido: toda leitura limitada, profile/tier/domain/abi estritos, varint máx. 10 bytes, lixo final rejeitado, todo erro vira `LegacyFormatUnsupportedError`/`ValueError` |
| P1-10 | Raiz do grafo cega a `@cap`/prompt/symbol; proof-cache mantém `PROVED` velho do chamador | Raiz inclui hashes de programa dos nós + fingerprint de todos os decls (incl. prompt/modelo/fallback de `@infer`); proof-cache chaveado pelo hash de programa transitivo |
| P1-14 | Digest publicado de 48 bits (`[:12]`) | Identidade publicada `#h3_<32hex>` (128 bits) e pacote `#pkg3_<32hex>`; chave de cache `ax3_<32hex>` |

Incrementos v5.3 do plano: (a) PoC `#a/#b` na matriz (já existe, P0-13); (b) `compute_fill_merkle_hash` amarrado ao contrato completo do hole (PRE/POST/INV/DECREASES/TEST + IN/OUT/CAPS/BUDGET sem `Latency`); (c) `Latency<=` fora do hash canônico e digest publicado ≥128 bits.

## Formato L0v3 (`AX0\x03`)

- Magic `AX0\x03`, header `>I` len + SHA-256 do payload (mesmo framing v2).

- Payload: mesmo layout binário do v2 (ULEB128, opcodes u16), exceto o campo de hash por nó: 16 bytes do hash intrínseco `#h3_`.

- O decoder verifica, por nó, o hash intrínseco declarado; a ligação transitiva/caps é verificada na camada de programa (registry/cache/graph), que recalcula os hashes de programa sobre o artefato decodificado.

- Legado rejeitado na fronteira pública: `decode_l0_binary` aceita somente `AX0\x03`; `AX0\x01`/`AX0\x02` levantam `LegacyFormatUnsupportedError` (subclasse de `ValueError`). `encode_l0_binary`/`encode_l0_v2_binary` viram stubs que levantam o mesmo erro — nenhum caminho de produção escreve formato legado.

- Parser (`RE_MERKLE_REF`) aceita somente `#h3_<32hex>`/`#pkg3_<32hex>`.

## Camadas

- Intrínseco (`compute_node_merkle_hash`): conteúdo do nó isolado, canon string-safe, `BUDGET` sem `Latency`, digest `#h3_<32hex>`. É a identidade que o binário L0v3 carrega por nó e que o `axiom-native` (C11) reproduz bit a bit — paridade atualizada na F21.

- Programa (`compute_program_hashes_v3`): intrínseco + definições de `@cap` referenciados + `#h3_` transitivos de callees/holes + definições de `@extern`/`@infer`/`@type` referenciados. Ciclos usam marcador `CYCLE:<nome>` determinístico (sem recursão infinita).

- Cache (`merkle_cache.py`): chave `AX_CACHE_V3` sobre hashes de programa; diretório `~/.cache/axiom0/v3` 0700; segredo/manifesto com `O_NOFOLLOW`; `.so` copiado para arquivo privado 0600 no próprio cache-dir após verificar o HMAC sobre os bytes lidos, e só então `dlopen` (fecha o TOCTOU verificar-depois-abrir-por-caminho).

- Registry: pacote = programa completo em L0v3; cápsula = fecho transitivo do nó (nós alcançáveis + caps/tipos/externs/infers/holes/ fills referenciados). Assinatura Ed25519 opcional do pacote (`signing_key`/`signer_did` no `publish`), verificada contra `trust_roots.json` e `revocations.json` (`axiomc/trust_store.py`) quando a trust store está configurada; sem trust store, vale o modo local do operador (mesma semântica do `policy` não assinado da F20). `link_program` escopa nós importados por hash e reescreve referências.

- Graph (`graph_workspace.py`): raiz sobre hashes de programa + fingerprints de todos os decls; `compute_contract_fingerprint` de `@infer` passa a incluir modelo/prompt/fallback; proof-cache e `commit` chaveados pelo hash de programa transitivo.

## Paridade nativa (C11)

`native/axiom_native.c`: canon com literais `Q<len>:`, orçamento sem `Latency`, digest `#h3_` de 16 bytes, emissor L0 passa a escrever `AX0\x03` (flag `--v3`; `--v2` aceito como alias que emite v3). Limite declarado: ordenação comutativa com vírgula dentro de literal string em opcode comutativo segue a canon correta do Python; a paridade C desse caso específico fica para a Fase 22 (mesma classe do `UNSUPPORTED_IN_NATIVE_SUBSET`).

## Migração de testes (formato, sem enfraquecer asserções)

Suítes que usavam `encode_l0_binary`/`encode_l0_v2_binary`/`#h_` passam a L0v3 com as mesmas propriedades (roundtrip, tamper, alpha-equivalence): Fases 2, 7, 8, 9, 10, 12, 14, 15, 16 e o teste P2-06 da Fase 18 (reconstruído como blob v3 hostil). CLI/MCP: `transcode --to l0v3` (substitui `l0v2`; `l0` passa a emitir v3). Na matriz congelada, somente os `@expectedFailure` de P0-13/14/16/17 são removidos.

## Critério de aceite da fase

- Matriz P0-13/14/15/16/17 verde sem `expectedFailure` (P0-15 já verde).

- Suíte nova `test_phase21_merkle_sec_suite.py` verde (P1-09/10/14, fill-contract, `Latency` fora do hash, assinatura/trust/revogação, golden vectors `tests/golden/l0v3/`).

- Suíte completa sem regressão nova (falha operacional conhecida do veredito da F20 — latência em `/mnt/c` — não se aplica em ext4).

- Relatório `AX-PHASE21-001_RELATORIO.md` com mapa ID → teste e números brutos; status final `READY_FOR_REAUDIT`.
