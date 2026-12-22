---
title: AXIOM-0 — Novos achados: colapso de tier de verificação fora do MCP
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/AXIOM-0_NOVOS_ACHADOS_COLAPSO_DE_TIER.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/axiom-0-novos-achados-colapso-de-tier/index.html
---

# AXIOM-0 — Novos achados: colapso de tier de verificação fora do MCP

Data: 14/12/2026 Baseline validada: branch `main`, commit `cf2609256da22222666cf9dd01589cff2646d31d` ("Fix Node test harness stub for playground detector", sobre `8382273`) Método: execução no estado atual, clone limpo, venv zerado com `--require-hashes`, z3 4.13.4. Nenhum código alterado. Contexto: achados adicionais à análise de usuário do GPT Luna (validação adversarial como linguagem para agentes, F-01 a F-07, todos confirmados por execução). Este documento contém somente os achados novos, da mesma classe de defeito: tiers de verificação honestos no verificador (`PROVED`, `FUZZ_BOUNDED_5K_OK`, `RUNTIME_CHECKED_ONLY`) colapsados em status com a palavra PROVED nos adaptadores.

## N-01 — Graph workspace colapsa tier fraco em OPEN_PROVED

Severidade: P1 Confiança: alta; reproduzido com cápsula real.

Cápsula `TIER: RUNTIME_CHECKED` com POST falso (`OUT >= 100`, corpo identidade) aberta via `graph_open` retorna:

```
status: OPEN_PROVED
verified_nodes: 1
```

Localização: `axiomc/graph_workspace.py:380`. O upsert usa `APPLIED_PROVED` como status genérico de aplicação, sem distinguir o tier que sustentou a verificação.

Impacto: um agente que trabalha pelo graph workspace recebe "provado" para cápsula que só passou por checagem runtime, inclusive com POST falso. Mesmo defeito do F-01 (MCP), em outra superfície.

Correção: preservar status e tier por nó; agregado honesto (`VERIFIED_MIXED_TIERS` ou o tier mais fraco presente); reservar `OPEN_PROVED`/`APPLIED_PROVED` a verificação SMT concluída.

## N-02 — Equivalência por fuzz chama-se EQUIV_PROVED

Severidade: P1 Confiança: alta; reproduzido com nós reais.

Dois nós `TIER: FUZZ_BOUNDED` declarados equivalentes por amostragem retornam:

```
status = 'EQUIV_PROVED'
engine = 'FUZZ_BOUNDED_5K'
```

Localização: `axiomc/smt_verifier.py:1346`.

Impacto: a palavra PROVED aparece em resultado amostrado fora do MCP, no próprio verificador. Equivalência por 5.000 amostras é falsificação barata, não prova; o nome do status afirma o contrário para qualquer consumidor que leia só o campo principal.

Correção: status distinto para equivalência amostrada (ex.: `EQUIV_FUZZ_BOUNDED`), com `properties_checked` e contagem de amostras; `EQUIV_PROVED` somente para equivalência SMT.

## N-03 — Registry publica tiers fracos sem distinção no ato

Severidade: P2 Confiança: alta; reproduzido com publicação real.

Publicadas com sucesso (`PUBLISHED`, pacote assinável):

- cápsula fuzz sem POST/INV/regra de saída (sem propriedade alguma);

- cápsula runtime com POST falso.

O meta do pacote carrega `proof_tier`/`smt_engine` corretos, portanto não há mentira de status nos metadados. O defeito é que o ato de publicar, e o status `PUBLISHED`, não distinguem prova formal de amostragem ou checagem runtime para quem consome o registry sem ler o meta.

Impacto: "publicado no registry" lê como selo de verificação para agentes consumidores; a garantia real exige inspeção de metadado que o status principal não sinaliza.

Correção: status de publicação qualificado pelo tier (ex.: `PUBLISHED_SMT_PROVED`, `PUBLISHED_FUZZ_BOUNDED`, `PUBLISHED_RUNTIME_CHECKED`) ou recusa de publicação sem propriedade de saída, alinhada à correção do F-02 na fonte.

## N-04 — LSP silencia tier fraco

Severidade: P2 Confiança: alta; confirmado por sondagem LSP.

Cápsula em tier runtime ou fuzz, inclusive sem propriedade de saída, não gera diagnóstico algum no LSP. Erros estáticos e SMT geram diagnóstico (span grosseiro, ver F-06); tier fraco gera silêncio.

Impacto: no editor, ausência de diagnóstico lê como "provado". O agente ou humano editando a cápsula não recebe sinal de que a garantia é amostragem ou checagem runtime, nem de que não há propriedade sendo verificada.

Correção: diagnóstico informativo por cápsula com tier e propriedades checadas; aviso quando não houver propriedade de saída.

## Leitura estrutural

Não é um adaptador isolado. O padrão é `is_accepted_verdict` + status agregado contendo a palavra PROVED, espalhado por MCP (F-01), graph workspace (N-01) e equivalência (N-02), com publicação (N-03) e LSP (N-04) omitindo o tier. A CLI é o único lugar que já faz certo: preserva status por cápsula e usa o agregado honesto `VERIFIED_MIXED_TIERS` (`axiomc/cli.py:83`); o MCP inclusive tem código morto esperando esse valor nas tools de build (`axiomc/mcp_server.py:320` e seguintes).

Correção estrutural única:

- Status e tier por cápsula preservados em todo adaptador (MCP, graph, registry, LSP, equiv).

- Agregado honesto: `VERIFIED_MIXED_TIERS` ou o tier mais fraco presente; nunca PROVED para resultado misto ou fraco.

- A palavra PROVED, em qualquer composto (`PROVED`, `OPEN_PROVED`, `APPLIED_PROVED`, `EQUIV_PROVED`), reservada a prova SMT concluída.

- Fuzz sem propriedade de saída recusado na fonte (`axiomc/smt_verifier.py`, `_run_fuzz_tier_verification`), não em cada consumidor.

- Regressões por adaptador: cápsula runtime com POST falso e cápsula fuzz sem propriedade atravessando MCP, graph, registry, LSP e equiv, afirmando o status exato em cada superfície.
