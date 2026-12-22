---
title: Veredito peer — Fase 26, rodada corretiva 12
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R12.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r12/index.html
---

# Veredito peer — Fase 26, rodada corretiva 12

REPROVADA — HEAD `b96861dfce5ebc8afcc3ce1046a6c7cbb2848007`, clone limpo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, z3 4.13.4. Nada editado no repo.

## O que fechou

- Bloqueador R11: `vars(tiers)['VerdictStatus'].PROVED` e `tiers.__dict__['VerdictStatus'].PROVED` detectados (1 sítio cada).

- 29 formas próprias executando `PROVED`, todas detectadas: vars/dict com `.get` e `chr`, `__members__`, getattr dinâmico, `operator.attrgetter`/`itemgetter` e alias, `sys.modules` e `.get`, importlib, `__import__`, globals/locals, eval, class `__dict__`, construtor, alias, walrus, unpack, dict-subscript, lambda default, except binding, `object.__getattribute__`, iteração do enum por valor/nome.

- Segunda passada: `functools.reduce(getattr,...)`, alias de `vars`/`getattr`, `pydoc.locate`, `pkgutil.resolve_name`, `_value2member_map_`, `_member_map_`, loader — detectados.

- Claims contra HEAD publicado limpas; diff sem código de produção em `axiomc/` (0 arquivos).

- F26 isolada 39 OK; suíte completa com Node 352 testes OK, 0 skipped, exit 0 (429 s).

## Bloqueador BF26-R12-PEER-01

Duas formas diretas de reflexão executam `PROVED` com zero sítios, fora dos resíduos declarados (forja in-process; fluxo por chamadas opacas/reexportação):

```
import inspect
from axiomc import tiers
dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED
```

```
from axiomc import tiers
__builtins__['getattr'](tiers, 'VerdictStatus').PROVED  # ou __builtins__.getattr(...)
```

`inspect.getmembers` é reflexão pública comum, mesma família de `vars`/`getattr` já detectados. Correção finita: `inspect.getmembers`/`getattr_static` e acesso via `__builtins__` sobre módulo formal como construção detectada em posição de emissão, travadas como contraprova.

## Decisão

F26 segue `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` vedado, F27 PLANNED. Correção localizada para R13.
