---
title: AX-ADR-001: Auditoria Pós-v1.0.0 (AI-as-the-Client) e Decisões Arquiteturais do Ciclo v2.0 (Fases 13 a 16)
tier: archive
lang: pt
source: docs/project/00_Governanca_e_Auditoria/AX-ADR-001_Auditoria_Pos-v1.0.0_e_Arquitetura_do_Ciclo_v2.0_AI-First_(AXIOM-0).md
html: documentacao/governanca/ax-adr-001-auditoria-pos-v1-0-0-e-arquitetura-do-ciclo-v2-0-ai-first-axiom-0/index.html
---

# AX-ADR-001: Auditoria Pós-v1.0.0 (AI-as-the-Client) e Decisões Arquiteturais do Ciclo v2.0 (Fases 13 a 16)

Metadados de Auditoria

- ID do Artefato: AX-ADR-001

- Versão: v1.0

- Data: 12/12/2026

- Status: VALIDATED (Baseline Arquitetural Obrigatória do Ciclo v2.0 — Fases 13 a 16)

- Artefatos Predecessores / Dependências: AX-GOV-001, AX-PLAN-001, AX-SPEC-004, AX-V1-001 e AX-V1-001B

- Evidência de Validação: Auditoria estática integral dos 100 arquivos do snapshot de código-fonte v1.0.0 (AX-V1-001B: axiomc/, runtime/axiom_rt.h, native/axiom_native.c, evals/ e suíte 84/84 testes).

- Resumo de Alterações (Changelog): Emissão inicial v1.0 documentando os 7 tetos estruturais identificados após o fechamento da Release v1.0.0 GA (numerados sequencialmente como Gaps 17 a 23) e formalizando as 7 decisões de engenharia (ADR-001.1 a ADR-001.7) projetadas exclusivamente para maximizar a eficiência cognitiva, a verificabilidade formal e a autonomia de agentes de IA nas Fases 13 a 16.

## 1. Síntese Executiva da Auditoria Pós-v1.0.0 (Perspectiva AI-as-the-Client)

Com as Fases 0 a 12 concluídas na v1.0.0 GA, a AXIOM-0 validou sua fundação pós-antropocêntrica (gramática LL(1) plana, 24 opcodes congelados, Forma Normal Canônica, taint epistêmico, Zero-GC Arena, MCP &lt; 5 ms, enxame !AXIOM-MSG com UCAN, Replay determinístico e compilador C11 autônomo de ~50,4 KB).

Contudo, a inspeção direta da implementação real em AX-V1-001B revelou 7 tetos estruturais onde o compilador e o runtime ainda restringem um modelo de IA ao construir sistemas complexos de produção:

| Gap ID | Módulo(s) Auditado(s) na v1.0.0 | Limitação Real Detectada no Código | Decisão ADR & Fase Alvo |
| --- | --- | --- | --- |
| Gap 17 | runtime/axiom_rt.h, axiomc/codegen_c.py, codegen_wasm.py, codegen_x86_64.py | ax_res_t e campos de Record/Union transportam apenas int64_t; MAP só executa scale * x + bias, FILTER apenas x &gt; limiar e FOLD apenas soma; faltam opcodes nativos de manipulação de Str/Bytes. | ADR-001.1 -&gt; Fase 13 (v1.1.0 / AX-DATA) |
| Gap 18 | axiomc/infer_bridge.py, axiomc/telemetry.py, runtime/axiom_rt.h | InferOutput retorna apenas um int escalar e ax_extern_fn_t aceita até 3 int64_t retornando int64_t, impedindo extração neural ou I/O FFI de estruturas Record/Union/Str/Bytes. | ADR-001.2 -&gt; Fase 13 (v1.1.0 / AX-DATA) |
| Gap 19 | axiomc/lexer_parser.py, axiomc/static_analyzer.py | O cabeçalho !AXIOM v0.1 @profile trava o módulo inteiro em um único perfil, impedindo compor @systems + @finance + @stochastic + @async no mesmo grafo. | ADR-001.3 -&gt; Fase 14 (v1.2.0 / AX-SYNTH) |
| Gap 20 | axiomc/smt_verifier.py | A IA precisa adivinhar manualmente constantes de borda (risco de off-by-one), o !AXIOM-DELTA não isola o subgrafo SSA culpado (Fault-Slice) e contraexemplos WITNESS não viram TEST: permanentes automaticamente. | ADR-001.4 -&gt; Fase 14 (v1.2.0 / AX-SYNTH) |
| Gap 21 | runtime/axiom_rt.h, axiomc/telemetry.py, axiomc/wasm_vm.py | Em traps de runtime (GUARD, GATE, ARITH_OVERFLOW, FUEL_EXHAUSTED), o retorno informa apenas o código numérico do erro, sem o snapshot dos registradores SSA na instrução exata da falha. | ADR-001.5 -&gt; Fase 14 (v1.2.0 / AX-SYNTH) |
| Gap 22 | axiomc/mcp_server.py, axiomc/gbnf_gen.py | O MCP exige reenvio do arquivo .ax inteiro a cada edição; a GBNF escopada usa o curinga [^\\n;]+ em expr-tail (permitindo erro de tipo/taint nos operandos) e não poda ramos GUARD contraditórios (UNSAT) durante a geração. | ADR-001.6 -&gt; Fase 15 (v1.3.0 / AX-GRAPH) |
| Gap 23 | axiomc/ir.py, native/axiom_native.c, evals/run_evals.py | L0 encapsula texto L1 em vez de bytecode binário De Bruijn puro; axiom_native.c calcula #h_... sem normalização De Bruijn, não embute solver formal e usa stubs fixos para WGSL/CUDA; evals/ usa pares estáticos sem rodar LLMs vivos. | ADR-001.7 -&gt; Fase 16 (v2.0.0 GA / AX-V2) |

