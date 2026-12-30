---
title: AX-PLAN-001: Plano Mestre End-to-End — Da Fundação ao Deploy Open-Source no GitHub (AXIOM-0)
tier: archive
lang: pt
source: docs/project/01_Planejamento_e_Roadmap/AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md
html: documentacao/projeto/ax-plan-001-plano-mestre-end-to-end-roadmap-ate-deploy-open-source-github/index.html
---

# AX-PLAN-001: Plano Mestre End-to-End — Da Fundação ao Deploy Open-Source no GitHub (AXIOM-0)

Metadados de Auditoria

- ID do Documento: AX-PLAN-001

- Versão: 5.3

- Data de Emissão: 13/12/2026

- Filosofia de Engenharia: FUBU (From Us, By Us — projetada por e para agentes de IA, com núcleo congelado @core + perfis multi-teoria composicionais + síntese neuro-simbólica + múltiplos backends sobre a mesma IR L0).

- Status: APROVADO PARA EXECUÇÃO FASEADA (v5.3 + adendo pós-ciclo 2026-12-14 — FASES 17–25 CLOSED_VERIFIED; CORRETIVAS 26–29 PLANNED (§9/§10, a 26 abre só após aprovação do dono da emenda); CICLO v0.10 (30–32) CONGELADO ATÉ AS CORRETIVAS 26–29 FECHAREM)

- Padrão de Governança: AX-GOV-001

- Artefatos Predecessores Validados: AX-SPEC-001, AX-SPEC-002, AX-SPEC-003, AX-PROTO-001, AX-SPEC-004, AXIOM_PRIMER.txt, AX-COMP-001 (Relatório Fase 2), AX-COMP-001A (Pacote axiomc v0.2), AX-RT-001 (Relatório Fase 3), AX-RT-001A (Pacote Runtime & Codegen v0.3), AX-SWARM-001 (Fase 4), AX-SEC-001 (Auditoria Red-Team Fase 5.5), AX-PKG-001 (Monorepo Release Candidate v0.5.5), AX-CORE-001 (Relatório Fase 6 v0.6.0), AX-CORE-001A (Monorepo v0.6.0), AX-DX-001 (Relatório Fase 7 v0.7.0), AX-DX-001A (Monorepo v0.1.0-alpha / v0.7.0), AX-EVAL-001 (Relatório Anti-Slop Evals v0.7.0), AX-FFI-001 (Relatório Fase 8 v0.8.0), AX-FFI-001A (Monorepo v0.8.0), AX-FFI-001B (Snapshot Texto Puro v0.8.0), AX-NUM-001 (Relatório Fase 9 v0.9.0), AX-NUM-001A (Monorepo v0.9.0), AX-NUM-001B (Snapshot Texto Puro v0.9.0), AX-ASYNC-001 (Relatório Fase 10 v0.10.0), AX-ASYNC-001A (Monorepo v0.10.0), AX-ASYNC-001B (Snapshot Texto Puro v0.10.0), AX-NET-001 (Relatório Fase 11 v0.11.0), AX-NET-001A (Monorepo v0.11.0), AX-NET-001B (Snapshot Texto Puro v0.11.0), AX-V1-001 (Relatório Fase 12 & v1.0.0 GA), AX-V1-001A (Monorepo v1.0.0 GA), AX-V1-001B (Snapshot Texto Puro v1.0.0 GA), AX-ADR-001 (Auditoria Pós-v1.0.0 & Decisões Ciclo v2.0 AI-First), AX-DATA-001 (Relatório Fase 13 v1.1.0), AX-DATA-001A (Monorepo v1.1.0), AX-DATA-001B (Snapshot Texto Puro v1.1.0), AX-SYNTH-001 (Relatório Fase 14 v1.2.0), AX-SYNTH-001A (Monorepo v1.2.0), AX-SYNTH-001B (Snapshot Texto Puro v1.2.0), AX-GRAPH-001 (Relatório Fase 15 v1.3.0), AX-GRAPH-001A (Monorepo v1.3.0), AX-GRAPH-001B (Snapshot Texto Puro v1.3.0), AX-MAN-001 (Manifesto AI-First FUBU PT), AX-MAN-001-EN (Manifesto AI-First FUBU EN), AX-V2-001 (Relatório Fase 16 & Release v2.0.0 GA), AX-EVAL-002 (Relatório Benchmark Multi-Domínio 25 Tarefas v2.0.0), AX-V2-001A (Monorepo v2.0.0 GA), AX-V2-001B (Snapshot Texto Puro v2.0.0 GA), AX-PHASE17-001, AX-ADR-002 (Ergonomia Cognitiva AI-First & Camada FUBU v0.10 — Revisão Muse), AX-PHASE18-001 e AX-PHASE19-001

- Resumo de Alterações (Changelog v4.0): Incorporação da auditoria pós-v1.0.0 sobre o código-fonte real (AX-ADR-001, mapeando os Gaps 17 a 23 sob a ótica AI-as-the-Client) e expansão oficial do Roadmap End-to-End com as Fases 13, 14, 15 e 16 rumo à Release v2.0.0 GA.

- Resumo de Alterações (Changelog v4.1): Conclusão empírica da Fase 13 (v1.1.0 — AX-DATA), fechando os Gaps 17 e 18 com ABI Algébrica Polimórfica Zero-GC na Arena, 6 novos opcodes totais de texto/bytes (LEN, SLICE, CONCAT, FIND, PARSE_INT, BYTES_VIEW), coleções de ordem superior com #node puro, @infer estruturado com GBNF automática e 92/92 testes automatizados aprovados (0 warnings, 0 erros/leaks em ASan/UBSan). Atualização do status da Fase 13 para Concluída e avanço do marco imediato para a Fase 14 (v1.2.0 AX-SYNTH).

- Resumo de Alterações (Changelog v4.2): Conclusão empírica da Fase 14 (v1.2.0 — AX-SYNTH), fechando os Gaps 19, 20 e 21 com composição multi-teoria por cápsula (@multitheory + DOMAIN: + BV_TO_INT/INT_TO_DEC/DEC_TO_FLOAT), síntese simbólica CEGIS de constantes (?c_ via axiom synth / MCP axiom_synth), !AXIOM-DELTA v0.2 com FAULT_SLICE: causal e PINNED_TEST: automático, diagnóstico zero-overhead !AXIOM-TRAP-TRACE v0.1 (paridade C11 === Wasm 1.0) e 100/100 testes automatizados aprovados em 97,44s (0 warnings, 0 vazamentos ASan/UBSan). Atualização do status da Fase 14 para Concluída e avanço do marco imediato para a Fase 15 (v1.3.0 AX-GRAPH).

- Resumo de Alterações (Changelog v4.3): Conclusão empírica da Fase 15 (v1.3.0 — AX-GRAPH), fechando o Gap 22 com workspace de grafo semântico transacional vivo no axiom mcp (21 ferramentas MCP incl. axiom_graph_open/upsert/impact/commit e axiom_step_check), GBNF escopada estritamente tipada até o operando e sensível a taint epistêmico (zero curinga [^\n;]+), poda precoce UNSAT/orçamento/DIV0 (!AXIOM-STEP-PRUNE v0.1) e 108/108 testes automatizados aprovados em 128,07s (0 warnings, 0 vazamentos ASan/UBSan). Atualização do status da Fase 15 para Concluída e avanço do marco final para a Fase 16 (v2.0.0 GA AX-V2).

