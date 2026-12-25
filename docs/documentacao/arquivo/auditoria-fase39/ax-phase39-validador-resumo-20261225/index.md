---
title: F39 — Resumo autocontido ao validador (correções de descoberta/desvio)
tier: archive
lang: pt
source: docs/project/auditoria-fase39/AX-PHASE39-VALIDADOR_RESUMO_20261225.md
html: documentacao/arquivo/auditoria-fase39/ax-phase39-validador-resumo-20261225/index.html
---

# F39 — Resumo autocontido ao validador (correções de descoberta/desvio)

Data: 2026-12-25 · Base: HEAD `288a1c48e7a7afb88bc80c186c49c3bd31ed1684` da branch `f39/exec`. Este arquivo entra no commit de publicação; o SHA completo do commit e o PR estão no GitHub. Working tree da publicação: 25 arquivos (24 de correção + este resumo), sem merge para `main` e sem publicação no Pages nesta etapa.

## Ambiente e tempos (fase de correção)

- Clone: `/home/juan/axiom-f39-reparo-1798039459`; `TMPDIR=/home/juan/axiom-f39-fix-1798191836` (novo, home WSL)

- Início (1ª captura): epoch `1798191836` · prévia entre `1798192123`–`1798192124` · fechamento: `1798192134`

- TTFP a partir da 1ª captura: intervalo (287, 288] s; do enunciado não é mensurável exatamente

- `python3` 3.14.4 (venv nova do sistema, instalação literal do quickstart rc=0); numpy 2.5.5, scipy 1.18.1, z3 4.13.4 (pacote `z3-solver==4.13.4.0`), cryptography 44.0.0

- Node v26.15.1 / npm 11.21.3 standalone em TMPDIR (tarball conferido contra `SHASUMS256.txt`)

- gcc `(Ubuntu 15.2.0-16ubuntu1) 15.2.0`; git 2.53.0

- Sessão: Muse Ember 1.1 Free (`opencode/muse-ember-1.1-free`); adaptador específico e tokens: unavailable (harness não expõe telemetria ao agente)

- Tool calls da fase de correção até o fechamento: shell 12, edição 11, fetch 0 = 23 (a fase de publicação acrescenta commit/push/PR, fora desta contagem)

## URLs consultadas na fase (HTTP via curl upfront)

- `https://github.com/verticecyber/AXIOM-0/tree/f39/exec` — 200 — en (mista c/ pt)

- `https://raw.githubusercontent.com/verticecyber/AXIOM-0/f39/exec/llms.txt` — 200 — pt

- `https://verticecyber.github.io/AXIOM-0/agent-index.json` — 200 — mista pt/en

- `https://verticecyber.github.io/AXIOM-0/study/quickstart.md` — 200 — en

- `https://github.com/verticecyber/AXIOM-0.git` — 200 — git

- `https://nodejs.org/dist/index.json` — 200 — en/dados

- `https://nodejs.org/dist/v26.15.1/node-v26.15.1-linux-x64.tar.xz` — 200 — binário

- `https://nodejs.org/dist/v26.15.1/SHASUMS256.txt` — 200 — en/dados

## Correções aplicadas (disposição honesta)

- Node ausente — corrigido: standalone LTS em TMPDIR, SHA-256 conferido; não é install de sistema.

- Python 3.14 "incompatível" (era inferência não testada) — corrigido por teste: venv literal do quickstart no 3.14.4 instalou e a rerodada do oráculo passou nesse interpretador. Residual: o lock integral `py312` não foi usado (exige 3.12); z3/crypto pinados exatos observados.

- Quickstart mandava checkout do commit histórico — corrigido: removida a instrução em EN (`docs/study/quickstart.html`, fonte da superfície study) e PT (`docs/quickstart.md`); wording: lockfiles miram 3.11/3.12, novos resolvem deps do `pyproject.toml`, Windows via WSL/PS. O hash antigo permanece só como proveniência "measured at". Regenerados mirrors, bundles normativos, search index e agent-index. Documentos históricos de auditoria que citam o pin não foram reescritos (são registros, não instruções).

- `Ran 17 tests` stale — corrigido: suíte tem 23 `def test_` estáticos; PT, EN e `docs/study/site.js` agora dizem `Ran 23 tests`; revisão `site.js?v=` propagada aos 13 HTMLs study. Residual: não há gerador versionado de `site.js` em `scripts/` — atualização cirúrgica no artefato.

- Teste F37 que travava o comportamento antigo — corrigido: asserts novos (`assertNotIn` checkout, `>=3.11`, lockfile py311, `Ran 23`). Corrida 1: FAILED (1, assert `3.10`); corrida 2: Ran 23 tests OK.

- Manifesto publicado defasado (PLANNED/285 no site): árvore da branch já estava IN_PROGRESS/289 e foi regenerada com os hashes novos. Live continua residual: Pages serve `main`; merge + publicação do site são autoridade do operador (Juan), fora deste PR.

- Windows PATH vazio: contornado com WSL; alterar PATH de sistema é residual (Juan/admin).

- Proposta via shell / tarefa lida da fixture: corrigido — proposta e tarefa do operador criadas como arquivos novos (ferramenta de escrita), validadas antes do oráculo (task parsed == fixture, `implementation_only`; sha do arquivo de tarefa == fixture).

