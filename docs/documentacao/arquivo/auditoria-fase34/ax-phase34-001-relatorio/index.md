---
title: AX-PHASE34-001 — Entrega da Fase 34 (AX-NEGOTIATE-MP)
tier: archive
lang: pt
source: docs/project/auditoria-fase34/AX-PHASE34-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase34/ax-phase34-001-relatorio/index.html
---

# AX-PHASE34-001 — Entrega da Fase 34 (AX-NEGOTIATE-MP)

Base: Fases 26–33 `CLOSED_VERIFIED` (F33 aprovada na reauditoria peer R2 sobre `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d`, promoção em `aad5386`) Estado: Fase 34 `CLOSED_VERIFIED` por reauditoria peer independente R1 do HEAD `5c2fda961913719a1f7f291a340bd925374d3794` (veredito: `AX-PHASE34-002_VEREDITO_PEER_R1.md`); Fase 35 PLANNED. Escopo: aberto por decisão do dono em 2026-12-20, fechando o limite declarado da Fase 33 (par TLS em threads na mesma máquina). Sem novos opcodes.

## Escopo entregue (`axiomc/negotiation_mp.py`, CLI `axiom negotiate`)

- Dois processos separados: o arquiteto roda como servidor (`--role server`, anuncia a porta em linha JSON quando `--port 0`) e o worker como cliente (`--role client`), falando mTLS TCP real com PKI do operador (cert/key/CA por arquivo; certificado do peer pinado por arquivo). Cada ponta cunha o `MtlsBinding` via `verify_peer_binding` (fingerprint → DID esperado) antes de qualquer frame; pin divergente falha nas duas pontas.

- Troca bilateral completa sobre o fio: PROPOSE_SPEC do arquiteto; ação do worker — CHALLENGE_SPEC (reprovado no Z3 do arquiteto, anti-bluff), COUNTER_BUDGET (fill carregado no frame e reprovado PRE⇒POST) ou ESCALATE_UNCERTAIN estruturado — e ACCEPT_POLICY assinada de volta. Valem todas as garantias das Fases 32/33: alvo/contexto, envelope fechado, tipos estritos, quota anti-bluff.

- Journals por processo: o arquiteto exporta journal assinado Ed25519 com `generator.channel` mTLS cunhado (fingerprint do worker); o worker exporta journal não assinado com o canal do peer registrado (fingerprint do arquiteto).

- Contrato de CLI fail-closed: resumo JSON (`status/state`) em stdout e rc=0 em troca completa; qualquer falha tipada imprime `{"status": "ERROR", "error_type": ...}` em stderr, rc=2, e nenhum journal é escrito.

Suíte dedicada: `tests/adversarial/test_phase34_multiproc_suite.py` (processos reais via subprocesso `axiom negotiate`: challenge, counter e escalate entre processos com journals verificados; pin de peer divergente rejeitado nas duas pontas sem journal).

Fora de escopo (sem redefinição): semântica das Fases 26–33; emissão de PKI (configuração do operador); máquinas distintas (loopback TCP real entre processos); runs live sob AX-EVAL-PROTO-001.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega original foi `READY_FOR_REAUDIT`; a promoção não foi autoassinada.

## Fechamento (reauditoria peer R1)

A Fase 34 foi aprovada por reauditoria peer independente (R1) sobre o HEAD `5c2fda961913719a1f7f291a340bd925374d3794` e fechada `CLOSED_VERIFIED` nesta publicação; veredito integral arquivado em `AX-PHASE34-002_VEREDITO_PEER_R1.md` (clone completo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Evidência do peer sobre `5c2fda9`: suítes F34+F33+F32+F31+F30+F29+F26+F27+F28 148 OK; make test 461 + 328 OK, zero skips; F24+F26+F33+F34 84 OK sob `-W error::ResourceWarning`; builder byte a byte idêntico. A promoção carrega as três correções obrigatórias do R1: contexto do propose conferido contra o context pack local da sessão receptora antes de transicionar (fontes divergentes falham nas três ações, rc=2, sem journals), preflight de `--journal-out` nas duas roles antes do handshake, e validação por snapshot dos campos do `MtlsBinding` cunhado — tudo travado por contraprovas aditivas nas suítes F33/F34 (contagens acima das do veredito R1 vêm só dessas contraprovas).

Limites declarados do veredito R1, sem suavização: frames não carregam nonce nem vínculo cross-session além do target — replay cross-session de challenge da mesma spec e replay de accept são aceitos (o signatário já está autenticado no canal mTLS; sem ganho de privilégio, mas sem garantia de freshness); repointing de binding cunhado via `object.__setattr__` falha na validação por snapshot, mas forja por introspecção/token privado permanece o resíduo in-process deliberado da família F26; processos separados na mesma máquina via loopback TCP; PKI do operador; Pages não verificado; runs live sob AX-EVAL-PROTO-001 pendentes de endpoint/chaves.
