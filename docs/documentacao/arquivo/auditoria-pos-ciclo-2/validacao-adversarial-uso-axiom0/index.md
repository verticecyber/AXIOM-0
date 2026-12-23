---
title: Validação adversarial da AXIOM-0 como linguagem para agentes
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/VALIDACAO_ADVERSARIAL_USO_AXIOM0.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/validacao-adversarial-uso-axiom0/index.html
---

# Validação adversarial da AXIOM-0 como linguagem para agentes

Data: 14/12/2026 Baseline: branch main, commit 838227359f334b0ef07cbd786ad6640cf02e211e Commit: Post-cycle audit corrections: SMT PROVED requires POST and feasible exit, C11 empty-clause rejection, cache symlink-safe writes

## Resumo executivo

A AXIOM-0 já tem uma base valiosa para agentes: contratos explícitos, capacidades delimitadas, perfis de tipos por domínio, execução verificável, testemunhas concretas e ferramentas para checar mudanças incrementais. Em quatro cápsulas distintas, o fluxo de escrever, verificar e executar funcionou.

O maior problema encontrado é a fidelidade do feedback. O MCP informa PROVED para cápsulas cujo resultado real é apenas RUNTIME_CHECKED_ONLY ou FUZZ_BOUNDED_5K_OK. Além disso, o tier de fuzz pode declarar sucesso após milhares de amostras sem qualquer propriedade de saída para verificar. Um agente pode tomar uma amostragem ou checagem limitada por prova formal.

Recomendação: manter o uso experimental, mas corrigir os resultados do MCP e impedir fuzz sem propriedade antes de tratar “passou” como garantia automatizável.

| Prioridade | Achado | Risco |
| --- | --- | --- |
| P1 | MCP nivela tiers distintos como PROVED | O agente acredita que houve prova SMT quando houve fuzz ou apenas checagem runtime. |
| P1 | FUZZ_BOUNDED aceita cápsula sem POST/INV/regra de saída | O tier passa sem verificar propriedade semântica. |
| P1 | MCP converte UNKNOWN_TIMEOUT em REJECTED | “Não foi possível provar” vira “foi refutado”. |
| P2 | README manda executar script sem permissão | Primeiro contato falha em checkout limpo. |
| P2 | Recibos imprimem valores tipados crus | Float64 e Decimal não ficam legíveis sem decodificação. |
| P2 | Diagnósticos LSP perdem posições e ações corretivas | O agente precisa interpretar mais contexto e editar no escuro. |
| P3 | Exemplos ainda ensinam registradores SSA numéricos | Exemplos contradizem a direção de nomes semânticos. |

## 1. Escopo e método

A pergunta orientadora foi: como um modelo usaria a linguagem para escrever, verificar, entender falhas e corrigir o próprio trabalho?

Examinei parser e contratos, tiers de verificação, CLI, método de checagem MCP, LSP, recibos de execução, quickstart, exemplos e testes. As amostras temporárias ficaram em work/axiom-ux-audit/; nenhum código do projeto foi alterado por esta avaliação.

### Cápsulas variadas

| Perfil | Exercício | Resultado |
| --- | --- | --- |
| @core | SSA com nomes semânticos, cálculo de taxa e contrato | check provou; run produziu 7500 para entrada 10000. |
| @systems | UInt8, shift e máscara de bits | check provou; run produziu 2 para [170, 1]. |
| @finance | Decimal&lt;2&gt;, soma de um centavo | check provou; run retornou 1235 como inteiro escalado, correspondente a 12,35. |
| @tensor | Float64 e valor absoluto | check provou; run retornou 4616752568008179712, representação crua dos bits de 4,5. |

### Contraprovas realizadas

- POST falso, para observar witness e diagnóstico.

- POST ausente nos tiers SMT, runtime e fuzz.

- Erro de sintaxe, conferindo linha/coluna na CLI e no LSP.

- step-check com edição válida e inválida; graph-impact após mudança de contrato.

- Resultados reais de runtime/fuzz no método MCP e um teste sintético do adaptador para UNKNOWN_TIMEOUT.

- Comando do quickstart comparado com o modo do arquivo axiom no Git.

## 2. O que funciona bem

### Contratos e fronteiras explícitas

