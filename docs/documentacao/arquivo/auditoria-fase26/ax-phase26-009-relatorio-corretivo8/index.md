---
title: Relatório corretivo 8 — Fase 26 (proveniência SMT; bloqueadores BF26-R7-01/02/03/04)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-009_RELATORIO_CORRETIVO8.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-009-relatorio-corretivo8/index.html
---

# Relatório corretivo 8 — Fase 26 (proveniência SMT; bloqueadores BF26-R7-01/02/03/04)

Baseline: `9ccd3c1` (correção R7). Pareceres: Luna (`AX-PHASE26-REAUDIT_9CCD3C1.md`) e peer Muse (`VEREDITO_F26_PEER_R7.md`), ambos arquivados integrais neste diretório — ambos REPROVADOS. Diagnóstico comum: a R7 centralizou o vocabulário de verdade (encerrou a família "montar string"), mas a proveniência era fachada — `attest_smt_proof` público, `SmtEvidence` construível direto, enum acessível direto e `derived_formal_status` aceitando a string `"PROVED"` como base emitiam formal sem solver, e a própria suíte travava a fabricação como sucesso esperado.

Modelo de ameaça registrado (decisão, não reabrir): Python in-process não tem fronteira contra código hostil no mesmo processo. Exigir impossibilidade criptográfica foi o motor de oito rodadas. A ameaça real é emissão sem prova por superfície e regressão, cercada por sweep e review. Forja deliberada in-process (pickle, `object.__new__` com acesso ao token, monkeypatch, leitura de `axiomc/tiers.py` privados) é resíduo declarado nominalmente — fora do modelo, não perseguido. O que não pode existir é caminho público, documentado ou testado como sucesso que emita status formal sem solver executado.

