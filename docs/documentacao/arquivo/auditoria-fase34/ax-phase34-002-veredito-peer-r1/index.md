---
title: Veredito peer — Fase 34 (AX-NEGOTIATE-MP), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase34/ax-phase34-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 34 (AX-NEGOTIATE-MP), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-20, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 34 elegível a CLOSED_VERIFIED sobre 5c2fda961913719a1f7f291a340bd925374d3794, com três correções obrigatórias na promoção. Fase 35 PLANNED. Ambiente: clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Repo não editado.

## Números brutos

Rodada anterior desta re-auditoria: suítes F34–F26 148 OK; make test principal 461 + adversarial 328 OK, zero skips — batendo com o declarado. Nesta rodada: F24+F26+F33+F34 sob -W error::ResourceWarning 84 OK, zero warnings. Builder strict: rc=0, 212 páginas-fonte, 257 arquivos; saída byte a byte idêntica aos 257 arquivos commitados em docs/documentacao/ (única diferença: diretório vazio assets/images/, não versionável pelo git). Claims conferidas: README linha 34, REMEDIATION (bullet + seção), PLAN §14, GOV, STATUS_LINE e HTML gerado dizem Fase 34 READY_FOR_REAUDIT, Fases 26–33 CLOSED_VERIFIED herdadas, Fase 35 PLANNED.

## PoCs próprios (fora da suíte)

Forja de binding: dict solto recusado (validate_binding=False), construção direta e subclasse levantam MtlsChannelError, object.new com campos cunhados à mão recusado, copy.copy e pickle de binding cunhado levantam MtlsChannelError, setattr recusado, 2.000 tentativas de reuso de id() após coleta: zero validações — o registro por identidade do 5c2fda9 fecha a corrida declarada. Sessão com binding forjado levanta NegotiationError. Binding real cunhado via par TLS: válido, fingerprint do peer exato.

Multiprocesso com PKI própria: challenge válido entre processos rc=0/rc=0, journal do servidor verifica Ed25519 com generator.channel = fingerprint do worker, journal do cliente sem assinatura com fingerprint do arquiteto; adulterar fingerprint do canal ou context_sha256 no journal assinado ⇒ verify_journal falso. Pin errado no lado do servidor (a suíte cobre o lado do cliente): rc=2 nas duas pontas, nenhum journal. DID do worker divergente, witness não-dict, JSON inválido, question não-dict: rc=2 tipado nas duas pontas, nenhum journal. Timeout nan/negativo, chave de assinatura lixo, peer-cert lixo, porta fechada: rc=2 com JSON de erro em stderr, nenhum journal, nenhum traceback.

Bluff: via CLI o cliente honesto barra localmente (strike local, arquiteto vê canal fechado, rc=2, sem journals). Cliente cru assinando frame de challenge bluff sobre spec satisfazível direto no socket mTLS: o processo arquiteto reexecuta no próprio Z3, recusa com InvalidChallengeProof (strike 1/3), rc=2, nenhum journal — o anti-bluff vale no processo real, não só in-process.

Replay: challenge repetido na mesma sessão recusado por estado; challenge válido para spec contraditória repetido em sessão de spec satisfazível recusado com strike. Replay cross-session do mesmo challenge (mesma spec) e replay de accept são aceitos — ver correção obrigatória 3.

## Correções obrigatórias na promoção

- Vínculo de contexto do propose é só autoconsistente. Em receive_frame, MSG_PROPOSE_SPEC confere context_sha256 contra o context do próprio frame, nunca contra a spec local da sessão. No driver multi-processo cada ponta carrega --source independentemente: servidor com spec contraditória e cliente com spec satisfazível, ação escalate, completam rc=0 nas duas pontas com journals escritos — o worker negocia e aceita esclarecimento sobre um contexto que nunca carregou, contra a claim de "vínculo de target/contexto" (PLAN §14). Challenge e counter divergentes só falham indiretamente, pela prova. Correção: conferir o hash do propose contra o context pack local da sessão (ou contra a fonte carregada no driver) antes de qualquer transição; divergência ⇒ NegotiationError, rc=2, nenhum journal. Travar o PoC de fontes divergentes em escalate como contraprova e varrer as três ações.

- journal-out inválido só falha depois da troca. Servidor com --journal-out em diretório inexistente: cliente completa rc=0 e escreve journal, servidor falha rc=2 ao exportar — contra o contrato "falha tipada ⇒ nenhum journal" do relatório. Correção: preflight do destino (diretório existe e é gravável, sem criar o arquivo) nas duas roles antes do handshake; contraprovas de bad-dir no servidor e no cliente sem nenhum journal e nenhum rc=0.

- Declarar os limites de freshness e mutação in-process nas claims. Frames não carregam nonce nem vínculo de sessão/contexto além do target: replay cross-session de challenge da mesma spec e replay de accept são aceitos (exigem o canal mTLS autenticado do signatário, que poderia assinar frame novo — sem ganho de privilégio, mas sem garantia de freshness). object.setattr sobre binding cunhado muta o fingerprint e validate_binding segue verdadeiro: forja deliberada in-process, família do resíduo declarado desde a F26. Ou fechar, ou declarar os dois limites nas superfícies da promoção — claim atual não os menciona.

Nenhum dos três reabre bluff, replay cross-hole ou forja por terceiro não autenticado; por isso aprovação com correção, não reprovação. Promoção só fecha com as três contraprovadas, vereditos arquivados, claims varridas e docs regeneradas byte a byte.

## Limites declarados que seguem

Processos separados na mesma máquina via loopback TCP, PKI do operador, Pages não verificado, runs live sob AX-EVAL-PROTO-001 pendentes de endpoint/chaves.
