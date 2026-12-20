# AX-PHASE34-001 — Entrega da Fase 34 (AX-NEGOTIATE-MP)

**Base:** Fases 26–33 `CLOSED_VERIFIED` (F33 aprovada na reauditoria peer R2 sobre `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d`, promoção em `aad5386`)
**Estado:** Fase 34 `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado até reauditoria independente; Fase 35 PLANNED.
**Escopo:** aberto por decisão do dono em 2026-12-20, fechando o limite declarado da Fase 33 (par TLS em threads na mesma máquina). Sem novos opcodes.

## Escopo entregue (`axiomc/negotiation_mp.py`, CLI `axiom negotiate`)

- **Dois processos separados:** o arquiteto roda como servidor
  (`--role server`, anuncia a porta em linha JSON quando `--port 0`)
  e o worker como cliente (`--role client`), falando mTLS TCP real
  com PKI do operador (cert/key/CA por arquivo; certificado do peer
  pinado por arquivo). Cada ponta cunha o `MtlsBinding` via
  `verify_peer_binding` (fingerprint → DID esperado) **antes** de
  qualquer frame; pin divergente falha nas duas pontas.
- **Troca bilateral completa sobre o fio:** PROPOSE_SPEC do
  arquiteto; ação do worker — CHALLENGE_SPEC (reprovado no Z3 do
  arquiteto, anti-bluff), COUNTER_BUDGET (fill carregado no frame e
  reprovado PRE⇒POST) ou ESCALATE_UNCERTAIN estruturado — e
  ACCEPT_POLICY assinada de volta. Valem todas as garantias das
  Fases 32/33: alvo/contexto, envelope fechado, tipos estritos,
  quota anti-bluff.
- **Journals por processo:** o arquiteto exporta journal assinado
  Ed25519 com `generator.channel` mTLS cunhado (fingerprint do
  worker); o worker exporta journal não assinado com o canal do
  peer registrado (fingerprint do arquiteto).
- **Contrato de CLI fail-closed:** resumo JSON (`status/state`) em
  stdout e rc=0 em troca completa; qualquer falha tipada imprime
  `{"status": "ERROR", "error_type": ...}` em stderr, rc=2, e
  nenhum journal é escrito.

Suíte dedicada: `tests/adversarial/test_phase34_multiproc_suite.py`
(processos reais via subprocesso `axiom negotiate`: challenge,
counter e escalate entre processos com journals verificados; pin
de peer divergente rejeitado nas duas pontas sem journal).

Fora de escopo (sem redefinição): semântica das Fases 26–33;
emissão de PKI (configuração do operador); máquinas distintas
(loopback TCP real entre processos); runs live sob AX-EVAL-PROTO-001.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc
15.2.0, Z3 4.13.4. Os números finais da árvore publicada são
reportados no relatório de entrega da rodada.

A entrega não promove a fase.
