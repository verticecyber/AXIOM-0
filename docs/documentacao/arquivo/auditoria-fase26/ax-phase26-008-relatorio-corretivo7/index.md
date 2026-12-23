---
title: Relatório corretivo 7 — Fase 26 (centralização tipada; bloqueadores BF26-R6-LUNA-01/02/03 + BF26-R6-PEER-01)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-008_RELATORIO_CORRETIVO7.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-008-relatorio-corretivo7/index.html
---

# Relatório corretivo 7 — Fase 26 (centralização tipada; bloqueadores BF26-R6-LUNA-01/02/03 + BF26-R6-PEER-01)

Baseline: `6fb8975` (correção R6). Pareceres: Luna (`AX-PHASE26-REAUDIT_6FB8975.md`) e peer Muse (`VEREDITO_F26_PEER_R6.md`), ambos arquivados integrais neste diretório — ambos REPROVADOS. O diagnóstico dos dois é o mesmo e é estrutural: seis rodadas fecharam exatamente as formas apontadas e a seguinte achou a próxima indireção, porque enumerar formas de construir `PROVED` em Python/C é indecidível na prática, enquanto quem pode emitir status reservado é decidível por construção. Esta rodada executa a correção estrutural exigida, sem alternativa da opção (a) como mecanismo: a proibição fechada-constante permanece apenas como defesa secundária declarada para arquivos-rogue, nunca como alegação de completude. Status público sincronizado: correção R6 publicada em `6fb8975`; re-auditorias duplas reprovadas (BF26-R2-01 … BF26-R5-PEER-01, BF26-R6-LUNA-01/02/03, BF26-R6-PEER-01); rodada corretiva 7 em curso (centralização tipada em `axiomc/tiers.py`); `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## A correção estrutural

Ponto central único — novo módulo `axiomc/tiers.py`:

- `DeclaredTier` (StrEnum fechado: `SMT_PROVED`, `FUZZ_BOUNDED`, `FUZZ_100K`, `RUNTIME_CHECKED`), `VerdictStatus` (StrEnum fechado com todos os status emitidos/comparados: `PROVED`, `EQUIV_PROVED`, `SYNTHESIZED_PROVED`, `APPLIED_*`, `OPEN_*`, `PUBLISHED_*`, agregados `VERIFIED_*`/`RUNTIME_GUARDED`, `FUZZ_BOUNDED_5K_OK`, `PARTIAL_REJECTED`, `NO_OUTPUT_PROPERTY`, `UNKNOWN_TIMEOUT`, `REJECTED*`, …) e `AssuranceKind` (`formal`/`bounded_sampling`/`runtime_check`/`mixed`).

- `ACCEPTED_VERDICTS` definido no centro (`smt_verifier` o importa; identidade conferida em teste).

- Nascimentos formais gated por evidência: `SmtEvidence` + `attest_smt_proof` (mintado só nos pontos-sat do verificador), `formal_verdict`/`formal_equiv_verdict` (levantam sem evidência ou com 0 obrigações) e `derived_formal_status` (exige base formal). Aplicado nos nascimentos reais: `verify_node_smt`, `verify_equivalence`, `aggregate_verdict` (formal), `multi_theory` (QF_BV e tensor), `synth` (`SYNTHESIZED_PROVED`), graph (`APPLIED_PROVED` derivado).

- Superfícies MCP, registry, graph, LSP, swarm, synth, CLI, lens, ir, codegen e native consomem membros — nenhum monta status reservado por string. Membros são `str` (StrEnum): formato de fio, JSON e igualdade com strings são idênticos. No C nativo, o token vive nos macros centrais `AX_TIER_SMT_PROVED`/ `AX_TIER_FUZZ_100K`/`AX_TIER_RUNTIME_CHECKED`/`AX_STATUS_REJECTED` de `axiom_native.c` (as duas cópias — `native/` e `axiomc/data/` — permanecem byte-idênticas entre si).

Sweep reduzido ao decidível (coletor reescrito, sem folding):

- Inventário do centro por ocorrência — literais de valor reservado em `tiers.py` (e macros/usos centrais no C), cada um com justificativa no inventário exato.

- Varredura lexical fora do centro — literal Python/C de valor reservado inteiro, substring de valor `PROVED`-family em literal de linha única, e fragmentos literais (BinOp/JoinedStr/concat C) que juntam exatamente a um valor reservado. Menções em prosa multilinha (docstrings, relatórios delta, nomes de stage como `MISSING_POST_SMT_PROVED`) não são valores de status e ficam fora da regra de forma declarada.

- Construções banidas nomeadas em qualquer posição sob `axiomc/**`: builtin `exec`/`eval`/`compile`/`__import__`, `getattr` dinâmico sobre módulo (primeiro argumento módulo + atributo não-literal), stringificação C (`#param`/digraph `%:`) com comentários normalizados antes da busca, e invocações de macro function-like/variádica cuja substituição de argumentos produz literal reservado (sítio por invocação).

- Defesa secundária declarada (não é o mecanismo): expressão fechada-constante em posição de emissão fora do centro registra marcador em vez de adivinhar valor, com fechamento ciente de escopo (comprehensions/lambda ligam localmente). Serve para arquivos-rogue/mutantes; a completude em produção vem de 1+2+3 após a refatoração — conferível por busca lexical independente (zero literais de valor reservado fora do centro).

## Bloqueadores reproduzidos → correção → trava

| ID | Reprodução (pré-correção, sobre `6fb8975`) | Correção | Teste que trava |
| --- | --- | --- | --- |
| BF26-R6-LUNA-01 (Luna + peer) | Comprehension 2 geradores, `__import__` guardado em variável e `exec` de payload constante imprimem `PROVED` com coletor vazio (reproduzido nesta entrega: exec + import-var + multigen) | Banidas `exec`/`__import__` em qualquer posição (camada 3) + fechamento com escopo para comprehension multi-gerador (camada 4); em produção, o centro torna a forma irrelevante — nenhuma superfície constrói status | `test_sweep_dynamic_forms_detected` formas `via_multigen`, `via_import_var`, `via_exec_global`, `via_exec_bytes` (executam/imprimem `PROVED`, exigem sítio) |
| BF26-R6-LUNA-02 | `#define STR_RAW(x) #/**/x` compila, imprime `PROVED`, zero sítios (comentário não normalizado) | Comentários C normalizados para espaço (respeitando strings/chars) antes da detecção de stringificação e do parse de macros | Probe `probe_comment_str.c` compilado exigindo `<C_MACRO_STRINGIFY>` |
| BF26-R6-LUNA-03 | Macro function-like `AX_STATUS()` com 2→3 emissões: inventário idêntico, só a definição no `.h`, zero usos | Macros function-like reconhecidas (com/sem argumentos, variádica `__VA_ARGS__`); cada invocação com substituição literal reservada registra sítio próprio no arquivo consumidor, inclusive via include | Probes `probe_funlike.c` (2 usos = 2 sítios), `probe_funlike_arg.c`, `probe_variadic.c` compilados |
| BF26-R6-PEER-01 | `getattr(base64,'b64'+'decode')`, `map(chr, filter(lambda...))`, `bytes.translate(maketrans)`, macro C function-like com argumento e variádica — todos executam/imprimem `PROVED`, coletor vazio (reproduzido) | `getattr` dinâmico sobre módulo banido (camada 3); map/filter/lambda e translate fechados pelo fechamento com escopo (camada 4); macros C idem LUNA-03 | Formas `via_getattr_concat`, `via_map_filter`, `via_bytes_translate` + probes C acima |
| UCN não portátil (peer) | Probe `"\u0050ROVED"` falha em gcc 13.3 (`\u0050 is not a valid universal character`); gcc 15.2 local aceita por permissividade — gate dependente de permissividade de compilador | Probe removido com justificativa: UCN que denota caractere básico da fonte é inválido em C11 (6.4.3); o coletor continua decodificando `\u`/`\U` em literais, e hex/octal seguem travados compilados. Números sempre com ambiente nomeado | Seção C sem UCN; hex/octal compilados (gcc do ambiente nomeado no relatório) |

Resíduo declarado R7 (nomeado, sem reabrir os anteriores): composição Python a partir de valores não-constantes (parâmetros/ atributos/estado entre fronteiras) continua fora da camada 4; token-pasting `##` puro sem stringificação e char-array em C seguem declarados; includes condicionais/computados em C seguem declarados; menções multilinha a tokens reservados em prosa (docstrings/relatórios delta) não são valores de status pela regra lexical declarada; `.gbnf` (superfície de linguagem gerada de `tiers.py` por `gbnf_gen`) fora do scan de literais. Forma nova que emita `PROVED` fora do centro reprova a rodada — e a resposta não pode ser "adicionamos a forma ao sweep": se emite, houve vazamento do centro (literal/construção banida/emissão fora dele) e a correção é no centro.

