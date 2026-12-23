---
title: Relatório corretivo 6 — Fase 26 (bloqueadores BF26-R5-LUNA-01/02/03 + BF26-R5-PEER-01)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-007_RELATORIO_CORRETIVO6.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-007-relatorio-corretivo6/index.html
---

# Relatório corretivo 6 — Fase 26 (bloqueadores BF26-R5-LUNA-01/02/03 + BF26-R5-PEER-01)

Baseline: `8d73bd7` (correção R5). Pareceres: Luna (`AX-PHASE26-REAUDIT_8D73BD7.md`) e peer Muse (`VEREDITO_F26_PEER_R5.md`), ambos arquivados integrais neste diretório — ambos REPROVADOS. Status público sincronizado: correção R5 publicada em `8d73bd7`; re-auditorias duplas reprovadas (BF26-R2-01 dinâmico, BF26-R3-02 C, BF26-R4-01 continuação C, BF26-R4-02 docs gerada, BF26-R5-LUNA-01 stringificação C, BF26-R5-LUNA-02 macro via include, BF26-R5-LUNA-03 PLAN §11, BF26-R5-PEER-01 formas constantes novas); rodada corretiva 6 em curso; `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## Bloqueadores reproduzidos → correção → trava

| ID | Reprodução (pré-correção, sobre `8d73bd7`) | Correção | Teste que trava |
| --- | --- | --- | --- |
| BF26-R5-LUNA-01 (Luna + peer) | `#define STR_RAW(x) #x` + `#define STR(x) STR_RAW(x)`, `puts(STR(PROVED))` compila e imprime `PROVED`; coletor sem sítio. Confirmado também: digraph `%:`, stringificação com concatenação `X(PRO) "VED"`, indireta via macro `STR(TOK)`, paste+stringificação `STR(CAT(PRO,VED))` — todos compilam/imprimem `PROVED` com coletor vazio | Rejeição conservadora: qualquer corpo de `#define` com stringificação (`#param` ou digraph `%:` como stringificação; `##`/`%:%:` puros excluídos do padrão) registra sítio `<C_MACRO_STRINGIFY>` na definição, sem tentar expandir. O coletor não precisa simular o pré-processador para `#` — a construção é proibida por construção do gate | `test_sweep_dynamic_forms_detected` seção C: probes `probe_str.c` (direto+indireto), `probe_strcat.c`, `probe_strdigraph.c`, `probe_strpaste.c` compilados imprimindo `PROVED` e exigindo o marcador |
| BF26-R5-LUNA-02 (Luna + peer) | `#define AX_STATUS "PRO" "VED"` em `macro.h`, `puts(AX_STATUS)` em `macro_use.c`: compila/imprime `PROVED`; sítio só na definição (`.h`), zero no uso (`.c`). Include aninhado `.h→.h→.c` idem | Resolução de includes entre aspas (recursiva, com guarda de ciclos) pré-semeando a tabela de macros de cada arquivo a partir dos headers incluídos (valores literais concatenados + alias macro→macro); usos registram sítio no arquivo consumidor, definição segue registrada no header. Regex de `#define` corrigidos para espaços na mesma linha (o `\s+` anterior capturava a linha seguinte — falso positivo em guards vazios) | Mesma seção C: assert de sítio em `probe_macro.c` (uso direto) e `probe_nested.c` (uso via include aninhado), ambos compilados |
| BF26-R5-PEER-01 (peer) | 7 formas Python constantes executam `PROVED` com coletor vazio, fora do resíduo declarado: `base64.b64decode("UFJPVkVE")`, `codecs.decode(b"\x50ROVED", "unicode_escape")`, unpack `a,b="PRO","VED"`, walrus `(s:="PRO")+"VED"`, `(0x50524F564544).to_bytes(6,"big")`, `"".join("PRO VED".split())`, `s="PRO"; s+="VED"` | Opção (a) completa (ver justificativa abaixo): (i) folding estendido por semântica de linguagem — unpack, walrus, augassign com registro no ponto de construção, comprehensions sobre iteráveis dobrados, IfExp/BoolOp sobre testes dobrados, simulação limitada de `for` sobre iterável dobrado e de `while` com teste dobrado, métodos str `split`/família, `int.to_bytes`, `codecs` `unicode_escape`/`base64`/`hex`, `base64`/`binascii`/`zlib`/`re.sub` sobre constantes dobradas; (ii) proibição provada — expressão de string fechada-constante (folhas todas constantes/nomes ligados por constante/papéis de módulo) fora da whitelist, em posição de emissão (return/assign/annassign/augassign/yield/expressão), registra sítio `<UNFOLDED_CLOSED_STRING_EXPR:<kind>>` sem adivinhar valor: transform novo nomeado falha o gate em vez de escapar. Ocorrências legítimas pré-existentes (48) foram auditadas uma a uma e allowlistadas por ocorrência com justificativa no inventário | Mesma definição consolidada: 30 formas Python executadas (19 anteriores + 7 do parecer + comprehension + for-acúmulo + 2 com alias de módulo exercitando a proibição) e exigindo sítio (`PROVED` dobrado ou marcador) por forma; probes C R5 acima |
| BF26-R5-LUNA-03 (Luna + peer) | PLAN §11 (linha 274) ainda declarava `docs/documentacao/` "permanece atrasada", fora de exposição, regeneração na entrega READY_FOR_REAUDIT — contradizendo a regeneração R5 com gate byte a byte verde; a mensagem do commit R5 afirmava que a declaração fora substituída (não foi) — claim falsa de commit registrada como defeito de governança | Substituída somente a disposição superada do §11 pelo estado factual (árvore regenerada na R5 `8d73bd7`, regenerada a cada entrega corretiva, igualdade byte a byte gateada; divergência corrige-se nas fontes); árvore reconstruída pelo builder oficial e igualdade reexecutada (gate verde). A mensagem deste commit foi conferida item a item contra o diff antes do push | `test_generated_docs_match_builder_output` (igualdade executada) + leitura do §11 |

