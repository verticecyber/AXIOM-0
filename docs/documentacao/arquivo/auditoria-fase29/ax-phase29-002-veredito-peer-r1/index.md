---
title: Veredito peer — Fase 29 (AX-DIAGNOSTICS), correção BF29-PEER-01
tier: archive
lang: pt
source: docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase29/ax-phase29-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 29 (AX-DIAGNOSTICS), correção BF29-PEER-01

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-17, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 29 elegível a CLOSED_VERIFIED, HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f sobre 266b9a2, clone completo, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4. Fase 30 PLANNED.

## Bloqueador e correções obrigatórias da R1 — reexecutados

BF29-PEER-01 (CONSTRUCT): fechado. PoC próprio CONSTRUCT #Inv [net: n, taxes: n] produz AX-LSP-STATIC-001 com range no token exato taxes (linha 11, character 33–38), data={field: taxes, record_type: Inv, missing_fields: [tax]} e ação Rename unknown Record field 'taxes' to 'tax'; aplicada por efeito, o texto vira [net: n, tax: n] e o diagnóstico estático some no re-diagnóstico. Missing-only ([net: n]) cai na instrução CONSTRUCT inteira (character 4–32), não na linha do @node. Extra-only ([net: n, tax: n, bonus: n]) aponta o token bonus (41–46) sem rename. Dois desconhecidos: rename do primeiro e re-diagnóstico apontando o segundo. Dois nós com o mesmo erro: diagnósticos e renames localizados por nó (linhas 11 e 23). PROJECT segue correto (regressão conferida).

PINNED_TEST CRLF: fechado. Documento CRLF: newText começa \r\n TEST: [-10, -10] =&gt; -20, zero LF solitário no texto resultante, parseia com 1 teste pinado. Scaffold idem.

Span de delimitador: fechado. [x, y sem fechar cobre %r = ADD [x, y (primeiro caractere não-espaço ao fim), inclusive com indentação maior; nunca whitespace.

## Números brutos (este ambiente)

Suítes F29+F26+F27+F28: 72 OK (fixtures A–G por efeito).

make test: principal 385 OK, adversarial 252 OK, zero falhas, zero skips, rc=0, playground com Node.

F24+F26 sob -W error::ResourceWarning: 54 OK.

Docs geradas byte a byte pelo gate da F26 dentro da suíte.

## Correção obrigatória na promoção

README (linha da F29), REMEDIATION_STATUS e o relatório AX-PHASE29-001 ainda citam só "Fixtures A/B/C/D"; as fixtures E/F/G do CONSTRUCT existem e passam. Atualizar as três superfícies para A–G e regenerar docs byte a byte no commit de promoção. Nenhuma outra ressalva.

## Limites declarados

Sem cliente LSP real (protocolo in-process); deploy do GitHub Pages não verificado. Rename de campo usa nearest sem teto de distância, mesmo comportamento já aprovado para PROJECT na R1 — registrado, não é bloqueador.
