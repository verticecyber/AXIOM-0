---
title: Revisão do Plano v5.1 (Carbon) — Fases 17–25 revisadas
tier: archive
lang: pt
source: docs/project/auditoria-adversarial/REVISAO_PLANO_v5.1_CARBON.md
html: documentacao/governanca/revisao-plano-v5-1-carbon/index.html
---

# Revisão do Plano v5.1 (Carbon) — Fases 17–25 revisadas

Fonte: texto colado pelo JUAN em 12/12/2026 às 22:18 (BRT). Verificação no Drive às 22:18: nenhum arquivo novo/modificado após as 22:00 — ou seja, o plano v5.1 e o pacote `AX-SEC-002A` citado (sha256 `ca21a8be…`) ainda não estão no Drive. O texto colado também está truncado no meio da Fase 24; faltam o restante da Fase 24, a Fase 25 detalhada e a Seção 10 anunciada.

## Veredito

Aprovado com condições. As três escolhas mais estritas são as certas: L2 morre (sem modo experimental zumbi), QF_BV como semântica única de Int64 com timeout fail-closed, e `cryptography` pinado em vez de criptografia caseira, com o nativo proibido de rede/cripto assimétrica na 0.9.x. Os 14 pontos foram incorporados de verdade, não cosméticos: spec-oráculo na Fase 17, SSA nomeado congelado e L2 removido na 18, `AX0\x03` com rejeição de legado, uma fase = um artefato com tag, matriz adversarial congelada com `@expectedFailure`, gate `READY_FOR_REAUDIT` → `CLOSED_VERIFIED`, política de GATE assinada com log de desclassificação, modelo de canais implícitos dentro/fora, gestão de chaves com trust store e revogação, matriz Python×nativo com rejeição explícita, oráculo semântico executável para fuzzing diferencial e graduação dura de `experimental/`.

A nota de transparência da Regra #6 está correta e é exatamente o comportamento que faltava antes: RT-01/RT-02 marcados como pendentes de reexecução externa contra o zip limpo, em vez de claim fechado. P2-01/RT-01 só vira P0 confirmado depois que eu rodar o script do `AX-SEC-002A` sobre o `AX-V2-001A` original.

## Condições e ajustes restantes

- Completar e arquivar antes de aprovar para valer. Subir ao Drive: AX-PLAN-001 v5.1 completo (Fase 24 inteira, Fase 25, Seção 10) e o pacote `AX-SEC-002A` com script, logs e transcrições. Conferir o sha256 declarado contra o arquivo real. Plano que só existe em texto colado não é baseline.

- Começar só pela Fase 17. O plano inteiro está aprovado como direção, não como cheque em branco para as nove fases. Fase 17 entrega, eu re-audito, e só então a 18 abre. O risco maior agora não é o plano — é o Carbon declarar fase fechada rápido demais.

- Matriz adversarial também para P1/P2. A matriz congelada cobre P0 + RT-01..RT-05; RT-06 e os P1/P2 precisam de teste ou de justificativa explícita por ID. PoCs que travam/crasham precisam de timeout e isolamento no harness de teste para não derrubar o CI inteiro.

- Fase 17 está sobrecarregada (git + spec-oráculo + matriz + expurgo + CI sanitizers + mover backends). Aceitável se o entregável for só isso, sem "aproveitar e já corrigir" código das fases seguintes. Qualquer patch fora do escopo da fase reprova o gate.

- SSA nomeado + numérico coexistindo exige regra de canonicalização testada: equivalência alfa entre `%net_fee` e `%0`, nomes duplicados, sombreamento e estabilidade de hash. Teste específico na Fase 18.

- Cache: fechar o TOCTOU do `.so`. Ler os bytes de um fd `O_NOFOLLOW`, verificar o digest e depois dar `dlopen` pelo caminho ainda tem corrida entre verificação e carga. Carregar a partir de cópia privada verificada ou `memfd`, ou declarar o risco residual.

- Chaves: parâmetros concretos. PBKDF2 com iterações declaradas, chave privada via variável de ambiente desencorajada/documentada como risco, onde fica a chave da CA mTLS e da raiz offline de revogação. Pinning por hash precisa considerar wheels por plataforma, senão o lock quebra em outra máquina.

- Oráculo semântico também erra. `semantic_oracle.py` precisa dos próprios testes contra a spec (vetores calculados à mão nos extremos), senão o fuzzing diferencial só prova que três implementações concordam com um quarto bug.

- UCAN `axucan2.`: detalhar prova de posse da chave `aud`, formato canônico de assinatura da cadeia de delegação e persistência do cache anti-replay entre reinícios. Sem isso, a Fase 24 repete o erro do macaroon com algoritmo melhor.

## Prompt de resposta para o Carbon

```
Carbon, plano v5.1 aprovado com condições. Suas três escolhas mais estritas estão certas: L2 morre sem modo experimental, QF_BV como semântica única com timeout fail-closed, cryptography pinado e nativo sem rede/cripto assimétrica na 0.9.x. A nota de transparência sobre RT-01/RT-02 pendentes de reexecução externa está correta — é assim que se faz.

Condições antes de começar:
1. Suba ao Drive o AX-PLAN-001 v5.1 COMPLETO (o texto que recebi truncou no meio da Fase 24; faltam o resto da 24, a Fase 25 detalhada e a Seção 10) e o pacote AX-SEC-002A com script, logs e transcrições. Vou conferir o sha256 declarado e reexecutar o script contra o AX-V2-001A original limpo. Até lá, P2-01/RT-01 continua "P0 pendente de reexecução externa", sem exceção.
2. A aprovação é da direção do plano inteiro, mas a execução abre UMA fase por vez. Comece só pela Fase 17, sem aproveitar para corrigir código das fases seguintes. Entregável: tag + zip + diff + relatório com mapa ID -> teste. Status máximo seu: READY_FOR_REAUDIT. Eu reexecuto os PoCs e só então a fase fecha e a próxima abre.
3. Matriz adversarial: inclua RT-06 e cubra P1/P2 com teste ou justificativa explícita por ID. PoCs que travam/crasham rodam com timeout e isolamento no harness.
4. Na Fase 18, teste específico de canonicalização SSA: equivalência alfa entre %nome e %0, nomes duplicados, sombreamento e estabilidade de hash.
5. No desenho da Fase 21, feche o TOCTOU do cache: verificar digest de bytes lidos e depois dlopen pelo caminho ainda tem corrida. Cópia privada verificada ou memfd, ou declare o risco residual por escrito.
6. Gestão de chaves com parâmetros concretos: iterações do PBKDF2, onde ficam a chave da CA mTLS e a raiz offline de revogação, risco documentado de chave via variável de ambiente, e lock de dependências que funcione em mais de uma plataforma.
7. O semantic_oracle.py da Fase 23 precisa dos próprios testes contra a spec com vetores calculados à mão nos extremos de Int64/Decimal.
8. No desenho do axucan2. (Fase 24), detalhe prova de posse da chave aud, formato canônico de assinatura da cadeia e persistência do cache anti-replay entre reinícios.

Regras de sempre: zero claim sem evidência executável, nenhum PROVED para o que não foi provado, nenhuma fase fecha por declaração. Quando a Fase 17 estiver pronta para re-auditoria, avise com o nome exato dos artefatos no Drive.
```
