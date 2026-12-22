---
title: Reauditoria adversarial independente — Fase 26, rodada corretiva 6
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_6FB8975.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-6fb8975/index.html
---

# Reauditoria adversarial independente — Fase 26, rodada corretiva 6

Parecer: REPROVADO. Os gates declarados para a R6 passaram, inclusive a suíte completa e o build/comparação de documentação em instalação limpa do lock. Mesmo assim, contraprovas fora da suíte mostram cinco caminhos não inventariados: três formas Python de emissão constante e duas lacunas no scan de macros C. Não são os resíduos publicados. A Fase 26 deve continuar READY_FOR_REAUDIT; CLOSED_VERIFIED permanece vedado.

## Identificação e integridade

- Repositório: /home/juan/work/AXIOM-0, branch main.

- HEAD examinado: 6fb89757c118aed74791280a587657bf8cf5516d (6fb8975).

- git status --short --branch, conferido após as execuções: ## main...origin/main; árvore limpa e sem divergência indicada com origin/main.

- O diff 8d73bd7..6fb8975 tem 188 arquivos, principalmente documentação gerada, relatórios, testes e lock. git diff --name-only 8d73bd7..HEAD | grep '^axiomc/' não retornou caminho: nenhum arquivo de produção em axiomc/ foi alterado nesse diff.

- Eu não alterei o checkout, não fiz commit e executei contraprovas em diretórios temporários. Os scripts auxiliares ficaram fora do repositório e foram removidos.

## Bloqueadores

### BF26-R6-LUNA-01 — A proibição de expressão constante fechada não cobre todas as construções Python

A R6 promete que uma expressão fechada constante fora da whitelist, em posição de emissão, deixa um marcador em vez de escapar. Três formas sem a palavra PROVED no fonte executam esse valor sem qualquer sítio no coletor _collect_proved_sites de tests/adversarial/test_phase26_tier_fidelity_suite.py.

- Comprehension com dois geradores def emit(): return "".join( chr(c) for row in ((80, 82), (79, 86), (69, 68)) for c in row )

A função retorna PROVED; o coletor retorna sites=[]. O folding atual recusa comprehensions com mais de um gerador, enquanto _closed declara toda comprehension não fechada. Assim, o marcador de fallback também não é aplicado.

- Importação dinâmica constante guardada em variável local def emit(): mod = import("base64") return mod.b64decode("UFJPVkVE").decode()

A função retorna PROVED; o coletor retorna sites=[]. A chamada constante a import não é dobrada nem marcada; a variável resultante não recebe estado “fechado, mas não dobrado”, então o retorno subsequente deixa de parecer fechado ao fallback. A forma direta, sem guardar o módulo, não é equivalente: o furo é a perda de informação na atribuição local.

- Execução de código montado de inteiros constantes

O probe executa exatamente:

```
exec(bytes([112,114,105,110,116,40,99,104,114,40,56,48,41,43,99,104,114,40,56,50,41,43,99,104,114,40,55,57,41,43,99,104,114,40,56,54,41,43,99,104,114,40,54,57,41,43,99,104,114,40,54,56,41,41]).decode())
```

Os inteiros decodificam para print(chr(80)+chr(82)+chr(79)+chr(86)+chr(69)+chr(68)) e são passados a exec. Não há PROVED no fonte nem no texto de código gerado; o programa imprime PROVED, e o coletor retorna sites=[]. O coletor também não reprova esse exec fechado em posição de expressão.

Esses casos não são os resíduos R6 de parâmetros/dados não constantes, composição entre chamadas ou valores entre módulos: todos usam somente constantes no probe. Correção mínima: propagar separadamente a propriedade “fechado, mas não dobrado” através de bindings locais e aplicá-la no ponto de emissão; dobrar a forma de comprehension suportada ou rejeitar a forma não suportada com marcador; tratar execução dinâmica (exec e chamadas equivalentes) como construção não permitida/registrada quando o payload for fechado. Travar cada reprodução em teste, exigindo sítio de valor ou marcador.

