---
title: Veredito peer — Fase 28 (AX-FIRST-CONTACT), rodada 1
tier: archive
lang: pt
source: docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md
html: documentacao/arquivo/auditoria-fase28/ax-phase28-002-veredito-peer-r1/index.html
---

# Veredito peer — Fase 28 (AX-FIRST-CONTACT), rodada 1

Declaração de proveniência deste arquivo: o texto abaixo é o veredito peer transmitido ao executor pelo dono em 2026-12-17, transcrito fielmente. Ambiente e números são os do auditor; não foram transferidos para o ambiente WSL do executor.

APROVADA — Fase 28 elegível a CLOSED_VERIFIED, HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5, clone completo não shallow, venv --require-hashes, Python 3.12.3, Node v24.22.1, gcc 13.3.0, Z3 4.13.4.

## Reexecutado

Suíte F28 dedicada: 7 OK.

F-04: ./axiom modo git 100755 confirmado no índice; check nos quatro exemplos de domínio (finance_settlement, tensor_norm, packet_header, fuel_accumulator) todos PROVED. Nota: com o Python do sistema sem dependências o script falha na importação — o quickstart instala dependências antes, e com o venv no PATH roda.

F-05 PoCs próprios de format_typed_value: Decimal&lt;2&gt; 11500 → value=115.00, raw=11500; negativo, escala 0 e 6 corretos; Float64 0.5 → value=0.5, raw=4602678819172646912; -0.0 preserva sinal; Int64 e tipo vazio value == raw; origem no tipo não quebra. Recibos reais: finance OK(value=115.00, raw=11500), fuel fuel=10/50 sem steps=, LATENCY wall-clock invoke em C11 e Wasm.

F-07: nenhum % nos exemplos de domínio; SSA semântico (%vat_amount, %total_amount, %sum_result).

F-08: ## Versions at a glance linha 16, após badges e antes do Quickstart (linha 135), rótulos exatos, link spec/SPEC_v0.9.md resolve.

make test completo com Node: principal 373 testes e adversarial 240 OK, exit 0, zero skips reportados.

F24+F26 sob -W error::ResourceWarning: 54 OK.

## Correção obrigatória na promoção

A linha da Fase 27 no README ainda termina "Phase 28 remains PLANNED", contradizendo a linha seguinte da Fase 28 READY_FOR_REAUDIT; e a linha 229 ainda diz "27–29 remain PLANNED". Corrigir as duas e regenerar docs no commit de promoção, com igualdade byte a byte. Mesma família da correção obrigatória da F27.

Fase 28 elegível a CLOSED_VERIFIED após a promoção com essa correção; Fase 29 PLANNED.
