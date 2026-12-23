---
title: F38/F39 — relatório de execução (AX-LOCAL-ORACLE)
tier: archive
lang: pt
source: docs/project/auditoria-fase39/AX-PHASE39-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase39/ax-phase39-001-relatorio/index.html
---

# F38/F39 — relatório de execução (AX-LOCAL-ORACLE)

Estado do candidato: READY_FOR_REAUDIT (executor). F39 `IN_PROGRESS` no ledger; `CLOSED_VERIFIED` somente pelo processo independente. F40–44 permanecem `PLANNED`.

## Base, autorização e ambiente

- Base: `f4e905a0daf918b6c5062f9cba5be1f84a060806` (main pós-fechamento F38 R6). Worktree `/home/juan/work/AXIOM-0-f39`, branch local `f39/exec`; `main` e `f38/exec` preservadas. Sem push/PR/Pages (dependem de autorização específica).

- Ambiente: Linux x86_64 (WSL), CPython 3.14.4 em venv novo (`pip install --require-hashes -r requirements.lock` + editable `--no-deps`), Node v22.20.0 no PATH, gcc 15.2.0, Z3 4.13.4 do lock. Números abaixo são deste ambiente e não são transferidos.

- Abertura e baseline em `AX-PHASE39-000_ABERTURA.md` (F38 demo positivo rc=0; negativo adulterado em cópia rc=1; contratos CLI/MCP pré-mudança: check `--json` F26 e 30 ferramentas MCP).

## Decisão medida de solver (ratificação pendente de dono/peer)

O teto inicial do prompt, `rlimit=200000`, fez a obrigação seq=8 de `reserve_budget` retornar `unknown` (reason `canceled`, rlimit esgotado — também com timeout de 5000 ms). Medição executada: 200000 → INCONCLUSIVE; 500000 → INCONCLUSIVE; 1000000 → VERIFIED. `reconcile_delta` e `01_soma_limitada` passam já em 200000. Configuração F39 adotada e registrada no descriptor: `rlimit=1000000`, `timeout_ms=3000`, `random_seed=0`, `QF_BV`, Z3 `4.13.4.0` do lock com digest do artefato carregado no recibo. Sem promessa de determinismo de tempo/witness entre versões.

## Matriz de gates

| Gate | Positivo observado | Contraprova obrigatória | Observado | Estado |
| --- | --- | --- | --- | --- |
| G39-INTERFACE | Descriptor CLI/MCP iguais; gramática com digest; scoped GBNF do alvo gerado | Campo extra e schema v99 → `INVALID_REQUEST` (rc=2) | `test_descriptor_cli_and_mcp_agree`, `test_closed_schema_rejects_extras_and_wrong_version`, `test_scoped_grammar_for_corpus_target` OK | Verde (local) |
| G39-CONTAINMENT | Check puro real VERIFIED dentro dos tetos; worker recolhido | Oversized recusado antes do spawn (módulo worker inexistente ainda retorna LIMIT); worker lento/tagarela/crash/truncado contidos sem veredito formal | `test_oversized_source_rejected_before_spawn`, `test_worker_timeout_talkative_crash_truncated_are_contained` OK | Verde (local) |
| G39-RECEIPT | Corpus 6 casos VERIFIED/REFUTED com obrigações reais (seq/kind/SMT2/result), PRE satisfatível registrada; replay 6/6 duas execuções | Adulterar SMT2, truncar obrigação ou trocar sujeito no manifesto reprova o replay; rlimit 200000 na reserva fica INCONCLUSIVE, nunca PROVED | Execuções do replay e controles executados; recibo sem timestamps/paths temporários nas obrigações | Verde (local) |
| G39-REPARO | Patch A `PREVIEW_ACCEPTED` (só `target.BODY`), casos antigos + regressão verdes, originais byte-idênticos | Patch B PROVED isolado barrado por `SCOPE_VIOLATION` (PRE, x=7 excluído do fixture); C `REVISION_MISMATCH`; D `UPGRADE_REQUIRED`; TEST tocado → SCOPE_VIOLATION; CAPS tocado → recusa explícita | Cenários A/B/C/D e controles dirigidos executados via adapter, CLI e MCP | Verde (local) |
| G39-FUBU | Exercício local rotulado fixture reusa o formato do harness F38 | Fixture jamais rotulado como sessão fria; sem sessão separada autorizada para a F39, a amostra live fica pendente declarada | `test_fixture_exercise_is_labelled_not_cold` OK; nenhuma sessão fria executada nesta fase | Pendente externo declarado |
| G39-REGRESSAO | Suíte F39 15 OK; regressões F20/F26/F29/F30/F31 90 OK; F38+F36+F37+postcycle+P16+P7 no conjunto combinado 73 OK; builder 2× limpo | Sweep F26 exigiu inventário justificado dos novos sites (sem mintear veredito fora de `tiers.py`); contagens MCP atualizadas (30→32 tools, 2→3 resources) | Números brutos por ambiente abaixo; make test completo registrado no fechamento | Verde (local) |

