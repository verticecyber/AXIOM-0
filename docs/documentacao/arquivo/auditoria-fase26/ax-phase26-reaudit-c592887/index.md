---
title: Reauditoria adversarial — Fase 26 AX-TIER-FIDELITY
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_C592887.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-c592887/index.html
---

# Reauditoria adversarial — Fase 26 AX-TIER-FIDELITY

Data: 15/12/2026 Repositório: `verticecyber/AXIOM-0` Branch / HEAD examinado: `main` / `c59288758cc6eaf86817ae8dfd529f188e9a0c16` Pai da implementação: `b21cddd` (abertura documental); base de implementação `9b09cc2` Estado da árvore versionada: limpa no início e no fim. Nenhum arquivo de produção foi alterado; nenhum commit foi criado.

## Parecer

## REPROVADO — bloqueadores de garantia

A suíte dedicada da Fase 26 passa, assim como a suíte F24 sob `ResourceWarning` tratado como erro e o build estrito da documentação. Isso não basta para fechar a fase: a varredura de rótulos `PROVED` deixa passar uma nova emissão no mesmo arquivo já autorizado, e há dois caminhos de código que publicam rótulos de prova sem exigir prova SMT correspondente.

Fase 26 não pode ser marcada `CLOSED_VERIFIED`. O registro correto é: `READY_FOR_REAUDIT — reauditoria reprovada; bloqueadores BF26-01..03`. A Fase 27 continua PLANNED até esses bloqueadores serem corrigidos e uma reauditoria externa validar as correções e reexecutar os PoCs.

## Bloqueadores

### BF26-01 — Allowlist de PROVED não é por ocorrência nem por contexto

Severidade: bloqueador.

O teste `test_proved_sweep_allowlist` transforma os resultados em pares `(arquivo, literal)` dentro de um `set`. Assim, duas ocorrências iguais no mesmo arquivo colapsam para uma só. A allowlist declara a justificativa do literal por arquivo, mas não demonstra que cada ponto de emissão está protegido pelo gate descrito.

Contraprova em cópia temporária, fora do checkout:

- Injetei um literal `"PHASE26_NEW_PROVED_STATUS"` em `axiomc/experimental/codegen_gpu.py`: o teste falhou, como esperado.

- No arquivo já autorizado `axiomc/synth.py`, injetei uma nova função `unauthorized_status(): return "SYNTHESIZED_PROVED"`, sem gate SMT: o mesmo teste passou.

Saída observada no segundo caso:

```
test_proved_sweep_allowlist ... ok
Ran 1 test
OK
```

A primeira mutação prova que o teste detecta literais novos em arquivos não autorizados; a segunda demonstra que ele não detecta o caso adversarial relevante: uma nova emissão do mesmo literal em arquivo autorizado. O comentário da allowlist diz que `SYNTHESIZED_PROVED` só é emitido após SMT, mas o teste não valida essa condição.

Correção mínima: identificar cada ocorrência por sítio estável (por exemplo, arquivo + função/ramo AST + literal, ou marcador de emissão), não apenas arquivo + texto. Adicionar uma mutação que insira o literal permitido numa função emissora sem verificação, dentro de arquivo já autorizado, e exigir falha.

### BF26-02 — Recibo do swarm afirma PROVED para tier fraco

Severidade: bloqueador.

Em `axiomc/swarm.py`, a aceitação do nó de arquitetura usa `is_accepted_verdict`, que aceita resultados de runtime e fuzz além de `PROVED`. Porém, o relatório constrói `SwarmExecutionReport(True, ...)` e `format_swarm_receipt` inclui incondicionalmente:

```
ARCHITECT_SPEC: PROVED_MODULAR_ASSUME_GUARANTEE ✓
```

A suíte da Fase 26 cobre um worker loopback e confirma que o registro de tentativa preserva o tier fraco, mas não verifica o texto do recibo. Portanto, o conserto do tier no registro não impede um rótulo formal falso no recibo.

Correção mínima: transportar a garantia real do verificador do arquiteto até o relatório. Emitir o rótulo com `PROVED` somente se todos os nós de arquitetura tiverem resultado SMT `PROVED`; para tiers fracos, escrever o tier/garantia real. Acrescentar teste loopback com arquiteto `RUNTIME_CHECKED` e outro `FUZZ_BOUNDED`, verificando o recibo completo e ausência de qualquer composto `PROVED`.

### BF26-03 — Upsert de declaração não-nó retorna APPLIED_PROVED sem prova própria

Severidade: bloqueador.

Em `axiomc/graph_workspace.py`, no retorno geral de `upsert`, o estado é calculado como:

