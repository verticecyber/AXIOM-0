---
title: Relatório — Auditoria adversarial pós-ciclo (HEAD 81b0af4) e correções
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo/AX-POSTCYCLE-001_RELATORIO.md
html: documentacao/arquivo/auditoria-pos-ciclo/ax-postcycle-001-relatorio/index.html
---

# Relatório — Auditoria adversarial pós-ciclo (HEAD 81b0af4) e correções

Auditoria completa de 2026-12-14 (AUDITORIA_COMPLETA_LUNA_81b0af4.md, arquivada em docs/project/auditoria-fase25/) reprovou alegações de prova universal com 3 P0, 2 P1 e 2 P2. Cada achado foi reproduzido antes da correção (mesmos números do auditor) e corrigido abaixo. Nenhum código de produção foi alterado pelo auditor.

## Confirmação → correção por achado

| ID | Reprodução (pré-correção) | Correção | Evidência pós-correção |
| AX-A-001 (P0) | @core PROVED sem POST: vazio/PRE/INV/TEST = PROVED (1/1/2/1 obrigações); registry publicou PRE-only | verify_node_smt: caminho SMT_PROVED (todas as teorias) exige POST: real ou regras de tipo do OUT; sem ambos ⇒ REJECTED MISSING_POST_SMT_PROVED. FUZZ/RUNTIME mantêm seus rótulos não-PROVED | Variantes ⇒ REJECTED; PRE+POST verdadeiro ⇒ PROVED; publish PRE-only levanta RegistryVerificationError |
| AX-A-002 (P0) | Guards contraditórios (x>=0 ∧ x0 AND x5 AND x
- Matriz P0-17 (GATE+POST nos dois corpos), P0-18 (+POST sob PRE limitado), P0-23 (+POST: OUT >= 1): setups ganham POST prováveis; as asserções congeladas não mudam.

- SIMPLE_SRC (F24) +POST: OUT >= 1; teste de papéis segue válido (enfraquecimento para OUT >= 0 continua CONTRACT_CHANGE).

- ARENA_TRAP_PROGRAM (Fase 3): POST: OUT == OUT com comentário (o executor SMT não modela FOLD; o teste exercita trap de arena).

- Fixtures E03/E06/E07 (evals/tasks.py, só repaired_ax): E03 ganha GATE pós-CALL + POST: OUT ∈ [0,100]; E06/E07 ganham POST aritmético provável. Sloppy/captura intactos.

- AUDITORIA_COMPLETA_LUNA.md (solta na raiz, quebrava o teste de inglês da Fase 5) movida para o arquivo da fase 25.

## Números brutos (execução desta rodada)

```
Suíte nova test_postcycle_audit_regression_suite:  Ran 16 tests OK (skipped=1: Node ausente)
Suíte completa (discover -s tests):                Ran 313 tests OK (skipped=1)
                                                   em 293s (ambiente registrado acima)
C11 varredura de prefixos 0..170:                  aceitos só 169 e 170
```

## Limitações declaradas

- Execução JS do detector do playground não rodou aqui (sem Node; lógica conferida por transliteração e casos); validação no Chrome fica para o operador.

- Publicação do site ao vivo depende de merge na main (Pages serve /docs); nenhuma publicação externa foi feita por este commit além do push do repositório.

- Timeout puro de 60s do cliente live não foi aguardado (21×60s); todos os caminhos de exceção de transporte caem no mesmo transport_error provado por 500/JSON inválido/recusado (auditoria original) — sem mudança nesta rodada.

- A cópia empacotada axiomc/data/axiom_rt.h não foi auditada quanto a drift (fora dos achados); só axiom_native.c foi sincronizada.

## Adendo — veredito peer pós-ciclo (2026-12-14)

Re-auditoria peer sobre 8382273 aprovou os 7 achados (AX-A-001, AX-A-002, AX-D-001, AX-C-001, AX-H-001 com site ao vivo conferido, AX-H-002/AX-H-003 com ressalva) e encontrou um P2 novo só no harness do teste: com Node presente, test_playground_detector_generic_and_executable falhava com ReferenceError: location is not defined (site.js:4) porque o stub do harness não definia location; a lógica do detector foi provada correta pelo auditor com Node próprio. Correção: stub mínimo (global.location) no harness — sem mudança de produção além da lede do índice do site. Com isso a suíte deve ser verde também em ambiente com Node (reexecução do peer confirma); a alegação anterior "313 OK" valia apenas em ambiente sem Node (1 skip).
