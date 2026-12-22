---
title: Meta-análise: a análise do Grok à luz do estado atual (mid-F19)
tier: archive
lang: pt
source: docs/project/auditoria-adversarial/META_ANALISE_GROK.md
html: documentacao/governanca/meta-analise-grok/index.html
---

# Meta-análise: a análise do Grok à luz do estado atual (mid-F19)

Estado conferido no Drive em 13/12/2026 às 07:14 (BRT): Fase 17 e Fase 18 entregues como artefatos (`AX-PHASE17-001A/B`, `AX-PHASE18-001A/B`) em `READY_FOR_REAUDIT`; `AX-ADR-002` registrou a nota de usuário IA; `AX-GOV-001` em v5.5; `AX-SEC-002A` arquivado. Nenhum artefato da Fase 19 ainda — coerente com "mid-F19". Os documentos normativos (`AX-DOC-001..003`, `AX-PAPER-001`, `AX-LAUNCH-001`) não foram tocados desde antes da auditoria.

## Veredito sobre o Grok

Análise boa, honesta nos limites e essencialmente correta. Ele executou de verdade (baseline e Fase 18), declarou o que não rodou (Z3 ausente, `.so` não replantado, socket não reaberto, docs truncados pelo gateway) e não vendeu leitura de fonte como execução. Isso já o coloca acima da média de "auditoria" de modelo.

### O que ele confirma de forma independente

- O núcleo da nossa auditoria: `PROVED` não significa seguro — vacuidade, tiers fracos com o mesmo carimbo, QF_LIA ilimitado contra Int64, `emit-c` sem verificar, GATE tautológico, lavagem de taint por helper, `@cap` duplicado, Merkle que não endereça comportamento, nativo com segundo oráculo mais fraco, truncamento silencioso e SIGSEGV por recursão.

- RT-01 sai de "pendente" para confirmado por terceiro: o Grok reexecutou o RCE via `sympify` contra a baseline limpa (marker criado mesmo com veredito `REJECTED`) e confirmou o bloqueio na Fase 18. Era exatamente a reexecução externa que faltava para P2-01/RT-01 virar P0 confirmado — e de quebra valida o fechamento na Fase 18.

- Fase 18 fechou o que prometeu (RCE, colchete aberto, L2) e não tocou o que não era escopo dela (vacuidade, `RUNTIME_CHECKED`, GATE). `READY_FOR_REAUDIT` correto; `CLOSED_VERIFIED` seria autoengano — palavras dele, concordo.

### O que ele adiciona de novo ou formula melhor

- Documentos normativos ainda dizem "FROZEN v2.0.0 GA". Esse é o achado de governança mais importante do texto: o GOV rebaixou, o código rebaixou, mas os quatro documentos que um leitor externo abre primeiro continuam vendendo GA, `116/116`, `0 ASan` e `130+ fuzz vectors`. A Fase 17 deveria ter carimbado esses docs como quarentena na primeira página. Correção barata, fazer já, sem esperar a Fase 25.

- PoC de troca `#a`/`#b` com chave de cache idêntica — formulação mais limpa do P0-13 do que a nossa; vale entrar na matriz adversarial como teste.

- `compute_fill_merkle_hash` não inclui o contrato do hole (`PRE`/`POST`/`TEST`). Nuance real dentro do P0-13/P0-25: o fill não está amarrado ao que deveria satisfazer. Entra no desenho da Fase 21/24.

- `Latency<=` dentro do hash e da "prova" sem ninguém medir parede de tempo. Ou vira metadado fora do `SPEC`, ou sai. Ponto justo de desenho para a spec da Fase 17/19.

- Artefato de prova como SMT-LIB/contraexemplo, não a palavra `PROVED`, e digest do verificador negociado entre peers. Isso é desenho bom para a Fase 19 (emitir a obrigação) e para o protocolo (Fase 24): confiança no artefato verificável, não no carimbo.

- Convergência de ergonomia com a nota de usuário IA: registradores nomeados, perfis demais, GBNF só ajuda se o host aplicar a máscara, cartão de contexto que esconde o corpo faz editar no escuro. Dois modelos diferentes, mesmo diagnóstico — isso é sinal forte para o ADR-002.

### Onde eu discordo ou calibro

- Severidade inflada em alguns itens (P0-25/P0-26 como P0 operacional, GPU como P1 na mesma tabela). Não muda o plano; só não deixar a tabela dele redefinir prioridade sobre a matriz congelada.

- "Cortar" protocolo/registry/replay/Lens/CEGIS do tarball é mais radical que o plano aprovado (experimental sem carimbo, graduação dura). A posição dele é defensável, mas trocar o plano agora, mid-F19, custa mais que manter experimental quarentenado — desde que experimental não vaze para claim nenhum. Se vazar, ele tem razão e corta.

- As "cinco correções" dele são, em essência, as Fases 19–22 já aprovadas. Não é um plano rival; é o mesmo plano visto de fora. Tratar como validação externa, não como replanejamento.

- Ele não rodou Z3, então o caminho HiGHS foi o que respondeu — o diagnóstico (teoria ilimitada) está certo nos dois motores, mas a Fase 19 precisa ser julgada com Z3 instalado, como o plano manda.

## O alerta de processo (o ponto mais importante)

Estamos mid-F19 com Fases 17 e 18 ainda em `READY_FOR_REAUDIT` — nenhuma foi fechada por re-auditoria externa. O gate que combinamos era: fase entrega, auditor externo reexecuta, só então a próxima abre. Na prática, o Carbon avançou duas fases e meia sem esse fechamento. O Grok acabou fazendo parte desse papel para a Fase 18 (e aprovou o escopo dela), mas isso foi sorte, não processo.

Recomendação: não parar a F19 no meio, mas antes de abrir a Fase 20, fechar formalmente 17 e 18 com reexecução da matriz (eu faço, com os zips do Drive) e carimbar os documentos normativos como quarentena. Sem isso, o `READY_FOR_REAUDIT` vira decoração e a gente volta ao padrão que a auditoria condenou: status por declaração.

Detalhe menor para conferir na re-auditoria: os zips das fases têm ~1,0–1,3 MB contra 371 KB da baseline. Pode ser matriz de testes e vetores, pode ser lixo de build. Diff `--stat` resolve.
