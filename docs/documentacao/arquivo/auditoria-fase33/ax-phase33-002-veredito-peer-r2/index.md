---
title: Veredito peer — Fase 33 (AX-TRANSPORT-REAL), re-auditoria R2
tier: archive
lang: pt
source: docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase33/ax-phase33-002-veredito-peer-r2/index.html
---

# Veredito peer — Fase 33 (AX-TRANSPORT-REAL), re-auditoria R2

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-20, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 33 elegível a CLOSED_VERIFIED sobre 4c30ed3b29c379fe2e4a260eaf70d7a9e136939d, com correções obrigatórias na promoção (abaixo). Fase 34 PLANNED. Clone completo de verticecyber/AXIOM-0, HEAD conferido igual ao declarado, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Nenhum arquivo do repo editado.

## Bloqueadores da R1 — fechados, reexecutados

BF33-PEER-01 (counter pelo fio sem fill): frame com fill_sha256="00"*32 sem fill, fill ruim com hash correto, fill bom com hash divergente, required_budget com valor int e telemetry aninhada ⇒ todos rejeitados com strike, estado PROPOSED, pending_counter=None. Controle positivo: fill bom com hash correto ⇒ COUNTERED, verified_status=PROVED. Payload vazio recusado (target ausente) sem transição.

BF33-PEER-02 (target/contexto): os cinco kinds com target="#other" assinados corretamente ⇒ todos recusados fail-closed antes de transição; propose com context_sha256 divergente do contexto recusado.

BF33-PEER-03 (tls_binding dict): dict bem-formado recusado; MtlsBinding(...) direto recusado (token de cunhagem); pickle roundtrip de binding falha tipado (imutabilidade). Ressalva na correção obrigatória: subclasse/object.new ainda cunham (ver abaixo).

Tipos no fio: revised_pre string/cláusula vazia, budget_override string/lista de pares/valor vazio, clarification int, question_schema junk, finite_options string ⇒ recusados tipados sem mutação.

## Varredura declarada — reexecutada

counter_budget(fill_source=123), required_budget lista, telemetry aninhada ⇒ NegotiationError antes de assinar/mutar. Surrogates: fill com \ud800 falha tipado no parse; cláusula de política com surrogate falha tipado na assinatura; challenge com smt2 surrogate consome strike tipado, sem exceção crua. PEM inexistente em server/client context ⇒ MtlsChannelError. MCP: servidor mudo ⇒ AxiomMCPClientError em 1,0s com timeout=1.0; resposta garbage ⇒ erro tipado imediato; timeout=0/-1 ⇒ timeout tipado.

## Correções obrigatórias na promoção (nenhuma ressalva órfã)

Varredura por categoria ainda incompleta nos mesmos eixos que a rodada declarou fechar; corrigir e travar como contraprovas na suíte F33, regenerando docs:

- blocking_ambiguity não-string (int, lista) é aceito no fio e no caminho local ⇒ ESCALATED com payload malformado. Exigir str não-vazia nos dois caminhos.

- escalate_uncertain(finite_options="ab") local aceita e vira ['a','b'] (iteração de string) — divergência local/fio que a claim de guardas compartilhadas nega. Exigir lista.

- make_server_context(None,None,None) e paths int estouram TypeError cru, fora de MtlsChannelError.

- AxiomMCPClient.request(timeout="x"/None) estoura TypeError cru. Validar timeout numérico positivo, erro tipado.

- validate_binding usa isinstance: subclasse de MtlsBinding com init próprio (e object.new) cunha binding aceito, e o journal assinado registra canal mtls que nunca existiu — a claim "accepted only socket-minted" não cobre essas formas. Fechar por construção (type(...) is MtlsBinding + vedar subclasse) ou declarar explicitamente o resíduo in-process deliberado nas claims da F33, como a F26 fez. O peer recomenda fechar: é uma linha e a claim já promete.

Nenhum dos cinco reabre bluff, replay ou enfraquecimento de spec por terceiro: são tipos/erros crus e forja in-process deliberada. Por isso aprovação com correção obrigatória, não reprovação — mas a promoção só fecha com os cinco corrigidos e contraprovados, e o diff de promoção será conferido contra este veredito.

## Números brutos neste ambiente

Suítes F33+F32+F31+F30+F29+F26+F27+F28: 139 OK. F24+F26+F33 sob -W error::ResourceWarning: 75 OK. make test: principal 452 OK + adversarial 319 OK, exit 0, zero skips — batendo com o declarado. Claims sincronizadas (F33 READY_FOR_REAUDIT, F26–F32 CLOSED_VERIFIED, Fase 34 PLANNED); docs byte a byte pelo gate F26 dentro da suíte verde.

## Limites

PKI efêmera de loopback (produção é configuração do operador, declarado); par TLS em threads na mesma máquina; MCP contra o servidor do próprio repo; Pages não verificado; runs live AX-EVAL-PROTO-001 pendentes de endpoint/chaves.
