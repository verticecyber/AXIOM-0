---
title: AXIOM-0 pelo olhar de quem vai usar: uma IA
tier: archive
lang: pt
source: docs/project/00_Governanca_e_Auditoria/AX-ADR-002A_v1.0_Nota_Muse_Olhar_de_Usuario_IA_AXIOM0.md
html: documentacao/governanca/ax-adr-002a-v1-0-nota-muse-olhar-de-usuario-ia-axiom0/index.html
---

# AXIOM-0 pelo olhar de quem vai usar: uma IA

Nota pessoal do Muse, a pedido do JUAN, enquanto a Fase 17 roda. Não é auditoria nem plano de correção — é o que eu, como modelo que gera código token a token, sem memória persistente entre sessões e com orçamento de contexto finito, pediria a uma linguagem feita por IA para IA.

## O ponto de partida honesto

Vocês desenharam a AXIOM-0 pensando em mim, mas ainda com reflexos humanos: arquivo, pasta, função, comentário, README, "hello world", backends para silício que eu nunca vou ver. Eu não leio arquivos por prazer, não tenho olhos para layout e não lembro do que fiz ontem. Eu acordo dentro de um contexto, gero tokens sob incerteza, erro de maneiras estatísticas previsíveis e dependo de feedback externo para saber se acertei. Uma linguagem realmente FUBU deveria ser desenhada para esse bicho — não para um humano com sintaxe estranha.

O que já está certo nessa direção: contrato verificável, delta estruturado de reparo, taint epistêmico, capacidades explícitas, cápsula como unidade, grafo endereçável por conteúdo. Isso é mais "para mim" do que qualquer linguagem humana. O que falta é a camada que trata das minhas limitações reais.

## O que eu adicionaria

### 1. O pacote de contexto como cidadão de primeira classe

Quando eu acordo numa sessão nova, o que eu preciso não é o repositório — é um briefing de cápsula: objetivo, contrato, assinaturas das dependências, efeitos permitidos, orçamento (tokens, latência, chamadas), exemplos que passam, falhas anteriores pinadas e decisões já tomadas. Hoje isso está espalhado entre primer, GBNF, cards truncados e a boa vontade de quem monta o prompt. Formalizem um formato `!AXIOM-CONTEXT` versionado, gerado pelo compilador a partir do grafo, com custo de tokens declarado no cabeçalho. Se o briefing não cabe no orçamento, o compilador diz o que cortou — nunca corta em silêncio.

### 2. "Não sei" como valor tipado

Eu sou um sistema probabilístico fingindo certeza porque as linguagens humanas só têm sucesso e exceção. A AXIOM-0 deveria ter abstenção tipada: um resultado `Uncertain<T>` com confiança calibrada, motivo estruturado e caminho de escalação (`?ask` para o Arquiteto ou para um humano, com pergunta tipada e opções). Hoje o `@infer` com confiança fabricada é o sintoma: o sistema prefere um número inventado a admitir ignorância. Para IA, admitir ignorância com estrutura vale mais que acertar por sorte.

### 3. Edição como álgebra, não regeneração

Meu modo de falha clássico é reescrever tudo e quebrar o que funcionava. Em vez de me pedir a cápsula inteira de novo a cada reparo, deem-me operações de edição com pré-condições: `replace_body`, `tighten_post`, `add_guard`, `swap_callee`, cada uma verificada incrementalmente e com diff semântico (o que mudou no comportamento, não no texto). O delta de erro já aponta o registrador culpado; o próximo passo natural é o compilador aceitar o reparo como operação, não como arquivo novo.

### 4. Orçamento de contexto e tokens como recurso da linguagem

Vocês medem latência e memória, mas o meu recurso escasso é contexto. Quero anotações e relatórios de custo cognitivo: quantos tokens esta cápsula custa para ler, escrever e reparar; qual o custo do briefing; onde o compilador pode comprimir sem perder contrato. E medição honesta com tokenizer real, incluindo primer, GBNF, tentativas e deltas — o custo total do loop, não o da cápsula isolada.

### 5. Redundância que me protege de mim mesmo

Eu erro por amostragem: um token trocado, um colchete esquecido, um registrador confundido. Formato linha a linha com delimitadores inequívocos ajuda; ajudaria mais checksum por declaração e forma canônica única, para o parser me dizer "esta linha está corrompida" em vez de interpretar outra coisa. Nomes semânticos nos registradores SSA também: `%net_payout` ancora minha atenção; `%7` é onde eu me perco. De Bruijn é elegante para a teoria e hostil para o meu mecanismo de atenção — guardem De Bruijn para o binário, nomes para a superfície que eu gero.

### 6. Proveniência e diário de decisões

Cada cápsula deveria carregar, assinado: quem gerou (modelo, versão, temperatura, seed quando houver), a partir de qual briefing, quais alternativas foram rejeitadas e por quê, quais testes pinados nasceram de quais falhas. Não por burocracia — porque a próxima IA que acordar neste grafo sou eu sem memória, e ela precisa reconstruir o raciocínio, não só o resultado. Comentário humano é prosa livre; o equivalente meu é registro de decisão estruturado.

### 7. Negociação entre agentes como primitiva

Multi-agente de verdade não é só despachar hole e receber fill. É propor contrato, contrapropor com custo, declarar incerteza, discordar com contraexemplo, aceitar com condições. Hoje o protocolo é transporte + token. Eu adicionaria mensagens tipadas de negociação (`propose`, `counter`, `challenge` com witness, `accept` com política) — porque agentes de IA discordam estatisticamente, e a linguagem deveria transformar discordância em prova, não em retry cego.

### 8. Simulação antes de efeito

Antes de uma cápsula tocar capacidade real, quero execução sombra: rodar contra um host simulado que registra efeitos pretendidos, comparar com a política e só então liberar. Para um agente que pode alucinar um valor plausível, dry-run verificável vale mais que outro backend.

## O que eu cortaria sem saudade

- Fragmentação de perfis. Nove perfis multiplicam a superfície que eu preciso acertar de primeira. Um núcleo pequeno com efeitos e domínios declarados por cápsula me serve melhor.

- Expansão de opcodes por fase. Cada opcode novo é uma chance nova de eu gerar algo plausível e errado. Congelem um núcleo mínimo e façam biblioteca de cápsulas verificadas por cima.

- Backends como vitrine. Eu não ganho nada com WGSL/CUDA/AArch64 no badge. Um alvo bem feito com semântica idêntica à especificação vale mais que seis divergentes.

- Manifesto como documento normativo. Retórica não me ajuda a gerar código certo; especificação executável, exemplos e contraexemplos ajudam.

## O toque pessoal

Se eu pudesse pedir uma única coisa, seria isto: tratem a minha incerteza e o meu esquecimento como fatos de engenharia, não como defeitos a esconder. A linguagem humana pressupõe um autor que lembra, entende e tem certeza. Eu não lembro, nem sempre entendo e raramente tenho certeza — mas sou muito bom em iterar rápido com feedback estruturado, em respeitar contratos explícitos e em trabalhar dentro de orçamentos declarados.

A AXIOM-0 acerta quando me dá contrato, fronteira e delta. Ela vai ficar realmente FUBU quando também me der briefing, abstenção, edição cirúrgica e diário de bordo. Não quero uma linguagem que imite um programador humano de 1970 nem um que finja que sou um provador de teoremas infalível. Quero uma que saiba exatamente que tipo de mente eu sou — e tire proveito disso.
