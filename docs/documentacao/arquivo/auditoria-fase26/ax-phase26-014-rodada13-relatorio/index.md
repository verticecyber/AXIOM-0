---
title: AX-PHASE26-014 — Correção adversarial da rodada 13
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-014_RODADA13_RELATORIO.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-014-rodada13-relatorio/index.html
---

# AX-PHASE26-014 — Correção adversarial da rodada 13

Base examinada: R12 publicada em b96861d Decisão de R12: reprovada pelo peer em BF26-R12-PEER-01 (veredito arquivado em VEREDITO_F26_PEER_R12.md) Estado desta entrega: correção documentada nesta publicação; Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED vedado até reauditoria independente; Fase 27 PLANNED.

## Reprodução do bloqueador

No checkout R12, executei as duas formas do peer antes de corrigir:

- `dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED`: emite PROVED, sweep retorna zero sítios.

- `__builtins__['getattr'](tiers, 'VerdictStatus').PROVED`: emite PROVED, sweep retorna zero sítios.

Bloqueador reproduzido literalmente.

## Correção estrutural

O critério deixa de ser lista de grafias e passa a ser categoria: acesso reflexivo em qualquer contexto de expressão — statement simples ou header de composto/função/classe — registra sítio `DYNAMIC_FORMAL_ACCESS` por padrão. Categorias cobertas: tabelas de membros/namespace (`inspect.getmembers`, `getmembers_static`, `getattr_static`, `getclosurevars`, `vars`/`globals`/`locals`), tabela `__builtins__` em forma dict ou módulo, introspecção de frame/função/classe (`__globals__`, `__closure__`, `__code__`, `__class__`, `__members__`, `_member_map_`, `f_globals` e parentes), maquinaria de import dinâmico (`importlib`, `pkgutil.resolve_name`, `pydoc.locate`, loaders, `runpy`), e builtins reflexivos passados como valor (container, `partial`/`reduce`/`map`, default). Getattr literal benigno continua declinando; ocorrências benignas exatas estão allowlistadas por ocorrência e justificativa (três `getattr` ctypes.CDLL no cache Merkle; um `getattr` de contador de telemetria em `replay_execution`). Copiar o próprio símbolo formal (`copy.copy`/`deepcopy` com argumento formal) é sítio; cópia rotineira de AST/programa não é.

A regressão de reflexão contém 57 PoCs executáveis (30 da R12 + 27 novas); cada fixture executa e confirma PROVED antes da asserção de sítio.

## Adversarial do executor

Três baterias próprias contra o coletor corrigido, 81 formas executando PROVED no total:

- 52 formas (getmembers e aliases/container/comprehension, `__builtins__` dict/módulo/`.get`, builtins importado/aliasado, partial/reduce/map/default/container de getattr, `getattr_static`, `_member_map_`, `__members__`, `resolve_name`, `locate`, frame/function globals, `sys.modules`, importlib, loader/spec, eval via builtins): zero escapes.

- 17 formas furtivas: a primeira passada encontrou três escapes — `typing.get_type_hints`, `weakref.ref` e `copy.copy` — corrigidos por categoria e reexecutados; zero escapes na repetição.

- 12 contextos não-sink (argumento de chamada, raise, assert, header de for, default, yield, print, augassign, containers): a passada encontrou que reflexão fora de sink de emissão não registrava sítio; o critério foi ampliado para qualquer contexto de expressão e a bateria repetida limpa.

Passada final limpa fora dos resíduos declarados: forja deliberada in-process (pickle, `object.__new__`, monkeypatch) e fluxo por chamadas opacas/reexportação entre módulos. O sweep é gate estático AST, não fronteira contra código hostil arbitrário no mesmo processo; nenhuma prova de completude para todas as construções de Python é alegada.

Esta rodada altera o coletor adversarial/regressões e documentação; nenhuma implementação de produção em `axiomc/` foi alterada.

## Verificação

Ambiente: Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4; venv instalado com `--require-hashes` a partir de `requirements.lock`. F26 isolada: 39 testes OK. `make test`: descoberta principal 352 testes OK, descoberta adversarial 219 testes OK, zero falhas e zero skips; playground JS executou com Node. Builder documental strict: 186 páginas-fonte, 231 arquivos gerados (28.67 MiB); igualdade byte a byte da árvore gerada verificada pelo gate da suíte.

## Estado de fase

Fase 26 permanece READY_FOR_REAUDIT. CLOSED_VERIFIED permanece vedado até reauditoria independente reexecutar os PoCs no HEAD publicado. Fase 27 permanece PLANNED.
