# AX-PHASE38-002 — Veredito peer F38 R5

> Transcrição do parecer do revisor peer independente recebido em 2026-12-23 (HEAD auditado `5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060`).

Veredito peer F38 R5 — REPROVADA para fechamento neste HEAD (bloqueador único, correção mínima)
HEAD auditado: 5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060 == origin/main (ls-remote conferido).
Candidato: c15ddfd094547e6be5f9235e6741a464cbc628fc. git diff c15ddfd0 HEAD = 0 linhas (árvore byte-idêntica ao candidato, como relatado).
Ambiente: clone limpo, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4, requirements.lock --require-hashes.
Autorização: permanente de JUAN para executar o clone do AXIOM-0.
Evidências externas — conferidas e satisfeitas
CI remoto (API GitHub, leitura própria): run 51329850854 sobre 19e73a6d = failure; run 51331771387 sobre d7b1a4f4 = failure; run 51333307421 sobre c15ddfd0 = success. PR #1: closed, merged=true, merge_commit=5b2c4083, head=c15ddfd0. Delta 19e73a6d..c15ddfd0 = 06930bad (fetch-depth: 0 nos dois jobs + probe rustc, conferido no workflow), 87e394e9 (fix gerador Rust em evals/heldout_eval.py), d7b1a4f4/c15ddfd0 (gerados).
Pages publicado (GET próprio, 10/10 HTTP 200, SHA-256 iguais aos arquivos de docs/ na main): llms.txt, agent-index.json, llms-normative.txt, study/overview.html, study/contracts.html, study/quickstart.html, documentacao/agent-mode/, documentacao/exemplos/, documentacao/exemplos/00-indice/, documentacao/.
Sonda fria: scripts/f38_cold_probe.py validate --receipt docs/project/auditoria-fase38/evidencias/f38-cold-baseline-receipt.json → VALID, rc=0. Reexecução independente da cápsula do log neste clone: sha256 85e5882b…f4584 idêntico ao recibo; check PROVED/SMT_PROVED rc=0 (5 obrigações, 1 TEST); run --ints=7 → OK(value=30) rc=0; variante POST OUT <= 10 → rc=1, testemunha q=5, OUT=22, delta idêntico ao recibo. Limites declarados no recibo (tokens unavailable com causa, node ausente na sessão fria, bytes iniciais loopback do candidato) permanecem declarados, não escondidos.
Reexecuções locais
Suíte F38 dedicada: Ran 9 OK, rc=0.
F36+F37+F26 (gate builder): Ran 33, FAILED (failures=1), rc=1 — ver bloqueador.
Status canônico coerente com a rodada: Fases 17–37 CLOSED_VERIFIED, F38 IN_PROGRESS (README, AGENTS.md, llms.txt, study/status.md). Nenhuma auto-promoção.
Bloqueador
BF38-PEER-01 — gate do builder falha no HEAD publicado da main (drift de sitemap pós-squash).
test_builder_twice_leaves_tree_clean falha sobre 5b2c4083: drift em docs/documentacao/sitemap.xml, 2 entradas lastmod 2026-12-22 → 2026-12-23 (arquivo/auditoria-fase38/ax-phase38-000-abertura/ e comece/quickstart/). Causa executada e isolada: o builder deriva lastmod da data do último commit que tocou a fonte; o squash merge colapsou o histórico do candidato num commit de 2026-12-23, então a árvore byte-idêntica ao candidato não é mais reproduzível a partir da história da main. Prova: o mesmo teste isolado passa em worktree do candidato c15ddfd0 (Ran 1 OK, árvore limpa) e falha na main. É a mesma família do BF37-PEER-02. CI verde foi sobre o candidato, não sobre a main pós-squash; declarar CLOSED_VERIFIED sobre um HEAD cujo gate sugerido pelo próprio pacote reprova seria fechar sem prova.
Correção mínima (promoção): regenerar o site sobre a main atual (sitemap com as datas da história vigente), atualizar o relatório F38 com o adendo final (run 51333307421 success, merge 5b2c4083, Pages 10/10 — hoje o relatório ainda diz Pages pendente e não registra o run 3), promover o status F38 nas superfícies travadas e reexecutar F38 (9) + F36/F37/F26 (33) verdes com árvore limpa no HEAD resultante. Reauditoria curta desse HEAD fecha a fase; nenhuma outra evidência precisa ser refeita.
Não executado / limites
make test completo não reexecutado nesta rodada (510+377 seguem evidência do CI remoto verde sobre o candidato e do relato local; na R4 o full não terminou em 900s neste ambiente).
Interface visual/clipboard não executados (sem browser nesta sessão).
F38 permanece IN_PROGRESS até a correção acima e a reauditoria do HEAD de promoção.
