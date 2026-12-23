---
title: FATIA-2-2-conf-p0-08b
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-2-2-conf-p0-08b.md
html: documentacao/taint/fatia-2-2-conf-p0-08b/index.html
---

# FATIA-2-2-conf-p0-08b

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 2 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — P0-08b (conf_floor): @infer Conf&gt;=0.99 deve manter piso em qualquer derivação. Tente rebaixar via: ADD [%0,0]; combinar com @infer Conf&gt;=0.10 via EQ e via ADD[DIV,DIV]; SEND/RECV; CALL #helper que retorna INFER; HOLE; MAP; SELECT; campo de Record. Depois GATE Conf&gt;=0.95 (ou 0.50 no caso combinado) e CALL v.Pay. VEREDITO: P0-08b FECHA ou NÃO FECHA + PoCs.