## Não reabrir (confirmado nesta rodada por execução)

Lock `--require-hashes` (instalação do zero verificada na R6 e gate de docs fail-closed), igualdade de docs byte a byte, PLAN §11 factual, `STATUS_LINE` enumerando BF26-R4-01/02 (agora também BF26-R6-*), resíduos nomeados acima. Nenhum arquivo de produção foi alterado fora do escopo: refatoração de consumo do enum + `tiers.py` + macros C centrais + suíte; wire format inalterado (StrEnum), suíte completa verde (ver números, com ambiente).

## Pareceres arquivados

Integrais em `docs/project/auditoria-fase26/`: `AX-PHASE26-REAUDIT_6FB8975.md` (Luna R6) e `VEREDITO_F26_PEER_R6.md` (peer Muse R6).

## Números brutos (execução desta entrega)

Ambiente nomeado (números valem só nele): Python 3.14.4 (`.venv` do projeto), gcc 15.2.0 (Ubuntu, aceita UCN de caractere básico por permissividade — o probe foi removido justamente para não depender disso; o ambiente do peer com gcc 13.3 rejeita), Node ausente, mkdocs do venv do projeto/lock. Nenhum número foi inferido de outra execução.

| Execução | Resultado bruto |
| --- | --- |
| Suíte F26 (`test_phase26_tier_fidelity_suite`) | 33 testes, OK, 0 skipped (32 anteriores + `test_central_factory_gates_formal_births`) |
| Suíte completa (`discover -s tests`) | 346 testes, OK, 1 skipped — skip ID `test_playground_detector_generic_and_executable` (Node ausente: JS do playground não executado aqui; condição declarada, não verde incondicional) |
| F24+F26 sob `-W error::ResourceWarning` | 47 testes, OK, 0 `ResourceWarning` |
| Builder oficial (mkdocs strict) | rc=0 — 175 páginas-fonte, 220 arquivos gerados; gate de igualdade byte a byte verde na suíte |
| Varredura decidível R7 (inventário exato) | 142 sítios = 48 nascimentos centrais em `tiers.py` + 20 token central C (`axiom_native.c`, 2 cópias) + 74 marcadores de defesa secundária allowlistados por ocorrência; zero literais de valor reservado fora do centro em Python/C de produção (conferido também por scan lexical independente) |
| Reproduções pré-correção (sobre `6fb8975`, nesta entrega) | Python: multigen/import-var/exec/getattr-concat/map-filter/translate executam `PROVED` com coletor vazio. C: `#/**/x`, macro function-like (0 args, com argumento, variádica) compilam/imprimem com sítio apenas na definição, zero nos usos (exceto o `.h` da function-like zero-arg) |

Estado de entrega: Fase 26 `READY_FOR_REAUDIT` sobre esta correção; `CLOSED_VERIFIED` vedado até correção e reexecução independente dos dois validadores nos seus ambientes nomeados; Fase 27 PLANNED (herda guard/status/campos sem redefini-los). Nada foi promovido pelo executor. Prompt de validação atualizado com adendo da rodada 7 (`PROMPT_VALIDACAO_F26.md`).
