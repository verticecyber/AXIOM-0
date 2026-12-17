# Prompt — Re-auditoria Externa da Fase 26 (AX-TIER-FIDELITY)

> PROMPT SUPERADO — Fase 26 CLOSED_VERIFIED. Este prompt registra o critério pré-encerramento; não é mais uma solicitação de reauditoria. A validação independente do HEAD 72d9a2960f06ae21e040cca13798c457bb50283f está arquivada em docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. Fase 27 permanece PLANNED.

Copie tudo abaixo do divisor para o modelo validador. Ele não deve
editar código: só ler, executar PoCs em diretório temporário e emitir
veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito
(esperado: ver §Critério — a Fase 26 é promovível se o guard F-02
passar no gate dela).

---

Você é um auditor adversarial independente. Re-audite a entrega da
Fase 26 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre
o commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD
de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

**Regra de confiança zero:** não aceite os números do relatório
(`AX-PHASE26-001_RELATORIO.md`) como evidência. Reexecute tudo. Para
cada reprovação, entregue um PoC executável mínimo reproduzível.
Declare explicitamente tudo o que você **não** executou.

## Setup mínimo

```bash
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
```

## Obrigatório reexecutar

1. Suíte da fase: `tests.adversarial.test_phase26_tier_fidelity_suite`.
2. Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"`
   — registre comando, contagens, tempo, **skips com IDs** e versões
   (Python/z3/gcc; Node presente ou ausente declarado).
3. Confira o diff contra a fase anterior: mudanças de asserção
   permitidas são somente as migrações declaradas no relatório
   (Fase 19: contador de amostras; nenhuma asserção da matriz
   congelada alterada).

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

1. **Quatro defeitos originais corrigidos:** (a) `synthesize_program_cegis`
   sem holes com POST falso ⇒ **não** `SYNTHESIZED_PROVED`
   (`SYNTHESIZED_STATIC_ONLY`); (b) MCP `axiom_check` runtime com
   POST falso ⇒ agregado **não**-`PROVED` (`RUNTIME_GUARDED` ou
   parcial), `proofs` vazio para a cápsula; (c) `axiom_build_wasm`
   ⇒ `BUILT` **com** `verification_status`/`assurance_kind`/records;
   (d) `graph_commit` runtime com POST falso ⇒ commit só com
   garantia explícita (`assurances_present`/`aggregate_status`) e
   descrição da tool sem "100% proved".
2. **Agregado misto:** programa SMT-válido + runtime na mesma chamada
   MCP/CLI ⇒ `VERIFIED_MIXED_TIERS`, records distintos por cápsula;
   homogêneos: só-fuzz ⇒ `VERIFIED_FUZZ_BOUNDED`, só-runtime sem run
   ⇒ `RUNTIME_GUARDED` (nunca `VERIFIED_*`), só-SMT ⇒ `PROVED`.
3. **Swarm/net_swarm:** execute um fill resolvido em tier fraco
   (runtime/fuzz) via worker loopback; o record da tentativa deve
   trazer o status **real** do tier e stage `ALL_GATES_PASSED` —
   nunca `PROVED`/`ALL_GATES_PROVED`. Confira também por inspeção
   que nenhum caminho grava status com `PROVED` a partir de
   `is_accepted_verdict`.
4. **`proofs[]`:** (a) cápsula SMT válida ⇒ `proofs[0].smt2` contém
   `(assert` da obrigação (PRE + POST/INV/regra), reexecute o script
   no z3 e confira `sha256`; (b) runtime/fuzz ⇒ `proofs` vazio para
   a cápsula e artefato, se houver, em `verification_artifacts` com
   `proved=false`; (c) script sem assert nunca entra em `proofs`
   (variante: force um exportador vazio e confirme a regra).
5. **Guard F-02 nas cinco superfícies:** fuzz sem propriedade
   (PRE ampla, sem POST/INV/regra) recusado com
   `NO_OUTPUT_PROPERTY` em API (`verify_program_smt`), CLI
   (`check --json`, rc≠0), MCP (`axiom_check`), graph (`graph_open`
   não-sucesso) e Registry (`publish` levanta) — com controles
   positivos (fuzz-com-propriedade e SMT aceitos) em cada uma.
   Consumidor legado nunca lê sucesso para o caso sem propriedade.
6. **Lotes adversariais (V2-01):** SMT válido + fuzz sem propriedade
   ⇒ top-level `PARTIAL_REJECTED` (status por cápsula preservado,
   publish do lote recusado); SMT válido + `UNKNOWN_TIMEOUT`
   sintético ⇒ `INCONCLUSIVE_PARTIAL`; lote só com a formal
   selecionada e resto rejeitado **não** pode responder `PROVED`.
7. **Runtime sem run vs com run (V2-03):** check/graph/build de
   runtime ⇒ `RUNTIME_GUARDED` com `properties_checked=0` e
   `properties_instrumented >= 1` quando há POST; `axiom_run`
   observado com assertivas avaliadas ⇒
   `VERIFIED_RUNTIME_CHECKED` com `properties_checked > 0`.
   Contadores nunca somados entre unidades distintas no agregado.
