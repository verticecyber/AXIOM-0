---
title: Relatório corretivo 3 — Fase 26 (bloqueador BF26-R2-01)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-004_RELATORIO_CORRETIVO3.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-004-relatorio-corretivo3/index.html
---

# Relatório corretivo 3 — Fase 26 (bloqueador BF26-R2-01)

Baseline: `9db85df`. Pareceres: peer Muse (`VEREDITO_F26_PEER_R3.md`, arquivado aqui) e Luna (`AX-PHASE26-REAUDIT_9DB85DF.md`, arquivado aqui) — ambos REPROVADOS pelo mesmo bloqueador; plano aprovado nos demais itens (BF26-01 literal, BF26-02 Phase 5, B-R2-02 JS com Node, recibo swarm, upsert neutro, ramos pendentes, guard/lote/proofs). Status público sincronizado para o estado factual (correção R2 publicada em `9db85df`; re-auditoria dupla reprovada (BF26-R2-01); rodada 3 em curso; `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED) em README, REMEDIATION, PLAN §9, GOV e `docs/study/status.html`; docs gerada regenerada neste commit.

## Bloqueador reproduzido → correção → trava

| ID | Reprodução (pré-correção, neste HEAD) | Correção (opção a do prompt) | Teste que trava |
| --- | --- | --- | --- |
| BF26-R2-01 | 7 formas executam `PROVED` e escapam do coletor anterior: `"PRO"+"VED"`, `"".join([...])`, `chr(80)+"ROVED"`, `"{}VED".format("PRO")`, f-string `f"{'PRO'}VED"`, `bytes([...]).decode()`, `"%sVED" % "PRO"` — inventário idêntico; idem concat dentro de `synthesize_program_cegis` | Constant-folding no coletor do sweep: avaliação estática de BinOp (+, %, *) sobre constantes, JoinedStr com interpolações constantes, `chr()`, `join`/`format`/`format_map` sobre constantes, `bytes([...]).decode()`; valor dobrado contendo `PROVED` vira sítio por ocorrência (sem truncamento). Fragmentos constantes de JoinedStr não-dobrável são juntados e também registrados | `test_sweep_dynamic_forms_detected` (7 formas executadas + detectadas; injeção concat na função autorizada vira sítio novo inesperado) + `test_proved_sweep_sites_exact` (65 sítios) + contraprovas anteriores mantidas (função nova, arquivo novo, same-function literal) |

Resíduo declarado do folding: composição envolvendo valores não-constantes (variáveis, chamadas, subscripts) não é dobrada — exceto fragmentos constantes de JoinedStr (juntados e registrados). Um emissor que monta `PROVED` só a partir de valores runtime (nenhum fragmento constante `PROVED`-contendo) não é detectado pelo sweep estático; a mitigação é que status emitidos no código passam pelos pontos inventariados (verificação centralizada) e qualquer forma nova descoberta pelos validadores reprova a rodada — risco assumido e nomeado, não escondido.

## Ressalvas

- R26-DOC-01: textos sincronizados (acima); a página gerada é regenerada neste commit a partir das fontes sincronizadas.

- R26-HYG-01: já corrigido na rodada 2 (handles fechados no coletor); mantido e reexecutado sob `-W error::ResourceWarning` nesta rodada (F26 e F24 limpas).

- Arquivamento integral: Luna R1 (`..._C592887.md`), R2 (`..._9EF7FF5.md`) e R3 (`..._9DB85DF.md`) + Muse R3 (`VEREDITO_F26_PEER_R3.md`) arquivados como arquivos nesta pasta. Os pareceres do Muse das rodadas corretivas 1–2 não foram recebidos como arquivos (só os resumos nos prompts do dono, aplicados e registrados nos relatórios das rodadas) — ausência declarada nominalmente, nenhum arquivo fabricado.

## Não reaberto (aprovado nos dois pareceres)

Guard F-02, lote, proofs com assert/hash/reexecução UNSAT, swarm sem `PROVED` em tier fraco e com rótulo em SMT, upsert neutro, exporter vazio, graph_commit SMT-falso, equivalência fuzz sem propriedade recusada, Phase 5 aninhado detectado, harness JS verde com Node (ambiente do Muse: completa 343 OK 0 skipped).

## Números brutos (execução desta rodada)

```
Suíte F26:                                      Ran 31 tests OK
Suíte completa:                                 Ran 344 tests OK (skipped=1)
  skip ID (só neste ambiente): test_playground_detector_generic_and_executable (Node ausente)
F24 sob -W error::ResourceWarning:              Ran 14 tests OK, 0 warnings
F26 sob -W error::ResourceWarning:              limpa (handles fechados)
Docs gerada:                                    mkdocs build --strict OK
Ambiente: Python 3.14 (.venv), z3 4.13.4, gcc presente, Node AUSENTE, rustc ausente
```

Os números exatos da completa são os da execução registrada na mensagem do commit desta rodada (rodadas antes do commit, com `discover -s tests`). Nada promovido: entrega `READY_FOR_REAUDIT`; fechamento exige reexecução independente dos dois validadores incluindo as formas dinâmicas (prompt atualizado com adendo da rodada 3).
