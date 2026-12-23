---
title: Reauditoria adversarial independente — Fase 26, rodada corretiva 3
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_2F8B61B.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-2f8b61b/index.html
---

# Reauditoria adversarial independente — Fase 26, rodada corretiva 3

Parecer: REPROVADO. A correção R3 para as formas Python constantes foi reproduzida e passou. Um bloqueador novo permanece no sweep: composições estáticas de strings no C e emissores em headers C podem produzir `PROVED` sem criar sítio no inventário. Isso viola o aceite de varredura completa sob `axiomc/**`.

## Identificação e escopo

- Checkout examinado: `/home/juan/work/AXIOM-0`, branch local `main`.

- HEAD: `2f8b61b094bf83fba09cd0c09a494f06174d6a7c`.

- A árvore versionada estava limpa antes e permaneceu limpa depois das verificações. Não fiz alteração de código, documentação versionada ou commit.

- O commit corretivo `e5b110e` altera a suíte de varredura e documentos; não altera caminhos de produção em `axiomc/`. O HEAD atual acrescenta o ajuste documental da contagem exata.

- Não consultei nem atualizei o remoto; o parecer é sobre o checkout local acima.

## Bloqueador

### BF26-R3-01 — O sweep C não detecta emissores estáticos por concatenação nem analisa headers

O coletor em `tests/adversarial/test_phase26_tier_fidelity_suite.py` analisa Python por AST, `.c` e `.gbnf` por busca lexical, além de `native/axiom_native.c`. No ramo C, `_scan_c` procura strings que já contenham `PROVED` em um único literal. O walk não processa `.h`.

Reproduzi duas contraprovas em árvores temporárias, sem modificar o checkout:

- C `.c`, concatenação implícita: compilei uma função em `axiomc/experimental/probe.c` que retorna `"PRO" "VED"`. O compilador C concatena os literais e o executável imprimiu `PROVED`; o coletor retornou `collector_sites=[]` e `detected=False`.

- Header `.h`: compilei `axiomc/experimental/probe.h` com uma função que retorna o literal `"PROVED"`, chamada por um `.c` sem esse literal. O executável imprimiu `PROVED`; o coletor novamente retornou `collector_sites=[]` e `detected=False`, porque ignora `.h`.

O header do projeto `axiomc/data/axiom_rt.h` é consumido como runtime pelo código de geração C (`axiomc/resources.py` e `axiomc/codegen_c.py`), mas a busca direta nele não encontrou `PROVED`. Portanto, não afirmo que exista hoje um falso status público no header. O achado é que uma nova ocorrência compilável, dentro da árvore declarada pelo plano, passa pelo gate sem inventário nem reprovação. A concatenação C é constante em tempo de compilação e não é o resíduo Python não constante declarado no relatório R3.

O PLAN descreve a varredura como completa em `axiomc/`, incluindo o backend C, e exige que ocorrência nova não justificada reprove. O coletor e os testes atuais não satisfazem isso para essas formas.

Correção mínima para destravar: incluir headers C no conjunto de fontes analisadas e reconhecer concatenação adjacente de literais C antes de criar os sítios. Adicionar mutações de regressão compiladas para `.c` e `.h`, exigindo que cada uma gere sítio inesperado e falhe no gate; depois reexecutar a suíte F26 e a suíte completa. A allowlist só deve ser atualizada se o novo sítio tiver justificativa e gate comprovados.

## Matriz de validação

| Item | Execução/evidência | Julgamento |
| --- | --- | --- |
| 7 formas Python R3 (`+`, `join`, `chr`, `format`, f-string, `bytes.decode`, `%`) | `test_sweep_dynamic_forms_detected` executa e detecta as sete formas; também injeta concatenação em `synthesize_program_cegis`. Suíte F26 completa passou. | Aprovado nesta variante |
| Inventário Python por ocorrência | `test_proved_sweep_sites_exact` compara os 65 sítios com a allowlist; teste passou. | Aprovado nesta variante |
| Composição Python por valor não constante | Minha mutação temporária `emit(suffix) -> "PRO" + suffix`, chamada com `"VED"`, retorna `PROVED` e produz zero sítios. | Limitação reproduzida e declarada no relatório R3 e no adendo do prompt; não a trato como novo bloqueador porque o adendo pede que o resultado seja declarado. Continua sendo uma limitação do scanner estático. |
| Composição constante em C e extensão `.h` | Dois programas temporários compilados imprimiram `PROVED` com inventário vazio. | Reprovado — BF26-R3-01 |
| Fase 5 / staging | O teste adversarial cobre `.docs-build` aninhado e staging na raiz; passou. A suíte completa foi executada enquanto o staging raiz estava presente e o gate de idioma reportou 5.103 arquivos. | Aprovado |
| Higiene dos coletores | F26 e F24 foram executadas com `ResourceWarning` tratado como erro. | Aprovado nesses dois escopos |
| Harness JavaScript | Node não está instalado. O teste nominal foi executado e pulou com `node unavailable: detector validated statically`. | Não verificado em runtime neste ambiente |
| Documentação pública e gerada | README, Remediation, PLAN, GOV e status do site mantêm `READY_FOR_REAUDIT`, rodada 3 em andamento, fechamento vedado e Fases 27–29 planejadas. Build estrito e comparação do HTML passaram. | Aprovado quanto à consistência observada |

## Execuções e números brutos

Ambiente observado: Python 3.14.4, z3 4.13.4, gcc 15.2.0; `node` e `rustc` ausentes.

```
F26:                                Ran 31 tests in 8.108s — OK
F26 com -W error::ResourceWarning: Ran 31 tests in 7.789s — OK
F24 com -W error::ResourceWarning: Ran 14 tests in 5.118s — OK
Suíte completa (discover -s tests): Ran 344 tests in 322.756s — OK (skipped=1)
Skip nominal:                       test_playground_detector_generic_and_executable
Build oficial de docs --strict:     OK; 165 páginas-fonte, 210 arquivos, 24.67 MiB
Comparação HTML commitado × build:  210 arquivos em cada lado; diff vazio
```

O skip foi confirmado em execução isolada: 1 teste, 1 skip, 25.944s. O teste verifica condições estáticas antes do skip; a execução do JavaScript sob Node não foi possível. Não trato o resultado do ambiente do Muse como execução minha.

A suíte completa terminou sem falhas, mas não foi limpa de warnings: emitiu `ResourceWarning` em testes antigos de `tests/test_phase3_suite.py`, `tests/test_phase4_suite.py` e `tests/test_phase14_multitheory_synth_suite.py`. Os escopos F24 e F26 passaram sob `-W error::ResourceWarning`. O builder também imprimiu o aviso não fatal de fim de vida futuro do Material for MkDocs.

## Limites desta reauditoria

- Não executei o teste JavaScript com Node, indisponível no ambiente.

- Não reexecutei manualmente cada PoC de todas as superfícies aprovadas nas rodadas anteriores; executei toda a suíte F26 e a suíte completa, além das contraprovas R3 e C descritas acima.

- As contraprovas C demonstram um furo no gate de inventário para novos emissores dentro do escopo. Elas não demonstram que o produto no HEAD atual emite `PROVED` por esses caminhos.

## Decisão

A rodada corretiva 3 não está aprovada para fechamento. A parte Python e os checks executados estão verdes, mas o sweep ainda aceita novas emissões constantes em C que o plano manda inventariar. A Fase 26 deve permanecer `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` continua vedado até BF26-R3-01 ser corrigido e reexecutado por auditoria independente. Não recomendo reescrever o roadmap: a correção mínima é fechar as duas lacunas do coletor C e travá-las com contraprovas.
