# AX-PHASE43-004 — Adendo R3 (correções do parecer R3 e reauditoria final)

**Ronda R3: correções aplicadas e reauditoria interna executada;
fase segue `IN_PROGRESS` até o aceite de Juan e a decisão live.**
O parecer R3 (`FAIL`, custodiado em
`~/work/CLAUDE_AXIOM0_F43_REAUDITORIA_R3_20261229.json`) reprovou
o candidato `cde77147` por quatro bloqueadores. Esta rodada os
liquida, congela um candidato novo e o submete a uma reauditoria
adversarial separada em outro checkout limpo, na mesma missão.
Os pacotes das rodadas anteriores são preservados.

| bloqueador | correção |
|---|---|
| BF43-R3-01 publicação tardia | `_db_write_publish` adquire o lock de escrita sob o saldo, reconfere o relógio monotônico **com o lock adquirido** e só então aplica a transição na mesma transação; escrita que só fica possível após o prazo liquida `TIMEOUT` terminal sem resultado/digests, pela via de recuperação; saldo reconferido antes de cada tentativa em `_db_write` |
| BF43-R3-02 janela de métricas | idade do dado (não do arquivo): uma rejeição de 25 h não é republicada por um snapshot posterior; amostras novas excluem as expiradas também de contadores e picos; resultado jovem preservado quando outra linha expira |
| BF43-R3-03 rc do gate | cada etapa obrigatória tem classificação e rc fixados pela entrada versionada (`live-unavailable` = `UNAVAILABLE`/2 com JSON live provando zero tentativas e sem claim); rc 0 autoconsistente na etapa indisponível recusa; `FAIL` exige prefixo válido terminado na etapa falha |
| BF43-R3-04 decimal/origem live | dinheiro exato via `Decimal` da string JSON na validação, multiplicação (121 × 0,10 cabe em 12,10), reserva cumulativa e relatório; origem do transporte separada do backend (`injected` vs `http_adapter`) e falha de transporte registrada como execução indisponível, nunca capacidade do modelo |

Evidência no candidato R3
`641c200b82aa5e6b1f90ebf0f53113f472b5a803` (árvore
`5be8db08b0f65c68100731544f8bb75ab00d366a`; checkout limpo, um
job pesado por vez): gate F43 em CPython 3.11/3.12 com recibo
validado (status 3.12
`e10abe32dde2fb386cc015aaf821309f42b4da4c83eea0bdd3b28a43696a7659`,
status 3.11
`9c4328939840a97e68c3c5d5ce251b01ceb648a30f9956cb4783b39256047402`;
suíte de 42 testes, execuções internas com o skip intencional de
recursão registrado e teste externo do gate independente); F38
smoke `3f56bbbf9ee28258201a29c9823fb510a774007162a2d03947c58febf5089e1c`,
F40 `b17b714f38a89053e3d670428afff3cadd5d54d96492fa739cc8fbd2e3da5782`,
F41 `7279f857064a6b2fa84d6eb60fe98ebb89359d4b3c85c0de65615b6523cdb59c`,
F42 `ba54540e31c60ffcb4eb161c99bb1e9898d0115de2b3acf4b56a96527dd3792b`
(mirror hasheado), F39
`23fbefb8033ae01d7c5109891f9fa58040f36a3cdf578e7204f7d2dcb8cd9237`
+ replay `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`,
F26 `3a148df09d5e34d29befe348cb397fb05b35acf5ebc990b6a6627beaeff98a5e`,
F31 `106e89bf80d9ffaf605f78dc431cc6bd00900634ef7feb31bc67d05a8e71556d`,
F36 `49e8816bafe2cb4e0cbf0e5d0a8e7d619a5ae2031a43d043db53bbf7bc73b355`,
F37 `e7a76798094c214f7812d23647204813f3ec43b9d666db7a34b0a32b1593ac04`;
`make test` **653 + 520 OK**, log
`e6d94a91038cfe207b52b7a689b5a919357443c8305522feb715885b6701f3b9`;
matriz com 12 históricos + 8 de R1 + 5 de R2 + 4 de R3 (Q01–Q04)
todos detectados, baseline verde e restauração por SHA-256,
denominadores por rodada separados (manifesto
`5221ceb74e7354d778a517aa7b8a924fead08a4dc17deb35ac29af00bc558ebf`);
site do candidato em dois builds strict idênticos (644 arquivos,
índice de 2.775.377 bytes) e site do HEAD documental conferido em
checkout limpo contra a árvore commitada, dentro do teto de
2.800.000 bytes. A
reauditoria final separada (outro checkout limpo, diretórios de
evidência distintos) executou os controles dos quatro BF, o gate
dedicado, a composição do ciclo completo do serviço e a
validação independente dos recibos; seu parecer final é
`PASS` sem bloqueadores, custodiado em
`~/work/CLAUDE_AXIOM0_F43_REAUDITORIA_FINAL_20261229.json`
(SHA-256
`7fca5390fed0bf556bf572b996c4c2f23864ce049ee4366123aff2129dd0453f`)
e incluído no pacote único.

A avaliação live permanece `UNAVAILABLE` por ausência de
admissão. **Solicitação consolidada ao operador:** (1) aceite
expresso do SHA candidato abaixo; (2) escolha entre autorizar a
execução live sob admissão própria (janela, endpoint,
modelo/snapshot, tetos e retenção) ou dispensar expressamente a
evidência live. Com aceite + live cumprido ou dispensado, o
fechamento formal (`CLOSED_VERIFIED`, F44 `PLANNED`) é registrado
em documento próprio; push/PR/merge/publicação exigem autoridade
específica separada.
