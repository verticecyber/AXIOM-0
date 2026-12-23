---
title: Reauditoria adversarial independente — Fase 26, rodada corretiva 5
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_8D73BD7.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-8d73bd7/index.html
---

# Reauditoria adversarial independente — Fase 26, rodada corretiva 5

Parecer: REPROVADO. A suíte da R5 passa e a comparação byte a byte da documentação gerada também passa. Ainda assim, duas contraprovas compiladas demonstram lacunas no inventário C que a própria R5 diz cobrir: stringificação de macros e uso de macro entre arquivos. Há também uma contradição normativa no PLAN sobre o estado da documentação gerada. A Fase 26 deve permanecer `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` continua vedado.

## Identificação e integridade do checkout

- Repositório: `/home/juan/work/AXIOM-0`, branch `main`.

- HEAD examinado durante a rodada: `8d73bd7f087a756e31e76e836bf4c96523720697` (`8d73bd7`).

- O snapshot inicial reportou a árvore versionada limpa. As contraprovas foram feitas em diretórios temporários; não alterei código de produção nem fiz commit.

- Ao fechar este relatório, tentei atualizar o estado do checkout, mas o acesso ao WSL falhou com `Wsl/E_ACCESSDENIED`; portanto não afirmo um `git status` final atualizado nem que o HEAD permaneceu igual depois do snapshot inicial. A evidência de execução abaixo foi coletada no HEAD indicado.

## Bloqueadores

### BF26-R5-LUNA-01 — Stringificação C produz `PROVED` sem sítio no inventário

A contraprova compilada usa stringificação de macro:

```
#define STR_RAW(x) #x
#define STR(x) STR_RAW(x)
int main(void) { puts(STR(PROVED)); return 0; }
```

Com `gcc`, o executável imprime `PROVED`. O coletor `_collect_proved_sites` não registra sítio para o arquivo. Assim, uma emissão constante gerada pelo pré-processador pode escapar ao gate de sítios. A R5 declara como resíduos C `##` e arrays de caracteres, mas não a stringificação `#`; não é correto tratar este caso como resíduo previamente declarado.

Correção mínima: tornar o scan C sensível à expansão de macros que produzem strings — incluindo `#` — ou reprovar conservadoramente construções não suportadas que possam produzir o token reservado. Adicionar probe compilado e mutação de regressão que exijam sítio inesperado para a stringificação.

### BF26-R5-LUNA-02 — Uso de macro em arquivo consumidor não é inventariado

Contraprova em dois arquivos:

```
/* macro.h */
#define AX_STATUS "PRO" "VED"
```

```
/* macro_use.c */
#include "macro.h"
int main(void) { puts(AX_STATUS); return 0; }
```

O programa compilado imprime `PROVED`. O coletor inventaria a definição em `macro.h`, mas retorna zero sítios para `macro_use.c`. A implementação inicia a varredura C de cada arquivo com tabelas de macros vazias; não propaga a definição pelo `#include`. Isso contradiz o aceite R5 de inventariar macros na definição e no uso e deixa usos/ocorrências sem registro próprio. Não afirmo que haja hoje um status público falso por esse caminho; afirmo que o gate não inventaria a ocorrência de uso que a regra publicada exige.

Correção mínima: resolver includes/expansões de forma compatível com o pré-processador ou usar pré-processamento controlado para o inventário, preservando sítios de definição e de uso. Acrescentar teste compilado `.h` + `.c` que exija ambos os sítios e que reprove uma nova ocorrência sem allowlist.

### BF26-R5-LUNA-03 — PLAN §11 contradiz a regeneração declarada

A R5 declara que o HTML foi regenerado e que o gate agora exige igualdade byte a byte. O teste `test_generated_docs_match_builder_output` de fato executa o builder oficial em saída temporária e compara arquivos e hashes com `docs/documentacao/`; passou.

Apesar disso, o PLAN §11 ainda contém a afirmação de que `docs/documentacao/` “permanece atrasada”, orienta que não seja tratada como referência pública e deixa a regeneração para a entrega `READY_FOR_REAUDIT` da Fase 26. Esse texto contradiz o estado que a R5 publica como concluído. O teste de igualdade prova que o HTML commitado reproduz a saída do builder; ele não prova que as fontes normativas do builder estejam atualizadas. A própria igualdade pode reproduzir fielmente uma afirmação antiga.

Correção mínima: substituir no §11 somente a disposição já superada pela R5, registrar o estado factual atual, reconstruir a árvore e reexecutar a igualdade byte a byte. Não é necessário reescrever o PLAN.

