---
title: Validação adversarial da segunda emenda — Roadmap AXIOM-0 Fases 26–29
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/AX-ROADMAP-F26-29_VALIDACAO_EMENDA2_CCCED89.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/ax-roadmap-f26-29-validacao-emenda2-ccced89/index.html
---

# Validação adversarial da segunda emenda — Roadmap AXIOM-0 Fases 26–29

Parecer: REPROVADO para abertura da Fase 26. A segunda emenda fecha a maior parte dos bloqueios documentais anteriores: o guard F-02 entra na 26, agregados homogêneos e mistos ganham nomes distintos, instrumentação se separa de execução, a varredura passa a ser recursiva, GOV/ADR são corrigidos e o aceite LSP passa a conferir o efeito do edit. Restam lacunas na reauditoria do guard, na precedência de erros em lotes mistos e na evidência exportada em `proofs[]`. Além disso, resultados runtime podem continuar se chamando “VERIFIED” quando nenhuma propriedade foi executada. A Fase 26 não deve abrir até os itens V2-01 a V2-03 serem fechados no plano. O texto da Fase 29 ainda precisa de uma limpeza menor antes dela começar.

## Checkout e escopo

- Repositório: `verticecyber/AXIOM-0`, branch `main`.

- HEAD examinado: `ccced8985b6686734a8f16dac1500e422c7865e9`; pai: `946eee52536e02dc3c255dc26a6f5e1908101881`.

- `git status` estava limpo. O commit tem 6 arquivos, 335 inserções e 7 remoções; todos são docs/governança/relatórios. Nenhum código de produção mudou.

- A lista de caminhos da varredura nova confere com o checkout: existem `native/axiom_native.c`, `axiomc/data/axiom_native.c`, `axiomc/gbnf_gen.py`, os geradores e as superfícies Python citadas.

## Execução

Reexecutei 16 probes/superfícies contra o HEAD atual, com Z3 4.13.4.0 em ambiente temporário. Não rodei a suíte completa, um swarm com worker externo, Node, gcc, timeout real de solver, Registry de outra versão ou publicação de documentação. As reproduções são do comportamento atual; como o commit não alterou código, o papel delas aqui é validar a linha de base e desenhar os testes que a Fase 26 precisa passar.

| Probe executado | Resultado observado | O que demonstra para o plano |
| --- | --- | --- |
| MCP check de runtime sem POST | Top-level `PROVED`; tier `RUNTIME_CHECKED`; 0 obrigações, 0 testes; o script SMT tem `declare-const` e `check-sat`, sem `(assert)` | O colapso runtime→`PROVED` continua no baseline. |
| API fuzz sem propriedade | `FUZZ_BOUNDED_5K_OK`, 5.000 amostras, 0 testes | F-02 continua reproduzido antes da implementação da Fase 26. |
| MCP fuzz sem propriedade | Top-level `PROVED`; registro tier `FUZZ_BOUNDED`; `proofs[0].smt2` não tem `(assert)` | F-01/F-02 e artefato enganoso continuam no baseline. |
| Graph open, runtime com POST falso | `OPEN_PROVED`, `verified_nodes=1` | N-01 reproduzido. |
| Graph commit, mesmo caso | `COMMITTED`, um nó, L0 182 bytes | N-01 reproduzido. |
| Build Wasm, runtime com POST falso | `BUILT`, sem `tier`, `assurance_kind` ou `verification_status` | F-01/N-01 reproduzido. |
| Equivalência por fuzz, API e MCP | `EQUIV_PROVED`, motor `FUZZ_BOUNDED_5K`, sem contagem de amostras | N-02 reproduzido. |
| Registry publish de fuzz sem propriedade | `PUBLISHED` | N-03/F-02 reproduzido. |
| LSP, runtime e fuzz sem propriedade | Nenhum diagnóstico nos dois casos | N-04 reproduzido. |
| Síntese sem holes com POST falso | `SYNTHESIZED_PROVED`, `{}` bindings, 0 rounds, `ALREADY_CONCRETE` | A varredura nova precisa cobrir `synth.py`. |
| Timeout sintético injetado no adaptador MCP | Top-level `REJECTED/SMT_SPEC_CHECK`; delta contém `UNKNOWN_TIMEOUT` | F-03 é mapeamento sintético, não timeout real; o aceite novo deve exigir status/stage exatos. |
| Primeiro comando real do README | `./axiom ...` → `Permission denied`; índice Git `100644` | F-04 reproduzido. |
| Lote MCP misto: SMT válido + fuzz sem propriedade | Top-level `PROVED`; ambos os nós aparecem em `capsules`; `proofs[]` contém dois scripts sem `(assert)` | Caso adversarial novo: o status agregado atual pode esconder a recusa de uma cápsula; o aceite precisa fixar precedência de falhas. |

Os probes foram ad-hoc. Nenhum teste de produção foi criado ou executado além dessas reproduções; não alterei o checkout nem criei commit.

