# Casos de uso reais

Trinta exemplos práticos e executáveis, um por ponto da linguagem. Cada arquivo `.ax` está em `examples/casos_de_uso/` do repositório, é verificado pelo caminho completo da CLI (estático/policy/perfil + SMT) no teste da Fase 35 e aparece aqui com o código-fonte exato. O status exibido é o agregado que a CLI devolve em `axiom check --json`.

```bash
# verificar um caso (status agregado no JSON)
axiom check examples/casos_de_uso/01_soma_limitada.ax --json

# executar um caso provado (recibo tipado)
axiom run examples/casos_de_uso/01_soma_limitada.ax --ints 40,2
```

Leitura honesta: PROVED significa prova Z3 da POST sob a PRE para todos os valores — não apenas os TESTs. PARTIAL_REJECTED nestes exemplos é comportamento correto e documentado (overflow alcançável e spec contraditória), nunca erro da ferramenta.

| # | Caso | Grupo | Status esperado (CLI) |
|---|---|---|---|
| [01](./01-fundamentos-inteiros.md) | [Soma com limites declarados](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [02](./01-fundamentos-inteiros.md) | [Subtração que nunca fica negativa](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [03](./01-fundamentos-inteiros.md) | [Divisão inteira com guarda](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [04](./01-fundamentos-inteiros.md) | [Máximo entre dois valores sem desvio](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [05](./01-fundamentos-inteiros.md) | [Clamp de percentual entre 0 e 100](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [06](./01-fundamentos-inteiros.md) | [Média inteira de dois valores](./01-fundamentos-inteiros.md) | fundamentos | PROVED |
| [07](./02-limites-e-overflow.md) | [Multiplicação com teto provado](./02-limites-e-overflow.md) | limites | PROVED |
| [08](./02-limites-e-overflow.md) | [Soma que transborda: rejeição provada](./02-limites-e-overflow.md) | limites | PARTIAL_REJECTED |
| [09](./02-limites-e-overflow.md) | [Valor absoluto por seleção aritmética](./02-limites-e-overflow.md) | limites | PROVED |
| [10](./02-limites-e-overflow.md) | [Acumulador monotônico](./02-limites-e-overflow.md) | limites | PROVED |
| [11](./02-limites-e-overflow.md) | [Divisão por zero vira rejeição sentinela](./02-limites-e-overflow.md) | limites | PROVED |
| [12](./03-fluxo-e-lacos.md) | [Sinal em três vias (-1, 0, 1)](./03-fluxo-e-lacos.md) | fluxo | PROVED |
| [13](./03-fluxo-e-lacos.md) | [Faixa etária por comparação somada](./03-fluxo-e-lacos.md) | fluxo | PROVED |
| [14](./03-fluxo-e-lacos.md) | [Desconto progressivo em dois níveis](./03-fluxo-e-lacos.md) | fluxo | PROVED |
| [15](./03-fluxo-e-lacos.md) | [Soma 1..n com laço provado](./03-fluxo-e-lacos.md) | fluxo | PROVED |
| [16](./03-fluxo-e-lacos.md) | [Contagem de passos com invariante](./03-fluxo-e-lacos.md) | fluxo | PROVED |
| [17](./04-tipos-estruturados.md) | [Registro estruturado (CONSTRUCT/PROJECT)](./04-tipos-estruturados.md) | tipos | PROVED |
| [18](./04-tipos-estruturados.md) | [União Approved/Rejected tipada](./04-tipos-estruturados.md) | tipos | PROVED |
| [19](./04-tipos-estruturados.md) | [Fatura Decimal com imposto](./04-tipos-estruturados.md) | tipos | PROVED |
| [20](./04-tipos-estruturados.md) | [Desconto Decimal com DSUB](./04-tipos-estruturados.md) | tipos | PROVED |
| [21](./04-tipos-estruturados.md) | [Extração de campo por máscara de bits](./04-tipos-estruturados.md) | tipos | PROVED |
| [22](./05-composicao-e-sistema.md) | [Composição de nós via CALL](./05-composicao-e-sistema.md) | composicao | PROVED |
| [23](./05-composicao-e-sistema.md) | [Efeito auditado via @cap](./05-composicao-e-sistema.md) | composicao | PROVED |
| [24](./05-composicao-e-sistema.md) | [Buraco ?hole consumido por um nó](./05-composicao-e-sistema.md) | composicao | PROVED |
| [25](./05-composicao-e-sistema.md) | [Canal local CHAN/SEND/RECV](./05-composicao-e-sistema.md) | composicao | PROVED |
| [26](./05-composicao-e-sistema.md) | [Vetores de teste na SPEC](./05-composicao-e-sistema.md) | composicao | PROVED |
| [27](./06-ferramentas-e-fluxos.md) | [Contexto para agente + journal de proveniência](./06-ferramentas-e-fluxos.md) | ferramentas | PROVED |
| [28](./06-ferramentas-e-fluxos.md) | [Edição cirúrgica add_guard](./06-ferramentas-e-fluxos.md) | ferramentas | PROVED |
| [29](./06-ferramentas-e-fluxos.md) | [Spec impossível negociada (anti-bluff)](./06-ferramentas-e-fluxos.md) | ferramentas | PARTIAL_REJECTED |
| [30](./06-ferramentas-e-fluxos.md) | [Publicação endereçada por conteúdo (#h3_)](./06-ferramentas-e-fluxos.md) | ferramentas | PROVED |

## Pilotos puros da Fase 38

No checkout do candidato F38, ha duas capsulas adicionais em
`examples/fubu_phase38/`: `reserve_budget.ax` propoe uma reserva a
partir de um snapshot; `reconcile_delta.ax` calcula o delta de uma linha.
Elas nao alteram saldo e nao executam efeitos. A soma das linhas e feita
pelo driver Python e nao faz parte da prova de uma capsula.

Para verificar e executar as fixtures locais:

```bash
python examples/fubu_phase38/run_demo.py --fixture examples/fubu_phase38/cases.json
```

O driver exige prova formal de cada capsula, usa o alvo C11 e compara
os resultados com a fixture. Os pilotos sao adicionais aos 30 exemplos
acima; nao alteram o manifesto deles.
