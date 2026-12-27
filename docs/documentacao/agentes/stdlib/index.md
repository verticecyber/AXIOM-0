---
title: Biblioteca mínima (F42) — manual
tier: normative
lang: pt
source: docs/stdlib.md
html: documentacao/agentes/stdlib/index.html
---

# Biblioteca mínima (F42) — manual

Cinco componentes consumidos pelo exemplo de lote instalado, com um contrato público por operação. Cápsulas puras em `axiomc/data/stdlib_*.ax` (distribuídas no wheel) executam a aritmética provada; o estado mutável vive em `axiomc/stdlib_runtime.py` (adaptador local, testado na fronteira). Erros são categorias locais da biblioteca: `BOUNDS`, `STALE_SLICE`, `FULL`, `EMPTY`, `NOT_FOUND`, `INVALID_DECIMAL`, `OVERFLOW` — nenhuma recusa altera o estado observável nem consome posição na fila/mapa.

Ordem de validação em toda operação: (1) tipo (`bool` não é inteiro); (2) domínio (`BOUNDS`/`INVALID_DECIMAL`); (3) estado (`STALE_SLICE`/`FULL`/`EMPTY`/`NOT_FOUND`); (4) cápsula pura quando existe; (5) faixa do resultado (`OVERFLOW` no decimal).

## Catálogo

Custo = orçamento `Steps` da cápsula executada; alvo `oracle` = prova F39 pela CLI do oráculo local, `C11`/`Wasm` = smoke de execução do mesmo perfil puro.

| Função | PRE | POST / resultado | Erro | Custo | Alvo |
| --- | --- | --- | --- | --- | --- |
| `BytesOwner(data)` | `len(data) <= 32` | dono imutável criado | `BOUNDS` | cópia ≤32 | adaptador |
| `owner.view(offset,length)` | vivo; `0<=offset<=32`, `0<=length<=32` | vista válida sse `offset+length<=len(dono)` | `STALE_SLICE`,`BOUNDS` | `slice_range` Steps≤32 | oracle |
| `slice.read(i)` / `slice.bytes()` | dono vivo; `0<=i<length` | byte/bytes da vista (sem cópia até `bytes()`) | `STALE_SLICE`,`BOUNDS` | O(1)/O(length) | adaptador |
| `owner.release()` | — | dono liberado; vistas viram `STALE_SLICE` | — | O(1) | adaptador |
| `Buffer.append(data)` | `len(data)<=32` | `used+added<=32` acrescenta; senão recusa intacto | `FULL`,`BOUNDS` | `buffer_advance` Steps≤32 | oracle |
| `Queue.push(key,cents)` | tipos inteiros, `cents` int64 | `count<8` enfileira na cauda circular | `FULL`,`BOUNDS`,`OVERFLOW` | `queue_push` Steps≤32 | oracle |
| `Queue.pop()` | `count>0` | FIFO estrito com wrap (head+1 mod 8) | `EMPTY` | `queue_pop` Steps≤32 | oracle |
| `FixedMap.get(key)` | `0<=key<=2147483647` | valor ou ausência tipada | `NOT_FOUND`,`BOUNDS` | busca ≤8 | adaptador |
| `FixedMap.put(key,cents)` | idem; `cents` int64 | ocupa/atualiza; 9ª chave recusa sem expulsão | `FULL`,`BOUNDS`,`OVERFLOW` | ≤8 | adaptador |
| `parse_cents(text)` | gramática `-?(0\|[1-9][0-9]*)\.[0-9]{2}` | centavos int64; `-0.00` recusado | `INVALID_DECIMAL` | O(len) | adaptador |
| `format_cents(v)` | `v` int64 | texto canônico escala 2 | `INVALID_DECIMAL`,`OVERFLOW` | O(dígitos) | adaptador |
| `dec_add(a,b)`/`dec_sub(a,b)` | operandos int64; formal: `|a|,|b|<=4·10¹⁸` | `a±b` se cabe em int64 | `OVERFLOW`,`INVALID_DECIMAL` | cápsula Steps≤32 no domínio formal | oracle |

Faixa vazia no fim (`offset == len`, `length == 0`) é vista válida; índice fora dela é `BOUNDS`. Soma de índices nunca é calculada antes de provar que cabe: `slice_range`/`buffer_advance` rejeitam por subtração do restante (`capacity-offset`) antes de somar. Decimal: sem sinal `+`, whitespace, expoente, float ou arredondamento; overflow recusa sem alterar o acumulado do chamador.

## Exemplo consumidor

`python -m axiomc.stdlib_example <arquivo>` lê linhas ASCII `key,decimal\n` por chunks de 32 bytes no `Buffer`, lê vistas `SliceView` do dono de cada chunk, enfileira `(key, cents)` na `Queue` circular (drenando-a ao encher, em FIFO), consolida no `FixedMap` com `dec_add` e imprime chaves ordenadas e o total:

```
1 = 2.00
2 = -0.20
total = 1.80
```

Linha malformada ou decimal inválido aborta com o código em stderr (ex.: `error: INVALID_DECIMAL`), saída vazia em stdout e rc 2 — nenhum total parcial é apresentado como sucesso. Sem rede e sem armazenamento permanente; a resolução do pacote/lock segue o caminho F40 normal do consumidor.

## Classes de evidência

Formais (cápsulas provadas pelo verificador F39, recibos vinculados à consulta real): faixa numérica de slice, avanço de comprimento do buffer, transição de índices/contagem da fila e aritmética decimal no domínio formal. Testadas na fronteira: vida útil do dono/`STALE_SLICE`, conteúdo efetivamente acumulado, operações do mapa no adaptador, execução instalada/OCI e instalação. Pós-condição falsa é refutada com testemunha pelo oráculo; entrada fora da PRE é recusada pelo runtime antes da chamada à cápsula. `UNKNOWN` ou prova vacuosa não aprovam alegação formal obrigatória.