```
status=self._applied_status(_sr_up) if kind == "@node" else "APPLIED_PROVED"
```

Para tipos, capabilities e outras declarações que não sejam nós, o código devolve `APPLIED_PROVED` sem `_sr_up`; o caminho também preenche `assurance_kind="formal"` quando esse resultado é inexistente. A análise estática e a revalidação dos nós dependentes não equivalem a uma prova SMT da própria declaração. Uma declaração nova sem nós dependentes pode passar com zero nós reprovados e receber o rótulo formal.

Esse caminho não foi executado como PoC nesta rodada; a conclusão vem do ramo de código citado, não de uma saída runtime. A varredura atual deveria tê-lo detectado, mas sua allowlist não distingue emissão por contexto (BF26-01).

Correção mínima: para mutação não-nó sem prova SMT associada, responder com estado neutro explícito, como `APPLIED_VALIDATED`, sem `PROVED` e sem declarar garantia formal. Se a semântica pretendida for que a declaração herda prova dos nós afetados, emitir `APPLIED_PROVED` apenas quando houver pelo menos um conjunto completo de resultados SMT recém-verificados e todos forem `PROVED`. Adicionar PoC para um tipo/capability sem nó dependente e outro que invalide/reverifique nó dependente.

## Critérios da fase — matriz de validação

| Critério | Evidência nesta rodada | Julgamento |
| --- | --- | --- |
| Varredura recursiva de `PROVED`, classificada e protegida por allowlist | Literal novo em arquivo não autorizado falha; nova emissão com literal autorizado em `axiomc/synth.py` passa | REprovado — BF26-01 |
| `SYNTHESIZED_STATIC_ONLY` não se apresenta como prova SMT | Suíte F26 dedicada passou; caso de síntese estática sem SMT foi coberto | Aprovado no caso executado |
| Guard `NO_OUTPUT_PROPERTY` nas superfícies declaradas, antes de aceitar/publicar | Suíte F26 passou nos casos API/CLI/MCP/graph/Registry e positivos de controle | Aprovado nos casos cobertos |
| Agregados preservam mistura e não ocultam rejeição/timeout | Casos homogêneos/mistos e lotes com fuzz sem propriedade e timeout sintético passaram | Aprovado para os casos amostrados |
| `properties_checked` versus `properties_instrumented`; runtime sem execução fica guardado | Testes MCP/API para ausência de execução e execução observada passaram | Parcial: implementação MCP conta apenas cláusulas `POST`; não foi verificado se `INV` e regras do tipo de saída devem integrar o contador/garantia publicada. Critério deve declarar explicitamente o conjunto contado. |
| `proofs[]` contém apenas obrigação SMT real, reexecutada e hash conferido | PoC positivo reexecutou Z3 e validou asserts/hash; fuzz/runtime sem prova não aparecem como prova | Aprovado nos casos executados |
| Exportador vazio não cria artefato/prova falsa | O ramo de fallback com exporter forçado a retornar vazio não foi executado | Não verificado |
| `graph_commit` runtime pode gravar somente com garantia explícita | PoC runtime com POST falso passou como `COMMITTED`, com tier/assurance declarado | Aprovado no caso executado |
| `graph_commit` recusa SMT falso e não deixa arquivo de sucesso | Não executado nesta rodada | Não verificado |
| Build separa `BUILT` de `verification_status` | Casos runtime e SMT na suíte F26 passaram; runtime pode construir com status de verificação honesto e SMT reprovado não é `BUILT` | Aprovado nos casos cobertos |
| Equivalência fuzz recebe status fraco; SMT continua formal | Par fuzz com propriedades e par SMT passaram em API/MCP | Aprovado para pares com propriedade |
| Equivalência fuzz com saída sem propriedade é recusada | O teste F26 não inclui par sem propriedade; o código contém guarda explícita de recusa em `verify_equivalence` | Implementado, mas contraprova runtime não executada |
| Swarm preserva tier fraco em tentativa | Execução loopback amostrada e teste dedicado passaram | Parcial: o recibo contradiz o tier; BF26-02 |
| Upsert graph nunca atribui garantia formal sem base | Inspeção encontrou retorno não-nó `APPLIED_PROVED` sem resultado SMT próprio | Reprovado — BF26-03 |
| TLS sem `ResourceWarning` | Fase 24 executada com `-W error::ResourceWarning`: 14 testes, OK | Aprovado |
| Documentação gerada atualizada / build estrito | `mkdocs build --strict` concluiu com exit 0 | Aprovado (aviso não fatal do tema Material sobre fim de suporte em 2027) |
| Suíte completa verde | 331 testes totais; 329 passaram, 1 skip, 1 falhou | Não verde. Falha no teste Phase 5 por “Rascunho” em `mkdocs.yml`; o blob de `mkdocs.yml` é idêntico ao pai `9b09cc2`, portanto é dívida preexistente, não regressão introduzida pela Fase 26. O relatório de entrega “331 OK, 1 skipped” não confere com a execução. |

