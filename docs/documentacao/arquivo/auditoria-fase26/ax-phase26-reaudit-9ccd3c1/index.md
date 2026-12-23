---
title: Parecer adversarial — Fase 26, rodada corretiva 7
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_9CCD3C1.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-9ccd3c1/index.html
---

# Parecer adversarial — Fase 26, rodada corretiva 7

Veredito: REPROVADO. A Fase 26 continua em `READY_FOR_REAUDIT`; este parecer não autoriza `CLOSED_VERIFIED`.

Checkout examinado: `/home/juan/work/AXIOM-0`, branch `main`, HEAD `9ccd3c19d36ae10947e36e541ccea961f3c2ba37` (`9ccd3c1`). O checkout estava limpo e sincronizado com `origin/main`. Nenhum arquivo do projeto foi alterado e nenhum commit foi criado.

## Escopo e método

Reauditei as alegações da rodada 7 contra o código e os testes no HEAD acima. Reexecutei as suítes, examinei a implementação central e o gate de varredura, e rodei probes em arquivos temporários para testar emissão de status sem solver. O probe temporário foi removido ao fim da execução.

## Bloqueadores

### BF26-R7-01 — evidência SMT pode ser fabricada por qualquer chamador

Em `axiomc/tiers.py:91-127`, `SmtEvidence` é um dataclass construível diretamente; `attest_smt_proof` é uma função pública que apenas instancia esse dataclass. `_require_evidence` verifica somente tipo e `obligations > 0`; não verifica solver, resultado, engine válido nem origem da chamada. `derived_formal_status` aceita um `VerdictStatus` ou a string `"PROVED"` como base formal.

Reprodução, sem invocar solver:

| Chamada | Resultado observado |
| --- | --- |
| `formal_verdict(attest_smt_proof("fabricated", 1))` | `PROVED` |
| `formal_equiv_verdict(SmtEvidence("no-solver", 9))` | `EQUIV_PROVED` |
| `derived_formal_status(APPLIED_PROVED, VerdictStatus.PROVED)` | `APPLIED_PROVED` |
| `derived_formal_status(APPLIED_PROVED, "PROVED")` | `APPLIED_PROVED` |

O teste `test_central_factory_gates_formal_births` confirma esse comportamento como sucesso: ele espera que `attest_smt_proof("z3", 1)` produza `PROVED`. Portanto, o teste não demonstra proveniência real de SMT.

Correção mínima: tornar a emissão de evidência inacessível às superfícies e vinculá-la ao resultado efetivamente produzido pelo verificador; não aceitar um enum ou string `PROVED` como substituto de evidência para estados derivados. Acrescentar contraprovas para construção direta, engine arbitrária, emissão pública e base string.

### BF26-R7-02 — o sweep deixa passar emissão direta de membro formal

O coletor `_collect_proved_sites`, em `tests/adversarial/test_phase26_tier_fidelity_suite.py:73-120` (com o teste de factory em 1324-1339), procura literais, construções nomeadas como banidas e expressões constantes. Ele não detecta o retorno direto de um membro do enum.

Contraprova em módulo temporário sob `axiomc/rogue.py`:

```
from axiomc.tiers import VerdictStatus

def rogue():
    return VerdictStatus.PROVED
```

A função executou e retornou `PROVED`; o coletor retornou `collector_sites []`. Assim, a garantia de que um membro formal só nasce nos factories centrais não é imposta pelo gate: qualquer módulo pode emitir o membro importado sem literal reservado.

Correção mínima: fazer o gate reconhecer posições de emissão de membros formais e reprovar novos callsites não autorizados, mantendo comparações legítimas permitidas. Travar a contraprova acima como teste.

### BF26-R7-03 — caminho de graph retorna `APPLIED_PROVED` sem base

Em `axiomc/graph_workspace.py:386-391`, `AxiomGraphWorkspace._applied_status(None)` retorna diretamente `VerdictStatus.APPLIED_PROVED`. A chamada direta foi executada e produziu esse valor sem resultado de verificação. Isso contorna `derived_formal_status` e a alegada exigência de base formal.

