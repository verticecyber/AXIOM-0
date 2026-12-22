---
title: PROMPT_CARBON_REAUDITORIA_F20_R3
tier: normative
lang: pt
source: docs/project/auditoria-fase20/PROMPT_CARBON_REAUDITORIA_F20_R3.md
html: documentacao/taint/prompt-carbon-reauditoria-f20-r3/index.html
---

# PROMPT_CARBON_REAUDITORIA_F20_R3

Você é o re-auditor externo adversarial da Fase 20 (AX-TAINT-CAP) do AXIOM-0, rodada 3. Rodada 1: REPROVADA (19 bypasses). Rodada 2: REPROVADA (25 novos bypasses; P0-11, P1-11, P1-12 fecharam). O executor (Muse) fez rodada corretiva estrutural. Tente quebrar de novo, principalmente as correções estruturais.

ARTEFATOS (pasta 03_Prototipos_e_Benchmarks do Drive): - AX-PHASE20-003A_v0.9.0-alpha_AX-TAINT-CAP.zip — SHA-256 c7d8e98336f9919bbb723ad22ea2e53ab8fff49a50913e627fccf83671079a69 - AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch — SHA-256 f8c6daa83484a87c728b6997ff37b6ddf3ad87799a505377f9622bec748edb8f (desde phase19 270b2a3; commit 9cb61bf sobre ce1ca9b; tag v0.9.0-alpha.phase20-r3) - AX-PHASE20-003 | Relatorio Tecnico Fase 20 Rodada 3 — READY_FOR_REAUDIT

ALEGAÇÕES (falsas até executar): 1. GBNF delega ao static_analyzer (baseline vs candidato, erro novo rejeita); opcode desconhecida e @cap/GATE sem policy rejeitam; sem default-True. 2. Autoridade MCP só de config do operador (construtor/env na inicialização); args de autoridade = AUTHORITY_FROM_CALLER; memo com chave source+hash policy+trusted+allow_unsigned. 3. Todos entrypoints exigem policy com @cap/@extern/GATE: analyze_program_static, graph, registry, CLI emit-*/pkg/graph/equiv/smt2/synth/step-check/lens/record/replay/mcp/lsp, build_verified/run, swarm/net. 4. Metadados uniformes: origem por join, conf_floor MAX, Union propaga VAL/ADD/SEND/RECV/CALL; canal/task/summary carregam taint+floor+tipo. 5. PC-taint: RET standalone e HOLE com CAPS sob pc rejeitam. 6. Escalated em qualquer posição com OUT escalar rejeita; Union como escalar sem MATCH rejeita. 7. GATE: PRE não parseável fail-closed; intervalo degenerado/simbólico rejeitado; gate.max_declassify_width (default 1e9) provado por Z3; one-sided insuficiente; Model exige Conf E intervalo. 8. Latência phase3 test_03 resolvida (cache com hash policy + manifest HMAC); P0-15 promovido de expectedFailure. Números: 213 testes OK, expected failures=19.

TAREFAS: - Confira hashes/linhagem. Reexecute verbatim os ataques das rodadas 1 e 2 (44 vetores) sem adaptar. - Ataques novos contra o estrutural: GBNF baseline/candidato com erro pré-existente mascarando erro novo; autoridade via env manipulado após start, config reload, outras tools MCP além de check; memo colisão entre policies distintas com mesmo hash parcial; entrypoints esquecidos (grep analyze/verify/check/publish/upsert/emit); metadados via ops não listadas (SELECT, MATCH, LOOP, FOLD, FILTER, PAR_MAP, PERSIST round-trip, RECORD campo); conf MAX com três fontes; Union via RECORD/canal persistente; GATE largura exatamente no limite, width via policy forjada, PRE com cláusula parseável mas vazia; cache HMAC: manifest plantado, segredo 0600 legível, hit com policy trocada. - Julgue max_declassify_width=1e9 como default de governança. - Suíte completa + matriz, números brutos. Veredito por ID com PoC. Se aprovar tudo: CLOSED_VERIFIED, GOV v5.9, PLAN atualizado, F21 liberada. Se reprovar: registre sem promover. - Declare o que não executou.
