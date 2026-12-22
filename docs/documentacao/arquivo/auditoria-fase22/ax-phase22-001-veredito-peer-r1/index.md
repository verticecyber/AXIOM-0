---
title: Veredito Peer R1 — Fase 22 (AX-NATIVE-SAFE) — REPROVADA (2 bloqueios)
tier: archive
lang: pt
source: docs/project/auditoria-fase22/AX-PHASE22-001_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase22/ax-phase22-001-veredito-peer-r1/index.html
---

# Veredito Peer R1 — Fase 22 (AX-NATIVE-SAFE) — REPROVADA (2 bloqueios)

Arquivado em 2026-12-14 a partir do veredito do auditor peer independente (executor: Muse Ember; auditor não escreveu o código). HEAD auditado: 2cb51ab26ed53626e5a36e4e93835a6a305a89db. Ambiente do auditor: Python 3.12.3, z3 4.13.4, cryptography 44.0.0, gcc 13.3.0; venv zerado com --require-hashes (instalou); binários -O1/-O2 -Werror limpos e ASan/UBSan limpos.

VEREDITO FINAL: REPROVADA — REJECTED_WITH_BLOCKERS. Não recomendada CLOSED_VERIFIED. Status da fase permanece READY_FOR_REAUDIT (rodada 2 corretiva abaixo; sem promoção).

## Números brutos do auditor

- Matriz congelada: 34 testes OK, 10 expected failures; diff contra ca85787 só remove os 5 @expectedFailure da F22 (asserções intactas).

- Suíte F22: 15/15 OK (incl. fuzz de 5.000 do executor).

- Suíte completa: 257 testes, 10 expected failures, 1 falha de timing sob carga paralela dos PoCs (test_phase7 test_04 67,16ms ≥ 5,0ms), verde isolado (0,089ms warm check / 1,516ms warm run) — flake declarado, não falha funcional.

- Fuzz próprio (semente 20261214, 5.000 vetores, metade check, metade build x86_64, ASan/UBSan): 0 falhas.

## Bloqueio 1 — P0-01: INTERVAL_VERIFIED vácuo (zero obrigações)

Programa sem SPEC:, com SPEC: vazio, só com PRE: ou só com TEST: recebia INTERVAL_VERIFIED rc=0 sem nada decidido (o Python rejeita o mesmo programa). PoC do auditor:

```
cat > /tmp/nospec.ax 64KB dinâmico; 128 GUARDs falha limpa; multi-node rc=2 nos alvos single-node; cadeia de 16 nós builda (check rejeita POST via CALL, fail-closed) |
| P1-03 | APROVADA | Fronteiras Int64 exatas ±1, hex idem, Decimal escalado na fronteira, nunca clamp |
| P1-07 | APROVADA | NUL/overlong/surrogate/UTF-8 truncado/0xFE/0xFF rc=1; >256KiB rc=1 |
| P1-08 | APROVADA | Nomes com }/"/;/espaço rc=1; ; em string é dado |
| P1-13 | APROVADA | Gate rc=2 em decls/caps/calls efetivos; Python C11 sem handler = 1007 |
| P2-03 | APROVADA | -O1/-O2 -Werror limpos sem -Wno-* |
| P2-04 | APROVADA | Multi-node rc=2; overflow AArch64 inalcançável sob limites, declarado |
| P2-07 | REPROVADA | Bloqueio 2 (profiles); demais itens do gate conferidos linha a linha (27 opcodes rc=2, tipos rc=2 — Map sai rc=1 sintático, divergência menor registrada —, tier, params/args, opcode desconhecido rc=1) |
| RT-03 | APROVADA | Saturação __int128 sem UB nos PoCs extremos |
| RT-04 | APROVADA | Idem P2-03 |
| RT-05 | APROVADA | Ciclo auto/mútuo rc=2; fuzz sem crash |

Paridade conferida: hash Python×C nos 4 arquivos da Fase 16 + sintéticos (vírgula em string não-comutativa, DECREASES:); fuel_accumulator.ax: check rejeita, build+run devolvem 55.

## Limitações do auditor (declaradas)

Overflow AArch64/labels não exercitados por vetor direto (inalcançáveis sob os limites do parser); fuzz cobre check/build x86_64; suíte completa com 1 flake de timing sob carga (verde isolado); mesma família de modelo do executor (independência de processo/execução); confirmação cross-family segue desejável como nota.

## Rodada 2 (resposta do executor)

- Vácuo: check agora rejeita qualquer nó com zero cláusulas POST (no POST obligation … fail-closed, never vacuous), antes do passe POST/INV — cobre sem-SPEC, SPEC vazio, só-PRE, só-INV e só-TEST. hash segue sem gate/veredito.

- Profiles: ax_subset_gate rejeita rc=2 qualquer profile fora de {@core,@verified,@systems,@finance} em check/build/run.

Testes novos na suíte da fase: test_check_rejects_vacuous_no_post_obligation e test_gate_rejects_prohibited_profiles_on_verdict_commands (5 profiles × check/build/run rc=2 + hash rc=0). Adaptação colateral declarada: o programa ruim do test_phase12.test_03 ganhou POST: OUT == 0 decidido para que a rejeição exercitada continue sendo a de TEST vector (SPEC_TEST_VECTOR_CHECK), preservada a intenção do teste.

Evidência da rodada 2: suíte F22 17/17 OK; suíte completa 259 testes OK (10 expected failures) reexecutada após os fixes (257 da R1 + 2 testes novos da rodada; contagem corrigida no arquivamento do veredito R2, que registrou a divergência). Nova re-auditoria dos dois PoCs + regressão completa pendente (adendo em PROMPT_VALIDACAO_F22.md). Sem promoção.
