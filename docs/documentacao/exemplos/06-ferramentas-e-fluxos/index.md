---
title: Ferramentas e fluxos
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/06_ferramentas_e_fluxos.md
html: documentacao/exemplos/06-ferramentas-e-fluxos/index.html
---

# Ferramentas e fluxos

Os fluxos das Fases 30–34 sobre os mesmos exemplos: contexto/journal, edição cirúrgica verificada, negociação anti-bluff e publicação por hash.

## 27 — Contexto para agente + journal de proveniência

Problema real. Dar ao agente apenas o contexto do nó/buraco certo e registrar as tentativas rejeitadas com assinatura.

```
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

Verificar: `axiom check examples/casos_de_uso/27_contexto_e_jornal.ax --json` → esperado `PROVED`.

O que a prova garante. O nó está provado sob a SPEC do hole; com o journal de exemplo entregue, budget de 1000 tokens produz o ledger TRUNCATED: de verdade (932/1000) e budget de 50 falha fechado com ERR_CONTEXT_BUDGET_TOO_SMALL — os dois comportamentos são executados e travados pela suíte.

Pontos da linguagem: `axiom context`, `.axjournal.json`, `?hole + @node`.

Experimente. Rode os dois comandos da página: 1000 tokens com o journal de exemplo mostra o TRUNCATED:; 50 tokens falha fechado sem corte silencioso.

Fluxo real (contexto + journal). Com o journal de exemplo entregue (`examples/casos_de_uso/journal_exemplo.axjournal.json`), o budget de 1000 produz o ledger de verdade e o de 50 falha fechado:

```
# briefing completo com a proveniência do journal (sem teto apertado):
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 4000 --journal examples/casos_de_uso/journal_exemplo.axjournal.json

# budget intermediário: o pack imprime 932/1000 e o ledger TRUNCATED: declara o que ficou de fora:
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 1000 --journal examples/casos_de_uso/journal_exemplo.axjournal.json

# budget abaixo do P0+header: ERR_CONTEXT_BUDGET_TOO_SMALL, fail-closed, sem corte silencioso:
axiom context examples/casos_de_uso/27_contexto_e_jornal.ax --target '#taxa_servico' --budget-tokens 50 --journal examples/casos_de_uso/journal_exemplo.axjournal.json
```

## 28 — Edição cirúrgica add_guard

Problema real. Inserir uma guarda de divisão por zero num nó existente sem reescrever o corpo à mão.

```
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

Verificar: `axiom check examples/casos_de_uso/28_edicao_guard.ax --json` → esperado `PROVED`.

O que a prova garante. A edição é um operador tipado sobre a AST que reverifica well-formedness, estático e regressão antes de emitir o L1 editado; a página traz o comando axiom edit real e o check do resultado.

Pontos da linguagem: `axiom edit add_guard`, `álgebra de edição verificada`.

Experimente. Aplique add_guard antes do DIV e reexecute axiom check na saída da edição.

Fluxo real (edição verificada). Antes: o corpo é só o `DIV` (arquivo acima). Depois da edição, o guarda entra antes da instrução do fault-slice e o resultado é re-emitido:

```
axiom edit examples/casos_de_uso/28_edicao_guard.ax \
  --op add_guard --node '#divisao_base' --before '%quociente' \
  --cond 'd != 0' --else-ret 'Rejected(0)' -o /tmp/div_guarded.ax
# a saída é um .ax completo e reverificado (well-formed + estático + regressão):
axiom check /tmp/div_guarded.ax --json
```

## 29 — Spec impossível negociada (anti-bluff)

Problema real. O arquiteto propôs POST contraditórias (OUT &gt;= 900000 e OUT &lt;= 500): nenhum fill pode satisfazê-las.

