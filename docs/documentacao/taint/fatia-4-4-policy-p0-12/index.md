---
title: FATIA-4-4-policy-p0-12
tier: normative
lang: pt
source: docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-4-4-policy-p0-12.md
html: documentacao/taint/fatia-4-4-policy-p0-12/index.html
---

# FATIA-4-4-policy-p0-12

Você é auditor adversarial do AXIOM-0, Fase 20 rodada 3, FATIA 4 de 6. Faça SÓ esta fatia. Seja curto e executável: rode código, cole saída real, veredito seco. Sem elogios.

SETUP (uma vez nesta sessão): no Drive, pasta `AXIOM-0 | AI-Native Language` &gt; `03_Prototipos_e_Benchmarks`, baixe `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` e a baseline `AX-PHASE19-001A` (zip). Aplique o patch sobre a baseline. Instale z3-solver==4.13.4.0 e cryptography==44.0.0 se faltarem. Se o zip não baixar, reconstrua pelo patch em texto e declare. Se já fez setup em fatia anterior nesta sessão, reutilize.

REGRA: alegação do executor é falsa até você executar. PoC que passa PROVED/executa = REPROVA a fatia. Cole o PoC e a saída.

TAREFA — P0-12 (policy/autoridade): tente (a) @cap auto-concedido sem policy em check_source, analyze_program_static, Graph upsert, Registry publish, CLI emit-c; (b) ALLOW∩DENY; (c) policy auto-assinada com chave própria; (d) signature stripping; (e) MCP axiom_check com allow_unsigned_policy=True / trusted_pubkeys próprios nos args; (f) cache poisoning: chamada permissiva seguida de estrita no mesmo MCP; (g) outras tools MCP com args de autoridade. VEREDITO: P0-12 FECHA ou NÃO FECHA + PoCs.
