---
title: Casos de uso reais
tier: example
lang: pt
source: docs/project/04_Exemplos_e_Casos_de_Uso/00_indice.md
html: documentacao/exemplos/00-indice/index.html
---

# Casos de uso reais

Trinta exemplos práticos e executáveis, um por ponto da linguagem. Cada arquivo `.ax` está em `examples/casos_de_uso/` do repositório, é verificado pelo caminho completo da CLI (estático/policy/perfil + SMT) no teste da Fase 35 e aparece aqui com o código-fonte exato. O status exibido é o agregado que a CLI devolve em `axiom check --json`.

```
# verificar um caso (status agregado no JSON)
axiom check examples/casos_de_uso/01_soma_limitada.ax --json

# executar um caso provado (recibo tipado)
axiom run examples/casos_de_uso/01_soma_limitada.ax --ints 40,2
```

Leitura honesta: PROVED significa prova Z3 da POST sob a PRE para todos os valores — não apenas os TESTs. PARTIAL_REJECTED nestes exemplos é comportamento correto e documentado (overflow alcançável e spec contraditória), nunca erro da ferramenta.

| # | Caso | Grupo | Status esperado (CLI) |
| --- | --- | --- | --- |
| 01 | Soma com limites declarados | fundamentos | PROVED |
| 02 | Subtração que nunca fica negativa | fundamentos | PROVED |
| 03 | Divisão inteira com guarda | fundamentos | PROVED |
| 04 | Máximo entre dois valores sem desvio | fundamentos | PROVED |
| 05 | Clamp de percentual entre 0 e 100 | fundamentos | PROVED |
| 06 | Média inteira de dois valores | fundamentos | PROVED |
| 07 | Multiplicação com teto provado | limites | PROVED |
| 08 | Soma que transborda: rejeição provada | limites | PARTIAL_REJECTED |
| 09 | Valor absoluto por seleção aritmética | limites | PROVED |
| 10 | Acumulador monotônico | limites | PROVED |
| 11 | Divisão por zero vira rejeição sentinela | limites | PROVED |
| 12 | Sinal em três vias (-1, 0, 1) | fluxo | PROVED |
| 13 | Faixa etária por comparação somada | fluxo | PROVED |
| 14 | Desconto progressivo em dois níveis | fluxo | PROVED |
| 15 | Soma 1..n com laço provado | fluxo | PROVED |
| 16 | Contagem de passos com invariante | fluxo | PROVED |
| 17 | Registro estruturado (CONSTRUCT/PROJECT) | tipos | PROVED |
| 18 | União Approved/Rejected tipada | tipos | PROVED |
| 19 | Fatura Decimal com imposto | tipos | PROVED |
| 20 | Desconto Decimal com DSUB | tipos | PROVED |
| 21 | Extração de campo por máscara de bits | tipos | PROVED |
| 22 | Composição de nós via CALL | composicao | PROVED |
| 23 | Efeito auditado via @cap | composicao | PROVED |
| 24 | Buraco ?hole consumido por um nó | composicao | PROVED |
| 25 | Canal local CHAN/SEND/RECV | composicao | PROVED |
| 26 | Vetores de teste na SPEC | composicao | PROVED |
| 27 | Contexto para agente + journal de proveniência | ferramentas | PROVED |
| 28 | Edição cirúrgica add_guard | ferramentas | PROVED |
| 29 | Spec impossível negociada (anti-bluff) | ferramentas | PARTIAL_REJECTED |
| 30 | Publicação endereçada por conteúdo (#h3_) | ferramentas | PROVED |

## Pilotos puros da Fase 38

No checkout do candidato F38, ha duas capsulas adicionais em `examples/fubu_phase38/`: `reserve_budget.ax` propoe uma reserva a partir de um snapshot; `reconcile_delta.ax` calcula o delta de uma linha. Elas nao alteram saldo e nao executam efeitos. A soma das linhas e feita pelo driver Python e nao faz parte da prova de uma capsula.

Para verificar e executar as fixtures locais:

```
python examples/fubu_phase38/run_demo.py --fixture examples/fubu_phase38/cases.json
```

O driver exige prova formal de cada capsula, usa o alvo C11 e compara os resultados com a fixture. Os pilotos sao adicionais aos 30 exemplos acima; nao alteram o manifesto deles.
