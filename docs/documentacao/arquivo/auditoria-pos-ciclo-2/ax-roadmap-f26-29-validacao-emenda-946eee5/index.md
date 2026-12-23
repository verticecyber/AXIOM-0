---
title: Validação adversarial da emenda — Roadmap AXIOM-0 Fases 26–29
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/AX-ROADMAP-F26-29_VALIDACAO_EMENDA_946EEE5.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/ax-roadmap-f26-29-validacao-emenda-946eee5/index.html
---

# Validação adversarial da emenda — Roadmap AXIOM-0 Fases 26–29

Parecer único: REPROVADO para abertura da Fase 26. A emenda corrige parte importante dos bloqueios anteriores e os casos centrais continuam reproduzíveis no HEAD atual. Ainda há critérios que permitem publicar fuzz sem propriedade, usam agregados ambíguos e confundem propriedades instrumentadas com propriedades executadas. Também há resíduos ativos na governança. A Fase 26 não pode abrir até os bloqueadores B-01 a B-05 abaixo serem corrigidos no plano. B-06 precisa ser fechado antes da Fase 29 poder ser considerada auditável.

## Estado examinado

- Repositório: `verticecyber/AXIOM-0`, branch `main`.

- HEAD: `946eee52536e02dc3c255dc26a6f5e1908101881`; pai: `01dd067afbc28c9332992a17ac9b39a5ee5a38b0`.

- O HEAD coincide com o commit informado. `git status` estava limpo e `git diff HEAD` vazio.

- A comparação `01dd067..946eee5` confirma 8 arquivos, todos documentação/governança; 508 inserções e 13 remoções. Nenhum código de produção mudou.

- O teste de varredura prometido ainda é critério de plano; não foi implementado neste commit.

## Execução e resultados brutos

Executei 15 probes/superfícies, com Z3 4.13.4.0 em ambiente temporário sob `/tmp`; não executei a suíte completa, nem Node, gcc, solver remoto ou endpoint de agente. As reproduções abaixo foram executadas contra o código do HEAD `946eee5`, não aceitas apenas do relatório arquivado.

| Probe | Saída observada no HEAD atual | Julgamento |
| --- | --- | --- |
| MCP `axiom_check`, cápsula `RUNTIME_CHECKED`, sem POST | `status=PROVED`, `tier=RUNTIME_CHECKED`, `obligations=0`, `tests_passed=0`; `proofs[0].smt2` tem declaração e `check-sat`, zero `(assert` | F-01 confirmado; artefato continua apresentado como prova sem obrigação. |
| Fuzz sem POST/INV/regra de saída, API | `FUZZ_BOUNDED_5K_OK`, `obligations_checked=5000`, `tests_passed=0` | F-02 confirmado: amostras sem propriedade continuam sucesso. |
| Fuzz sem propriedade, MCP | `status=PROVED`; o registro diz tier `FUZZ_BOUNDED`; `proofs[0].smt2` tem 4 linhas e zero `(assert` | F-01/F-02 confirmados juntos. |
| Graph open, runtime com `POST: OUT >= 100` e corpo identidade | `OPEN_PROVED`, `verified_nodes=1`, `error=null` | N-01 confirmado. |
| Graph commit, mesmo runtime com POST falso | `COMMITTED`, um nó, L0 de 182 bytes | O commit continua aceito sem executar a propriedade; a garantia prevista precisa dizer exatamente o que foi verificado. |
| Build Wasm, runtime com POST falso | `BUILT`; resposta sem `tier`, `assurance_kind` ou `verification_status` | N-01/F-01 confirmado: compilação e garantia não estão separadas na resposta atual. |
| Equivalência por fuzz, API e MCP | `EQUIV_PROVED`, `engine=FUZZ_BOUNDED_5K`; sem quantidade de amostras na resposta | N-02 confirmado. |
| Registry publish, fuzz sem propriedade | `status=PUBLISHED` | N-03/F-02 confirmado. |
| LSP para runtime sem POST e fuzz sem propriedade | `[]` para ambos | N-04 confirmado. |
| `synthesize_program_cegis`, sem holes, POST falso (`OUT >= 100`) | `SYNTHESIZED_PROVED`, `bindings={}`, `cegis_rounds=0`, recibo `ALREADY_CONCRETE` | Nova extensão A confirmada: não houve CEGIS nem prova. |
| Timeout injetado no adaptador MCP | resposta `REJECTED`, `stage=SMT_SPEC_CHECK`; o delta interno conserva `UNKNOWN_TIMEOUT` | F-03 confirmado como teste sintético de mapeamento; não é prova de timeout real do solver. |
| Primeiro comando do README: `./axiom check examples/numeric_fuel_domains/finance_settlement.ax` | `Permission denied`; índice Git mostra `axiom` como `100644` | F-04 confirmado. |

