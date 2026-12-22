---
title: AX-PHASE26-010 — Correção local da Rodada 9
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-010_RODADA9_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-010-rodada9-relatorio/index.html
---

# AX-PHASE26-010 — Correção local da Rodada 9

Errata (rodada 11, 2026-12-16): a linha de estado abaixo descreve o instante pré-publicação. A correção da rodada 9 foi publicada em `796c5de` e reprovada pela reauditoria peer (BF26-R9-PEER-01/02/03); ver `AX-PHASE26-011_RODADA10_RELATORIO.md` e `VEREDITO_F26_PEER_R10.md`.

Data: 2026-12-16 Checkout: `/home/juan/work/AXIOM-0` HEAD examinado: `471a1e9bd56ac342cf1f995b422dd92b5db5b89b` Estado: alterações locais não commitadas; nenhum push; Fase 26 continua `READY_FOR_REAUDIT`.

## Parecer de execução

A rechecagem adversarial reproduziu três caminhos do R8 que permitiam status formal sem a evidência correta:

- `verify_tensor_intervals` emitia `PROVED` mesmo quando a criação de solver Z3 era substituída por uma função que falhava; o resultado ainda trazia evidência com engine `z3-tensor-interval`.

- O inventário AST não reconhecia emissão por aliases de `VerdictStatus`, fábricas formais e imports de módulo.

- Uma evidência SMT real de nó podia ser reutilizada em equivalência ou derivação de outro escopo, porque não carregava tipo de prova e sujeito esperado.

A correção foi feita no checkout local e validada. Este parecer não é reauditoria externa e não promove a Fase 26.

## Alterações

- Proveniência: `SmtEvidence` agora carrega `proof_kind` e `subject_digest`; os consumidores formais validam ambos. As fábricas são privadas e recebem evidência, hash e tipo de prova esperados. `_derived_formal_status` exige alvo `VerdictStatus` tipado e rejeita string, booleano, engine, contagem e evidência com escopo incompatível.

- Consumidores: verificador de nó, equivalência, agregado, Registry, graph, synth e lens vinculam evidência ao nó ou par realmente verificado. O Registry valida cada cápsula formal antes de publicar status qualificado.

- Tensor: o envelope intervalar só gera evidência depois de uma consulta real Z3 `QF_LRA` que procura contraexemplo para todas as cláusulas POST e regras do tipo de saída. `unsat` é o único resultado que permite mint; `sat` rejeita com witness e `unknown` retorna `UNKNOWN_TIMEOUT`. `SPEC INV` é recusada explicitamente porque esse avaliador intervalar não modela invariantes.

- Sweep: resolve aliases de imports absolutos/relativos, aliases de módulo, atribuições simples encadeadas e consultas `getattr` a membros formais; chamadas de emissão aliased viram sítios do inventário. As mutações são compiladas e precisam aparecer como sítios inesperados; o teste não executa uma fabricação positiva de status como sucesso.

- Graph: `_applied_status(None)` permanece neutro.

- Documentação: README, REMEDIATION, fonte única do builder e HTML gerado refletem a correção local e a barreira `CLOSED_VERIFIED`.

## Validação executada

Ambiente observado: Python 3.14.4, Z3 4.13.4, GCC 15.2.0; Node não instalado.

- Suíte completa: 347 passed, 1 skipped, 32 subtests passed, em 367,64 s. O skip é `test_playground_detector_generic_and_executable`; execução JavaScript não ocorreu por falta de Node.

- F24 + F26 com `ResourceWarning` promovido a erro: 49 passed, zero warnings/falhas.

- Fase 26 + Phase 9 numérica/tensorial, antes da guarda final de `INV`: 43 passed; a versão final, incluindo a nova contraprova de `INV`, passou na suíte completa.

- Builder oficial `MkDocs --strict`: 179 páginas-fonte, 224 arquivos, 27,46 MiB.

- Gate de igualdade da documentação gerada + sincronização do status: 2 passed.

- `git diff --check` dos arquivos-fonte, excluindo `docs/documentacao/`: passou. O MkDocs acrescenta linhas com whitespace de template no HTML de navegação ao incluir o novo relatório; o gate de igualdade byte a byte confirma que a saída gerada corresponde à fonte.

- O teste do caminho tensorial observou chamada a `SolverFor("QF_LRA")` e verificou que o artefato contém a consulta de contraexemplo e `check-sat`.

Durante o processo, as execuções iniciais encontraram falhas e elas foram corrigidas antes da validação final: hash de escopo/import na equivalência, fixture do exporter com hash incompatível, reconstrução de HTML desatualizado, marcador normativo do status e fixture de invariantes. A execução integral final passou após essas correções.

## Limites e estado

Node ausente significa que o detector do playground foi validado estaticamente, sem executar o JavaScript. A suíte C executou no GCC 15.2.0. Não houve reauditoria independente; portanto, Fase 26 permanece `READY_FOR_REAUDIT` e `CLOSED_VERIFIED` continua vedado até outro auditor reexecutar os PoCs no estado final.

Nenhum código foi commitado ou publicado. HEAD segue `471a1e9`; as alterações ficam no working tree para revisão.
