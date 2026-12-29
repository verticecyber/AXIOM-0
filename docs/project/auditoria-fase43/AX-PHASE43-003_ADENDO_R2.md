# AX-PHASE43-003 — Adendo R2 (correções do parecer R2)

**Ronda R2: correções aplicadas; fase segue `IN_PROGRESS`.**
O parecer independente R2 (`FAIL`, custodiado em
`~/work/CLAUDE_AXIOM0_F43_REAUDITORIA_R2_20261229.json`) reprovou
o candidato `62afafc8` por cinco bloqueadores; esta rodada os
liquida preservando o trabalho das rodadas anteriores e os
pacotes anteriores (não sobrescritos).

| bloqueador | correção |
|---|---|
| BF43-R2-01 contenção/deadlines/reap | escrita durável com retries limitados por um único prazo monotônico (`_db_write`); transição `QUEUED→RUNNING` persistida **antes** de publicar a RAM, com contagem de linhas verificada; sweeps de finalizações pendentes, cancelamentos e expirações sem perder thread/ordem/capacidade; rechecagem de saldo no spawn, após validação e antes de publicar; `_kill_group` só retorna com líder colhido **e** grupo de processos extinto |
| BF43-R2-02 expurgo/métricas | o expurgo durável remove da RAM somente as identidades expurgadas (resultado recente de outra tarefa sobrevive, com recibos); amostras com timestamp expiram em 24 h e nunca são reintroduzidas; contadores reconciliados com as linhas dentro da janela; falhas de manutenção/checkpoint registradas em stderr saneado |
| BF43-R2-03 fronteira/ownership | regra de fim de entrada determinística documentada: frame até o primeiro LF + dreno até half-close ou o prazo de 2 s, com byte extra recusado independentemente da segmentação (compatibilidade legada sem half-close aceita ao expirar o prazo); startup distingue listener ativo, resíduo próprio comprovado por registro de ownership `(device, inode)` no diretório de estado e proprietário desconhecido (recusa preservando o recurso) |
| BF43-R2-04 sonda/custo live | sonda graduada com alvo, assinatura, perfil, prova F39 **e vetores executados** da soma pedida (retornar só o primeiro operando recusa); admissão exige caps verificáveis (`max_output_tokens` impostos nos adaptadores e `max_input_chars` antes do envio), janela/caps/orçamentos reconferidos e reservados antes de cada chamada, sonda incluída; violações de quota/janela são tipadas e propagadas — nunca viram resultado de capacidade do modelo |
| BF43-R2-05 recibo do gate | validação fechada: schema/campos exatos, etapas obrigatórias em ordem para `PASS`, nomes únicos, rc/classe/comando/digests consistentes, caminhos resolvidos dentro da evidência; `FAIL` exige prefixo obrigatório terminado na etapa falha (ou a recusa única de localização da evidência); o skip de proteção contra recursão do gate consta dos totais registrados (execução interna do gate: suíte com 1 skip intencional; o teste do próprio gate roda independentemente fora dele) |

Evidência nova no candidato R2
`cde77147cab5c182d2b49f6b2411dbe4272c9c95` (árvore
`45c28fbf5799c419302f169fd708ce3eab2eb081`; checkout limpo, um job
pesado por vez): gate F43 em CPython 3.11 e 3.12 com recibo
validado (status 3.12
`97d7a75b0ab16653556af09d4432304dcae87e77dc5597af1524920153183861`,
status 3.11
`6f1bfc337eac742a09cd410fc1da4d4cd64fa4f813477c238c2111081728f463`;
suíte de 40 testes, com o skip intencional de proteção contra
recursão registrado nas execuções via gate interno); F38 smoke
`8d272459e1a3398bd109ba2e27769444adabd49e020a5083f13a029769d66263`,
F40 `028ad85800d5560594c13ccda50f58ad7db204dcd62bed58c269ac26b21c1d60`,
F41 `4477f61b3394d10491ac3617aceebd46943fbed7fcd300bbbca1d0da3bc9183b`,
F42 `75b6c80f3f3ac011aaa13d268ccabbd725572095fff82a2acd994ab769fae85e`
(mirror hasheado), F39
`fe5f4eb66c5de943cdb9c5fa29d8742d15032f9ffca3c293386f6542163eb7c8`
+ replay `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`,
F26 `1de3596ee2d37af17021128cd17b996850abf8b6070c9b26c047c3b02b63c695`,
F31 `67b67bc3467f4b4d70a3d6255a19e9cffa2bfacd953cebea0ad890f6564ab06f`,
F36 `3c2d4db83572b221c55f86a256a682dc63ad54a932db1a9776c3e58b06ab9848`,
F37 `7eac18168e4daf3f4382a59669489cb2473f5f342758bd9cebc3a111799afae1`;
`make test` reexecutado no candidato: **651 + 518 OK**, log
`10c03b21aa8f01706ddb6c315b40bf074fb5bec36e121837c62d19020c7d7d4e`;
site do candidato em dois builds strict idênticos (642 arquivos,
manifesto `ba331f9bcebbda5f143a73b8043987c6f548922a0e4c7fdecfe7b023010dcb07`,
índice de 2.769.530 bytes
`ea782955e96610bbb696c17e5f08b6c8741e2f021722c633e888e419d704790d`),
e site do HEAD documental conferido em checkout limpo contra a
árvore commitada; matriz com os 12
controles históricos + 8 de R1 + 5 de R2 (P01–P05) todos
detectados, baseline verde para os controles novos, restauração
por SHA-256 e denominadores por rodada separados (manifesto
`b3fb70b049f8b7ac97e3af533e02b7e181c028713ea5edd61414f5be5e26fa2f`);
dois builds strict do site no HEAD documental com manifestos
idênticos e índice dentro do teto. Detalhes no pacote R2 separado.

A avaliação live permanece `UNAVAILABLE`; a mecânica foi provada
offline com transporte injetado. Pendentes: reauditoria R3, aceite
expresso de Juan e decisão live (aprovar ou dispensar) para
fechamento. Sem push/PR/merge/publicação; F44 segue `PLANNED`.
