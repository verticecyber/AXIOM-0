---
title: Veredito peer — Fase 26, rodada corretiva 5 (HEAD 8d73bd7)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R5.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r5/index.html
---

# Veredito peer — Fase 26, rodada corretiva 5 (HEAD 8d73bd7)

REPROVADA. Os três bloqueadores do Luna confirmados por reexecução própria, mais formas constantes novas escapando em Python e C fora do resíduo declarado. Fase 26 segue `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

Ambiente: clone limpo `8d73bd7f087a756e31e76e836bf4c96523720697`, venv zerado `--require-hashes`, z3 4.13.4, gcc 13.3.0, Node v24.22.1 presente, mkdocs-material instalado à parte para o gate de docs. Nada editado nem commitado no repo; árvore limpa ao final.

## Bloqueadores do Luna — confirmados

- BF26-R5-LUNA-01 (stringificação C): `#define STR(x) STR_RAW(x)` com `#x`, `puts(STR(PROVED))` compilou, imprimiu `PROVED`, coletor `sites=set()`. Confirmado.

- BF26-R5-LUNA-02 (macro .h usada em .c): definição inventariada em `macro.h`, uso em `macro_use.c` com zero sítios. Confirmado — tabelas por arquivo, include não propagado.

- BF26-R5-LUNA-03 (PLAN §11): texto na linha 274 do AX-PLAN-001 ainda diz que `docs/documentacao/` "permanece atrasada", fora de exposição, regeneração na entrega READY_FOR_REAUDIT. A mensagem do commit R5 afirma que a declaração foi substituída pelo gate de igualdade — não foi. Confirmado, com claim de commit falsa.

## Bloqueador novo — BF26-R5-PEER-01: formas constantes novas escapam

PoCs próprios executados (imprimem `PROVED`, coletor vazio), fora do resíduo declarado (Python não-constante entre fronteiras; C `##` e char-array):

- C: stringificação com concatenação `X(PRO) "VED"`; stringificação indireta via macro `X(TOK)` com `#define TOK PROVED`; digraph `%:` como stringificação; paste+stringificação `X(CAT(PRO,VED))`. Include aninhado `.h→.h→.c`: definição inventariada, uso não (mesma família do LUNA-02).

- Python: `base64.b64decode("UFJPVkVE")`; `codecs.decode(r"\x50...","unicode_escape")`; desempacotamento `a,b="PRO","VED"; a+b`; walrus `(s:="PRO")+"VED"`; `(0x50524f564544).to_bytes(6,"big").decode()`; `"".join("PRO VED".split())`; `s="PRO"; s+="VED"` (augassign — propagação local não cobre `+=`).

Pela regra registrada, forma constante nova descoberta pelos validadores reprova a rodada. O whack-a-mole continua: whitelist fechada sem proibição provada para o fora-da-whitelist em posição de emissão. Correção exigida segue a opção (a) completa da R4 — folding genérico com proibição provada — ou (b) centralização tipada. Para C, scan sensível a pré-processador (stringificação, digraph, include) ou reprovação conservadora de construção não suportada que possa produzir o token.

## Correções obrigatórias (sem exceção)

- STATUS_LINE do builder não enumera BF26-R4-01/02 (só BF26-R2-01 e BF26-R3-02). Superfície: `scripts/build_documentacao.py`. Checagem: banner regenerado listando os IDs das reprovações.

- Escapes UCN `\u`/`\U` funcionam mas sem mutação travada na suíte (grep sem ocorrência). Superfície: suíte F26. Checagem: mutações UCN compiladas na definição consolidada.

- Gate de docs pula silencioso sem mkdocs (`skipped 'mkdocs unavailable'`) e mkdocs não está no `requirements.lock` — quem instala só o lock não executa o gate que a R5 anuncia. Superfície: lock/extra docs ou skip como falha. Checagem: gate executado a partir da instalação declarada, sem skip.

## Aprovado nesta rodada

19 formas Python declaradas detectadas; C adjacente, continuação de linha, `.h`, hex/octal; duplicação do teste removida (1 definição); igualdade docs byte a byte executada e verde aqui com mkdocs instalado; claims README/REMEDIATION sincronizados (R5 em curso, promoção barrada); formas minhas que já detectam: join(map(chr)), format spec, f-string expr, condicional, dict/list lookup, star unpack, bytes([...]).decode, translate com maketrans, partition, center/strip, casefold/upper, swapcase, removeprefix, lambda, class attr, default arg, global, for-accum, import de constante, wide/u8 string, macro redefinida.

## Números brutos

- F26 isolada: 32 testes OK, 0 skipped (com Node e mkdocs). Sem mkdocs: 32 OK, 1 skipped (gate de docs).

- Completa COM Node: 345 testes descobertos, OK, 1 skipped (o skip foi o gate de docs sem mkdocs naquela corrida; JS do playground executou com Node, sem skip). Gate de docs reexecutado isolado com mkdocs: OK.

- Resíduos declarados não reabertos: Python não-constante, C `##`, char-array (reproduzido, declarado).
