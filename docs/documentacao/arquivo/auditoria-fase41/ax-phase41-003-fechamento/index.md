---
title: AX-PHASE41-003 — Fechamento da F41 (AX-HOST-ABI)
tier: archive
lang: pt
source: docs/project/auditoria-fase41/AX-PHASE41-003_FECHAMENTO.md
html: documentacao/arquivo/auditoria-fase41/ax-phase41-003-fechamento/index.html
---

# AX-PHASE41-003 — Fechamento da F41 (AX-HOST-ABI)

## Decisão do operador

Em 2026-12-27, Juan enviou a ordem de fechamento da F41 como instrução direta ao executor, autorizando o fechamento local condicionado ao cumprimento integral do aceite no SHA validado por esta execução (prompt `PROMPT_FECHAMENTO_F41_EXECUTOR.md`, §1). A instrução se aplica ao candidato com PASS na reauditoria R6, `2f4030f3ace8ce9545c3c6eace41ad8ae209c1ab`, e à correção mínima de prontidão exigida pela própria ordem (§3), registrada em `20439b94e7dbfce684de226444167ed9ea399df2`. Push, PR, merge, publicação e abertura da F42 não foram autorizados e não foram executados.

## Veredito

F41 `CLOSED_VERIFIED` (fechamento local) no candidato efetivo `20439b94e7dbfce684de226444167ed9ea399df2`, sobre a base promovida da F40 `ca22d0b960b4039ecadfe52a366ac4f52036497f` (abertura `5c59dea79fbca5ea71c2dfecc7e261abef10a75b`). O PASS independente da R6 cobriu `BF41-R5-01`, o gate 32/32, a matriz 25/25, F36 9/9, replay 6/6 e dois builds idênticos; a única verificação inconclusiva (EOF de prontidão) foi liquidada nesta execução com prova executada nos dois sentidos (defeito reproduzido pela leitura do caminho de espera e corrigido com regressivo verde), conforme o adendo R6 do relatório.

- Parecer portável: `AX-PHASE41-002_VEREDITO_REAUDITORIA_R6.md`.

- Relatório de implementação: `AX-PHASE41-001_RELATORIO.md`.

- Perfis: `reconcilable` (consulta `LOOKUP` vinculada e reconciliação) e `opaque` (sem consulta nem reemissão, pendência conservadora).

- Limites: 2 workers + fila de 4, frame de 16.384 bytes com LF, `RLIMIT_AS` do peer de 268.435.456 bytes, deadline de parede de 5.000 ms por chamada (transporte e transições duráveis) e cancelamento liberado em até 3.000 ms com readback por PID.

- Evidências da rodada em `C:\Users\juanv\Downloads\AXIOM0_F41_REAUDITORIA_R6` (README de reprodução, logs com SHA-256, diffs/logs de mutação, manifestos dos dois builds e `SHA256SUMS` validado no destino); custódia local em `~/work/CLAUDE_AXIOM0_F41_R6_FECHAMENTO_20261227.json`.

- O SHA do commit que registra este fechamento é informado na entrega (não é gravado em si mesmo). F42–F44 seguem `PLANNED`.
