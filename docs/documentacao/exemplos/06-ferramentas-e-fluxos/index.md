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
  BUDGET: [Latency= 0 AND base = 0 AND OUT = 0 AND base = base AND OUT = 0 AND n = 1 AND d = 0 AND OUT  25
  BODY:
    %quociente = DIV [n, d]
    RET %quociente
```

Verificar: axiom check examples/casos_de_uso/28_edicao_guard.ax --json → esperado PROVED.

O que a prova garante. A edição é um operador tipado sobre a AST que reverifica well-formedness, estático e regressão antes de emitir o L1 editado; a página traz o comando axiom edit real e o check do resultado.

Pontos da linguagem: axiom edit add_guard, álgebra de edição verificada.

Experimente. Aplique add_guard antes do DIV e reexecute axiom check na saída da edição.

Fluxo real (edição verificada). Antes: o corpo é só o DIV (arquivo acima). Depois da edição, o guarda entra antes da instrução do fault-slice e o resultado é re-emitido:

```
axiom edit examples/casos_de_uso/28_edicao_guard.ax \
  --op add_guard --node '#divisao_base' --before '%quociente' \
  --cond 'd != 0' --else-ret 'Rejected(0)' -o /tmp/div_guarded.ax
# a saída é um .ax completo e reverificado (well-formed + estático + regressão):
axiom check /tmp/div_guarded.ax --json
```

## 29 — Spec impossível negociada (anti-bluff)

Problema real. O arquiteto propôs POST contraditórias (OUT >= 900000 e OUT = 0 AND base = 900000
    POST: OUT "
DID_WRK=""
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

Comportamento exato do driver: cada ponta anuncia/resume state no JSON final; o witness é validado pelo cliente honesto localmente (nome inexistente falha a prova local) e, mesmo de um cliente cru que assine o frame direto no socket, o arquiteto reexecuta a contradição no próprio Z3 e recusa com ERR_INVALID_CHALLENGE_PROOF (strike) — o anti-bluff vale no processo real.

## 30 — Publicação endereçada por conteúdo (#h3_)

Problema real. Publicar uma cápsula verificada e recuperá-la pelo hash do fecho transitivo, sem depender de nome/versão soltos.

```
!AXIOM v0.1 @core

@node #carimbo_publicacao
  IN: [versao: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency= 1 AND versao = 1 AND OUT  14
  BODY:
    %dobro = ADD [versao, versao]
    RET %dobro
```

Verificar: axiom check examples/casos_de_uso/30_registro_publicacao.ax --json → esperado PROVED.

O que a prova garante. O nó está provado; a página traz os comandos reais axiom pkg publish/resolve. A integridade do pacote publicado é por endereço de conteúdo Merkle SHA-256 (#h3_/#pkg3_): o comando demonstrado NÃO assina Ed25519 (signature vazia no pacote de exemplo), portanto não se promete verificação Ed25519 neste fluxo.

Pontos da linguagem: registry, #h3_, axiom pkg publish/resolve.

Experimente. Publique, resolva pelo #h3_ impresso e adulterar um byte do pacote deve ser detectado na resolução.

Fluxo real (publicação endereçada por conteúdo). A integridade aqui é por endereço de conteúdo Merkle SHA-256 (#h3_/#pkg3_): o comando abaixo não assina Ed25519 (o pacote de exemplo sai com signature vazia), então nenhuma verificação Ed25519 é prometida neste fluxo — quem precisar de assinatura usa a policy/trust roots do operador (Fases 20/21).

```
export REG_DIR=/tmp/axiom-registry
export PKG_HASH='#h3_'

# publica a cápsula provada e imprime o #pkg3_ e os #h3_ do fecho:
axiom pkg publish examples/casos_de_uso/30_registro_publicacao.ax --registry "$REG_DIR"

# resolve de volta pelo hash endereçado por conteúdo:
axiom pkg resolve "$PKG_HASH" --registry "$REG_DIR"
axiom pkg list --registry "$REG_DIR"
```
