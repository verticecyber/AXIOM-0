---
title: FATIA-6-6-suites-regressao
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-6-6-suites-regressao.md
html: documentacao/taint/fatia-6-6-suites-regressao/index.html
---

# FATIA-6-6-suites-regressao

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 6 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — suítes e regressões: rode a suíte completa (python -m unittest discover -s tests) e reporte números brutos por arquivo adversarial (matriz, phase18, phase19, phase20, round2, round3), expected failures, e test_phase3 test_03 + test_phase4 test_05 isolados. Confira se alguma asserção da matriz foi afrouxada vs baseline phase19 (diff). Confira hashes: zip 003A c7d8e983..., patch 003B f8c6daa8... se conseguir baixar. VEREDITO: números + regressão sim/não.