Caminho escolhido (BF26-R5-PEER-01): opção (a) completa, sem meio-termo. Justificativa: a opção (b) — centralização tipada dos estados reservados — exigiria refatorar todas as superfícies emissoras para um enum central, mas sozinha não fecha o gate contra construção constante nova fora do ponto central (um arquivo novo sob `axiomc/**` continuaria capaz de montar o token por transformação constante sem passar pelo enum); o sweep precisaria, de qualquer forma, da mesma proibição sobre expressões fechadas fora da whitelist. A opção (a) fecha a família nos dois lados: o que é dobrável registra o valor `PROVED`; o que não é dobrável mas é fechado-constante em posição de emissão reprova por construção (marcador), sem adivinhação. Os 48 marcadores legítimos allowlistados são todos expressões auditadas que não constroem status de tier (serialização JSON, packing ELF/wire, digests, paths, lookups de ambiente, construção de solvers `z3`, parse de headers/decoders binários, mint de identificadores) — cada um com justificativa por ocorrência no inventário.

Resíduo declarado (inalterado onde já declarado; novo nomeado onde esta rodada delimita):

- Python: composição a partir de valores não-constantes — parâmetros, estado entre chamadas/fronteiras de módulo, atributos de objetos, loops cujo teste não dobra, callees definidos localmente (cujos corpos são varridos separadamente). Expressão fechada-constante fora da whitelist não é mais resíduo: é proibida e registrada.

- C: token-pasting `##`/`%:%:` sem stringificação, composição char-a-char, includes condicionais (`#ifdef`) ou computados — inalterados como declarados nas rodadas anteriores. Includes entre aspas diretos/aninhados e stringificação (qualquer forma) estão cobertos.

- Forma constante nova descoberta pelos validadores, dentro do escopo acima, reprova a rodada de novo.

## Correções obrigatórias (regra do dono) — item a item

