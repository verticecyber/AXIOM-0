---
title: AX-PHASE26-012 — Correção da rodada 11
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-012_RODADA11_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-012-rodada11-relatorio/index.html
---

# AX-PHASE26-012 — Correção da rodada 11

Base publicada: cb8f853

Estado: correção R11 pronta para reauditoria; Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED continua vedado; Fase 27 permanece PLANNED.

## Bloqueadores tratados

- BF26-R10-PEER-02 — bindings não cobertos pelo sweep. O coletor AST da suíte passou a registrar estruturalmente bindings cujo valor pode referir o enum ou uma fábrica formal, e a resolver referências por container, walrus, destructuring, subscript, parâmetros/defaults, loops, comprehensions, with/as, handlers, match, mutações e retornos locais. As cinco formas peer (walrus, dict-subscript, lambda default, alvo de comprehension e except-handler) continuam executáveis nos fixtures: cada uma retorna PROVED e o gate exige que cada sítio seja inesperado. Doze variações adicionais também executam PROVED e são detectadas: subscript de lista/tupla, expressão condicional, dict local e store, next/iter, match, generator expression, retorno de função local, append, chamada de lambda e starred unpack. Os cinco casos R9 (tuple/list unpack, default, for e with) continuam travados na mesma regressão.

- BF26-R10-PEER-01 — alegações de publicação falsas. README, REMEDIATION_STATUS, STATUS_LINE e HTML gerado descrevem R10 como publicada em cb8f853 e reprovada. Um teste proíbe formulações de estado pendente/local/não publicado nas superfícies normativas.

- Timeout observado no gate completo. A primeira execução de make test falhou em test_03_finance_bitvec128_exact_dmul_ddiv: QF_BV-Decimal128 retornou UNKNOWN_TIMEOUT no limite interno de 2000 ms, embora o mesmo teste passe isolado e a cápsula permita 5000 ms. A origem foi limite de execução real, não contaminação de estado. Z3_OBLIGATION_TIMEOUT_MS foi alinhado de 2000 para 5000 ms, sem elevar Z3_CAPSULE_TIMEOUT_MS (continua 5000 ms) e mantendo UNKNOWN_TIMEOUT fail-closed. O teste financeiro passou isolado após o ajuste e no gate completo.

## Execução

Ambiente deste checkout WSL: Python 3.14.4, Node v22.20.0, gcc 15.2.0 e Z3 4.13.4. O resultado do Node veio do caminho explícito /home/juan/.nvm/versions/node/v22.20.0/bin e foi incluído no PATH do make test.

- Suíte F26: 37 testes, OK, em 16,596 s.

- Prova financeira isolada após o ajuste: 1 teste, OK, em 0,239 s.

- make test, descoberta principal: 350 testes, OK, 253,040 s.

- make test, descoberta adversarial: 217 testes, OK, 139,912 s.

- Total bruto do alvo oficial: 567 execuções de teste nos dois passes, zero falhas e zero skips. A verificação do playground com Node executou; não foi transferida de outro ambiente.

- Primeira execução do alvo oficial, antes do ajuste: 350 testes, 1 falha por UNKNOWN_TIMEOUT de 2000 ms em QF_BV-Decimal128; log local em /home/juan/work/ax_f26_r11_make_test.log. A execução final aprovada está em /home/juan/work/ax_f26_r11_make_test_final.log.

## Escopo publicado nesta rodada

A mudança de produção é uma linha em axiomc/multi_theory.py: o limite por obrigação passa a coincidir com o teto já existente da cápsula. A expansão do critério estrutural e os fixtures ficam em tests/adversarial/test_phase26_tier_fidelity_suite.py. O veredito peer R10, recebido no contexto desta tarefa, foi arquivado como transcrição em VEREDITO_F26_PEER_R10.md. O prompt de reauditoria foi ampliado para exigir os PoCs R10/R11.

Build documental estrito executado com scripts/build_documentacao.py --output docs/documentacao: 183 páginas-fonte, 228 arquivos gerados, 28,14 MiB; MkDocs strict OK em 4,13 s. O HTML gerado foi reconstruído a partir dos arquivos fonte do repositório. A mensagem de commit deve corresponder a estes arquivos e manter explicitamente READY_FOR_REAUDIT, CLOSED_VERIFIED vedado e Fase 27 PLANNED.

## Limite de conclusão

Os gates locais desta rodada passaram, mas o HEAD de R11 ainda precisa de reauditoria independente que reexecute os PoCs. Este relatório não concede promoção.