PRE, POST, invariantes, tipos, capacidades e orçamento tornam a intenção visível ao verificador. Na amostra de POST falso, a verificação rejeitou o programa e forneceu witness concreto (value: 0), FAULT_SLICE e sugestões de PINNED_TEST e REPAIR_HOLE.

### Correções recentes protegidas

No commit avaliado, SMT_PROVED exige POST e saída viável; POST ausente foi rejeitado como MISSING_POST_SMT_PROVED. A suíte de regressão dedicada passou, exceto por um teste JS ignorado por ausência do Node. O commit também incorpora rejeição de cláusula C11 vazia e escrita de cache protegida contra symlink.

### Ciclo de reparo incremental

step-check retornou STEP_OK para uma edição válida e PRUNE_SYNTAX, com linha/coluna, para opcode desconhecido. graph-impact sinalizou alteração de contrato e os nós que devem ser reverificados. O agente pode propor uma mudança pequena e obter feedback antes de revalidar o grafo inteiro.

### CLI preserva parte da distinção de garantia

check --json distingue RUNTIME_CHECKED_ONLY de PROVED. A perda de distinção descrita no F-01 acontece no adaptador MCP.

### Fronteiras do MCP

O servidor rejeita argumentos de autoridade fornecidos pelo chamador e vincula memoização à fonte e à política/chaves de confiança. São controles adequados para uma ferramenta chamada por agentes.

## 3. Achados

### F-01 — MCP declara PROVED para resultados que não são prova SMT

Severidade: P1 — alta Confiança: alta; reproduzido com cápsulas reais.

Em axiomc/smt_verifier.py:29, o conjunto de resultados aceitos inclui PROVED, FUZZ_BOUNDED_5K_OK e RUNTIME_CHECKED_ONLY. Em axiomc/mcp_server.py:212–240, todos são aceitos, o status individual é omitido dos registros por cápsula e a resposta agregada recebe status PROVED.

Reproduzi com cápsulas que a CLI identifica como runtime-only e fuzz-bounded. O MCP retornou PROVED em ambas; o tier apareceu, mas sem o status real.

Impacto: o campo principal declara garantia maior que a executada. Ter o tier em outro campo não corrige o contrato do resultado.

Correção: preservar status por cápsula e criar agregado explícito para resultados mistos. Informar assurance_kind (formal, bounded_sampling, runtime_check) e properties_checked. PROVED deve significar exclusivamente prova SMT concluída.

### F-02 — FUZZ_BOUNDED passa sem propriedade de saída

Severidade: P1 — alta Confiança: alta; reproduzido com cápsula real.

Em axiomc/smt_verifier.py:1178–1204, post_clauses agrega POST, invariantes e regras do tipo de saída, mas não exige que a lista tenha elementos. O tier conta PRE válidas, executa o corpo e retorna FUZZ_BOUNDED_5K_OK quando há amostras suficientes, mesmo que não tenha avaliado propriedade alguma.

A contraprova usou PRE amplo e corpo identidade, sem POST, INV ou regra de tipo. axiom check --json retornou FUZZ_BOUNDED_5K_OK após 2552 amostras válidas. O MCP elevou o mesmo resultado a PROVED (F-01).

Impacto: “não encontrei violação” não significa nada se não existe uma propriedade que pudesse ser falsificada.

Correção: exigir POST/INV/regra do tipo de saída, ou retornar NO_OUTPUT_PROPERTY e não classificar como sucesso de verificação. Informar quantas propriedades foram efetivamente checadas.

### F-03 — UNKNOWN_TIMEOUT vira REJECTED no MCP

Severidade: P1 — alta Confiança: alta quanto ao mapeamento; sondagem de timeout sintética.

Em axiomc/mcp_server.py:212–216, qualquer status não aceito cai no retorno genérico REJECTED/SMT_SPEC_CHECK. Substituí o resultado do verificador por UNKNOWN_TIMEOUT para isolar o adaptador; o MCP reportou REJECTED. Foi um teste sintético de contrato do adaptador, não uma execução real que tenha provocado timeout do solver.

Impacto: uma refutação e uma prova inconclusiva pedem ações diferentes. No timeout, talvez se simplifique a obrigação ou se tente novamente; diante de witness, corrige-se o programa ou a especificação.

Correção: preservar a classe do veredicto entre verificador, MCP, CLI e LSP. Não inferir REJECTED apenas porque o status não pertence ao conjunto de sucesso.

