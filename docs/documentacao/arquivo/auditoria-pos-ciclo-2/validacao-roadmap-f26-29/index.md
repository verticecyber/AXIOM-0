---
title: Parecer de validação adversarial — Roadmap AXIOM-0 Fases 26–29
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/VALIDACAO_ROADMAP_F26_29.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/validacao-roadmap-f26-29/index.html
---

# Parecer de validação adversarial — Roadmap AXIOM-0 Fases 26–29

Data: 14/12/2026 Baseline examinado: branch main, HEAD 01dd067afbc28c9332992a17ac9b39a5ee5a38b0 Commit do roadmap: 01dd067, filho direto de cf26092 Estado do checkout ao final: limpo, main alinhada a origin/main Parecer único: REPROVADO — Fase 26 não deve abrir ainda.

## Síntese

Os cinco PoCs explicitamente exigidos reproduziram no HEAD atual. Também repeti F-03 como sondagem sintética do adaptador MCP: o veredicto UNKNOWN_TIMEOUT foi devolvido como REJECTED/SMT_SPEC_CHECK. Não provoquei timeout real do solver e não reexecutei cada F/N individualmente; os achados fora da amostra de PoCs foram confrontados com os documentos-fonte e com os critérios do plano. Confirmei que os gates de reauditoria e a reserva da palavra PROVED estão escritos no plano, e que F-01–F-08 e N-01–N-04 têm alocação nominal por ID.

O plano, porém, ainda não está seguro para abrir a Fase 26:

- O cabeçalho e a síntese ativa do AX-PLAN-001 ainda dizem que as fases 26–28 são o ciclo v0.10 congelado, em contradição com a alocação nova de 26–29.

- A Fase 26 não testa todas as saídas do próprio escopo: graph_commit aceita e grava uma cápsula runtime com POST falso, e build_wasm não devolve o tier. A resposta MCP também carrega um array chamado proofs para tiers não SMT, com SMT-LIB sem nenhuma asserção.

- A qualificação do status público PUBLISHED pode quebrar consumidores existentes. O plano não define versão do esquema, compatibilidade ou migração.

- Se a Fase 26 for promovida separadamente, F-02 continua permitindo FUZZ_BOUNDED_5K_OK e publicação de fuzz sem propriedade até a Fase 27. O plano precisa impedir a promoção isolada desse intervalo ou puxar a guarda de F-02 para a Fase 26.

A ordem 26 → 27 continua defensável e minimiza retrabalho, mas precisa do bloqueio de promoção entre as duas. As correções mínimas estão em “O que destrava a Fase 26”.

## 1. Baseline, escopo e limites

Confirmei no checkout, sem confiar no prompt:

- HEAD: 01dd067afbc28c9332992a17ac9b39a5ee5a38b0.

- Branch: main.

- Pai do commit: cf2609256da22222666cf9dd01589cff2646d31d.

- Repositório limpo antes e depois das sondagens; não alterei fonte, documentação do projeto ou testes, e não fiz commit.

- Documentos lidos: os dois relatórios-fonte em docs/project/auditoria-pos-ciclo-2/, AX-ROADMAP-F26-29_RELATORIO.md, o §9/§10 e mapa §11/§12 do AX-PLAN-001, e AX-ADR-002.

Reexecutei sondagens ad-hoc no venv existente com Z3 4.13.4, chamando métodos reais de AxiomMCPServer e as APIs do verificador em processo; não subi transporte JSON-RPC nem endpoint externo. Os arquivos temporários e caches ficaram fora do checkout. Não rodei a suíte completa nem mutação de código nesta tarefa de validação de plano; isso não é parecer de implementação nem fechamento de fase.

## 2. Reproduções no HEAD atual

### Cinco classes exigidas

