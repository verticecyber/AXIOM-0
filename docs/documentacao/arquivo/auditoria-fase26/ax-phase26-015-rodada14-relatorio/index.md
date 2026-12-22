---
title: AX-PHASE26-015 — Correção adversarial da rodada 14
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-015_RODADA14_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-015-rodada14-relatorio/index.html
---

# AX-PHASE26-015 — Correção adversarial da rodada 14

Base publicada: R13 em 050a29550d73c52ccddf77a77eb4fb10f9a91b7c Bloqueador reproduzido: BF26-R13-CONF-01 Estado: Fase 26 READY_FOR_REAUDIT; CLOSED_VERIFIED vedado até reauditoria independente; Fase 27 PLANNED.

## Reprodução e correção

A confirmação independente executou reflexão em match_case.guard e obteve PROVED sem sítio no sweep. O PoC é:

```
import axiomc.tiers as tiers
import inspect
def p_match_case_guard():
    match None:
        case _ if (status := dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED):
            return status
```

O fixture p_match_case_guard foi incluído em test_sweep_reflective_formal_accesses_detected. Antes da correção, a regressão falhou com "reflection emission p_match_case_guard escaped the sweep"; após a correção, passou.

O coletor agora trata cada ast.match_case.guard não nulo como header de expressão e o envia ao detector de categorias reflexivas existente. A correção é localizada no sweep AST e no fixture; nenhum código de produção foi alterado.

## Escopo de confirmação

Também reexecutei os dois PoCs exatos da R12: o primeiro acessava VerdictStatus via inspect.getmembers do módulo tiers; o segundo buscava getattr pela tabela builtins. Ambos retornaram PROVED e receberam DYNAMIC_FORMAL_ACCESS. Mais 35 PoCs próprios de reflexão/bindings foram executados; todos tiveram marcador. Uma bateria adicional de headers inline cobriu match, if, while, for, with, decorator e annotation: os demais registraram marcador; o guard match foi o único escape encontrado nessa passada.

## Verificação

Ambiente: Python 3.14.4, Node v22.20.0, gcc 15.2.0, Z3 4.13.4. Node v22.20.0 foi adicionado explicitamente ao PATH.

Comandos e resultados: - F26 isolada, .venv/bin/python -B -m unittest tests.adversarial.test_phase26_tier_fidelity_suite: 39 testes OK em 17,514 s. - Gate completo, make test PYTHON=.venv/bin/python, com /home/juan/.nvm/versions/node/v22.20.0/bin no PATH: rc=0; descoberta principal 352 testes OK em 280,086 s; descoberta adversarial 219 testes OK em 143,086 s. Zero falhas e zero skips. O teste do playground executou com Node nos dois passes. - Builder documental strict: 187 páginas-fonte e 232 arquivos gerados (28.71 MiB). O teste F26 compara o site commitado com rebuild byte a byte. - Regressão direcionada match guard: falhou antes da correção; passou depois. PoCs R12 exatos: 2/2 com marcador dedicado; bateria independente: 35/35 com marcador. - Log bruto do make test: /home/juan/work/ax_f26_r14_make_test_final.log.

A correção não promove a fase.

## Estado de fase

Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED depende de reauditoria independente no HEAD publicado. Fase 27 permanece PLANNED.
