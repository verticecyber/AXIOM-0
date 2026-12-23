---
title: AX-ADR-002: Ergonomia Cognitiva AI-First e Camada FUBU v0.10 (Revisão sob Perspectiva de Utilizador IA — Muse)
tier: archive
lang: pt
source: docs/project/00_Governanca_e_Auditoria/AX-ADR-002_Ergonomia_Cognitiva_AI-First_e_Camada_FUBU_v0.10_(Revisao_de_Utilizador_IA___Muse).md
html: documentacao/governanca/ax-adr-002-ergonomia-cognitiva-ai-first-e-camada-fubu-v0-10-revisao-de-utilizador-ia-muse/index.html
---

# AX-ADR-002: Ergonomia Cognitiva AI-First e Camada FUBU v0.10 (Revisão sob Perspectiva de Utilizador IA — Muse)

## Metadados de Auditoria

- ID do Artefato: AX-ADR-002

- Versão: v1.0

- Data: 12/12/2026

- Status: VALIDATED & APPROVED FOR ROADMAP (AX-PLAN-001 v5.2)

- Artefatos Predecessores / Dependências: AX-GOV-001 (v5.3), AX-PLAN-001 (v5.1), AX-ADR-001 (v1.0), AX-PHASE17-001 e AX-ADR-002A (OLHAR_DE_USUARIO_IA_AXIOM0.md — Nota de Utilizador IA do modelo Muse)

- Evidência de Validação: Alinhamento formal com as 14 travas metodológicas do Ciclo de Remediação (Fases 17–25) sem inflação de opcodes e estruturação da Trilha Cognitiva v0.10 (Fases 30–32, renumeradas em 2026-12-14 — ver nota de renumeração nas decisões ADR-002.3+).

- Resumo de Alterações (Changelog v1.0): Formalização das 7 decisões arquiteturais (ADR-002.1 a ADR-002.7) derivadas da análise ergonómica de um modelo LLM externo (Muse) atuando como utilizador real da linguagem (sem memória persistente entre sessões, orçamento finito de contexto e amostragem autoregressiva sob incerteza), separando rigorosamente as absorções imediatas de desvio zero (Fases 18, 20, 23 e 25) das novas fases pós-remediação (Fases 26, 27 e 28), incluindo a ressalva técnica contra checksums aritméticos gerados por logits.

## 1. Síntese Executiva e Matriz de Alocação no Roadmap

A nota técnica OLHAR_DE_USUARIO_IA_AXIOM0.md avaliou a AXIOM-0 sob o ponto de vista fenomenológico de quem escreve e repara cápsulas: um modelo estocástico autoregressivo que acorda sem memória episódica entre sessões, opera sob janela de contexto finita e falha por regeneração destrutiva ou confiança mal calibrada.

Para preservar a disciplina de engenharia e segurança do ciclo v0.9.0-alpha (Fases 17–25) — respeitando inclusive o pedido explícito do próprio Muse para congelar a expansão de opcodes e cortar backends de vitrine — as propostas foram divididas em dois blocos estritos:

| Proposta do Utilizador IA (Muse) | Decisão Arquitetural | Alocação no Roadmap (AX-PLAN-001 v5.2) | Impacto na ISA (Opcodes) |
| --- | --- | --- | --- |
| 5. Registradores SSA semânticos (%net_payout) + De Bruijn restrito ao binário + proteção por linha | ADR-002.1 |  |  |
| Cortes: Fim de expansão de opcodes e fim de backends como vitrine | ADR-002.1 |  |  |
| 2. "Não sei" como valor tipado (abstenção calibrada e escalação estruturada) | ADR-002.2 |  |  |
| 4. Orçamento e custo cognitivo real do loop completo (tokenizer real) | ADR-002.2 |  |  |
| 1. Pacote de contexto como cidadão de primeira classe (!AXIOM-CONTEXT) | ADR-002.3 |  |  |
| 6. Proveniência assinada, diário de decisões e Corte de fragmentação de 9 perfis | ADR-002.4 |  |  |
| 3. Edição como álgebra verificada (replace_body, add_guard, tighten_post), não regeneração | ADR-002.5 |  |  |
| 8. Simulação antes de efeito (execução sombra contra política) | ADR-002.6 |  |  |
| 7. Negociação tipada entre agentes (propose, counter, challenge com witness, accept) | ADR-002.7 |  |  |

