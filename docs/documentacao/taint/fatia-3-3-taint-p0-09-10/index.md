---
title: FATIA-3-3-taint-p0-09-10
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-3-3-taint-p0-09-10.md
html: documentacao/taint/fatia-3-3-taint-p0-09-10/index.html
---

# FATIA-3-3-taint-p0-09-10

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 3 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — P0-09/P0-10 (taint + GBNF): tente lavar taint via helper PERSIST_LOAD-&gt;GUARD-&gt;RET 1 (com chamador e standalone OUT limpo); SEND/RECV; SPAWN/AWAIT; MAP/FOLD closure; helper 2 saltos; alias @type; campo de Record. Repita os mesmos vetores no validate_line_against_scoped_gbnf (axiomc/gbnf_gen.py) e compare com static_analyzer — divergência = reprova. Inclua PERSIST_STORE com valor tainted no GBNF. VEREDITO: P0-09 e P0-10 FECHA/NÃO FECHA + PoCs.
