---
title: Veredito peer — Fase 26, rodada corretiva 6 (HEAD 6fb8975)
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R6.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r6/index.html
---

# Veredito peer — Fase 26, rodada corretiva 6 (HEAD 6fb8975)

REPROVADA. Sexta rodada, sexta forma nova constante escapando. O problema não é mais o coletor: é a estratégia. Enumerar formas de construir a string `PROVED` em Python+C é indecidível na prática, e cada rodada prova isso com PoC executado. A R7 não pode ser "mais formas na whitelist".

Clone limpo, HEAD `6fb89757c118aed74791280a587657bf8cf5516d`, venv zerado `--require-hashes` (z3 4.13.4, mkdocs no lock), Node v24, gcc 13.3.0. Diff `8d73bd7..6fb8975`: 188 arquivos, zero `axiomc/` produção. Nada editado no repo.

## Luna R6: confirmado

- Comprehension dois geradores: variante `chr(n) for pair in [(80,82),(79,86),(69,68)] for n in pair` executa `PROVED`, coletor vazio (a minha primeira variante caiu na regra de fragmentos; a forma com chr escapa).

- `m = __import__('base64'); m.b64decode(...)`: executa, vazio.

- `exec` payload constante: variante `exec("global r; r='PRO'+ 'VED'")` executa, vazio.

- Stringificação C `#/**/x`: compila, imprime, vazio.

- Macro function-like `AX_STATUS()`: 3 emissões, inventário só a definição no `.h`, zero sítios de uso.

## Bloqueador novo BF26-R6-PEER-01: formas além do Luna

Executadas imprimindo `PROVED`, coletor vazio:

- Python: `getattr(base64, 'b64'+'decode')(...)`; `''.join(map(chr, filter(lambda n: n>0, [80,...,68])))`; `bytes([...]).translate(bytes.maketrans(b'',b'')).decode()`.

- C: macro function-like com argumento `#define AX(x) "PRO" x` (2 usos, zero sítios); macro variádica `__VA_ARGS__` idem.

Detectadas corretamente (crédito): eval/compile, importlib, dict/set comprehension, globals, lambda, class attr, default arg, try/match, starred join, digraph `%:/**/x`, object-like macro com usos inventariados por ocorrência.

## Números brutos aqui

- F26 isolada: 32 testes, FAILED failures=1 — `test_sweep_dynamic_forms_detected`: probe UCN `"\u0050ROVED"` não compila em gcc 13.3 (`\u0050 is not a valid universal character`, UCN de caractere básico é inválido no padrão; o ambiente do Luna, gcc 15, aceitou). Teste dependente de permissividade do compilador não é gate.

- Completa com Node: 345 testes, FAILED failures=1 (a mesma), 0 skipped. O "345 OK" declarado não se reproduz neste ambiente.

- Lock `--require-hashes` em venv novo: OK. Docs byte a byte, gate sem mkdocs fail-closed, PLAN §11, STATUS_LINE, UCN travado (mas frágil, acima): conferidos como declarados.

## Julgamento estrutural — bronca fundamentada

Seis rodadas, seis famílias novas: literal/concat, folding 7 formas, folding incompleto, C concat/header, stringificação/ include, agora comprehension/import/exec/macro function-like. O executor escolheu a opção (a) "proibição provada" mas implementou proibição só onde as folhas são fechadas E a posição é emissora E o nome é conhecido: qualquer indireção (variável de módulo, getattr, filter, macro com argumento) sai do universo proibido e volta a ser invisível. Isso não é proibição provada, é whitelist com enfeite. A allowlist já tem dezenas de marcadores `UNFOLDED_CLOSED_STRING_EXPR` justificados um a um: o custo de auditar o gate virou maior que o risco que ele cobre.

A pergunta certa nunca foi "que formas constroem PROVED", e sim "quem pode emitir status reservado". Isso é decidível por construção, não por enumeração.

## Recomendação dura para o prompt R7

Exigir centralização tipada (opção b), sem alternativa (a):

- Ponto central único em `axiomc/` (ex.: `axiomc/tiers.py`): enum/valores fechados de status, `PROVED` e compostos só nascem ali, gated por prova SMT no construtor/factory.

- Emissão fora do centro proibida por construção: superfícies (MCP, graph, registry, LSP, CLI, swarm, synth, equiv) só consomem o tipo; string literal de status fora do centro é erro de gate por busca lexical simples, sem folding.

- Sweep reduzido ao decidível: inventário por ocorrência só do ponto central + busca lexical de literais reservados fora dele + proibição de `exec`/`eval`/`__import__` dinâmico e de macro stringify/function-like em `axiomc/**` como construções banidas nomeadas (lista curta, fechada, auditável).

- Critério de aceite sem enumerar formas: (i) mutação que tenta emitir status reservado por qualquer caminho fora do centro falha no gate ou não compila/não tipa; (ii) os PoCs das 6 rodadas reexecutados como regressão; (iii) forma nova descoberta pelos validadores reprova, mas agora o ônus é mostrar emissão fora do centro, não uma sintaxe nova.

- Probe UCN corrigido para compilar em gcc 13 e 15 ou removido com justificativa; suíte verde declarada só com ambiente nomeado (gcc/Node) e reproduzível no lock.

Se o executor insistir na opção (a), exigir prova de completude da proibição: definição formal do universo de expressões cobertas e demonstração de que indireção não sai dele. Sem isso, R7 é R6 com mais linhas.

## Correções obrigatórias

- Probe UCN portável ou removido; números com ambiente nomeado.

- Pareceres arquivados; claims sincronizados com o estado R6 reprovado; mensagem de commit conferida contra o diff.

Fase 26 `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` vedado, Fase 27 PLANNED.