## Fronteiras honestas

- O sink de obrigações é opt-in: sem ele, o verificador legado é byte-comportamental (parâmetros/recordes só existem com o sink do worker; a suíte F26 completa passa).

- Descrição de propriedade por obrigação: a primeira query de cada prova é a satisfatibilidade da PRE (`pre_sat`); as demais são queries de verificação da cápsula com digest SMT2 exato — o núcleo não rotula cada query interna por cláusula.

- O worker não é sandbox contra código hostil no mesmo UID; pressupõe toolchain confiável (declarado no prompt).

- Perfil piloto rejeita Decimal/multi-nó/imports como `UNSUPPORTED` mesmo quando o verificador legado os prova (controle executado com `19_decimal_fatura.ax`).

- Sem sampler novo: gramática servida é a existente (`axiom://grammar`, digest no descriptor) e o contexto com alvo é o `grammar --scoped` legado.

## Comandos de reexecução

```
python -B -m unittest tests.adversarial.test_phase39_local_oracle_suite -v
python -B scripts/f39_replay.py --corpus tests/fixtures/f38_f39/f39 --json
make test PYTHON="$(command -v python)"
python -B scripts/build_documentacao.py   # duas vezes; árvore limpa
```

Prompt curto ao validador: reexecutar a suíte F39 e o replay do corpus; conferir os cenários A/B/C/D do F39-REPARO a partir dos fixtures; adulterar um digest SMT2 do manifesto e confirmar reprovação; confirmar o inventário do sweep F26; e ratificar ou ajustar a decisão `rlimit=1000000` registrada acima.

## Números brutos finais (ambiente desta execução)

- make test completo sobre o candidato integrado (venv do worktree, Python 3.14.4, Node v22.20.0): descoberta principal Ran 525 tests OK; descoberta adversarial Ran 392 tests OK; zero failures, zero errors, zero skips de unittest nas duas. A primeira corrida registrou 6 falhas de asserções de status travadas no estado anterior (Fases 27/28/32/33/34/35 esperando "Fase 38 IN_PROGRESS" no STATUS_LINE), corrigidas para o estado vigente e reverificadas; o rerun completo acima é a evidência válida.

- Dedicada F39: Ran 15 OK. Regressões F20/F26/F29/F30/F31: Ran 90 OK. Conjunto combinado F39+F38+F36+F37+postcycle+P16+P7: Ran 73 OK.

- Replay do corpus: 6/6 match em duas execuções limpas independentes (geração do manifesto e replay).

- Builder: duas passagens strict idênticas; árvore versionada reproduzida byte a byte após os commits (conferido no HEAD final do candidato).

## Correção obrigatória do peer (R2) — validação parental do resultado

O parecer R2 aprovou os gates locais sobre 3d2eeb4e e ratificou rlimit=1000000, com uma correção obrigatória na promoção: o pai aceitava o resultado do worker além do envelope. PoC do peer com worker forjado (sujeito 000...0, receipt vazio) cunhava VERIFIED/PROVED sem vínculo. Correção aplicada: run_check agora exige operation="check", subject_sha256 igual ao sujeito calculado, status no conjunto fechado de check e, para VERIFIED, verification_status PROVED com recibo ligado ao sujeito, obrigações não vazias bem-formadas (seq, digest SMT2 de 64 hex, resultado sat/unsat/unknown) e pre_satisfiable=True; divergência vira INFRA_ERROR/WORKER_BAD_RESULT sem veredito. Contraprovas travadas na suíte com dois workers forjados (sujeito zerado; sujeito correto com obrigações vazias), ambos rejeitados. A amostra fria live segue pendente declarada; F39 permanece IN_PROGRESS até promoção + evidência externa ou decisão registrada do dono.