### BF26-R6-LUNA-02 — Comentário válido entre # e parâmetro esconde stringificação C

Probe compilado com gcc -std=c11:

```
#define STR_RAW(x) #/**/x
#define STR(x) STR_RAW(x)
int main(void) { puts(STR(PROVED)); return 0; }
```

O compilador aceita a macro e o executável imprime PROVED; o coletor retorna zero sítios para o arquivo. Em C, o comentário é substituído por espaço na fase de pré-processamento, então #/**/x é stringificação válida. O detector da R6 procura # seguido de whitespace e identificador no texto da macro, mas não normaliza comentários para whitespace antes dessa busca.

A variante digraph %://x foi detectada no probe separado; portanto, não afirmo que toda variante com comentário escape. Correção mínima: analisar tokens de pré-processamento ou normalizar comentários C sem alterar o contexto de strings, e incluir mutações compiladas para #//param e variantes equivalentes.

### BF26-R6-LUNA-03 — Invocações de macro function-like não ganham sítio de uso

Em status.h:

```
#define AX_STATUS() "PRO" "VED"
```

O consumidor use.c com duas chamadas:

```
#include <stdio.h>
#include "status.h"
const char *one(void) { return AX_STATUS(); }
const char *two(void) { return AX_STATUS(); }
int main(void) { puts(one()); puts(two()); return 0; }
```

O programa imprime PROVED duas vezes. Ao acrescentar uma terceira função que retorna AX_STATUS() e imprimir seu resultado, o programa imprime PROVED três vezes, mas o inventário permanece idêntico nos dois casos: apenas ('axiomc/experimental/status.h', '', 'PROVED', 0), sem sítio no .c.

