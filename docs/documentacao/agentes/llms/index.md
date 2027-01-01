---
title: llms.txt
tier: normative
lang: pt
source: llms.txt
html: documentacao/agentes/llms/index.html
---

# llms.txt

```
# AXIOM-0 — llms.txt

Status: Fases 17–44 CLOSED_VERIFIED
Phases 17-39 CLOSED_VERIFIED. Phase 40 CLOSED_VERIFIED. Phase 41 CLOSED_VERIFIED. Phase 42 CLOSED_VERIFIED. Phase 43 CLOSED_VERIFIED. Phase 44 CLOSED_VERIFIED.
Limite: índices, hashes e exemplos não substituem execução nem re-auditoria.

## Ordem de leitura
1. Leia agent-index.json; filtre por tier, idioma e orçamento.
2. Carregue o espelho Markdown da página selecionada.
3. Use llms-normative.txt para o núcleo atual; auditoria histórica fica fora dele.

## Endpoints
- Modo Agente: https://verticecyber.github.io/AXIOM-0/documentacao/agent-mode/
- Manifesto (canônico): https://verticecyber.github.io/AXIOM-0/agent-index.json; espelho byte-idêntico: https://verticecyber.github.io/AXIOM-0/documentacao/agent-index.json
- Pacote normativo (canônico): https://verticecyber.github.io/AXIOM-0/llms-normative.txt; espelho: https://verticecyber.github.io/AXIOM-0/documentacao/llms-normative.txt
- Quickstart de estudo: https://verticecyber.github.io/AXIOM-0/study/quickstart.html
- Escreva e prove sua primeira cápsula (EN): https://verticecyber.github.io/AXIOM-0/study/quickstart.html#first-capsule
- Quickstart de estudo (Markdown, EN): https://verticecyber.github.io/AXIOM-0/study/quickstart.md
- Quickstart em português: https://verticecyber.github.io/AXIOM-0/documentacao/comece/quickstart/
- Gate da documentação para mantenedores (EN): https://verticecyber.github.io/AXIOM-0/study/quickstart.html#documentation-gate
- Arquivo em português (gerado): https://verticecyber.github.io/AXIOM-0/documentacao/
- Índice dos exemplos: https://verticecyber.github.io/AXIOM-0/documentacao/exemplos/00-indice/
- Manual de estudo (Markdown): https://verticecyber.github.io/AXIOM-0/study/overview.md
- Superfícies: /study/ EN canônica (agentes); /documentacao/ PT arquivo; cada entrada tem lang — não troque de idioma silenciosamente. Status por fase: agent-index.json > metadata.canonical_status.
- Candidata local: 1.0.0rc1. Playground só valida forma. Efeitos via @extern/@cap do hospedeiro.
Comando de negociação do protocolo: axiom negotiate <proposal>.
- Roteador canônico: https://verticecyber.github.io/AXIOM-0/llms.txt; espelho byte-idêntico: https://verticecyber.github.io/AXIOM-0/documentacao/llms.txt (raiz do repo: llms.txt).
- Páginas Markdown: cada HTML anuncia seu espelho por rel=alternate.

## Trinta exemplos executáveis
- 01 Soma com limites declarados — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/01-01_soma_limitada.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/01_soma_limitada.ax
- 02 Subtração que nunca fica negativa — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/02-02_subtracao_nao_negativa.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/02_subtracao_nao_negativa.ax
- 03 Divisão inteira com guarda — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/03-03_divisao_protegida.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/03_divisao_protegida.ax
- 04 Máximo entre dois valores sem desvio — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/04-04_maximo.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/04_maximo.ax
- 05 Clamp de percentual entre 0 e 100 — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/05-05_clamp.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/05_clamp.ax
- 06 Média inteira de dois valores — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/06-06_media.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/06_media.ax
- 07 Multiplicação com teto provado — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/07-07_multiplicacao_limitada.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/07_multiplicacao_limitada.ax
- 08 Soma que transborda: rejeição provada — esperado PARTIAL_REJECTED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/08-08_soma_transbordante_rejeitada.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/08_soma_transbordante_rejeitada.ax
- 09 Valor absoluto por seleção aritmética — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/09-09_absoluto.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/09_absoluto.ax
- 10 Acumulador monotônico — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/10-10_soma_acumuladora.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/10_soma_acumuladora.ax
- 11 Divisão por zero vira rejeição sentinela — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/11-11_divisao_com_sentinela.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/11_divisao_com_sentinela.ax
- 12 Sinal em três vias (-1, 0, 1) — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/12-12_sinal.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/12_sinal.ax
- 13 Faixa etária por comparação somada — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/13-13_faixa_etaria.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/13_faixa_etaria.ax
- 14 Desconto progressivo em dois níveis — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/14-14_desconto_progressivo.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/14_desconto_progressivo.ax
- 15 Soma 1..n com laço provado — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/15-15_soma_ate_n.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/15_soma_ate_n.ax
- 16 Contagem de passos com invariante — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/16-16_contagem_passos.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/16_contagem_passos.ax
- 17 Registro estruturado (CONSTRUCT/PROJECT) — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/17-17_registro_ponto.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/17_registro_ponto.ax
- 18 União Approved/Rejected tipada — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/18-18_uniao_aprovado.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/18_uniao_aprovado.ax
- 19 Fatura Decimal com imposto — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/19-19_decimal_fatura.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/19_decimal_fatura.ax
- 20 Desconto Decimal com DSUB — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/20-20_decimal_desconto.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/20_decimal_desconto.ax
- 21 Extração de campo por máscara de bits — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/21-21_mascara_bits.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/21_mascara_bits.ax
- 22 Composição de nós via CALL — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/22-22_composicao_call.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/22_composicao_call.ax
- 23 Efeito auditado via @cap — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/23-23_cap_auditoria.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/23_cap_auditoria.ax
- 24 Buraco ?hole consumido por um nó — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/24-24_hole_e_no.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/24_hole_e_no.ax
- 25 Canal local CHAN/SEND/RECV — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/25-25_canal_local.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/25_canal_local.ax
- 26 Vetores de teste na SPEC — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/26-26_testes_embutidos.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/26_testes_embutidos.ax
- 27 Contexto para agente + journal de proveniência — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/27-27_contexto_e_jornal.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/27_contexto_e_jornal.ax
- 28 Edição cirúrgica add_guard — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/28-28_edicao_guard.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/28_edicao_guard.ax
- 29 Spec impossível negociada (anti-bluff) — esperado PARTIAL_REJECTED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/29-29_negociacao_spec.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/29_negociacao_spec.ax
- 30 Publicação endereçada por conteúdo (#h3_) — esperado PROVED; Markdown: https://verticecyber.github.io/AXIOM-0/documentacao/agent-examples/30-30_registro_publicacao.md; source: https://raw.githubusercontent.com/verticecyber/AXIOM-0/main/examples/casos_de_uso/30_registro_publicacao.ax

## Limites de evidência
- PROVED significa prova formal executada conforme o contrato da fase.
- O manifesto informa tier e integridade; hash não prova correção semântica.
- Fase 40 CLOSED_VERIFIED por reauditoria independente e aceite em sessão fria real.
- Fase 41 CLOSED_VERIFIED no perfil local de capacidades e recuperação (fechamento local sobre o PASS R6 2f4030f3 + prontidão EOF 20439b94; ver AX-PHASE41-003_FECHAMENTO.md).
- Fase 42 CLOSED_VERIFIED na entrega auditada 217ffcf4, com parecer independente PASS e aceite do operador. Fase 43 CLOSED_VERIFIED em 641c200b, com reauditoria final, aceite do operador e dispensa expressa da evidência live. Fase 44 CLOSED_VERIFIED.
- A decisão de fechamento e seu commit constam no ledger canônico do manifesto. Leia a página de status para o escopo da evidência de cada fase.
```
