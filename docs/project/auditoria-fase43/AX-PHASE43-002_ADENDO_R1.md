# AX-PHASE43-002 — Adendo R1 (correções do parecer FAIL)

**Ronda R1: correções aplicadas; fase segue `IN_PROGRESS`.**
O parecer independente R1 (`FAIL`, custodiado em
`~/work/CLAUDE_AXIOM0_F43_REAUDITORIA_R1_20261228.json`) reprovou
o candidato `f89d11f1` por sete bloqueadores. Este adendo registra
a liquidação de cada um e a cadeia de evidências nova; o pacote da
rodada anterior é preservado sem sobrescrita e o novo pacote é
montado em pasta separada R1.

| bloqueador | correção |
|---|---|
| BF43-R1-01 recibo do gate inválido | `check_phase43.sh` reescrito: etapas registradas em NDJSON, `status.json` montado por `scripts/f43_gate_receipt.py` (biblioteca JSON, escrita provisória + rename), readback com validação de schema/HEAD/árvore/hashes; ramos de falha e `UNAVAILABLE` também emitem documento válido |
| BF43-R1-02 FIFO violada | despacho estrito pela cabeça da fila (sequência de admissão): par ocupado aguarda liberação/cancelamento/expiração da cabeça, sem ultrapassagem; testes de cabeça bloqueada, cancelada e expirada |
| BF43-R1-03 deadline/tetos do worker | deadline efetivo `min(global 12 s, despacho + 10 s)` imposto no supervisor e no worker; teto de captura durante a leitura; rlimits (CPU/ESPAÇO/core 0) como pré-condição tipada sem executar a prova; timeouts de DB limitados ao saldo do orçamento de shutdown de 3 s; teste de pressão de escrita com prazo limitado |
| BF43-R1-04 ownership de socket | instância registra `(device, inode)` do socket adquirido e o cleanup só remove esse recurso; instância estrangeira no mesmo socket e arquivo regular no caminho recusam sem tocar o recurso alheio |
| BF43-R1-05 retenção/métricas | thread de manutenção em ociosidade expira resultados em RAM (120 s), linhas de 24 h e snapshot vencido; tarefas terminais saem do scheduler; amostras limitadas (deque 4096); snapshot serializado com lock; stderr do worker descartado direto (`DEVNULL`), core desligado |
| BF43-R1-06 digest de configuração | `config_sha256` vincula fingerprint da chave pública, config do oráculo F39/revisão de codificação, limites, retenção e vínculo principal→projetos (estável sob reordenação); terminal usa o digest persistido na admissão mesmo após rotação/restart; validação de recibo com consistência estado/razão/carga/digest |
| BF43-R1-07 admissão live | JSON estrito, teto monetário finito verificável por chamada com reserva antes de cada envio (sonda incluída no plano de 121 chamadas), manifesto do corpus vinculado, sonda em processo frio independente com grade Axiom (vazia/incoerente bloqueia), revalidação pré-held-out; offline provado com adaptador de teste sem rede |

Evidência nova (checkout limpo do candidato R1
`62afafc8a27a7b16d8695b71248ac210d1f944a0`, árvore
`59b0e763b91cf8896f60385d167b0a3063e09bca`, um job pesado por vez):
gate F43 nas duas plataformas (CPython 3.11 e 3.12) com recibo
validado (status 3.12
`278a3d7ec64ba0061254a06c78dd836bca32d4e30b386892397ae50937691466`,
status 3.11
`e127cb8830fe33021bc139ecbe83d20ccba827d9cadcd3c8508ef12d7a6f851d`;
suíte 35 testes em ambas); F38 smoke
`bb1ce3d8f44856cdf2ab131db1cbbbd54c46e5cec707c500a68d2784bd74230d`,
F40 `245b3c5699d43916fd7bade68e76652062468c2e3367cb231dcf7f1c0c883916`,
F41 `809b5c5c49a541d40596ebef16367907b8a1736c681675ef2d1731ac4df78f55`,
F42 `03464acf7258fb2dcea0d74d568866132c968c7a9c2cbf55e4f9e1b0b2892420`
(mirror hasheado), F39
`89d0bb00247d6cd3ef2dd72952a932761800b1b1b938e69ea04976dcd9779ca6`
+ replay `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`,
F26 `c04ecef020a3bf366887b46428dc96620b29084635f31ed984eb6cdfff06ba8d`,
F31 `92e6e1b8c004c36dca3d69b842a268960e7a67c5cc5ff63aec479a15b2944192`,
F36 `64d6143cd903b71e8bb363296db4a1672bcabf5d8670bb7320994734158e4056`,
F37 `87eca27e30636e240ca347ba751cf13136c8356cd7e47da6f401f9218b7847e6`;
`make test` reexecutado no candidato: **646 + 513 OK**, log
`ea539e42a0098e1e4055243bc875036d09cd2b5d2fc065980c9b7eb495e1b1fd`;
site do candidato em dois builds strict idênticos (640 arquivos,
manifesto `6c2d6ea5adc35cd1065d1c2291ed20c8f077b76e267e736ba831d30aa813b2d4`,
índice de 2.763.821 bytes
`6014e217f8090fdd637433244f060b19dcf7eb0aa90dd9edbc697f7c867cced7`),
e site do HEAD documental conferido em checkout limpo contra a
árvore commitada;
matriz dirigida original 12/12 + 8 controles defensivos novos com
baseline verde, vinculada ao SHA/árvore exatos (manifesto
`ef33937c45e501c44f102ad1f8383dc6382baef9eb3577d23c2b4f34ed771fb6`;
denominador histórico de 12 preservado, controles novos em campo
separado); dois builds strict do site no HEAD documental com
manifestos idênticos e índice dentro do teto; whitespace em log
separado.

A avaliação live permanece `UNAVAILABLE` (sem admissão do
operador); o código da trilha foi validado offline. Pendentes:
reavaliação independente R2, aceite expresso de Juan e decisão
live (aprovar ou dispensar) para fechamento. Sem push/PR/merge.