Status público: correção R7 publicada em `9ccd3c1`; dupla reprovação BF26-R7-01..04; rodada corretiva 8 em curso (proveniência); `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.

## Correção (localizada: tiers + ligação de evidência + sweep + graph + GBNF)

### 1. Mint privado, sem alternativa pública (BF26-R7-01)

- `attest_smt_proof` removido (inexistente como atributo e fora de `__all__`). A única mint é a capacidade privada `_mint_evidence` de `axiomc/tiers.py`, importada só pelos pontos internos do verificador que acabaram de executar e validar um solver (`smt_verifier`, `multi_theory`) — cada call site é um sítio `<FORMAL_CALL:_mint_evidence>` inventariado.

- `SmtEvidence` exige o token de identidade do módulo (`_token is _MINT_TOKEN` em `__post_init__`): construção direta por chamadores levanta `TypeError`, com ou sem token forjado (`_token=object()`). Instância via `object.__new__` sem token → `require_smt_evidence` reprova (token ausente). Com acesso ao token por introspecção deliberada = resíduo declarado acima.

- Evidência viaja nos objetos de resultado: campos novos `evidence` em `SMTProofResult`/`EquivProofResult` (default `None`, só preenchidos nos nascimentos reais) e 5º elemento das tuplas de `verify_systems_qfbv`/`verify_tensor_intervals` (todos os retornos uniformizados; não-PROVED carrega `None`).

### 2. Derivação só com evidência (BF26-R7-01)

`derived_formal_status(member, evidence)` agora exige `SmtEvidence` válida (isinstance + token + obligations &gt; 0) e membro em `_DERIVABLE_FORMAL`. Enum solto, string `"PROVED"`, bool, contagem ou rótulo de engine reprovam — contraprovas travadas para `VerdictStatus.PROVED` e `"PROVED"` em `test_central_factory_gates_formal_births` (esperando falha). Callers roteados pela evidência do resultado: `synth` (`smt_res.evidence`, `_sr_nc.evidence`), graph `_applied_status` (`sr.evidence`) e equiv (`er.evidence`), cone do upsert (evidence do cone validado pelo agregado), `lens` (`smt_res.evidence`), `registry` (`require_smt_evidence` sobre todos os resultados formais + derived do representante) e `aggregate_verdict` (ramo formal exige status PROVED e evidência válida em todos os resultados; qualquer ausência → `PARTIAL_REJECTED`, fail-closed). Chamadores do agregado em graph (`load_program`/`commit`) passaram a agregar os objetos da prova cacheada (com evidência), não os dicts de record.

### 3. Sweep AST de nascimentos formais (BF26-R7-02)

Nova camada decidível do coletor: referência a membro de `FORMAL_CLAIMING_STATUSES` fora de contexto de comparação (operando de `Compare`, possivelmente via Tuple/List/Set/BoolOp) registra `<FORMAL_REF:VerdictStatus.X>`; chamada a `formal_verdict`/`formal_equiv_verdict`/`derived_formal_status`/ `require_smt_evidence`/`_mint_evidence` registra `<FORMAL_CALL:nome>`. Comparações legítimas seguem permitidas e não são sítios — emissão (return/atribuição/publicação via dict, mapa, f-string, argumento de construtor) é distinguida por forma AST. Cada sítio allowlistado declara arquivo, função, forma, status produzido, evidência autorizante e justificativa no inventário exato (254 sítios no total). Módulo novo retornando `VerdictStatus.PROVED`, chamada `formal_*` rogue e mutação dentro de função já allowlistada geram sítio não inventariado (ordinal novo) — contraprovas em `test_sweep_counterproof_injected_emissions_fail`. A suíte trava o caminho de nascimento positivo real: resultado de `verify_node_smt` carrega evidência que `require_smt_evidence` aceita e `formal_verdict` consome (sem mint público no teste).

### 4. `_applied_status(None)` neutro (BF26-R7-03)

Retorna `APPLIED_VALIDATED` (estado neutro já existente para declarações não-node), nunca `APPLIED_PROVED`. O `.get` com default eager do cone foi estruturado em if/else (default só é avaliado no ramo não-formal). Teste do helper e do caminho consumidor (`load_program` de nó runtime nunca publica `APPLIED_PROVED`/`OPEN_PROVED`) em `test_applied_status_none_is_neutral`. Nota de alcance (peer): re-upsert público normal não demonstrou alcançar o ramo `None`; ele era avaliado sempre pelo default eager. Agora é neutro por construção se alcançado.

### 5. GBNF com fonte única real (BF26-R7-04)

`gbnf_gen.tier_rule()` gera a produção `tier` a partir de `DeclaredTier` (ordem do enum). Os dois arquivos estáticos (`spec/axiom0_v0.1.gbnf`, `axiomc/data/axiom0_v0.1.gbnf`, cópias byte-idênticas) são artefatos checked-in cuja linha `tier ::=` deve igualar a geração — travado em `test_gbnf_tier_rule_matches_center`, junto da igualdade de vocabulário do parser (`VALID_TIERS`) e da lista L0v2 (`_L0V2_TIERS`). Correção de claim: a frase da R7 de que o GBNF "é gerado de tiers.py por gbnf_gen" era falsa para o arquivo estático (gbnf_gen não referenciava tiers); a fonte única vale agora para a definição gerada + igualdade travada, e a exclusão do `.gbnf` do scan lexical declara essa fronteira (keywords de gramática são a superfície de linguagem de entrada; divergência gramática×parser é detectada pelo teste de igualdade).

### 6. Inventário completo de nascimentos formais

Membros que alegam prova/verificação são declarados pelo próprio centro (`FORMAL_CLAIMING_STATUSES` em `tiers.py`, fonte do sweep). Produtores/superfícies (nenhum fora de inventário por ponto exato):

| Status | Produtor (ponto exato) | Governança da evidência | Superfície pública |
| --- | --- | --- | --- |
| `PROVED` | `smt_verifier.verify_node_smt` (mint+`formal_verdict`), `multi_theory.verify_systems_qfbv`/`verify_tensor_intervals` (mint+`formal_verdict`), `smt_verifier.aggregate_verdict` (derived) | Solver executado e validado no ponto; agregado exige evidência de todos | API `axiom_check`, CLI, MCP check/run, graph open/commit aggregate |
| `EQUIV_PROVED` | `smt_verifier.verify_equivalence` (`formal_equiv_verdict`) | Mint após checks de equivalência executados nos dois lados | API/CLI/MCP `axiom_equiv`, graph upsert `@equiv` |
| `SYNTHESIZED_PROVED` | `synth.synthesize_program_cegis` ×2 (`derived_formal_status`) | `smt_res.evidence`/`_sr_nc.evidence` de `verify_node_smt` | API synth, CLI receipt, swarm fill |
| `APPLIED_PROVED` | `graph._applied_status`, upsert `@equiv`, cone do upsert (`derived_formal_status`) | Evidência do resultado/cone validado pelo agregado | Graph upsert (MCP/CLI), API workspace |
| `OPEN_PROVED` (+ `OPEN_VERIFIED_*`/`OPEN_RUNTIME_GUARDED`) | `graph.load_program` (mapa sobre `_agg`) | `_agg` sai de `aggregate_verdict` evidence-validado no mesmo ponto | Graph open (MCP/CLI) |
| `PUBLISHED_SMT_PROVED` | `registry.publish` (`derived_formal_status`) | `require_smt_evidence` sobre todos os resultados formais | Registry publish (API/CLI/MCP) |
| `REANCHORED_PROVED` | `lens.reanchor_lens_edits` (`derived_formal_status`) | `smt_res.evidence` de `verify_node_smt` | Lens reanchor |
| `VERIFIED_*` (aggregate) | `smt_verifier.aggregate_verdict` | Kinds + `properties_checked` dos resultados (formal exige evidência) | Agregados check/batch (todas as superfícies) |
| `FUZZ_BOUNDED_5K_OK` / `EQUIV_FUZZ_BOUNDED` | `_run_fuzz_tier_verification` / `verify_equivalence` (fuzz) | Amostragem executada no próprio ponto (bounded, declarado) | Verdict/equiv fuzz |
| `RUNTIME_CHECKED_ONLY` / `RUNTIME_GUARDED` | Despacho runtime em `verify_node_smt` / agregado runtime sem run | Explícito não-SMT; `properties_checked=0` sem run observado | Runtime tier surfaces |
| `VERIFIED_RUNTIME_CHECKED` | MCP `_tool_run`/`_tool_run_wasm` | `properties_checked > 0` de run observado no mesmo ponto | MCP run |
| `APPLIED_FUZZ_BOUNDED` / `APPLIED_RUNTIME_GUARDED` / `APPLIED_VERIFIED_MIXED_TIERS` | `graph._applied_status` / upsert (mapas) | Status bounded/runtime do resultado verificado | Graph upsert |
| `PUBLISHED_FUZZ_BOUNDED` / `PUBLISHED_RUNTIME_GUARDED` / `PUBLISHED_MIXED_TIERS` | `registry.publish` | Conjunto de assurance kinds de todos os metas | Registry |
| `CONVERGED_VERIFIED` | `swarm.format_swarm_receipt` (texto) | Agregado do arquiteto + status das tentativas | Swarm receipt |
| `VERIFIED_DETERMINISTIC` | `replay.record_execution` | Reexecução determinística observada | Replay/telemetry |
| `SYNTHESIZED_STATIC_ONLY` | `synth.synthesize_program_cegis` (ramo não-PROVED) | Rótulo explicitamente não-formal (anti-claim) | Synth |
| Token `SMT_PROVED` (tier declarado) | `axiomc/tiers.py` (centro); C: macros `AX_TIER_*` em `axiom_native.c` (2 cópias) | Declaração de tier do capsule; comparações/defaults são consumo | Parser, IR, native subset gate |

Nenhum nascimento formal ficou coberto apenas por allowlist ampla: cada ponto acima é um sítio `<FORMAL_REF>`/`<FORMAL_CALL>` com ordinal próprio no inventário, com justificativa de evidência.

## PoCs das rodadas anteriores — regressão por identificador

Esperado em todos: sítio fora do centro (ou rejeição explícita). Observado nesta entrega: todos detectados/rejeitados como abaixo.

| Rodada/PoC | Identificador do teste | Esperado | Observado |
| --- | --- | --- | --- |
| R1 allowlist colapsando ocorrência; R2 literal em função autorizada | `test_sweep_counterproof_injected_emissions_fail` (injeção literal same-function) | Sítio inesperado | ✅ sítio `<literal>` ordinal novo |
| R3 `"PRO"+"VED"`, concat C, headers | `test_sweep_dynamic_forms_detected` (`via_concat`, probes C concat/.h) | Sítio | ✅ fragmento/lexical |
| R4 folding incompleto (7 formas) | `test_sweep_dynamic_forms_detected` (`via_percent_tuple` … `via_eval`) | Sítio por forma | ✅ |
| R5 base64/augassign/stringificação/include (Luna+peer) | `test_sweep_dynamic_forms_detected` (`via_b64`, `via_augassign`, probes `probe_str*`, `probe_macro.c` uso) | Sítio por forma | ✅ |
| R6 multigen/`__import__`-var/`exec` const | `test_sweep_dynamic_forms_detected` (`via_multigen`, `via_import_var`, `via_exec_global`, `via_exec_bytes`) | Sítio (banida/proibição) | ✅ `<BANNED_CALL>`/marcador |
| R6 `#/**/x`, macro function-like | Probes `probe_comment_str.c`, `probe_funlike.c` | Stringify + 2 usos | ✅ |
| R6-PEER-01 getattr-concat/map-filter/translate/macro-arg/variádica | `via_getattr_concat`, `via_map_filter`, `via_bytes_translate`, `probe_funlike_arg.c`, `probe_variadic.c` | Sítio por forma | ✅ |
| R7-01 fabricação pública (`attest`/dataclass/derived-string) | `test_central_factory_gates_formal_births` | Rejeição (TypeError/ValueError) | ✅ todas levantam; positivo só via solver real |
| R7-02 módulo novo `return VerdictStatus.PROVED` / `formal_verdict(attest(...))` | `test_sweep_counterproof_injected_emissions_fail` (rogue_new/rogue_call) + mutação em função allowlistada | Sítio inesperado | ✅ `<FORMAL_REF>`/`<FORMAL_CALL>` |
| R7-03 `_applied_status(None)` | `test_applied_status_none_is_neutral` (helper + consumidor) | Neutro observado | ✅ `APPLIED_VALIDATED` |
| R7-04 GBNF duplicado/claim falsa | `test_gbnf_tier_rule_matches_center` | Igualdade gerada×estática×parser | ✅ |
| UCN não portável (peer R6) | Seção C de `test_sweep_dynamic_forms_detected` (probe removido, justificativa no código) | Sem dependência de permissividade | ✅ removido; hex/octal compilados |

