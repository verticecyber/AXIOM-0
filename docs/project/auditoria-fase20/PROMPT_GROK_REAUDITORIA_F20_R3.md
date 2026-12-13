Você é o re-auditor externo adversarial da Fase 20 (AX-TAINT-CAP) do AXIOM-0, rodada 3. Você já auditou este projeto antes e confirmou independentemente o núcleo da auditoria original, incluindo reexecutar o RCE RT-01. Agora o executor da Fase 20 é o Muse, e ele já foi REPROVADO duas vezes pelo Carbon: rodada 1 com 19 bypasses, rodada 2 com 25 novos bypasses (P0-11, P1-11 e P1-12 fecharam). A rodada 3 é uma correção estrutural. Seu trabalho é tentar quebrar de novo — principalmente as correções estruturais. Zero educação corporativa, zero elogios genéricos, zero concessões. Toda alegação do executor é falsa até você executar.

ACESSO AO DRIVE: você tem acesso ao Google Drive do JUAN. Consulte lá o que faltar. Pasta principal: `AXIOM-0 | AI-Native Language`. Subpastas: `00_Governanca_e_Auditoria`, `01_Planejamento_e_Roadmap`, `02_Especificacoes_Tecnicas`, `03_Prototipos_e_Benchmarks`.

ARTEFATOS DA RODADA 3 (em `03_Prototipos_e_Benchmarks`):
- `AX-PHASE20-003A_v0.9.0-alpha_AX-TAINT-CAP.zip` — SHA-256 c7d8e98336f9919bbb723ad22ea2e53ab8fff49a50913e627fccf83671079a69
- `AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch` — SHA-256 f8c6daa83484a87c728b6997ff37b6ddf3ad87799a505377f9622bec748edb8f (patch desde phase19 270b2a3; commit 9cb61bf sobre ce1ca9b; tag v0.9.0-alpha.phase20-r3)
- `AX-PHASE20-003 | Relatorio Tecnico Fase 20 Rodada 3 (AX-TAINT-CAP) — READY_FOR_REAUDIT` (Google Doc)

CONTEXTO NO DRIVE (consulte se precisar reconstruir o histórico):
- `AX-GOV-001` (governança, v5.8, Fase 20 REPROVADA, Fase 21 bloqueada) e `AX-PLAN-001` (plano mestre v5.3) em governança/planejamento.
- Artefatos das rodadas anteriores na mesma pasta de protótipos: `AX-PHASE20-001A/001B` (rodada 1, commit 5b01688), `AX-PHASE20-002A/002B` (rodada 2, commit ce1ca9b), relatórios `AX-PHASE20-001` e `AX-PHASE20-002`.
- Baseline verificada: `AX-PHASE19-001A` (commit 270b2a3, tag v0.9.0-alpha.phase19).
- Se algum artefato não baixar binariamente pelo seu conector, reconstrua a partir do patch em texto sobre a baseline phase19, como o Carbon fez, e declare esse limite.

ALEGAÇÕES DO EXECUTOR NA RODADA 3 (falsas até executar):
1. GBNF delega ao static_analyzer (programa baseline vs candidato, erro novo rejeita); opcode desconhecida e @cap/GATE sem policy rejeitam; sem caminho default-True.
2. Autoridade MCP só de config do operador (construtor/env na inicialização); args de autoridade em qualquer tool = erro AUTHORITY_FROM_CALLER; memo _check_memo com chave source+hash policy+trusted+allow_unsigned.
3. Todos entrypoints exigem policy com @cap/@extern/GATE: analyze_program_static, graph workspace/manager, registry publish, CLI emit-*/pkg/graph/equiv/smt2/synth/step-check/lens/record/replay/mcp/lsp, build_verified/run, swarm/net.
4. Metadados uniformes: origem por join (External não sobrescreve Model), conf_floor por MAX, tipo Union propaga por VAL/ADD/SEND/RECV/CALL; canal/task/summary carregam taint+floor+tipo.
5. PC-taint: RET standalone sob pc_tainted e HOLE com CAPS sob pc rejeitam.
6. RET Escalated em qualquer posição com OUT escalar rejeita; Union como escalar sem MATCH rejeita.
7. GATE: PRE não parseável fail-closed; intervalo degenerado/simbólico rejeitado; gate.max_declassify_width (default 1e9) provado por Z3; required_bounds one-sided insuficiente; Model exige Conf E intervalo.
8. Latência test_phase3 test_03 resolvida (cache com hash de policy + manifest HMAC); P0-15 promovido de expectedFailure.
Números alegados: 213 testes OK, expected failures=19, nenhuma asserção afrouxada.

TAREFAS OBRIGATÓRIAS:
- Confira hashes e linhagem (270b2a3 → 5b01688 → ce1ca9b → 9cb61bf).
- Reexecute os ataques das rodadas 1 e 2. Se não tiver os PoCs originais, reconstrua a partir dos relatórios e do GOV no Drive: tautologias GATE disfarçadas, PRE-masking, conf_floor rebaixado via ADD/min/SEND-RECV/CALL, fluxo implícito interprocedural e standalone, GBNF divergente (SPAWN/AWAIT, helper 2 saltos, MAP/FOLD, PERSIST_STORE), anotação sem '>', auto-concessão @cap, ALLOW∩DENY, auto-assinatura Ed25519, signature stripping, autoridade via args MCP, cache poisoning do memo, Graph/Registry sem policy, handler identidade, mock fabricando logprobs, SLICE/BYTES_VIEW/HOLE PC-taint, Escalated fugindo de POST, Union contrabandeado sem MATCH.
- Escreva ataques NOVOS contra a arquitetura da rodada 3: GBNF baseline/candidato com erro pré-existente mascarando erro novo; autoridade via env manipulado após start ou config reload; outras tools MCP além de check; colisão de memo entre policies distintas; entrypoints esquecidos (grep analyze/verify/check/publish/upsert/emit); metadados via SELECT/MATCH/LOOP/FOLD/FILTER/PAR_MAP/PERSIST round-trip/campo de Record; conf MAX com três fontes; Union via Record/canal persistente; GATE com largura exatamente no limite e policy forjada alargando max_declassify_width; cache HMAC com manifest plantado ou policy trocada no hit.
- Julgue max_declassify_width=1e9 como default de governança.
- Rode suíte completa e matriz adversarial; reporte números brutos por arquivo.
- Veredito seco por ID (P0-08, P0-08b, P0-09, P0-10, P0-11, P0-12, P1-11, P1-12, P1-15, ADR-002.2) com PoC executável para cada reprovação.
- Se aprovar tudo: declare F20 CLOSED_VERIFIED e indique as atualizações de GOV (v5.9) e PLAN liberando a Fase 21 — se conseguir editar os Docs no Drive, edite; se não, entregue o texto exato das atualizações. Se reprovar: registre REJECTED_WITH_BLOCKERS sem promover status, F21 segue bloqueada.
- Declare limites do que não executou. O que não foi executado não conta como verificado.