## Matriz de cobertura achado → fase → aceite → julgamento

| Achado | Fase/aceite atual | Julgamento |
| --- | --- | --- |
| F-01 — MCP/agregados colapsam tier | 26: status/tier/assurance/contadores por cápsula e agregados fechados | Parcial. As categorias homogêneas/mistas agora estão definidas, mas falta a regra de lote com cápsula recusada/inconclusiva e a semântica de runtime sem execução (V2-01/V2-03). |
| F-02 — fuzz sem propriedade é aceito | Guard mínimo `NO_OUTPUT_PROPERTY` na 26; semântica e testes completos na 27 | Parcial; bloqueador V2-01. O guard está no texto da 26, mas a reauditoria externa da 26 não lista F-02. Também falta o caso de lote misto em que o MCP atual retorna `PROVED`. |
| F-03 — timeout perde identidade | 26 exige `UNKNOWN_TIMEOUT` + `SMT_TIMEOUT_FAIL_CLOSED`, fora de sucesso | Coberto em intenção e escopo. Aceita sonda sintética, sem fingir validar solver real. Gate deve testar timeout junto de resultado válido para verificar agregação. |
| F-04 — launcher sem permissão | 28 exige modo `100755` e primeiro comando do quickstart | Coberto e reproduzido. |
| F-05 — recibo perde tipo/métrica | 28 fixa saída Decimal/Float64/Int64 e mede `fuel`/`LATENCY` | Coberto. |
| F-06 — diagnóstico LSP sem span/código útil | 29 fixa códigos e aplica `WorkspaceEdit`, compara texto e reexecuta diagnóstico | Substancialmente coberto. Uma frase anterior na mesma linha ainda deixa os códigos com curingas; corrigir antes da Fase 29. |
| F-07 — exemplos usam registradores numéricos | 28 lista os 11 arquivos e define allowlist vazia | Coberto. |
| F-08 — mapa de versões ausente | 28 fixa local/rótulos/links do README | Coberto. A árvore gerada fica fora de exposição pública até regenerar, com dono e momento. |
| F-09 — edição semântica ainda remonta texto | Backlog sem fase corretiva, relacionado à 31 `AX-EDIT-ALGEBRA`, sem data e condicionado a métricas | Aceitável como backlog explícito. Continua mapeado ao conjunto futuro 30–32; não está esquecido. |
| N-01 — graph/runtime ganha OPEN_PROVED e commit | 26 fixa agregados graph e commit com `assurances_present` | Parcial. Homogêneos/mistos estão fechados; execução real e status runtime com zero checks ainda precisam de regra clara. |
| N-02 — equivalência fuzz chama-se EQUIV_PROVED | 26 exige `EQUIV_FUZZ_BOUNDED` e amostras via API/MCP | Coberto. |
| N-03 — Registry publica sem qualificar tier | 26 usa `publish_status` aditivo; legado `PUBLISHED` significa apenas publicação | Coberto para compatibilidade declarada. A aceitação ainda precisa fazer o status legado e o agregado de lote falho não reportarem sucesso de verificação. |
| N-04 — LSP silencia tier fraco | 26 informa tier, assurance e `properties_checked` | Coberto em intenção. O texto precisa definir que status runtime é lícito quando `properties_checked=0`. |

Nenhum F/N desapareceu. F-02 agora tem uma parte na 26 e a conclusão na 27, mas a tabela-resumo da §9 da Fase 26 ainda lista F-01, F-03 e N-01–N-04, sem F-02; explicitar ali “F-02 — guard mínimo, conclusão na 27” evita perder o dono do subescopo.

## Bloqueadores restantes

### V2-01 — Guard F-02 sem gate externo na Fase 26; erro de cápsula pode sumir no agregado

O subitem 10(d2) do PLAN exige o guard em API/CLI/MCP/graph/Registry, mas o gate de `CLOSED_VERIFIED` ao fim do item 10 lista F-01, F-03 e N-01–N-04 — não F-02. O gate da 27 testa F-02, mas só depois da entrega da 26; a promessa “sem janela insegura” passa a depender de um guard que a reauditoria da própria fase não é obrigada a reexecutar.

Além disso, o critério de agregação não diz o que fazer quando há resultados válidos e recusados no mesmo pedido. No probe misto atual, uma cápsula SMT válida junto de uma fuzz sem propriedade produz top-level `PROVED`. A emenda diz para recusar a cápsula fuzz, mas não fixa se a chamada inteira vira erro/parcial nem proíbe explicitamente que o agregado selecione apenas a cápsula formal e continue `PROVED`. O cenário precisa ser encerrado no plano e no gate.

Correção mínima: acrescentar F-02 ao gate externo da 26, com os cinco caminhos e controles positivos; incluir um lote com SMT válido + fuzz sem propriedade e outro com SMT válido + `UNKNOWN_TIMEOUT`. Regra de lote: manter status por cápsula, mas qualquer item recusado/inconclusivo impede status agregado de sucesso e publicação da cápsula afetada; usar um status agregado explícito de erro/parcial. Incluir F-02 também na linha-resumo da fase 26.

