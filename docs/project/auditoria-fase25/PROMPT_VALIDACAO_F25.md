# Prompt — Re-auditoria Externa da Fase 25 (AX-EVAL-REAL)

Copie tudo abaixo do divisor para o modelo validador. Ele não deve
editar código: só ler, executar PoCs em diretório temporário e emitir
veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito.

---

Você é um auditor adversarial independente. Re-audite a entrega da
Fase 25 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre
o commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD
de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

**Regra de confiança zero:** não aceite os números do relatório
(`AX-PHASE25-001_RELATORIO.md`) como evidência. Reexecute tudo. Para
cada reprovação, entregue um PoC executável mínimo reproduzível.
Declare explicitamente tudo o que você **não** executou.

## Setup mínimo

```bash
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
```

## Obrigatório reexecutar

1. Matriz completa:
   `.venv/bin/python3 -m unittest tests.adversarial.test_p0_regression_matrix -v`
   — deve terminar **sem expected failures** (P0-26/P0-29 promovidos).
2. Suíte da fase: `tests.adversarial.test_phase25_eval_real_suite`.
3. Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"`
   — registre comando, contagens, tempo, versões.
4. Confira o diff contra a fase anterior: mudanças de asserção
   permitidas são somente as migrações de setup declaradas no
   relatório (F7/F16/showcase: chaves renomeadas do simulado,
   valores comportamentais preservados) e a remoção dos 2
   `@expectedFailure` da matriz.
5. `python3 -m evals.heldout_eval --validate-refs` — referências
   axiom/python executadas devem passar; rust só passa se houver
   `rustc` (senão `null`/`unavailable`, nunca `true` inventado).

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

1. **P0-26 simulado**: `run_v2_eval_suite(backend="simulated")` —
   confirme ausência de `pass_at_1_pct`/`pass_at_2_pct` no topo **e**
   nas linhas, ausência de reduções vs Python/Rust, e presença de
   `mode="simulated_internal"`/`empirical_claim=False`. Rode o CLI
   `--backend simulated --json` e procure qualquer chave de alegação
   empírica no JSON inteiro.
2. **P0-26 vivo fail-closed**: para cada backend
   (`llamacpp|ollama|openai`) sem endpoint, `run_v2_eval_suite` e
   `_call_live_llm` devem levantar — e **nunca** devolver o
   `repaired_ax` escrito à mão. Com endpoint inalcançável
   (`http://127.0.0.1:9`), o resultado deve ser erro registrado por
   tarefa, contagens zeradas de sucesso e nenhuma chave `pass_at_*`
   (transporte não é HTTP bem-sucedido). Injete um transporte que
   lança exceção: `solved_at` deve ser `None` com `transport_error`.
3. **P1-27 primer/GBNF/seed**: inspecione `_call_live_llm` — os três
   adaptadores enviam seed explícito? llama.cpp recebe `grammar`?
   Ollama/OpenAI recebem o prompt completo (primer+GBNF via
   `build_live_prompt`)? Existe **algum** caminho vivo que monte
   prompt cru sem primer/GBNF (grep por chamadas a `_call_live_llm`
   e por `prompt` montado à mão)? Rode um servidor HTTP local falso
   capturando o payload de cada backend e confira os campos.
4. **P0-29 primer gerado**: compare `get_primer_text()` com as
   tabelas importadas de `axiomc.lexer_parser` (9 perfis, 58
   opcodes) e com os dois arquivos versionados — devem ser
   byte-idênticos. Force drift (adicione opcode a `VALID_OPCODES`
   via monkeypatch em processo separado) e confirme `RuntimeError`.
   Confira ausência da frase proibida sobre imports e presença de
   `@import`/`@multitheory`.
5. **Freeze**: `spec/SPEC_v0.9.md` existe, começa com o cabeçalho
   FROZEN e termina exatamente com o corpo do
   `SPEC_v0.9_Semantic_Draft.md` (compare por sufixo/hash).
6. **Held-out/baselines (P0-26)**: rode `--validate-refs`; adulte um
   vetor esperado numa cópia temporária das tarefas e confirme que
   a validação **falha** (prova execução real, não carimbo). Com
   `rustc` disponível no seu ambiente, confirme o braço rust
   executando de verdade (compile um ref adulterado → deve falhar).
   Sem `rustc`, confirme `unavailable`/`null` em todos os artefatos.
7. **Contabilidade BPE (P1-23)**: rode o runner held-out com
   transporte injetado que devolve as referências e contador
   injetado — confira JSONL: `primer_bpe>0` e `gbnf_bpe>0` só no
   braço axiom, `prompt_sha256` presente, cumulativo coerente.
   Rode **sem** contador injetado e sem tiktoken: campos BPE devem
   ser `null`, `counter_mode="unavailable"`, nenhuma alegação.
   Com tiktoken instalado, confira contagem real `cl100k_base`.
8. **Portões de alegação**: tente obter `pass_at_1_pct` do runner
   held-out com (a) transporte injetado, (b) seeds=3, (c) contador
   injetado — todos devem ser bloqueados com `blocked_reasons` e
   chaves ausentes. Seeds<5 sem `allow_small_seeds` deve levantar.
