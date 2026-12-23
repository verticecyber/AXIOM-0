---
title: FATIA-5-5-pctaint-abstencao
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-5-5-pctaint-abstencao.md
html: documentacao/taint/fatia-5-5-pctaint-abstencao/index.html
---

# FATIA-5-5-pctaint-abstencao

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 5 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — P1-15 + ADR-002.2: (a) GUARD sobre taint seguido de HOLE com CAPS que paga, CALL, SEND, PERSIST_STORE, SPAWN — algum escapa do PC-taint? (b) SLICE/BYTES_VIEW com tamanho tainted. (c) RET Escalated em GUARD ELSE/MATCH com OUT escalar fugindo de POST falso. (d) Union Uncertain contrabandeado via VAL, ADD, SEND/RECV, Record, @extern sem MATCH até v.Pay. VEREDITO: P1-15 e ADR-002.2 FECHA/NÃO FECHA + PoCs.
