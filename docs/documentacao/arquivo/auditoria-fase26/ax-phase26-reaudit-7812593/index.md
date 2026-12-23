---
title: Reauditoria adversarial independente — Fase 26, rodada corretiva 4
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_7812593.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-7812593/index.html
---

# Reauditoria adversarial independente — Fase 26, rodada corretiva 4

Parecer: REPROVADO. A cobertura Python ampliada e os probes C declarados na R4 passaram nas minhas mutações. Permanecem dois bloqueadores: uma concatenação C constante com continuação de linha ainda emite `PROVED` sem sítio no inventário; e a árvore HTML commitada continua mostrando o estado R3, divergindo do build oficial e das fontes que dizem R4 em andamento.

## Identificação e escopo

- Checkout: `/home/juan/work/AXIOM-0`, branch local `main`, alinhada a `origin/main` no momento da leitura.

- HEAD examinado: `781259398240c4aea3822d535e24679c8d375aa3`.

- Estado versionado limpo antes e depois. Não alterei código, documentação versionada nem criei commit. Removi somente a saída HTML ignorada que criei para a comparação.

- Reauditei o coletor e a suíte F26, reproduzi as formas Python e C em diretórios temporários, executei as suítes declaradas e comparei o build oficial com `docs/documentacao/`.

- Não rodei Node, ausente neste ambiente; não consultei nem atualizei o remoto.

## Bloqueadores

### BF26-R4-01 — Continuação de linha C permite composição constante fora do inventário

O scanner C junta literais adjacentes quando o texto entre eles é whitespace ou comentário. Ele não remove a continuação de linha C (`backslash` seguido de newline) antes de agrupar os tokens.

Em um `.c` temporário sob `axiomc/experimental`, compilei:

```
const char *get_status(void) {
    return "PRO" \
           "VED";
}
```

Com gcc 15.2.0, o executável imprimiu `PROVED`. No mesmo arquivo, `_collect_proved_sites` retornou `sites=[]` e `detected=false`. A tradução de linha do C remove a sequência `\` + newline antes da concatenação de literais; portanto, este é um emissor constante, não o resíduo de dados runtime declarado pela R4.

O relatório R4 declara como resíduos C token-pasting `##` e arrays de caracteres. Esta forma não está entre eles. Correção mínima: normalizar `\\\n` e `\\\r\n` antes do agrupamento, preservando mapeamento de posição/contexto, e adicionar uma contraprova compilada que exija sítio inesperado. Reexecutar o gate C e a suíte F26.

### BF26-R4-02 — Documentação gerada não representa o estado R4 nem é reproduzida pelo builder

O builder oficial `scripts/build_documentacao.py --output .docs-build/audit-output` terminou com `--strict` e gerou 167 páginas-fonte, 212 arquivos e 25,01 MiB. A árvore commitada também tem 212 arquivos, mas `diff -qr` reportou 166 caminhos diferentes.

Exemplo representativo: `docs/documentacao/agentes/agents/index.html` contém no banner “a rodada 2 (`9db85df`) foi rejeitada ... e a rodada corretiva 3 está em curso”. A busca encontrou esse status R3 em 165 páginas commitadas. No rebuild, o banner não contém o status corrente da Fase 26/R4; a busca não encontrou o texto “corrective round 4 is in progress” nem sua forma em português. O próprio `scripts/build_documentacao.py` não tem uma linha R4 para emitir esse estado.

Há também uma contradição normativa: PLAN §11 ainda declara que `docs/documentacao/` “permanece atrasada”, determina que fique fora de exposição pública e diz que a regeneração ocorrerá na entrega `READY_FOR_REAUDIT` da Fase 26, embora a R4 declare a regeneração concluída. Além disso, o relatório R4 registra 165 páginas-fonte; o builder atual mediu 167.

Logo, `mkdocs --strict` verde não comprova que a árvore commitada seja a saída das fontes atuais. Correção mínima: definir o estado corrente da Fase 26 na fonte do builder, atualizar PLAN §11 para o fato atual, regenerar `docs/documentacao/` pelo builder e exigir comparação sem diferenças. Evitar um banner manual que o gerador não reproduz.

## Cobertura de regressão: ressalva