### F-04 — README manda executar arquivo sem permissão de execução

Severidade: P2 — média Confiança: alta; modo confirmado no Git e no WSL.

README.md:121–128 manda executar ./axiom check e ./axiom run. O arquivo está registrado no Git como modo 100644 e no WSL possui -rw-r--r--. Em checkout comum, ./axiom falha com Permission denied.

Correção: marcar o script executável no Git, ou atualizar o quickstart para usar o comando instalado (ou python3 axiom). Verificar o primeiro comando documentado em checkout limpo.

### F-05 — Recibo não decodifica o resultado conforme o tipo

Severidade: P2 — média Confiança: alta; observado nas amostras.

axiomc/telemetry.py:89–90 imprime res.val cru. Float64 apareceu como 4616752568008179712 em vez de 4,5; Decimal&lt;2&gt; apareceu como 1235 em vez de 12,35. O valor interno pode ser apropriado para o runtime, mas o recibo não expõe escala nem interpretação.

Na amostra core, o recibo mostrou steps=0/4 depois de duas operações SSA. O contador parece refletir fuel/loops, mas “steps” sugere número de instruções executadas. Também é necessário explicar qual intervalo LATENCY mede.

Correção: formatar pelo tipo declarado e manter o valor cru em campo separado. Exibir escala para Decimal e valor numérico mais bits para Float64. Rotular steps segundo a métrica real e documentar o escopo de LATENCY.

### F-06 — Parte dos diagnósticos LSP aponta para o começo do arquivo

Severidade: P2 — média Confiança: alta; confirmado no código e em sondagens LSP.

Erro de sintaxe chega com linha/coluna corretas. Erros estáticos usam a faixa da linha 1 (axiomc/lsp_server.py:27); erros SMT usam a linha do nó, coluna 0 e fim fixo (:33), sem apontar a cláusula responsável. O servidor anuncia sincronização, hover e code actions (:73); a única ação insere scaffold REPAIR_HOLE (:59–67). Não há completion nem correções específicas para as demais classes de erro.

Correção: associar cada diagnóstico a span de origem, código estável, witness estruturado e sugestão localizada. Priorizar contrato, nomes e opcodes.

### F-07 — Exemplo assíncrono não ensina o estilo SSA semântico

Severidade: P3 — baixa Confiança: alta; exemplo conferido.

examples/async_streams_persist/stream_pipeline.ax usa %0 até %14, embora a linguagem suporte nomes semânticos e a documentação AI-first trate legibilidade e reparo como objetivos.

Impacto: exemplos são facilmente copiados. Um fluxo longo de async, canais, persistência e gate é exatamente onde nomes de intenção reduzem erros de edição.

Correção: atualizar exemplos de domínio para nomes como %received_a, %worker_a_result e %total. Se registradores numéricos forem úteis para explicar a VM, distingui-los como forma interna, não como estilo recomendado.

### F-08 — Versões e caminho de aprendizagem precisam de um mapa simples

Severidade: P3 — baixa Confiança: média.

A superfície declara !AXIOM v0.1, a especificação principal está em v0.9 e a distribuição é 0.9.0-alpha. Pode haver boas razões para versões distintas de sintaxe, semântica e pacote, mas essa relação precisa ser explicada no início. O primer concentra perfis e opcodes; a pessoa precisa inferir qual documento é referência e qual é tutorial.

Correção: primeira página com três passos (escrever cápsula, pedir checagem, interpretar resultado), mapa de documentação e explicação curta das versões. Mostrar receitas por tarefa antes da lista completa de opcodes.

### F-09 — Edição semântica ainda precisa remontar texto

Severidade: oportunidade de produto após P1 Confiança: alta quanto ao estado observado.

step-check e graph-impact ajudam a testar uma edição e descobrir impacto, mas não encontrei API de patch estruturado sobre AST nem diff semântico com estado antes/depois e shadow run. Isso reduziria substituições textuais frágeis e releitura de arquivos.

Já previsto: docs/project/auditoria-adversarial/OLHAR_DE_USUARIO_IA_AXIOM0.md propõe pacote de contexto, orçamento de tokens, diff semântico e shadow run. O próximo passo é vincular esses itens a métricas e execução, evitando abrir iniciativas duplicadas.

## 4. Casos que exigem uma decisão de produto