- Resumo de Alterações (Changelog v4.4): Conclusão empírica da Fase 16 (v2.0.0 GA — AX-V2) e encerramento integral das 16/16 fases e dos Gaps 1 a 23, entregando grafo binário puro L0 v2 (AX0\x02 com -40,7% de bytes em 55 cápsulas e zero texto L1), paridade total no compilador autônomo C11 axiom-native 2.0.0 (78,48 KB stripped &lt; 150 KB, startup 1,784 ms &lt; 5 ms, hash Merkle #h_... bit-a-bit idêntico ao Python, verificador formal intervalar/div0 C11 puro e kernels WGSL/CUDA reais sem stubs), backend direto zero-toolchain AArch64 (ARM64 ELF64 EM_AARCH64=183 + 22ª ferramenta MCP axiom_build_aarch64), benchmark multi-domínio de 25 tarefas AX-EVAL-002 (100% captura, 100% pass@2, -70,1% tokens L2 vs Python e -76,5% vs Rust), catalogação dos manifestos AX-MAN-001 / AX-MAN-001-EN e 116/116 testes automatizados aprovados em 142,46s (0 warnings -Werror, 0 erros/leaks ASan/UBSan/LSan).

- Resumo de Alterações (Changelog v5.0): Incorporação integral da Auditoria Adversarial Red-Team Conjunta (Muse/Meta: P0-01..P0-30, P1-01..P1-29, P2-01..P2-14 + Sandbox Red-Team: RCE confirmado via sympify.builtins [elevando P2-01 a P0], %0 = ADD [n,1 sem ']' aceito, UBSan signed-overflow em axiom_native.c:1058-1059, ASan stack-overflow em auto-recursão profunda, -Werror=format-truncation sob -O1 e restauração canônica de indentação). Revogação imediata do rótulo prematuro "v2.0.0 GA" (reclassificado para baseline interna em quarentena) e abertura oficial do Ciclo de Remediação Estrutural e Honestidade Científica (Fases 17 a 25) cobrindo 100% dos gaps antes de qualquer publicação em GitHub, PyPI, Hacker News ou arXiv.

- Resumo de Alterações (Changelog v5.1): Incorporação integral das 14 travas metodológicas de governança e engenharia pós-auditoria: (1) especificação semântica normativa antecipada para a Fase 17 como oráculo versionado; (2) decisões definitivas de linguagem congeladas na Fase 18 (registradores SSA nomeados adotados e formato L2 extinto definitivamente); (3) novo formato binário L0 v3 (AX0\x03 / #h3_&lt;32hex&gt;) com rejeição explícita fail-closed de AX0\x01/AX0\x02 e vetores dourados; (4) fluxo Git real com tag por fase e 1 artefato revisável (.zip + diff + relatório) por fase; (5) aceite não auto-certificável (banimento de "116/116", matriz adversarial P0 congelada ID -&gt; teste e gate READY_FOR_REAUDIT exigindo re-auditoria externa); (6) arquivamento do pacote de evidências AX-SEC-002A v1.1 no Drive; (7) verificador Fase 19 sem "ou" (Z3 QF_BV BitVec(64)/BitVec(128) único, timeout 2s/5s -&gt; UNKNOWN_TIMEOUT fail-closed, DECREASES obrigatório e Assume-Guarantee estrito); (8) GATE e @cap governados por política externa assinada pelo Arquiteto com log auditável !AXIOM-DECLASSIFY-AUDIT e modelo formal de canais implícitos dentro vs. fora do escopo; (9) gestão completa de chaves (trust_roots.json, revocations.json, Ed25519 cryptography==44.0.0 e z3-solver==4.13.4.0 pinados por hash); (10) matriz Python x axiom-native com rejeição explícita rc=2 fora do subconjunto; (11) fuzzing diferencial 4-vias contra interpretador Oráculo da Spec e graduação de experimental/ bloqueada sem execução real qemu/naga/nvcc; (12) MCP com role_token Ed25519, travessia anti-TOCTOU dir_fd + O_NOFOLLOW e modelo de ameaça stdio; (13) protocolo de eval pré-registrado AX-EVAL-PROTO-001 com held-out independente, esforço equivalente nos baselines Python/Rust e logs JSONL brutos; e (14) declaração explícita de Fora de Escopo da série 0.9.x.

- Resumo de Alterações (Changelog v5.2): Conclusão da Fase 17 (AX-TRUTH) em estado READY_FOR_REAUDIT e incorporação oficial da Revisão de Utilizador IA (Muse — AX-ADR-002): (a) trava global de congelamento da ISA (zero novos opcodes nas Fases 18–28) e rejeição técnica de checksums emitidos por logits em favor de delimitadores fechados por linha + checksums SHA-256 anexados pelo compilador; (b) absorção imediata sem desvio de escopo nas Fases 18 (registradores SSA semânticos p/ atenção do Transformer), 20 (abstenção epistémica tipada via RET Escalated / Union[Ok, Uncertain] sem confiança inventada) e 25 (medição BPE do custo cognitivo do loop completo); e (c) abertura formal do Ciclo v0.10 — Camada Cognitiva FUBU (Fases 26, 27 e 28) entregando pacotes !AXIOM-CONTEXT v0.1 com orçamento de tokens, diário de proveniência assinado .axjournal.json, unificação de perfis !AXIOM v1.0, álgebra de edição cirúrgica com !AXIOM-SEMANTIC-DIFF, execução sombra axiom simulate e negociação multi-agente tipada assistida por Z3 (!AXIOM-MSG v0.3).

- Resumo de Alterações (Changelog v5.3): Conclusão das Fases 18 (AX-PARSE-SAFE) e 19 (AX-SOUND-SMT) em estado READY_FOR_REAUDIT e incorporação dos achados validados da análise adversarial externa (Grok + meta-análise): (a) inserção do Gate 19.5 (Bloqueante antes de abrir a Fase 20) exigindo re-auditoria externa formal dos .zip das Fases 17–19 no Drive (incluindo verificação de tamanho ~1,2 MB vs 371 KB da baseline) para promoção a CLOSED_VERIFIED e carimbo de quarentena na Página 1 dos 5 documentos públicos (AX-DOC-001..003, AX-PAPER-001, AX-LAUNCH-001); (b) incrementos cirúrgicos nas Fases 20, 21, 22, 24 e 25 sem alterar os 25 expected failures congelados; e (c) congelamento explícito das Fases 26–28 até que o núcleo (Fases 19–22) atinja CLOSED_VERIFIED.

## 1. Ponto de Partida Consolidado (Onde Estamos Hoje)

A fase exploratória e de prova de conceito em silício (v0.1 a v0.3) já está concluída e validada empiricamente:

- Arquitetura Isomórfica Tri-Layer IR: Grafo binário Merkle-DAG (L0), stream ASCII universal alinhado a vocabulários BPE existentes com gramática estrita LL(1) (L1), e conjunto dedicado de 64 single-tokens (0xE001..0xE03F) com registradores posicionais De Bruijn (L2).

- Governança Neuro-Simbólica Nativa: Separação obrigatória entre contrato formal (SPEC) e mecânica (BODY), isolamento estático de efeitos via @cap e BUDGET, nós cognitivos agnósticos @infer com barreira epistêmica GATE e delegação multi-agente Zero-Trust (?hole / @fill).

- Evidências Medidas no Protótipo (AX-PROTO-001):

- Densidade de Tokens: Redução de 42,5% vs. Python e 48,3% vs. Rust em L2 mesmo incluindo contratos formais e orçamentos de recursos (~69,8% de redução comparando apenas o núcleo executável).

- Deduplicação Multi-Modelo: Equivalência alfa comprovada gerando o mesmo hash #h_5d3c3d63d4cc para implementações escritas com identificadores distintos.

- Segurança e Reparo Formal: Bloqueio estático de fluxo estocástico não verificado (Prompt Injection) em 0,053 ms e síntese de contraexemplo !AXIOM-DELTA com reparo em 1 turno em 0,351 ms.

- Performance em Hardware: 161,43 milhões de transações/s em kernel C nativo Zero-Allocation (65,3x mais rápido que Python com equivalência matemática exata de checksum).

## 2. Mapa Executivo das 16 Fases End-to-End (Ciclo v1.0.0 GA + Ciclo v2.0 AI-First)

| Fase | Marco Principal | Entregável Concreto | Critério de Aceite ("Definition of Done") |
| --- | --- | --- | --- |
| Fase 0 [CONCLUÍDA ✓] | Fundação & Governança OSS | Identidade, Licença Dual e Árvore Monorepo | Repositório Git local estruturado com licença Apache-2.0 + MIT e governança AX-GOV-001. |
| Fase 1 [CONCLUÍDA ✓] | Especificação Formal (SPEC 1.0) | Gramática LL(1) completa, ISA de ~24 opcodes e !AXIOM-PRIMER | Gramática .gbnf/CFG exportada para Constrained Decoding + bootloader zero-shot validado. |
| Fase 2 [CONCLUÍDA ✓] | Core Compiler & Verificador SMT | CLI axiomc modular (Parser LL(1), Hasher L0, Z3 SMT Solver, Taint Check) | Provas matemáticas gerais via Z3 SMT substituindo verificações manuais por domínio. |
| Fase 3 [CONCLUÍDA ✓] | Backends Nativos & Runtime | Gerador C11/SIMD Zero-GC (axiom_rt.h), Cache Merkle O(1) e Runtime @infer | Cache de compilação &lt; 5ms por hash L0 e adaptador local gratuito (llama.cpp / Ollama + Mock). |
| Fase 4 [CONCLUÍDA ✓] | Enxame Multi-Agente & Lens | Orquestrador Swarm (?hole/@fill), AXIOM Lens Bidirecional e CLI axiom | Demonstração completa multi-modelo com bloqueio de falha, reparo !AXIOM-DELTA e projeção humana. |
| Fase 5 + 5.5 Red-Team [CONCLUÍDA ✓] | CI/CD, Empacotamento & Docs Free | GitHub Actions, pacote PyPI/Docker gratuito e portal GitHub Pages | pip install funcional, testes multi-OS 100% verdes no CI e site de documentação gerado. |
| Fase 6 (v0.6.0) [CONCLUÍDA ✓] | Fechamento Real do Núcleo @core & FUBU Anti-Slop | Record/Union/MATCH exaustivo, ax_str_t, @node-&gt;@node, z3.Solver() real + .smt2, Forma Normal Canônica L0, TEST: em SPEC:, ProofTier e @equiv | Zero stubs no @core; SUB[a,b] == VAL a-b no hash L0; TEST: bloqueando reward-hacking; ASan/UBSan verdes. |
| Fase 7 (v0.7.0 / v0.1.0-alpha) [CONCLUÍDA ✓ — PRONTA P/ GITHUB] | AI-Native DX, Evals Anti-Slop & Deploy Público no GitHub | axiom mcp, axiom lsp, decode_l2_stream, GBNF guiada por tipos, axiom query, suíte evals/ (AXIOM-0 vs Python/Rust) e lançamento público no GitHub | Agente conectado via MCP em &lt; 5ms; evals/ validados; repositório GitHub + PyPI + GitHub Pages no ar. |
| Fase 8 (v0.8.0) [CONCLUÍDA ✓] | Capability-FFI (@extern @cap) & Backend Wasm/WASI | Encapsulamento seguro de libs C/Rust (SQLite/Postgres/HTTP) com retorno + backend WebAssembly/WASI Component Model | Mesma cápsula rodando em C11 nativo e Wasm (wasmtime/browser) + demo FFI real sem vazamento de taint. |
| Fase 9 (v0.9.0) [CONCLUÍDA ✓] | Domínios Numéricos Multi-Teoria & Loops com Combustível (Fuel) | Perfis @systems (UInt8/Bytes/bitwise + QF_BV), @tensor (Float32/Float64 + Aritmética de Intervalos), @finance (Decimal) e iteração/recursão com BUDGET: [Steps&lt;=N] | Solver decidindo QF_BV + intervalos + QF_LIA; prova estática de terminação por Steps (zero loops infinitos). |
| Fase 10 (v0.10.0) [CONCLUÍDA ✓] | Concorrência Estruturada (@async), Streams & Memória Hierárquica | Streams tipados com backpressure, tarefas filhas vinculadas ao BUDGET da cápsula pai e Região Persistente/Transacional via STATE_DELTA (Zero-GC) | Servidor de streaming ou cache LRU de longa duração rodando sob carga contínua com 0 leaks no ASan/LeakSanitizer. |
| Fase 11 (v0.11.0) [CONCLUÍDA ✓] | Merkle Package Registry & Enxame Distribuído (!AXIOM-MSG) | Registro de pacotes por hash L0, protocolo de rede !AXIOM-MSG (gRPC/QUIC), capacidades criptográficas delegáveis (UCAN/Macaroons) e Record & Replay Determinístico | Dois nós em rede trocando ?hole/@fill com capacidade atenuada + replay bit-a-bit de execução gravada. |
| Fase 12 (v1.0.0) [CONCLUÍDA ✓] | Compilador Nativo Autônomo & Multi-Backend (x86-64/Wasm/WGSL/CUDA) | Compilador autônomo C11 (axiom-native ~50,4 KB) emitindo diretamente ELF64 x86-64 (~1,3 KB) sem Python/GCC + backends Wasm 1.0, WGSL (WebGPU) e CUDA C++ PTX | Binário autônomo &lt; 100 KB, startup 1,64 ms &lt; 10 ms, paridade quádrupla exata x86-64 === C11 === Wasm === Autônomo e 84/84 testes verdes. |
| Fase 13 (v1.1.0) [CONCLUÍDA ✓] | ABI Algébrica Completa, Coleções de Ordem Superior & Fronteiras Estruturadas (AX-DATA) | ax_res_t polimórfico na Arena (Record/Union aninhados, List, Map, Str, Bytes), opcodes LEN/SLICE/CONCAT/FIND/PARSE_INT, MAP/PAR_MAP/FILTER/FOLD recebendo #node puro e @infer/@extern estruturados com GBNF derivada de tipo | Retorno e composição de Record/Union/List/Str com paridade C11 === Wasm === x86-64; @infer decodificando Record via GBNF automática; 0 leaks ASan/UBSan. |
| Fase 14 (v1.2.0) [CONCLUÍDA ✓] | Multi-Teoria por Cápsula, Síntese CEGIS (?const), Fault-Slice & Trap-Trace (AX-SYNTH) | Composição de @systems, @tensor, @finance, @stochastic e @async por @node no mesmo DAG, síntese simbólica de constantes ?const via Z3/HiGHS, Fault-Slice causal + auto-pinning de WITNESS em TEST: e recibo !AXIOM-TRAP-TRACE | Grafo multi-teoria híbrido provado modularmente; solver sintetizando ?const exato em 1 turno; !AXIOM-TRAP-TRACE exibindo registrador e operandos exatos em traps com 0 overhead no caminho OK. |
| Fase 15 (v1.3.0) [CONCLUÍDA ✓] | Grafo Transacional Vivo no MCP, GBNF Tipada por Operando & Poda UNSAT (AX-GRAPH) | Mutação incremental de cápsulas em RAM no axiom mcp (axiom_graph_upsert/impact/commit), eliminação do curinga [^\\n;]+ na GBNF escopada (filtragem estrita por tipo, aridade e taint epistêmico) e axiom_step_check para poda precoce de ramos UNSAT | Patch de 1 cápsula (~60 tokens) re-verificando apenas o cone reverso de dependentes em &lt; 5 ms; 0% de erro de tipo/taint sob decodificação GBNF escopada; detecção imediata de GUARD contraditório. |
| Fase 16 (v2.0.0 GA) [CONCLUÍDA ✓ — RELEASE FINAL GA] | Bytecode Binário L0 Real (De Bruijn), Paridade Total axiom-native & Evals Multi-LLM Vivos (AX-V2) | Formato binário L0 v2 (AX0\\x02 De Bruijn puro sem texto L1), verificador formal C11 + codegen real WGSL/CUDA/AArch64/x86-64 dentro do axiom-native (hash #h_... 100% idêntico ao Python) e suíte evals/run_live_llm_evals.py com LLMs reais | axiomc === axiom-native gerando o exato mesmo hash #h_... e kernels GPU executáveis; binário autônomo &lt; 150 KB com startup &lt; 5 ms; benchmark empírico pass@1/pass@2/tokens em modelos vivos vs Python 3 e Rust. |

## 3. Detalhamento Técnico Passo a Passo por Fase

## Fase 0: Fundação, Licenciamento e Estrutura do Monorepo

- Licenciamento Perpetuamente Livre e Gratuito: Adoção do modelo Dual License Apache 2.0 + MIT (mesmo padrão da linguagem Rust), garantindo liberdade total de uso acadêmico, pessoal e comercial, proteção explícita de patentes para contribuidores e zero barreiras para treinamento ou inferência por modelos open-weights.

- Árvore Modular do Monorepo (axiom-lang/):

- spec/: Especificação formal SPEC 1.0, arquivos de gramática .ebnf / .gbnf e o cabeçalho universal AXIOM_PRIMER.txt.

- compiler/ (axiomc): Dividido em lexer_parser/ (recursivo descendente LL(1) puro), ir/ (Merkle-DAG L0 e codec L1/L2), verifier/ (solver SMT Z3, verificador de capacidades @cap, envelopes BUDGET e linhagem epistêmica Origin/Certainty) e codegen/ (emissor C11 Zero-GC com FBIP e dicas SIMD).

- runtime/: Header único ultraleve axiom_rt.h (arenas estáticas lineares sem Garbage Collector, tipos Result/Union planos e ponte FSM Zero-Copy para inferência neural).

- lens/: Projetor bidirecional para visualização humana auditável e detecção de diffs em contratos SPEC.

- swarm/: Orquestrador multi-agente Zero-Trust resolvendo grafos de ?holes em paralelo.

- benchmarks/ & tests/: Suíte automatizada de testes unitários, provas formais e comparativos de performance contra Python, TypeScript, Go e Rust.

## Fase 1: Congelamento da Especificação (Language Freeze v0.1)

- Fechamento da ISA Completa (~24 Opcodes Universais):

- Valores e Estruturas: VAL, CONSTRUCT, PROJECT, UPDATE_LINEAR (mutação física in-place sob semântica imutável FBIP).

- Controle Total (Sem Exceções): GUARD, MATCH, RET.

- Coleções e Paralelismo Determinístico: MAP, FILTER, FOLD, PAR_MAP (auto-vetorizável em SIMD/multicore sem locks).

- Efeitos, Estado e Cognição: CALL, STATE_DELTA, INFER, GATE, HOLE.

- Artefatos Reais de Constrained Decoding: Compilação da nossa EBNF LL(1) para .gbnf (llama.cpp) e CFG (vLLM / Outlines), tornando fisicamente impossível que qualquer modelo gere erros sintáticos.

- Calibração do Bootloader !AXIOM-PRIMER (~180 tokens): Criação do micro-manual axiomático autoexplicativo que capacita qualquer LLM existente a emitir código AXIOM-0 válido em zero-shot sem fine-tuning.

- Status: CONCLUÍDA ✓ — Entregáveis arquivados em AX-SPEC-004 e AXIOM_PRIMER.txt. Próximo passo imediato: Fase 2 (Compilador Modular axiomc e Provas Z3 SMT).

## Fase 2: Construção do Compilador Real (axiomc) e Provas Z3 SMT

- Implementação Bootstrap Limpa: Compilador modular em Python 3.11+ estritamente tipado acoplado ao z3-solver (MIT License) e backend C11 (gcc/clang).

- Parser Formal LL(1) e Codec Isomórfico Tri-Layer: Conversão determinística exata L1 (ASCII) &lt;-&gt; L0 (Merkle Binary) &lt;-&gt; L2 (Single-Token Bytecode) com verificação de perda zero (lossless round-trip).

- Motor Geral de Prova Formal (Z3 SMT-LIB): Tradução automática das cláusulas RULE, PRE, POST, INV e GUARD para teoremas Z3. Em caso de falha (SAT para a negação da pós-condição), extração automática do contraexemplo matemático (WITNESS) e geração do bloco REPAIR_HOLE no protocolo !AXIOM-DELTA.

- Análise Estática de Fronteira (@cap & BUDGET): Verificação transitiva garantindo que nenhum sub-nó viole permissões negadas (DENY) ou exceda limites declarados de memória, chamadas externas e determinismo.

- Status: CONCLUÍDA ✓ — Entregáveis arquivados em AX-COMP-001_v0.2_Relatorio_Fase2_Compiler_SMT.md e AX-COMP-001_v0.2_axiomc_Core_Compiler_SMT.zip (7/7 testes automatizados aprovados em 0,165s; solver QF_LIA exato com hook nativo Z3). Próximo passo imediato: Fase 3 (Backend C11 Zero-GC axiom_rt.h, Cache Merkle O(1) e Conector @infer).

## Fase 3: Runtime Nativo Zero-GC, Cache Merkle O(1) e Ponte @infer

- Alocação Linear por Arena (axiom_rt.h): Pré-alocação estática guiada pelo BUDGET de memória da cápsula — alocação em 1 ciclo de clock e desalocação instantânea ao retorno, eliminando pausas de Garbage Collection.

- Cache Global Endereçado por Hash Semântico (~/.axiom/cache/): Binários compilados indexados pelo Hash Merkle L0 (#h_...). Cápsulas semanticamente equivalentes nunca são recompiladas, atingindo verificação + linkagem incremental abaixo de 5 milissegundos.

- Adaptador @infer Plugável e Gratuito: Suporte nativo para motores open-source locais (Ollama / llama.cpp) com validação real de Certainty via log-probabilities e modo Deterministic Mock para execução instantânea em pipelines de CI gratuitos.

- Status: CONCLUÍDA ✓ — Entregáveis arquivados em AX-RT-001_v0.3_Relatorio_Fase3_Runtime_Cache_Infer.md e AX-RT-001_v0.3_Native_Runtime_Codegen_Cache_Infer.zip (15/15 testes aprovados; hit O(1) em disco de 1,455 ms &lt; 5 ms; FBIP Zero-GC C11/SIMD sem warnings; adaptadores llama.cpp/Ollama + recibo !AXIOM-TELEMETRY). Próximo passo imediato: Fase 4 (Orquestrador Swarm Multi-Modelo, AXIOM Lens Bidirecional e CLI Unificada).

## Fase 4: Orquestrador Swarm Multi-Modelo, AXIOM Lens e CLI Unificada

- Interface de Linha de Comando (axiom):

- axiom check : Verificação sintática, epistêmica, capacidades e provas Z3 SMT.

- axiom build -o : Compilação completa para executável nativo.

- axiom run : Compilação em cache + execução imediata.

- axiom lens : Renderização legível de auditoria humana e inspeção de garantias provadas.

- axiom transcode --to l0|l1|l2: Inspeciona e converte entre as três camadas isomórficas.

- Showcase End-to-End (examples/zero_trust_swarm/): Demonstração reproduzível de um modelo Arquiteto emitindo um sistema com múltiplos ?holes preenchidos por modelos Workers independentes, incluindo detecção automática de tentativa de Prompt Injection, reparo de bug matemático via !AXIOM-DELTA e benchmark de execução nativa.

- Status: CONCLUÍDA ✓ — Entregáveis arquivados em AX-SWARM-001_v0.4_Relatorio_Fase4_Swarm_Lens_CLI.md e AX-SWARM-001_v0.4_Swarm_Lens_CLI.zip (20/20 testes aprovados; enxame multi-agente Zero-Trust, AXIOM Lens bidirecional e binários ELF standalone).

## Fase 5: Qualidade, CI/CD e Infraestrutura 100% Gratuita

- GitHub Actions (Free Tier Público): Execução automática de testes de parser, provas SMT, equivalência L0/L1/L2 e compilação C em Linux, macOS e Windows a cada commit.

- Portal Público de Documentação (GitHub Pages + MkDocs Material): Hospedagem gratuita gerada diretamente do repositório contendo o Manifesto Pós-Antropocêntrico, guia rápido de 5 minutos, especificação da ISA, !AXIOM-PRIMER copiável e tabelas auditáveis de benchmarks.

- Empacotamento Gratuito: Configuração pyproject.toml pronta para publicação gratuita no PyPI (pip install axiom0) e container leve no GitHub Container Registry (GHCR).

- Status: CONCLUÍDA ✓ (Incl. Fase 5.5 — Auditoria Adversarial Red-Team) — Monorepo 100% em Inglês (54 arquivos, Dual Apache-2.0/MIT, Wheel PEP-427 out-of-tree, llms.txt, AGENTS.md, MkDocs e GitHub Actions Multi-OS com job asan-ubsan-redteam) endurecido contra 20/20 vetores Red-Team e validado com 32/32 testes aprovados (incluindo ASan/UBSan com 0 erros e benchmark de 432M tx/s). Entregáveis arquivados em AX-SEC-001_v0.5_Adversarial_RedTeam_Audit.md e AX-PKG-001_v0.5.5_AXIOM0_OpenSource_Monorepo.zip. Próximo marco: revisão final de design da linguagem e Fase 6 (Deploy Público no GitHub).

## Auditoria Pré-Deploy: Mapa Consolidado dos 16 Gaps Arquiteturais e FUBU

- Os 7 Grandes Vazios de Domínio:

- Capability-FFI & Sandbox Wasm/WASI: Integração auditada de C/Rust (SQLite, Postgres, HTTP) rotulada como e execução no browser via Wasm.

- Domínios Numéricos Não-Inteiros: Perfis @systems (QF_BV), @tensor (Floats com intervalos) e @finance (Decimal de ponto fixo).

- Concorrência Estruturada & Streams: Suporte a streaming com canal tipado, backpressure e propagação de limites de orçamentos para tarefas assíncronas.

- Memória Persistente / Transacional: Gerenciamento formal de estado persistente via arenas rotativas e STATE_DELTA sem quebrar semântica Zero-GC.

- Iteração Geral & Recursão com Combustível (Fuel): Loops gerais garantidamente terminantes delimitados por BUDGET: [Steps &lt;= N].

- Merkle Package Registry: Resolução e cache distribuído de pacotes endereçados por hash semântico Merkle L0 com verificação instantânea.

- Enxame Distribuído em Rede & Replay: Protocolo !AXIOM-MSG sobre gRPC/QUIC com delegação UCAN/Macaroons e auditoria bit-a-bit.

- Os 5 Gaps Internos do Compilador v0.5.5:

- Tipos Estruturados e Strings Nativas: Eliminação de stubs em Record, Union, checagem exaustiva de MATCH, struct ax_str_t e cláusulas @type RULE: no SMT.

- Composição Direta @node -&gt; @node: Permitir invocação composicional de nós com verificação de contrato e união estática de orçamentos e capacidades.

- Z3 SMT Real e Exportação SMT-LIB: Fiação real em z3.Solver() para todas as expressões sem mocks simplificados e geração de .smt2 auditável.

- Protocolos AI-Native DX: Servidor axiom mcp, decodificador L2 direto em streaming e gramática GBNF parametrizada pelo tipo esperado.

- Desacoplamento do Bootstrap: Rota para eliminar dependência externa de runtime Python e compilação via GCC/Clang.

- Os 4 Vazios da Filosofia FUBU Anti-Slop:

- Forma Normal Canônica L0: Eliminação de dualidades (ex: SUB[a,b] vs VAL a - b), gerando o mesmo Merkle DAG L0 idêntico independentemente da sintaxe do agente.

- Antídoto contra Reward-Hacking: Inclusão de suítes de testes embutidas TEST: em SPEC:, graduação ProofTier e validação formal de equivalência @equiv.

- Descoberta de Baixo Contexto: Mecanismo axiom query que permite à IA consultar assinaturas, tipos e contratos sem injetar arquivos volumosos na janela de contexto.

- Avaliação Empírica Rigorosa (evals/): Suíte de benchmarks provando a redução de tokens, taxa de sucesso de código compilável e ausência de bugs lógicos em modelos reais programando em AXIOM-0 vs Python/Rust.

## Fase 6: Fechamento Real do Núcleo @core & FUBU Anti-Slop (v0.6.0)

- Tipos Estruturados e Exaustividade: Implementação completa de Record e Union no parser, AST, L0/L1/L2 e verificação formal de exaustividade em MATCH. Representação de strings imutáveis gerenciadas em arena através do struct nativo ax_str_t.

- Composição e Solver SMT Completo: Habilitação da composição @node -&gt; @node com análise composicional de contratos e orçamentos; conexão direta do verificador a instâncias reais de z3.Solver() com exportação de arquivos .smt2 e tradução automática de invariantes @type RULE:.

- Canonicidade L0 e Blindagem contra Reward-Hacking: Normalização formal dos nós em L0 garantindo que operações semanticamente equivalentes compartilhem o mesmo hash exato; introdução da cláusula TEST: obrigatória no contrato SPEC:, métrica ProofTier (Proved / Bounds-Checked / Fuzz-Tested) e comando de prova de equivalência @equiv.

- Critério de Aceite: Todos os stubs removidos de axiomc, 100% dos testes verdes sob ASan/UBSan e provas SMT reais sem simplificações em mock.

- Status: CONCLUÍDA ✓ — Todos os gaps do @core (Gaps 8A–8D, 9, 10) e FUBU Anti-Slop (Gaps 13, 14A–14C) fechados sem stubs, incluindo axioma linear exato de divisão euclidiana no SMT (kq &lt;= num AND kq &gt;= num-(k-1)), Record/Union/MATCH exaustivo em C11, ax_str_t UTF-8 seguro, composição @node -&gt; @node acíclica, z3.Solver() + .smt2 executável, Forma Normal Canônica L0, vetores TEST:, ProofTier e @equiv. Validado com 36/36 testes aprovados em 21,68s (0 warnings, 0 erros ASan/UBSan) e 46 arquivos 100% em Inglês. Entregáveis arquivados em AX-CORE-001_v0.6.0_Phase6_Report_Core_and_FUBU.md e AX-CORE-001_v0.6.0_AXIOM0_Monorepo.zip. Próximo passo imediato: Fase 7 (v0.7.0 / v0.1.0-alpha — AI-Native DX, axiom mcp/lsp, axiom query, evals/ Anti-Slop e Deploy Público no GitHub).

## Fase 7: AI-Native DX, Evals Anti-Slop & Deploy Público no GitHub (v0.7.0 / v0.1.0-alpha)

- Protocolo MCP & LSP Integrado: Servidor nativo axiom mcp expondo ferramentas de checagem, compilação e inspeção de contraexemplos via Model Context Protocol para Claude Desktop, Cursor e agentes autônomos; servidor LSP com feedback de diagnóstico em tempo real.

- Streaming Isomórfico & Busca Granular: Pipeline decode_l2_stream para tradução token-a-token sem buffering; GBNF parametrizada para geração dirigida por assinatura de nós; utilitário axiom query retornando esqueletos de especificações sob demanda.

- Suíte Evals & Lançamento: Framework de benchmark comparativo com LLMs abertas e comerciais gerando tarefas em AXIOM-0 vs Python/Rust; publicação oficial no repositório GitHub, publicação no PyPI e portal de documentação ativo.

- Status: CONCLUÍDA ✓ (Pacote v0.1.0-alpha pronto para git push no GitHub) — Entregues e validados: decodificador L2 bidirecional sem perdas (decode_l2_stream com verificação Merkle), gerador dinâmico de GBNF guiada por tipos (axiomc/gbnf_gen.py / axiom grammar --scoped), Índice Semântico Merkle (axiomc/query_index.py / axiom query com deduplicação alfa), Servidor MCP persistente JSON-RPC 2.0 (axiom mcp com 8 tools, 2 resources, axiom_check em 0,962 ms e axiom_run C11 em 1,920 ms &lt; 5 ms, zero vazamento de estado), Servidor LSP (axiom lsp com publishDiagnostics, hover e codeAction), Harness Anti-Slop evals/ (100% de captura estática 10/10 vs 20% Rust e 0% Python; 100% pass@2 + build C11 -Werror) e RELEASE_CHECKLIST_v0.1.0-alpha.md. Validado com 44/44 testes aprovados em 23,36s (0 warnings, 0 erros ASan/UBSan) e 57 arquivos auditados 100% em Inglês. Entregáveis arquivados em AX-DX-001_v0.7.0_Phase7_Report_DX_Evals_Launch.md, AX-EVAL-001_v0.7.0_AntiSlop_Eval_Report.md e AX-DX-001_v0.7.0_AXIOM0_v0.1.0-alpha_Monorepo.zip. Próximo marco: publicação no GitHub (v0.1.0-alpha) e Fase 8 (v0.8.0 — Capability-FFI @extern @cap & Backend WebAssembly/WASI).

## Fase 8: Capability-FFI (@extern @cap) & Backend Wasm/WASI (v0.8.0)

- FFI Orientada a Capacidades: Diretiva @extern com controle estrito de capacidades (@cap: [Net, FS, Env]), rotulação automática de retorno estocástico como e validação via barreira GATE.

- Backend WebAssembly/WASI: Geração de módulos Wasm compatíveis com Component Model, garantindo execução idêntica em silício local e em navegadores ou runtimes edge (wasmtime, Fastly, Cloudflare Workers).

- Status: CONCLUÍDA ✓ — Entregues e validados: diretiva Capability-FFI @extern @cap (opcode L2 0xE000, CAP:, OP: validado em ALLOW/DENY, ABI: C|WASI, SYMBOL: sanitizado e retorno obrigatório com propagação transitiva de taint + prova SMT pós-GATE), ponte C11 ax_extern_fn_t (AX_ERR_EXTERN_FAILED e extern_calls em !AXIOM-TELEMETRY, limpa em ASan/UBSan), codificador binário W3C WebAssembly 1.0 sem dependências (axiomc/codegen_wasm.py gerando .wasm, .wat e WASI Component Model 0.2 .wit), máquina virtual e validador sandboxed (axiomc/wasm_vm.py com isolamento fail-closed de imports por capacidade e Arena linear delimitada), paridade bit-a-bit C11 Nativo === WebAssembly 1.0 e showcase real com SQLite 3 (examples/capability_ffi_sqlite/), além de axiom build/run --target wasm, emit-wat/emit-wit e 10 ferramentas no axiom mcp. Validado com 52/52 testes aprovados em 29,10s (0 warnings, 0 erros ASan/UBSan) e 62 arquivos 100% em Inglês. Entregáveis arquivados em AX-FFI-001_v0.8.0_Phase8_Report_FFI_and_Wasm.md, AX-FFI-001A_v0.8.0_AXIOM0_Monorepo.zip e AX-FFI-001B_v0.8.0_Source_Snapshot_Plaintext.md. Próximo marco: Fase 9 (v0.9.0 — Domínios Numéricos Multi-Teoria @systems/@tensor/@finance & Loops com Combustível Steps&lt;=N).

## Fase 9: Domínios Numéricos Multi-Teoria & Loops com Combustível (v0.9.0)

- Perfis Numéricos Especializados: Perfil @systems com inteiros não-sinalizados, buffers brutos de bytes e teoria QF_BV; perfil @tensor com suporte a Float32/64 e aritmética de intervalos estaticamente delimitada; perfil @finance com ponto fixo decimal exato.

- Terminação Garantida por Combustível: Loops gerais e recursão parametrizados pelo envelope BUDGET: [Steps &lt;= N], provando terminação por construção matemática no SMT e eliminando estados de travamento infinito.

- Status: CONCLUÍDA ✓ — Entregues e validados: isolamento estático de perfis (@systems, @tensor, @finance) + GBNF escopada por perfil/combustível + L0/L2 opcodes 0xE040..0xE050; solver Bit-Vector exato QF_BV via bit-blasting (UInt8/UInt32/UInt64/Bytes + BAND/BOR/BXOR/BNOT/SHL/SHR + checagem de shift OOB e exportação (set-logic QF_BV)); verificador por Aritmética de Intervalos com arredondamento direcionado (nextafter) e branch-and-bound (Float32/Float64 + FADD/FSUB/FMUL/FDIV/FCLAMP/FABS + bloqueio de NaN/Inf/FDIV por zero e exportação QF_NRA); aritmética de ponto fixo decimal exata (@finance Decimal/Decimal com DADD/DSUB/DMUL/DDIV em QF_LIA e helpers __int128 em C11 sem drift de centavos); iteração LOOP e autorrecursão delimitadas por BUDGET: [Steps&lt;=N] (prova indutiva de INV: e desenrolamento simbólico exato, telemetria steps=X/N e trap AX_ERR_FUEL_EXHAUSTED 1013); aliasing por hash no cache Merkle C11; instruções f64/bitwise/fuel em WebAssembly 1.0 com paridade bit-a-bit C11 Nativo === WebAssembly 1.0 e showcase examples/numeric_fuel_domains/. Validado com 60/60 testes aprovados em 42,52s (0 warnings, 0 erros ASan/UBSan) e 80 arquivos auditados 100% em Inglês. Entregáveis arquivados em AX-NUM-001_v0.9.0_Phase9_Report_Numeric_and_Fuel.md, AX-NUM-001A_v0.9.0_AXIOM0_Monorepo.zip e AX-NUM-001B_v0.9.0_Source_Snapshot_Plaintext.md. Próximo marco: Fase 10 (v0.10.0 — Concorrência Estruturada @async, Streams & Memória Hierárquica).

## Fase 10: Concorrência Estruturada (@async), Streams & Memória Hierárquica (v0.10.0)

- Pipelines Assíncronos & Streams: Modelo de concorrência onde tarefas filhas não sobrevivem à cápsula pai e compartilham limites transitivos de orçamento; canais tipados com protocolo de backpressure estático.

- Memória Transacional Persistente: Gerenciador de memória em camadas (Linear Arena para ciclo curto vs. Região Persistente com transações STATE_DELTA), viabilizando daemons e serviços de longa duração com ausência estrita de leaks.

- Status: CONCLUÍDA ✓ — Entregues e validados: perfil isolado @async (tipos Stream, Task, Persist + 8 opcodes L2 0xE051..0xE058: SPAWN, AWAIT, CHAN_NEW, SEND, RECV, PERSIST_LOAD, PERSIST_STORE, PERSIST_DELTA) com GBNF escopada por orçamentos BUDGET: [Tasks&lt;=N, Queue&lt;=K, Persist&lt;=MKB] e round-trip L0/L2 preservando hash Merkle; análise estática STRUCTURED_CONCURRENCY_CHECK (zero tarefas órfãs, zero double-await, contenção de capacidades callee.caps &lt;= parent.caps), STREAM_BACKPRESSURE_CHECK e PERSIST_REGION_CHECK; provas SMT Assume-Guarantee para SPAWN/AWAIT e streams FIFO simbólicos; concorrência real via POSIX pthreads em C11 com cleanup estruturado automático (pthread_join em retornos antecipados) e 0 leaks sob ASan/UBSan; canais FIFO Zero-GC na Arena (AX_ERR_BACKPRESSURE 1016 / AX_ERR_STREAM_EMPTY 1017); memória hierárquica transacional (ax_persist_region_t + ax_tx_log_t com commit atômico em OK e rollback atômico em GUARD/ERR/REJECTED) com telemetria tasks/stream/tx; paridade bit-a-bit C11 Nativo === WebAssembly 1.0 + carga contínua de 1.000 invocações em ASan/LSan com 0 leaks e showcase examples/async_streams_persist/. Validado com 68/68 testes aprovados em 46,29s (0 warnings, 0 erros ASan/UBSan/LSan) e 85 arquivos auditados 100% em Inglês. Entregáveis arquivados em AX-ASYNC-001_v0.10.0_Phase10_Report_Async_Streams_Persist.md, AX-ASYNC-001A_v0.10.0_AXIOM0_Monorepo.zip e AX-ASYNC-001B_v0.10.0_Source_Snapshot_Plaintext.md. Próximo marco: Fase 11 (v0.11.0 — Merkle Package Registry & Enxame Distribuído !AXIOM-MSG).

## Fase 11: Merkle Package Registry & Enxame Distribuído (!AXIOM-MSG) (v0.11.0)

- Registro Descentralizado Merkle: Repositório de módulos e bibliotecas indexado exclusivamente por hash L0, garantindo imutabilidade criptográfica absoluta e resolução sem ambiguidade de dependências.

- Protocolo de Enxame e Record & Replay: Comunicação entre agentes em rede via protocolo !AXIOM-MSG sobre transporte QUIC/gRPC, atenuação de capacidades criptográficas com UCAN/Macaroons e auditoria determinística permitindo replay exato de execuções distribuídas.

- Status: CONCLUÍDA ✓ — Entregues e validados: declaração endereçada por conteúdo @import #h_&lt;12hex&gt; [AS #alias] e @import #pkg_&lt;16hex&gt; (opcode L2 0xE059) bloqueando nomes/caminhos mutáveis; Merkle Package Registry imutável (axiomc/registry.py + servidor/cliente HTTP + subcomando axiom pkg publish|resolve|list|verify) com gate Proof-Before-Publish e verificação criptográfica dupla no fetch/link (SHA-256 do binário L0 + hash semântico #h_...); capacidades criptográficas delegáveis UCAN / Macaroons encadeados em HMAC-SHA256 sem chave raiz (axiomc/ucan.py) com invariante estrito de atenuação monotônica (caps, allow, deny, budget, target_holes e exp); protocolo binário de enxame distribuído em rede !AXIOM-MSG v0.1 (framing determinístico AXM1 de 44 bytes com SHA-256 sobre TCP real em axiomc/net_swarm.py) com replicação P2P de cápsulas L0, bloqueio remoto de escalada UCAN e bugs SMT e auto-reparo em 1 turno; sistema determinístico de Record & Replay bit-a-bit 100% offline (axiomc/replay.py + fitas Merkle .axtape.json + axiom record/replay + MCP expandido para 12 ferramentas) validando paridade C11 Nativo === WebAssembly 1.0 sem banco/LLM/rede vivos e showcase examples/distributed_swarm_replay/. Validado com 76/76 testes aprovados em 71,62s (0 warnings, 0 erros ASan/UBSan/LSan) e 93 arquivos auditados 100% em Inglês. Entregáveis arquivados em AX-NET-001_v0.11.0_Phase11_Report_Registry_NetSwarm_Replay.md, AX-NET-001A_v0.11.0_AXIOM0_Monorepo.zip e AX-NET-001B_v0.11.0_Source_Snapshot_Plaintext.md. Próximo marco: Fase 12 (v1.0.0 — Compilador Nativo Autônomo, Self-Hosting & Release Estável).

## Fase 12: Compilador Nativo Autônomo & Multi-Backend (v1.0.0 GA) [CONCLUÍDA ✓]

- Compilador Autônomo Zero-Toolchain: Implementação do compilador C11 autônomo e autocontido (native/src/axiom_compiler.c e binário native/axiom-native de apenas ~50,4 KB), executando análise léxica, parser LL(1), codec L0/L1, verificação estática com taint e emissor direto de executáveis ELF64 x86-64 com startup ultra-rápido de 1,64 ms (&lt; 10 ms) e binário final de apenas ~1,3 KB, eliminando totalmente a dependência de runtime Python, SciPy ou GCC em silício nativo.

- Multi-Backend de Silício (x86-64 / Wasm / WGSL / CUDA): Suporte universal a 5 backends unificados (c11, wasm, x86_64, wgsl e cuda) com codegen WGSL (@compute @workgroup_size) e CUDA C++ (global) para paralelismo em GPUs, integração completa na CLI (axiom build --target ), expansão do servidor MCP para 14 ferramentas (adicionando axiom_backends e axiom_self_host) e prova empírica de paridade quádrupla idêntica x86-64 === C11 === Wasm === Autônomo.

- Status: CONCLUÍDA ✓ — Entregas e marcos validados: 100 arquivos auditados 100% em Inglês, 84/84 testes automatizados aprovados em 88,95s (0 warnings, 0 erros sob ASan/UBSan/LSan), binário autônomo compilando e rodando ELF nativo em 1,64 ms e showcase completo em examples/autonomous_multi_backend/. Entregáveis arquivados em AX-V1-001_v1.0.0_Phase12_Report_Autonomous_Compiler_MultiBackend.md, AX-V1-001A_v1.0.0_AXIOM0_Monorepo.zip e AX-V1-001B_v1.0.0_Source_Snapshot_Plaintext.md. Todas as 12/12 fases do Plano Mestre AXIOM-0 estão formalmente concluídas com sucesso.

## 4. Marco Final de Conclusão & Deploy GA v1.0.0 no GitHub

Com todas as 12/12 Fases do Plano Mestre End-to-End concluídas e validadas empiricamente (84/84 testes verdes em todas as plataformas, zero stubs, verificador SMT exato, runtime C11 Zero-GC, backends Wasm/x86-64/WGSL/CUDA, concorrência estruturada, registro Merkle, protocolo de rede e compilador autônomo de ~50 KB), o projeto atinge seu estado de maturidade total Release v1.0.0 General Availability (GA):

- Tag e Release Oficial no GitHub: Criação e publicação da tag oficial v1.0.0 no repositório GitHub público (axiom-lang/axiom0), disponibilizando a árvore completa do monorepo, histórico de commits limpo e documentação técnica.

- Artefatos de Distribuição & Binário Autônomo: Publicação do pacote Wheel PEP-427 oficial no PyPI (pip install axiom0) e liberação dos binários autônomos pré-compilados em C11 (axiom-native ~50,4 KB) nas GitHub Releases para execução autônoma sem dependências externas de toolchain.

- Status Geral do Projeto: Concluído com 100% de conformidade com os critérios de aceite estabelecidos no plano AX-PLAN-001, governança AX-GOV-001 e filosofia FUBU (From Us, By Us).

## 5. Auditoria Pós-v1.0.0 (AI-as-the-Client): Os 7 Gaps de Escala AI-First (Gaps 17 a 23)

Após o encerramento das 12 fases iniciais e validação dos 84/84 testes da v1.0.0 GA, o código-fonte completo consolidado em AX-V1-001B foi submetido a uma auditoria arquitetural estritamente sob o ponto de vista do cliente IA (formalizada em AX-ADR-001). Foram identificados 7 tetos estruturais (Gaps 17 a 23) que separam o núcleo validado v1.0.0 de uma plataforma autônoma capaz de sintetizar e operar sistemas completos sem regressão a linguagens humanas:

- Gap 17 — Teto Escalar na ABI (int64_t), Strings/Bytes Limitados e Coleções Não-Paramétricas: Em runtime/axiom_rt.h e axiomc/codegen_c.py, ax_res_t e campos de Record/Union carregam apenas int64_t; MAP/PAR_MAP só aplicam transformações afins fixas (scale * x + bias), FILTER só compara x &gt; threshold e FOLD só soma inteiros. A IA precisa de valores algébricos compostos de primeira classe na Arena (Record aninhados, Union, List, Map, Str, Bytes), opcodes reais de string/bytes (LEN, SLICE, CONCAT, FIND, PARSE_INT, BYTES_VIEW) e coleções de ordem superior recebendo @node puros (PAR_MAP [%xs, #fn]).

- Gap 18 — Fronteira Escalar em @infer e @extern: Em axiomc/infer_bridge.py e axiomc/telemetry.py, nós neurais @infer devolvem apenas um inteiro escalar e chamadas @extern aceitam no máximo 3 int64_t. Tarefas reais de agentes exigem @infer e @extern operando sobre Record/Union/Str/Bytes tipados, com geração automática de GBNF derivada do tipo de saída para decodificação neural estruturada zero-copy.

- Gap 19 — Bloqueio de Perfil Único por Arquivo (!AXIOM v0.1 @profile): lexer_parser.py e static_analyzer.py restringem cada módulo a um único perfil, impedindo que um pipeline combine parsing binário (@systems), cognição neural (@stochastic), cálculo decimal sem drift (@finance) e persistência concorrente (@async) no mesmo grafo DAG.

- Gap 20 — Ausência de Síntese Simbólica de Constantes (?const), Fault-Slice Causal e Auto-Pinning de TEST:: Hoje a IA precisa chutar constantes numéricas de borda manualmente, o !AXIOM-DELTA reporta a entrada WITNESS sem isolar o registrador SSA culpado (Unsat Core) e contraexemplos descobertos não são fixados automaticamente como vetores TEST: contra regressões futuras.

- Gap 21 — Falta de Snapshot Causal de Registradores em Traps de Runtime (!AXIOM-TRAP-TRACE): Quando uma execução falha em runtime (GUARD, GATE, ARITH_OVERFLOW, FUEL_EXHAUSTED), o agente recebe apenas o código numérico de erro, sem os valores concretos dos registradores SSA na instrução exata que disparou a armadilha.

- Gap 22 — Reescrita Integral de Arquivos no MCP, Curinga [^\n;]+ na GBNF Escopada e Falta de Poda UNSAT: No axiom mcp atual, o agente reenvia o texto .ax inteiro a cada verificação; em gbnf_gen.py, a produção expr-tail cai no curinga [^\n;]+ (permitindo erros de tipo/aridade/taint nos operandos); e não há verificação incremental UNSAT logo após emitir um GUARD contraditório.

- Gap 23 — L0 Baseado em Texto L1, Divergência de Hash/Backends no axiom-native e evals/ Estáticos: encode_l0_binary em ir.py empacota texto L1 em vez de bytecode binário De Bruijn puro; native/axiom_native.c calcula #h_... sem normalização De Bruijn, não possui solver formal embutido e emite stubs simplificados para WGSL/CUDA; e evals/ valida pares estáticos sem medir LLMs vivos gerando código em tempo real.

## 6. Detalhamento Técnico do Ciclo Evolucionário v2.0 AI-First (Fases 13 a 16)

## Fase 13: ABI Algébrica de Primeira Classe, Coleções de Ordem Superior & Fronteiras Estruturadas (v1.1.0 — AX-DATA)

- Fechamento dos Gaps 17 e 18 (Conforme AX-ADR-001 — ADR-001.1 e ADR-001.2):

- Handles Polimórficos na Arena Zero-GC (ax_val_t): Generalização de ax_res_t e dos layouts de Record/Union em runtime/axiom_rt.h, codegen_c.py, codegen_wasm.py e codegen_x86_64.py para permitir retorno direto e aninhamento arbitrário de Record, Union, List, Map, Str e Bytes sem alocação no heap global (0 GC, liberação instantânea em 1 ciclo no RET ou promoção explícita para arena do chamador).

- Primitivas Totais de Texto e Bytes: Adição e formalização de LEN, SLICE, CONCAT, FIND, PARSE_INT (retornando Union[Ok: Int64, Err: Enum[InvalidSyntax, Overflow]] sem exceções) e BYTES_VIEW, com verificação estática de limites no SMT e preservação de validade UTF-8 (ax_str_t).

- Coleções Determinísticas de Ordem Superior (#node as Operator): Extensão de MAP, PAR_MAP, FILTER e FOLD para aceitar o identificador ou hash Merkle de qualquer @node puro (%2 = PAR_MAP [%1, #calcular_score], %3 = FILTER [%2, #eh_valido], %4 = FOLD [%3, 0, #acumular]), com verificação composicional Assume-Guarantee e codegen SIMD/multicore/GPU.

- @infer e @extern Estruturados: Suporte a OUT: #MeuRecord=0.95&gt; em @infer (com compilador automático de schema #MeuRecord -&gt; gramática .gbnf para decodificação neural estruturada e calibração de Conf pelo menor exp(logprob) entre os tokens estruturais) e passagem/retorno de Record/Str/Bytes em @extern com taint propagado transitivamente até a barreira GATE.

- Entregáveis Previstos: AX-DATA-001 (Relatório Técnico Fase 13), AX-DATA-001A (Monorepo v1.1.0) e AX-DATA-001B (Snapshot Texto Puro v1.1.0).

- Critério de Aceite (DoD Fase 13): Cápsula retornando Record aninhado + List&lt;#Item&gt; + Str executando com paridade bit-a-bit em C11 e WebAssembly 1.0; PAR_MAP com #node verificado por SMT; @infer decodificando Record via GBNF automática; 0 erros/leaks em ASan/UBSan/LSan.

- Status: CONCLUÍDA ✓ — Gaps 17 e 18 fechados e validados empiricamente: ABI Algébrica Polimórfica Zero-GC na Arena (ax_struct_out_t, ax_map_t, Records aninhados + Str/Bytes/Slice), 6 novos opcodes totais de texto/bytes (LEN, SLICE, CONCAT, FIND, PARSE_INT, BYTES_VIEW em L2 0xE05A..0xE05F com round-trip Merkle), coleções de ordem superior (MAP/PAR_MAP/FILTER/FOLD recebendo #node puro com HIGHER_ORDER_PURITY_CHECK, prova SMT Assume-Guarantee e paridade C11 === Wasm 1.0), @infer estruturado com derivação automática de .gbnf, GATE multi-campo, axiom infer-gbnf e 15 ferramentas no axiom mcp. Validado com 92/92 testes aprovados em 111,28s (0 warnings -Werror, 0 erros/leaks em 500x ASan/UBSan), Anti-Slop Evals 100% e showcase examples/structured_data_infer/run_phase13_showcase.py (0,1744 ms, 100% FBIP zero-copy). Entregáveis arquivados em AX-DATA-001, AX-DATA-001A e AX-DATA-001B. Próximo marco: Fase 14 (v1.2.0 — AX-SYNTH).

## Fase 14: Multi-Teoria por Cápsula, Síntese Simbólica CEGIS (?const), Fault-Slice & Trap-Trace (v1.2.0 — AX-SYNTH)

- Fechamento dos Gaps 19, 20 e 21 (Conforme AX-ADR-001 — ADR-001.3, ADR-001.4 e ADR-001.5):

- Composição Multi-Teoria por Cápsula (DOMAIN: / @multitheory): Remoção da trava de teoria única por arquivo em lexer_parser.py, static_analyzer.py e smt_verifier.py. Cada @node seleciona (explicitamente via DOMAIN: ou por inferência estática de tipos/opcodes) seu motor formal dedicado (QF_BV, Intervalos IEEE-754, QF_LIA-Decimal, Assume-Guarantee @async/@stochastic), permitindo grafos híbridos completos com operadores totais de conversão de fronteira (BV_TO_INT, INT_TO_DEC, DEC_TO_FLOAT).

- Síntese Simbólica de Constantes via CEGIS (?const): Permissão para a IA emitir lacunas algébricas de constantes escalares (?c_min, ?c_fee, ?c_mask) em expressões e GUARDs. O comando axiom synth (e tool MCP axiom_synth) resolve o problema EXISTS ?c FORALL inputs: PRE =&gt; POST AND TESTs no Z3/HiGHS e devolve a cápsula canônica com os literais exatos sintetizados.

- !AXIOM-DELTA v0.2 com Fault-Slice Causal & Auto-Pinning de TEST:: Extração de Unsat Core / rastreamento reverso de dependências SSA para destacar em FAULT_SLICE: exatamente quais registradores %i causaram a violação de POST:, somada à promoção automática de qualquer WITNESS descoberto para vetor TEST: permanente anti-regressão.

- Diagnóstico Determinístico Zero-Overhead (!AXIOM-TRAP-TRACE v0.1): Emissão automática, apenas nos desvios frios de erro/rejeição em C11, Wasm e x86-64, do recibo causal contendo TRAP_STAGE, AT_REG (instrução SSA exata) e os valores concretos dos operandos no instante da falha, mantendo 0 instruções adicionais no caminho OK.

- Entregáveis Previstos: AX-SYNTH-001 (Relatório Técnico Fase 14), AX-SYNTH-001A (Monorepo v1.2.0) e AX-SYNTH-001B (Snapshot Texto Puro v1.2.0).

- Critério de Aceite (DoD Fase 14): Pipeline único combinando @systems + @stochastic + @finance + @async formalmente provado; CEGIS sintetizando constantes exatas de borda em &lt; 100 ms; !AXIOM-DELTA v0.2 isolando FAULT_SLICE mínimo; !AXIOM-TRAP-TRACE validado com paridade C11 === Wasm === x86-64.

- Status: CONCLUÍDA ✓ — Gaps 19, 20 e 21 fechados e validados empiricamente: composição multi-teoria por cápsula (@multitheory + DOMAIN: + opcodes 0xE060..0xE063 BV_TO_INT/INT_TO_DEC/DEC_TO_FLOAT com round-trip Merkle e paridade C11 === Wasm 1.0), motor CEGIS axiomc/synth.py resolvendo lacunas ?c_ em &lt; 40 ms (exposto em axiom synth e na 16ª ferramenta MCP axiom_synth), !AXIOM-DELTA v0.2 com FAULT_SLICE: causal reverso e PINNED_TEST: automático, e recibo zero-overhead !AXIOM-TRAP-TRACE v0.1 nos desvios frios AX_UNLIKELY em C11 e WebAssembly 1.0. Validado com 100/100 testes aprovados em 97,44s (0 warnings -Werror, 0 erros/leaks ASan/UBSan), Anti-Slop Evals 100% e showcase examples/multitheory_synth/run_phase14_showcase.py (28160 C11===Wasm, CEGIS 35,98 ms, Trap-Trace 90 ns). Entregáveis arquivados em AX-SYNTH-001, AX-SYNTH-001A e AX-SYNTH-001B. Próximo marco: Fase 15 (v1.3.0 — AX-GRAPH).

## Fase 15: Grafo Semântico Transacional Vivo no MCP, GBNF Tipada até o Operando & Poda UNSAT (v1.3.0 — AX-GRAPH)

- Fechamento do Gap 22 (Conforme AX-ADR-001 — ADR-001.6):

- Grafo Semântico Vivo por Patch Transacional no axiom mcp: Novo motor axiomc/graph_workspace.py integrado ao servidor MCP expondo axiom_graph_open, axiom_graph_upsert (insere/atualiza uma única declaração @type, @cap, @node, @infer ou ?hole em ~60 tokens), axiom_graph_impact (calcula o cone reverso de dependentes afetados por mudança de contrato/hash) e axiom_graph_commit (persiste snapshot .l0/.ax atomicamente somente se 100% do grafo estiver provado).

- GBNF Escopada Estritamente Tipada e Sensível a Taint até o Nível do Operando: Reescrita de axiomc/gbnf_gen.py eliminando o curinga [^\n;]+. Cada opcode gera regras gramaticais exatas para a aridade e os tipos de seus operandos, listando exclusivamente registradores %0..%k e parâmetros em escopo compatíveis com o tipo esperado e bloqueando na própria máscara de logits qualquer passagem de registrador para CALL/SPAWN/PERSIST_* antes de um GATE.

- Verificação Incremental Passo a Passo & Poda Precoce de Ramos Mortos (axiom_step_check): Endpoint rápido no MCP/CLI para decodificação guiada por solver que verifica, a cada GUARD ou instrução parcial emitida, se o conjunto de hipóteses do caminho tornou-se UNSAT (ramo morto contraditório) ou se o orçamento estático (Calls, Latency, Tasks) já estourou, podando a geração antes de desperdiçar tokens.

- Entregáveis Previstos: AX-GRAPH-001 (Relatório Técnico Fase 15), AX-GRAPH-001A (Monorepo v1.3.0) e AX-GRAPH-001B (Snapshot Texto Puro v1.3.0).

- Critério de Aceite (DoD Fase 15): Atualização cirúrgica de 1 cápsula em um grafo de 50+ cápsulas re-verificando apenas os dependentes diretos em &lt; 5 ms via MCP; 100% de rejeição gramatical (máscara GBNF) de operandos com tipo incompatível ou taint não verificado; poda imediata de GUARD contraditório comprovada em teste automatizado.

- Status: CONCLUÍDA ✓ — Gap 22 fechado e validado empiricamente: workspace transacional Merkle-DAG em RAM (axiomc/graph_workspace.py) diferenciando BODY_ONLY_CHANGE (1/55 nós re-verificados, 54 pulados) vs CONTRACT_CHANGE (cone reverso 2/55, 53 pulados) com rollback atômico O(1) e commit .ax/.l0 fail-closed; GBNF escopada estritamente tipada sem curinga [^\n;]+ (axiomc/gbnf_gen.py) bloqueando tipos/aridade inválidos e vazamento de taint direto/transitivo em CALL antes de GATE; e poda precoce incremental (axiomc/step_checker.py, axiom step-check, MCP expandido para 21 ferramentas). Validado com 108/108 testes aprovados em 128,07s (0 warnings -Werror), Anti-Slop Evals 100% e showcase examples/graph_workspace/run_phase15_showcase.py. Entregáveis arquivados em AX-GRAPH-001, AX-GRAPH-001A e AX-GRAPH-001B. Próximo marco final: Fase 16 (v2.0.0 GA — AX-V2).

## Fase 16: Bytecode Binário L0 Real (De Bruijn), Paridade Total no axiom-native & Evals com LLMs Vivos (v2.0.0 GA — AX-V2)

- Fechamento do Gap 23 e Release v2.0.0 GA (Conforme AX-ADR-001 — ADR-001.7):

- Grafo Binário Canônico L0 v2 (AX0\x02 — Zero Texto L1 Embarcado): Substituição do wrapper textual atual em axiomc/ir.py e native/axiom_native.c por uma codificação binária determinística real em seções indexadas por De Bruijn (tabela de tipos, capacidades, contratos normalizados, instruções por opcode binário L2 e Merkle-DAG por nó), reduzindo o tamanho em disco/rede em ~65% e garantindo 100% de identidade bit-a-bit do hash #h_... entre axiomc (Python) e axiom-native (C11).

- Paridade Completa de Verificação e Multi-Backend no axiom-native: Incorporação em C11 puro Zero-Dependency dentro de native/axiom_native.c de: (1) normalização algébrica De Bruijn idêntica ao ir.py; (2) verificador aritmético linear/intervalar/bitvector exato em C11 (Fourier-Motzkin / Simplex inteiro + bit-blasting leve); (3) geradores reais completos de kernels WGSL e CUDA (eliminando os stubs da v1.0.0); e (4) emissor direto de código de máquina AArch64 (ARM64) ao lado de x86-64 ELF64 e WebAssembly 1.0, mantendo o binário compilado &lt; 150 KB e startup &lt; 5 ms.

- Benchmark Empírico Multi-LLM Vivo (evals/run_live_llm_evals.py): Evolução da suíte Anti-Slop para 25+ tarefas multi-domínio executando geração real ponta a ponta contra modelos vivos (via llama-server com GBNF escopada, Ollama local e adaptadores de API/MCP), medindo empiricamente pass@1, pass@2 (após 1 ciclo !AXIOM-DELTA v0.2), tokens totais consumidos (entrada + saída), latência de síntese e segurança contra reward-hacking em AXIOM-0 v2.0 vs Python 3 vs Rust.

- Entregáveis Previstos: AX-V2-001 (Relatório Fase 16 & Release v2.0.0 GA), AX-EVAL-002 (Relatório Empírico Multi-LLM Vivo), AX-V2-001A (Monorepo v2.0.0 GA) e AX-V2-001B (Snapshot Texto Puro v2.0.0 GA).

- Critério de Aceite (DoD Fase 16 / v2.0.0 GA): Paridade 100% de hash Merkle #h_... e resultados de execução entre axiomc e axiom-native em todos os perfis e backends (x86-64, AArch64, C11, Wasm 1.0, WGSL, CUDA); binário axiom-native &lt; 150 KB limpo sob ASan/UBSan/LSan; 100%+ da suíte acumulada de testes (115+ testes) verde com 0 warnings; relatório AX-EVAL-002 reproduzível comprovando superioridade estatística de pass@k e eficiência de tokens.

- Status: CONCLUÍDA & CONGELADA (RELEASE v2.0.0 GA) ✓ — Gap 23 fechado e todas as 16/16 fases concluídas e validadas empiricamente: formato binário puro L0 v2 (AX0\x02 reduzindo 55 cápsulas de 10.981 B para 6.509 B, -40,7%, zero texto L1 e interoperabilidade cruzada C11 &lt;-&gt; Python); compilador autônomo C11 axiom-native 2.0.0 (80.360 bytes / 78,48 KB stripped &lt; 150 KB, startup 1,784 ms &lt; 5 ms, hash Merkle #h_... 100% idêntico ao Python, verificador formal intervalar e de divisão por zero em C11 puro com 0 TEST:s, kernels WGSL e CUDA reais executáveis sem stubs); backend nativo direto zero-toolchain AArch64 (ARM64 Linux ELF64 EM_AARCH64=183 validado via readelf -h em Python e C11 + 22ª ferramenta MCP axiom_build_aarch64); e suíte multi-domínio de 25 tarefas AX-EVAL-002 (evals/run_live_llm_evals.py com 100,0% de captura estática, 100,0% pass@2, -70,1% tokens L2 vs Python 3 e -76,5% vs Rust). Validado com 116/116 testes automatizados aprovados em 142,46s (0 warnings -Werror, 0 erros/leaks ASan/UBSan/LSan) e 120 arquivos 100% em Inglês (Wheel PEP-427 axiom0-2.0.0). Entregáveis arquivados em AX-V2-001, AX-EVAL-002, AX-V2-001A e AX-V2-001B.

## 7. Marco de Encerramento Global — Release v2.0.0 General Availability (GA)

Com o fechamento empírico da Fase 16 (AX-V2-001), 100% das 16/16 Fases do Plano Mestre AX-PLAN-001 e todos os 23 Gaps arquiteturais e AI-First (Gaps 1–16 pré-v1.0 e Gaps 17–23 pós-v1.0 em AX-ADR-001) encontram-se formalmente encerrados, auditados e congelados na baseline AXIOM-0 v2.0.0 GA (120 arquivos 100% em Inglês, Dual Apache-2.0 / MIT, 116/116 testes verdes, 6 backends de silício/VM/GPU e 22 ferramentas MCP), pronta para deploy imediato no GitHub (axiom-lang/axiom0) e PyPI (pip install axiom0).

## 8. Auditoria Adversarial Conjunta Pós-v2.0.0 e Regras Invariantes de Engenharia (v5.1)

Antes de qualquer publicação externa da árvore v2.0.0, o monorepo (AX-V2-001A, SHA-256 ca801c9ec8ebc530b8e8676dec3256ba3c8652ef373a359c3e90a045f5610648) e o corpus documental foram submetidos a duas auditorias adversariais independentes: - 1. Auditoria Externa Muse (Meta): 73 achados catalogados (P0-01..P0-30, P1-01..P1-29, P2-01..P2-14). - 2. Pacote Versionado de Evidência Sandbox (AX-SEC-002A v1.1): Runner reprodutível redteam_v2_deep_audit.py + PoCs congelados e logs brutos (RT-01..RT-06), arquivado oficialmente no Google Drive.

## 8.1. Fluxo Git Real e Regra "Uma Fase = Um Artefato Revisável"

- Repositório Git Canônico: Inicializado na Fase 17 a partir da extração binária limpa verificada por SHA-256 de AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip, marcada com a tag imutável v2.0.0-quarantined-baseline.

- Entregáveis por Fase (F ∈ {17..25}): Nenhuma fase mistura mudanças de outra fase. Cada fase entrega obrigatoriamente:

- Tag Git v0.9.0-alpha.phase;

- Pacote .zip próprio (AX-PHASE-001A_v0.9.0-alpha_.zip) + git diff --stat e patch completo contra phase;

- Relatório técnico no Drive (AX-PHASE-001) listando exclusivamente os IDs que alega fechar, logs brutos de execução/sanitizers e o mapa ID -&gt; teste.

## 8.2. Aceite Não Auto-Certificável e Matriz Adversarial Congelada

- Banimento de "116/116": Contagens fixas da suíte legada estão abolidas como critério de aceite.

- Mapa ID -&gt; Teste Adversarial Congelado: Todos os PoCs P0-01..P0-30 e RT-01..RT-06 entram na Fase 17 em tests/adversarial/test_p0_regression_matrix.py falhando de forma demonstrável contra a baseline (@expectedFailure) e tornando-se bloqueadores perpétuos de CI na fase em que são corrigidos. É proibido remover ou enfraquecer qualquer teste adversarial sem ADR aprovado.

- Gate de Re-Auditoria Externa: O implementador só pode declarar uma fase como READY_FOR_REAUDIT. A transição para CLOSED_VERIFIED exige reexecução independente dos PoCs por auditor externo sobre o artefato da fase.

## 8.3. Versionamento Estrito de Formato Binário (AX0\x03)

- O novo Merkle-DAG de 256 bits adota magic header AX0\x03 (0x41 0x58 0x30 0x03), identificadores #h3_&lt;32hex&gt;, cache AX_CACHE_V3 e pacotes #pkg3_&lt;32hex&gt;, acompanhados de vetores dourados byte-a-byte em tests/golden/l0v3/.

- Artefatos legados (AX0\x01, AX0\x02, #h_&lt;12hex&gt;, cache/registry antigos e .axtape.json sem assinatura) são rejeitados explicitamente com LegacyFormatUnsupportedError (zero fallback ou reinterpretação silenciosa).

## 8.4. Gestão de Chaves, Raiz de Confiança e Pinning de Dependências

- Dependências Pinadas por Hash (requirements.lock com --require-hashes): z3-solver==4.13.4.0 (obrigatório), cryptography==44.0.0 (Ed25519 RFC 8032, X.509 mTLS, HMAC-SHA256) e tiktoken==0.8.0 (exclusivo para evals/ na Fase 25). axiom-native permanece offline e não implementa rede nem criptografia caseira.

- Ciclo de Vida de Chaves: trust_roots.json controlado pelo operador/Arquiteto fora do alcance do MCP mapeando did:key (Ed25519) para papéis (architect, publisher, recorder) e janelas de validade; chaves privadas em 0600 (O_NOFOLLOW, encriptadas em repouso com AES-256-GCM via passphrase ou injetadas em CI); segredo local cache_hmac.key (0600) por UID para manifestos do cache; CA privada dedicada do cluster Swarm emitindo certificados mTLS de curta duração (TTL &lt;= 24h); e lista de revogação assinada monotônica revocations.json (revoked_dids, revoked_ucan_jtis, revoked_cert_serials).

## 8.5. Declaração Explícita de Fora de Escopo da Série 0.9.x

Declarado obrigatoriamente em README.md, spec/SPEC_v0.9.md e no preprint: - 1. A AXIOM-0 0.9.x não substitui Python, Rust ou C++ para software geral (CRUD, web, CLIs, parsers gerais, ETL); é uma DSL/IR experimental para cápsulas críticas verificáveis por contrato e delegação controlada Arquiteto-&gt;Worker. - 2. Estão fora de escopo da 0.9.x: debugger interativo, REPL, biblioteca padrão ampla (stdlib), I/O geral próprio (todo I/O ocorre no host via @extern/@cap), e canais laterais físicos/microarquiteturais (timing, cache, consumo de energia). - 3. aarch64, wgsl e cuda permanecem em experimental/ fora de qualquer claim de produção a menos que executados de verdade (qemu-aarch64/naga/nvcc) e aprovados no fuzzing diferencial contra o Oráculo Semântico.

## 8.6. Trava de Escopo FUBU e Congelamento Estrito da ISA (AX-ADR-002)

- Zero Novos Opcodes (Fases 18 a 32): A tabela de opcodes está estritamente congelada. Qualquer abstração nova opera como tipo algébrico, contrato, metadado fora da banda ou biblioteca de cápsulas verificadas, eliminando inflação de superfície sintática para o LLM.

- Separação de Trilhas (Segurança Primeiro, Cognição em Seguida): As Fases 18 a 25 fecham 100% dos achados adversariais P0/P1/P2/RT rumo ao marco v0.9.0-alpha sem atraso; as Fases 30 a 32 constroem a Camada Cognitiva v0.10 sobre a base já auditada — e, antes delas, as corretivas 26–29 (pós-ciclo) restauram a fidelidade de tier e a exigência de propriedade no fuzz.

- Checksums de Transporte pelo Compilador, Nunca nos Logits do LLM: Em conformidade com o ADR-002.1, o LLM gera registradores SSA semânticos (%net_payout) e delimitadores estruturais fechados por linha (RT-02), mas nunca calcula hashes aritméticos na superfície L1; digests SHA-256 por declaração/contexto são computados exclusivamente pelo compilador em !AXIOM-CONTEXT e AX0\x03.

## 9. Matriz de Rastreabilidade Total (79 Achados -&gt; Fases 17 a 25)

| Fase | Codinome | IDs Alocados | Entregável Central & Mudança v5.1 |
| --- | --- | --- | --- |
| Fase 17 | AX-TRUTH | P0-28, P0-29 (parcial), P0-30 (quarentena), P1-20..P1-22, P1-24..P1-26, P1-28, P1-29, P2-11..P2-14, RT-06 | Bootstrap Git sobre AX-V2-001A limpo, rebaixamento 0.9.0-alpha, expurgo de claims + Fora de Escopo, sanitizers reais no CI, matriz P0 congelada (@expectedFailure) e publicação antecipada do oráculo spec/SPEC_v0.9_Semantic_Draft.md. |
| Fase 18 | AX-PARSE-SAFE | P2-01/RT-01 (RCE/DoS sympify), RT-02, P0-27 (morte de L2), P1-03 (Py), P1-04, P1-06, P2-05, P2-06 | Decisões finais de linguagem (SSA nomeado adotado e L2 extinto definitivamente), remoção 100% de sympy.sympify/eval via construtor AST whitelisted; aplica orçamento anti-DoS (256 KB fonte, linha 4096 B, profundidade AST 32, 128 conjunções); exige operandos balanceados por opcode; impõe validate_wellformed_ast pós-L1 e pós-L0 (proibindo símbolos/tipos indefinidos e declarações duplicadas); e fecha step_checker.py contra \\n e SMTUnknownError. |
| Fase 19 | AX-SOUND-SMT | P0-03..P0-06, P1-01, P1-02, P1-05, P2-02 | Semântica única Z3 QF_BV (BitVec(64) / BitVec(128) p/ Decimal), z3-solver obrigatório, timeout 2s/5s -&gt; UNKNOWN_TIMEOUT fail-closed, DECREASES: em loops/recursão, Assume-Guarantee estrito, fim de provas vácuas, vereditos honestos por tier e gate em emit-*. |
| Gate 19.5 — CLOSED_VERIFIED ✓ (Slice 1 da Fase 20 Liberado) | AX-GATE-REAUDIT | Fases 17, 18, 19 + Quarentena Docs Públicos | Re-auditoria externa formal das Fases 17, 18 e 19 a partir dos .zip no Drive (incluindo verificação do tamanho ~1,2 MB vs 371 KB da baseline) para promoção de READY_FOR_REAUDIT para CLOSED_VERIFIED + carimbo de quarentena na Página 1 dos 5 documentos públicos (AX-DOC-001..003, AX-PAPER-001, AX-LAUNCH-001). Bloqueia a abertura da Fase 20. |
| Fase 20 | AX-TAINT-CAP | P0-08..P0-12, P1-11, P1-12, P1-15 | Taint estrutural e interprocedural completo, GATE e @cap governados por policy.axpolicy.json assinado pelo Arquiteto, log !AXIOM-DECLASSIFY-AUDIT, @cap fail-closed sem handler e modelo formal de canais implícitos (PC-Taint dentro vs. timing/terminação fora). [Re-auditoria Carbon Rodada 2 — 13/12/2026: REPROVADA / REJECTED_WITH_BLOCKERS — Fechados: P0-11, P1-11, P1-12; Abertos com PoCs executáveis: P0-08 (PRE-masking/intervalos degenerados), P0-08b (min vs max + SEND/RECV + CALL/HOLE), P0-09 (nó standalone), P0-10 (4 divergências GBNF), P0-12 (MCP allow_unsigned/trusted_pubkeys/cache poisoning + Graph/Registry + CLI emit-c), P1-15 (HOLE sob PC-taint) e ADR-002.2 (GUARD Escalated + Union smuggling) + falha solo test_phase3::test_03 (6.13ms &gt;= 5.0ms); Fase 21 segue bloqueada.] |
| Fase 21 | AX-MERKLE-SEC | P0-13..P0-17, P1-09, P1-10, P1-14 | Formato AX0\\x03 (#h3_&lt;32hex&gt;) com rejeição de legado e vetores dourados, Merkle-DAG 256-bit sobre fecho transitivo sem colisão de strings, cache ~/.cache/axiom0/v3 (0700, O_NOFOLLOW, HMAC pós-prova) e Registry assinado Ed25519 com trust_roots.json/revocations.json. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada 2026-12-14 sobre 65d479f; veredito arquivado em auditoria-fase21.] |
| Fase 22 | AX-NATIVE-SAFE | P0-01, P0-02, P0-07, P1-03 (C11), P1-07, P1-08, P1-13, P2-03, P2-04, P2-07, RT-03..RT-05 | Publicação e teste por linha de native-subset-matrix.md com rejeição explícita rc=2 (UNSUPPORTED_IN_NATIVE_SUBSET), buffers dinâmicos ax_buf_t, __int128 saturado sem UB, limite de recursão, @cap C11, verificador intervalar 100% fail-closed (INTERVAL_VERIFIED) e fuzzing ASan/UBSan no CI. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 71eab72 (rodada 1 rejeitada com 2 bloqueadores, ambos fechados); vereditos arquivados em auditoria-fase22.] |
| Fase 23 | AX-BACKEND-PARITY | P0-18..P0-20, P1-16, P1-19, P2-08 | Guardas de overflow Int64/DDIV em Wasm e x86_64, validação estrita de aridade sem OOB, interpretador semantic_oracle.py + fuzzing diferencial 4-vias (Oráculo === C11 === Wasm === x86_64) e bloqueio de graduação de experimental/ sem qemu/naga/nvcc + diferencial. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada em 2026-12-14 sobre 3d03410; veredito arquivado em auditoria-fase23.] |
| Fase 24 | AX-PROTO-ZERO-TRUST | P0-21..P0-25, P1-17, P1-18, P2-09, P2-10 | !AXIOM-MSG sobre mTLS 1.3 com timeouts/pool/rate-limit, axucan2. Ed25519 + anti-replay jti, .axtape.json assinado com SMT pré-replay, e axiom mcp com role_token Ed25519 (architect vs. worker), travessia anti-TOCTOU dir_fd + O_NOFOLLOW e modelo de ameaça stdio. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 794aeed (rodada 1 rejeitada com 1 bloqueador P0-25, fechado); vereditos arquivados em auditoria-fase24.] |
| Fase 25 | AX-EVAL-REAL | P0-26, P0-29 (congelamento), P0-30, P1-23, P1-27 | Congelamento final de spec/SPEC_v0.9.md + Primer auto-gerado, protocolo pré-registrado AX-EVAL-PROTO-001, conjunto held-out independente, baselines Python/Rust com esforço e retry equivalentes, custo BPE total faturável, logs JSONL brutos e revisão final do paper. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 8103b9c (297 testes OK, zero expected failures; rodada 1 rejeitada com 1 bloqueador P0-26, fechado; vereditos em docs/project/auditoria-fase25/AX-PHASE25-001_VEREDITO_PEER_R1.md e _R2.md). Ciclo de remediação Fases 17–25 encerrado; runs live/rustc/tiktoken seguem pendência de execução externa declarada.] |
| Fase 26 | AX-TIER-FIDELITY | F-01, F-03, N-01, N-02, N-03, N-04 + F-02 (guard mínimo, conclusão na 27) + varredura PROVED | Fidelidade de tier em todas as superfícies: varredura completa em `axiomc/` por status com `PROVED` (incl. `synth.py`, `swarm.py`, `net_swarm.py`, `lens.py`, CLI), MCP (check/build/graph_commit), graph, registry (`publish_status` qualificado, compatível), LSP e equivalência; agregado honesto, `UNKNOWN_TIMEOUT` inconclusivo, `proofs` só com obrigação SMT provada, `properties_checked` definido nesta fase. Guard mínimo `NO_OUTPUT_PROPERTY` entra nesta fase (sem janela de publicação de fuzz vazio). [Status: CLOSED_VERIFIED — independent re-audit passed on published HEAD 72d9a2960f06ae21e040cca13798c457bb50283f; F26 40 tests OK; make test 353 + 220 OK with no skips; F24+F26 54 OK under -W error::ResourceWarning; strict builds at SOURCE_DATE_EPOCH=0 and 1893456000 reproduced the committed sitemap byte-for-byte (SHA-256 895510de6317db26b56405ce206ed0b3ae2770686bb208abecd6efcc87c2e2aa). Verdict: docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. Phase 27 remains PLANNED.] |
| Fase 27 | AX-FUZZ-PROPERTY | F-02 | Fuzz exige propriedade na fonte (`smt_verifier`): sem POST/INV/regra de saída ⇒ `NO_OUTPUT_PROPERTY` (não-sucesso, fora de `ACCEPTED_VERDICTS`); amostras em campo próprio separadas das obrigações; registry não publica cápsula sem propriedade. `properties_checked` mantém a semântica definida na Fase 26 (não redefine). [Status: PLANNED — abre só após aprovação do dono da emenda.] |
| Fase 28 | AX-FIRST-CONTACT | F-04, F-05, F-07, F-08 | Primeiro contato e recibos legíveis: `./axiom` executável ou quickstart verificado em checkout limpo; recibo por tipo (Decimal com escala, Float64 número+bits, cru separado; `steps`/`LATENCY` rotulados pela métrica real); lista fechada dos 11 exemplos de domínio em SSA semântico (allowlist vazia declarada); mapa de versões no `README.md` com rótulos exatos e links testados. [Status: PLANNED — abre só após aprovação do dono da emenda.] |
| Fase 29 | AX-DIAGNOSTICS | F-06 | Diagnósticos LSP localizados: span real da cláusula responsável por classe (contrato/nomes/opcodes) com ranges numéricos fixados em fixture, código estável, witness estruturado, code actions nomeadas além do scaffold `REPAIR_HOLE`. [Status: PLANNED — abre só após aprovação do dono da emenda.] |

## 10. Especificação Detalhada das Fases 17 a 29 (v5.1 + corretivas pós-ciclo)

- Fase 17 (AX-TRUTH): Inicializa Git sobre o AX-V2-001A original (tag: v2.0.0-quarantined-baseline); rebaixa versão para 0.9.0-alpha; move aarch64/wgsl/cuda para axiomc/experimental/; corrige tel = {0} e chmod +x axiom; ativa -fsanitize=address,undefined -Werror reais no CI; redige spec/SPEC_v0.9_Semantic_Draft.md (oráculo formal de Int64, divisão truncada a zero, shifts, Decimal, floats sem NaN/Inf, taint, GATE, códigos 1001..1021 e limites); grava a seção Fora de Escopo no README.md; e congela tests/adversarial/test_p0_regression_matrix.py cobrindo todos os P0s e RTs. [Status: CONCLUÍDA — CLOSED_VERIFIED ✓ em AX-PHASE17-001 / tag v0.9.0-alpha.phase17]

- Fase 18 (AX-PARSE-SAFE): Congela sintaxe adotando registradores SSA nomeados (%[a-z][a-z0-9_]{0,31}) e removendo definitivamente o formato L2; elimina 100% de sympy.sympify/eval via construtor AST whitelisted; aplica orçamento anti-DoS (256 KB fonte, linha 4096 B, profundidade AST 32, 128 conjunções); exige operandos balanceados por opcode; impõe validate_wellformed_ast pós-L1 e pós-L0 (proibindo símbolos/tipos indefinidos e declarações duplicadas); e fecha step_checker.py contra \n e SMTUnknownError. Conforme ADR-002.1, os registradores SSA nomeados (%net_payout) ancoram a atenção semântica do LLM na superfície L1 (mantendo De Bruijn exclusivo do binário AX0\x03), com delimitadores fechados por linha e zero checksum aritmético exigido ao modelo. [Status: CONCLUÍDA — CLOSED_VERIFIED ✓ em AX-PHASE18-001 / tag v0.9.0-alpha.phase18]

- Fase 19 (AX-SOUND-SMT): Fixa z3-solver==4.13.4.0 obrigatório e Z3 QF_BV (BitVec(64) para Int64 com BVAddNoOverflow/BVSubNoOverflow/BVMulNoOverflow/BVSDiv + !(a==-2^63 && b==-1), e BitVec(128) escalado para Decimal&lt;0..6&gt;) como semântica única; define timeout 2.000 ms/obrigação e 5.000 ms/cápsula retornando UNKNOWN_TIMEOUT fail-closed; exige DECREASES: provado no Z3 para LOOP (Steps&gt;32) e auto-recursão sob SMT_PROVED; restringe Assume-Guarantee a callees PROVED em DAG acíclico; rejeita PRE insatisfatível, POST ausente e programa vazio; valida concretamente todo WITNESS contra PRE; separa vereditos (PROVED, FUZZ_BOUNDED_5K_OK com &gt;=1000 amostras válidas, RUNTIME_CHECKED_ONLY); e bloqueia todos os emit-* sem verificação aprovada. [Status: CONCLUÍDA — CLOSED_VERIFIED ✓ em AX-PHASE19-001 / tag v0.9.0-alpha.phase19]

- 3.5. Gate 19.5 (CLOSED_VERIFIED ✓): (a) Re-auditoria externa formal das Fases 17, 18 e 19 a partir dos arquivos .zip no Google Drive (incluindo verificação do tamanho ~1,2 MB vs 371 KB da baseline) para promoção de READY_FOR_REAUDIT para CLOSED_VERIFIED; e (b) aplicação obrigatória do banner/carimbo de quarentena (QUARANTINED PRE-RELEASE) na Página 1 dos 5 documentos públicos (AX-DOC-001, AX-DOC-002, AX-DOC-003, AX-PAPER-001, AX-LAUNCH-001). Requisitos cumpridos e verificados formalmente, liberando a execução da Fase 20 (Slice 1).

- Fase 20 (AX-TAINT-CAP): Parseia estruturalmente, expande aliases @type e rastreia campos de Record/Union; propaga taint interproceduralmente em RET/OUT:, CALL #node, ?hole, SPAWN, MAP, SEND/RECV e PERSIST_LOAD; exige policy.axpolicy.json assinado pelo Arquiteto para autorizar @cap e definir min_confidence_bps + required_bounds implicados pelo GATE no Z3 (mais anti-tautologia SAT(¬GATE_pred)); emite log !AXIOM-DECLASSIFY-AUDIT; falha fechado (1007) sem cap_handler; zera conf_bps sem logprobs reais; e bloqueia canais implícitos dentro do modelo (PC-Taint em GUARD/MATCH/WHILE, índice de slot, tamanho de slice/canal, tag de union e prompt) documentando timing/terminação/código de erro ao host como fora do modelo. Conforme ADR-002.2, padroniza abstenção epistémica tipada sem novos opcodes via RET Escalated(code) (AX_TAG_ESCALATED = 3) e padrão algébrico Union[Ok: T, Uncertain: #EscalationAsk] sempre que logprobs reais não estiverem disponíveis (conf_bps = 0) ou a incerteza exigir escalação estruturada ao Arquiteto/humano. Incremento v5.3: incluir explicitamente o vetor P0-08b (REQUIRE (val &gt;= 0 AND Conf&gt;=0.0) abaixo do piso de confiança declarado no @infer) como teste obrigatório da fase. [Status: REPROVADA (REJECTED_WITH_BLOCKERS) na re-auditoria externa de 13/12/2026 sobre AX-PHASE20-001B — devolvida com 18 PoCs de bypass e regressão em test_phase4_suite.py; IDs P0-08, P0-08b, P0-09, P0-10 (GBNF), P0-11, P0-12, P1-11, P1-12 (mock default), P1-15 e ADR-002.2 permanecem ABERTOS; binário .zip e pip --require-hashes permanecem NÃO VERIFICADOS neste sandbox offline.] [Rodada 2 (AX-PHASE20-002B, 13/12/2026): REPROVADA (REJECTED_WITH_BLOCKERS) — fechou P0-11, P1-11 e P1-12, mas permanecem ABERTOS P0-08, P0-08b, P0-09, P0-10 (GBNF), P0-12 (MCP/cache poisoning/Graph/Registry/CLI), P1-15 e ADR-002.2 com 25 novos PoCs executáveis + regressão de latência solo em test_phase3_suite.py::test_03 (6.13 ms &gt;= 5.0 ms); binário .zip AX-PHASE20-002A e pip --require-hashes permanecem NÃO VERIFICADOS neste sandbox offline. Fase 21 bloqueada.]

- Fase 21 (AX-MERKLE-SEC): Introduz AX0\x03 (#h3_&lt;32hex&gt;) com vetores dourados e rejeição explícita de AX0\x01/AX0\x02; calcula digests SHA-256 de 256 bits sobre o fecho transitivo de definições preservando literais string com prefixo de tamanho; migra cache para ~/.cache/axiom0/v3 (0700, O_NOFOLLOW, verificação formal + HMAC local antes de dlopen); empacota fecho transitivo completo no Registry com assinatura Ed25519 verificada contra trust_roots.json e revocations.json; e blinda o decoder AX0\x03 e o GraphWorkspace. Incrementos v5.3: (a) incluir a PoC de troca #a/#b (mesma chave de cache para comportamentos distintos) na matriz adversarial; (b) amarrar compute_fill_merkle_hash ao contrato completo do hole (PRE/POST/TEST), não apenas TARGET + BODY + RET; e (c) remover Latency&lt;= do hash canônico (metadado informativo fora de SPEC:) e elevar o digest publicado de 48 bits ([:12]) para &gt;= 128 bits ([:32]). [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada em 2026-12-14 sobre 65d479f (242 testes OK, fuzz exaustivo do decoder sem bypass; veredito em docs/project/auditoria-fase21/AX-PHASE21-001_VEREDITO_PEER.md). Fase 22 liberada.]

- Fase 22 (AX-NATIVE-SAFE): Publica native-subset-matrix.md e test_native_subset_matrix.py, rejeitando com rc=2 (UNSUPPORTED_IN_NATIVE_SUBSET) qualquer construção fora do subconjunto C11 (Native_Approved ⊆ Z3_Proved); rejeita NUL, UTF-8 inválido, truncamentos, ERANGE e identificadores inválidos; usa buffers dinâmicos ax_buf_t, __int128 saturado sem UB, limite de pilha depth&lt;=64 e detecção de ciclos; valida @cap C11; reprova qualquer POST:/INV: não decidido pelo intervalo (INTERVAL_VERIFIED); e roda &gt;=5.000 vetores de fuzzing ASan/UBSan no CI. Regra dura v5.3: axiom-native check nunca imprime PROVED fora da paridade bit-precisa; qualquer construto não suportado devolve obrigatoriamente rc=2 (UNSUPPORTED). [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 71eab72 (259 testes OK; vereditos em docs/project/auditoria-fase22/AX-PHASE22-001_VEREDITO_PEER_R1.md e AX-PHASE22-001_VEREDITO_PEER_R2.md). Fase 23 liberada.]

- Fase 23 (AX-BACKEND-PARITY): Adiciona guardas de overflow Int64/DDIV em codegen_wasm.py e codegen_x86_64.py e validação estrita de aridade sem OOB; constrói axiomc/semantic_oracle.py a partir da Spec da Fase 17; executa fuzzing diferencial 4-vias (Oráculo === C11 === Wasm [Node+VM] === x86_64) em &gt;1.000 casos extremos + &gt;=2.000 programas/entradas geradas; e mantém aarch64/wgsl/cuda em experimental/ até execução real (qemu-aarch64/naga/nvcc) + aprovação diferencial. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada em 2026-12-14 sobre 3d03410 (265 testes OK; veredito em docs/project/auditoria-fase23/AX-PHASE23-001_VEREDITO_PEER.md). Fase 24 liberada.]

- Fase 24 (AX-PROTO-ZERO-TRUST): Coloca !AXIOM-MSG sobre mTLS 1.3 com timeouts, pool de threads e rate-limit; substitui axucan1. por axucan2. Ed25519 com jti anti-replay e orçamento completo (Calls locais/remotas, Mem, Steps); exige assinatura Ed25519, &gt;=1 backend real e prova SMT em .axtape.json; e blinda axiom mcp com role_token Ed25519 (architect vs. worker), travessia anti-TOCTOU dir_fd + O_NOFOLLOW e modelo explícito de ameaça stdio. Incremento v5.3: emitir artefato verificável de prova (SMT-LIB / contraexemplo + digest do verificador) nas respostas MCP e do protocolo, em vez de depender apenas da string PROVED. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 794aeed (279 testes OK; vereditos em docs/project/auditoria-fase24/AX-PHASE24-001_VEREDITO_PEER_R2.md). Fase 25 liberada.]

- Fase 25 (AX-EVAL-REAL): Congela spec/SPEC_v0.9.md e AXIOM_PRIMER.txt auto-gerado; isola o teste interno de falhas sem rótulo pass@k; pré-registra AX-EVAL-PROTO-001 com conjunto held-out independente; executa LLMs reais (N&gt;=5 seeds) contra python3 e rustc reais com esforço e retry equivalentes; contabiliza custo total BPE faturável (tiktoken/HF); publica todos os logs JSONL brutos; e atualiza AX-PAPER-001 (com BibTeX completo e seção de limitações/fora de escopo) antes de qualquer liberação pública. Conforme ADR-002.2, mede obrigatoriamente o Custo Cognitivo Total do Loop em tokens BPE reais (Primer + Briefing + Scoped_GBNF + todas as tentativas + relatórios !AXIOM-DELTA) e não apenas o tamanho estático da cápsula final. Incremento v5.3: consolidar no AX-ADR-002 os registradores nomeados como forma canônica nos manuais, primer e GBNF (aposentando %0..%k como ensino padrão) e manter experimental/ (aarch64, wgsl, cuda, Lens, CEGIS e registry) estritamente fora de qualquer claim de GA. [Status: CLOSED_VERIFIED ✓ — peer re-audit aprovada na rodada 2 em 2026-12-14 sobre 8103b9c (297 testes OK; vereditos em docs/project/auditoria-fase25/AX-PHASE25-001_VEREDITO_PEER_R1.md e _R2.md). Ciclo Fases 17–25 encerrado.]

- Fase 26 (AX-TIER-FIDELITY — fidelidade de tier em todas as superfícies + varredura PROVED completa): cobre F-01, F-03, N-01, N-02, N-03, N-04 e a extensão de cobertura dos pareceres pós-roadmap (síntese/swarm/build/proofs), com este escopo fechado. (a) Varredura `PROVED` recursiva (`axiomc/**` + backend C): inventário atual de literais de status contendo `PROVED` — agregado do CLI (`cli.py`, já gated em `all == PROVED`, manter), `EQUIV_PROVED` (`smt_verifier.py` + eco no CLI), `SYNTHESIZED_PROVED` (`axiomc/synth.py` + gate no CLI), `OPEN_PROVED`/`APPLIED_PROVED` (`axiomc/graph_workspace.py`), `PROVED`/`ALL_GATES_PROVED` (`axiomc/swarm.py:129`, `axiomc/net_swarm.py:560`, hoje via `is_accepted_verdict` que aceita tier fraco), badges de `axiomc/lens.py` (gated em `status == PROVED`, verificar cada sítio), agregado do MCP (`mcp_server.py`). Aceite: cada ocorrência ou é SMT-gated (só emite com prova SMT concluída) ou é renomeada; teste automatizado varre recursivamente `axiomc/**` (inclui `experimental/` e `data/`), os geradores/backends emissores de status ou recibos (`codegen_*.py`, `gbnf_gen.py`, `lens.py`, `synth.py`, `swarm.py`, `net_swarm.py`, `cli.py`, `mcp_server.py`, `graph_workspace.py`, `registry.py`, `lsp_server.py`) e o backend C (`native/axiom_native.c` + cópia `axiomc/data/axiom_native.c`), classificando cada ocorrência como (i) status emitido, (ii) token de tier solicitado/declarado ou (iii) nome de stage de erro; a allowlist é por ocorrência/contexto (arquivo:contexto + justificativa), não lista de strings únicas — hoje os hits no C/data são só tokens de tier (ii) — e ocorrência nova fora do inventário reprova o gate. (b) `synth.py`: `SYNTHESIZED_PROVED` somente quando a cápsula sintetizada obtém `PROVED` do verificador SMT; síntese sustentada só por análise estática retorna `SYNTHESIZED_STATIC_ONLY` (aceite: cápsula sem holes com POST falso ⇒ não-`SYNTHESIZED_PROVED`; CEGIS com holes e POST provado ⇒ `SYNTHESIZED_PROVED`). (c) swarm: records de tentativa registram o `status` real do verificador (`PROVED`, `FUZZ_BOUNDED_5K_OK` ou `RUNTIME_CHECKED_ONLY`) e o stagefixo `ALL_GATES_PASSED` substitui `ALL_GATES_PROVED` (aceite: fill resolvido em tier fraco registra o tier real, nunca `PROVED`/`ALL_GATES_PROVED`). (d) `properties_checked` é definido nesta fase (não na 27): por cápsula e no agregado, é o número de cláusulas de propriedade de saída efetivamente avaliadas — `|POST| + |INV avaliados| + |regras do tipo de saída|`; `properties_instrumented` (campo separado) conta os predicados compilados como assertivas/guardas emitidas para aquela cápsula; no SMT `properties_checked` conta as obrigações dessas classes descarregadas pelo prover; no fuzz conta as cláusulas avaliadas por amostra; no runtime `properties_checked` conta somente assertivas executadas em run observado (0 em check/open/commit/build sem invocação, com `properties_instrumented` informando o compilado) — compilação nunca conta como avaliação. Conjunto contado declarado por tier: SMT/fuzz avaliam POST+INV+regras do tipo de saída; runtime instrumenta apenas os predicados POST compilados como assertivas. Contadores são reportados por garantia (`assurance_kind`) e por cápsula em campos separados (`obligations_checked` SMT, `samples_checked` fuzz, `properties_checked` runtime/avaliados) — proibido somar unidades distintas num único inteiro comparável no agregado. `assurance_kind` tem valores fechados: `formal` (SMT), `bounded_sampling` (fuzz), `runtime_check` (runtime). A Fase 27 não redefine este campo. (d2) Guard mínimo F-02 nesta fase (B-01): antes de qualquer aceitação/publicação, cápsula `FUZZ_BOUNDED` sem propriedade de saída (`POST` + `INV` + regras do OUT todos vazios) é recusada com `NO_OUTPUT_PROPERTY` (stage `FUZZ_NO_OUTPUT_PROPERTY`, fora de `ACCEPTED_VERDICTS`) em API, CLI, MCP, graph e Registry; `publish` recusado e consumidor legado nunca lê sucesso para esse caso (nenhum `PUBLISHED`/`BUILT`-como-garantia/`OPEN_*` de sucesso). A Fase 27 herda guard, status e campos sem redefini-los e completa a semântica F-02. (e) F-01: `axiom_check` (e tools de build do MCP) preservam `status`, `tier`, `assurance_kind` e `properties_checked` por cápsula; agregado segue a regra homogêneo/misto fechada: todas `formal` ⇒ `PROVED`; todas `bounded_sampling` aceitas ⇒ `VERIFIED_FUZZ_BOUNDED`; todas `runtime_check` com `properties_checked > 0` observado em todas ⇒ `VERIFIED_RUNTIME_CHECKED`; todas `runtime_check` sem execução avaliada (`properties_checked == 0`, só instrumentadas) ⇒ `RUNTIME_GUARDED` (estado sem verificação — nunca "verificado"); mais de uma garantia distinta entre aceitas ⇒ `VERIFIED_MIXED_TIERS` (inclui o caso misto SMT+runtime na mesma chamada, com records distintos por cápsula). Lote homogêneo nunca é "mixed". (e2) Regra de lote (norma): status por cápsula sempre preservado nos records; qualquer item recusado (`REJECTED`/`NO_OUTPUT_PROPERTY`) torna o agregado `PARTIAL_REJECTED` e qualquer item inconclusivo (`UNKNOWN_TIMEOUT`) torna `INCONCLUSIVE_PARTIAL` (precedência: `PARTIAL_REJECTED` &gt; `INCONCLUSIVE_PARTIAL` &gt; agregados homogêneo/misto de sucesso) — proibido selecionar só a cápsula formal e responder `PROVED`; a cápsula afetada nunca é publicada e o publish de lote contendo item recusado/inconclusivo é recusado como um todo. Aceite inclui dois lotes adversariais: SMT válido + fuzz sem propriedade ⇒ agregado `PARTIAL_REJECTED` com `NO_OUTPUT_PROPERTY` na cápsula fuzz; SMT válido + `UNKNOWN_TIMEOUT` (sondagem) ⇒ agregado `INCONCLUSIVE_PARTIAL` com `UNKNOWN_TIMEOUT` preservado na cápsula — nos dois, top-level não é sucesso. (f) F-03: `UNKNOWN_TIMEOUT` é preservado com status exato `UNKNOWN_TIMEOUT` e stage exato `SMT_TIMEOUT_FAIL_CLOSED`, ausente de `ACCEPTED_VERDICTS` e sem produzir sucesso em nenhuma superfície — CLI, MCP, graph, build tools e Registry reportam `UNKNOWN_TIMEOUT` (publish/build recusam; nenhum `PUBLISHED_*`/`PROVED`/`BUILT`-como-garantia); evidência por sondagem sintética do adaptador é aceita como prova de mapeamento, sem alegar timeout real do solver. (g) N-01 + graph_commit: `OPEN_PROVED` só se todos os nós são SMT-`PROVED`; homogêneos não-formais aceitos ⇒ `OPEN_VERIFIED_FUZZ_BOUNDED` (fuzz) ou, para runtime, `OPEN_RUNTIME_GUARDED` sem run avaliado / `OPEN_VERIFIED_RUNTIME_CHECKED` só com `properties_checked > 0` em todos os nós; heterogêneos aceitos ⇒ `OPEN_VERIFIED_MIXED_TIERS`; rejeitados ⇒ `OPEN_WITH_ERRORS`; upsert retorna `APPLIED_PROVED` só para nó SMT-`PROVED`, senão `APPLIED_FUZZ_BOUNDED`/`APPLIED_RUNTIME_CHECKED` conforme o tier do nó. Decisão graph_commit: o commit não recusa tier fraco — grava com garantia explícita: resposta carrega `assurance_kind` por nó, `properties_checked` do workspace e `assurances_present` (conjunto ordenado alfabeticamente das garantias presentes) + `aggregate_status` pela regra homogêneo/misto acima + `properties_instrumented`/`properties_checked` do workspace (0 no commit sem execução observada); fuzz e runtime não são ordenados entre si — não existe "tier mais fraco"; a descrição da tool é corrigida (removido "Verify 100% proved workspace integrity"; teste reprova a substring `100% proved` na descrição). Cápsula runtime com POST falso commita como `runtime_check` declarado, nunca como provada. (h) Build tools MCP (`axiom_build_wasm`, `axiom_build_x86_64`, `axiom_build_aarch64`, `axiom_run_wasm`): sucesso de compilação (`BUILT`) separado da verificação — a resposta carrega `verification_status` agregado honesto, `assurance_kind` e records por cápsula; build de runtime com POST falso retorna `BUILT` com `verification_status=RUNTIME_CHECKED_ONLY` e `assurance_kind=runtime_check` (nenhum campo com `PROVED`). (i) `proofs`: o array `proofs[]` contém somente obrigações SMT efetivamente provadas e codificadas: o `smt2` de cada entrada codifica PRE e a obrigação correspondente (POST/INV/regra de saída) com asserts da obrigação, é reexecutável pelo auditor (z3 aceita o script) e tem `smt2_sha256` conferido sobre os bytes exatos (controle SMT válido no aceite); saída sem assert/obrigação é rejeitada ou movida a `verification_artifacts` com `proved=false` — status interno `PROVED` não valida o payload e digest de script vazio/sem-obrigação não é evidência; para tiers não-SMT, `proofs` fica vazio para aquela cápsula e qualquer script exportado vai para `verification_artifacts[]` com `proved=false` e `kind=obligation_script_unproved`. (j) N-02: equivalência por fuzz retorna o status fechado `EQUIV_FUZZ_BOUNDED` (com `samples_checked` e `properties_checked`), via API e via tool MCP `axiom_equiv`; `EQUIV_PROVED` fica reservado à equivalência SMT — incluindo nós declarados `RUNTIME_CHECKED`, cuja equivalência é provada por SMT como relação entre saídas (engine Z3-QF_BV; o nome refere-se à igualdade provada, não ao tier declarado dos nós; documentado também na docstring de `verify_equivalence`). (k) N-03/D — compatibilidade de `PUBLISHED`: registry/CLI/MCP ganham `publish_status` com valores fechados `PUBLISHED_SMT_PROVED`, `PUBLISHED_FUZZ_BOUNDED`, `PUBLISHED_RUNTIME_GUARDED` (runtime só instrumentado, sem run avaliado) e `PUBLISHED_RUNTIME_CHECKED` (runtime com `properties_checked > 0` observado) e `assurance_kind`; o campo legado `status="PUBLISHED"` é mantido por compatibilidade nesta fase, com depreciação declarada no relatório da fase (remoção só em mudança versionada futura); CLI/MCP exibem `publish_status` como status primário ao usuário. Aceite: consumidor legado (lê `status`) e consumidor novo (lê `publish_status` exato) funcionam na API Registry, no CLI e no MCP nos três tiers; asserts legados existentes não são reescritos para os nomes novos. O teste afirma que o campo legado `status="PUBLISHED"` significa somente "publicado", nunca "verificado", com cliente antigo e novo lendo o mesmo pacote nos três tiers. (l) N-04: LSP emite diagnóstico informativo (tier + `assurance_kind` + `properties_checked`) para cápsula runtime/fuzz aceita, com aviso específico quando `properties_checked == 0`. (m) Higiene: fechar os sockets do teste mTLS em `tests/adversarial/test_phase24_zero_trust_suite.py` eliminando o `ResourceWarning` de `SSLSocket` (subentrega separada e não-mascarável: resultado reportado em coluna própria no relatório da fase, nunca somado nem escondido no resultado de tiers; aceite próprio: a suíte F24 roda sem esse warning). Arquivos prováveis: `axiomc/mcp_server.py`, `axiomc/graph_workspace.py`, `axiomc/smt_verifier.py` (equivalência), `axiomc/synth.py`, `axiomc/swarm.py`, `axiomc/net_swarm.py`, `axiomc/lens.py`, `axiomc/registry.py`, `axiomc/lsp_server.py`, `axiomc/cli.py` (só ecos de status), suíte F24 (higiene). Regressões exigidas: suíte nova por adaptador atravessando cápsula runtime com POST falso, fuzz-com-propriedade e controle SMT-`PROVED` (incl. agregado misto, os dois lotes adversariais do subitem (e2), as três superfícies graph_commit/build/proofs e o PoC do guard F-02 — fuzz sem propriedade recusado nas cinco superfícies (API, CLI, MCP, graph, Registry), com controles positivos fuzz-com-propriedade e SMT aceitos), teste de varredura `PROVED`, matriz congelada e suíte completa verdes. Fora de escopo: completar a semântica F-02 além do guard mínimo (Fase 27 herda guard/status/campos sem redefini-los), spans/códigos LSP detalhados (Fase 29), recibos/exemplos (Fase 28), remover o campo legado `status` (depreciação registrada, remoção futura versionada). Sem janela insegura (B-01): com o guard mínimo do subitem (d2) nesta fase, fuzz sem propriedade é recusado nas cinco superfícies desde a Fase 26 — não há intervalo de aceitação/publicação a bloquear por gate de promoção. A Fase 27 herda guard, status `NO_OUTPUT_PROPERTY` e campos sem redefini-los. Gate (integral): entrega `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` somente após re-auditoria externa independente reexecutar os PoCs F-01/F-03/N-01–N-04 e F-02 (guard mínimo nas cinco superfícies: API, CLI, MCP, graph, Registry, com controles positivos fuzz-com-propriedade e SMT), a varredura `PROVED` e as três superfícies graph_commit/build/proofs sobre o HEAD exato declarado, em ambiente com Z3 presente (matriz SMT), gcc presente (build tools nativos) e Node presente ou skip explícito apenas do teste JS do playground com ID registrado no parecer; toda contagem de skips é reportada numericamente e "suíte verde com skip" nunca é resumida como execução de todos os testes.

- Fase 27 (AX-FUZZ-PROPERTY — fuzz exige propriedade de saída): cobre F-02 na fonte (`axiomc/smt_verifier.py`, `_run_fuzz_tier_verification`), não nos consumidores. Escopo fechado: herda o guard mínimo nascido na Fase 26 (item 10, subitem d2) sem redefini-lo — `FUZZ_BOUNDED` sem `POST:`/`INV:`/regra de tipo de saída segue recusado com o mesmo status fechado `NO_OUTPUT_PROPERTY` (stage `FUZZ_NO_OUTPUT_PROPERTY`), fora de `ACCEPTED_VERDICTS`, nas cinco superfícies desde a Fase 26; `obligations_checked` passa a contar somente obrigações reais de propriedade (0 nesse caso) e a contagem de amostras vai para o campo próprio `samples_checked`; o campo `properties_checked` mantém a semântica definida na Fase 26 (contagem de cláusulas de saída avaliadas — nesta fase ele é 0 exatamente quando `NO_OUTPUT_PROPERTY` dispara, e &gt; 0 nos casos aceitos) e não é redefinido aqui; o registry recusa publicar cápsula `NO_OUTPUT_PROPERTY` (`RegistryVerificationError`, sem `publish_status`). Aceite executável: o PoC F-02 (identidade `FUZZ_BOUNDED`, PRE ampla, nenhuma propriedade — hoje `FUZZ_BOUNDED_5K_OK` com 5000 amostras) ⇒ `NO_OUTPUT_PROPERTY` via API, CLI `check --json` e MCP; fuzz com propriedade (POST, INV ou regra do OUT) segue `FUZZ_BOUNDED_5K_OK` com `properties_checked > 0` e `samples_checked >= 1000`; amostragem insuficiente segue `REJECTED`; `publish` sem propriedade é recusado e com propriedade publica como `PUBLISHED_FUZZ_BOUNDED` (campo da Fase 26). Arquivos prováveis: `axiomc/smt_verifier.py` (fonte), `axiomc/registry.py` (recusa), exposição de `samples_checked` em MCP/CLI. Regressões exigidas: PoCs F-02 nas três superfícies, fuzz-com-propriedade verde nas três formas de propriedade, suíte completa verde. Fora de escopo: tiers `SMT_PROVED`/`RUNTIME_CHECKED` — runtime sem POST segue `RUNTIME_CHECKED_ONLY` (decisão de produto declarada no relatório fonte §4; nada provado é afirmado); nome/status da equivalência (Fase 26/N-02); amostragem como técnica (segue válida com propriedade). Dependência: entrega após a Fase 26 (o aceite de publicação usa o `publish_status` dela; guard/status herdados do item 10 sem redefinição). Gate (integral): entrega `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` somente após re-auditoria externa independente reexecutar os PoCs F-02 (API, CLI, MCP, registry) sobre o HEAD exato declarado, em ambiente com Z3 presente e gcc presente onde usado, Node presente ou skip explícito apenas do teste JS do playground com ID registrado no parecer; toda contagem de skips é reportada numericamente e "suíte verde com skip" nunca é resumida como execução de todos os testes. [Status: CLOSED_VERIFIED — entregue em 24abd7e95567764ebd880d17c78b354cded1df7a e aprovado por reauditoria peer independente (veredito em docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md): guard F-02 (NO_OUTPUT_PROPERTY) precede o PRE vacuoso na fonte, `obligations_checked` conta somente obrigações reais de propriedade, `properties_checked` conta cláusulas efetivamente avaliadas; matriz de aceite (API/CLI/MCP/graph/registry, três formas de propriedade) reexecutada pelo peer. Fase 26 `CLOSED_VERIFIED` herdada sem redefinição; Fase 28 PLANNED.]

- Fase 28 (AX-FIRST-CONTACT — primeiro contato e recibos legíveis): cobre F-04, F-05, F-07, F-08. Escopo fechado: F-04 — `./axiom` executável no Git: o critério é o modo `100755` no índice (decisão fechada nesta emenda; o quickstart continua `./axiom …`), verificado executando o primeiro comando do README em checkout limpo (hoje modo `100644` ⇒ Permission denied). F-05 — recibo de execução formatado pelo tipo declarado do nó (`axiomc/telemetry.py`, com o `out_type`/escala do nó encadeados pelos chamadores CLI/MCP/cache): `Decimal<2>` exibe `value=12.35` com a escala declarada e o cru em campo separado `raw=1235`; `Float64` exibe `value=4.5` e `raw=<bits>` separados; `Int64` mantém `value == raw`; o campo `steps=` é renomeado para `fuel=<executado>/<orçamento>` (métrica real) e o escopo de `LATENCY` é documentado no recibo/help como wall-clock do invoke (aceite conferindo os recibos das quatro cápsulas de perfil @core/@systems/@finance/@tensor). F-07 — lista fechada de exemplos de domínio sujeitos ao teste de SSA semântico (11 arquivos, nenhum isento): `examples/async_streams_persist/lru_counter_service.ax`, `examples/async_streams_persist/stream_pipeline.ax`, `examples/capability_ffi_sqlite/ledger_ffi.ax`, `examples/distributed_swarm_replay/shared_fee_lib.ax`, `examples/multitheory_synth/hybrid_pipeline.ax`, `examples/numeric_fuel_domains/finance_settlement.ax`, `examples/numeric_fuel_domains/fuel_accumulator.ax`, `examples/numeric_fuel_domains/packet_header.ax`, `examples/numeric_fuel_domains/tensor_norm.ax`, `examples/structured_data_infer/invoice_pipeline.ax`, `examples/zero_trust_swarm/escrow_architect.ax`. Allowlist declarada: vazia — nenhum exemplo de domínio pode ensinar registradores numéricos `%<d>`; teste automatizado varre exatamente estas 11 paths (lista duplicada no teste) fora de literais string; exceção futura só entra por emenda simultânea à lista + justificativa registrada. F-08 — mapa de versões na primeira página do repositório (`README.md`), em subseção própria "Versions at a glance" logo após os badges de status e antes do quickstart, com os rótulos exatos `Syntax: !AXIOM v0.1`, `Specification: SPEC v0.9` (link relativo para `spec/SPEC_v0.9.md`), `Package: 0.9.0-alpha` (`0.9.0a0`) e o caminho em três passos (escrever cápsula → pedir checagem → interpretar o resultado), antes de qualquer lista de opcodes; teste verifica que todo link relativo da subseção resolve para arquivo existente. Arquivos prováveis: modo Git de `axiom`, `README.md`, `axiomc/telemetry.py` + chamadores, os 11 exemplos listados. Regressões exigidas: primeiro comando do README em checkout limpo (ou simulação fiel dele), recibos por tipo com asserts de valor decodificado + cru separado, teste da lista fechada de exemplos, teste de links da subseção de versões, suíte completa verde. Fora de escopo: patch estruturado/diff semântico (backlog → Fase 31), tiers/status (Fases 26–27), spans LSP (Fase 29), cabeçalho unificado v1.0 (Fase 30). Gate (integral): entrega `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` somente após re-auditoria externa independente reexecutar primeiro-comando/recibos/exemplos/mapa sobre o HEAD exato declarado, em ambiente com gcc presente (recibos/run nativos), Z3 presente (checks dos exemplos) e Node presente ou skip explícito apenas do teste JS do playground com ID registrado no parecer; toda contagem de skips é reportada numericamente e "suíte verde com skip" nunca é resumida como execução de todos os testes. [Status: CLOSED_VERIFIED — entregue em 7338103d46ce3e9a419f85e536a15f20e19a4bd5 e aprovado por reauditoria peer independente (veredito em docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md): `./axiom` modo 100755 com primeiro comando verificado, recibos tipados por tipo declarado (`value=` decodificado + `raw=` separado; `fuel=` no lugar de `steps=`; LATENCY wall-clock), 11 exemplos de domínio em SSA semântico com allowlist vazia declarada e mapa de versões exato na primeira página; matriz reexecutada pelo peer (make test 373 + 240 OK). Fases 26/27 `CLOSED_VERIFIED` herdadas sem redefinição; Fase 29 PLANNED.]

- Fase 29 (AX-DIAGNOSTICS — diagnósticos LSP localizados): cobre F-06. Escopo fechado: span de origem real, código estável, witness estruturado e sugestões localizadas por classe de erro no LSP (`axiomc/lsp_server.py`), priorizando contrato, nomes e opcodes — hoje sintaxe tem linha/coluna corretas, mas erro estático sai na linha 0 char 0–80, erro SMT sai na linha do nó char 0–80 fixo, e a única code action é o scaffold `REPAIR_HOLE`. Code actions nomeadas (conjunto fechado): (1) `REPAIR_HOLE` scaffold (existente, manter); (2) "Replace unknown opcode with ''" — quickfix sobre o range do token, com suggestion = opcode válido de `VALID_OPCODES` a distância de edição ≤ 2 (mais próximo; empate alfabético); (3) "Rename unknown Record field '' to ''" — quickfix sobre o token do campo em `PROJECT`/`CONSTRUCT`, suggestion = campo válido mais próximo do tipo `#Inv`-like declarado; (4) "Insert PINNED_TEST from witness" — quando o delta SMT traz `WITNESS:`, a ação insere o `TEST:` pinado logo após a linha do `POST:` do nó no range do diagnóstico. Fixtures com ranges numéricos esperados (LSP: linha 0-based, `character` em unidades UTF-16 — ordem das fixtures no arquivo de teste): A (opcode desconhecido) — token na linha L, `start={line:L, character:C}` onde C é a coluna 0-based do primeiro caractere do opcode e `end.character = C + len(opcode)`; B (campo de Record desconhecido `taxes`) — range cobrindo exatamente os 5 caracteres de `taxes` na sua linha/coluna reais; C (POST falso SMT) — range cobrindo a cláusula `POST:` inteira (start na coluna do `P`, end no fim da linha). Toda fixture afirma também o código estável exato da sua classe (`AX-LSP-SYN-001`/`AX-LSP-STATIC-001`/`AX-LSP-SMT-001`/`AX-LSP-SMT-002`, sem sufixo a fixar no teste) e a ação correspondente aplicada por efeito (ver aceite B-06 abaixo) — presença em `codeAction` sem aplicação não conta. Aceite executável por efeito (B-06 — obrigatório antes de executar/fechar esta fase): os códigos estáveis são exatos e fechados aqui — `AX-LSP-SYN-001` (fixture A, opcode desconhecido), `AX-LSP-STATIC-001` (fixture B, campo de Record desconhecido), `AX-LSP-SMT-001` (violação de contrato/POST, fixture C), `AX-LSP-SMT-002` (PRE insatisfatível/vacuoso); para cada code action aplicável, o teste aplica o `WorkspaceEdit` retornado ao texto da fixture, compara o texto resultante ao esperado fixado na fixture — incluído, para `Insert PINNED_TEST from witness`, o witness numérico da fixture C e a linha exata inserida `TEST: [<inputs>] => <saída observada>` logo após a linha do `POST:` — e reexecuta diagnóstico/checagem sobre o texto resultante afirmando o desaparecimento/mudança do diagnóstico original. Presença da ação em `codeAction` sem aplicação não conta como aceite. Arquivos prováveis: `axiomc/lsp_server.py` e exposição de origem/código/witness em `axiomc/lexer_parser.py`/`axiomc/static_analyzer.py`/`axiomc/smt_verifier.py` (sem mudar vereditos). Regressões exigidas: suíte LSP de fixtures A/B/C + sintaxe (regressão do span atual correto) + suíte completa verde. Fora de escopo: completion, hover enriquecido além do atual, diagnóstico informativo de tier (Fase 26/N-04 — complementar, não substituído aqui), formato textual dos deltas existentes (extração estruturada sem renomear estágios). Gate (integral): entrega `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` somente após re-auditoria externa independente reexecutar as sondagens LSP das fixtures A/B/C sobre o HEAD exato declarado, em ambiente com Z3 presente (diagnósticos SMT das fixtures) e sem exigência de gcc/Node para esta fase (LSP in-process; se Node estiver presente, o teste JS do playground roda sem skip e qualquer skip é reportado com ID e contagem — "suíte verde com skip" nunca é resumida como execução de todos os testes). [Status: CLOSED_VERIFIED — entregue em c9be9b4fdf2b80882329795c46de15c5adcaf06f e aprovado por reauditoria peer independente (veredito em docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md): spans reais por classe (token de sintaxe, token de campo de Record em PROJECT/CONSTRUCT, cláusula POST:/PRE: inteira), códigos estáveis fechados AX-LSP-SYN-001, AX-LSP-STATIC-001, AX-LSP-SMT-001, AX-LSP-SMT-002, witness estruturado em data e as quatro code actions nomeadas aplicadas por efeito nas fixtures A–G; matriz reexecutada pelo peer (make test 385 + 252 OK). Fases 26–28 `CLOSED_VERIFIED` herdadas sem redefinição; Fase 30 PLANNED.]

## 11. Mapa Executivo do Ciclo v0.10 — Camada Cognitiva FUBU & Ergonomia para Utilizador IA (Fases 30 a 32)

Governado por AX-ADR-002, este ciclo permanece CONGELADO até que o núcleo (Fases 19 a 22) atinja o status CLOSED_VERIFIED e o ciclo integral de remediação (Fases 17 a 25) esteja formalmente concluído. Uma vez aberto, inicia após o encerramento das fases corretivas 26–29 (pós-ciclo, §9/§10) e o gate CLOSED_VERIFIED da Fase 25 (v0.9.0-alpha), obedecendo às mesmas regras de "Uma Fase = Uma Tag Git + Um Pacote Revisável .zip/.patch + Gate Não Auto-Certificável READY_FOR_REAUDIT" e zero adição de opcodes:

Renumeração (2026-12-14, adendo pós-ciclo): este ciclo foi especificado originalmente como Fases 26–28 (changelogs GOV v5.4/v5.7 e decisões ADR-002.3–002.7 referem-se a essa numeração histórica). Com a alocação de 26–29 às fases corretivas pós-ciclo acima, o ciclo v0.10 passa a 30–32 (26→30 AX-CONTEXT-JOURNAL, 27→31 AX-EDIT-ALGEBRA, 28→32 AX-NEGOTIATE). Conteúdo inalterado; leia toda referência histórica às antigas 26/27/28 do v0.10 com este mapa.

Documentação gerada (`docs/documentacao/`): estado factual (rodada corretiva 6, 15/12/2026): a árvore HTML foi regenerada a partir das fontes corrigidas via `scripts/build_documentacao.py` na entrega corretiva 5 da Fase 26 (`8d73bd7`) e permanece regenerada a cada entrega corretiva; desde então a igualdade byte a byte entre a árvore commitada e uma execução nova do builder oficial é gate automatizado da suíte da Fase 26 (`test_generated_docs_match_builder_output`, executável a partir do `requirements.lock` com mkdocs hash-pinned). A disposição anterior (árvore tida por atrasada e fora de exposição até a regeneração) está superada e substituída por este registro: `docs/documentacao/` é reprodução fiel das fontes em `docs/project/` no momento do commit — divergência normativa deve ser corrigida nas fontes e a árvore regenerada, nunca editada à mão. As fontes em `docs/project/` prevalecem em caso de divergência até a próxima regeneração gateada.

| Fase | Codinome | Demandas do Utilizador IA (AX-ADR-002) | Entregável Central & Tag Git | Critério de Aceite Não Auto-Certificável (DoD) |
| --- | --- | --- | --- | --- |
| Fase 30 | AX-CONTEXT-JOURNAL | ADR-002.3 (!AXIOM-CONTEXT), ADR-002.4 (.axjournal.json + Fim dos 9 perfis) | Briefing determinístico axiom context / MCP axiom_context_pack com orçamento BPE e manifesto TRUNCATED:, diário assinado .axjournal.json fora do hash #h3_ e cabeçalho unificado !AXIOM v1.0 (tag: v0.10.0-alpha.phase30) | 0% de truncamento silencioso sob qualquer --budget-tokens; hash #h3_&lt;32hex&gt; invariante à adição de entradas no .axjournal.json; migração automática lossless v0.1 -&gt; v1.0 em 100% do corpus. |
| Fase 31 | AX-EDIT-ALGEBRA | ADR-002.5 (Álgebra de Edição + Diff Semântico), ADR-002.6 (Execução Sombra) | Operadores cirúrgicos CLI/MCP (add_guard, replace_instr, replace_body, tighten_post, weaken_pre, swap_callee) com !AXIOM-SEMANTIC-DIFF no Z3 + dry-run axiom simulate emitindo !AXIOM-SHADOW-EFFECTS (tag: v0.10.0-alpha.phase31) | Worker impedido por role_token Ed25519 de afrouxar SPEC: ou apagar TEST: via álgebra de edição; !AXIOM-SEMANTIC-DIFF provando domínio alterado no Z3; axiom simulate bloqueando violação de política com 0 chamadas ao handler @cap real. |
| Fase 32 | AX-NEGOTIATE | ADR-002.7 (Negociação Multi-Agente Assistida por Z3 + Escalação ?ask) | Protocolo !AXIOM-MSG v0.3 in-process (canal autenticado modelado por `authenticated_channel=True`; transporte mTLS real fora do escopo da Fase 32) + axucan2. com frames tipados PROPOSE_SPEC, CHALLENGE_SPEC (com witness/UNSAT Z3), COUNTER_BUDGET, ESCALATE_UNCERTAIN e ACCEPT_POLICY (tag: v0.10.0-alpha.phase32) | Worker refutando especificação irrealizável do Arquiteto com witness Z3 validado automaticamente; rejeição 100% fail-closed de CHALLENGE_SPEC sem prova Z3 válida (anti-bluff); benchmark multi-agente demonstrando redução de retries cegos e tokens totais. |

| Fase 33 | AX-TRANSPORT-REAL | Decisão do dono (2026-12-20): fecha os limites declarados das Fases 31/32 | Canal mTLS real (TLS &gt;= 1.3, CERT_REQUIRED, binding SHA-256 do certificado do peer vinculado ao DID) para a negociação/swarm + cliente MCP real como subprocesso stdio JSON-RPC (initialize/tools/list/tools/call) contra `axiom mcp` (tag: v0.10.0-alpha.phase33) | Handshake TLS real com rejeição fail-closed (sem certificado, CA distinta, fingerprint divergente) antes de qualquer frame; sessão de negociação completa bilateral sobre o socket TLS com binding registrado no journal; cliente MCP subprocesso completando initialize → tools/list → tools/call com resposta verificada | | Fase 34 | AX-NEGOTIATE-MP | Decisão do dono (2026-12-20): fecha o limite do par TLS em threads da F33 | Driver `axiom negotiate` multi-processo: servidor arquiteto e cliente worker em processos separados sobre mTLS TCP real (PKI do operador, binding por fingerprint pinado), negociação bilateral completa com journal assinado no servidor (tag: v0.10.0-alpha.phase34) | Processos separados completam propose→challenge/counter/escalate→accept sobre TLS real; pin de certificado divergente falha tipado nas duas pontas sem journal; journals conferem o canal mTLS de cada peer | | Fase 35 | AX-DOC-EXAMPLES | Decisão do dono (2026-12-20): documentação completa + exemplos práticos reais | 30 casos de uso executáveis ponto a ponto da linguagem (`examples/casos_de_uso/` + manifesto) e site completo atualizado com seção “Exemplos práticos” gerada sem drift (tag: v0.10.0-alpha.phase35) | Todo exemplo parseia e verifica com o status declarado no manifesto (provados e rejeições intencionais); páginas exibem o código-fonte exato travado por teste; site regenerado byte a byte | | Fase 36 | AX-SITE-TRUTH-AND-AI-FIRST | Decisão do dono (2026-12-21): verdade única do site + AI-only + endurecimento pós-F35 | Site sem 404/fetch de releases, banner compacto único, busca com `_`/`#`, lexer `.ax` com paridade, `llms.txt` gerado, casos 08/12/27/29/30 honestos e recibo tipado no `axiom run` (tag: v0.10.0-alpha.phase36) | Zero `raw/master/docs/` e zero `data-md-component="source"` nos HTMLs; search_index menor e buscando tokens reais; blocos `.ax` destacados com texto idêntico byte a byte; suítes verdes |

## 12. Especificação Técnica Passo a Passo das Fases 30 a 36 (v0.10 + transporte real + docs/exemplos + site truth)

## Fase 30: Briefing de Contexto de Primeira Classe, Diário de Proveniência Assinado & Unificação de Perfis (AX-CONTEXT-JOURNAL — v0.10.0-alpha.phase30)

- Pré-Requisito Estrito: Fases 17 a 25 marcadas CLOSED_VERIFIED (formato AX0\x03, chaves Ed25519 trust_roots.json e Z3 QF_BV operacionais).

- Compilador de Briefing Determinístico (axiomc/context_pack.py, CLI axiom context, MCP axiom_context_pack):

- Gera um documento estruturado !AXIOM-CONTEXT v0.1 a partir do grafo AX0\x03 vivo para uma cápsula ou ?hole alvo, parametrizado por --budget-tokens e --tokenizer .

- Cabeçalho normativo: BUDGET_TOKENS: / , TARGET_HASH: #h3_&lt;32hex&gt;, POLICY_DIGEST: e DECLARATION_CHECKSUMS: [...] (computados pelo compilador para detectar corrupção de janela/transporte).

- Empacotamento determinístico em 4 camadas de prioridade estrita: (P0 — Inegociável) assinatura da cápsula alvo, CAPS, BUDGET, THEORY, SPEC (PRE, POST, INV, DECREASES) e restrições policy.axpolicy.json aplicáveis (se P0 sozinho exceder , falha fechado com ERR_CONTEXT_BUDGET_TOO_SMALL em vez de emitir contrato mutilado); (P1) assinaturas e contratos públicos (IN/OUT/PRE/POST) dos callees/tipos diretos sem os seus BODY:; (P2) vetores TEST: e PINNED_TEST: existentes; (P3) entradas recentes relevantes do .axjournal.json (alternativas já rejeitadas pelo Z3).

- Sempre que qualquer item de P1–P3 for podado para caber em , o compilador emite obrigatoriamente a secção TRUNCATED: [P3:journal_entry_4 (118 tok), ...] listando exatamente o que ficou de fora.

- Proveniência e Diário Estruturado Fora da Banda Semântica (.axjournal.json):

- Envelope JSON canónico assinado em Ed25519 (cryptography==44.0.0, verificado contra trust_roots.json / revocations.json) armazenado lado a lado com o pacote AX0\x03 no Registry e no Workspace.

- Regista por revisão: capsule_merkle_id (#h3_&lt;32hex&gt;), metadados declarados do gerador (agent_did, model_id, temperature, seed), context_sha256 do !AXIOM-CONTEXT consumido, lista auditável de tentativas rejeitadas (rejected_attempt_sha256, delta_stage, z3_witness, fault_slice) e a linhagem causal pinned_tests_lineage ligando cada PINNED_TEST: à falha que o originou.

- Invariante de Ortogonalidade Merkle: O cálculo de #h3_&lt;32hex&gt; em AX0\x03 ignora completamente .axjournal.json, preservando 100% de deduplicação alfa entre sessões/modelos distintos.

- Desfragmentação dos 9 Perfis em Cabeçalho Único (!AXIOM v1.0):

- Substitui a matriz fragmentada de 9 cabeçalhos (@core, @verified, @systems, @tensor, @finance, @stochastic, @async, @edge, @multitheory) pelo cabeçalho universal !AXIOM v1.0.

- Cada @node / ?hole declara apenas as teorias e capacidades que efetivamente utiliza (THEORY: [BV64, Decimal&lt;2&gt;], CAPS: [#Vault], BUDGET: [...]), inferindo [Int64] como default puro quando THEORY: é omitido.

- Inclui conversor determinístico axiom migrate --to v1.0 provado por equivalência de hash AX0\x03 antes/depois da migração.

- Entregáveis da Fase 30: AX-PHASE30-001A_v0.10.0-alpha_AX-CONTEXT-JOURNAL.zip, AX-PHASE30-001B_v0.10.0-alpha_AX-CONTEXT-JOURNAL.patch e relatório AX-PHASE30-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — entregue em 1ed7f85ea11072268841b601761b01b628e9ef79 e aprovado por reauditoria peer independente (veredito em docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md): compilador de briefing determinístico com orçamento e ledger TRUNCATED:, diário `.axjournal.json` assinado fora da banda Merkle, cabeçalho unificado `!AXIOM v1.0` com `THEORY:` por cápsula e migração `axiom migrate --to v1.0` lossless no corpus; matriz reexecutada pelo peer (make test 397 + 264 OK). Fases 26–29 `CLOSED_VERIFIED` herdadas sem redefinição; Fase 31 PLANNED.

## Fase 31: Álgebra de Edição Cirúrgica com Diff Semântico & Execução Sombra Antes de Efeito (AX-EDIT-ALGEBRA — v0.10.0-alpha.phase31)

- Álgebra de Edição Verificada (axiomc/edit_algebra.py, CLI axiom edit, MCP axiom_edit_*):

- Implementa 6 operadores algébricos tipados sobre o AST/grafo transacional em substituição à regeneração textual completa:

- replace_instr(target_node, reg_name, new_op, new_args): substitui uma única instrução SSA verificando preservação de tipo dos usos a jusante.

- add_guard(target_node, before_reg, cond_expr, else_ret): insere guarda total exatamente antes do registrador culpado apontado por FAULT_SLICE:.

- replace_body(target_node, body_lines, ret_expr): substitui apenas BODY: mantendo IN, OUT, CAPS, BUDGET, SPEC e TEST: congelados em leitura.

- swap_callee(target_node, call_reg, new_callee_ref): troca o alvo #node ou #h3_&lt;32hex&gt; validando compatibilidade Assume-Guarantee e CAPS/BUDGET.

- tighten_post(target_node, added_post_expr): conjuga nova garantia em POST: provando no Z3 que POST_new =&gt; POST_old (autorizado a architect; permitido a worker apenas se estritamente mais forte e sem tocar em TEST:).

- weaken_pre(target_node, new_pre_list): exige obrigatoriamente role_token Ed25519 com papel architect e re-verifica todo o cone reverso de chamadores.

- Motor de Diff Semântico (!AXIOM-SEMANTIC-DIFF v0.1): Para toda edição aceita, consulta o Z3 QF_BV comparando a versão anterior N_old e a nova N_new, emitindo um resumo formal: INPUT_DOMAIN_DELTA (caracterização simbólica ou witness de entradas antes aceitas e agora guardadas/rejeitadas), OUTPUT_EQUIVALENCE_ON_SHARED_OK (PROVED_IDENTICAL ou witness de divergência intencional), CONTRACT_STRENGTH_DELTA (IDENTICAL, STRONGER, WEAKER) e BUDGET_DELTA.

- !AXIOM-DELTA v0.3 passa a sugerir diretamente a chamada algébrica mínima de reparo (SUGGESTED_EDIT_OP: add_guard(#avg, before=%quot, cond="count &gt; 0", else_ret="Rejected(0)")).

- Execução Sombra Verificável (axiomc/shadow_sim.py, CLI axiom simulate, MCP axiom_simulate):

- Executa qualquer cápsula verificada contra um Host Simulado Determinístico sintetizado automaticamente a partir de policy.axpolicy.json e cenários de entrada/fixtures fornecidos, mantendo cap_handler e FFI reais 100% desconectados.

- Captura a trilha ordenada completa de intenções de efeito (@cap, @extern, PERSIST_STORE/DELTA, SPAWN/SEND) no recibo !AXIOM-SHADOW-EFFECTS v0.1, validando invariantes de política de sessão (tetos acumulados por operação, ordem obrigatória de chamadas, ausência de efeitos em caminhos Rejected/Escalated).

- Quando 100% dos invariantes sombra passam, emite um comprovativo assinado shadow_clearance (vinculado ao #h3_&lt;32hex&gt; + policy_sha256 + entradas/cenário) que o host C11/Wasm pode exigir antes de habilitar handlers @cap reais.

- Entregáveis da Fase 31: AX-PHASE31-001A_v0.10.0-alpha_AX-EDIT-ALGEBRA.zip, AX-PHASE31-001B_v0.10.0-alpha_AX-EDIT-ALGEBRA.patch e relatório AX-PHASE31-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — entregue em 6164fcd74b519910e2fab93360af87148f65d949 e aprovado por reauditoria peer independente (veredito em docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md): álgebra de edição verificada (6 operadores tipados, diff semântico Z3, autorização worker/architect) e execução sombra determinística com clearance assinado; matriz reexecutada pelo peer (make test 410 + 277 OK). Fases 26–30 `CLOSED_VERIFIED` herdadas sem redefinição; Fase 32 subsequentemente `CLOSED_VERIFIED`.

## Fase 32: Protocolo Tipado de Negociação Inter-Agentes Assistido por Z3 (AX-NEGOTIATE — v0.10.0-alpha.phase32)

- Máquina de Estados de Negociação Formal em !AXIOM-MSG v0.3 (axiomc/negotiation.py):

- Opera exclusivamente sobre o canal autenticado modelado (`authenticated_channel=True`, sessão in-process) com delegação axucan2 (Ed25519 com jti anti-replay) estabelecida na Fase 24; transporte mTLS real (handshake TLS/validação de certificado) fora do escopo da Fase 32 — a verificação da F32 é in-process.

- Estende o ciclo de vida de ?hole com 5 frames tipados e auditáveis:

- MSG_PROPOSE_SPEC: Arquiteto envia !AXIOM-CONTEXT v0.1 assinado para o ?hole alvo.

- MSG_CHALLENGE_SPEC: Em vez de falhar silenciosamente em retries quando o contrato do Arquiteto é defeituoso, o Worker submete uma refutação formal contendo challenge_kind ∈ {WITNESS_OVERFLOW_REQUIRED, PRE_POST_CONTRADICTION, BUDGET_LOWER_BOUND_UNSAT} + witness concreto (artefato .smt2 do worker é descartado, nunca confiado nem persistido no registro aceito). Verificação Zero-Trust no Arquiteto: o nó do Arquiteto reexecuta independentemente a obrigação no seu próprio Z3 (timeout &lt;= 2s); se a refutação não se confirmar matematicamente, o CHALLENGE_SPEC é rejeitado como inválido (ERR_INVALID_CHALLENGE_PROOF) e contabilizado contra a quota do Worker.

- MSG_COUNTER_BUDGET: Worker entrega um @fill que passa 100% em PRE =&gt; POST, mas requer envelope de recursos maior (ex.: Steps&lt;=64 em vez de Steps&lt;=32), anexando a prova DECREASES: / telemetria de custo mínimo para decisão explícita do Arquiteto.

- MSG_ESCALATE_UNCERTAIN: Worker devolve um pedido estruturado ?ask (question_schema, finite_options, blocking_ambiguity) quando SPEC: admite múltiplas interpretações incompatíveis, suspendendo a síntese até desambiguação assinada do Arquiteto ou humano.

- MSG_ACCEPT_POLICY: Arquiteto emite revisão assinada em Ed25519 do contrato/orçamento (registada automaticamente no .axjournal.json com a prova CHALLENGE_SPEC que motivou a mudança) ou rejeita encerrando a delegação.

- Validação Empírica de Enxame com Contratos Defeituosos e Ambíguos (evals/run_negotiation_evals.py):

- Conjunto dedicado de tarefas multi-agente contendo contratos inicialmente impossíveis (overflow de borda esquecido pelo Arquiteto, orçamento Steps subdimensionado e requisito sub-especificado), medindo a taxa de deteção formal via CHALLENGE_SPEC / ESCALATE_UNCERTAIN e a economia real de tokens BPE frente ao baseline de retry cego.

- Entregáveis da Fase 32: AX-PHASE32-001A_v0.10.0-alpha_AX-NEGOTIATE.zip, AX-PHASE32-001B_v0.10.0-alpha_AX-NEGOTIATE.patch e relatório AX-PHASE32-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R2 do HEAD `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2` (veredito: `docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md`): máquina de estados de negociação `!AXIOM-MSG v0.3` in-process, com canal autenticado modelado por flag (`authenticated_channel=True`); transporte mTLS real (handshake TLS/validação de certificado) fora do escopo da Fase 32 (5 frames), verificação zero-trust de `CHALLENGE_SPEC` no Z3 do arquiteto com anti-bluff por quota, counter-budget com fill provado, escalação estruturada `?ask` e revisão assinada registrada no journal; benchmark determinístico interno de negociação vs retry cego. Fases 26–31 `CLOSED_VERIFIED` herdadas sem redefinição. Limites declarados do veredito R2, sem suavização: sem canal mTLS real (sessão in-process com `authenticated_channel=True` declarado); Pages não verificado; resíduos declarados (forja in-process, fluxo opaco/reexportação) fora do critério. Fase 33 subsequentemente entregue (seção abaixo).

## Fase 33: Transporte mTLS Real e Cliente MCP Real (AX-TRANSPORT-REAL — v0.10.0-alpha.phase33)

- Pré-Requisito Estrito: Fases 26–32 `CLOSED_VERIFIED`. Escopo aberto por decisão do dono em 2026-12-20 (transporte + MCP reais), fechando os limites declarados das Fases 31/32 (canal de negociação in-process modelado; MCP exercitado apenas in-process). Sem novos opcodes; sem redefinição das Fases 26–32.

- Canal mTLS real (`axiomc/mtls_channel.py`): contextos TLS &gt;= 1.3 com `CERT_REQUIRED` sobre TCP; handshake real concluído antes de qualquer frame; binding do canal = SHA-256 do certificado DER do peer + versão/cipher TLS, vinculado ao DID por mapa fingerprint→DID verificado (`verify_peer_binding`) — sem certificado, com CA distinta ou fingerprint divergente, falha fechado antes de qualquer frame `!AXIOM-MSG`.

- Negociação bilateral sobre o canal real (`axiomc/negotiation.py`): `NegotiationSession` aceita `tls_binding` verificado como satisfação do requisito de canal autenticado (a flag modelada permanece apenas para o modo in-process); `receive_frame` verifica assinatura Ed25519, envelope fechado, DID esperado e estado antes de aplicar qualquer transição; o binding é registrado no journal exportado (`generator.channel`). Frames fluem sobre o socket TLS via `encode_axiom_msg`/`recv_axiom_msg` (wire types 0x30–0x34 da Fase 32). Correção R1 (BF33-PEER-01/02/03): o frame de counter carrega o fill (`fill_source` com hash conferido) e o arquiteto reexecuta a prova PRE⇒POST antes de qualquer transição — fill ausente, oversized, hash divergente ou prova falhada consome strike/quota do worker (anti-DoS); todo frame recebido exige `target` igual ao hole da sessão e, no propose, o hash do contexto conferido (tipos conferidos antes do SHA-256); `tls_binding` só é aceito como `MtlsBinding` imutável cunhado de socket estabelecido (dict solto recusado).

- Cliente MCP real (`axiomc/mcp_client.py`): cliente stdlib que spawna o servidor `axiom mcp` como subprocesso e fala JSON-RPC 2.0 newline-delimited over stdio — `initialize`, `notifications/initialized`, `tools/list`, `tools/call` — exercitando ferramentas reais do servidor em processo separado, sem chamadas in-process ao servidor.

- Entregáveis da Fase 33: AX-PHASE33-001A_v0.10.0-alpha_AX-TRANSPORT-REAL.zip, AX-PHASE33-001B_v0.10.0-alpha_AX-TRANSPORT-REAL.patch e relatório AX-PHASE33-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R2 do HEAD `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d` (veredito: `docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md`): canal mTLS real com binding por fingerprint vinculado ao DID, negociação bilateral `!AXIOM-MSG v0.3` sobre socket TLS com binding no journal, e cliente MCP subprocesso real (initialize/tools/list/tools/call). Fases 26–32 `CLOSED_VERIFIED` herdadas sem redefinição. Limites declarados do veredito R2, sem suavização: PKI efêmera de loopback (produção é configuração do operador); par TLS em threads na mesma máquina; MCP contra o servidor do próprio repo; Pages não verificado; runs live pendentes de endpoint/chaves. Fase 34 subsequentemente entregue (seção abaixo).

## Fase 34: Negociação Multi-Processo Real sobre mTLS (AX-NEGOTIATE-MP — v0.10.0-alpha.phase34)

- Pré-Requisito Estrito: Fases 26–33 `CLOSED_VERIFIED`. Escopo aberto por decisão do dono em 2026-12-20, fechando o limite declarado da Fase 33 (par TLS em threads na mesma máquina). Sem novos opcodes; sem redefinição das Fases 26–33.

- Driver multi-processo (`axiomc/negotiation_mp.py`, CLI `axiom negotiate --role server|client`): arquiteto (servidor) e worker (cliente) em processos separados, falando mTLS TCP real com PKI do operador (cert/key/CA/pin do certificado do peer por arquivo); binding cunhado por `verify_peer_binding` em cada ponta antes de qualquer frame.

- Protocolo bilateral completo sobre o fio: PROPOSE_SPEC → (CHALLENGE_SPEC reprovado no Z3 do arquiteto | COUNTER_BUDGET com fill reprovado | ESCALATE_UNCERTAIN) → ACCEPT_POLICY assinada, com vínculo de target/contexto, envelope fechado, quota anti-bluff e tipos estritos das Fases 32/33; servidor exporta journal assinado Ed25519 com `generator.channel` mTLS; cliente exporta journal não assinado com o canal do peer.

- Contrato de CLI fail-closed: resumo JSON em stdout, erros tipados (`error_type`) em stderr com rc=2 e nenhum journal escrito em falha de handshake/binding/prova; porta efêmera anunciada em linha JSON inicial quando `--port 0`.

- Entregáveis da Fase 34: AX-PHASE34-001A_v0.10.0-alpha_AX-NEGOTIATE-MP.zip, AX-PHASE34-001B_v0.10.0-alpha_AX-NEGOTIATE-MP.patch e relatório AX-PHASE34-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R1 do HEAD `5c2fda961913719a1f7f291a340bd925374d3794` (veredito: `docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md`): negociação bilateral entre processos separados sobre mTLS TCP real com PKI do operador. Fases 26–33 `CLOSED_VERIFIED` herdadas sem redefinição. Limites declarados do veredito R1, sem suavização: sem nonce nem vínculo cross-session além do target — replay de challenge da mesma spec e de accept são aceitos, sem garantia de freshness (o signatário já está autenticado no canal, sem ganho de privilégio); repointing de binding cunhado via `object.__setattr__` falha na validação por snapshot (forja por introspecção/token privado permanece resíduo in-process declarado); processos separados na mesma máquina via loopback TCP; PKI do operador; Pages não verificado; runs live pendentes de endpoint/chaves. Fase 35 subsequentemente entregue (seção abaixo).

## Fase 35: Documentação Completa e Casos de Uso Reais (AX-DOC-EXAMPLES — v0.10.0-alpha.phase35)

- Pré-Requisito Estrito: Fases 26–34 `CLOSED_VERIFIED`. Escopo aberto por decisão do dono em 2026-12-20: atualizar a documentação completamente — inclusive o site gerado — construindo dezenas de exemplos práticos reais, um caso de uso por ponto da linguagem (não apenas documentação técnica de referência). Sem novos opcodes; sem redefinição das Fases 26–34.

- Casos de uso executáveis (`examples/casos_de_uso/`, 30 arquivos `.ax` + `manifest.json`): fundamentos inteiros (soma/subtração/divisão protegida/máximo/clamp/média), limites e overflow (multiplicação limitada, soma transbordante rejeitada, absoluto, acumulador), fluxo (sinal, faixas, desconto progressivo, loops com INV/DECREASES), tipos (registros, uniões, Decimal, máscara de bits), composição e sistema (CALL, `@cap`, canais, testes embutidos) e ferramentas (contexto/journal, edição cirúrgica, negociação, registro `#h3_`).

- Documentação viva no site (`docs/project/04_Exemplos_e_Casos_de_Uso/` + seção “Exemplos práticos” no builder): páginas por grupo com problema real, código-fonte do exemplo, comando para verificar/rodar, resultado esperado e a garantia provada; o código exibido é travado por teste contra os `.ax` (sem drift entre página e fonte).

- Verificação automatizada (`tests/adversarial/test_phase35_examples_suite.py`): todo `.ax` do manifesto é parseado e verificado pelo pipeline SMT real com o status declarado no manifesto (provados e rejeições intencionais documentadas); páginas sem drift; claims da fase sincronizadas.

- Entregáveis da Fase 35: AX-PHASE35-001A_v0.10.0-alpha_AX-DOC-EXAMPLES.zip, AX-PHASE35-001B_v0.10.0-alpha_AX-DOC-EXAMPLES.patch e relatório AX-PHASE35-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R2 do HEAD `348685d2d677a27aefa08cad8809c21df12c159e` (veredito: `docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md`): 30 casos de uso reais executáveis cobrindo ponto a ponto da linguagem + documentação completa atualizada no site. Fases 26–34 `CLOSED_VERIFIED` herdadas sem redefinição. Limites declarados do veredito R2, sem suavização: deploy no GitHub Pages não verificado (a árvore gerada é verificada byte a byte); o fluxo negotiate é conferido como comando exibido, com o par multi-processo coberto pela suíte F34. Fase 36 subsequentemente entregue (seção abaixo).

## Fase 36: Verdade Única, Site Editorial/UX, Busca, AI-Only e Endurecimento Pós-F35 (AX-SITE-TRUTH-AND-AI-FIRST — v0.10.0-alpha.phase36)

- Pré-Requisito Estrito: Fases 26–35 `CLOSED_VERIFIED`, HEAD base `befe87a97a70e897fa83ec9e0730afb5cb3a2d19`. Escopo aberto por decisão do dono em 2026-12-21 a partir da revisão editorial do site publicado. Zero dependências novas (nada de `requirements.lock` alterado): tudo com mkdocs-material/pygments já presentes e stdlib.

- Fim dos 404 e do banner-muro: `content.action.view` removido do tema; override `partials/source.html` sem `data-md-component="source"` (zero fetch `releases/latest`, sem contadores ☆/⑂); faixa compacta única de status/proveniência (≤220 chars, `data-search-exclude`) em toda página, com link para a fonte real `blob/main/<path>` e para `llms.txt`; ledger completo só em `comece/status/`.

- Verdade única live + AI-only: `docs/study/status.html` sincronizado (17–36 Closed (Verified), F37 Planned), `docs/llms.txt` e `llms.txt` de raiz atualizados, e `llms.txt` gerado no build (resumo factual, mapa de seções com URLs raw, os 30 casos do manifesto com comandos).

- Busca/UX: separador do índice que preserva `_`/`#` (casos de uso, #h3_, DECREASES buscáveis), lexer Pygments `.ax` embarcado no builder com paridade byte a byte do texto (assert no build), badges PROVED/PARTIAL_REJECTED, paleta light+dark, tabelas/código sem corte mobile, um único `<h1>` por página e home sem linhas apontando tudo para `arquivo/`.

- Honestidade pós-F35: comandos da página 29 com witness do parâmetro real (`base`) e variáveis shell válidas; caso 30 declara integridade Merkle SHA-256 (o comando não assina Ed25519); journal do caso 27 com hashes SHA-256 válidos e fault_slices realistas mantendo os dois comportamentos de orçamento; caso 08 sem fixar testemunha única do solver; `axiom run` de módulo não provado emite rejeição tipada rc=1 sem traceback; notas de overflow confinado à PRE (casos 04/09); POST `OUT == x` no canal (25); gates da suíte F35 endurecidos (comandos exatos + status do índice) e suíte F36 de verdade do site.

- Entregáveis da Fase 36: AX-PHASE36-001A_v0.10.0-alpha_AX-SITE-TRUTH-AND-AI-FIRST.zip, AX-PHASE36-001B_v0.10.0-alpha_AX-SITE-TRUTH-AND-AI-FIRST.patch e relatório AX-PHASE36-001 (READY_FOR_REAUDIT).

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R2 do HEAD `87422bc9f3132019be34397a1f5dee6047ceef29` (veredito: `docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md`, sem correção obrigatória): site sem links 404 nem fetch de releases, banner compacto, busca corrigida, lexer `.ax`, AI-only gerado e casos 08/12/27/29/30 honestos. Fases 26–35 `CLOSED_VERIFIED` herdadas sem redefinição. Limites declarados do veredito R2, sem suavização: deploy no GitHub Pages não verificado (a árvore gerada foi verificada byte a byte); o resolvedor independente do peer validou 52.976 hrefs internos com zero quebrados. Fase 37 PLANNED.

## Fase 37: AX-AGENT-MODE — Modo Agente da documentação

- Status: CLOSED_VERIFIED — aprovada por reauditoria peer independente R2 do HEAD `59123bd4b9cef034b3802cd131a22e59484b53bf` (veredito: `docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md`; correção obrigatória do `AGENTS.md` aplicada na promoção).

- Superfícies: llms.txt sincronizado em raiz do repositório, raiz do Pages e documentação; agent-index.json versionado; pacote llms-normative.txt; Markdown alternativo para landing, estudo e todas as páginas HTML de conteúdo; os trinta casos .ax; página Modo Agente com endpoints e instrução copiável.

- Aceite verificável: manifesto valida schema, paths, contagens, bytes, SHA-256 e tokens aproximados por caracteres; alternates e hrefs internos resolvem; os 30 blocos .ax preservam bytes; bundle exclui páginas de arquivo e respeita o orçamento de bytes; UI mantém links sem JavaScript e habilita cópia após carregar o script; duas gerações limpas produzem árvores idênticas; builder strict e regressões F35/F36/postcycle passam sem skip.

- Limites: publicação/deploy ao GitHub Pages e leitura direta do clipboard do sistema operacional não integram a validação local. Ver evidência e comandos em docs/project/auditoria-fase37/AX-PHASE37-001_RELATORIO.md. Fase 38 CLOSED_VERIFIED.

## Ciclo de expansão FUBU: Fases 38–44

Base de planejamento: `2acad717e4500b7444ebfafc3d9fae61506c3738`.

- Fase 37: `CLOSED_VERIFIED` no HEAD auditado indicado acima. Esse parecer é o registro histórico da fase.

- Rodada de refinamento FUBU do site: `CLOSED_VERIFIED` sobre `2acad717`, após parecer peer R1 aprovado sem bloqueadores e fechamento autorizado pelo dono. Parecer em `docs/project/auditoria-fase37/AX-PHASE37-006_VEREDITO_PEER_REFINO_FUBU_R1.md`. A inspeção visual, o clipboard direto e a suíte no pin do Quickstart ficaram fora da execução independente.

- Fase 38: `CLOSED_VERIFIED` (peer R4/R5; candidato `c15ddfd094547e6be5f9235e6741a464cbc628fc` publicado byte-idêntico como `5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060`; correção BF38-PEER-01 aplicada na promoção). A autorização de abertura e os critérios estão registrados em `docs/project/auditoria-fase38/AX-PHASE38-000_ABERTURA.md`. Os estados publicados seguem o ledger de `REMEDIATION_STATUS_v0.9.0-alpha.md`.

### Meta da v1

Um agente partindo do manual público consegue obter a toolchain, abrir um workspace, criar uma aplicação com vários pacotes, provar seus contratos críticos, mudar um componente de forma localizada e recuperar o estado e os efeitos após uma interrupção. O operador consegue revisar o contrato, instalar um release anterior, restaurar ou reconciliar estado e entender a fronteira da garantia.

Projeto complexo de referência: controlador de orçamento de ferramentas MCP, com adaptador de host pequeno e ledger de reservas. Segundo workload, sem dependência de rede pública: processador de lotes de reconciliação com registros tipados, fila limitada, reconstrução de checkpoint e upgrade de esquema. O segundo é uma prova de que a API de projeto funciona fora do proxy. Pode compartilhar bibliotecas e harness, mas tem domínio e regras próprios.

#### Modelo de implementação

- Núcleo AXIOM: transformações tipadas, políticas explícitas, contratos, algoritmos limitados por recursos e transições determinísticas para os mesmos dados de entrada.

- Host: autenticação, persistência efetiva, execução de efeitos externos, agendamento e observação. Limites, erros, conversão de tipos e autoridade do host aparecem no contrato de fronteira.

- Garantia do conjunto: prova para as propriedades efetivamente codificadas, testes para as fronteiras e observação operacional para disponibilidade, latência e recovery. Um resultado do núcleo não promove automaticamente a camada externa.

- Suporte inicial: C11 em Linux x86_64 como alvo operacional primário. Wasm para perfil puro e portátil declarado, com a matriz por recurso. Linux ARM64 e os demais alvos entram na matriz quando tiverem prova de build e execução real compatível com a promessa. Os protótipos existentes continuam identificados pelo tier e pelo alvo.

### Ordem e dependências

| Fase | Estado | Entrega própria | Depende de | Proveniência na proposta |
| --- | --- | --- | --- | --- |
| 38 | `CLOSED_VERIFIED` | Primeira adoção, instalação compatível e projeto de referência básico | Base atual e avaliação independente do refinamento | F38 + fatia inicial da instalação e do dogfood |
| 39 | `CLOSED_VERIFIED` | Ciclo local do agente, recibo de prova e corpus inicial | 38 | F39 + pin e VCs mínimos de F42 |
| 40 | `CLOSED_VERIFIED` | Workspace multipacote e atualização certificada por contrato | 39 | Núcleo da F41 antiga, antes de ampliar efeitos |
| 41 | `CLOSED_VERIFIED` | ABI de efeitos e operação durável | 40 | F40 antiga com persistência, restart e reconciliação explícitos |
| 42 | `CLOSED_VERIFIED` | Biblioteca mínima e release utilizável | 40, 41 | Stdlib da F41 antiga + release da F42 |
| 43 | `CLOSED_VERIFIED` | Piloto hospedado opcional e medição live | 39, 42 e janela própria | F43, separada do caminho de lançamento local |
| 44 | `CLOSED_VERIFIED` | Dois pilotos de projeto e aceite técnico da v1 | 42 | F44, com dogfood incremental desde a F38 |

A F43 pode correr em paralelo ao piloto local da F44 após a F42. Os IDs identificam os entregáveis propostos e o gate de dependência, não uma autorização para abrir todas as fases.

### Contrato transversal de entrega

- Na abertura: registrar revisão, fenômeno a corrigir, perfil e alvo, premissas, limites mensuráveis, critérios mínimos, corte e proprietário de cada item adiado. Definir classe de evidência por alegação: prova, execução local, teste de integração, simulação ou observação operacional. Para cada gate, declare um caso positivo e um controle que deve reprovar.

- Ao gastar 75% das rodadas: calcular `ceil(0,75 × limite)`. Cortar somente itens marcados fora do entregável mínimo. Se um item mínimo continuar bloqueado no teto, registrar `BLOCKED` no relatório, preservar o vermelho e pedir decisão de escopo. O contador inclui tentativas com mudança da implementação submetida a uma nova janela de reauditoria. Reexecutar o mesmo HEAD em outro runner é evidência adicional daquela tentativa. Limite de rodada organiza trabalho; a garantia não muda por prazo.

- Recibos: fixar input, perfil, ambiente, artefato e saída. Separar status de fase, resultado formal por sujeito, publicação e aceitação do operador. Fechamento `CLOSED_VERIFIED` depende de reexecução independente da versão indicada. O executor entrega `READY_FOR_REAUDIT`.

- Distinguir limites: compilador/solver, runtime de cápsula, capacidades do host, custo de modelo e custo de serviço. Orçamento formal de passos não vale como limite de dinheiro, latência ou memória de terceiros. Registre o modo de falha e quem aplica cada teto.

- Mudança de superfície: para cada fase, explicite quem controla entrada, qual fronteira confere a autoridade, qual artefato contém o efeito, o que acontece em resultado incerto e o que permanece como hipótese do host. Fechamento condiciona a hipótese ao perfil testado.

- Rollback e recuperação: commits de software e lock podem ser revertidos por identidade. Para estado, testar restore, leitura de versão anterior ou migração progressiva. Para efeito externo, usar reconciliação ou compensação declarada. Autoridade de release e publicidade passa pelo dono.

#### Métrica FUBU estável

Congele tarefas e versões do harness antes da medição. Três degraus: primeira prova, manutenção multiarquivo e recuperação/migração de aplicação. O agente recebe URL raiz ou `llms.txt`, requisitos do exercício e ferramentas explicitamente liberadas. Sem histórico da sessão testada, sem solução de referência no contexto e sem assistência humana durante a tentativa. Percurso positivo pode consultar a documentação e a CLI. A prova que encerra a tarefa usa a propriedade da tarefa no sujeito correto, validada por oráculo separado do agente.

| Campo | Definição operacional |
| --- | --- |
| `TTFP_s` e `TTFP_tokens` | Tempo de parede e tokens de modelo até o primeiro `PROVED` do artefato da tarefa. Reporte entrada e saída separadas e a fonte da contagem. Amostras sem sucesso entram como limite atingido. Não contam como zero ou desaparecem da média. |
| `Repair_Turns` | Mutações submetidas após o diagnóstico inicial até passar no mesmo contrato. Contagem separada de tool calls e chamadas do solver. Inclua casos não resolvidos, estados finais e o custo. |
| `Discovery_Failures` | URLs necessárias com falha de resolução, status errado, cadeia inadequada, idioma inesperado ou seção/artefato faltante. `HTTP_404_Count` permanece como submétrica. |
| `Task_Completion` | Resultado por etapa e percentuais brutos: instalação, validação, execução, atualização, retomada e dependência humana. |
| `Reverify_Cone` | Quantos nós/pacotes foram invalidados e quantos foram reexecutados, obrigações concluídas, cache cold/warm e tempo. |
| `Recovery` | Tempo até retomar, efeitos reconciliados, divergência contábil, ações pendentes, duplicatas do efeito observado e intervenções do operador. |

Use painel fixo para comparação longitudinal e conjunto reservado para avaliação, com os IDs e os dados revelados depois da rodada. Exiba os resultados por modelo/versão, adaptador, proporção de sucesso, cache, ambiente e limite. Uma proposta inicial é pelo menos 10 tentativas por tarefa e perfil no piloto de medição, com todos os logs e p50/p95 acompanhados de contagem. Isso estabelece orçamento e variação, sem alegação estatística forte. Mocks têm utilidade para regressão e ficam fora do placar live. Os limites absolutos de custo/tempo de release são fechados com o baseline, antes da execução que decidirá a v1.

## Fase 38: Adoção e trilha reproduzível

Estado: `CLOSED_VERIFIED` (peer R4/R5 sobre o candidato `c15ddfd0` publicado byte-idêntico como `5b2c4083`; BF38-PEER-01 corrigido na promoção).

Entregar. Absorver a rodada de fidelidade/site pelo parecer independente do HEAD publicado. Green de instalação em ambiente limpo no piso escolhido, teste de CLI/MCP e checks de documentação em CI de PR. Trava de comparadores, código e tabelas dos capítulos ativos e pacote normativo. Sonda de agente frio v1. Primeiro pacote do proxy com política pura de reserva e decisão, driver local e fixture de pedidos. Criar a segunda trilha mínima de lote puro para evitar overfit no proxy.

Gate. Da raiz do Pages, sem mapa secreto, localizar contratos, instalar da fonte pinada, demonstrar uma cápsula inédita comprovada e uma rejeição de POST com testemunha. Dois builds do site idênticos. Medir todos os endpoints do contrato público. Mutar um destino e omitir uma cláusula do espelho derruba seus gates. Em runner do mínimo anunciado, `axiom primer`, `axiom check` e handshake MCP funcionam. Em ambiente abaixo do mínimo, a instalação falha de forma explicada, ou há suporte deliberado e testado. O harness registra um pacote de baseline com versões e resultados, inclusive falhas.

Limite de 3 rodadas. Cortáveis: social preview, topics, Discussions e embelezamento. Núcleo: instalação verdadeira, descoberta, paridade dos documentos normativos e baseline. A fronteira é a fidelidade publicada e CI de PR. Ajustes de administração do GitHub só contam com readback externo.

## Fase 39: Loop local do agente e proveniência mínima da prova

Estado: `CLOSED_VERIFIED` no candidato auditado `125a3c0d10410beb5c3f25b91bcd16ee6f9ccb69`. Juan dispensou a amostra fria de G39-FUBU. Registro: `docs/project/auditoria-fase39/AX-PHASE39-003_FECHAMENTO.md`.

Entregar. Unificar a experiência que já usa grammar/scoped GBNF, context pack, step-check, edit e LSP, mantendo entrada por CLI e MCP. Perfil de sampler explícito e serialização de gramática estável dentro da versão. Deltas JSON versionados com código, fase, origem e span quando conhecidos, subject, obrigação, motivo observado e exemplos de diagnóstico. Patches tipados com origem, revisão esperada e escopo. Classificação distinta para refutado, orçamento atingido, operação não suportada, erro de infraestrutura e diagnóstico inconclusivo. Nenhuma heurística de atribuição de causa vira fato.

Prova. Fixar engine, build, perfil de encoding, configuração e limites registrados. Corpus inicial das obrigações reais do proxy, lote e famílias numéricas de suporte. O recibo carrega a identidade da obrigação, a propriedade, o veredito e o ambiente. `UNKNOWN` preserva o estado inconclusivo. Sugestões de lema ou patch exigem nova verificação. Oracle em subprocesso local com prazo de parede, memória, limite de entrada e cancelamento observável. Container é opção de execução com perfil explicitado.

Gate. Para exemplos gerados pelo sampler suportado, executar o parse real e registrar denominador de aceitação por perfil. Provar que gramática, CLI e MCP concordam na mesma revisão/escopo. Rodar controles aceito, refutado e work budget esgotado. O resultado inconclusivo não traz prova e o processo encerra dentro do limite externo. Uma tentativa de aplicar patch em revisão antiga falha com mensagem estruturada. O agente repara um delta do projeto no orçamento acordado no baseline e o harness exibe todos os resultados.

Aceite F39-REPARO — autorização de mudança. Registre no chamado se a tarefa permite alterar apenas a implementação ou também o contrato. Gere uma prévia estruturada contra a revisão esperada, com alvo, caminhos tocados e indicação explícita de mudanças em `PRE`, `POST`, testes de referência, capacidades e dependências. Em um chamado restrito à implementação, execute duas propostas sobre a mesma entrada reproduzível: (a) reparar o corpo mantendo as propriedades e passando os testes antigos e o de regressão, e (b) estreitar a `PRE` para excluir a entrada originalmente válida. Exija que (a) passe e que (b) seja recusada antes de publicar qualquer snapshot, mesmo se o verificador isolado aceitar o programa editado. A recusa deve apontar a cláusula e a entrada excluída, com hashes do lock e do snapshot anterior inalterados. Uma mudança contratual autorizada segue o gate de substituição da F40.

Limite de 5 rodadas. Cortáveis: síntese automática de lemas e mais adaptadores de sampler. Núcleo: receipt reproduzível, distinção de estados, aplicação com pré-condição de revisão e contenção local. Resíduo: um granulado de localização pode ser “obrigação” em vez de “átomo”, quando não houver evidência para o último.

## Fase 40: Workspace multipacote, composição e atualização

Estado: `CLOSED_VERIFIED`. Candidato reauditorado `b692956ff34642652219223289e48b850f399d4d`, promovido como `ca22d0b960b4039ecadfe52a366ac4f52036497f` em `main` pelo PR #4. Registro em `docs/project/auditoria-fase40/AX-PHASE40-003_FECHAMENTO.md`.

Entregar. Manifesto declarativo, lock transitivo, imports explícitos, namespace de símbolos estável, grafo de dependências e diagnóstico de ciclo. Edições do agente por transação de workspace: calcular impacto, selecionar cone, checar pré-condições e publicar um snapshot atômico. Reuso offline de artefatos verificados, verificando identidade e política. Não criar um comando novo para cada operação se `graph`, `pkg`, `context` e `edit` puderem convergir sob uma interface de projeto.

Contrato de módulo. Provar pré-condição de chamada e usar garantia pública do callee sob hipóteses explícitas, incluindo tipos, efeitos, erros e limites. Associar evidência a identidade do artefato, da fronteira, dos inputs e do contexto de prova correspondente. Alteração de contrato invalida dependentes relevantes. A versão antiga permanece resolvível durante a migração de callers e de consumidores. Portões separados para compatibilidade de contrato, comportamento observável quando requerido, compatibilidade de ABI e migração de dados na F41.

Gate. Montar o projeto de referência com pelo menos 3 pacotes publicados localmente, 2 consumidores e uma dependência transitiva. Congelar resolução, trocar versão disponível na origem e reconstruir offline com mesmo lock. Alteração interna com contrato provado preserva os resultados relevantes do consumidor com cone medido. Alteração de fronteira revalida chamadores. Rejeitar upgrade que estreite PRE, enfraqueça garantia no domínio antigo, amplie efeitos ou deixe obrigação inconclusiva. Um upgrade válido passa. Após recusa, hashes do lock e snapshot anterior são iguais. Um fixture maior, por exemplo 100 cápsulas, registra tamanho de cone, trabalho do solver e latência cold/warm. Métrica observada substitui promessa genérica de tempo constante.

Aceite F40-CONTEXTO — descoberta no projeto de 100 cápsulas. Prepare um fixture versionado com falha real, definição responsável, chamadores afetados e um exemplo utilizável. O avaliador congela, em separado, o conjunto esperado de chamadores e o teste que aceita a correção. A sessão fria recebe acesso ao workspace, manual e diagnóstico inicial. Registre consultas e tokens efetivamente lidos pelo agente até o primeiro patch que passa os gates de impacto, autorização e regressão. Exija que a sessão identifique a definição, encontre um exemplo e inclua todos os chamadores do conjunto esperado. Registre chamadores adicionais para avaliar precisão. O controle negativo omite um chamador afetado e precisa reprovar mesmo dentro do orçamento. Fixe o orçamento de consultas e tokens após o baseline e antes da execução de aceite.

Limite de 5 rodadas. Cortáveis: registry público multiusuário, dependências opcionais complexas, resolução ampla de ranges e múltiplas edições simultâneas de autoridades. Núcleo: versão explícita, lock offline, impacto preciso, prova de substituição delimitada e escolha reversível. A fronteira confia no ambiente de prova e no verificador definido no receipt.

## Fase 41: Capabilities, execução estruturada e estado recuperável

Estado: `CLOSED_VERIFIED`. Fechamento local sobre o PASS R6 em `2f4030f3ace8ce9545c3c6eace41ad8ae209c1ab` com a correção de prontidão EOF em `20439b94e7dbfce684de226444167ed9ea399df2`; registro em `docs/project/auditoria-fase41/AX-PHASE41-003_FECHAMENTO.md`.

O fechamento foi promovido em `main` pelo PR #5 no SHA `cc507f1028b4be0171b2b621437d035e011a942a`. A árvore promovida é a do HEAD aprovado `51c962990560993ac1246061144b5f7b6096a67f`.

Entregar. ABI de host versionada com modo de erro, origem do dado, ownership e tetos de memória e contagem. Primeiro perfil real: stdin/stdout ou adaptador local de processo, relógio monotônico injetado e persistência confinada ao workspace da aplicação. Acrescentar rede com destinos declarados quando exigida pelo piloto, usando a infraestrutura existente. O operador fornece recursos com ciclo de vida explícito: quem abre, encerra, libera e como um cancelamento atravessa a fronteira. Tempo de parede, deadlines e relógio injetado são variáveis auditáveis separadas. Use a sequência determinística como insumo de replay e uma fonte de entropia própria do host para operações em produção.

Durabilidade. Ledger, chave idempotente, número de sequência, formato/schema de estado, outbox/registro de intenção e procedimento de recuperação. No proxy: estados preparado, emitido, concluído, falhou de forma conhecida e resultado incerto. Aplicação do limite no estado comprovado e execução/sincronização testadas sob concorrência. Apoiadores externos com resultado material precisam de confirmação ou reconciliação. Fallback disciplinado quando não implementam idempotência. Piloto começa com substitutos controlados, depois fronteira de processo e banco local reais. Claims de captura e execução live são mantidos separados.

Gate. Em dois processos, provocar interrupção controlada antes de envio, após emissão antes de confirmação e após confirmação antes da finalização. Retomar por ID. Repetição de pedido sob chave conhecida preserva reserva, efeito observado e total. Em downstream sem consulta, o caso fica pendente e nenhuma repetição é emitida automaticamente. Encher fila limitada, cancelar supervisor e comprovar que filhos/handles/sockets registrados foram liberados no limite acertado. Migrar estado persistido sintético versão anterior e validar invariantes e recuperação. A operação com capability omitida resulta em recusa observável sem efeito. Limitações do host e cobertura da própria prova ficam no receipt.

Limite de 6 rodadas. Cortáveis: atores dinâmicos, mais fornecedores de rede, entropia como capability pública e generalização para vários bancos. Núcleo: fila limitada, cancelamento, timeout, estado recuperável, perfil de efeitos limitado e validação de fronteira.

## Fase 42: Biblioteca mínima, instalação e release candidata

Estado: `CLOSED_VERIFIED`. Fechamento autorizado sobre a entrega auditada `217ffcf439e484fe07b1d933cf36f440df8cd64b`, com parecer independente PASS e candidato executável `5eb19ae39e1cc667a05a966a302632bcf0c7ac40`. Registro em `docs/project/auditoria-fase42/AX-PHASE42-003_FECHAMENTO.md`.

Entregar. Coleção da stdlib pequena e que já tenha consumidor no projeto: Bytes/Slice de vida útil explícita, buffer limitado, fila circular, mapa fixo e contabilidade decimal conforme escopo. Quando o portador for um adaptador host, identifique a propriedade testada e seu limite. Para cada função marcada formal, declare PRE, POST, erro observável, complexidade/modelo de recursos e alvos que suportam a garantia. Começar pelas rotas usáveis, evitar generalizar removendo checagens em runtime.

Distribuição. Wheel ou artefato equivalente e OCI minimal, pacote reprodutível a partir de fontes e lock, verificação de proveniência de release, SBOM, matriz de suporte e política de compatibilidade de IR, ABI, contrato, wire e dados persistidos. Trilha de upgrade/offline e restore. Comparar corpus de VCs entre ambientes independentes. Ao propor mudança de engine, publicar transições de resultado, tempo e recurso. Distinguir formas de witness não canônicas de mudanças reais de garantia.

Gate. Instalar no piso declarado e em mais uma configuração limpa suportada sem checkout de código. Comparar digest no escopo de distribuição que promete reprodutibilidade e receipts de verificação no escopo semântico. Fluxo cold usa lock e suporte declarado. Smoke C11 e Wasm no perfil prometido e controle negativo de recurso não suportado. O exemplo novo deve usar a stdlib entregue. Reportar todas as funções e propriedades formais claims, com contraprovas de borda. Exercitar instalação da candidata, execução e volta à anterior com dados de teste. Build offline a partir do espelho de dependências previsto quando anunciado.

Limite de 3 rodadas. Cortáveis: plataformas sem runner confirmado, estruturas de baixo uso, UI de release. Núcleo: instalação limpa, estabilidade observável da prova e compatibilidade de projeto. Desempenho e distribuição devem ter escopos de suporte independentes.

## Fase 43: Serviço hospedado opcional e avaliação com modelos live

Estado: `CLOSED_VERIFIED`. Fechamento local no candidato `641c200b82aa5e6b1f90ebf0f53113f472b5a803`, com reauditoria final PASS, aceite expresso de Juan e dispensa da evidência live. Registro em `docs/project/auditoria-fase43/AX-PHASE43-006_FECHAMENTO.md`.

Entregar somente se aprovado o piloto de serviço. Começar com acesso limitado a funções puras de verificação, orçamento por usuário/projeto, backpressure, isolamento por worker, limite de bytes/memória/prazo e métrica de rejeição com backpressure. Especificar retenção verificável de logs, payloads, dumps, métricas, backups e observabilidade, com controles do operador. Recibos de serviço por identidade de tarefa e configuração. Benchmarks live podem usar o oracle local com modelos autorizados. Não dependem de endpoint público.

Gate. Carga sintética legítima em ambiente próprio, saturação sob taxa limitada, cancelamento e medição de custo observado. Requisições excedentes são recusadas antes do trabalho caro e um job não observa os dados de outro. Validação independente da assinatura dos recibos e reexecução amostral das obrigações. Sonda a frio e held-out com resultados por modelo revisados quanto a dependência do operador. Pedido oneroso ou dado proprietário requer autorização e política de retenção previamente aprovadas. Sem essas premissas, o serviço fica em backlog e a F44 local segue.

Limite de 4 rodadas. Cortáveis: UI pública, publicação aberta e diversidade de regiões/modelos. Núcleo quando admitida: isolamento, custo controlado e evidência de retenção. Escopo de ameaça: serviço compartilhado e fronteira de dados, sem afirmar disponibilidade além da janela/volume medidos.

## Fase 44: Dogfood e decisão técnica de v1

Estado: `CLOSED_VERIFIED`. Aceite de Juan sobre `4b54b1c8531788bc7fea5a1ad8aefcfa96b91921`, com parecer PASS e as duas sessões frias liquidadas. Registro em `docs/project/auditoria-fase44/AX-PHASE44-002_FECHAMENTO.md`.

Juan autorizou a abertura sobre o fechamento local da F43 (`c6c25ffb`, árvore `e4fdd1a6`), designado expressamente como base. Abertura em `docs/project/auditoria-fase44/AX-PHASE44-000_ABERTURA.md`.

Entregar. Piloto local do proxy MCP e do processador de lotes em processos reais e com estado durável. Ambos reaproveitam a toolchain e o lock e precisam sofrer uma mudança depois de prontos. Pelo menos uma alteração de política com upgrade válido, um upgrade recusado, uma retomada após falha e uma migração de dados real sobre o store do piloto. Usar uma ferramenta HTTP de teste administrada pelo operador antes de qualquer integração sensível. No proxy, autorização para ferramenta, reserva e orçamento são verificações diferentes. O operador precisa poder desligar o efeito, manter acesso ao ledger e exportar a evidência.

Gate. A partir de um release limpo, reproduzir o pacote das duas aplicações e executar testes integrados com versões de dependência congeladas. No piloto do proxy, cumprir quotas antes de emitir efeito, manter a soma de reservas e gastos dentro do limite, recuperar a janela de incerteza e não repetir automaticamente efeito sem chave. No piloto de lotes, preservar integridade e contagem por chave através de atualização de esquema e interrupção. Sessão fria cria e prova uma política inédita, explica a mudança e não precisa editar host, gravar privilégios ou alterar o lock à mão. Auditor mede casos positivos, negativos e pendentes com ambiente e custo. Encerrar a fase com observações e limites dos dois pilotos. Disponibilidade de endpoint público e metas comerciais ficam em decisões próprias.

Aceite F44-MANUTENCAO — outro agente assume o projeto. O agente A entrega um release do piloto de lotes e o lock. Em sessão separada, sem histórico de A, o agente B recebe somente o release, o manual público e um relato incompleto de um lote retomado que contou um registro duas vezes. B deve reproduzir a falha, localizar o pacote responsável e entregar correção com uma regressão que falhe no release de entrada e passe no candidato. O avaliador conserva o caso original e uma variante de retomada inédita, e reexecuta ambos no candidato junto com os casos válidos de referência. Exija contagem correta sem duplicação, preservação dos casos válidos, escopo de reparo conforme F39 e impacto registrado conforme F40. Arquive comandos, códigos de saída, revisão inicial e final, arquivos alterados e recibos de execução. O controle negativo é o release original falhar no teste de regressão.

Limite de 6 rodadas. Cortáveis: plugins, multi-tenant público, integrações financeiras reais e deploy em plataforma adicional. Núcleo: dois workloads implementáveis, recuperação, edição no projeto e plano operacional de desativação.

## Quadro de decisões do ciclo de expansão

| Próxima decisão | Recomendação | Critério que pode contrariá-la |
| --- | --- | --- |
| Piso e plataforma inicial | Declarar Python 3.11 ou superior após CI limpo no mínimo escolhido, C11 Linux x86_64 como primeiro alvo de aplicação. | A instalação do menor Python não resolve dependências, ou a execução da aplicação exige outro alvo primário. Publicar somente matriz observada. |
| Superfície de projeto | Começar com manifesto simples e lock exato em registry local, sobre o grafo, ferramentas e perfis existentes. | Um projeto com três pacotes não pode manter nomes, versões e invalidação sem uma extensão de representação. Especificar só essa extensão. |
| API hospedada | Opcional depois da distribuição, com admissão do operador. | A evidência mostra que uso local é insuficiente para a tarefa ou para a avaliação, e isolamento/custo são aprovados e testáveis. |
| Forma de release v1 | Aderir ao conjunto de garantias dos dois pilotos e ao âmbito de suporte testado. | Se os pilotos não operam com recuperação de estado, capacidades explícitas e experiência autônoma do agente, a condição técnica da v1 não foi atendida. |

A revisão prioriza implementação complexa já nas primeiras fases e transforma as entregas tardias em consolidação do que o projeto estiver exigindo na prática.