## 2. Registros Formais de Decisão Arquitetural (ADR-001.1 a ADR-001.7)

## ADR-001.1: ABI Algébrica Polimórfica na Arena, Strings/Bytes de Primeira Classe e Coleções de Ordem Superior (Gap 17 — Fase 13)

- Contexto e Gargalo: Na v1.0.0, ax_res_t carrega um único int64_t val, campos de Record são compilados como int64_t, e os opcodes MAP, PAR_MAP, FILTER e FOLD aceitam apenas parâmetros afins fixos (scale, bias, threshold). Isso força um agente de IA a achatar dados estruturados em inteiros mágicos e impede pipelines reais de transformação de texto, pacotes binários e listas de registros.

- Decisão Adotada: Expandir a representação de valores (ax_val_t / handles tipados de 64 bits indexados na Arena Zero-GC) para suportar retorno e aninhamento de Record, Union, List, Map, Str e Bytes nos backends C11, Wasm 1.0 e x86-64; introduzir opcodes determinísticos totais de texto/bytes (LEN, SLICE, CONCAT, FIND, PARSE_INT, BYTES_VIEW) no perfil @core/@systems; e permitir que MAP, PAR_MAP, FILTER e FOLD recebam referências diretas a cápsulas @node puras (CAPS: []), como %2 = PAR_MAP [%1, #score_item].

- Impacto Mensurável (IA & Hardware): Elimina ~60% dos tokens de serialização/empacotamento manual em tarefas de dados compostos, mantém 0 pausas de GC (desalocação O(1) por escopo de Arena + reuso in-place FBIP) e permite provar pipelines de ordem superior via contratos Assume-Guarantee do @node mapeado.

- Alternativas Descartadas: Closures ou lambdas anônimas inline com captura léxica implícita — descartadas porque introduzem aninhamento sintático, quebram a gramática plana LL(1) e criam estados ocultos difíceis de provar modularmente no SMT.

## ADR-001.2: Cognição Tipada (@infer Estruturado com GBNF Derivada de Tipo) e FFI Estruturada (Gap 18 — Fase 13)

- Contexto e Gargalo: Modelos neurais invocados via @infer e bibliotecas C/WASI invocadas via @extern na v1.0.0 só conseguem devolver um Int64. Em fluxos reais de agentes (extração de entidades de documentos, leitura de linhas SQL, parsing de respostas HTTP), a fronteira externa produz estruturas multi-campo.

- Decisão Adotada: Permitir OUT: #TipoAlgebrico=C&gt; em @infer e inputs/outputs Record/Union/Str/Bytes em @extern. O compilador derivará automaticamente uma gramática GBNF estrita isomórfica ao layout de #TipoAlgebrico para decodificação restrita zero-copy no motor neural, calculando a confiança epistêmica conservadora pelo mínimo exp(logprob) entre todos os campos gerados antes da barreira GATE.

- Impacto Mensurável (IA & Hardware): Elimina 100% de parsers JSON frágeis e exceções de desserialização entre LLM/FFI e código nativo, preservando rastreamento estático de taint campo a campo até a promoção por GATE.

- Alternativas Descartadas: Retornar strings JSON brutas de @infer/@extern para parsing manual dentro do BODY: — descartado por desperdiçar tokens, alocar strings intermediárias desnecessárias e reintroduzir falhas de parsing em runtime.

## ADR-001.3: Composição Multi-Teoria por Cápsula no Mesmo Grafo (Gap 19 — Fase 14)

- Contexto e Gargalo: O cabeçalho único !AXIOM v0.1 @profile obriga todo um arquivo .ax a viver sob uma única teoria, bloqueando estaticamente a coexistência de parsing binário (@systems), aritmética financeira exata (@finance), inferência governada (@stochastic) e persistência concorrente (@async) no mesmo módulo.

- Decisão Adotada: Introduzir o perfil composto @multitheory no módulo e permitir anotação explícita (ou inferência estática determinística) de domínio por cápsula (DOMAIN: @systems | @tensor | @finance | @stochastic | @async | @core), despachando o solver especializado correspondente (QF_BV, Intervalos IEEE-754, QF_LIA-Decimal, Assume-Guarantee) para cada @node e verificando conversões explícitas totais nas fronteiras entre cápsulas.

- Impacto Mensurável (IA & Hardware): Permite arquitetar microsserviços completos fim a fim em um único DAG verificado sem gambiarras de IPC externo, mantendo decidibilidade rápida (&lt; 50 ms por cápsula) porque cada solver opera apenas sobre o subdomínio puro do seu @node.

- Alternativas Descartadas: Fundir todas as teorias (QF_BV + QF_NRA + QF_LIA + arrays) em uma única fórmula SMT monolítica global — descartado porque destrói a decidibilidade e explode o tempo de prova exponencialmente.

## ADR-001.4: Síntese Simbólica CEGIS de Constantes (?const), Fault-Slice Causal e Auto-Pinning de Regressão (Gap 20 — Fase 14)

- Contexto e Gargalo: Modelos autoregressivos acertam a topologia algorítmica com facilidade, mas erram constantes limítrofes (off-by-one, escalas e pisos). Além disso, em nós longos, receber apenas o WITNESS de entrada sem saber qual instrução SSA violou a prova força a IA a reescrever o nó inteiro, e a ausência de memória automática de contraexemplos permite regressões cíclicas.

- Decisão Adotada:

- Adicionar metavariáveis simbólicas de constante (?const / ?c_nome) no BODY:, resolvidas automaticamente por Counterexample-Guided Inductive Synthesis (CEGIS) via Z3/HiGHS contra SPEC: + TEST: e gravadas como literais concretos na forma canônica L0.

- Enriquecer o protocolo !AXIOM-DELTA v0.2 com FAULT_SLICE: (subconjunto mínimo de instruções SSA no Unsat Core causal da violação).

- Implementar Auto-Regression Pinning: todo WITNESS gerado por falha de prova ou trap é convertido automaticamente em cláusula TEST: sugerida/fixada no contrato da cápsula.

- Impacto Mensurável (IA & Hardware): Transfere a aritmética exata de constantes da rede neural para o solver matemático (reduzindo ciclos de tentativa e erro de múltiplos turnos para síntese pass@1), encolhe o contexto de reparo e garante convergência monotônica sem regressão.

- Alternativas Descartadas: Busca estocástica por sampling repetido de LLM (best-of-N) para acertar constantes — descartada por custo proibitivo de tokens e ausência de garantia matemática sobre bordas não amostradas.

## ADR-001.5: Snapshot Causal Zero-Overhead em Falhas de Runtime (!AXIOM-TRAP-TRACE) (Gap 21 — Fase 14)

- Contexto e Gargalo: Linguagens humanas dependem de printf, logs textuais ou debuggers interativos (gdb). Para uma IA cliente, logs em caminho feliz poluem a janela de contexto, enquanto um simples ERR(code=1006) sem estado local deixa o agente cego sobre qual divisor zerou.

- Decisão Adotada: Instrumentar os geradores C11, Wasm 1.0 e x86-64 apenas nos blocos frios de saída de erro (AX_UNLIKELY) para preencher uma estrutura compacta ax_trap_trace_t contendo o hash da cápsula, o registrador SSA exato que disparou a armadilha (AT_REG: %4 = DIV [%2, %3]) e os valores concretos dos operandos envolvidos, emitindo o bloco !AXIOM-TRAP-TRACE v0.1.

- Impacto Mensurável (IA & Hardware): Zero instruções extras no caminho quente OK (0% de perda de throughput) e localização determinística instantânea em 100% das falhas de runtime sem uma única linha de printf.

- Alternativas Descartadas: Gravação contínua de todos os registradores SSA em todas as instruções — descartada por degradar a performance nativa e desperdiçar banda de memória em execuções bem-sucedidas.

## ADR-001.6: Workspace em Grafo Transacional Vivo no MCP, GBNF Tipada por Operando e Poda Precoce UNSAT (Gap 22 — Fase 15)

- Contexto e Gargalo: Editar arquivos .ax inteiros via texto obriga o agente a reemitir centenas de tokens inalterados. Paralelamente, o curinga [^\n;]+ em gbnf_gen.py ainda permite que SLMs emitam registradores de tipo errado ou tainted nos argumentos de um opcode, e ramos mortos (GUARD impossível dado PRE:) só são descobertos após gerar o nó inteiro.

- Decisão Adotada:

- Adicionar sessões de grafo vivo endereçado por hash no axiom mcp (axiom_graph_upsert, axiom_graph_patch, axiom_graph_impact, axiom_graph_commit) com re-verificação incremental restrita ao cone reverso de dependentes no DAG.

- Substituir expr-tail genérico em gbnf_gen.py por produções GBNF estritamente particionadas por tipo estático (reg-int64, reg-float64, reg-decimal, reg-record-X, reg-verified), ocultando fisicamente registradores de chamadas com efeito antes do GATE.

- Expor axiom_step_check para validar a satisfatibilidade incremental do caminho parcial logo após cada GUARD, abortando ramos UNSAT imediatamente.

- Impacto Mensurável (IA & Hardware): Reduz o custo de edição/refatoração em repositórios grandes de O(tamanho_do_arquivo) para O(tamanho_da_capsula) (~60 tokens) com feedback &lt; 5 ms, e reduz a zero erros de tipo, aridade e taint durante Constrained Decoding.

- Alternativas Descartadas: Diffs textuais baseados em número de linha (estilo unified diff / sed) — descartados porque números de linha são artefatos humanos frágeis que causam corrupção frequente em edições concorrentes por enxames de agentes.

## ADR-001.7: Bytecode Binário Canônico L0 (AX0\x02), Paridade Total no axiom-native e Evals com LLMs Vivos (Gap 23 — Fase 16)

- Contexto e Gargalo: Na v1.0.0, encode_l0_binary serializa o texto L1 após um cabeçalho SHA-256 de 40 bytes, e native/axiom_native.c calcula hashes #h_... sem normalização De Bruijn, além de não possuir verificador aritmético simbólico e emitir kernels WGSL/CUDA simplificados. Por fim, evals/run_evals.py avalia pares fixos (sloppy_ax vs repaired_ax) sem medir geração real por LLMs vivos.

- Decisão Adotada:

- Especificar e implementar o formato binário L0 v2 (AX0\x02): grafo binário puro em tabelas de tipos, capacidades, contratos e instruções De Bruijn sem texto L1 embarcado, garantindo identidade bit-a-bit de #h_... entre axiomc (Python) e axiom-native (C11).

- Incorporar no axiom-native um motor C11 puro sem dependências de verificação linear/bitvector, codegen real completo para WGSL, CUDA e AArch64 (ARM64 Linux/macOS) além de x86-64 e Wasm 1.0.

- Construir evals/run_live_llm_evals.py conectando modelos reais (via llama.cpp, Ollama e endpoints compatíveis + MCP) sobre um benchmark de 25+ tarefas multi-domínio comparando AXIOM-0 (com Primer + Scoped GBNF + !AXIOM-DELTA) vs Python 3 e Rust.

- Impacto Mensurável (IA & Hardware): Fecha 100% da divergência semântica entre a toolchain de referência e o binário autônomo (&lt; 150 KB, startup &lt; 5 ms), habilita execução nativa direta em servidores ARM64/GPUs e comprova cientificamente pass@1, pass@2 e economia real de tokens em modelos vivos para a Release v2.0.0 GA.

- Alternativas Descartadas: Embutir libz3.so (~35 MB em C++) dentro do axiom-native — descartado porque violaria drasticamente o orçamento de binário ultracompacto zero-toolchain (&lt; 150 KB C11 puro) e o startup sub-5ms.