| Classe | Entrada e chamada | Saída observada | Resultado |
| --- | --- | --- | --- |
| F-01 — MCP colapsa tier | AxiomMCPServer._tool_check com cápsula RUNTIME_CHECKED, PRE x ≥ 0, identidade, sem POST | status PROVED; capsule tier/engine RUNTIME_CHECKED; obligations 0; tests_passed 0 | Reproduzido |
| F-02 — fuzz sem propriedade | API verify_program_smt e CLI JSON; FUZZ_BOUNDED, PRE −100000 ≤ x ≤ 100000, identidade, sem POST/INV/regra | FUZZ_BOUNDED_5K_OK; engine FUZZ_BOUNDED_5K; 5000 amostras/obligations; tests_passed 0 | Reproduzido |
| N-01 — graph abre como provado | graph_open de RUNTIME_CHECKED, PRE 0–10, POST OUT ≥ 100, corpo identidade | OPEN_PROVED; verified_nodes 1; error null | Reproduzido |
| N-02 — equivalência amostrada | Dois nós FUZZ_BOUNDED equivalentes por ADD com operandos trocados; PRE alargada para incluir a faixa amostrada | EQUIV_PROVED; engine FUZZ_BOUNDED_5K; witness null; sem contagem de amostras na resposta | Reproduzido |
| F-04 — quickstart sem permissão | Execução literal de ./axiom check examples/numeric_fuel_domains/finance_settlement.ax | Bash: ./axiom: Permission denied; Git registra modo 100644 | Reproduzido |
| F-03 — timeout no MCP | Sondagem sintética: verify_program_smt substituído por SMTProofResult UNKNOWN_TIMEOUT | status REJECTED; stage SMT_SPEC_CHECK; delta ainda contém STATUS UNKNOWN_TIMEOUT | Reproduzido; sem timeout real do Z3 |

A primeira tentativa do PoC de equivalência usou PRE 0–10 e foi rejeitada como amostragem insuficiente, com “Insufficient fuzz samples (44)”. Alarguei PRE para −1000–1000, sem alterar o corpo; então a equivalência foi reportada como EQUIV_PROVED pelo engine FUZZ_BOUNDED_5K. Esse controle confirma que o resultado não veio de um caso bloqueado pelo mínimo de amostras.

A alternativa proposta no plano para o quickstart funciona: python -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax retornou PROVED, Z3-QF_BV-Decimal128, 5 obligations e 2 TESTs. Isso valida essa alternativa específica, não o launcher ./axiom do README.

### Sondagens adicionais sobre superfícies e consumidores

| PoC adicional | Resultado bruto |
| --- | --- |
| MCP _tool_check com FUZZ_BOUNDED sem propriedade | status PROVED; capsule tier FUZZ_BOUNDED; engine FUZZ_BOUNDED_5K; obligations 5000; tests_passed 0. |
| Registry temporário com o mesmo fuzz sem propriedade | status PUBLISHED. O pacote foi escrito apenas dentro de TemporaryDirectory. |
| LSP _compute_diagnostics para runtime sem POST e fuzz sem propriedade | [] nos dois casos; nenhum diagnóstico informativo de tier. |
| graph_commit do workspace runtime com POST falso | status COMMITTED; total_nodes 1; L0 de 182 bytes gravado em diretório temporário. A descrição da tool promete “Verify 100% proved workspace integrity”. |
| MCP _tool_build_wasm para runtime com POST falso | status BUILT; resposta não inclui tier, assurance_kind ou status de verificação. |
| proofs em _tool_check runtime/fuzz | A resposta inclui proofs[0].smt2 com declaração de x e apenas check-sat, sem asserções. O array é rotulado como proofs apesar de não representar uma prova SMT daquele tier. |

Estas três últimas observações não aparecem como PoCs próprios nos relatórios-fonte. Elas estão próximas das superfícies já alocadas à Fase 26, mas os critérios não as nomeiam. São extensões de cobertura necessárias, não novos IDs atribuídos aos relatórios.

## 3. Matriz achado → fase → critério → julgamento

