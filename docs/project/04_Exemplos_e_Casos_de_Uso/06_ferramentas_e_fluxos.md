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

**O que a prova garante.** O nó está provado sob a SPEC do hole; a página traz os comandos reais de axiom context (pack com orçamento e ledger) e do journal de proveniência.

**Pontos da linguagem:** `axiom context`, `.axjournal.json`, `?hole + @node`.

**Experimente.** Rode axiom context com orçamento mínimo e veja o ledger TRUNCATED: em vez de corte silencioso.

**Fluxo real (contexto + journal).**

```bash
# briefing determinístico do alvo, com orçamento de tokens e ledger:
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 4000

# com orçamento apertado o corte é declarado, nunca silencioso:
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 50

# o journal .axjournal.json (assinado Ed25519, ortogonal ao #h3_) é
# produzido pela sessão de negociação/swarm (Fases 30/32/34) e pode ser
# passado de volta como proveniência ao briefing:
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#total_final' --journal <arquivo.axjournal.json>
```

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

**O que a prova garante.** A edição é um operador tipado sobre a AST que reverifica well-formedness, estático e regressão antes de emitir o L1 editado; a página traz o comando axiom edit real e o check do resultado.

**Pontos da linguagem:** `axiom edit add_guard`, `álgebra de edição verificada`.

**Experimente.** Aplique add_guard antes do DIV e reexecute axiom check na saída da edição.

**Fluxo real (edição verificada).** Antes: o corpo é só o `DIV` (arquivo acima). Depois da edição, o guarda entra antes da instrução do fault-slice e o resultado é re-emitido:

```bash
axiom edit examples/casos_de_uso/28_edicao_guard.ax \
  --op add_guard --node '#divisao_base' --before '%quociente' \
  --cond 'd != 0' --else-ret 'Rejected(0)' -o /tmp/div_guarded.ax
# a saída é um .ax completo e reverificado (well-formed + estático + regressão):
axiom check /tmp/div_guarded.ax --json
```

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

**Verificar:** `axiom check examples/casos_de_uso/29_negociacao_spec.ax --json` → esperado `PARTIAL_REJECTED`.

**O que a prova garante.** Sozinho o arquivo é rejeitado na CLI como PARTIAL_REJECTED (módulo sem @node executável); no fluxo negociado o worker refuta com prova reexecutada no Z3 do arquiteto — bluff custa quota. A página traz o comando do driver multi-processo.

**Pontos da linguagem:** `?hole contraditório`, `MSG_CHALLENGE_SPEC`, `axiom negotiate`.

**Experimente.** Rode o par axiom negotiate sobre este arquivo e um cliente challenge: o arquiteto confirma a contradição antes de aceitar.

**Fluxo real (negociação multi-processo).** O par abaixo usa PKI do operador (ver Fase 34); o resumo é a forma abreviada:

```bash
# arquiteto (servidor) — anuncia a porta efêmera em JSON:
axiom negotiate --role server --source examples/casos_de_uso/29_negociacao_spec.ax \
  --hole '#preco_final' --architect-did <DID_ARQ> --worker-did <DID_WRK> \
  --trust trust_roots.json --signing-key arch.pem \
  --cert srv.pem --key srv.key.pem --ca ca.pem --peer-cert cli.pem \
  --journal-out server.axjournal.json --port 0

# worker (cliente) — refuta a spec contraditória com prova Z3:
axiom negotiate --role client --source examples/casos_de_uso/29_negociacao_spec.ax \
  --hole '#preco_final' --architect-did <DID_ARQ> --worker-did <DID_WRK> \
  --trust trust_roots.json --signing-key wrk.pem \
  --cert cli.pem --key cli.key.pem --ca ca.pem --peer-cert srv.pem \
  --host 127.0.0.1 --port <PORTA> --server-name localhost \
  --action challenge --challenge-kind PRE_POST_CONTRADICTION \
  --witness-json '{"x": 1}' --journal-out client.axjournal.json
```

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

**O que a prova garante.** O nó está provado; a página traz os comandos reais axiom pkg publish/resolve pelo #h3_ endereçado por conteúdo.

**Pontos da linguagem:** `registry`, `#h3_<32hex>`, `axiom pkg publish/resolve`.

**Experimente.** Publique, resolva pelo #h3_ impresso e adulterar um byte do pacote deve ser detectado na resolução.

**Fluxo real (publicação endereçada por conteúdo).**

```bash
# publica a cápsula provada e imprime o #pkg3_ e os #h3_ do fecho:
axiom pkg publish examples/casos_de_uso/30_registro_publicacao.ax --registry <dir>

# resolve de volta pelo hash (a assinatura Ed25519 do pacote é conferida):
axiom pkg resolve '#h3_<32hex>' --registry <dir>
axiom pkg list --registry <dir>
```
