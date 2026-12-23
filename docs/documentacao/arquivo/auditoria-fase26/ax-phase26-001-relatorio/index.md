---
title: Relatório Técnico — Fase 26 (AX-TIER-FIDELITY) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-001-relatorio/index.html
---

# Relatório Técnico — Fase 26 (AX-TIER-FIDELITY) — `READY_FOR_REAUDIT`

Baseline: `bb21cddd`→`b21cddd` (abertura docs) sobre `9b09cc2`. Status final: `READY_FOR_REAUDIT` — não promovido. Promoção somente após re-auditoria externa (`PROMPT_VALIDACAO_F26.md`). Design: `AX-PHASE26-000_DESIGN.md`. Ambiente: `.venv` do repo (Python 3.14, z3 4.13.4), gcc presente, Node ausente (1 skip declarado), rustc/endpoint ausentes (não usados nesta fase). Nenhuma dependência alterada (venv zerado não reexecutado).

## 1. Mapa item → correção → evidência executada

| Item | Correção | Evidência |
| --- | --- | --- |
| A — varredura `PROVED` | Inventário recursivo `axiomc/**` + backend C com classificação (status emitido / token de tier / stage de erro) e allowlist por ocorrência justificada, travada por teste | `test_proved_sweep_allowlist` verde; ocorrência nova fora da tabela reprova a suíte |
| A — `synth.py` | `SYNTHESIZED_PROVED` só com `PROVED` SMT da cápsula (com/sem holes); estática-only ⇒ `SYNTHESIZED_STATIC_ONLY` | POST falso sem holes ⇒ `SYNTHESIZED_STATIC_ONLY`; CEGIS válido ⇒ `SYNTHESIZED_PROVED` bindings 5/10 |
| A — `swarm.py`/`net_swarm.py` | Tentativa registra o status real do verificador; stage `ALL_GATES_PASSED` (nunca `ALL_GATES_PROVED`) | Swarm loopback com fill runtime: record `RUNTIME_CHECKED_ONLY`/`ALL_GATES_PASSED` |
| A — MCP check agregados | Records com status/tier/`assurance_kind`/`properties_checked`/`properties_instrumented`/`samples_checked` por cápsula; agregado homogêneo/misto fechado; precedência de lote `PARTIAL_REJECTED` &gt; `INCONCLUSIVE_PARTIAL` &gt; sucesso | Suíte F26: runtime⇒`RUNTIME_GUARDED`, fuzz⇒`VERIFIED_FUZZ_BOUNDED`, SMT⇒`PROVED`, SMT+runtime⇒`VERIFIED_MIXED_TIERS`, SMT+fuzz-sem-propriedade⇒`PARTIAL_REJECTED`, SMT+timeout sintético⇒`INCONCLUSIVE_PARTIAL` |
| A — build tools | `BUILT` separado de `verification_status`/`assurance_kind`/records; gate aceita só agregados aceitos | `build_wasm` runtime POST-falso ⇒ `BUILT`+`RUNTIME_GUARDED`; POST falso SMT ⇒ não-`BUILT` |
| A — `proofs[]` (V2-02) | Entrada só com obrigação SMT codificada: PRE+obrigação com asserts, reexecutável, hash conferido; não-SMT ⇒ `verification_artifacts proved=false` | SMT válido: asserts presentes + reexecução z3 UNSAT confere; runtime: `proofs=[]` |
| A — graph_commit | Commit permitido com garantia explícita: `assurances_present` (conjunto) + `aggregate_status` homogêneo/misto; descrição sem "100% proved" | Runtime POST-falso: `OPEN_RUNTIME_GUARDED`, commit `COMMITTED` c/ `runtime_check` declarado, arquivo gravado |
| B-01/V2-01 — guard F-02 | `NO_OUTPUT_PROPERTY` na fonte do fuzz do verificador, fora de `ACCEPTED_VERDICTS`, antes de aceitar/publicar nas cinco superfícies | API/CLI/MCP/graph/Registry recusam fuzz sem propriedade; controles positivos aceitos; legado nunca lê sucesso |
| B-02/V2-01 — lote | Regra escrita e implementada: item recusado/inconclusivo impede sucesso agregado e publicação da cápsula afetada (lote recusado como um todo no publish) | Dois lotes adversariais verdes na suíte |
| B-03/V2-03 — instrumentado≠avaliado | `properties_instrumented` (compilados) ≠ `properties_checked` (avaliados); sem run observado, runtime = `RUNTIME_GUARDED` (agregado/graph/`publish_status`); `VERIFIED_RUNTIME_CHECKED` só com run (`properties_checked>0`); contadores por garantia/cápsula, nunca somados entre unidades | `axiom_run` runtime ⇒ `VERIFIED_RUNTIME_CHECKED`; check sem run ⇒ `RUNTIME_GUARDED`, checked=0 instrumented=1 |
| C — definições | `properties_checked`/`properties_instrumented` e `assurance_kind` ∈ {formal, bounded_sampling, runtime_check} fechados na 26; Fase 27 herda sem redefinir | Campos em todos os records/resultados |
| D — `PUBLISHED` | `publish_status` qualificado primário em CLI/MCP/Registry (`PUBLISHED_SMT_PROVED`/`_FUZZ_BOUNDED`/`_RUNTIME_GUARDED`/`_RUNTIME_CHECKED`(só c/ run)/`_MIXED_TIERS`); legado `status="PUBLISHED"` mantido depreciado; asserts antigos intactos | Publish nos 3 tiers + MCP: legado lê publicado, novo lê qualificado; teste afirma legado ≠ verificado |
| F-03 — timeout | `UNKNOWN_TIMEOUT`/`SMT_TIMEOUT_FAIL_CLOSED` exatos, sem sucesso em CLI/MCP/graph/build/Registry | Sondagem sintética de adaptador ⇒ `INCONCLUSIVE_PARTIAL` (batch) |
| N-02 — equivalência | Fuzz ⇒ `EQUIV_FUZZ_BOUNDED` (+samples/properties), SMT ⇒ `EQUIV_PROVED`; guard sem propriedade nos dois lados | API + MCP `axiom_equiv` verdes |
| N-04 — LSP tier | Diagnóstico informativo (severity 3, `axiom-tier`) p/ tier fraco aceito; fuzz sem propriedade vira erro `FUZZ_NO_OUTPUT_PROPERTY` | `_compute_diagnostics` sondagens na suíte |
| TLS hygiene | Handshake explícito com close nos dois lados + `finally` no handler (o socketserver fechava o raw, não o SSLSocket reatribuído) | Suíte F24 sob `-W error::ResourceWarning`: 14 OK, 0 warnings (coluna separada, não-mascarável) |
| Docs gerada | `docs/documentacao/` regenerada (mkdocs strict OK, 156 págs-fonte) com numeração 26–32 e sem lag | Build strict verde; busca contém as fases novas |