| ID | Alocação | Critério previsto no plano | Julgamento |
| --- | --- | --- | --- |
| F-01 | 26 — AX-TIER-FIDELITY | MCP runtime e fuzz-com-propriedade não retornam PROVED; status+tier por cápsula; assurance_kind/properties_checked; controle SMT continua PROVED | Parcial. Critério é executável para axiom_check, mas precisa cobrir tools de build, graph_commit e vínculo entre tier e proofs/SMT-LIB. |
| F-02 | 27 — AX-FUZZ-PROPERTY | Sem propriedade: NO_OUTPUT_PROPERTY na API, CLI JSON e MCP; com propriedade: fuzz segue aceito e properties_checked &gt; 0; amostragem insuficiente rejeitada; Registry recusa publicação sem propriedade | Bom e executável. Separar properties_checked de amostras/obligations é o critério certo. Falta uma barreira para não promover Fase 26 isoladamente antes desta correção. |
| F-03 | 26 | UNKNOWN_TIMEOUT permanece inconclusivo, com stage próprio e distinto de REJECTED com witness | Bom. O plano identifica que a sonda é sintética; a reauditoria deve injetar o veredicto no adaptador. |
| F-04 | 28 — AX-FIRST-CONTACT | Modo 100755 ou quickstart alterado e executado em checkout limpo | Bom. A alternativa python -m axiomc.cli foi executada com sucesso. |
| F-05 | 28 | Recibos por tipo, Decimal/Float64 legíveis, cru separado, steps e LATENCY explicados; testes por tipo | Bom. Há saídas esperadas concretas e teste para Int64, Decimal e Float64. |
| F-06 | 29 — AX-DIAGNOSTICS | LSP por classe aponta span real de cláusula/token, inclui código, witness quando disponível e ação localizada | Executável com ressalva. Acrescentar fixtures mínimas e ranges numéricos esperados (linha/coluna LSP, base zero e unidades UTF-16) para evitar interpretações diferentes na reauditoria. |
| F-07 | 28 | Exemplos de domínio ensinam SSA semântico; grep para não deixar registradores numéricos como estilo ensinado | Executável com ressalva. Fixar o inventário de exemplos sujeitos ao teste e uma allowlist para exemplos que demonstrem registradores internos. Preferir verificação automatizada ao grep textual amplo. |
| F-08 | 28 | Página inicial apresenta mapa de versões e fluxo escrever → checar → interpretar | Parcial. O aceite deve declarar os rótulos exatos !AXIOM v0.1, spec v0.9 e pacote 0.9.0-alpha, além de testar que os links chegam às referências normativas. |
| F-09 | Backlog; mapeado à 31 — AX-EDIT-ALGEBRA | Fora das fases 26–29; pacote de contexto na 30, patch/diff/sombra na 31, negociação na 32; abertura futura condicionada a métricas do custo total do loop | Aceito como backlog deliberado. Não está esquecido nem coberto só por intenção: a Fase 31 define operadores e diff semântico. Não tem data, o que deve permanecer declarado como decisão de prioridade. |
| N-01 | 26 | graph_open/upsert runtime com POST falso não retorna OPEN_PROVED/APPLIED_PROVED; status/tier por nó | Parcial. Falta graph_commit, que no HEAD grava e retorna COMMITTED para o mesmo caso. |
| N-02 | 26 | Equivalência fuzz usa status sem PROVED, informa amostras/propriedades; equivalência SMT continua EQUIV_PROVED | Bom. A sondagem reproduz o engine fuzz sob EQUIV_PROVED. Testar também a resposta MCP, não só a função interna, e afirmar contagem. |
| N-03 | 26; guarda de propriedade em 27 | Ato de publicação qualificado pelo tier; Fase 27 recusa fuzz sem propriedade | Bloqueador de compatibilidade. O status atual PUBLISHED é público em CLI, MCP e Registry e tem asserts positivos em testes existentes. A substituição por novos status não tem plano de versão, compatibilidade ou migração. |
| N-04 | 26 | LSP emite diagnóstico informativo que declara tier fraco e garantia real | Bom. A sondagem atual retorna silêncio. O span/código detalhado permanece na Fase 29, sem conflito. |

Cobertura por ID não está dissolvida em fase guarda-chuva. F-01/F-03/N-01–N-04 têm aceites por ID na 26; F-02 na 27; F-04/F-05/F-07/F-08 na 28; F-06 na 29. F-09 está justificado e mapeado para a 31.

## 4. Bloqueadores

### B-01 — Referências normativas ativas ainda atribuem 26–28 ao ciclo v0.10

O mapa de renumeração está correto em AX-PLAN-001, §11: 26→30 AX-CONTEXT-JOURNAL, 27→31 AX-EDIT-ALGEBRA, 28→32 AX-NEGOTIATE. As headings das fases 30–32 e a nota de renumeração do ADR-002 também foram atualizadas.

Mas o grep encontrou referências sem qualificação histórica:

- AX-PLAN-001:10, campo Status, diz “Fases 26–28 congeladas” como resumo corrente.

- AX-PLAN-001:231 diz que as Fases 26–28 constroem a camada v0.10.

- AX-ADR-002:10, Evidência de Validação, ainda chama a trilha v0.10 de Fases 26–28.

As referências nos changelogs v5.2/v5.3 do PLAN e no changelog v1.0 do ADR são históricas e podem ficar. Os três pontos acima não são rotulados assim e contradizem a nova alocação. O campo Status também ainda resume Fases 20–25 como ativas, embora o HEAD esteja depois do fechamento da Fase 25.

Correção mínima: atualizar o status e a síntese ativa do PLAN para dizer que as corretivas 26–29 estão PLANNED e que o ciclo v0.10 é 30–32; atualizar ou marcar como histórica a Evidência de Validação do ADR. Não reescrever changelogs.

### B-02 — Aceite da Fase 26 não cobre graph_commit, wrappers de build e artefatos de prova

A Fase 26 afirma cobrir tools MCP de build/graph e o workspace de grafo, mas os testes por ID exercitam axiom_check, graph_open/upsert e outras superfícies listadas, não graph_commit nem o vínculo entre proofs e o tier.

Com o PoC runtime de POST falso, graph_commit retornou COMMITTED e escreveu o L0; o schema da tool descreve o commit como verificando “100% proved”. build_wasm retornou BUILT sem assurance/tier. _tool_check ainda devolveu um campo proofs contendo SMT-LIB sem assert para runtime/fuzz.

Correção mínima: incluir esses três casos no aceite da Fase 26. Para graph_commit, decidir e testar se tiers fracos são recusados ou se o commit é permitido com tier/garantia explícitos e descrição corrigida. Para build tools, separar sucesso de compilação de garantia da verificação. Só anexar artefato chamado proof quando houver obrigação SMT efetivamente provada; caso contrário, rotular como script/obrigação não provada e não colocá-lo em proofs.

### B-03 — Mudança pública do Registry sem contrato de compatibilidade

Hoje CLI, MCP e Registry retornam status PUBLISHED; tests/test_phase11_registry_net_replay_suite.py:120, 327 e 351 dependem desse literal. A Fase 26 propõe PUBLISHED_SMT_PROVED, PUBLISHED_FUZZ_BOUNDED e PUBLISHED_RUNTIME_CHECKED. Isso muda o contrato consumido por clientes existentes.

Correção mínima: registrar a estratégia de compatibilidade na Fase 26 e testá-la. Pode ser mudança versionada do schema com migração declarada, ou campos novos qualificados com compatibilidade explícita e depreciação do campo antigo. O aceite deve cobrir chamadas CLI, MCP e API Registry, incluindo um consumidor legado e um novo. Não basta ajustar os asserts atuais para os nomes novos.

### B-04 — A sequência permite publicar a correção incompleta da Fase 26 antes da guarda F-02

A ordem 26→27 reduz o risco maior primeiro: tira PROVED de runtime/fuzz/equivalência/graph. E evita que a Fase 26 tenha de integrar status novos enquanto ainda está redesenhando o verificador e o Registry. Se F-02 fosse implementado primeiro, NO_OUTPUT_PROPERTY passaria a ser um novo resultado que todos os adaptadores da 26 precisariam tratar; há sobreposição com o aceite atual da 27 para Registry.

Mas F-02 é corrigido só na Fase 27. Após uma Fase 26 isolada, um fuzz sem propriedade ainda pode retornar FUZZ_BOUNDED_5K_OK e ser publicado como PUBLISHED_FUZZ_BOUNDED. O tier deixa de dizer PROVED, mas ainda comunica sucesso sem propriedade verificada.

Correção mínima: manter a ordem 26→27, porém escrever um gate de promoção: a 26 pode ser implementada e chegar a READY_FOR_REAUDIT, mas não pode ser publicada/mesclada isoladamente enquanto a 27 não fechar; alternativa é trazer a recusa de propriedade ausente para a 26. O plano atual não declara essa barreira.

## 5. Ordem, mistura de escopo e critérios

### Sequência recomendada

