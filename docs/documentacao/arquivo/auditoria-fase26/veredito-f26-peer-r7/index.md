---
title: Veredito peer — Fase 26, rodada corretiva 7
tier: archive
lang: pt
source: docs/project/auditoria-fase26/VEREDITO_F26_PEER_R7.md
html: documentacao/arquivo/auditoria-fase26/veredito-f26-peer-r7/index.html
---

# Veredito peer — Fase 26, rodada corretiva 7

REPROVADA. HEAD `9ccd3c19d36ae10947e36e541ccea961f3c2ba37`, clone limpo, venv `--require-hashes`, Python 3.12.3, Node v24.22.1, gcc 13.3.0, z3 4.13.4. Nada editado no repo. Suíte completa com Node: OK (exit 0); F26 isolada: 33 testes OK.

## Julgamento central: centralização de vocabulário, fachada de proveniência

A R7 centralizou o vocabulário de verdade (enum fechado em `axiomc/tiers.py`, superfícies consomem membros) — ganho real, encerra a família "montar string". Mas o gate de proveniência é decorativo: `attest_smt_proof` é público, `SmtEvidence` é dataclass pública construível, `VerdictStatus.PROVED` é acessível direto e `derived_formal_status` aceita a string `"PROVED"` como base. Nome certo, fechadura de papelão. Os 4 bloqueadores do Luna são reais; reproduzi todos.

## Bloqueadores confirmados

- BF26-R7-01 (real, o principal): `formal_verdict(attest_smt_proof("fabricated",1))` = `PROVED` sem solver; `formal_equiv_verdict` idem `EQUIV_PROVED`; `SmtEvidence("x",1)` direto idem; `derived_formal_status(APPLIED_PROVED, "PROVED")` aceita string; pickle e `object.__new__` também forjam. Agravante: `test_central_factory_gates_formal_births` afirma fabricação via `attest_smt_proof("z3",1)` como sucesso esperado — a suíte trava o defeito como comportamento.

- BF26-R7-02 (real, pior que o relatado): módulo novo com `return VerdictStatus.PROVED` gera zero sítios; módulo novo com `formal_verdict(attest_smt_proof('fabricated',1))` também zero sítios. Só `VerdictStatus('PROVED')` foi detectado. O sweep não inventaria nascimento formal via centro, que é exatamente o caminho novo que a R7 criou.

- BF26-R7-03 (real como defeito, alcance público não demonstrado): `_applied_status(None)` = `APPLIED_PROVED` direto. Tentei upsert público normal (workspace vazio com nó runtime/SMT, re-upsert idêntico): retorno sempre correto, ramo `None` nunca retornou. Mas o ramo é avaliado sempre — `dict.get(_agg_u, self._applied_status(_sr_up))` avalia o default eager — e `None → APPLIED_PROVED` é errado por construção: ausência de prova virando prova máxima. Correção de uma linha, sem discussão.

- BF26-R7-04 (real, claim falsa): `axiomc/data/axiom0_v0.1.gbnf:13` repete os tiers estaticamente; `gbnf_gen.py` não importa `tiers`. Sem saída incorreta hoje, mas "fonte única" não se sustenta.

## Outros nascimentos formais fora do centro (mesma família)

Condicionados a status formal prévio, mas sem passar por `derived_formal_status` nem inventário de nascimento: `registry.py:313` `PUBLISHED_SMT_PROVED` direto; `graph_workspace.py:520` `APPLIED_PROVED` direto no ramo equiv; `graph_workspace.py:413` mapa `OPEN_PROVED`; `lens.py:173` `REANCHORED_PROVED`; `synth.py:241` receipt com `SYNTHESIZED_PROVED` interpolado. Não são bypass novos de tier fraco; são nascimentos não inventariados, que é o que o sweep deveria pegar e não pega.

## Desenho mínimo que fecha — e o limite honesto

Python in-process não tem fronteira contra código hostil no mesmo processo: token privado, name mangling, tudo é forjável por quem já executa código no repo (`object.__new__` provou). Exigir impossibilidade criptográfica aqui gera rodada infinita — é parte do porquê de estarmos na R8. O modelo de ameaça real da F26 é emissão sem prova por superfície/acidente/regressão, com sweep + review como cerca para código novo. Fechar é:

- Evidência só do verificador: remover `attest_smt_proof` público; mint privado dentro de `smt_verifier`/`multi_theory` com token de módulo não exportado; `SmtEvidence.__init__` exige identidade do token; `formal_verdict` valida o token. Fabricação via API pública falha.

- Derived sem base solta: `derived_formal_status` recebe evidência ou wrapper formal opaco, nunca enum/string de status. String `"PROVED"` como base reprova.

- Sweep decidível sobre o centro: referência AST a membro formal (`VerdictStatus.PROVED/EQUIV_PROVED/APPLIED_PROVED/...`) ou chamada `formal_*`/mint fora da allowlist nomeada de arquivos/funções = sítio inesperado. Módulo novo falha o gate. Isso é finito e auditável, ao contrário de enumerar formas de string.

- `_applied_status(None)` retorna `APPLIED_VALIDATED` ou levanta; corrigir o `.get` eager.

- GBNF gerado de `DeclaredTier` ou teste de igualdade estático×gerado; claim corrigida no relatório.

- Teste de fabricação vira teste de rejeição. PoCs do Luna e deste parecer como regressão nomeada.

- Resíduo declarado nominalmente: código hostil in-process pode forjar token/monkeypatch; fora do modelo de ameaça, cercado por sweep+review. Declarar, não perseguir.

## Critério de aceite final realista

Fecha quando: fabricação via API pública reprova; módulo novo emitindo formal falha o sweep; PoCs R7 (Luna+peer) verdes como regressão; nascimentos fora do centro roteados ou inventariados; suíte completa verde com Node e números por ambiente. Não fecha exigindo prova contra atacante com commit — esse critério é o motor das 8 rodadas.

Fase 26 segue `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` vedado, Fase 27 PLANNED. Correção é localizada (tiers + sweep + 1 linha graph + GBNF), não outra reescrita: dá para fechar numa rodada se o aceite for o acima e não um novo absoluto.
