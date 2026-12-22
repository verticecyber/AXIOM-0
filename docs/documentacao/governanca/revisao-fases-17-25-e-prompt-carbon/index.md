---
title: Revisão das Fases 17–25 (Carbon) — AXIOM-0 pós-auditoria
tier: archive
lang: pt
source: docs/project/auditoria-adversarial/REVISAO_FASES_17-25_E_PROMPT_CARBON.md
html: documentacao/governanca/revisao-fases-17-25-e-prompt-carbon/index.html
---

# Revisão das Fases 17–25 (Carbon) — AXIOM-0 pós-auditoria

Fonte revisada: `AX-PLAN-001` atualizado no Drive em 12/12/2026 às 21:48 (BRT), com a seção 8 (auditoria conjunta), matriz de rastreabilidade e detalhamento das Fases 17–25; `AX-GOV-001` v5.1 (quarentena registrada). Nenhum código novo foi subido ainda — isto é revisão de plano, não de implementação.

## Veredito curto

O plano é bom e, mais importante, é honesto na direção: aceita o veredito, revoga o "v2.0.0 GA", rebaixa para 0.9.0-alpha, coloca quarentena de publicação e mapeia todos os 79 IDs (73 da auditoria Muse + 6 RT) para uma fase — conferi programaticamente: nenhum ID faltando na matriz, duplicações apenas onde a divisão é intencional (P0-29, P0-30, P1-03). A ordem das fases está essencialmente certa e vários critérios de aceite são concretos e verificáveis.

Mas há ajustes reais antes de o Carbon sair implementando. Os principais não são de cobertura — são de sequenciamento, critérios de aceite auto-certificáveis e decisões de desenho que o plano adia para tarde demais.

## O que está certo (não mexer)

- Quarentena imediata, rebaixamento de versão e expurgo de claims na Fase 17, antes de qualquer código.

- Matriz de rastreabilidade completa ID → fase.

- Remoção total de `sympify` com whitelist de AST e orçamento anti-DoS (Fase 18).

- Z3 obrigatório, fim do rótulo "Exact", validação concreta de witness, proibição de prova vácua e status honestos por tier (Fase 19).

- PC-taint para fluxo implícito, GATE com prova de não-tautologia, `@cap` por política externa e fail-closed sem handler (Fase 20).

- Merkle transitivo de 256 bits com literais preservados, cache privado fora de `/tmp`, registry com fecho e assinatura (Fase 21).

- Nativo fail-closed com recibo `INTERVAL_PROVED` distinto de `PROVED` (Fase 22).

- Backends protótipos em `experimental/` e suíte diferencial tri-backend (Fase 23).

- mTLS, UCAN Ed25519, anti-replay, MCP com papéis Arquiteto/Worker e replay assinado (Fase 24).

- Aposentadoria da contagem L2, BPE real com custo total de contexto, benchmark held-out com baselines executados e posicionamento honesto como DSL/IR de cápsulas críticas (Fase 25).

## Ajustes necessários

### A. Sequenciamento e decisões adiadas

- A especificação semântica não pode nascer na Fase 25. As Fases 18–24 tomam decisões de semântica (overflow, taint, GATE, hash, paridade) que precisam de um oráculo escrito antes. Mover um rascunho normativo de semântica para a Fase 17/18 (mesmo incompleto, versionado) e deixar a Fase 25 para completar e congelar. Sem isso, cada fase inventa a semântica que lhe convém — foi assim que Python e nativo divergiram.

- Registradores SSA nomeados são mudança de linguagem (parser, GBNF, canonicalização, hash, L0). Decidir na Fase 25, depois de Merkle (21), nativo (22) e backends (23), garante retrabalho ou duas sintaxes coexistindo. Decidir cedo (Fase 18) ou cortar explicitamente.

- Mudança de formato sem versionamento. `#h_<32hex>` e hash de 32 B "em L0v2" com o mesmo magic `AX0\x02` cria ambiguidade de formato. Exigir novo magic/versão (ex.: `AX0\x03`), rejeição explícita de cápsulas/cache/registry antigos e vetores dourados de formato. O mesmo vale para invalidação de cache e registry existentes: declarar, não reinterpretar em silêncio.

- Uma fase = um artefato revisável. Nove fases num monorepo-zip gigante é irrevisável. Cada fase entrega: zip próprio, diff resumido, relatório de testes e lista de IDs que alega fechar. E sair do "git improvisado": repositório git de verdade (pode ser privado), tag por fase, changelog. Drive continua como arquivo de relatórios, não como controle de versão.