## 2. Compatibilidade e migrações declaradas

- `SMTProofResult` ganha campos com default (`properties_checked`, `properties_instrumented`, `samples_checked`) — construtores existentes intactos; `obligations_checked` do fuzz passa a contar cláusulas (amostras em `samples_checked`).

- CLI `check`: agregado homogêneo runtime sem run passa a `RUNTIME_GUARDED` (antes: status da cápsula única); lotes com item recusado/inconclusivo agora são coletados e agregados (`PARTIAL_REJECTED`/`INCONCLUSIVE_PARTIAL`, rc=1) em vez de retorno antecipado no primeiro erro.

- MCP `axiom_check` não retorna mais cedo no primeiro erro: devolve records completos + agregado de lote (campo `status` muda para os nomes fechados; consumidores devem migrar para `verification_status`).

- Uma migração de assert declarada: `test_phase19` (fuzz `obligations_checked>=1000` → `samples_checked>=1000` + `obligations==1`), pela separação contadores/obrigacões.

- `publish_status` mistura publica como `PUBLISHED_MIXED_TIERS` (valor fechado adicional além dos três do plano, declarado aqui).

- Nenhuma asserção da matriz congelada foi alterada.

## 3. Números brutos (execução desta entrega)

```
Suíte F26 (test_phase26_tier_fidelity_suite):   Ran 18 tests OK
Suíte completa (discover -s tests):             Ran 331 tests OK (skipped=1)
  skip ID: test_playground_detector_generic_and_executable (Node ausente)
Suíte F24 sob -W error::ResourceWarning:        Ran 14 tests OK, 0 ResourceWarning
Docs gerada:                                    mkdocs build --strict OK (156 págs)
```

## 4. Limitações e divergências declaradas

- Divergência prompt × PLAN (registrada): o prompt de abertura cita a "barreira E"; o PLAN emendado (V2-01) a substituiu pelo guard na própria 26 — vale o PLAN. A promoção segue exigindo veredito externo (regra geral), e o gate da 26 inclui F-02 nas cinco superfícies com controles positivos.

- Timeout continua sondagem sintética de adaptador (nenhum timeout real de solver provocado); o aceite exige status/stage exatos.

- Swarm testado só loopback com worker local; sem worker externo.

- `docs/documentacao/` regenerada com o mkdocs presente neste ambiente ( churn de geração grande: árvore inteira recarregada com a numeração nova; conteúdo conferido por busca/nav íntegros).

- A Fase 27 herda guard/status/campos; nada da semântica completa do F-02 foi implementado aqui além do guard mínimo.