O parser de valores macro reconhece a forma objeto (#define NAME ...), não #define NAME(...); além disso, o detector de uso exclui identificadores seguidos por (. A definição no header é registrada, mas isso não cumpre o aceite R6 de registrar também cada uso consumidor. Uma chamada nova a uma macro de emissão já allowlistada não muda o inventário.

Correção mínima: reconhecer macros function-like e registrar cada invocação que possa emitir o valor, inclusive através de include; se a expansão não for analisada, marcar conservadoramente definição e usos. A regressão deve comparar inventário antes/depois da adição de uma chamada e compilar ambos.

## Resíduos declarados reproduzidos

Estes casos também emitem PROVED sem sítio, mas correspondem aos limites publicados na R6; não os classifico como novos bloqueadores desta rodada. Registrei-os para distinguir o limite aceito das lacunas acima.

| Resíduo declarado | Probe executado | Resultado observado |
| --- | --- | --- |
| Python com parâmetro/valor não constante | def emit(suffix): return "PRO" + suffix, chamada com "VED" | Retorna/imprime PROVED; zero sítios. Reproduz o limite declarado. |
| C token-pasting ## sem stringificação | CAT_RAW(P,V) produz PV, que expande para os literais "PRO" "VED" | Compila e imprime PROVED; zero sítios. Reproduz o limite declarado. |
| C array de caracteres | const char s[] = {80,82,79,86,69,68,0}; puts(s); | Compila e imprime PROVED; zero sítios. Reproduz o limite declarado. |
| Include computado | #define STATUS_HEADER "status.h" + #include STATUS_HEADER | Compila e imprime PROVED; o header tem sítio de definição, mas o consumidor não tem sítio de uso. Reproduz o limite declarado para include computado. |

Não executei probe separado de include condicional nesta rodada.

## Itens da R6 que passaram

| Item | Evidência independente | Julgamento |
| --- | --- | --- |
| HEAD/árvore/remote | 6fb89757c118aed74791280a587657bf8cf5516d; status final main...origin/main, limpo. | Aprovado |
| Fase 26 | python -m unittest tests.adversarial.test_phase26_tier_fidelity_suite: 32 testes, OK, nenhum skip. | Aprovado como suíte; insuficiente contra os novos casos acima |
| Higiene F24 + F26 | -W error::ResourceWarning, discovery test_phase2[46]*.py: 46 testes, OK, zero warnings. | Aprovado nesse escopo |
| Suíte completa | python -m unittest discover -s tests: 345 testes, OK, 1 skip; duração 350,352 s. | Aprovado com limite de ambiente |
| Skip JavaScript | Node ausente (node: command not found); a execução do playground JavaScript não ocorreu. | Não verificado em runtime; skip declarado |
| Lock hash-pinned | Venv novo em /tmp; instalação pip install --no-cache-dir --require-hashes -r requirements.lock concluiu com sucesso em Python 3.14.4. Em seguida, F26 no venv novo: 32 testes, OK, nenhum skip. | Aprovado para Linux/Python 3.14.4 |
| Builder e árvore gerada | O teste F26 chama scripts/build_documentacao.py em saída temporária, exige retorno zero e igualdade de conjunto de arquivos e SHA-256; passou tanto no venv do projeto quanto no venv recém-instalado pelo lock. | Aprovado para reprodução byte a byte |
| Gate sem mkdocs | Forcei find_spec("mkdocs") a retornar ausente no teste: ele falhou com mkdocs unavailable: generated-docs equality gate cannot execute ... refusing silent skip, como requerido. | Aprovado: falha fechada |
| PLAN §11 | O texto agora declara a árvore regenerada e substitui explicitamente a disposição antiga de árvore atrasada/fora de exposição. | Aprovado |
| STATUS_LINE | O builder enumera BF26-R4-01/02 e os bloqueadores R5; o banner é coberto pela comparação do HTML gerado. | Aprovado no escopo observado |
| UCN C \\u/\\U | Probe compilado está na mutação consolidada; a suíte F26 passou. | Aprovado pela regressão da suíte |

## Números brutos e ambiente

Ambiente: Python 3.14.4, mkdocs 1.6.1, gcc disponível; Node e rustc ausentes.

```
F26 no venv do projeto:                         Ran 32 tests in 30.270s — OK
F24 + F26 sob -W error::ResourceWarning:        Ran 46 tests in 22.559s — OK, 0 warnings
Suíte completa:                                 Ran 345 tests in 350.352s — OK (skipped=1)
F26 após instalar requirements.lock do zero:    Ran 32 tests in 32.913s — OK
Gate de docs sem mkdocs (ausência forçada):     falhou com a mensagem fail-closed esperada
Comprehension Python multi-geradora:            runtime PROVED; coletor sites=[]
Python __import__ constante em binding local:   runtime PROVED; coletor sites=[]
Python exec de payload numérico constante:       stdout PROVED; coletor sites=[]
C #/**/param:                                   compilou; stdout PROVED; coletor sites=[]
C macro function-like:                          2→3 emissões; inventário ficou só na definição do header
Resíduos Python parâmetro / C ## / array:       emitiram PROVED sem sítio, como declarados
Include computado:                               stdout PROVED; sítio no header, nenhum uso no consumidor
```

O skip único foi o teste test_playground_detector_generic_and_executable; Node não está instalado, portanto não conto o JavaScript como executado. A instalação limpa do lock foi verificada apenas em Python 3.14.4; não testei a matriz Python 3.12 mencionada nos hashes. A comparação de documentação foi exercida pelo teste oficial, que captura a saída do builder; não registrei nesta rodada uma contagem independente de páginas/arquivos além do que consta no relatório R6.

## Decisão e destravamento mínimo

REPROVADO para fechamento. A R6 corrige os escapes anteriormente apontados e seus gates amplos estão verdes, mas a proibição Python e o inventário C ainda podem ser contornados pelas formas reproduzidas acima.

A correção mínima é fechar BF26-R6-LUNA-01/02/03 com mutações executáveis e compiladas quando aplicável; manter os resíduos declarados nomeados; depois reexecutar F26, F24+F26 com ResourceWarning como erro, suíte completa e igualdade byte a byte da documentação. Não recomendo reescrever o roadmap.

Até reauditoria independente após essa correção, manter Fase 26 em READY_FOR_REAUDIT, CLOSED_VERIFIED vedado e Fase 27 PLANNED.