### V2-02 — `proofs[]` continua sem critério de validade do artefato SMT

O item 10(i) diz que `proofs[]` conterá só obrigações efetivamente provadas e que o digest será conferível. Isso não exige que o `smt2` exportado represente a obrigação. O lote misto reproduzido contém um nó SMT com `obligations=3`, mas seu script exportado também só declara `x` e chama `check-sat`, sem `(assert)`; o digest apenas autentica esses bytes vazios. O critério pode passar se o array filtrar o registro fuzz e mantiver o registro SMT sem evidência reexecutável.

Correção mínima: fixar um controle SMT válido e exigir que o artefato em `proofs[]` codifique PRE e a obrigação correspondente (POST/INV/regra de saída), seja reproduzível/reexecutável pelo auditor e tenha hash conferido. Uma saída sem assert/obrigação deve ser rejeitada ou movida a `verification_artifacts` com `proved=false`; status interno `PROVED` não basta para validar o payload.

### V2-03 — Status runtime “VERIFIED” quando nenhuma propriedade foi executada

O B-03 separa corretamente `properties_instrumented` de `properties_checked`, e diz que graph/build sem execução reportam `properties_checked=0`. Porém a regra do agregado ainda diz todas `runtime_check` ⇒ `VERIFIED_RUNTIME_CHECKED`, sem exigir execução ou `properties_checked>0`; o Registry também pode expor `PUBLISHED_RUNTIME_CHECKED`. Para um check/open/build sem run, esses nomes sugerem que houve verificação, enquanto o próprio campo diz zero avaliações. Para runtime sem propriedade, a ambiguidade é maior.

Correção mínima: definir o significado do status. Ou só emitir `VERIFIED_RUNTIME_CHECKED`/`PUBLISHED_RUNTIME_CHECKED` após run observado com assertivas avaliadas; ou nomear o estado sem execução como `RUNTIME_GUARDED`/`RUNTIME_INSTRUMENTED` e reservar “checked/verified” para resultado executado. No agregado, não somar unidades distintas de SMT, amostras de fuzz e execuções de assertiva num único inteiro comparável; reportar contadores por assurance e por cápsula.

## Ajustes menores ainda pendentes

- Fase 29 (B-06): L267 primeiro afirma que os códigos são `AX-LSP-SYN-*`, `AX-LSP-STATIC-*`, `AX-LSP-SMT-*` e que o sufixo fica fixado no teste; mais adiante na mesma linha, lista códigos exatos e fechados. A regra nova é melhor, mas a frase antiga contradiz a decisão. Apagar/reescrever a frase curinga. Isso deve ser feito antes da Fase 29, não impede por si só a Fase 26.

- Mapa da Fase 26: incluir F-02 na tabela da §9 como guard mínimo da 26, com conclusão da propriedade e matriz de testes na 27.

- ResourceWarning TLS: agora é subentrega não-mascarável com resultado próprio; separação adequada para não substituir o gate de tier.

- Documentação gerada: a regra declara a árvore fora de exposição pública até regeneração e exige atualizar antes de qualquer publicação que dependa dela. O plano cobre o risco, mas a publicação do site em si não foi verificada nesta rodada.

## Governança, sequência e decisão

As correções B-02, B-04 e B-05 estão efetivamente escritas nas fontes normativas: status homogêneos e mistos distintos, varredura recursiva com classificação/contexto, cauda viva do GOV corrigida e mapa individual no ADR. A regra `PROVED`/compostos reservada a prova SMT segue no PLAN; os gates continuam exigindo `READY_FOR_REAUDIT` e reauditoria independente para `CLOSED_VERIFIED`. O código de produção permanece intocado neste HEAD, como esperado para uma emenda de plano.

A sequência 26→27 continua razoável para o contrato de campos, mas só é segura se o guard de F-02 for reexecutado e aprovado no gate da 26 e se rejeições não forem escondidas por agregados parciais. Não há necessidade de inverter as fases.

Decisão final: REPROVADO para abrir a Fase 26. Para destravar, emende V2-01 a V2-03: teste externo obrigatório do guard F-02 na 26, regra de precedência agregada que impeça sucesso de lote com erro/inconclusivo e critério verificável para o conteúdo SMT de `proofs[]`; resolva também o sentido de status runtime com zero avaliações. B-06 pode ser corrigido antes de começar a Fase 29. Nenhum código de produção foi alterado; nenhum commit foi criado por esta validação.

## Limites

Não rodei a suíte completa nem teste de swarm com worker, timeout real de Z3, build nativo com gcc, Node, cliente Registry legado em versão externa ou site publicado. O timeout foi sintético por decisão explícita do plano. Os 16 probes são evidência ad-hoc de comportamento no HEAD `ccced89`; os gates definitivos ainda precisam ser executados em implementação futura e reauditoria independente.
