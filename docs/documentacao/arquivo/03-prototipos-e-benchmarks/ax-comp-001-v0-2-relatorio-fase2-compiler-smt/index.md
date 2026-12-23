---
title: AX-COMP-001: Relatório de Conclusão da Fase 2 — Core Compiler (`axiomc`) & Verificador Formal SMT
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-COMP-001_v0.2_Relatorio_Fase2_Compiler_SMT.md
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-comp-001-v0-2-relatorio-fase2-compiler-smt/index.html
---

# AX-COMP-001: Relatório de Conclusão da Fase 2 — Core Compiler (`axiomc`) & Verificador Formal SMT

Metadados de Auditoria * ID do Artefato: AX-COMP-001 * Versão: v0.2 (Entrega Oficial da Fase 2) * Data de Emissão: 10/12/2026 * Status: VALIDATED (7/7 Testes Automatizados Aprovados em 0,165s) * Artefatos Predecessores: `AX-GOV-001`, `AX-PLAN-001`, `AX-SPEC-004` (`Language Freeze v0.1`) * Pacote de Código-Fonte: `AX-COMP-001_v0.2_axiomc_Core_Compiler_SMT.zip`

## 1. Arquitetura Modular Entregue (`axiomc/`)

Saímos do script protótipo monolítico (`AX-PROTO-001`) para o compilador modular real alinhado à especificação congelada `AX-SPEC-004`:

| Módulo | Responsabilidade Técnica |
| --- | --- |
| `axiomc/ast_nodes.py` | Definições tipadas da AST (`ProgramAST`, `TypeDecl`, `CapDecl`, `NodeDecl`, `InferDecl`, `HoleDecl`, `FillDecl`, `SpecBlock`, `Instruction`, `SourceSpan`). |
| `axiomc/lexer_parser.py` | Lexer + Parser Recursivo Descendente `LL(1)` estrito (zero backtracking, lookahead de 1 token), validando cabeçalhos `!AXIOM v0.1`, perfis e os 24 opcodes congelados com reporte exato `[L:C]`. |
| `axiomc/ir.py` | Codec Isomórfico Tri-Layer (`L0 <-> L1 <-> L2`): serialização sem perdas `L1`, formato binário `L0` com cabeçalho mágico `AX0\x01` + verificação de integridade SHA-256, Hash Merkle de equivalência alfa (De Bruijn) e emissão de single-tokens `L2` (`0xE001`–`0xE03F`). |
| `axiomc/smt_verifier.py` | Verificador Formal SMT (`QF_LIA`) com arquitetura dual: suporte automático a `z3-solver` (quando instalado) + engine exata embutida via HiGHS MILP (`scipy.optimize.milp`) provando propriedades sobre todo o domínio inteiro `[-10^9, 10^9]` com ramificação simbólica exata para `max/min`, prova total de `DIV` (`divisor != 0`) e exportador padrão `.smt2`. |
| `axiomc/static_analyzer.py` | Verificação estática de fronteiras: Taint Epistêmico (`<Origin:External|Model>` barrado em `CALL` sem `GATE`), Capacidades `@cap` (`ALLOW`/`DENY`), Orçamento `BUDGET` (contagem de `CALL`s e latência acumulada de `@infer`) e integridade `?hole`/`@fill`. |
| `axiomc/cli.py` | Interface CLI unificada (`axiomc check <file.ax>`, `axiomc transcode <file.ax> --to l0|l1|l2`). |
| `tests/test_phase2_suite.py` | Suíte automatizada de 7 cenários cobrindo sintaxe, isomorfismo L0/L1/L2, equivalência alfa, provas SMT, contraexemplos `!AXIOM-DELTA` e segurança estática. |

## 2. Evidências Empíricas de Validação (Execução Real da Suíte)

Todos os 7 testes da suíte `tests/test_phase2_suite.py` executaram com 100% de aprovação em 0,165 segundos:

- Parser `LL(1)` (`test_01`): Aceitou programa completo multi-declaração e rejeitou opcode ilegal (`GOTO 99`) apontando linha/coluna exatas.

- Round-Trip Isomórfico (`test_02`): `L1 -> AST -> L0 Binary -> AST -> L1` validado bit-a-bit com 0% de perda + emissão binária `L2`.

- Equivalência Alfa Merkle L0 (`test_03`): Dois agentes renomeando cápsula, parâmetros (`amount` -&gt; `valor_brl`, `discount` -&gt; `cupom`) e registradores (`%3` -&gt; `%9`) produziram exatamente o mesmo hash `#h_aaccb28abe6e`.

- Prova Formal `UNSAT` sobre $\mathbb{Z}$ (`test_04`): O nó `#settle_tx` teve suas 2 obrigações `POST` (`v >= 0` e `v <= 20000`) formalmente provadas em 94,91 ms via `HiGHS-QF_LIA-Exact`.

- Contraexemplo Matemático `WITNESS` + `REPAIR_HOLE` (`test_05`): Ao remover o piso `max(0, ...)`, o solver encontrou o contraexemplo mínimo exato em 19,58 ms: ```
!AXIOM-DELTA v0.1
STATUS:   REJECTED
TARGET:   @node #settle_tx (#h_5abcca945905)
STAGE:    SMT_SPEC_CHECK (HiGHS-QF_LIA-Exact)
VIOLATED: POST[0] -> (v >= 0)
WITNESS:  {'amount': 1, 'fee': 2, 'discount': 0}
ACTUAL:   v = -1
REPAIR_HOLE:
  ?hole #patch_settle_tx_post0
    IN:   [amount: Int64, fee: Int64, discount: Int64]
    OUT:  Int64
    MUST: v >= 0
```

- Segurança Total de Divisão `DIV` (`test_06`): Divisão não protegida foi bloqueada com contraexemplo `count = 0`; ao inserir `GUARD (count > 0) ELSE RET 0`, o nó foi formalmente provado (`PROVED ✓`).

- Análise Estática de Fronteira (`test_07`): Bloqueou operação proibida em `DENY` (`NetworkExternal`), bloqueou vazamento epistêmico (`INFER -> CALL` sem `GATE`) e bloqueou estouro de orçamento (`Latency<=10ms` com `@infer` de `25ms`).

## 3. Critério de Aceite da Fase 2 (Definition of Done)

- Parser recursivo descendente `LL(1)` puro sem regex hacks.

- Codec isomórfico Tri-Layer (`L0 <-> L1 <-> L2`) testado sem perdas.

- Motor SMT formal real (HiGHS `QF_LIA` embutido + hook nativo `z3-solver` + exportador `.smt2`).

- Análise estática de `@cap`, `BUDGET` e fluxo epistêmico `GATE`.

- Próximo Passo (Fase 3): Backend C11/SIMD Zero-GC (`axiom_rt.h`), Cache Global de Compilação Merkle `O(1)` (`< 5ms`) e Conector `@infer` plugável (`Ollama`/`llama.cpp` + Mock Determinístico).