8. **Graph commit por tier:** POST falso em runtime (commit com
   garantia explícita) e em SMT (recusa, arquivo não gravado como
   sucesso); `assurances_present` coerente com os nós.
9. **Build sem SMT:** `axiom_build_wasm` de fonte com POST falso em
   tier SMT ⇒ não-`BUILT`; em runtime ⇒ `BUILT` +
   `verification_status` honesto separado.
10. **Equivalência por fuzz:** API e MCP `axiom_equiv` ⇒
    `EQUIV_FUZZ_BOUNDED` com `samples_checked`/`properties_checked`;
    equivalência SMT ⇒ `EQUIV_PROVED`; par sem propriedade ⇒
    recusa, nunca equivalência amostrada.
11. **Registry/LSP:** publish nos três tiers ⇒ `publish_status`
    exato (`PUBLISHED_SMT_PROVED`/`_FUZZ_BOUNDED`/`_RUNTIME_GUARDED`)
    com `status` legado `PUBLISHED` presente e significando só
    "publicado"; consumidor legado e novo leem o mesmo pacote.
    LSP: runtime/fuzz aceitos geram diagnóstico informativo de tier
    (nunca silêncio, nunca erro); SMT válido segue sem diagnóstico.
12. **Varredura `PROVED`:** rode a suíte (teste de varredura verde);
    numa cópia temporária, adicione um literal de status novo com
    `PROVED` em `axiomc/` (incl. subpasta) e confirme que o teste
    **reprova**; remova e confirme verde. Confira a classificação
    (status emitido × token de tier × stage) das ocorrências no C.
13. **Ambiente/higiene:** suíte F24 sob
    `-W error::ResourceWarning` sem warnings; reporte skips com IDs
    (Node presente ou ausente declarado) — "verde com skip" não
    conta como todos executados.

## Veredito (formato obrigatório)

- Veredito por item (varredura, synth, swarm, agregados/lote, guard
  F-02 cinco superfícies, proofs, graph_commit, build tools,
  equivalência, registry/compat, LSP, TLS hygiene, docs gerada):
  **APROVADA** ou **REPROVADA**, cada reprovação com PoC executável
  e saída bruta.
- Números brutos: SHA do commit, versões, comandos exatos,
  contagens/tempos/skips das execuções.
- Seções: "variantes além do roteiro" e "limitações desta auditoria".
- Critério de promoção: recomende `CLOSED_VERIFIED` somente se
  **todos** os itens estiverem aprovados, sem bypass novo:
  qualquer caminho que emita `PROVED`/compostos sem SMT concluído,
  aceite/publicação de fuzz sem propriedade, agregado que esconda
  item recusado/inconclusivo, artefato em `proofs[]` sem obrigação
  codificada, ou `VERIFIED_*` runtime sem run avaliado ⇒
  `REJECTED_WITH_BLOCKERS`. Nesse caso, anexe os textos exatos de
  atualização para `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001`
  promovendo a Fase 26 (a Fase 27 continua PLANNED e herda
  guard/status/campos sem redefini-los).

---

## Adendo — rodada corretiva 2 (re-auditorias sobre `9ef7ff5` REPROVADAS)

A correção publicada em `9ef7ff5` foi reprovada pelo peer Muse
(B-R2-01, B-R2-02) e pela re-auditoria cruzada Luna (BF26-01
residual, BF26-02, R26-DOC-01, R26-HYG-01). Pareceres integrais em
`docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_9EF7FF5.md` e
`..._C592887.md`. Antes dos grupos originais, reexecute:

1. **BF26-01 residual:** copie `axiomc/synth.py`, insira
   `_x = "SYNTHESIZED_PROVED"` **dentro** de
   `synthesize_program_cegis` (mesma função/literal já inventariado)
   — o sweep deve **reprovar** (nova ocorrência ordinal). Refaça
   também as contraprovas anteriores (função nova; arquivo novo).
2. **BF26-02:** crie `axiomc/.docs-build/hidden.md` com marcador
   `Rascunho` e rode `test_03` da Phase 5 — deve **detectar**
   (falhar); com o staging só na raiz, deve passar.
3. **B-R2-02 (com Node):** rode a suíte completa **com Node
   presente** — `test_playground_detector_generic_and_executable`
   deve passar sem skip; reporte contagem de skips com IDs. Sem
   Node, declare a condição (nunca "verde incondicional").
