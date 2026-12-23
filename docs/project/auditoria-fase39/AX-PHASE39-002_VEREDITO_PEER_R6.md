# AX-PHASE39-002 — Veredito peer F39 R6 (reauditoria curta da correção R2)

> Transcrição do parecer do revisor peer independente recebido em 2026-12-23 (HEAD auditado `09d09c2405284bf1aeefe83c3cdb6175cda60fea` == `origin/f39/exec` à época).

Veredito peer F39 R6 — AX-LOCAL-ORACLE (reauditoria curta da correção R2)
APROVADA — correção obrigatória do R2 confirmada executando. Sem bloqueadores nem novas correções obrigatórias. F39 segue IN_PROGRESS: fechamento formal depende só da amostra live de agente frio ou decisão registrada do dono dispensando-a, e da promoção.
HEAD auditado: 09d09c2405284bf1aeefe83c3cdb6175cda60fea == origin/f39/exec; origin/main = f4e905a0daf918b6c5062f9cba5be1f84a060806.
Ambiente peer: clone ~/workspace/axiom0-f39-audit/clone-r5, TMPDIR no disco home, Python 3.12.3, Node v24.22.1, Z3 4.13.4, venv com requirements.lock hasheado + editable --no-deps (ambiente declarado no relatório do executor).
Superfícies honestas: Fases 17–38 CLOSED_VERIFIED, Fase 39 IN_PROGRESS (AGENTS/README/llms).
Causa da falha R3 isolada (não era regressão nem /tmp)
Primeira execução aqui reproduziu o sintoma do R3: suíte F39 Ran 16, FAILED (7 falhas, 1 erro), worker genuíno em INFRA_ERROR/WORKER_FAILED. Causa executada: sem o install editável, o worker (spawn com cwd temporário e env sanitizado sem PYTHONPATH) não encontra axiomc e sai rc≠0 — fail-closed honesto, sem veredito. Com o editable --no-deps do ambiente declarado, a suíte passa integral. Hipótese de exaustão de /tmp do R4 fica refutada como causa necessária.
Evidência executada
Suíte F39 dedicada: Ran 16 OK (32,1s), incluindo test_forged_worker_results_rejected_by_parent (sujeito zerado/receipt vazio e sujeito correto/obrigacões vazias → INFRA_ERROR/WORKER_BAD_RESULT, worker genuíno verificando).
Sweep F26 completo: Ran 40 OK (34,9s), inventário estendido com o novo site de comparação incluso.
Contraprovas próprias além da suíte, sobre fonte de POST falsa via parâmetro privado _worker_module: pre_satisfiable=False, seq booleano, digest maiúsculo, operation="preview", status fora do conjunto fechado e receipt com sujeito divergente — todos INFRA_ERROR/WORKER_BAD_RESULT.
Builder 2× rc=0, 243 páginas/598 arquivos, git status --porcelain vazio após cada run e ao fim.
Descriptor CLI responde axiom.local-oracle.v1 coerente.
Resíduo declarado (não bloqueador)
Worker forjado plausível (sujeito correto, obrigação bem-formada inventada, pre_satisfiable=True) ainda é aceito pelo pai — PoC próprio executado. É o resíduo do threat model já aceito: worker é toolchain confiável e o parâmetro é privado, inalcançável por CLI/MCP (schema fechado). A correção do R2 exigia vínculo sujeito/operação/status/receipt, e é isso que está fechado e travado; distinguir obrigação real de inventada exigiria o pai reverificar, o que anularia o desenho do worker descartável.
Pendente externo
Amostra live de agente frio F39: não executada; fixture segue rotulado fixture. Fechamento exige essa evidência ou dispensa registrada do dono.
make test completo 525+392 não reexecutado nesta rodada curta (relato do executor + suíte/sweep acima).