## Execução, ambiente e números brutos

| Execução | Comando | Resultado |
| --- | --- | --- |
| Suíte dedicada F26 | `.venv/bin/python -m unittest tests.adversarial.test_phase26_tier_fidelity_suite` | 18 testes, OK; 22,142 s de execução de testes (22,722 s total) |
| Suíte completa | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | 331 testes; 329 OK, 1 skipped, 1 failure; 330,731 s |
| Fase 24 com warnings estritos | `.venv/bin/python -W error::ResourceWarning -m unittest tests.adversarial.test_phase24_zero_trust_suite` | 14 testes, OK; nenhum warning fatal |
| Documentação | `.venv/bin/mkdocs build --strict --site-dir /tmp/axiom-f26-mkdocs-check` | exit 0; build em 3,90 s |
| Mutação da allowlist | Teste F26 isolado em cópia temporária | Literal novo em arquivo não allowlisted: falha esperada. Emissão `SYNTHESIZED_PROVED` sem gate em arquivo já allowlisted: passa indevidamente |
| Diferença de asserts da migração | `git diff 9b09cc2..HEAD -- tests/adversarial/test_phase19_sound_smt_suite.py` | Só altera a expectativa do contador de fuzz: `samples_checked >= 1000` e `obligations_checked == 1`; não alterou a matriz congelada |

Ambiente observado: Python 3.14.4; Z3 4.13.4; cryptography 44.0.0; SymPy 1.14.0; GCC 15.2.0; MkDocs 1.6.1. Node e rustc ausentes. O único skip foi o caso de execução JS do playground dependente de Node, declarado pela suíte. O swarm foi exercitado somente em loopback; nenhum endpoint remoto foi testado. A suíte completa emitiu também avisos de recursos em testes de fases anteriores, embora a suíte F24 com `ResourceWarning` como erro tenha passado.

## Ressalvas e limites

- O timeout permanece sintético no adaptador. Não foi provocado timeout real do solver nesta rodada.

- Não forcei o exporter SMT a retornar vazio; não executei o caso de recusa de `graph_commit` com SMT falso; nem rodei par de equivalência fuzz sem propriedade. Esses critérios não recebem crédito de execução nesta reauditoria.

- O sucesso do build estrito confirma a documentação versionada no checkout, não prova por si só que todos os consumidores externos do Registry interpretam corretamente os novos campos. Os testes verificam os consumidores internos cobertos pela suíte, não integrações de terceiros.

- O teste da suíte completa falhou por arquivo inalterado entre a base e HEAD. Isso afasta regressão da Fase 26, mas impede repetir a afirmação de “suite completa verde” sem exceção formal ou correção da dívida preexistente.

## Correção mínima para destravar

- Corrigir BF26-01 com allowlist por sítio/contexto e contraprova de literal duplicado em arquivo autorizado.

- Corrigir BF26-02 para que recibo e campo `architect_proved` reflitam a garantia realmente observada; adicionar testes de recibo para tiers runtime e fuzz.

- Corrigir BF26-03 para que upsert não-nó não emita `APPLIED_PROVED` sem resultados SMT atuais, e cobrir casos com e sem nós dependentes.

- Completar os três ramos de execução pendentes da matriz (exporter vazio, commit SMT falso sem arquivo e equivalência fuzz sem propriedade).

- Registrar a falha de Phase 5 como dívida de baseline com exceção aprovada para o gate, ou corrigi-la separadamente. Até isso ocorrer, não declarar a suíte completa como verde.

Depois das correções, reexecutar a suíte F26, a suíte completa, F24 com `-W error::ResourceWarning`, o build MkDocs estrito e todos os PoCs acima. Só a reauditoria independente pode promover a fase para `CLOSED_VERIFIED`.

## Texto mínimo de governança sugerido

```
Fase 26 — READY_FOR_REAUDIT.
Reauditoria externa em c592887: REPROVADA, bloqueadores BF26-01, BF26-02 e BF26-03.
CLOSED_VERIFIED permanece vedado até correção e reexecução independente dos PoCs e gates.
A suíte completa reportada como verde não foi reproduzida: 329 OK, 1 skipped, 1 failure (dívida preexistente em mkdocs.yml).
Fase 27 permanece PLANNED enquanto depende das garantias de tier da Fase 26.
```

Nenhuma implementação, publicação, merge ou commit foi realizado nesta validação.