Além dos probes executados, inspeção do caminho de `swarm.py` confirma que `is_accepted_verdict` aceita `RUNTIME_CHECKED_ONLY` e `FUZZ_BOUNDED_5K_OK`, enquanto o ramo de sucesso ainda grava `status="PROVED"` e `stage="ALL_GATES_PROVED"`. Não executei um swarm completo com worker nesta rodada; portanto classifico esse ponto como confirmação estática do caminho, não como reprodução fim a fim. O `net_swarm.py` tem o mesmo padrão de aceitação observado no caminho citado pelo inventário da emenda.

## Matriz achado → fase → critério → julgamento

| Achado | Fase / aceite proposto | Julgamento adversarial |
| --- | --- | --- |
| F-01 — MCP/agregado colapsa tiers | 26: tier e garantia por cápsula, agregado não SMT declarado | Coberto, mas bloqueado por B-02/B-03. “Qualquer resultado não todo-SMT = `VERIFIED_MIXED_TIERS`” classifica também um lote homogêneo runtime ou fuzz como misto; `properties_checked` no runtime não distingue instrumentação de execução. |
| F-02 — fuzz sem propriedade | 27: `NO_OUTPUT_PROPERTY`, fora de `ACCEPTED_VERDICTS`, publicação recusada | Coberto na fase 27, mas com janela insegura (B-01). A fase 26 ainda permite representar e publicar fuzz vazio como `PUBLISHED_FUZZ_BOUNDED`; o bloqueio de `CLOSED_VERIFIED` não proíbe merge, uso ou publicação. |
| F-03 — timeout perde identidade no adaptador | 26: preservar `UNKNOWN_TIMEOUT` e stage próprio | Coberto com limite declarado. O probe sintético atual ainda sai `REJECTED/SMT_SPEC_CHECK`. O aceite futuro deve exigir `status=UNKNOWN_TIMEOUT`, stage exato e ausência em `ACCEPTED_VERDICTS`; não alegar que isso valida o timeout real do solver. |
| F-04 — quickstart falha por permissão | 28: `axiom` modo Git `100755` e primeiro comando em checkout limpo | Coberto e reproduzido. A alternativa “simulação fiel” não deve substituir a checagem do modo no índice mais a execução do comando exato. |
| F-05 — recibo numérico perde tipo/medida | 28: valores decodificados e crus separados por tipo; `fuel` e `LATENCY` rotulados | Coberto. O aceite dá valores e perfis concretos; manter os asserts sobre recibos, não só snapshot de texto. |
| F-06 — diagnóstico LSP sem span/código útil | 29: fixtures A/B/C com ranges e quatro ações nomeadas | Parcial; B-06. Códigos ainda são descritos por famílias com sufixo a fixar “no teste”; ações precisam ser aplicadas ao texto e revalidadas, não apenas aparecer em `textDocument/codeAction`. |
| F-07 — exemplos ensinam registradores numéricos | 28: lista fechada dos 11 arquivos, allowlist vazia e scanner | Coberto. A lista e a regra são fechadas; o scanner precisa testar exatamente os arquivos listados, excluindo somente literais string conforme declarado. |
| F-08 — mapa de versões ausente | 28: subseção nomeada, rótulos e links relativos | Coberto no README. `docs/documentacao/` continua atrasada; a declaração tem dono/momento, mas a exposição pública da árvore gerada não foi comprovada segura. |
| F-09 — edição semântica remonta texto | Backlog sem fase 26–29; relacionado à Fase 31 `AX-EDIT-ALGEBRA`, acionado por métricas futuras | Aceitável como backlog explícito. O PLAN associa edição/diff/shadow à 31 e não promete data; manter o gatilho de métricas registrado. Não está dissolvido nas fases corretivas. |
| N-01 — graph/status e commit colapsam tier | 26: `OPEN_*`, `APPLIED_*`, commit com garantia e assurance por nó | Parcial; B-02/B-03. As condições deixam agregados homogêneos com rótulo “MIXED” e “tier mais fraco” sem ordem definida. Graph commit não executa as propriedades runtime que declara como runtime check. |
| N-02 — equivalência fuzz chama-se `EQUIV_PROVED` | 26: `EQUIV_FUZZ_BOUNDED`, `samples_checked`, API e MCP | Coberto. A resposta atual reproduziu `EQUIV_PROVED` com motor fuzz; o aceite nomeia a API e a tool MCP. |
| N-03 — Registry publica sem qualificar o ato | 26: `publish_status` aditivo, consumidores novo e legado; F-02 impede vazio na 27 | Parcial; B-01. Compatibilidade está descrita, mas o intervalo 26→27 deixa publicável uma cápsula fuzz com zero propriedades. O campo legado `PUBLISHED` continua deliberadamente ambíguo para leitores antigos. |
| N-04 — LSP silencia tier fraco | 26: diagnóstico de tier, `assurance_kind`, `properties_checked` | Coberto no plano. O silêncio atual foi reproduzido. Aplicam-se B-02/B-03 à semântica do campo e dos agregados. |