## Ressalvas de completude documental

- A `STATUS_LINE` de `scripts/build_documentacao.py` mantém a Fase 26 em `READY_FOR_REAUDIT`, declara o fechamento vedado e a Fase 27 planejada. Porém, a lista de reprovações exibida não enumera explicitamente BF26-R4-01 e BF26-R4-02. Pode ser um resumo histórico, não necessariamente erro de status; recomendo sincronizar os identificadores para que o banner não pareça declarar um histórico incompleto.

- O prompt de reauditoria R5 lista cobertura de escapes `\\u`/`\\U`, mas o teste automatizado consolidado não tem mutações específicas para UCN. Probes manuais que executei para `\\u0050...\\u0044` e `\\U00000050...\\U00000044` compilaram, imprimiram `PROVED` e foram detectados pelo coletor. A forma funciona no snapshot examinado, porém não está travada por regressão equivalente na suíte.

- O teste `test_sweep_dynamic_forms_detected` aparece uma única vez no arquivo, como reivindicado pela R5. Os 19 casos Python declarados estão cobertos por essa definição efetiva.

## O que passou nesta rodada

| Item | Evidência executada | Julgamento |
| --- | --- | --- |
| 19 formas Python constantes | A suíte F26 executou a mutação consolidada; todas as formas foram detectadas. | Aprovado nas formas cobertas |
| Concatenação C adjacente, continuação de linha, `.h`, escapes hex/octal | Suíte F26 e probes compilados passaram; a normalização de continuação e a leitura de headers funcionam nos casos testados. | Aprovado nas formas cobertas |
| UCN `\\u` e `\\U` | Probes manuais compilados imprimiram `PROVED`; o coletor criou sítio. | Funciona, mas sem regressão específica |
| Stringificação de macro `#` | Probe compilado imprimiu `PROVED`; coletor sem sítio. | Reprovado — BF26-R5-LUNA-01 |
| Macro em `.h` usada em `.c` | Probe compilado imprimiu `PROVED`; definição inventariada, uso consumidor sem sítio. | Reprovado — BF26-R5-LUNA-02 |
| Igualdade entre docs commitada e builder | Teste oficial do builder comparou conjunto de arquivos e SHA-256; passou. | Aprovado para reprodução, não para atualidade normativa |
| PLAN §11 | Texto ainda declara a documentação gerada atrasada e posterga sua regeneração. | Reprovado — BF26-R5-LUNA-03 |
| Definição duplicada do teste de sweep | Busca no arquivo encontrou uma única definição. | Aprovado |
| `ResourceWarning` em F24 + F26 | Execução com warnings tratados como erros: 46 testes, OK, sem warnings. | Aprovado nesse escopo |

## Execuções e números brutos

Ambiente observado no checkout: Python 3.14.4, z3 4.13.4, gcc 15.2.0; Node e `rustc` ausentes.

```
F26:                                     32 testes — OK
F24 + F26 com -W error::ResourceWarning: 46 testes — OK, 0 warnings
Suíte completa (unittest discover -s tests): 345 testes — OK (1 skipped)
Skip: test_playground_detector_generic_and_executable
Motivo do skip: Node ausente; validação do detector ficou estática
Comparação de docs dentro da F26:       passou; conjunto e conteúdo byte a byte iguais
Contraprova de stringificação C:        compilou; stdout PROVED; 0 sítios no coletor
Contraprova macro .h → .c:              compilou; stdout PROVED; sítio no .h, nenhum no .c
Probes C UCN \\u e \\U:                 compilaram; stdout PROVED; detectados
```

A suíte completa passou com o skip nomeado; não considero isso execução do JavaScript em runtime. Não usei o resultado de outro ambiente como substituto. Não reexecutei todos os PoCs de todas as superfícies das rodadas anteriores; o foco desta reauditoria foi a R5, suas regressões declaradas, as contraprovas C novas e os gates da suíte.

## Decisão

REPROVADO para fechamento. O gate de varredura ainda permite uma emissão constante `PROVED` via stringificação e não cumpre o inventário por uso de macro através de include. O PLAN §11 continua contradizendo a regeneração apresentada. São correções localizadas: fechar e travar as duas formas de pré-processador C e atualizar o trecho obsoleto do §11; depois executar novamente F26, F24+F26 sob `-W error::ResourceWarning`, suíte completa e comparação de documentação.

Até essa nova reauditoria independente, mantenha a Fase 26 em `READY_FOR_REAUDIT` e `CLOSED_VERIFIED` vedado.