Defendo 26→27→28→29, com a barreira acima entre 26 e 27. A Fase 26 estabelece o vocabulário de assurance/status e corrige a palavra PROVED em múltiplas superfícies. A 27 então corrige a semântica-fonte e usa o Registry já qualificado. Fazer 27 antes muda ACCEPTED_VERDICTS e introduz NO_OUTPUT_PROPERTY antes de os adaptadores estarem preparados, criando retrabalho e deixando PROVED em runtime/graph/equivalência durante esse período.

A Fase 28 pode intercalar após 27 sem dependência semântica. A 29 complementa o aviso de tier da 26 com ranges e ações localizadas.

### Escopo misturado

A Fase 28 reúne um bug de execução de onboarding, semântica de recibo e conteúdo de documentação. Os critérios separam os IDs e têm asserts por tipo, então não está dissolvido; pedir resultados e regressões separados por F-04/F-05/F-07/F-08 impedirá a parte editorial de mascarar falha de recibo. A Fase 29 separa spans e ações LSP das garantias de tier, o que é uma boa fronteira.

### Governança e palavra PROVED

A Fase 26 declara diretamente que PROVED em qualquer composto fica reservado a prova SMT concluída. Os aceites limitam EQUIV_PROVED a equivalência SMT e mantêm FUZZ_BOUNDED em status próprio. A regra está no PLAN, não só no relatório.

A Fase 26 escreve READY_FOR_REAUDIT e CLOSED_VERIFIED após reauditoria externa repetir F-01/F-03/N-01–N-04. A 27 exige que a reauditoria refaça F-02. As fases 28 e 29 dizem “Gate idem”, referenciando a regra anterior. Não encontrei fase sem gate, mas replicar a frase completa nas quatro fases torna o pacote copiável e elimina dependência de “idem”.

## 6. Pré-condições de execução

No ambiente desta validação: Z3 4.13.4 disponível no venv; gcc em /usr/bin/gcc; Node e rustc ausentes. A ausência de rustc não afeta os critérios das fases 26–29. Não usei endpoint remoto.

O teste existente do detector de playground chama skipTest quando Node não existe (tests/adversarial/test_postcycle_audit_regression_suite.py:251–253). Como as fases novas pedem suíte completa verde sem declarar política de skips, um re-auditor sem Node pode obter resultado verde com um caso omitido. A Fase 28 também deve declarar gcc como pré-requisito dos recibos/run nativos, e a instalação de dependências Z3 como pré-requisito da matriz.

Ressalva: não executei a suíte completa nesta validação de plano; executei as contraprovas direcionadas acima. Antes de fechar uma fase, a reauditoria deve rodar a suíte completa no ambiente declarado, reportar contagem de skips e repetir os PoCs; “OK” com skip não deve ser resumido como execução de todos os testes.

## 7. O que destrava a Fase 26

O ajuste mínimo ao roadmap é:

- Corrigir as referências ativas antigas em AX-PLAN-001:10/231 e AX-ADR-002:10, preservando changelogs históricos.

- Acrescentar à matriz executável da Fase 26 os PoCs graph_commit runtime falso, build_wasm sem tier e proof payload não-SMT; declarar a resposta esperada em cada um.

- Especificar a estratégia de compatibilidade e migração para o status PUBLISHED e cobri-la em CLI/MCP/Registry.

- Declarar que a Fase 26 não pode ser promovida isoladamente antes de F-02 fechar na 27; ou mover a guarda no-property para a 26.

- Declarar no gate a presença de Node (ou os skips explicitamente permitidos e seus IDs) e gcc/Z3 para os casos que os usam.

Depois desses ajustes, a sequência pode permanecer 26→27→28→29. Com o plano no HEAD atual, não aprovo a abertura da Fase 26.

## Conclusão

A reprodução foi positiva para todas as classes pedidas; não usei o relatório anterior como substituto de execução. A cobertura F/N é rastreável e o desenho dos critérios é mais forte que texto aspiracional. O bloqueio é a consistência operacional do próprio plano: ainda há numeração ativa contraditória, uma saída de graph/build/proof fora do aceite, mudança pública sem migração e uma janela em que fuzz sem propriedade continua sendo aceito antes da Fase 27.

Resultado final: REPROVADO. Correção mínima: resolver B-01 a B-04 e declarar a política de ambiente da seção 6.
