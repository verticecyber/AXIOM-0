---
title: AX-PHASE26-013 — Correção adversarial da rodada 12
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-013_RODADA12_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-013-rodada12-relatorio/index.html
---

# AX-PHASE26-013 — Correção adversarial da rodada 12

Base examinada: R11 publicada em c00490f Decisão de R11: reprovada pelo peer em BF26-R11-PEER-01 Estado desta entrega: correção documentada nesta publicação; Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED vedado até reauditoria independente; Fase 27 PLANNED.

## Reprodução independente do bloqueador

No checkout R11, executei as formas reportadas pelo peer:

- vars(tiers)['VerdictStatus'].PROVED: emite PROVED e o sweep retorna zero sítios. Bloqueador reproduzido.

- tiers.dict['VerdictStatus'].PROVED: emite PROVED, porém, no checkout examinado, o coletor retorna um marcador genérico UNFOLDED_CLOSED_STRING_EXPR:Subscript. A alegação específica de zero sítios não reproduziu literalmente; ainda faltava o marcador dedicado de acesso reflexivo. A rodada passa a exigir esse marcador em ambas as formas, sem ocultar a discrepância.

## Correções do sweep e adversarial executada

Foi acrescentado o marcador DYNAMIC_FORMAL_ACCESS em contexto de emissão para reflexão via vars/globals/locals, dicionários de módulo ou classe, sys.modules, getattr (incluindo alias), getattribute, importlib.import_module, operator.attrgetter e aliases dessas funções/imports. O import builtin import continua marcado pela regra de chamada proibida existente.

A regressão de reflexão contém 30 PoCs executáveis. Antes de consultar o sweep, cada fixture executa e confirma que seu retorno é PROVED: vars(module), vars(class), module dict, alias de dicionário, class dict, globals, locals, sys.modules direto e aliasado, importlib direto e import_module importado, getattr dinâmico e aliasado, object/module getattribute, operator.attrgetter direto e aliasado, vars importado e aliasado por atribuição, e import. Os dez casos adicionados na última passada cobrem module dict.get direto e aliasado, vars(module).get, globals().get, locals().get, sys.modules.get, class dict.get, vars(class).get, object.getattribute para dict.get, e type(module).getattribute para dict com subscript; todos executam PROVED e todos recebem sítio de reflexão. Não houve escape novo nessa passada.

A segunda família contém 12 PoCs executáveis: default keyword-only, destructuring aninhado, comprehension com múltiplos geradores, dict comprehension, atributo de classe, closure, generator yield/next, mapping match, AugAssign em container, dict.update, async-for e async-with. Cada fixture executa antes da asserção de cobertura.

A primeira passada da família de bindings encontrou quatro escapes que foram corrigidos antes da entrega: atributo de classe; generator yield/next e fluxo para async-for; AugAssign/container; e resolução de closure em escopo pai. As duas famílias foram executadas novamente e passaram. A varredura F26 também encontrou três usos benignos de getattr no wrapper ctypes.CDLL do cache Merkle; foram allowlistados por ocorrência exata e justificativa: resolvem símbolos C gerados e não leem nem emitem tier/status formal.

O critério do sweep é teste estático AST, não uma fronteira contra código hostil arbitrário no mesmo processo. Forja deliberada in-process por pickle, object.new e monkeypatch continua resíduo declarado do modelo de ameaça. Fluxo por chamadas opacas e re-export entre módulos também permanece fora da resolução total; não são tratados como permissão para emissão pública.

Esta rodada altera o coletor adversarial/regressões e documentação; nenhuma implementação de produção foi alterada nesta correção. O comportamento testado corrige a detecção/gate, não constitui prova de completude para todas as construções possíveis da linguagem Python. A forma nova de montar string não é usada como mecanismo de completude.

Comandos finais: suíte isolada F26 via .venv/bin/python3 -B -m unittest tests.adversarial.test_phase26_tier_fidelity_suite; alvo completo via make test PYTHON=.venv/bin/python3, com /home/juan/.nvm/versions/node/v22.20.0/bin no PATH. A F26 passou com 39 testes OK em 16,969 s. make test terminou rc=0 em 535,795 s: descoberta principal 352 testes OK em 335,595 s; descoberta adversarial 219 testes OK em 176,922 s. Zero falhas e zero skips em ambos. O teste do playground executou com Node nas duas descobertas. Log final: /home/juan/work/ax_f26_r12_make_test_final.log.

Ambiente: Python 3.14.4; Node v22.20.0; gcc 15.2.0; Z3 4.13.4. Os testes do Node foram executados neste mesmo ambiente, sem resultado transferido de outra máquina. O builder documental strict passou e confirmou 184 páginas-fonte e 229 arquivos gerados (28.38 MiB). A suíte também contém gate que compara a árvore commitada com o rebuild byte a byte.

## Estado de fase

Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED permanece vedado até reauditoria independente reexecutar os PoCs no HEAD publicado. Fase 27 permanece PLANNED.
