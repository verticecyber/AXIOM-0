---
title: Veredito peer — Fase 32 (AX-NEGOTIATE), correção R2
tier: archive
lang: pt
source: docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md
html: documentacao/arquivo/auditoria-fase32/ax-phase32-002-veredito-peer-r2/index.html
---

# Veredito peer — Fase 32 (AX-NEGOTIATE), correção R2

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-20, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 32 elegível a CLOSED_VERIFIED, HEAD 69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2; Fase 33 PLANNED. Ambiente: clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4.

## Bloqueadores da R1 fechados, reexecutados com PoCs próprios

BF32-PEER-01 (.smt2 sem vínculo): artefato do worker nunca é executado/confiado; PRE_POST_CONTRADICTION sempre reexecuta a obrigação derivada da spec. Sobre spec satisfazível, rejeitados com strike: (assert false), variável alheia contraditória q&gt;5 ∧ q&lt;3, lixo não-SMT2, smt2 vazio, só (check-sat) e codificação real de PRE+POST (sat). Controle positivo: spec genuinamente contraditória aceita com smt2 falso e sem smt2 — aceitação vem da obrigação da spec, não do artefato.

BF32-PEER-02 (DECREASES: x - y): bound recomputado witness[x] − witness[y]. {x:10,y:9} com required_steps=10 rejeitado com strike (bound real 1); {x:10,y:0} aceito; subtraendo ausente rejeitado com strike; bound igual ao orçamento, bound negativo e required_steps divergente rejeitados; forma de variável única legítima aceita e bluff de required_steps rejeitado.

Kind desconhecido consome quota: NOPE, variante de caixa e string vazia geram strike cada; 3 tentativas ⇒ BLOCKED. challenge_kind=None idem, strike sem exceção crua.

Regressões conferidas: overflow bluff rejeitado com strike; counter com fill que quebra POST rejeitado.

## Números brutos

Suítes F32+F31+F30+F29+F26+F27+F28 113 OK. F24+F26 sob -W error::ResourceWarning 54 OK. make test completo: principal 426 OK + adversarial 293 OK, exit 0, zero skips (Node presente). Claims sincronizadas contra o HEAD (F32 READY_FOR_REAUDIT, CLOSED_VERIFIED vedado até esta re-auditoria, Fase 33 PLANNED); docs byte a byte pelo gate F26 dentro da suíte verde. Diff da correção restrito a axiomc/negotiation.py, suíte F32, relatório e docs geradas.

## Correção obrigatória na promoção

Nenhuma. Promoção é só claims, veredito arquivado e docs regeneradas.

## Limites

Sem canal mTLS real (sessão in-process com authenticated_channel=True declarado); Pages não verificado; resíduos declarados (forja in-process, fluxo opaco/reexportação) fora do critério.
