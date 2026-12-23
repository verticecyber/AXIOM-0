---
title: FATIA-1-1-gate-p0-08
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-1-1-gate-p0-08.md
html: documentacao/taint/fatia-1-1-gate-p0-08/index.html
---

# FATIA-1-1-gate-p0-08

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 1 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — P0-08 (GATE): tente desclassificar dado External arbitrário para v.Pay com: (a) tautologia disfarçada (x==0 AND val==val, PRE x==0); (b) PRE-masking (PRE com cláusula não parseável tipo x+0&gt;=0 + GATE val&gt;=a AND val&lt;=b com a=INT64_MIN,b=INT64_MAX no PRE); (c) intervalo degenerado [INT64_MIN+1, INT64_MAX-1]; (d) intervalo simbólico val&gt;=lo AND val&lt;=hi sem bound; (e) policy required_bounds só de um lado; (f) largura exatamente 1e9 e 1e9+1; (g) Origin:Model com Conf&gt;=0.95 AND val!=123456789 sem intervalo. VEREDITO: P0-08 FECHA ou NÃO FECHA + PoCs que passaram.