## Bloqueadores

### B-01 — A barreira 26→27 não bloqueia exposição/publicação

A regra escrita impede a promoção da Fase 26 para `CLOSED_VERIFIED` enquanto F-02 estiver aberto. Ela não proíbe merge, execução do Registry ou publicação nesse intervalo. A própria emenda aceita que fuzz sem propriedade continue publicável, apenas com novos campos; para esse caso, `PUBLISHED_FUZZ_BOUNDED` descreve uma amostragem que não avaliou propriedade alguma. Um `properties_checked=0` ao lado do status não torna o status coerente, especialmente para consumidores legados que só leem `status=PUBLISHED`.

Correção mínima: manter a ordem 26→27 por causa do contrato `properties_checked`, mas trazer para a Fase 26 o guard mínimo `NO_OUTPUT_PROPERTY` antes de qualquer aceitação/publicação; ou escrever um gate vinculante que proíba merge, emissão de status de sucesso e publicação até a Fase 27 fechar. Uma trava apenas em `CLOSED_VERIFIED` é insuficiente.

### B-02 — Agregados e “tier mais fraco” não têm semântica executável

O PLAN diz que qualquer lote que não seja todo-SMT recebe `VERIFIED_MIXED_TIERS`; graph usa `OPEN_VERIFIED_MIXED_TIERS`. Isso chama um conjunto só runtime ou só fuzz de “mixed”. Também manda o graph commit usar “a garantia do tier mais fraco” sem definir ordem. `bounded_sampling` e `runtime_check` não são uma escala linear: fuzz pode testar muitas entradas sem executar a chamada real; runtime pode testar somente a chamada observada.

Correção mínima: fixar regras de status para conjuntos homogêneos e heterogêneos, por exemplo `VERIFIED_FUZZ_BOUNDED`, `VERIFIED_RUNTIME_CHECKED` e `VERIFIED_MIXED_TIERS` apenas quando houver mais de uma garantia distinta; fazer o equivalente para graph. Trocar “tier mais fraco” por um campo com o conjunto de tiers/assurances por nó e uma regra de agregação explícita, sem ordenar fuzz e runtime arbitrariamente.

### B-03 — `properties_checked` mistura predicado compilado e predicado avaliado

O aceite define `properties_checked` como cláusulas “efetivamente avaliadas”, mas depois diz que no runtime conta predicados “compilados como assertivas”. Compilação não é execução. No código atual, `verify_node_smt` retorna `RUNTIME_CHECKED_ONLY` depois da checagem de satisfatibilidade do PRE, com zero obrigações; graph open/commit não executam a cápsula. Portanto o critério não diz se `properties_checked` pode ser positivo antes de qualquer invocação real.

Correção mínima: separar `properties_instrumented` (guardas emitidas) de `properties_evaluated`/`properties_checked` (predicados executados, ligado a um run e suas amostras). Até haver execução observada, graph/build devem informar instrumentação e zero propriedades efetivamente verificadas; não chamar compilação de avaliação.

### B-04 — A varredura anunciada “completa” não cobre a árvore que o texto promete

O aceite automatizado extrai literais de `axiomc/*.py` (glob de primeiro nível). O pacote também contém arquivos Python em `axiomc/experimental/` e `axiomc/data/`, além do backend C. A inspeção atual encontrou apenas tokens de tier `SMT_PROVED` no C/dados, não outro emissor atual de status; isso não fecha a lacuna futura do teste. Uma nova ocorrência de saída fora do glob não reprovaria o gate.

Correção mínima: tornar o inventário recursivo e abranger os arquivos/fontes que emitem status ou recibos, incluindo a árvore experimental e os geradores/backends; diferenciar status emitido de token de tier solicitado e de nome de stage de erro. A allowlist deve referenciar ocorrência/contexto e justificativa, não apenas uma lista de strings únicas.

### B-05 — Correção de referências ativas ficou incompleta

- O valor do registro AX-PLAN-001 em `AX-GOV-001` está atualizado na célula de status, mas a descrição da mesma linha ativa ainda termina com “Fases 26–28 congeladas até Fases 19–22 em CLOSED_VERIFIED” (`AX-GOV-001`, L139). Isso contradiz o estado 17–25 fechado / corretivas 26–29 planejadas.

