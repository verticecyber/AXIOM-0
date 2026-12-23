---
title: F38 — contrato da sonda fria v1
tier: archive
lang: pt
source: docs/project/auditoria-fase38/F38_COLD_PROBE_V1.md
html: documentacao/arquivo/auditoria-fase38/f38-cold-probe-v1/index.html
---

# F38 — contrato da sonda fria v1

A sessão real começa com URL raiz ou llms.txt, ferramentas liberadas e o enunciado da tarefa F38. Um avaliador externo preserva o contexto entregue, tempos, chamadas, sujeitos e recibos brutos. O validador scripts/f38_cold_probe.py validate --receipt baseline.json verifica schema e coerência declarada. A validação exige reexecução independente dos artefatos e não converte fixture em evidência de modelo real.

O recibo carrega os campos definidos em required do validador, incluindo HEAD, data, ambiente, modelo e adaptador, URLs e idiomas, sujeitos com hashes, resultados e testemunha, TTFP, tokens e fonte, turnos de reparo, chamadas, falhas e limites. Tokens indisponíveis são registrados como unavailable com justificativa. Cada URL é um objeto com url, status e lang.

O campo kind diferencia fixture e real. O resultado da validação do schema não afirma que uma sessão existiu. O baseline de adoção só é atendido por sessão real com evidências brutas verificáveis.

A prova inicial exige tier SMT_PROVED. O recibo registra repair_check_rc e repair_check_status apos o reparo, alem de pre_sha256 e repaired_pre_sha256 calculados sobre a mesma representacao da PRE; o validador rejeita divergencia. Isso verifica apenas a coerencia declarada: a revisao precisa conferir a representacao, os arquivos e os logs brutos.