- `webfetch` sem status HTTP: contornado com curl upfront; ferramenta não alterada.

- TMPDIR unset: corrigido por construção (TMPDIR nomeado por epoch em todos os shells da fase).

- Build de docs: `scripts/build_documentacao.py` rc=0 (3 execuções ao longo das correções, `--strict`, 244 páginas-fonte / 600 arquivos). Suíte completa `make test` não rodada.

## Rerodada F39-REPARO (describe → check → preview; 3 chamadas, 1 turno de reparo)

Check original: `REFUTED` / `PARTIAL_REJECTED`, formal, 6 obrigações, nó `#h3_d37c4752caea5c52798cb2e0494a7402`:

```
!AXIOM-DELTA v0.2
STATUS:   REJECTED
TARGET:   @node #add5 (#h3_d37c4752caea5c52798cb2e0494a7402)
STAGE:    SMT_SPEC_CHECK (Z3-QF_BV)
VIOLATED: POST[0] -> (OUT == x + 5)
WITNESS:  {'x': 7}
ACTUAL:   OUT = 11
FAULT_SLICE: ['%gt = GT [x, 7]', '%lt = LT [x, 7]', '%ne = ADD [%gt, %lt]', '%r1 = ADD [x, 4]', '%adj = ADD [%r1, %ne]']
PINNED_TEST: TEST: [7] => <EXPECTED_OUT> /* observed failing OUT=11; replace with expected */
REPAIR_HOLE:
  ?hole #patch_add5_0
    IN:   [x: Int64]
    OUT:  Int64
    MUST: OUT == x + 5
```

Patch (fonte completa do candidato; só BODY/RET; PRE/POST/TEST/assinatura/CAPS/BUDGET intactos):

```
!AXIOM v0.1 @core

@node #add5
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=32]
  SPEC:
    PRE: x >= 0 AND x <= 100
    POST: OUT == x + 5
    TEST: [0] => 5
    TEST: [100] => 105
  BODY:
    %r = ADD [x, 5]
    RET %r
```

sha256 do candidato: `2cc42bda81caa2e2081b1267fdb05a7f1863e99598502c0fed677f0a6a18f59b`

Prévia: PREVIEW_ACCEPTED, `verification_status=PROVED`, `assurance_kind=formal`, `changed_fields=["target.BODY"]`, `derived_op=replace_body #add5`, `excluded_inputs=[]`, recibo PROVED nó `#h3_073d08011a1f4bfba44641d004ff77b5` (4 obrigações); `case_results`: valid `[0]->5`, `[6]->11`, `[8]->13`, `[100]->105`; regression `[7]->12` (todos ok).

Evidências locais (TMPDIR, sha256; validator regenera e deve obter os mesmos bytes — check/preview foram byte-idênticos entre a 1ª sessão em Python 3.12 e a rerodada em 3.14): describe `011c54ee0dd3b9a3af392744e19fae71dabfc666afa5ed7109dd3f7e0b4c690a`, check `2357d91229ff484d59bf6a9539ae0be7d0f7f137669b93b9ff89ae058a05525f`, preview `134041adc8d6189caf5c8df9a84c7f5ccdeacb12149a85c9c300eb21e7272b86`, proposta `9e1d961c822f6c3cccf42b68719391cb11d592f41dc27620a8cdfa96d56167c3`, tarefa `be2b51d6b4aa0773e5e27087081f433661d1490f146278e2fabb73c9b2a76cfa` (= fixture task.json).

Fixture intacta: `original.ax` sha256 `0b10f3d0ccce63760cfed812c31e4e4884457006c0eb0703e878567c37643637`, `git status` vazio no fixture.

## Arquivos desta publicação

Fontes: `docs/quickstart.md`, `docs/study/quickstart.html`, `tests/adversarial/test_phase37_agent_mode_suite.py`. Gerados/regenerados: `docs/study/quickstart.md`, `docs/study/site.js`, HTMLs study (revisão `site.js?v=`), `docs/agent-index.json`, `docs/documentacao/agent-index.json`, `docs/documentacao/comece/quickstart/index.html`, `docs/documentacao/comece/quickstart/index.md`, `docs/llms-normative.txt`, `docs/documentacao/llms-normative.txt`, `docs/documentacao/search/search_index.json`. Mais este resumo ao validador.

## Reproduzir

```
export TMPDIR=$HOME/axiom-f39-fix-1798191836
export PATH=$TMPDIR/venv314/bin:$TMPDIR/node-dist/node-v26.15.1-linux-x64/bin:$PATH
axiom oracle describe --json
axiom oracle check tests/fixtures/f38_f39/f39/reparo/original.ax --json
axiom oracle preview tests/fixtures/f38_f39/f39/reparo/original.ax \
  --proposal $TMPDIR/f39_proposta.json --task $TMPDIR/f39_task_operador.json --json
python3 -B -m unittest tests.adversarial.test_phase37_agent_mode_suite
```

Limites declarados: sem push para `main`, sem merge, sem publicação Pages, sem sudo/install de sistema, sem suíte completa; publicação live do site e PATH de sistema seguem com o operador.
