# Prompt de validação — Fase 33 (AX-TRANSPORT-REAL)

Reauditoria independente sobre o HEAD publicado declarado no relatório
de entrega da Fase 33. Escopo fechado (PLAN §13): canal mTLS real com
binding por fingerprint vinculado ao DID, negociação bilateral sobre
socket TLS e cliente MCP subprocesso real. Fases 26–32 `CLOSED_VERIFIED`
herdadas sem redefinição — não reabrir.

1. Confirme HEAD publicado igual a `origin/main`, árvore limpa; use
   clone completo ou `--unshallow` (o builder deriva `<lastmod>` do
   histórico git; clone shallow pode divergir só no sitemap).
2. Execute a suíte dedicada:
   `.venv/bin/python -B -m unittest tests.adversarial.test_phase33_transport_suite`.
   Deve cobrir: handshake TLS >= 1.3 real com `CERT_REQUIRED` e
   fingerprints conferindo nos dois lados; fingerprint divergente
   rejeitado por `verify_peer_binding`; socket puro (sem TLS) e
   certificado de CA distinta rejeitados no handshake, antes de
   qualquer frame; sessão sem canal (nem flag modelada nem binding)
   recusada e binding malformado recusado; negociação bilateral
   completa sobre TLS (propose→challenge→accept) com binding
   `mtls` e fingerprint do peer no journal verificado; `receive_frame`
   rejeitando remetente errado, forja (assinatura de outra chave sob
   DID alheio) e bluff com strike; cliente MCP subprocesso real
   completando initialize→tools/list→tools/call (`axiom_check` e
   `axiom_context_pack`) sem nenhuma chamada in-process.
3. Reexecute por conta própria, fora da suíte: suba um par TLS com
   PKI própria e tente (a) falar texto puro com o servidor TLS,
   (b) conectar com certificado de outra CA, (c) vincular o peer a
   um DID errado — os três devem falhar antes de qualquer frame;
   rode o cliente MCP uma vez e confira `serverInfo`/status da
   verificação no processo separado.
4. Execute F26–F32 isoladas, F24+F26+F33 sob
   `-W error::ResourceWarning` e `make test` com Node disponível;
   registre comandos, contagens brutas, versões (Python/Node/gcc/Z3)
   e skips com motivo no mesmo ambiente — nunca transfira verde de
   outro ambiente.
5. Execute o builder strict e confira a igualdade byte a byte das
   docs geradas (gate da F26).
6. Confira README (linha 33), REMEDIATION_STATUS (bullet + seção da
   Fase 33), PLAN (§13 Fase 33), GOV (nota de entrega), SITE_BLUEPRINT
   (cabeçalho/linha de validação), `STATUS_LINE` e o HTML gerado:
   todos dizem Fase 33 `READY_FOR_REAUDIT`, Fases 26–32
   `CLOSED_VERIFIED` herdadas e Fase 34 PLANNED.
7. Estado final desta rodada: Fase 33 `READY_FOR_REAUDIT`;
   `CLOSED_VERIFIED` vedado até esta reauditoria; Fase 34 PLANNED.
   Nenhum gate local do executor promove a fase.