`tests/adversarial/test_phase26_tier_fidelity_suite.py` define `test_sweep_dynamic_forms_detected` duas vezes (linhas 579 e 641). Em Python, a segunda definição substitui a primeira; o unittest descobre apenas uma. A definição efetiva cobre 11 formas Python e os probes `.c`/`.h`, mas não contém mutações `translate`, `#define` concatenado ou escapes hex/octal. Assim, a afirmação de que cada forma está travada em teste não confere com o arquivo executável.

Executei essas variantes manualmente em árvore temporária: 18 formas Python, incluindo `translate` e as formas R3 anteriores, emitiram `PROVED` e foram inventariadas; probes C compilados para concatenação, header, macro e escapes hex/octal também geraram `PROVED` e sítios. Não encontrei falha funcional nessas variantes no HEAD R4. Ainda recomendo remover a definição duplicada e colocar as mutações omitidas na definição efetiva, para evitar regressões silenciosas.

## Resíduos declarados e confirmados

- Python: `emit(suffix) -> "PRO" + suffix`, chamado com `"VED"`, retorna `PROVED` e não aparece no inventário. Está declarado no relatório/adendo R4 como composição de valores não constantes entre fronteiras.

- C token-pasting: probe com `##` compilado imprimiu `PROVED` e não foi inventariado. Declarado como resíduo R4.

- C array de caracteres: probe compilado com `{80,82,79,86,69,68,0}` imprimiu `PROVED` e não foi inventariado. Declarado como resíduo R4.

Esses resultados confirmam os limites escritos. O bloqueador BF26-R4-01 é diferente: a concatenação com continuação de linha é constante e não foi declarada como resíduo.

## Matriz de validação

| Item | Execução/evidência | Julgamento |
| --- | --- | --- |
| 13+ formas constantes Python | 18 emissores temporários executados; todos retornaram `PROVED` e geraram sítio no coletor. | Aprovado nas formas testadas |
| `translate`, macro C, escapes hex/octal | Probes temporários; emissões compiladas `PROVED`; inventário incluiu sítios C/header. | Aprovado manualmente; não travado na suíte efetiva |
| `.c` adjacente e `.h` literal R4 | Teste F26 e probes compilados detectam sítios. | Aprovado |
| C com continuação `\\` + newline | Probe compilado imprime `PROVED`; inventário vazio. | Reprovado — BF26-R4-01 |
| Resíduos Python não constante, C `##` e char array | Reproduzidos e não detectados, como declarado no relatório. | Risco declarado; não são achados novos |
| Estado/documentação R4 | Fontes principais marcam R4 em andamento; páginas HTML antigas e PLAN §11 contradizem; diff build/HTML em 166 caminhos. | Reprovado — BF26-R4-02 |
| Fase 5 com staging presente | Teste nominal passou; auditou 5.103 arquivos e encontrou zero strings não inglesas. | Aprovado |

## Execuções e números brutos

Ambiente: Python 3.14.4, z3 4.13.4, gcc 15.2.0; Node e `rustc` ausentes.

```
F26:                                      31 testes em 8.127s — OK
F24 + F26 sob -W error::ResourceWarning: 45 testes em 12.927s — OK, 0 warnings
Fases 3 + 4 + 14 sob -W error::ResourceWarning:
                                          21 testes em 28.186s — OK, 0 warnings
Suíte completa (discover -s tests):       344 testes em 339.962s — OK (skipped=1)
Skip:                                     test_playground_detector_generic_and_executable
Phase 5 com staging:                      1 teste em 7.583s — OK; 5.103 arquivos auditados
Build docs --strict:                      OK; 167 páginas-fonte, 212 arquivos, 25,01 MiB
HTML commitado e rebuild:                 212 arquivos por árvore; 166 caminhos diferem
```

O teste de Node isolado pulou porque Node não está instalado (`node unavailable: detector validated statically`); não considero executado o JavaScript runtime nem trato o resultado do ambiente Muse como meu. O build imprimiu o aviso não fatal sobre o fim de vida futuro do Material for MkDocs.

## Decisão

A rodada corretiva 4 não está aprovada para fechamento. Manter Fase 26 em `READY_FOR_REAUDIT` e `CLOSED_VERIFIED` vedado até corrigir BF26-R4-01 e BF26-R4-02 e reexecutar os gates. A cobertura por mutação omitida deve ser consolidada na mesma correção para que o teste executável corresponda ao aceite anunciado. Não recomendo reescrever o roadmap: as correções mínimas estão descritas nos dois bloqueadores.