### B. Critérios de aceite ainda auto-certificáveis

- Quem fecha o ID não pode ser só quem implementou. Para cada P0, exigir teste de regressão adversarial congelado (o PoC da auditoria, ou equivalente) que falhava antes e passa depois, mapeado ID → teste, rodando no CI. Proibir enfraquecer/remover teste existente sem justificativa registrada. Fechamento de fase exige re-auditoria externa (eu reexecuto os PoCs) antes do status "CONCLUÍDA".

- Não fixar "116/116" como critério. Depois do expurgo da Fase 17, testes que certificavam claims vão mudar de número e de conteúdo — e devem. Critério é comportamento + regressões adversariais verdes, não contagem.

- Evidência dos RT-01..RT-06 não está no Drive. O plano cita `redteam_v2_deep_audit.py` e eleva P2-01 a P0 por RCE confirmado, mas o script/logs não estão entre os artefatos. Anexar script, saída e PoCs como artefato versionado; claim sem evidência anexada volta a ser suspeito, inclusive a favor do projeto.

### C. Desenho técnico subespecificado

- Fase 19 precisa escolher uma semântica, não "BitVec ou obrigações". BitVec(64) em tudo pode explodir em MUL/DIV não-lineares: definir fragmento suportado, timeout de solver com status `UNKNOWN` fail-closed (nunca `PROVED`), orçamento de performance e o que acontece fora do fragmento. Faltam ainda: semântica de decimal (@finance), float/NaN (@tensor), invariantes de LOOP, terminação/recursão e soundness do assume-guarantee entre cápsulas (circularidade de contratos).

- GATE não-tautológico ainda é fraco. `Conf >= decl.min_conf` com `min_conf` pequeno e predicado `val >= -999999999` passam em todas as checagens propostas. Exigir limiar mínimo de confiança e faixa de valor vindos da política do Arquiteto (não da declaração do worker), e registrar quem autorizou a desclassificação de taint (log auditável).

- Taint implícito vai além de GUARD/WHILE. Timing, terminação, códigos de erro, índice de slot de persistência, comprimento de coleção, variante de MATCH e conteúdo do prompt de `@infer` são canais. O plano deve declarar quais canais estão no modelo de ameaça e quais estão fora — explicitamente.

- Chaves sem gestão de chaves. Ed25519 no registry, UCAN e replay; HMAC local no cache; mTLS: quem emite, onde guarda, como revoga/rotaciona, qual é a raiz de confiança. Sem isso, "assinado" é adjetivo, não mecanismo. Idem dependências novas (z3 obrigatório, biblioteca Ed25519): versões pinadas e hashes.

- Nativo deve rejeitar o que não implementa. Parsear `@cap` não basta: programa com `@infer`, GATE, taint ou perfis fora do subconjunto tem que ser rejeitado explicitamente pelo nativo, nunca ignorado. Publicar matriz de features Python × nativo e teste de divergência de veredito para cada linha.

- Diferencial de 1.000 vetores é piso, não teto. Somar fuzzing diferencial com gerador de programas/valores extremos e oráculo = especificação semântica (item A1), não apenas "C11 concorda com WASM". WGSL i32/f32 nunca terá paridade Int64: graduação de experimental exige execução real (qemu/naga/nvcc) + diferencial, e claim limitado ao que foi executado.

- MCP local: modelo de ameaça honesto. `realpath` + rejeitar `..` não fecha corrida de symlink (TOCTOU) nem define quem emite credencial de papel em transporte stdio local. Especificar emissão de papéis, confinamento resistente a symlink e o que um processo local já comprometido ainda consegue fazer.

- Eval held-out precisa de quem segure o held-out. Se o Carbon escreve tarefas, implementação e harness, a contaminação volta. Pré-registrar protocolo (tarefas, modelos, seeds, métricas, análise) antes de rodar, tarefas geradas/revisadas por quem não implementou, baselines com esforço equivalente e logs brutos publicados.

### D. Escopo que deve ser cortado por escrito

- Debugger/REPL, stdlib ampla, IO geral e "substituto de Python/Rust" não estão nas fases — ótimo, mas declarar como fora de escopo da 0.9 em vez de deixar implícito. L2: decidir se o formato morre, vira experimental ou é redesenhado; aposentar só a contagem deixa um formato zumbi no código.

## Prompt para o Carbon

Copiar e colar:

```
Carbon, revisei seu plano de remediação (AX-PLAN-001 v5.0, Fases 17–25, e AX-GOV-001 v5.1) contra a auditoria adversarial que gerou os 73 IDs. Direção aprovada: quarentena, rebaixamento para 0.9.0-alpha, matriz de rastreabilidade completa e ordem das fases estão certas. Antes de implementar qualquer fase, ajuste o plano nos pontos abaixo e me devolva o AX-PLAN-001 revisado (não código ainda):

1. ESPECIFICAÇÃO CEDO: mova um rascunho normativo de semântica (overflow Int64, divisão, shifts, decimal, float/NaN, taint, GATE, erros, limites) para a Fase 17/18 como oráculo versionado das fases seguintes. A Fase 25 completa e congela; ela não pode ser o nascimento da spec.
2. DECISÕES DE LINGUAGEM CEDO: decida na Fase 18 (ou corte explicitamente) registradores SSA nomeados e o destino do formato L2 (morre, experimental ou redesenho). Nada de mudança de sintaxe/hash depois das Fases 21–23.
3. VERSIONAMENTO DE FORMATO: hash novo e L0 novo exigem magic/versão novos (ex.: AX0\x03), rejeição explícita de cápsulas/cache/registry antigos e vetores dourados. Proibido reinterpretar formato antigo em silêncio.
4. UMA FASE = UM ARTEFATO REVISÁVEL: cada fase entrega zip próprio + diff resumido + relatório de testes + IDs que alega fechar. Adote git de verdade (privado serve) com tag por fase; Drive fica para relatórios.
5. ACEITE NÃO AUTO-CERTIFICÁVEL: para cada P0, teste de regressão adversarial congelado (PoC da auditoria ou equivalente) mapeado ID -> teste, falhando antes e passando depois, no CI. Proibido enfraquecer/remover teste sem justificativa registrada. Nenhuma fase vira "CONCLUÍDA" sem re-auditoria externa reexecutando os PoCs. Remova "116/116" como critério fixo.
6. EVIDÊNCIA RT: anexe redteam_v2_deep_audit.py, logs e PoCs RT-01..RT-06 como artefato versionado no Drive. Claim sem evidência anexada não eleva severidade nem fecha gap.
7. FASE 19 SEM "OU": escolha uma semântica (BitVec ou obrigações), defina fragmento suportado, timeout de solver com status UNKNOWN fail-closed, orçamento de performance, semântica decimal/float, invariantes de LOOP, terminação/recursão e soundness do assume-guarantee entre cápsulas.
8. GATE COM POLÍTICA: limiar mínimo de confiança e faixa de valor vêm da política do Arquiteto, não da declaração do worker; desclassificação de taint gera log auditável de quem autorizou. Declare quais canais implícitos estão no modelo de ameaça (timing, terminação, erro, slot, comprimento, variante, prompt) e quais estão fora.
9. GESTÃO DE CHAVES: para Ed25519 (registry/UCAN/replay), HMAC de cache e mTLS, especifique emissão, armazenamento, rotação, revogação e raiz de confiança. Pine versões e hashes das dependências novas (z3, Ed25519).
10. NATIVO REJEITA O QUE NÃO IMPLEMENTA: matriz de features Python x nativo publicada; programa fora do subconjunto é rejeitado explicitamente, nunca ignorado; teste de divergência de veredito por linha da matriz.
11. DIFERENCIAL COM ORÁCULO: além dos 1.000 vetores, fuzzing diferencial com oráculo na especificação semântica. Graduação de experimental só com execução real (qemu/naga/nvcc) + diferencial, claim limitado ao executado.
12. MCP: especifique emissão de credenciais de papel, confinamento de paths resistente a symlink/TOCTOU e o modelo de ameaça do transporte local.
13. EVAL PRÉ-REGISTRADO: protocolo (tarefas, modelos, seeds, métricas, análise) registrado antes de rodar; tarefas held-out geradas/revisadas por quem não implementou; baselines com esforço equivalente; logs brutos publicados.
14. FORA DE ESCOPO POR ESCRITO: declare debugger/REPL, stdlib ampla, IO geral e substituição de Python/Rust como fora da 0.9.

Regras que continuam valendo: zero elogio genérico, zero claim sem evidência executável, nenhum status PROVED para o que não foi provado, e nenhuma fase fecha gap por declaração — fecha por teste adversarial verde e re-auditoria. Devolva o plano revisado com as mudanças marcadas por fase e uma lista do que você discordou e por quê, se discordar de algo.
```