- Runtime sem POST: foi aceito como RUNTIME_CHECKED_ONLY. Isso pode ser válido para o tier, desde que fique explícito no recibo e no MCP que nada foi provado.

- Fuzz é amostragem, não prova: seed determinística e entradas de fronteira são úteis para falsificação barata. O defeito F-02 é aceitar o tier sem propriedade alguma, não usar amostragem em si.

- Witness: POST falso gerou witness concreto e recorte útil; a correção é preservar esse nível de detalhe nos adaptadores, em vez de reduzir falhas a etapa genérica.

## 5. Melhorias recomendadas

### Agora — preservar confiança

- Preservar status e tier por cápsula no MCP.

- Definir status agregado explícito para tiers mistos; não chamar runtime/fuzz de PROVED.

- Preservar UNKNOWN_TIMEOUT como inconclusivo, distinto de REJECTED.

- Recusar FUZZ_BOUNDED sem propriedade e informar properties_checked.

- Adicionar regressões no verificador e adaptador MCP para estas combinações.

### Próxima rodada — reduzir custo de uso

- Corrigir ./axiom no README e conferir quickstart em checkout limpo.

- Exibir resultados Decimal/Float64 com interpretação e representação crua.

- Melhorar spans, códigos e ações corretivas do LSP.

- Atualizar exemplos de domínio com SSA semântico.

- Documentar a garantia de cada tier e o significado de POST ausente.

### Rumo de linguagem para agentes

- Empacotar contexto por tarefa: gramática aplicável, perfis, contratos relevantes, orçamento de tokens e estado de sessão.

- Unir patch estruturado, diff semântico, shadow run e resultado de impacto.

- Medir custo total do loop: briefing, geração, reparo, verificações e deltas.

- Definir negociação de mudanças entre agentes por efeitos, contratos, garantias e evidências, incluindo abstenção quando faltar informação.

## 6. Verificações executadas

| Verificação | Resultado |
| --- | --- |
| tests/adversarial/test_postcycle_audit_regression_suite.py | 16 casos: 15 passaram; 1 ignorado por Node indisponível. |
| make -C /home/juan/work/AXIOM-0 test | 180 testes; OK (skipped=1), 156,022 s. |
| git diff --check | Sem erro. |
| Cápsulas @core, @systems, @finance, @tensor | check e run concluíram; recibos tipados crus identificados como problema de UX. |
| POST falso e POST ausente em SMT | Rejeição; witness concreto no POST falso; MISSING_POST_SMT_PROVED para ausência. |
| Runtime e fuzz sem POST | CLI distingue runtime-only; fuzz aceita sem propriedade, contraprova F-02. |
| MCP runtime/fuzz e adaptador timeout | Status colapsados; timeout foi sondagem sintética, sem timeout real do solver. |
| Quickstart | Modo 100644 contradiz ./axiom; reprodução falha com permissão negada. |
| LSP e step-check | Sintaxe localizada; erros estáticos/SMT têm posição grosseira; ciclo incremental é útil. |

A suíte completa emitiu um ResourceWarning de socket TLS não fechado no teste mTLS; o teste passou. Corrigir o fechamento evita ruído e possível flakiness.

## 7. Limites

- Avaliação adversarial da linguagem como ferramenta para agentes e de suas superfícies de feedback; não é auditoria de segurança de todos os módulos, backends, 58 operações ou nove perfis.

- O timeout foi testado sinteticamente no adaptador MCP; não houve timeout real do solver.

- O teste JavaScript foi ignorado por falta de Node. A inspeção visual no Chrome não pôde ser concluída porque a sessão não forneceu estado de acessibilidade.

- Não executei mutação de 100% sobre código e suítes; este parecer não substitui gate de lançamento nem declara cobertura de mutação completa.

## Conclusão

A AXIOM-0 já oferece mecanismos que agentes conseguem usar produtivamente: contratos, limites, witnesses, cenários por domínio e checagem incremental. Os cenários de cálculo funcionaram e as correções recentes estão protegidas por testes.

O risco imediato é a semântica do feedback: o MCP diz PROVED para resultado amostrado ou runtime-only, e fuzz pode aceitar sem propriedade. Resolver isso vem antes de expandir sintaxe ou backends. Depois, os maiores ganhos para o usuário serão recibos legíveis por tipo, diagnósticos localizados, quickstart executável e exemplos que ensinem diretamente o estilo recomendado.
