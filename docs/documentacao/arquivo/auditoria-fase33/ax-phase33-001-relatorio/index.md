---
title: AX-PHASE33-001 — Entrega da Fase 33 (AX-TRANSPORT-REAL)
tier: archive
lang: pt
source: docs/project/auditoria-fase33/AX-PHASE33-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase33/ax-phase33-001-relatorio/index.html
---

# AX-PHASE33-001 — Entrega da Fase 33 (AX-TRANSPORT-REAL)

Base: Fases 26–32 `CLOSED_VERIFIED` (F32 aprovada na reauditoria peer R2 sobre `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2`, promoção em `bb7a373`/`d8afe6c`) Estado: Fase 33 `CLOSED_VERIFIED` por reauditoria peer independente R2 do HEAD `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d` (veredito: `AX-PHASE33-002_VEREDITO_PEER_R2.md`); Fase 34 PLANNED. Escopo: aberto por decisão do dono em 2026-12-20 (transporte + MCP reais), fechando os limites declarados das Fases 31/32. Sem novos opcodes.

## Escopo entregue

- Canal mTLS real (`axiomc/mtls_channel.py`): contextos TLS &gt;= 1.3 com `CERT_REQUIRED` sobre TCP (PEM do operador; o módulo não emite certificados nem guarda raízes de confiança). O handshake conclui antes de qualquer frame; o binding do canal é o SHA-256 do certificado DER do peer + versão/cipher, vinculado ao DID esperado por mapa fingerprint→DID (`verify_peer_binding`). Sem certificado, com CA distinta ou fingerprint divergente: fail-closed antes de qualquer frame `!AXIOM-MSG`.

- Negociação bilateral sobre o canal real (`axiomc/negotiation.py`): `NegotiationSession` aceita `tls_binding` verificado como satisfação do requisito de canal autenticado (a flag modelada permanece apenas no modo in-process, explicitamente rotulado no journal). `receive_frame` verifica assinatura Ed25519, envelope fechado, DID esperado do peer e estado da sessão antes de aplicar qualquer transição — challenge recebido que não confirma custa o mesmo strike `ERR_INVALID_CHALLENGE_PROOF` da submissão local. Todo frame exige `target` igual ao hole da sessão (e hash do contexto conferido no propose, com tipos de `context`/`context_sha256` conferidos antes do SHA-256); o counter recebido carrega o fill (`fill_source` + hash) e é reprovado no Z3 antes de transicionar — fill ausente, oversized (&gt;1 MiB), hash divergente ou prova falhada consome strike/quota do worker (anti-DoS); `tls_binding` só é aceito cunhado de socket e imutável (`MtlsBinding`, dict solto recusado). O binding verificado é registrado no journal exportado (`generator.channel`). Frames fluem sobre o socket TLS nas wire types 0x30–0x34 da Fase 32, sem redefinição.

- Varredura de tipos/erros crus (pré-R2): caminhos locais de counter/escalação compartilham as guardas tipadas do fio (fill não-string/oversized, `question_schema` não-dict e cláusulas de política vazias recusados antes de assinar ou mutar; payloads com surrogates UTF-8 falham tipados); falhas de criação de contexto TLS viram `MtlsChannelError`; requisições do cliente MCP têm timeout duro tipado (`AxiomMCPClientError`).

- Cliente MCP real (`axiomc/mcp_client.py`): cliente stdlib que spawna `axiom mcp` como subprocesso e fala JSON-RPC 2.0 newline-delimited over stdio (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) contra o processo servidor real — nenhuma chamada in-process ao objeto servidor. Exercita `axiom_check` (verificação com status agregado) e `axiom_context_pack` (briefing da Fase 30) de ponta a ponta.

Suíte dedicada: `tests/adversarial/test_phase33_transport_suite.py` (PKI efêmera de loopback gerada no teste, como na Fase 24; handshake real + binding; socket puro e certificado de CA distinta rejeitados; fingerprint divergente rejeitado; negociação bilateral completa propose→challenge→accept sobre TLS com binding no journal verificado; `receive_frame` rejeitando remetente errado, forja e bluff; cliente MCP subprocesso initialize→tools/list→tools/call).

Fora de escopo (sem redefinição): semântica das Fases 26–32 (tiers, journal, álgebra de edição, negociação), emissão de certificados de produção (PKI é configuração do operador), runs live sob AX-EVAL-PROTO-001.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0 (PATH explícito do nvm), gcc 15.2.0, Z3 4.13.4. Os números finais da árvore publicada são reportados no relatório de entrega da rodada.

A entrega original foi `READY_FOR_REAUDIT`; a promoção não foi autoassinada.

## Fechamento (reauditoria peer R2)

A Fase 33 foi aprovada por reauditoria peer independente (R2) sobre o HEAD `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d` e fechada `CLOSED_VERIFIED` nesta publicação; veredito integral arquivado em `AX-PHASE33-002_VEREDITO_PEER_R2.md` (clone completo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4). Evidência do peer sobre `4c30ed3`: suítes F33+F32+F31+F30+F29+F26+F27+F28 139 OK; make test 452 + 319 OK, zero skips; F24+F26+F33 75 OK sob `-W error::ResourceWarning`. A promoção carrega as cinco correções obrigatórias do R2: validador único de escalação no caminho local e no fio (`blocking_ambiguity` str não-vazia, `finite_options` lista real), guardas tipadas de paths PEM nos dois contextos, validação de `timeout` do cliente MCP (numérico finito positivo; bool/NaN/inf recusados), e `MtlsBinding` fechado por construção (sem subclasses; `type(...) is` + registro de identidade cunhada contra `object.__new__`) — tudo travado por contraprovas aditivas na suíte F33 (contagens acima das do veredito R2 vêm só dessas contraprovas).

Limites declarados do veredito R2, sem suavização: PKI efêmera de loopback (produção é configuração do operador); par TLS em threads na mesma máquina; MCP contra o servidor do próprio repo; Pages não verificado; runs live sob AX-EVAL-PROTO-001 pendentes de endpoint/chaves.