```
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

Verificar: `axiom check examples/casos_de_uso/29_negociacao_spec.ax --json` → esperado `PARTIAL_REJECTED`.

O que a prova garante. Sozinho o arquivo é rejeitado na CLI como PARTIAL_REJECTED (módulo sem @node executável); no fluxo negociado o worker refuta com prova reexecutada no Z3 do arquiteto — bluff custa quota. A página traz o comando do driver multi-processo.

Pontos da linguagem: `?hole contraditório`, `MSG_CHALLENGE_SPEC`, `axiom negotiate`.

Experimente. Rode o par axiom negotiate sobre este arquivo e um cliente challenge: o arquiteto confirma a contradição antes de aceitar.

Fluxo real (negociação multi-processo). Pré-requisitos de PKI do operador: uma CA, um certificado de servidor (SAN `localhost`/127.0.0.1), um de cliente, o ecossistema de chaves Ed25519 de arquiteto/worker e `trust_roots.json` com as duas raízes (a pasta de exemplo da Fase 34 mostra a montagem completa):

```
DID_ARQ="<did-do-arquiteto>"
DID_WRK="<did-do-worker>"
PORTA=0   # o servidor anuncia a porta efêmera em JSON na primeira linha

# arquiteto (servidor) — anuncia a porta em JSON:
axiom negotiate --role server --source examples/casos_de_uso/29_negociacao_spec.ax \
  --hole '#preco_final' --architect-did "$DID_ARQ" --worker-did "$DID_WRK" \
  --trust trust_roots.json --signing-key arch.pem \
  --cert srv.pem --key srv.key.pem --ca ca.pem --peer-cert cli.pem \
  --journal-out server.axjournal.json --port "$PORTA"

# worker (cliente) — refuta a spec contraditória; o witness usa o nome REAL do parâmetro (base):
axiom negotiate --role client --source examples/casos_de_uso/29_negociacao_spec.ax \
  --hole '#preco_final' --architect-did "$DID_ARQ" --worker-did "$DID_WRK" \
  --trust trust_roots.json --signing-key wrk.pem \
  --cert cli.pem --key cli.key.pem --ca ca.pem --peer-cert srv.pem \
  --host 127.0.0.1 --port "$PORTA" --server-name localhost \
  --action challenge --challenge-kind PRE_POST_CONTRADICTION \
  --witness-json '{"base": 1}' --journal-out client.axjournal.json
```

Comportamento exato do driver: cada ponta anuncia/resume `state` no JSON final; o witness é validado pelo cliente honesto localmente (nome inexistente falha a prova local) e, mesmo de um cliente cru que assine o frame direto no socket, o arquiteto reexecuta a contradição no próprio Z3 e recusa com `ERR_INVALID_CHALLENGE_PROOF` (strike) — o anti-bluff vale no processo real.

## 30 — Publicação endereçada por conteúdo (#h3_)

Problema real. Publicar uma cápsula verificada e recuperá-la pelo hash do fecho transitivo, sem depender de nome/versão soltos.

```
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

Verificar: `axiom check examples/casos_de_uso/30_registro_publicacao.ax --json` → esperado `PROVED`.

O que a prova garante. O nó está provado; a página traz os comandos reais axiom pkg publish/resolve. A integridade do pacote publicado é por endereço de conteúdo Merkle SHA-256 (#h3_/#pkg3_): o comando demonstrado NÃO assina Ed25519 (signature vazia no pacote de exemplo), portanto não se promete verificação Ed25519 neste fluxo.

Pontos da linguagem: `registry`, `#h3_<32hex>`, `axiom pkg publish/resolve`.

Experimente. Publique, resolva pelo #h3_ impresso e adulterar um byte do pacote deve ser detectado na resolução.

Fluxo real (publicação endereçada por conteúdo). A integridade aqui é por endereço de conteúdo Merkle SHA-256 (`#h3_`/`#pkg3_`): o comando abaixo não assina Ed25519 (o pacote de exemplo sai com `signature` vazia), então nenhuma verificação Ed25519 é prometida neste fluxo — quem precisar de assinatura usa a policy/trust roots do operador (Fases 20/21).

```
export REG_DIR=/tmp/axiom-registry
export PKG_HASH='#h3_<hash-impresso-pelo-publish>'

# publica a cápsula provada e imprime o #pkg3_ e os #h3_ do fecho:
axiom pkg publish examples/casos_de_uso/30_registro_publicacao.ax --registry "$REG_DIR"

# resolve de volta pelo hash endereçado por conteúdo:
axiom pkg resolve "$PKG_HASH" --registry "$REG_DIR"
axiom pkg list --registry "$REG_DIR"
```
