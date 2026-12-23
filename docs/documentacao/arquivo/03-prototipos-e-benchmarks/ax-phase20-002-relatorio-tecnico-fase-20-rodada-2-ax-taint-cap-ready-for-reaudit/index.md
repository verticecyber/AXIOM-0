---
title: AX-PHASE20-002 — Relatório Técnico Fase 20 (AX-TAINT-CAP), Rodada Corretiva 2
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-002_Relatorio_Tecnico_Fase_20_Rodada_2_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase20-002-relatorio-tecnico-fase-20-rodada-2-ax-taint-cap-ready-for-reaudit/index.html
---

# AX-PHASE20-002 — Relatório Técnico Fase 20 (AX-TAINT-CAP), Rodada Corretiva 2

Status: READY_FOR_REAUDIT (rodada 2). Não promovido. Fase 21 segue bloqueada até re-auditoria externa fechar esta rodada.

- Baseline: 270b2a3 (phase19) → 5b01688 (phase20, reprovada) → ce1ca9b (r2)

- Tag: v0.9.0-alpha.phase20-r2

- Patch AX-PHASE20-002B: desde phase19 (270b2a3) até ce1ca9b (2 commits), SHA-256 74bd96e4c022cc7165abb7f37849691d06abec141a185459a7f8d569e32bd9de

- Zip AX-PHASE20-002A (repo com .git/tags, sem venv/pycache, 735 entradas), SHA-256 5f271c711ba9755faf4392efa8428512303c338c29605597099d38d0af8f7697

- Método: cada PoC do veredito foi reproduzido com script executável antes da correção (todos os bypasses confirmados) e virou teste em tests/adversarial/test_phase20_round2_suite.py (12 testes).

## Resposta ID a ID

### P0-08 — GATE tautologias disfarçadas

Anti-tautologia agora é por cláusula sob PRE + bounds Int64 (Z3: SAT(PRE ∧ ¬cláusula) obrigatório). Cláusula que não menciona o valor nem Conf é rejeitada como disfarce (x == 0, 1 == 1). Desclassificação External escalar exige intervalo (lower+upper ou igualdade); val != c sozinho rejeita. Bug de aliasing corrigido: nome do valor normalizado para val antes do Z3, então GATE u REQUIRE (u&gt;=0 AND u&lt;=100) satisfaz required_bounds escritos sobre val. Evidência: testes r2 test_p0_08_disguised_tautologies_rejected, test_p0_08_gate_var_aliasing_against_policy_bounds.

### P0-08b — piso Conf propaga

conf_floor propaga por instruções derivadas (min dos operandos); GATE Conf&gt;=k exige k &gt;= piso herdado. INFER 0.99 → ADD [%0,0] → GATE 0.95 rejeita; 0.99 passa. Teste r2 dedicado.

### P0-09 / P1-15 — fluxo implícito interprocedural

Resumo interprocedural inclui PC-taint: se controle (GUARD/MATCH/LOOP) dependeu de dado tainted, o retorno do helper é tainted mesmo retornando constantes limpas. Vale para CALL/SPAWN/MAP/?hole via summaries existentes. PoC PERSIST_LOAD→GUARD→RET 1 agora rejeita no chamador.

### P0-10 / P0-11 — GBNF alinhado ao analisador

gbnf_gen usa origin_of_type (alias transitivo e campo de Record), PERSIST_LOAD nasce tainted, RECV herda taint do canal SEND, CALL a @node com fonte tainted/OUT com origem tainta o resultado. Validador rejeita CALL v.Pay sobre PERSIST_LOAD e sobre alias contaminado.

### P0-11 — anotação sem &gt;

Int64&lt;Origin:External é SyntaxErrorAxiom fail-closed no parser (anotação deve ser sufixo exato) e malformed_origin no analisador.

### P0-12 — policy obrigatória e assinatura confiável

- Policy obrigatória no caminho padrão (check_source/axiom check, MCP axiom_check, build_verified, axiom run c11/wasm, emit/build) sempre que há @cap ou GATE; sem policy = rejeição fail-closed.

- ALLOW ∩ DENY no mesmo @cap rejeita na declaração.

- _verify_signature nunca confia na chave embutida: exige trusted_pubkeys do operador (--trusted-keys arquivo fora do JSON); chave embutida fora da lista confiável = rejeição; assinada sem chaves confiáveis = rejeição.

- Policy sem assinatura (incl. signature stripping) rejeitada por padrão; só com allow_unsigned_policy/--allow-unsigned-policy explícito, registrado no audit log (policy_unsigned_allowed).

- cryptography==44.0.0 (+cffi/pycparser) pinado por hash no requirements.lock; instalação limpa --require-hashes verificada.

### P1-11 — handler fail-closed e regressão phase4

Handler identidade removido: sem cap_handler explícito, callback NULL → AX_ERR_CAP_DENIED 1007 em invoke_node/invoke_node_structured/axiom run. build_standalone_elf passa bridge explícito só com cap_bridge="identity"/--standalone-cap-bridge identity (operador); default NULL. Idem infer standalone: default abstém (conf 0, status 1008); mock só com --standalone-infer-mock. Regressão test_phase4 test_05 corrigida migrando o teste com policy + bridges explícitos e python do venv.

### P1-12 — mock infer opt-in

AxiomInferRuntime sem backend abstém (conf_bps=0, status 1008). Mock só com allow_mock=True/allow_mock_infer ou backend mock explícito, marcado is_mock no resultado/runtime.

### P1-15 — tamanhos/índices PC-taint

SLICE start e end, BYTES_VIEW offset/length, UPDATE_LINEAR index, além dos já existentes (persist slot, channel capacity, Fill size).

### ADR-002.2 — abstenção

RET Escalated(...) final com OUT escalar rejeita (evade POST); só válido com OUT Union contendo variante Uncertain/Escalated. Valor Union passado direto a CALL de cap sem MATCH rejeita (ABSTENTION_CHECK).

## Migrações de fixtures (sem afrouxar asserções)

Defaults fail-closed quebraram fixtures legados; migrados com autoridade explícita de operador, documentada em tests/operator_fixture.py e examples/operator_policy.py (policy unsigned explicitamente permitida, handler explícito, mock opt-in), examples/policy.axpolicy.json para CLI, flags explícitas nos testes CLI/ELF, python do venv (sys.executable) nos subprocessos phase3/4, e GATE do eval E18 completado para intervalo. Nenhuma asserção da matriz congelada ou das suítes foi afrouxada (diff de assert limitado a plumbing de policy/flags).

## Números brutos

Ambiente: venv do projeto, Python 3.12, z3 4.13.4, cryptography 44.0.0.

- Suíte completa: 192 testes OK, expected failures=20 (180 anteriores + 12 novos r2), 103,9s. Os 4 erros pré-existentes de ambiente foram eliminados (setuptools/wheel no venv; subprocessos com sys.executable).

- Matriz adversarial + F18 + F19 + F20 + r2 incluídas nos 192.

- Instalação limpa pip install --require-hashes -r requirements.lock em venv novo: OK (z3 + cryptography 44.0.0 importam).

## Limites / não verificado

- Trust store completo/revogação seguem F21; log runtime em tape segue F24 (aceitos pelo auditor com o bloqueio de trusted keys, agora implementado).

- GATE aceita só fragmento AND-comparações; fora dele, fail-closed.

- Resumo implícito é conservador: qualquer PC-taint no helper tainta o retorno (pode rejeitar programas seguros que só retornam Rejected).