| # | Exigência | Reprodução (pré-correção) | Correção | Trava |
| --- | --- | --- | --- | --- |
| 1 | `STATUS_LINE` enumerar BF26-R4-01 e BF26-R4-02 | `grep BF26 scripts/build_documentacao.py` → apenas `BF26-R2-01`, `BF26-R3-02` | `STATUS_LINE` reescrita enumerando BF26-R2-01, BF26-R3-02, BF26-R4-01, BF26-R4-02, BF26-R5-LUNA-01/02/03 e BF26-R5-PEER-01; banner regenerado em toda a árvore | Gate de igualdade de docs + leitura do banner regenerado |
| 2 | Mutações UCN `\u`/`\U` travadas | `grep` sem ocorrência de mutação UCN na suíte consolidada (probes manuais do Luna detectavam, sem trava) | Probe `probe_ucn.c` (`\u0050ROVED`, `\U00000050ROVED`) compilado na definição consolidada, exigindo sítio e saída `PROVED` | `test_sweep_dynamic_forms_detected` seção C |
| 3 | Gate de docs sem skip silencioso | `test_generated_docs_match_builder_output` pulava com `mkdocs unavailable`; `mkdocs` ausente do `requirements.lock` (0 ocorrências) | (i) Cadeia completa do mkdocs-material (28 pacotes, versões do ambiente) adicionada ao `requirements.lock` com hashes sha256 (cp312+cp314 onde diferem), instalação verificada do zero com `pip install --require-hashes` em venv novo; (ii) o teste falha (não pula) sem mkdocs — quem instala só o lock executa o gate anunciado | `test_generated_docs_match_builder_output` executado a partir da instalação do lock; ausência de mkdocs = FAIL nomeado |

## Não reaberto (aprovado pelos dois validadores na R5)

19 formas Python declaradas; C adjacente, continuação de linha, `.h`, hex/octal; duplicação de `test_sweep_dynamic_forms_detected` removida (1 definição — conferido por grep, segue única com 30 formas); igualdade docs byte a byte; claims sincronizados; resíduos declarados (Python não-constante, C `##` puro, char-array) seguem declarados nos termos acima.

## Pareceres arquivados

Integrais em `docs/project/auditoria-fase26/`: `AX-PHASE26-REAUDIT_8D73BD7.md` (Luna R5) e `VEREDITO_F26_PEER_R5.md` (peer Muse R5), copiados dos arquivos recebidos. Nenhum parecer corretivo adicional foi recebido como arquivo nesta rodada para além desses dois.

## Números brutos (execução desta entrega)

Ambiente: Python 3.14 (`.venv` do projeto), gcc 15.2.0, Node ausente neste ambiente, mkdocs 1.6.1 (venv do projeto e venv só-lock). Nenhum número abaixo foi inferido de outra execução.

| Execução | Resultado bruto |
| --- | --- |
| Suíte F26 (`test_phase26_tier_fidelity_suite`) | 32 testes, OK, 0 skipped |
| Suíte completa (`discover -s tests`) | 345 testes, OK, 1 skipped — skip ID `test_playground_detector_generic_and_executable` (Node ausente: o JS do playground não foi executado aqui; condição declarada, não verde incondicional) |
| F24+F26 sob `-W error::ResourceWarning` | 46 testes, OK, 0 `ResourceWarning` |
| Builder oficial (`scripts/build_documentacao.py`, mkdocs strict) | rc=0 — 172 páginas-fonte, 217 arquivos gerados |
| Gate de igualdade docs (builder × árvore commitada) | OK na suíte; OK também no venv só-lock (`pip install --require-hashes -r requirements.lock` rc=0 do zero, gate executado sem skip); sem mkdocs o gate FALHA com mensagem nomeada (verificado ocultando o pacote e restaurando) — nunca pula |
| Varredura PROVED (inventário exato) | 108 sítios = 60 anteriores + 48 novos (47 marcadores `<UNFOLDED_CLOSED_STRING_EXPR:...>` allowlistados com justificativa por ocorrência + 1 literal `"Unsupported opcode '>' under TIER: SMT_PROVED"` agora dobrado via f-string); 0 inesperados, 0 faltantes |
| Reproduções pré-correção (sobre `8d73bd7`) | 7/7 formas Python do parecer executam `PROVED` com 0 sítios; C: stringificação direta/digraph/paste+stringificação/concatenação e macro via include/aninhado compilam e imprimem `PROVED` com sítio apenas na definição (`.h`) e nenhum no uso (`.c`) |

Estado de entrega: Fase 26 `READY_FOR_REAUDIT` sobre esta correção; `CLOSED_VERIFIED` vedado até correção e reexecução independente dos dois validadores; Fase 27 PLANNED (herda guard/status/campos sem redefini-los). Nada foi promovido pelo executor. Prompt de validação atualizado com adendo da rodada 6 (`PROMPT_VALIDACAO_F26.md`).