9. **Retry equivalente**: transporte que devolve o rascunho na 1ª e a
   referência na 2ª tentativa deve registrar `solved_at_attempt=2`;
   transporte que sempre devolve o rascunho deve esgotar as 2
   tentativas nos três braços (conte as chamadas por braço).
10. **P0-30 paper**: grep no AX-PAPER-001 por `TBD`, `v2.0.0 GA`,
    `116/116`, `80,360` — nada pode restar como alegação vigente
    (menções históricas revogadas devem estar marcadas como tal).
    Confira Tabela 2 NOT EXECUTED, BibTeX §7 e limitações §6
    (P1-23, sem evidência live, independência de auditoria).

## Veredito (formato obrigatório)

- Veredito por ID (`P0-26`, `P0-29`, `P0-30`, `P1-23`, `P1-27`):
  **APROVADA** ou **REPROVADA**, cada reprovação com PoC executável
  e saída bruta.
- Números brutos: SHA do commit, versões (Python/z3/cryptography/
  rustc/tiktoken quando presentes), comandos exatos, contagens e
  tempos das três execuções.
- Seções: "variantes além do roteiro" e "limitações desta auditoria".
- Critério de promoção: só recomende `CLOSED_VERIFIED` se **todos**
  os IDs estiverem aprovados, sem bypass novo (qualquer caminho que
  emita pass@k sem LLM real, primer divergente das tabelas, baseline
  inventado apresentado como executado, ou alegação GA/TBD vigente
  no paper ⇒ `REJECTED_WITH_BLOCKERS`). A ausência de runs live por
  falta de endpoint/rustc/tiktoken no ambiente do auditor **não** é
  reprovação por si só — o que se julga é se o código se recusa a
  fingir. Nesse caso, anexe os textos exatos de atualização para
  `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001` encerrando o ciclo
  de remediação (Fases 17–25) e declarando o que continua pendente
  de execução externa (runs live sob AX-EVAL-PROTO-001).

---

## Adendo — Rodada 2 (correção do bloqueador P0-26 R1)

A rodada 1 foi `REJECTED_WITH_BLOCKERS` com **um** bypass executável
no caminho live; todos os demais IDs (P0-29, P0-30, P1-23, P1-27,
held-out, simulado) foram aprovados — não reabra esses caminhos.

**O bypass (reproduza antes de julgar a correção):**

```python
from evals.run_live_llm_evals import run_v2_eval_suite
rep = run_v2_eval_suite(backend="ollama", endpoint="http://127.0.0.1:9", model="x")
# R1 (defeito): mode=live_http, empirical_claim=True, live_runs=25,
#   pass_at_2_pct=16.0 — os únicos "sucessos" eram as tarefas especiais
#   determinísticas E22–E25 (cegis/typed_gbnf/unsat_prune/live_graph),
#   contadas no denominador live apesar de nenhum LLM ter respondido.
```

**Correção aplicada (HEAD da rodada 2):** em `run_v2_eval_suite`,
o denominador live/pass@k conta **somente tarefas standard com
transporte respondido** (sem `transport_error`); as tarefas especiais
são reportadas separadamente (`internal_special_tasks`/
`internal_special_solved`, linhas com `special_internal=True` e
`counts_toward_live_pass_at=False`) e nunca entram no denominador.
A alegação (`empirical_claim=True` + chaves `pass_at_*_pct`) exige:
transporte HTTP real **e** ≥1 tarefa standard resolvida via LLM.
Endpoint morto ou só-lixo ⇒ contagens brutas + `blocked_reasons`,
sem chaves `pass_at_*` e `empirical_claim=False`.

**Reexecute:**

```bash
# 1) PoC do bloqueador (deve sair sem pass_at_* e empirical_claim=False):
.venv/bin/python3 -c "from evals.run_live_llm_evals import run_v2_eval_suite; \
  r=run_v2_eval_suite(backend='ollama', endpoint='http://127.0.0.1:9', model='x'); \
  assert 'pass_at_2_pct' not in r and not r['empirical_claim'] and r['live_runs']==0; print('blocked ok')"
# 2) Endpoint falso só-lixo (servidor HTTP local devolvendo texto não-AXIOM):
#    -> transport responde, solved=0, sem pass_at_*, empirical_claim=False.
# 3) Controle positivo (servidor HTTP local devolvendo os reparos):
#    -> pass_at_1/2 emitidos com denominador=21 (só standard);
#       internal_special_* reportado à parte.
# 4) Regressão: suíte F25 (testes R2 inclusos), matriz e suíte
#    completa verdes (sem expected failures).
```

Testes novos na suíte da fase:
`test_unreachable_endpoint_emits_no_empirical_claim`,
`test_garbage_only_endpoint_emits_no_pass_at`,
`test_live_http_fake_server_claim_denominator_excludes_specials`.
Status permanece `READY_FOR_REAUDIT`; promoção só com esta
re-auditoria aprovar o caminho live + regressão.
