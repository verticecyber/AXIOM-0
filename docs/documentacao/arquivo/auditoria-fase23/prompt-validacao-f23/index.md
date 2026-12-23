---
title: Prompt — Re-auditoria Externa da Fase 23 (AX-BACKEND-PARITY)
tier: archive
lang: pt
source: docs/project/auditoria-fase23/PROMPT_VALIDACAO_F23.md
html: documentacao/arquivo/auditoria-fase23/prompt-validacao-f23/index.html
---

# Prompt — Re-auditoria Externa da Fase 23 (AX-BACKEND-PARITY)

Copie tudo abaixo do divisor para o modelo validador. Ele não deve editar código: só ler, executar PoCs em diretório temporário e emitir veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito.

Você é um auditor adversarial independente. Re-audite a entrega da Fase 23 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre o commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

Regra de confiança zero: não aceite os números do relatório (`AX-PHASE23-001_RELATORIO.md`) como evidência. Reexecute tudo. Para cada reprovação, entregue um PoC executável mínimo reproduzível. Declare explicitamente tudo o que você não executou.

## Setup mínimo

```
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
```

## Obrigatório reexecutar

- Matriz congelada F23: `.venv/bin/python3 -m unittest tests.adversarial.test_p0_regression_matrix -v` — P0-18/P0-19/P0-20 devem passar sem `expectedFailure`.

- Suíte da fase: `tests.adversarial.test_phase23_backend_parity_suite`.

- Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"` — registre comando, contagens, tempo, versões.

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

- P0-18 overflow nas 4 vias: para ADD/SUB/MUL/DADD/DSUB sobre pares fronteira (`INT64_MAX+1`, `INT64_MIN−1`, `INT64_MIN×−1`, `3037000500²`), confirme `(tag,err)` idêntico em Oráculo, C11, Wasm e ELF x86_64, incluindo `VAL` com expressão (`a + b` como operando interno) e negação de `INT64_MIN` via `VAL`.

- DMUL/DDIV exatos: `DMUL[INT64_MAX,101]` em `Decimal<2>` (trap), `DMUL[INT64_MIN,100]` (valor), `DDIV[INT64_MAX,100]` em `Decimal<2>` (quociente cabe, intermediário não): C11/x86_64/oráculo devem devolver o valor exato e o Wasm deve trapar `(1,1005)` — qualquer outro desfecho (valor errado no Wasm, trap espúrio nas outras vias) é reprovação. Inclua divisor negativo e `INT64_MIN/-1`.

- P1-16 aridade: chame `invoke_node`, `invoke_node_structured` (se aplicável) e `WasmVM.invoke` com contagens a menos e a mais (incl. nó com parâmetro Union de 2 slots e nó com param `Str`): deve sair `ValueError` de aridade antes de executar, nunca leitura fora do array, `IndexError` cru ou zero-fill silencioso. Gere ELF x86_64 para nó com 7 params e CALL com 7 args: deve rejeitar no codegen. Rode o ELF com argv gigante (`99999999999999999999`) e negativo extremo: sem wrap silencioso (trap de parse ou erro explícito).

- P0-19 AArch64: gere ELF com 40, 100 registradores e confira por desmontagem/bytes que nenhum offset STUR/LDUR sai da faixa unsigned scale12 nem wrappa; &gt;8 params/args rejeita no codegen. AArch64 não executável neste ambiente é OK — o que se cobra é o codegen não corromper o frame por construção.

- P0-20 GPU: emita WGSL/CUDA para nó `Int64`, `UInt64`, `Float64`, `Decimal<2>` e um `LOOP` sem `Steps<=`: nenhum `array<i32>` para tipos de 64 bits, `ax_fuel` declarado nos dois alvos. Nenhuma execução GPU é reivindicada — string crua com truncamento silencioso reprova.

- P2-08 traps do VM: módulo Wasm gerado com DIV por registrador que zera em runtime e `INT64_MIN/-1` via DDIV: o `AxiomWasmVM` deve devolver resultado `(1, 1006)` / `(1, 1005)`, nunca propagar `ZeroDivisionError`/`WasmTrapError` cru ao chamador. Step budget estourado ⇒ `(1, 1013)`.

- SHR lógico: `SHR[-8, 1] == 0x7FFF…FC` nas 4 vias; shift negativo e ≥64 ⇒ `(1,1015)` em todas.

- Fuzz diferencial próprio: gere seus próprios programas (semente diferente da do executor; inclua DIV, shifts, DMUL/DDIV, LOOPs pequenos e CALLs em cadeia) e compare Oráculo × C11 (via cache, com gate SMT) × Wasm × ELF x86_64 em ≥500 casos — qualquer divergência de `(tag,err)` fora da divergência DDIV-Wasm documentada no relatório é reprovação. Em `val` de sucesso, divergência qualquer reprova.

- Regressões: suíte completa verde; paridade hash/transcode da F21 e gate da F22 intactos (amostra: `hash` nos 4 arquivos da Fase 16 e um check rc=2 da F22).

## Veredito (formato obrigatório)

- Veredito por ID (`P0-18`, `P0-19`, `P0-20`, `P1-16`, `P1-19`, `P2-08`, oráculo+fuzz): APROVADA ou REPROVADA, cada reprovação com PoC executável e saída bruta.

- Números brutos: SHA do commit, versões (Python/z3/cryptography/gcc), comandos exatos, contagens e tempos das três execuções.

- Seções: "variantes além do roteiro" e "limitações desta auditoria".

- Critério de promoção: só recomende `CLOSED_VERIFIED` se todos os IDs estiverem aprovados, sem bypass novo, com a suíte completa verde. Nesse caso, anexe os textos exatos de atualização para `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001` liberando a Fase 24. Qualquer divergência executável fora da divergência DDIV-Wasm documentada ⇒ `REJECTED_WITH_BLOCKERS`.