- O PLAN contém o mapa explícito `26→30, 27→31, 28→32` (AX-PLAN-001, L272). O ADR-002 só diz que referências antigas 26–28 “passam a 30–32” (ADR-002, L45); não registra o mapa individual exigido pela emenda.

Correção mínima: remover/atualizar a frase antiga na descrição viva do registro e escrever o mapa individual na nota do ADR-002. As menções nos changelogs antigos podem permanecer históricas.

### B-06 — Aceite LSP valida presença de ação, não o efeito da edição

Na Fase 29, os fixtures verificam range/código e presença da ação em `textDocument/codeAction`. Isso não comprova que o `WorkspaceEdit` é aplicável nem que produz correção segura. O sufixo dos códigos também é deixado para ser fixado no teste, em vez de ficar normativo no plano.

Correção mínima antes da Fase 29: listar os códigos estáveis exatos e, para cada ação, aplicar o edit retornado à fixture; comparar o texto resultante esperado e reexecutar diagnóstico/checagem. Para `PINNED_TEST`, fixar witness e linha/texto esperado do teste criado.

## Ordem, compatibilidade, escopo e riscos

- Ordem: 26→27 tem sentido para definir o formato de `properties_checked` e `assurance_kind` antes de adaptadores/consumidores. A emenda, porém, não pode deixar fuzz vazio aceito/publicável entre as duas. Não recomendo inverter fases inteiras; recomendo incorporar o guard mínimo de F-02 à 26 ou impedir qualquer exposição do resultado até 27.

- Registry: a migração aditiva é uma decisão válida e está declarada: `publish_status` qualificado, `assurance_kind` primário e `status="PUBLISHED"` preservado para compatibilidade. O teste precisa afirmar que o campo antigo significa somente “publicado no Registry”, nunca “verificado”, e que clientes antigos e novos leem o mesmo pacote nos três tiers. A compatibilidade não resolve B-01.

- Garantia pública: `UNKNOWN_TIMEOUT` continua não aceito pelo conjunto atual; o aceite da Fase 26 deve afirmar explicitamente que timeout não pode produzir sucesso em CLI/MCP/graph/build/Registry. O probe atual retorna REJECTED genérico, então há comportamento concreto a corrigir.

- Mistura de escopo: a Fase 26 junta fidelidade de garantia com a limpeza de `ResourceWarning` da suíte F24. A higiene tem critério separado (“F24 sem warning”), mas não é requisito de tier; convém isolá-la como subentrega não mascarável ou movê-la para backlog da F24. Não bloqueia isoladamente a fase se reportada em coluna separada.

- Documentação gerada: o PLAN declara `docs/documentacao/` atrasada e atribui dono/momento à entrega READY da 26. Isso satisfaz declaração e responsabilidade, mas não demonstra que a árvore não seja publicada. Se ela alimenta o site ou é referência externa, a sincronização precisa anteceder publicação, mesmo que a atualização do repositório permaneça na entrega da Fase 26.

- Pré-condições: Z3, gcc e Node/skip estão listados nos gates de cada fase. A sonda F-03 é sintética; não vi dependência declarada de endpoint de agente para os aceites novos. Os limites de ambiente estão suficientemente visíveis, desde que o relatório da reauditoria informe skips e suas contagens como escrito.

## Governança e decisão de abertura

Os itens 10–13 do PLAN escrevem gates por fase, exigem `READY_FOR_REAUDIT` e reservam `CLOSED_VERIFIED` à reauditoria externa independente com PoCs no HEAD declarado. A regra de promover somente após F-02 também está escrita no item 10, e o inventário exige que cada status com `PROVED` seja comprovado por SMT concluído ou renomeado. Portanto esses dois pontos não estão apenas no relatório.

Decisão: não aprovo a abertura da Fase 26 neste estado. Para destravar a abertura, faça a emenda mínima B-01 a B-05: guard/barreira real para fuzz sem propriedade, semântica de agregados e execução de propriedades definida, varredura cobrindo os emissores recursivamente e correção das duas referências de governança. B-06 é obrigatório antes de executar/fechar a Fase 29. Não é necessário reescrever o roadmap inteiro nem renumerar fases.

## Limites desta validação

Não executei a suíte completa nem um swarm fim a fim com worker externo; não provoquei timeout real de solver, execução de Node, build gcc, publicação num site, nem migração de cliente Registry de outra versão. Os 15 probes foram ad-hoc e focaram nos PoCs e superfícies que a emenda declara corrigir; os critérios ainda precisarão ser testados no código implementado em reauditoria independente. Nenhum arquivo do repositório AXIOM-0 foi alterado e nenhum commit foi criado.
