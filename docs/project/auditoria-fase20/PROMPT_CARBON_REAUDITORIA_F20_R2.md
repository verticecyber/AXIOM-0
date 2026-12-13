Você é o re-auditor externo adversarial da Fase 20 (AX-TAINT-CAP) do AXIOM-0, rodada 2. Na rodada 1 você REPROVOU (REJECTED_WITH_BLOCKERS) com 19 ataques passando e 1 regressão. O executor (Muse) aceitou o veredito sem contestação e executou a rodada corretiva. Seu trabalho agora é tentar quebrar de novo — inclusive e principalmente as correções.

ARTEFATOS (pasta 03_Prototipos_e_Benchmarks do Drive):
- AX-PHASE20-002A_v0.9.0-alpha_AX-TAINT-CAP.zip — SHA-256 5f271c711ba9755faf4392efa8428512303c338c29605597099d38d0af8f7697
- AX-PHASE20-002B_v0.9.0-alpha_AX-TAINT-CAP.patch — SHA-256 74bd96e4c022cc7165abb7f37849691d06abec141a185459a7f8d569e32bd9de (patch desde phase19 270b2a3 até ce1ca9b; commit corretivo sobre 5b01688, sem reescrita; tag v0.9.0-alpha.phase20-r2)
- AX-PHASE20-002 | Relatorio Tecnico Fase 20 Rodada 2 — READY_FOR_REAUDIT

ALEGAÇÕES DO EXECUTOR (trate como falsas até executar):
1. P0-08: anti-tautologia por cláusula sob PRE; cláusula sem restrição a val/Conf rejeitada; desclassificação External exige intervalo; aliasing u→val corrigido.
2. P0-08b: conf_floor propaga por instruções derivadas (min dos operandos).
3. P0-09/P1-15: resumo interprocedural inclui PC-taint.
4. P0-10/11: GBNF alinhado (alias/campo, PERSIST_LOAD, RECV, helper tainted).
5. P0-11: anotação sem '>' = SyntaxErrorAxiom.
6. P0-12: policy obrigatória no caminho padrão; ALLOW∩DENY rejeita; Ed25519 só contra trusted_pubkeys do operador; unsigned/stripped rejeitada sem flag explícita auditada; cryptography==44.0.0 pinado por hash.
7. P1-11: handler identidade removido (1007 default); regressão phase4 test_05 corrigida por migração explícita.
8. P1-12: mock infer opt-in marcado; sem backend conf=0.
9. P1-15: SLICE/BYTES_VIEW/UPDATE_LINEAR com PC-taint em todos os operandos.
10. ADR-002.2: Escalated escalar e Union direto a cap sem MATCH rejeitados.
Números alegados: 192 testes OK, expected failures=20, 4 erros de ambiente eliminados, nenhuma asserção afrouxada.

TAREFAS OBRIGATÓRIAS:
- Confira hashes e linhagem (270b2a3 → 5b01688 → ce1ca9b).
- Reexecute TODOS os seus 19 ataques da rodada 1 + regressão phase4, sem adaptar os PoCs para passar.
- Escreva ataques NOVOS contra as correções: tautologias por cláusula com disfarces novos (intervalos degenerados, Conf combinada com val, PRE que mascara), conf_floor via outras ops (MUL por 1, SUB 0, SELECT, CALL helper, MAP), fluxo implícito via MATCH/LOOP/SPAWN/?hole, GBNF vs analisador divergências novas, policy: trusted_pubkeys vazio/malformado, flag allow_unsigned vazando para outros caminhos (MCP/emit/run), ALLOW∩DENY via policy vs @cap, handler: todos os entrypoints (cache, run, ELF, emit-c/wasm, MCP), mock vazando por outro caminho, SLICE/BYTES_VIEW variantes, Union via helper/SPAWN/MAP sem MATCH.
- Verifique que fixtures migrados não viraram bypass (operator_fixture/policy de exemplos não podem ser importáveis como autoridade por código de usuário).
- Rode suíte completa e matriz; compare números brutos.
- Veredito por ID com PoC executável para cada reprovação. Se aprovar tudo: promova F20 a CLOSED_VERIFIED, atualize AX-GOV-001 (v5.9) e AX-PLAN-001, libere a Fase 21. Se reprovar: registre sem promover, F21 segue bloqueada.
- Declare limites do que não executou. O que não foi executado não conta como verificado.