## 2. Registro Formal de Decisões Arquiteturais (ADR-002.1 a ADR-002.7)

## ADR-002.1 — Registradores SSA Semânticos em L1, Congelamento Estrito da ISA e Checksums Computados Exclusivamente pelo Compilador

- Contexto e Gargalo: Registradores puramente numéricos (%0..%39) degradam o mecanismo de atenção self-attention de Transformers em cápsulas médias, causando troca acidental de operandos do mesmo tipo. Simultaneamente, o utilizador IA sugeriu checksum por declaração para detectar corrupção de amostragem e pediu o congelamento da ISA contra inflação de opcodes.

- Decisão Adotada:

- Na Fase 18 (AX-PARSE-SAFE): A superfície textual L1 adota registradores SSA semânticos nomeados (%[a-z][a-z0-9_]{0,31}, ex.: %net_payout, %tax_cents), enquanto a indexação posicional canónica De Bruijn fica 100% restrita ao formato binário AX0\x03 (Fase 21) para preservar equivalência alfa em #h3_&lt;32hex&gt;.

- Trava Global de ISA: Nenhum novo opcode será adicionado entre as Fases 18 e 28. Funcionalidades reutilizáveis entram como pacotes/cápsulas verificadas sobre a ISA existente.

- Separação entre Delimitador de Geração e Checksum de Transporte: O LLM nunca calcula nem emite checksums hexadecimais durante a geração de código L1; a integridade de geração é garantida por delimitadores fechados obrigatórios por instrução (RT-02, Fase 18), validação total da tabela de símbolos e decodificação GBNF sem curingas. Checksums SHA-256 por declaração são anexados e verificados exclusivamente pelo compilador nos envelopes de briefing (!AXIOM-CONTEXT) e persistência (AX0\x03).

- Impacto Mensurável (IA & Hardware): Redução direta de erros de register-aliasing em geração autoregressiva sem perder O(1) de deduplicação alfa em AX0\x03 e 0 ciclos extras no código C11/Wasm/x86_64 emitido.

- Alternativas Descartadas: Exigir que o próprio LLM gere um sufixo CRC32/hash por linha em L1. Motivo técnico da rejeição: Transformers não computam funções hash criptográficas ou CRC aritmético num passe forward de logits; exigir checksum gerado pelo modelo causaria &gt;90% de rejeições sintáticas espúrias em código semanticamente correto.

## ADR-002.2 — Abstenção Epistémica Tipada (RET Escalated / Uncertain) e Contabilidade Cognitiva do Loop Completo (Fases 20 e 25)

- Contexto e Gargalo: Linguagens convencionais forçam agentes probabilísticos a simular certeza binária (valor ou erro fatal). Além disso, medir apenas os tokens estáticos do arquivo .ax final oculta o verdadeiro custo cognitivo pago pelo agente (primer, contexto, gramática, tentativas falhas e relatórios !AXIOM-DELTA).

- Decisão Adotada:

- Na Fase 20 (AX-TAINT-CAP): Sem criar novos opcodes, padroniza-se o envelope canónico de abstenção epistémica usando as primitivas algébricas já existentes (Union[Ok: T, Uncertain: #EscalationAsk], onde #EscalationAsk é Record[conf_bps: Int64, reason_code: Int64, question_id: Int64]) aliado ao caminho nativo RET Escalated(code) (tag = 3 / AX_TAG_ESCALATED já definido em spec/SPEC_v0.9_Semantic_Draft.md). Quando @infer não dispõe de logprobs reais (conf_bps = 0 fail-closed) ou cai na zona cinzenta abaixo de policy.min_conf, a cápsula abstém-se de forma tipada e auditável em vez de fabricar confiança.

- Na Fase 25 (AX-EVAL-REAL): O protocolo pré-registrado AX-EVAL-PROTO-001 passa a medir obrigatoriamente o Custo Cognitivo Total do Loop (Total_Loop_BPE_Tokens) via tokenizer real (tiktoken / HF): Tokens(Primer + Briefing + Scoped_GBNF) + Σ Tokens(Attempt_i + Delta_i) até a convergência ou falha, comparado sob esforço equivalente contra python3 e rustc.

- Impacto Mensurável (IA & Hardware): Eliminação de execuções de efeito (@cap) baseadas em confiança fabricada e métrica 100% honesta de eficiência de janela de contexto por tarefa resolvida.

- Alternativas Descartadas: Criar um novo tipo primitivo mágico Uncertain hardcoded no runtime C11 com opcodes dedicados. Motivo: Violaria o congelamento da ISA (ADR-002.1) quando Union algébrico + AX_TAG_ESCALATED já expressam a semântica exata com verificação exaustiva em MATCH no Z3. Renumeração (2026-12-14): as decisões ADR-002.3–002.7 foram especificadas para as Fases 26–28 do ciclo v0.10; com a alocação de 26–29 às fases corretivas pós-ciclo no AX-PLAN-001, as referências de fase neste registro passam a 30–32 pelo mapa individual 26→30 (AX-CONTEXT-JOURNAL), 27→31 (AX-EDIT-ALGEBRA), 28→32 (AX-NEGOTIATE) (conteúdo das decisões inalterado).

## ADR-002.3 — Pacote de Contexto Determinístico como Cidadão de Primeira Classe (!AXIOM-CONTEXT v0.1 — Fase 30)

- Contexto e Gargalo: Ao iniciar uma sessão sem memória, o agente hoje recebe fragmentos ad-hoc (primer solto, cards truncados ou arquivos .ax inteiros que desperdiçam contexto com corpos irrelevantes de outras cápsulas).

- Decisão Adotada: Na Fase 30 (AX-CONTEXT-JOURNAL), o compilador passa a gerar e validar o formato normativo versionado !AXIOM-CONTEXT v0.1 (axiom context --budget-tokens e tool MCP axiom_context_pack). O cabeçalho declara o custo exato em tokens BPE (TOKENS_USED: K / N) e o digest CONTEXT_SHA256 anexado pelo compilador. O corpo reúne deterministicamente por ordem estrita de prioridade:

- Contrato da cápsula alvo (IN, OUT, CAPS, BUDGET, THEORY, SPEC com PRE/POST/INV/DECREASES);

- Assinaturas e contratos públicos das dependências diretas (sem os seus BODY: internos) + limites aplicáveis de policy.axpolicy.json;

- Vetores TEST: existentes e PINNED_TEST: nascidos de regressões anteriores;

- Resumo estruturado de tentativas/decisões anteriores do .axjournal.json (se couber no orçamento). Se o pacote exceder --budget-tokens N, o compilador poda apenas os níveis inferiores e emite obrigatoriamente o manifesto TRUNCATED: [item_id (tokens_omitted), ...] — truncamento silencioso é proibido.

- Impacto Mensurável (IA & Hardware): Inicialização cold-start de qualquer agente em O(cone local) tokens em vez de O(repositório), com garantia matemática de que nenhuma restrição de contrato/política foi omitida silenciosamente.

- Alternativas Descartadas: RAG vetorial heurístico sobre o repositório. Motivo: Busca por embedding pode omitir uma cláusula DENY ou RULE: de tipo, induzindo o modelo a gerar código inválido na primeira tentativa.

## ADR-002.4 — Proveniência Assinada Fora da Banda Semântica (.axjournal.json) e Unificação de Perfis (!AXIOM v1.0 — Fase 30)

- Contexto e Gargalo: Comentários em prosa livre não permitem reconstruir de forma verificável quais alternativas já falharam em sessões passadas. Paralelamente, exigir que o agente escolha entre 9 perfis de cabeçalho (@core, @verified, @systems, @tensor, @finance, @stochastic, @async, @edge, @multitheory) multiplica erros sintáticos na primeira linha.

- Decisão Adotada:

- Diário Estruturado Assinado (.axjournal.json): Cada pacote/cápsula pode ser acompanhado por um sidecar JSON canónico assinado em Ed25519 contendo: identidade do gerador (agent_did, model_id, temperature, seed), context_sha256 do !AXIOM-CONTEXT utilizado, lista de tentativas rejeitadas (attempt_hash, stage, witness, delta_digest) e mapeamento causal pinned_test -&gt; source_failure_id. Por residir fora da árvore Merkle semântica AX0\x03, duas IAs distintas que sintetizem a mesma função continuam convergindo para o mesmíssimo #h3_&lt;32hex&gt; sem perder a memória histórica auditável.

- Desfragmentação de Perfis (!AXIOM v1.0): Unificação dos 9 perfis num cabeçalho único !AXIOM v1.0, movendo a ativação de teorias e efeitos para metadados explícitos por cápsula (THEORY: [Int64, Decimal&lt;2&gt;], CAPS: [...], BUDGET: [...]), com tradutor automático lossless axiom migrate para módulos !AXIOM v0.1.

- Impacto Mensurável (IA & Hardware): Zero repetição de caminhos já refutados pelo Z3 entre sessões de agentes distintos e eliminação de 100% das falhas de PROFILE_ISOLATION_CHECK causadas por cabeçalho de módulo errado.

- Alternativas Descartadas: Embutir model_id, seed e histórico de falhas dentro do binário AX0\x03 que alimenta o hash #h3_. Motivo: Quebraria a propriedade fundamental do endereçamento por conteúdo semântico (código idêntico teria hashes diferentes dependendo do modelo ou horário em que foi gerado).

## ADR-002.5 — Álgebra de Edição Cirúrgica com Pré-Condições e Diff Semântico (!AXIOM-SEMANTIC-DIFF — Fase 31)

- Contexto e Gargalo: Pedir a um LLM que reescreva uma cápsula de 25 instruções para corrigir um único DIV sem guarda no registrador %ratio frequentemente introduz regressões colaterais em linhas que já funcionavam.

- Decisão Adotada: Na Fase 31 (AX-EDIT-ALGEBRA), o compilador e o axiom mcp expõem operadores algébricos atómicos sobre o AST/grafo vivo:

- add_guard(node, before_reg, predicate, else_ret)

- replace_instr(node, target_reg, new_op_expr)

- replace_body(node, new_body_only) (preservando IN/OUT/CAPS/SPEC imutáveis por construção)

- swap_callee(node, call_reg, new_callee_ref)

- tighten_post(node, extra_post_clause) e weaken_pre(node, new_pre) (restritos por role_token Ed25519 ao papel architect, respeitando P0-25). Cada operador valida pré-condições estruturais, re-executa o Z3 incrementalmente e devolve um recibo !AXIOM-SEMANTIC-DIFF v0.1 descrevendo o que mudou matematicamente no comportamento (ex.: subdomínio de entradas agora rejeitado por GUARD, fortalecimento provado POST_new =&gt; POST_old, preservação de terminação).

- Impacto Mensurável (IA & Hardware): Redução de ~70–85% nos tokens emitidos durante ciclos de reparo !AXIOM-DELTA e impossibilidade estrutural de um Worker alterar SPEC: ou apagar TEST: ao aplicar um add_guard ou replace_instr.

- Alternativas Descartadas: Patches textuais estilo unified diff / regex linha-a-linha. Motivo: LLMs erram contagens de linhas em hunks @@ -l,s +l,s @@, gerando patches corrompidos.

## ADR-002.6 — Execução Sombra Verificável (axiom simulate / !AXIOM-SHADOW-EFFECTS — Fase 31)

- Contexto e Gargalo: Mesmo um código estaticamente tipado e provado quanto a limites numéricos pode emitir uma sequência de chamadas @cap indesejada perante dados concretos complexos antes do agente ou operador humano inspecionar os efeitos reais.

- Decisão Adotada: Na Fase 31 (AX-EDIT-ALGEBRA), introduz-se o motor de Execução Sombra (axiom simulate / MCP axiom_simulate): a cápsula executa sobre o runtime determinístico conectada exclusivamente a handlers simulados derivados de policy.axpolicy.json e fixtures declaradas (zero toque em rede, disco ou banco real). O motor grava todos os efeitos pretendidos (CALL cap.Op, CALL #extern, mutações PERSIST_* staged) num recibo assinado !AXIOM-SHADOW-EFFECTS v0.1, verifica invariantes temporais/quantitativos da política (ex.: soma total debitada, ordem Read -&gt; Write, idempotência) e emite um token de liberação shadow_clearance exigível antes da execução em produção.

- Impacto Mensurável (IA & Hardware): Barreira dry-run 100% determinística para agentes autónomos operarem sobre capacidades críticas sem risco de efeito colateral irreversível por alucinação semântica plausível.

- Alternativas Descartadas: Sandboxing apenas por containers SO (Docker/seccomp) tocando réplicas reais pesadas. Motivo: Lento para loop interno de agente (&lt; 5 ms requerido) e não produz rastro semântico tipado ao nível de @cap.

## ADR-002.7 — Negociação Multi-Agente Tipada Assistida por Z3 (!AXIOM-MSG v0.3 — Fase 32)

- Contexto e Gargalo: Num enxame real de modelos heterogéneos, o contrato inicial escrito por um modelo Arquiteto pode ser matematicamente irrealizável (PRE fraca demais para garantir POST sem overflow Int64, ou BUDGET: [Steps&lt;=10] insuficiente). Num protocolo puramente DISPATCH_HOLE / SUBMIT_FILL, o Worker fica preso em retry cego fadado ao fracasso.

- Decisão Adotada: Na Fase 32 (AX-NEGOTIATE), o protocolo !AXIOM-MSG (já sobre mTLS 1.3 + axucan2. Ed25519 da Fase 24) ganha 5 primitivas tipadas de negociação verificadas pelo solver:

- MSG_PROPOSE_SPEC: Arquiteto propõe contrato ?hole + política + orçamento.

- MSG_CHALLENGE_SPEC: Worker contesta o contrato anexando uma prova formal verificável pelo Z3 — seja um witness concreto x onde PRE(x) exige overflow para atingir POST, seja uma refutação UNSAT de PRE ∧ BODY_constraints ∧ POST. O nó do Arquiteto valida a prova no Z3 antes de aceitar a contestação (zero bluff ou preguiça de Worker).

- MSG_COUNTER_BUDGET: Worker apresenta implementação provada em PRE/POST mas solicita ajuste explícito de envelope (Steps, Mem, Latency) com telemetria/prova de custo mínimo.

- MSG_ESCALATE_UNCERTAIN: Worker devolve abstenção estruturada (ADR-002.2) com pergunta tipada e opções finitas quando a especificação é sub-determinada.

- MSG_ACCEPT_POLICY: Arquiteto assina a revisão de contrato/orçamento em Ed25519, atualizando o grafo transacional e o .axjournal.json.

- Impacto Mensurável (IA & Hardware): Elimina loops mortos de retry em especificações defeituosas do Arquiteto, convertendo discordância estatística entre modelos em contraexemplos Z3 verificáveis em milissegundos.

- Alternativas Descartadas: Negociação em linguagem natural livre via chat entre agentes. Motivo: Vulnerável a prompt injection inter-agentes, alto custo de tokens e ausência de verificação formal contra Workers preguiçosos (reward-hacking).