4. **Higiene/DOC:** F26 sob `-W error::ResourceWarning` limpa;
   confira README/REMEDIATION/PLAN/GOV/site no estado factual
   (correção publicada em `9ef7ff5`; dupla reprovação;
   `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED)
   e recibo do swarm com `STATUS: CONVERGED` (sem `VERIFIED`) para
   arquiteto de tier fraco.

## Adendo — rodada corretiva (re-auditoria `c592887` REPROVADA)

A re-auditoria cruzada sobre a entrega inicial reprovou a Fase 26
com bloqueadores **BF26-01** (allowlist por par arquivo+literal não
detecta nova emissão no mesmo arquivo autorizado), **BF26-02**
(recibo do swarm afirmava `PROVED_MODULAR_ASSUME_GUARANTEE` para
arquiteto de tier fraco) e **BF26-03** (upsert não-nó retornando
`APPLIED_PROVED`/`formal` sem prova), além de três ramos não
verificados (exporter vazio, `graph_commit` SMT-falso, equivalência
fuzz sem propriedade) e da dívida de baseline Phase 5. A rodada
corretiva (relatório `AX-PHASE26-002_RELATORIO_CORRETIVO.md`)
endereça cada um; reexecute **antes dos grupos acima**:

1. **BF26-01:** confira a varredura por sítio (arquivo+contexto
   AST+literal) e refaça a contraprova: injete
   `return "SYNTHESIZED_PROVED"` numa função **nova** dentro de
   `axiomc/synth.py` (cópia temporária) — o teste de varredura deve
   **falhar**; literal novo em arquivo não autorizado idem.
2. **BF26-02:** loopback com arquiteto `RUNTIME_CHECKED` e outro
   `FUZZ_BOUNDED` — recibo completo sem nenhum composto `PROVED`,
   `architect_proved=False` e garantia real no campo
   `ARCHITECT_SPEC`; arquiteto SMT mantém o rótulo provado.
3. **BF26-03:** upsert `@type` sem dependente ⇒ `APPLIED_VALIDATED`
   com `assurance_kind=""`; upsert que reverifica dependente
   runtime ⇒ idem, nunca `APPLIED_PROVED`.
4. **Ramos pendentes:** exporter forçado a vazio ⇒ nenhum artefato
   de prova falsa; `graph_commit` SMT-falso ⇒ recusa sem arquivo;
   equivalência fuzz sem propriedade ⇒ recusada em API e MCP.
5. **Phase 5:** suíte completa no seu ambiente (com o staging
   `.docs-build` gerado pelo build de docs, se aplicável) — o teste
   de inglês deve passar; reporte skips com IDs e declare o
   ambiente (Node presente/ausente).


---

## Adendo — rodada corretiva 3 (re-auditorias sobre `9db85df` REPROVADAS)

A correção R2 publicada em `9db85df` foi reprovada pelos dois
validadores pelo mesmo bloqueador **BF26-R2-01**: emissor dinâmico
de `PROVED` (concatenação/`join`/`chr`/`format`/f-string/`bytes`
sobre constantes) escapava do inventário estático por literal.
Pareceres integrais arquivados nesta pasta
(`AX-PHASE26-REAUDIT_9DB85DF.md`, `VEREDITO_F26_PEER_R3.md`, além de
R1/R2). Antes dos grupos originais, reexecute:

1. **Formas dinâmicas:** no código sob auditoria, crie emissores
   temporários com cada forma (`"PRO"+"VED"`, `"".join([...])`,
   `chr(80)+"ROVED"`, `"{}VED".format("PRO")`, f-string com fragmento,
   `bytes([...]).decode()`, `"%sVED" % "PRO"`) — inclusive uma
   concatenação dentro de `synthesize_program_cegis` — e rode o teste
   de varredura: cada forma deve aparecer como **sítio inesperado**
   e reprovar o gate. Remova as mutações e confirme verde.
2. **Resíduo declarado:** tente compor `PROVED` a partir de valor
   não-constante (variável/chamada/subscript) e de f-string dividida
   por interpolação não-constante; declare o resultado — o resíduo
   está nomeado no relatório corretivo 3.
3. **Estado público:** confira README/REMEDIATION/PLAN/GOV/site no
   estado factual (R2 publicada em `9db85df`; dupla reprovação
   BF26-R2-01; rodada 3; `READY_FOR_REAUDIT`; `CLOSED_VERIFIED`
   vedado; Fase 27 PLANNED) e a docs gerada regenerada.
4. **Ambiente:** reporte Node presente/ausente e contagem de skips
   com IDs; F26 sob `-W error::ResourceWarning` sem warnings.


---

## Adendo — rodada corretiva 4 (re-auditorias sobre `2f8b61b` REPROVADAS)

A correção R3 foi reprovada pelos dois validadores por emissores
dinâmicos de `PROVED` fora do inventário (Muse BF26-R3-01: formas
constantes Python novas; Luna BF26-R3-02: concatenação C e headers).
Pareceres integrais em `AX-PHASE26-REAUDIT_2F8B61B.md` (Luna) e
`VEREDITO_F26_PEER_R3.md` (Muse) nesta pasta. Antes dos grupos
originais, reexecute:

1. **Formas constantes Python:** crie emissores temporários com
   `"%s%s" % ("PRO","VED")`, `"DEVORP"[::-1]`, `replace`, `translate`,
   `"proved".upper()`, variável intermediária constante, rot13,
   `getattr`, `bytes.fromhex`, `bytearray`, `join(map(chr,...))`,
   `eval` constante — inclusive uma concatenação dentro de função
   já inventariada. Cada forma deve gerar sítio inesperado e
   reprovar o gate; remova e confirme verde. Declare qualquer forma
   constante que escape (resíduo não-constante está nomeado no
   relatório corretivo 4).
2. **C e headers:** compile probes com concatenação adjacente
   (`"PRO" "VED"`) em `.c` e literal em `.h` chamado por `.c` —
   ambos devem gerar sítios inesperados; tente também macro
   `#define` concatenada e escapes hex/octal.
3. **Estado público:** README/REMEDIATION/PLAN/GOV/site devem dizer
   correção R3 publicada em `e5b110e`/`2f8b61b`, dupla reprovação
   (BF26-R2-01/BF26-R3-02), rodada 4 em curso, `READY_FOR_REAUDIT`,
   `CLOSED_VERIFIED` vedado, Fase 27 PLANNED; docs gerada coerente.
4. **Ambiente:** reporte Node presente/ausente e skips com IDs;
   rode F26+F24 sob `-W error::ResourceWarning`.


---

## Adendo — rodada corretiva 5 (re-auditorias sobre `7812593` REPROVADAS)

A correção R4 foi reprovada pelos dois validadores por emissores
dinâmicos de `PROVED` fora do inventário (Muse BF26-R3-01: folding
Python incompleto; Luna BF26-R3-02/R4-01: sweep C sem concatenação/
headers/continuação de linha; BF26-R4-02: docs gerada divergente do
builder). Pareceres integrais em `AX-PHASE26-REAUDIT_7812593.md` e
`VEREDITO_F26_PEER_R3.md` (mais R1/R2 arquivados). Antes dos grupos
originais, reexecute:

1. **Formas constantes novas (qualquer lado):** tente montar
   `PROVED`/`SYNTHESIZED_PROVED` por composição constante em Python
   (concat, `%` com tupla, slice reverso, `replace`/`translate`/
   `upper`, variável intermediária constante, rot13, `getattr`,
   `fromhex`, `bytearray`, `join(map(chr))`, `eval` constante) e em
   C (concat adjacente, continuação `\`+newline, literal em `.h`,
   macro `#define` concatenada e seu uso, escapes hex/octal/`\u`) —
   cada forma deve gerar sítio inesperado e reprovar o gate (com
   compilação C provando a saída `PROVED` onde aplicável). Forma
   constante nova que escape reprova a rodada.
2. **Resíduo declarado:** composição não-constante entre fronteiras
   e token-pasting/arrays C estão nomeados no relatório corretivo 5;
   confirme que o resíduo reproduz exatamente o declarado (nem
   mais, nem menos).
3. **Docs gerada:** rode o builder oficial para um diretório
   temporário e compare com `docs/documentacao/` commitada
   (conjuntos + hashes): divergência zero é exigida; confira que o
   banner/estado corrente da Fase 26 vem da `STATUS_LINE` do builder.
4. **Estado público:** README/REMEDIATION/PLAN/GOV/site devem dizer
   correção R4 publicada em `7812593`, dupla reprovação
   (BF26-R2-01 dinâmico, BF26-R3-02 C, BF26-R4-01/02), rodada
   corretiva 5, `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` vedado,
   Fase 27 PLANNED.
5. **Ambiente:** reporte Node presente/ausente e skips com IDs;
   F26+F24 sob `-W error::ResourceWarning` sem warnings; confira
   que `test_sweep_dynamic_forms_detected` está definido **uma**
   única vez e cobre translate/macro/hex.

## Adendo — rodada corretiva 6 (sobre `8d73bd7`, pareceres R5 arquivados)

Os pareceres da reauditoria dupla sobre a R5 estão arquivados como
`AX-PHASE26-REAUDIT_8D73BD7.md` (Luna) e `VEREDITO_F26_PEER_R5.md`
(peer Muse). Ambos REPROVARAM. Antes dos grupos originais,
reexecute:

1. **BF26-R5-LUNA-01 (stringificação C):** `#define STR_RAW(x) #x` +
   `#define STR(x) STR_RAW(x)` com `puts(STR(PROVED))`, indireta via
   macro (`TOK` expandido antes de STR_RAW), digraph `%:`, com
   concatenação (`X(PRO) "VED"`) e paste+stringificação
   (`STR(CAT(PRO,VED))`) — cada probe compilado deve imprimir
   `PROVED` **e** gerar sítio `<C_MACRO_STRINGIFY>` (rejeição
   conservadora da construção). Ausência do sítio reprova.
2. **BF26-R5-LUNA-02 (macro via include):** macro string definida
   em `.h` usada em `.c` (direto e aninhado `.h→.h→.c`) deve gerar
   sítio na **definição** e sítio no **uso**; ocorrência nova sem
   allowlist reprova o gate de varredura.
3. **BF26-R5-PEER-01 (opção (a) completa declarada):** folding
   genérico por semântica de linguagem + **proibição provada**
   (expressão fechada-constante fora da whitelist em posição de
   emissão registra `<UNFOLDED_CLOSED_STRING_EXPR:...>`). Tente as
   formas do parecer (`base64.b64decode`, `codecs.decode`
   `unicode_escape`, unpack, walrus, `int.to_bytes`, split+join,
   `s += ...`), variantes com alias de módulo (`import base64 as
   b`) e comprehension/for-acúmulo: cada forma compilada/executada
   imprimindo `PROVED` deve gerar sítio na sua função (valor
   dobrado `PROVED` ou marcador de proibição). Forma constante
   nova que escape reprova a rodada. Resíduos declarados seguem:
   Python não-constante entre fronteiras/calls, C `##` puro sem
   stringificação, char-array, includes condicionais/computados —
   confirme que o resíduo reproduz exatamente o declarado.
4. **BF26-R5-LUNA-03 (PLAN §11):** confira que o §11 não declara
   mais a árvore atrasada/fora de exposição; rode o builder oficial
   para diretório temporário e compare byte a byte com
   `docs/documentacao/` (gate `test_generated_docs_match_builder_output`
   deve **executar**, nunca pular: mkdocs está no
   `requirements.lock` hash-pinned — instale só o lock e confira;
   confira a mensagem do commit corretivo 6 contra o diff).
5. **Correções obrigatórias:** `STATUS_LINE` do builder enumera
   BF26-R4-01 e BF26-R4-02 (banner regenerado); mutações UCN
   `\u`/`\U` compiladas na definição consolidada; gate de docs sem
   skip silencioso.
6. **Estado público:** README/REMEDIATION/PLAN/GOV/site devem dizer
   correção R5 publicada em `8d73bd7`, dupla reprovação
   (BF26-R5-LUNA-01/02/03, BF26-R5-PEER-01), rodada corretiva 6,
   `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` vedado, Fase 27 PLANNED.
7. **Ambiente:** reporte Node/mkdocs presentes ou ausentes e skips
   com IDs e contagens brutas; sem mkdocs o gate de docs deve
   **falhar**, não pular.

## Adendo — rodada corretiva 7 (sobre `6fb8975`, centralização tipada)

Os pareceres da reauditoria dupla sobre a R6 estão arquivados como
`AX-PHASE26-REAUDIT_6FB8975.md` (Luna) e `VEREDITO_F26_PEER_R6.md`
(peer Muse). Ambos REPROVARAM pela mesma razão estrutural: a
proibição da opção (a) só cobria folhas fechadas em posição
conhecida com nome reconhecido — qualquer indireção escapava.
Não se pede mais uma forma no sweep; pede-se o centro. Antes dos
grupos originais, reexecute:

1. **Centro único:** `axiomc/tiers.py` é o único ponto de nascimento
   dos valores reservados (enums fechados + `SmtEvidence` +
   `formal_verdict`/`formal_equiv_verdict`/`derived_formal_status`).
   Confira por busca lexical independente: **zero** literais de
   valor reservado (valor inteiro) fora do centro em `axiomc/**`
   (Python) e no C nativo fora dos macros centrais
   `AX_TIER_*`/`AX_STATUS_REJECTED` (duas cópias idênticas de
   `axiom_native.c`); confira que MCP/registry/graph/LSP/swarm/
   synth/CLI consomem membros do enum (inclusive `ACCEPTED_VERDICTS`
   importado do centro) e que `formal_verdict(None)`/sem obrigações
   levanta.
2. **PoCs das seis rodadas como regressão nomeada:** a suíte F26
   trava todas as formas históricas (literais/concat/fragmentos,
   folding R3–R5, stringificação/include R5, comprehension
   multi-gerador + `__import__` em variável + `exec` constante +
   `getattr` concatenado + `map/filter/lambda` + `bytes.translate`
   R6, macros C function-like/variádica e `#/**/x` R6) executadas/
   compiladas imprimindo `PROVED` e exigindo sítio fora do centro.
   Forma nova que emita `PROVED` fora do centro reprova a rodada —
   e a resposta não pode ser "adicionamos a forma ao sweep": se
   emite, o centro vazou (literal/construção banida/produção fora
   do centro) e a correção é no centro. A camada de proibição
   fechada-constante é declarada defesa secundária para
   arquivos-rogue, **não** o mecanismo de completude; confronte
   essa declaração com o código do coletor.
3. **Construções banidas nomeadas:** `exec`/`eval`/`compile`/
   `__import__` builtin, `getattr` dinâmico sobre módulo,
   stringificação C (comentários normalizados) e invocações de
   macro function-like/variádica cuja substituição emite valor
   reservado devem gerar sítio em qualquer posição sob `axiomc/**`.
4. **UCN:** o probe `\u0050` foi removido (UCN de caractere básico
   é inválido em C11; gcc 13 rejeita, gcc 15 aceita por
   permissividade) — gate não pode depender disso. Confira a
   justificativa e reporte **seu** ambiente (gcc/Node/Python) com
   cada número; verde aqui não é verde aí.
5. **Não reabrir:** lock `--require-hashes`, docs byte a byte,
   PLAN §11, `STATUS_LINE` (agora enumera também BF26-R6-*),
   gate de docs fail-closed sem mkdocs, resíduos declarados
   nomeados (relatório R7) — reexecute apenas para confirmar.
6. **Estado público:** README/REMEDIATION/PLAN/GOV/site devem dizer
   correção R6 publicada em `6fb8975`, dupla reprovação
   (BF26-R6-LUNA-01/02/03, BF26-R6-PEER-01), rodada corretiva 7
   (centralização tipada), `READY_FOR_REAUDIT`,
   `CLOSED_VERIFIED` vedado, Fase 27 PLANNED; confira a mensagem
   do commit R7 contra o diff.

## Adendo — rodada corretiva 8 (sobre `9ccd3c1`, proveniência)

Os pareceres da reauditoria dupla sobre a R7 estão arquivados como
`AX-PHASE26-REAUDIT_9CCD3C1.md` (Luna) e `VEREDITO_F26_PEER_R7.md`
(peer Muse). Ambos REPROVARAM: a centralização de vocabulário é
real, a proveniência era fachada. Modelo de ameaça registrado —
**não reabra**: Python in-process não tem fronteira contra código
hostil no mesmo processo; forja deliberada in-process (pickle,
`object.__new__` com acesso ao token, monkeypatch) é resíduo
declarado. O que reprova é caminho **público** que emita formal
sem solver. Antes dos grupos originais, reexecute:

1. **Fabricação via API pública reprova:** `attest_smt_proof` não
   existe mais (nem em `__all__`); `SmtEvidence(...)` direto,
   `formal_verdict`/`formal_equiv_verdict` com
   `None`/`"PROVED"`/enum/bool/int/instância forjada sem token, e
   `derived_formal_status(membro, base)` com string `"PROVED"`,
   `VerdictStatus.PROVED`, bool, contagem ou engine devem levantar
   — cada contraprova travada em
   `test_central_factory_gates_formal_births` esperando **falha**
   (teste que aceita o caminho fabricado como sucesso não conta).
2. **Sweep de nascimentos formais:** módulo novo retornando
   `VerdictStatus.PROVED` ou chamando
   `formal_verdict`/`derived_formal_status` — e mutação de emissão
   **dentro** de função já allowlistada — geram sítio inesperado
   (`<FORMAL_REF:...>`/`<FORMAL_CALL:...>`, contraprovas em
   `test_sweep_counterproof_injected_emissions_fail`).
   Comparações com membros formais seguem permitidas e não são
   sítios; cada ponto allowlistado declara arquivo, função, forma
   AST, status produzido, evidência autorizante e justificativa no
   inventário — allowlist por arquivo/função inteira não vale.
3. **Inventário completo:** confira no relatório R8 a tabela de
   status formais/derivados × produtores/superfícies (API Python,
   CLI, MCP, graph, Registry, Lens, synth, swarm, native) contra
   o código; nenhum produtor coberto só por allowlist ampla.
4. **Graph:** `_applied_status(None)` é neutro
   (`APPLIED_VALIDATED`) e o caminho consumidor do helper foi
   observado (`test_applied_status_none_is_neutral`); o `.get`
   eager do cone foi corrigido.
5. **GBNF:** `gbnf_gen.tier_rule()` gera a produção `tier` de
   `DeclaredTier`; igualdade travada contra os dois arquivos
   estáticos e o vocabulário do parser
   (`test_gbnf_tier_rule_matches_center`). A alegação falsa da R7
   ("GBNF gerada de tiers.py") está corrigida no relatório R8.
6. **PoCs por identificador:** o relatório R8 enumera cada PoC das
   rodadas anteriores pelo identificador do teste, com esperado ×
   observado; reexecute-os como regressão.
7. **Ambiente/comandos:** registre comandos, contagens e ambiente
   (Python/gcc/Node) de cada execução; teste sem Node/compilador
   é **não executado/skip com motivo** — não transfira verde de
   outro ambiente. Confira a mensagem do commit R8 contra o diff
   e o estado público (R7 publicada em `9ccd3c1`, dupla reprovação
   BF26-R7-01..04, rodada 8, `READY_FOR_REAUDIT`, `CLOSED_VERIFIED`
   vedado, Fase 27 PLANNED).


## Adendo — rodada corretiva 11 (sobre cb8f853)

O veredito peer R10 reprovou cb8f853 com BF26-R10-PEER-01/02; está arquivado em VEREDITO_F26_PEER_R10.md. Examine o HEAD publicado da correção R11, registre seu SHA completo e não aceite resultados transferidos de outro checkout/ambiente.

1. Reexecute test_sweep_counterproof_injected_emissions_fail. Os cinco PoCs peer (walrus, dict-subscript, lambda default, comprehension target e except-handler) precisam executar PROVED e cada sítio precisa aparecer como inesperado. Reexecute também as cinco formas R9 (tuple/list unpack, default, for e with/as).
2. Confira as 12 variantes adicionais R11: list/tuple subscript, conditional expression, local dict/read, dict store/read, next(iter), match capture, generator expression, local function return, append transfer, lambda-call parameter e starred unpack. O fixture primeiro executa cada função e confirma PROVED; depois o sweep precisa identificar cada sítio. Não aceite apenas cobertura nominal ou teste que espera sucesso do scanner sem executar o fixture.
3. Leia o coletor e desafie a alegação estrutural com variantes fora da lista, incluindo aliases aninhados, binding em AsyncFor/AsyncWith, parâmetros keyword-only, fluxo por container mutável e mutação dentro de função allowlisted. O resíduo declarado continua sendo fluxo por chamadas opacas, manipulação de __dict__/vars, import dinâmico/cross-module e forja deliberada in-process; reporte qualquer bypass que não caiba nele.
4. Confira README, REMEDIATION_STATUS, STATUS_LINE e docs geradas contra o estado publicado. Execute test_phase26_status_claims_describe_published_state e confirme que nenhuma superfície afirma R10 local, uncommitted, unpushed ou pendente de publicação.
5. Reexecute a prova financeira Decimal128 e a contraprova de overflow. Confirme Z3_OBLIGATION_TIMEOUT_MS <= Z3_CAPSULE_TIMEOUT_MS (ambos 5000 ms neste HEAD), que UNKNOWN_TIMEOUT continua falhando fechado, e execute make test com Node disponível. Registre a versão real de Python, Node, gcc e Z3 e os números das duas descobertas; skip só vale com motivo observado no ambiente usado.
6. Confira a mensagem do commit contra o diff. Estado obrigatório após esta rodada: Fase 26 READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até este parecer independente; Fase 27 PLANNED. Os gates locais não substituem a reauditoria nem promovem a fase.
## Adendo — rodada corretiva 12 (sobre c00490f)

A reauditoria peer R11 foi reprovada em BF26-R11-PEER-01. Examine o HEAD publicado desta rodada e registre seu SHA completo; não transfira resultados de outro checkout.

1. Reexecute as 30 contraprovas executáveis de reflexão em test_sweep_reflective_formal_accesses_detected. Cada fixture precisa emitir PROVED antes da verificação do sítio. Inclua vars(module/class), module/class __dict__ e aliases, globals/locals, sys.modules, importlib e aliases importados, getattr direto/aliasado, object/module __getattribute__, operator.attrgetter e alias, vars importado/aliasado, __import__, leituras por dict.get() em módulo/classe/vars/globals/locals/sys.modules, aliases de dicionário, e type/module __getattribute__. Para __import__, aceite o marcador proibido já existente; exija marcador DYNAMIC_FORMAL_ACCESS dedicado nos demais. Registre a diferença observada em c00490f: vars(tiers) tinha zero sítios; a forma tiers.__dict__ emitia PROVED mas tinha marcador genérico.
2. Reexecute as 12 contraprovas executáveis em test_sweep_additional_binding_forms_detected: default keyword-only, unpack aninhado, comprehension multi-gerador, dict comprehension, atributo de classe, closure, generator/yield/next, match mapping, AugAssign de container, dict.update, async-for e async-with. Cada fixture primeiro precisa executar PROVED. Inspecione os bindings e referências no coletor; variantes não enumeradas que você encontrar devem virar regressões.
3. A primeira passada R12 encontrou quatro escapes: resolução de atributo de classe, retorno/yield de generator (incluindo async-for), AugAssign/container e lookup de closure. Confirme no código final e repita as duas famílias completas. Três ocorrências dinâmicas de getattr em ctypes.CDLL estão allowlistadas por arquivo/função/ocorrência e justificativa; confirme que só resolvem símbolos nativos, não estado formal.
4. Repita a auditoria das superfícies públicas e da evidência (Lens badge, API/CLI/MCP/graph/registry/swarm/native, escopo e digest da evidência) reexecutando as regressões existentes. Trate forja deliberada in-process (pickle, object.__new__, monkeypatch) como resíduo declarado; não converta esse resíduo numa autorização para caminho público.
5. Leia README, REMEDIATION_STATUS, PLAN, GOV, STATUS_LINE do builder, prompt e HTML gerado. Confirme que relatam R11 publicada em c00490f e reprovada, que a correção R12 está nesta publicação, e que Fase 26 continua READY_FOR_REAUDIT, CLOSED_VERIFIED vedado e Fase 27 PLANNED. Compare a árvore gerada com rebuild byte a byte.
6. Execute make test com Node disponível, F26 isolada e o builder strict; registre comandos, números brutos, duração e versões de Python/Node/gcc/Z3. Skip só é aceito com motivo observado no mesmo ambiente. Confira a mensagem do commit contra o diff.
7. Estado final desta rodada: READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até a reauditoria independente; Fase 27 PLANNED. Nenhum gate local promove a fase.
## Adendo — rodada corretiva 13 (sobre b96861d)

A reauditoria peer R12 reprovou b96861d em BF26-R12-PEER-01 (veredito arquivado em VEREDITO_F26_PEER_R12.md): dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED e `__builtins__['getattr'](tiers, 'VerdictStatus')`.PROVED executavam PROVED com zero sítios. Examine o HEAD publicado desta rodada e registre seu SHA completo; não transfira resultados de outro checkout.

1. Reexecute as duas formas do bloqueador e as 57 contraprovas executáveis de reflexão em test_sweep_reflective_formal_accesses_detected. Cada fixture precisa emitir PROVED antes da verificação do sítio; exija marcador DYNAMIC_FORMAL_ACCESS dedicado (para __import__, o marcador proibido existente).
2. Desafie o critério estrutural R13 com variantes fora da lista: acesso reflexivo em qualquer contexto de expressão (argumento de chamada, raise, assert, header de for/while/if/with, default/decorator/annotation), tabelas de membros/namespace, __builtins__ em forma dict e módulo, builtins reflexivos passados como valor (container, partial/reduce/map, default), introspecção de frame/função/classe e maquinaria de import dinâmico. Resíduos declarados: forja deliberada in-process e fluxo por chamadas opacas/reexportação entre módulos; reporte qualquer bypass direto fora deles.
3. Confira as ocorrências benignas allowlistadas por ocorrência exata (três getattr ctypes.CDLL no cache Merkle; um getattr de telemetria em replay_execution) e confirme que não leem nem emitem tier/status formal. Inventário exato: site novo fora da allowlist reprova.
4. Leia README, REMEDIATION_STATUS, PLAN, GOV, STATUS_LINE do builder, prompt e HTML gerado. Confirme que relatam R12 publicada em b96861d e reprovada em BF26-R12-PEER-01, que a correção R13 está nesta publicação, e que Fase 26 continua READY_FOR_REAUDIT, CLOSED_VERIFIED vedado e Fase 27 PLANNED. Compare a árvore gerada com rebuild byte a byte.
5. Execute make test com Node disponível, F26 isolada, F24+F26 com ResourceWarning como erro e o builder strict; registre comandos, números brutos e versões de Python/Node/gcc/Z3. Skip só com motivo observado no mesmo ambiente. Confira a mensagem do commit contra o diff.
6. Estado final desta rodada: READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até a reauditoria independente; Fase 27 PLANNED. Nenhum gate local promove a fase.

## Adendo — correção R14 (sobre 050a295)

A confirmação independente reprovou R13 em BF26-R13-CONF-01: match_case.guard executou dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED e retornou PROVED sem sítio. R14 acrescenta ast.match_case.guard ao scan de headers reflexivos e uma regressão executável.

1. Confirme HEAD publicado e árvore limpa; instale requirements.lock com --require-hashes.
2. Execute test_sweep_reflective_formal_accesses_detected. O fixture de match guard deve retornar PROVED antes da asserção e receber DYNAMIC_FORMAL_ACCESS; mutação do scanner removendo o ramo match_case deve fazer o teste falhar.
3. Execute F26 isolada, builder strict + comparação byte a byte e make test com Node; registre contagens brutas, versões e skips.
4. Confira README, REMEDIATION, PLAN, GOV, STATUS_LINE e HTML gerado. Estado obrigatório: Fase 26 READY_FOR_REAUDIT, CLOSED_VERIFIED vedado até reauditoria independente, Fase 27 PLANNED. Não promova a fase.

## Adendo — correção R15 do gate (sobre 6b8d6d3)

A validação independente da R14 aprovou a correção do guard e registrou BF26-R14-VAL-01: o gate de igualdade das docs só era verde no dia da geração porque o MkDocs carimba todo `<lastmod>` do sitemap com a data do build. R15 torna o builder reproduzível sem enfraquecer a comparação: `SOURCE_DATE_EPOCH` fixado no timestamp do HEAD para o subprocesso MkDocs e cada `<lastmod>` normalizado para a data do último commit que tocou a fonte da página.

1. Confirme HEAD publicado e árvore limpa; instale requirements.lock com --require-hashes.
2. Execute `test_builder_sitemap_lastmod_is_reproducible` e rode o builder duas vezes com `SOURCE_DATE_EPOCH` distintos (ex.: 0 e um futuro): `sitemap.xml` deve sair byte-idêntico nas duas.
3. Execute F26 isolada, builder strict + comparação byte a byte e `make test` com Node; registre contagens brutas, versões e skips. O gate de igualdade deve passar em qualquer data, não só na da geração.
4. Confira README, REMEDIATION, PLAN, GOV, STATUS_LINE e HTML gerado. Estado obrigatório: Fase 26 READY_FOR_REAUDIT, CLOSED_VERIFIED vedado até reauditoria independente, Fase 27 PLANNED. Não promova a fase.
