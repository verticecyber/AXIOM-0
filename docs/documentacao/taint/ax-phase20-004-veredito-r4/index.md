---
title: Veredito de Re-Auditoria Adversarial — Fase 20 (AX-TAINT-CAP) Rodada 4
tier: normative
lang: pt
source: docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md
html: documentacao/taint/ax-phase20-004-veredito-r4/index.html
---

# Veredito de Re-Auditoria Adversarial — Fase 20 (AX-TAINT-CAP) Rodada 4

Arquivado em 2026-12-13 a partir do veredito externo colado por JUAN (auditoria executada no clone público, na máquina dele). Este é o veredito que fecha a Fase 20: o executor não fecha a própria fase; o fechamento `CLOSED_VERIFIED` decorre desta re-auditoria externa sobre o commit `c89b6b7`. Relatório do executor: `AX-PHASE20-004_RELATORIO.md`. Prompt executado: `PROMPT_REAUDITORIA_F20_R4.md`.

VEREDITO: APROVADA (elegível a CLOSED_VERIFIED; Fase 21 liberada, com ressalva operacional única de latência &lt; 5.0ms em WSL /mnt/c no test_phase3_suite.test_03).

Base auditada: commit c89b6b7 (HEAD -&gt; main, origin/main) | z3 = 4.13.4 | cryptography = 44.0.0.

## 1. Reexecução dos 3 Bypasses da Rodada 3 (Todos Fechados)

- R3-01 (GATE Record com &lt;/&gt;): REJEITADO (VIOLATED: GATE predicate 'amount &gt; -9999999999999999 AND amount &lt; 9999999999999999' declassifies an interval wider than policy max_declassify_width 1000000).

- R3-02 (GATE Record com limites simbólicos a..b): REJEITADO (VIOLATED: GATE predicate 'amount &gt;= a AND amount &lt;= b' declassifies an interval wider than policy max_declassify_width 1000000).

- R3-03 (MAP/PAR_MAP/FILTER/FOLD com callee Origin:Model, Conf&gt;=0.99 + slice External, GATE sem Conf): REJEITADO nos 4 opcodes (VIOLATED: GATE on Origin:Model data requires a Conf&gt;= atom).

## 2. Variantes e Ataques Além do Roteiro (0 Bypasses Encontrados)

Record:

- Limites invertidos (0 &lt;= amount AND 10000000 &gt;= amount): REJEITADO (max_declassify_width 1000000).

- Um campo limitado + outro numérico tainted sem bound (b): REJEITADO (does not bound tainted field 'b').

- Campo Str projetado para CALL após GATE numérico: REJEITADO (Unverified data '%1' (Origin:External(field:vendor)) flows directly into effectful CALL).

- Campo Origin:Model atrás de campo External sem Conf: REJEITADO (requires a Conf&gt;= atom).

- Intervalo simbólico parcial (amount &gt;= a AND amount &lt;= 100): REJEITADO (wider than policy max_declassify_width 1000000).

- Intervalo simbólico provado sob PRE: a &gt;= 0 AND b &lt;= 100: ACEITO (0 errs).

- Fronteira do default novo: 1_000_000 ACEITO (0 errs); 1_000_001 REJEITADO; 1_000_001 com policy explícita max_declassify_width: 2_000_000_000 ACEITO.

- Record com campo alias @type #ExtInt + GATE largo: REJEITADO.

Ordem superior:

- Cadeia MAP -&gt; FILTER -&gt; FOLD com Conf &gt;= 0.80 &lt; 0.99: REJEITADO (below the required confidence floor 0.99).

- Union via FOLD usado em ADD sem MATCH: REJEITADO (ABSTENTION_CHECK).

Scoped GBNF (MCP & CLI):

- axiom_scoped_gbnf sem policy em programa @cap: REJEITADO (POLICY_REQUIRED).

- axiom_scoped_gbnf com policy do servidor: ACEITO (has_gbnf=True).

- axiom_scoped_gbnf com policy do caller: REJEITADO (AUTHORITY_FROM_CALLER).

- CLI grammar --scoped sem --policy em programa @cap: REJEITADO (rc=2).

## 3. Julgamento de Governança (max_declassify_width = 1_000_000)

Aprovado: reduzir o default de 1e9 para 1_000_000 corrige a permissividade excessiva da rodada 3 mantendo compatibilidade com policies existentes sem o campo e permitindo alargamento explícito apenas via policy do operador.

## 4. Números Brutos da Suíte Completa

Comando: .venv/bin/python3 -B -m unittest discover -s tests -p "test_*.py" -v

Resultado: Ran 227 tests in 311.086s — FAILED (failures=1, expected failures=19), errors=0, skipped=0 (cryptography==44.0.0 e z3-solver==4.13.4.0 ativos).

Única falha observada: test_phase3_suite.TestAxiomPhase3.test_03_merkle_cache_o1_hit_and_cross_model_alpha_equivalence (AssertionError: 5.7844 not less than 5.0 na suíte completa; 5.7928 not less than 5.0 isolado), decorrente do teto de 5.0 ms sobre I/O de disco no sistema de arquivos /mnt/c (9p) do WSL — não é falha funcional ou de segurança da Fase 20.

## 5. Limitações Declaradas (Não Executado)

- Linhagem e hashes dos .zip/.patch do Drive e tags locais não verificáveis a partir do clone público (histórico comprimido).

- Workflows de CI em .github/workflows/ci.yml não ativados neste clone (conteúdo canônico em docs/project/ci-workflows/*.yml.txt).

- Ataque em runtime ao segredo .cache_secret (0600) / leitura por processo de mesmo UID não executado empiricamente.
