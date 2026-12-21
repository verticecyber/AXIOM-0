# Ferramentas e fluxos

Os fluxos das Fases 30–34 sobre os mesmos exemplos: contexto/journal, edição cirúrgica verificada, negociação anti-bluff e publicação por hash.

## 27 — Contexto para agente + journal de proveniência

**Problema real.** Dar ao agente apenas o contexto do nó/buraco certo e registrar as tentativas rejeitadas com assinatura.

```axiom
!AXIOM v0.1 @core

?hole #taxa_servico
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= 0 AND OUT <= 100000

@node #total_final
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= base AND OUT <= base + 100000
  BODY:
    %taxa = HOLE #taxa_servico [base]
    %total = ADD [base, %taxa]
    RET %total
```

**Verificar:** `axiom check examples/casos_de_uso/27_contexto_e_jornal.ax --json` → esperado `PROVED`.

**O que a prova garante.** O nó está provado sob a SPEC do hole; o fluxo de ferramentas (context pack com orçamento e journal assinado) está detalhado na página do caso.

**Pontos da linguagem:** `axiom context`, `.axjournal.json`, `?hole + @node`.

**Experimente.** Rode axiom context com orçamento mínimo e veja o ledger TRUNCATED: em vez de corte silencioso.

## 28 — Edição cirúrgica add_guard

**Problema real.** Inserir uma guarda de divisão por zero num nó existente sem reescrever o corpo à mão.

```axiom
!AXIOM v0.1 @core

@node #divisao_base
  IN: [n: Int64, d: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: n >= 0 AND n <= 1000000 AND d >= 1 AND d <= 1000000
    POST: OUT >= 0 AND OUT <= n
    TEST: [100, 4] => 25
  BODY:
    %quociente = DIV [n, d]
    RET %quociente
```

**Verificar:** `axiom check examples/casos_de_uso/28_edicao_guard.ax --json` → esperado `PROVED`.

**O que a prova garante.** A edição é um operador tipado sobre a AST que reverifica well-formedness, estático e regressão — a página mostra o antes/depois com o comando real.

**Pontos da linguagem:** `axiom edit add_guard`, `álgebra de edição verificada`.

**Experimente.** Aplique add_guard antes do DIV e reexecute axiom check na saída da edição.

## 29 — Spec impossível negociada (anti-bluff)

**Problema real.** O arquiteto propôs POST contraditórias (OUT >= 900000 e OUT <= 500): nenhum fill pode satisfazê-las.

```axiom
!AXIOM v0.1 @core

?hole #preco_final
  IN: [base: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE: base >= 0 AND base <= 1000000
    POST: OUT >= 900000
    POST: OUT <= 500
```

**Verificar:** `axiom check examples/casos_de_uso/29_negociacao_spec.ax --json` → esperado `REJECTED`.

**O que a prova garante.** Sozinho o arquivo é rejeitado (módulo sem @node executável); no fluxo negociado o worker refuta com prova reexecutada no Z3 do arquiteto — bluff custa quota. A página mostra o driver multi-processo real.

**Pontos da linguagem:** `?hole contraditório`, `MSG_CHALLENGE_SPEC`, `axiom negotiate`.

**Experimente.** Rode o par axiom negotiate sobre este arquivo e um cliente challenge: o arquiteto confirma a contradição antes de aceitar.

## 30 — Publicação endereçada por conteúdo (#h3_)

**Problema real.** Publicar uma cápsula verificada e recuperá-la pelo hash do fecho transitivo, sem depender de nome/versão soltos.

```axiom
!AXIOM v0.1 @core

@node #carimbo_publicacao
  IN: [versao: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE: versao >= 1 AND versao <= 1000000
    POST: OUT >= 1 AND OUT <= 2000000
    TEST: [7] => 14
  BODY:
    %dobro = ADD [versao, versao]
    RET %dobro
```

**Verificar:** `axiom check examples/casos_de_uso/30_registro_publicacao.ax --json` → esperado `PROVED`.

**O que a prova garante.** O nó está provado; a publicação endereçada por conteúdo e a assinatura Ed25519 do registry são exercitadas no comando da página.

**Pontos da linguagem:** `registry`, `#h3_<32hex>`, `axiom pkg publish/resolve`.

**Experimente.** Publique, resolva pelo #h3_ impresso e adulterar um byte do pacote deve ser detectado na resolução.
