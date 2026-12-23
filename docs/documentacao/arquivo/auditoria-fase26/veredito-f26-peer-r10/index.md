---
title: Veredito peer Muse R10 — Fase 26 (sobre `cb8f853`)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R10.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r10/index.html
---

# Veredito peer Muse R10 — Fase 26 (sobre `cb8f853`)

Declaração de proveniência deste arquivo: o parecer integral do peer Muse sobre a rodada 10 não foi recebido como arquivo no checkout nem em `Downloads` até a execução da rodada 11. O texto abaixo é a transcrição fiel dos achados transmitidos ao executor no prompt da rodada corretiva 11 (decisão do dono, 2026-12-16), incluindo o ambiente e os números reportados pelo peer. Nenhuma frase foi inventada; o que o peer escreveu além disso não está arquivado aqui por não ter sido recebido. O parecer do Luna sobre a R10, se houver, também não foi recebido como arquivo até esta execução e entra como cross-family independente quando chegar.

Ambiente do peer (reportado): clone limpo, venv `--require-hashes`, Python 3.12.3, Node v24, gcc 13.3, z3 4.13.4; F26 isolada 36 OK, suíte completa com Node OK nesse ambiente. Números do peer não são transferidos para o ambiente WSL do executor.

## BF26-R10-PEER-01 — claims falsas repetidas

README e REMEDIATION_STATUS dentro do commit publicado `cb8f853` afirmam que a R10 é "local" / "not committed or pushed" / "remains local and uncommitted/unpushed". É o mesmo defeito BF26-R9-PEER-03, agora sobre a própria rodada que o corrigia. Claim de estado falsa em superfície pública reprova pela régua da fase.

Correção exigida: texto de estado escrito para o estado publicado (ou gerado a partir dele), conferido no commit que o publica — nunca descrever a rodada em andamento como se ela fosse o estado final, nem o estado final como "local/uncommitted" dentro do commit que o publica. Sincronizar README, REMEDIATION_STATUS, PLAN/GOV quando afetados, STATUS_LINE do builder e docs geradas; conferir a mensagem do commit contra o diff antes de publicar; regenerar docs e exigir igualdade byte a byte.

## BF26-R10-PEER-02 — sweep cego a bindings novos

Cinco formas próprias executando `PROVED` com zero sítios no coletor: walrus `(a:=VerdictStatus).PROVED`; dict subscript `{'x':VerdictStatus}['x'].PROVED`; lambda default `lambda a=VerdictStatus: a.PROVED`; comprehension `[a.PROVED for a in [VerdictStatus]][0]`; except binding via `e.args[0].PROVED`. Import/binding comum, fora do resíduo in-process declarado; torna falsa a claim de inventário completo de nascimentos.

Correção exigida (estrutural, não enumerativa): o coletor deve tratar QUALQUER binding novo do símbolo formal (VerdictStatus / membro formal / mint) como sítio por padrão — não manter lista de formas de binding já vistas. Resolver as cinco formas acima como contraprova travada, com mutação por forma exigindo falha do gate. Se uma sexta forma de binding comum escapar, a resposta não é adicionar a sexta à lista: é corrigir o critério do coletor. Declarar nominalmente qualquer resíduo que restar, com justificativa.

## Pontos confirmados pelo peer (não reabrir)

Badge por bool removido; bindings da R9 detectados (tuple/list unpack, default arg, for, with, star e nested unpack); tensor só após Z3 QF_LRA unsat com regras do tipo de saída e SPEC INV fail-closed; SmtEvidence com proof_kind + subject_digest e factories validando escopo; sweep das formas R8 (alias, atributo de módulo, rebind, construtor, `__members__`, `getattr`, mint aliasado); proveniência runtime, mint pós-solver, derived sem base falsa, agregado sem evidência PARTIAL_REJECTED, graph neutro, GBNF gerado, igualdade byte a byte das docs, modelo de ameaça com resíduo in-process declarado nominalmente.

Decisão do peer: REPROVADO. Fase 26 em `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` vedado; Fase 27 PLANNED.