## Não reabrir

Lock `--require-hashes` + gate de docs fail-closed, igualdade de docs byte a byte, PLAN §11 factual, `STATUS_LINE` (agora também BF26-R7-01..04), resíduos nomeados das rodadas anteriores e o resíduo in-process declarado acima. Nenhum número é transferido de outro ambiente: cada execução abaixo nomeia comandos e ambiente.

## Pareceres arquivados

Integrais em `docs/project/auditoria-fase26/`: `AX-PHASE26-REAUDIT_9CCD3C1.md` (Luna R7) e `VEREDITO_F26_PEER_R7.md` (peer Muse R7).

## Números brutos (execução desta entrega)

Ambiente de todas as execuções abaixo: `~/work/AXIOM-0`, `.venv/bin/python3` 3.14.4, gcc 15.2.0 (Ubuntu), Node ausente (`which node` vazio — o teste JS do playground é não executado/skip, ver abaixo), mkdocs do venv/lock. Nenhum resultado é transferido de outro ambiente.

| Comando | Resultado bruto |
| --- | --- |
| `.venv/bin/python3 -B -m unittest tests.adversarial.test_phase26_tier_fidelity_suite` | 35 testes, OK, 0 skipped (33 da R7 + `test_applied_status_none_is_neutral` + `test_gbnf_tier_rule_matches_center`; factory reescrito como rejeição de fabricação) |
| `.venv/bin/python3 -B -m unittest discover -s tests -p "test_*.py"` | 348 testes, OK, 1 skipped — `test_playground_detector_generic_and_executable` (skip: Node ausente, JS não executado neste ambiente) |
| `.venv/bin/python3 -B -W error::ResourceWarning -m unittest tests.adversarial.test_phase24_zero_trust_suite tests.adversarial.test_phase26_tier_fidelity_suite` | 49 testes, OK, 0 `ResourceWarning` |
| `.venv/bin/python3 -B scripts/build_documentacao.py` (mkdocs strict) | rc=0 — 178 páginas-fonte, 223 arquivos gerados; gate de igualdade byte a byte verde na suíte |
| Varredura decidível R8 (inventário exato) | 254 sítios = 142 anteriores (48 nascimentos centrais `tiers.py` + 20 token central C + 74 marcadores de defesa) + 112 sítios `<FORMAL_REF>`/`<FORMAL_CALL>` allowlistados por ponto exato com evidência; 0 inesperados, 0 faltantes |
| Reproduções pré-correção (sobre `9ccd3c1`) | `formal_verdict(attest_smt_proof("fabricated",1))` = `PROVED`; `SmtEvidence` direto = `EQUIV_PROVED`; derived com enum e com string `"PROVED"` = `APPLIED_PROVED`; `_applied_status(None)` = `APPLIED_PROVED`; módulo rogue `return VerdictStatus.PROVED` com coletor `[]`; `gbnf_gen` com 0 refs a `DeclaredTier` e regra `tier` estática nos dois `.gbnf` |

Estado de entrega: Fase 26 `READY_FOR_REAUDIT` sobre esta correção; `CLOSED_VERIFIED` vedado até correção e reexecução independente dos dois validadores nos seus ambientes nomeados (comandos e contagens acima); Fase 27 PLANNED (herda guard/status/campos sem redefini-los). Nada foi promovido pelo executor. Prompt de validação atualizado com adendo da rodada 8 (`PROMPT_VALIDACAO_F26.md`).