Limite da constatação: confirmei o comportamento do helper; não demonstrei que uma chamada pública normal de upsert chega a esse ramo. O helper, porém, é um caminho de emissão existente e a rodada declara que todos os nascimentos formais estão protegidos.

Correção mínima: ausência de resultado deve falhar ou produzir estado neutro; estados `APPLIED_PROVED` devem derivar exclusivamente de resultado formal verificado. Adicionar teste para `None` e teste do caminho que consome o helper.

### BF26-R7-04 — vocabulário de tiers duplicado no GBNF, contra a justificativa do relatório

O relatório R7 diz que o GBNF é gerado de `tiers.py` por `gbnf_gen` e, por isso, fica fora do scan. No código examinado, `gbnf_gen.py` não referencia `DeclaredTier` nem `axiomc.tiers`. Já `axiomc/data/axiom0_v0.1.gbnf` contém a regra estática:

```
tier ::= "SMT_PROVED" | "FUZZ_BOUNDED" | "FUZZ_100K" | "RUNTIME_CHECKED"
```

`get_gbnf_grammar_text()` em `axiomc/resources.py:67-71` carrega essa gramática estática de `spec/` ou do pacote `axiomc/data/`; a regra citada está em `axiomc/data/axiom0_v0.1.gbnf:13`. Os quatro valores coincidem hoje com `DeclaredTier`, mas não são derivados do centro e podem divergir. A afirmação de que a gramática é gerada por `gbnf_gen` não é sustentada pelo código. Não observei saída incorreta atual por esse motivo; observei vocabulário duplicado e uma justificativa de exclusão factualmente incorreta.

Correção mínima: gerar a produção `tier` a partir de `DeclaredTier` e testar igualdade entre a gramática publicada e o enum, ou declarar explicitamente essa superfície fora da centralização e retirar a alegação de fonte única.

## Verificações aprovadas

| Verificação executada | Resultado |
| --- | --- |
| Suíte F26: `.venv/bin/python -m unittest tests.adversarial.test_phase26_tier_fidelity_suite` | 33 testes, OK |
| Suíte completa: `.venv/bin/python -m unittest discover -s tests` | 346 testes, OK; 1 skip |
| F24 + F26 com `-W error::ResourceWarning` | 47 testes, OK; zero warnings |
| Skip isolado: `test_playground_detector_generic_and_executable` | skip confirmado: `node unavailable: detector validated statically` |
| C: cópias de `axiom_native.c` comparadas e compiladas com `gcc -std=c11 -Wall -Wextra -Werror -c` | cópias idênticas; compilação limpa |
| Gate de docs/igualdade byte a byte incluído na suíte F26 | passou |
| Estado do Git | `main...origin/main`, sem alterações |

O resultado verde das suítes não cobre as contraprovas acima: a própria suíte aceita evidência SMT fabricada, e o coletor não vê a emissão direta por enum.

## Limites desta rodada

- Ambiente observado: Python 3.14.4, gcc 15.2.0; Node e rustc ausentes.

- O teste do playground não executou JavaScript por falta de Node. Não trato esse skip como validação do comportamento JS.

- Não executei gcc 13.3; a validação do código C ocorreu somente com gcc 15.2.0.

- O teste de graph foi direto no helper. A alcançabilidade desse ramo por uma requisição pública normal permanece não demonstrada.

- Este parecer valida a rodada corretiva 7 no HEAD registrado; não é uma alegação de cobertura universal de todas as entradas possíveis do AXIOM-0.

## Decisão e destravamento mínimo

REPROVADO. Não fechar a Fase 26. Para destravar a reauditoria, corrigir a proveniência de `SmtEvidence`, fechar os caminhos de emissão direta (incluindo graph), e ajustar a centralização/justificativa do GBNF. Depois, repetir as contraprovas e executar novamente as suítes no HEAD corretivo.

A Fase 26 permanece `READY_FOR_REAUDIT`; `CLOSED_VERIFIED` continua vedado até nova reexecução independente.
