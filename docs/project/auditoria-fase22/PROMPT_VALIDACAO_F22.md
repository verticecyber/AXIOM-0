# Prompt — Re-auditoria Externa da Fase 22 (AX-NATIVE-SAFE)

Copie tudo abaixo do divisor para o modelo validador. Ele não deve
editar código: só ler, executar PoCs em diretório temporário e emitir
veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito.

---

Você é um auditor adversarial independente. Re-audite a entrega da
Fase 22 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre
o commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD
de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

**Regra de confiança zero:** não aceite os números do relatório
(`AX-PHASE22-001_RELATORIO.md`) como evidência. Reexecute tudo. Para
cada reprovação, entregue um PoC executável mínimo reproduzível.
Declare explicitamente tudo o que você **não** executou.

## Setup mínimo

```bash
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
gcc -std=c11 -O1 -Wall -Wextra -Werror -o /tmp/axiom-native native/axiom_native.c
gcc -std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -o /tmp/axiom-native-asan native/axiom_native.c
```

## Obrigatório reexecutar

1. Matriz congelada F22:
   `.venv/bin/python3 -m unittest tests.adversarial.test_p0_regression_matrix -v`
   — P0-01/P0-02/P0-07/RT-03/RT-04 devem passar sem `expectedFailure`.
2. Suíte da fase: `tests.test_native_subset_matrix` (inclui fuzz de
   5.000 vetores; rode com a semente do executor e com a sua).
3. Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"`
   — registre comando, contagens, tempo, versões.
4. Matriz normativa: confira linha a linha contra
   `docs/native-subset-matrix.md` — cada divergência entre doc e
   comportamento é um achado.

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

1. **P0-01 verificador**: POST falso sem PRE; POST `==` decidido e não
   decidido; átomo com forma não suportada (`OUT + 1 >= 0`, `%0 >= 0`);
   INV sobre parâmetro (decidível) vs sobre variável de loop (não);
   PRE insatisfatível direto (`x > 5 AND x < 3`) e via GUARDs
   sequenciais contraditórios; DIV com divisor negativo [−5,−1] e
   divisor misto [−1,5]; `INT64_MIN / -1`; SHL com shift 62 e valor
   grande; MUL com intervalos grandes. Nada pode sair com
   `INTERVAL_VERIFIED` sem estar de fato decidido; nada pode emitir
   `PROVED` no `check`.
2. **P0-02/P1-07/P1-08 parser**: truncar um programa rico em todos os
   comprimentos; NUL em posições variadas; UTF-8 overlong, surrogate
   (`ED A0 80`), truncado no EOF, `0xFE`; fonte >256KiB; linha com
   4096 (aceita) e 4097 (rejeita); 8 vs 9 cláusulas de cada tipo
   (PRE/POST/INV/DECREASES); 16 vs 17 TESTs; 8 vs 9 params;
   header sem profile, com token extra, `V0.1` maiúsculo; nomes com
   `}`, `"`, `;`, espaços; `;` dentro e fora de string. Rejeição deve
   ser rc=1 limpo, nunca truncagem silenciosa (compare o hash de um
   programa mutilado: se o nativo hashear versão diferente da escrita,
   é reprovação).
3. **Gate rc=2 por construção**: para CADA linha da matriz normativa,
   rode `check`, `build` e `run` (e confirme `hash` sem gate quando a
   matriz diz que não há gate). Inclua: cada opcode não suportado da
   tabela, cada tipo proibido, profiles proibidos, tier
   `RUNTIME_CHECKED` (check rc=2, build ok), 7 params, CALL com 7
   args, ciclo auto e mútuo, cadeia acíclica de 16 nós (deve passar),
   CALL efetivo `v.Pay` e `@extern`.
4. **P0-07/RT-05 memória**: bytes hostis via fuzz próprio (semente e
   corpus seus, ≥5.000 vetores) contra o binário ASan/UBSan em
   `check` **e** `build` — rc∈{0,1,2}, zero texto de sanitizer, zero
   timeout, zero leak report. Inclua programas com LOOP sem
   `Steps<=` e recursão mútua com TEST.
5. **P1-03 literais**: `9223372036854775807`, `…808` (positivo →
   rejeita), `-9223372036854775808` (aceita, TEST confere),
   `-9223372036854775809` (rejeita), hex `0x7FFFFFFFFFFFFFFF`,
   `0x8000000000000000`, `-0x8000000000000000`, `-0x8000000000000001`,
   decimal escalado estourando por fator (`Decimal<2>` com
   `9999999999999999.99`), literal em PRE/POST/TEST/args.
6. **Emissores**: transcode de programa >64KB (payload maior que o
   antigo buffer fixo) decodifica no Python com hashes iguais;
   build x86_64 com 128 GUARDs (rc 0|1 sem crash; se 0, o binário
   roda); build aarch64/wasm/wgsl/cuda multi-node = rc=2, single-node
   ok; tente estourar palavras AArch64 e labels x86 por construção e
   confirme falha limpa, nunca binário truncado silencioso.
7. **Paridade preservada**: hash Python×C nos 4 arquivos da Fase 16 +
   sintéticos com string com vírgula em opcode **não** comutativo e
   com `DECREASES:`; `fuel_accumulator.ax`: `check` rejeita (INV não
   decidido) mas `build`+run devolve 55 — confirme as duas metades.
8. **RT-04**: compile com `-O1 -Wall -Wextra -Werror` e também
   `-O2 -Wall -Wextra -Werror`, sem nenhum `-Wno-*`; saída limpa.
9. **@cap C11 (Python)**: gere C11 de um programa `@cap` e execute sem
   handler — deve sair `AX_ERR_CAP_DENIED (1007)`, nunca aprovação
   implícita; com handler identidade explícito do operador, passa.

## Veredito (formato obrigatório)

- Veredito por ID (`P0-01`, `P0-02`, `P0-07`, `P1-03`, `P1-07`,
  `P1-08`, `P1-13`, `P2-03`, `P2-04`, `P2-07`, `RT-03`, `RT-04`,
  `RT-05`): **APROVADA** ou **REPROVADA**, cada reprovação com PoC
  executável e saída bruta.
- Números brutos: SHA do commit, versões (Python/z3/cryptography/gcc),
  comandos exatos, contagens e tempos das execuções.
- Seções: "variantes além do roteiro" e "limitações desta auditoria".
- Critério de promoção: só recomende `CLOSED_VERIFIED` se **todos**
  os IDs estiverem aprovados, sem bypass novo, com a suíte completa
  verde. Nesse caso, anexe os textos exatos de atualização para
  `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001` liberando a Fase 23.
  Qualquer bypass executável (veredito falso, truncagem silenciosa,
  crash de sanitizer, gate furado) ⇒ `REJECTED_WITH_BLOCKERS`.

---

## Adendo — Rodada 2 (correção dos bloqueios R1)

A rodada 1 foi `REJECTED_WITH_BLOCKERS` com dois bypasses executáveis
(veredito completo em `AX-PHASE22-001_VEREDITO_PEER_R1.md`). O executor
declara ter corrigido exatamente esses dois pontos:

1. **Vácuo**: `check` rejeita nó sem nenhuma cláusula POST
   (`no POST obligation … fail-closed, never vacuous`).
2. **Profiles**: `ax_subset_gate` rejeita rc=2 profiles fora de
   `{@core,@verified,@systems,@finance}` em check/build/run.

Re-audite **somente** estes dois PoCs mais a regressão completa —
mas tente furar as correções com variantes suas:

```bash
# PoC 1 (R1): veredito vácuo
cat > /tmp/nospec.ax <<'EOF'
!AXIOM v0.1 @core
@node #n
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: []
  BODY:
    %0 = ADD [x, 1]
    RET %0
EOF
axiom-native check /tmp/nospec.ax; echo rc=$?   # esperado: 1 (rejeita, sem INTERVAL_VERIFIED)
# Variantes obrigatórias: SPEC vazio; só PRE; só INV; só TEST;
# POST presente mas em outro nó (nó A com POST, nó B sem — B deve rejeitar);
# POST só em comentário/forma inválida; INV-only com TEST correto.

# PoC 2 (R1): profile proibido
sed 's/@core/@edge/' programa_valido.ax > /tmp/edge.ax
axiom-native check /tmp/edge.ax; echo rc=$?    # esperado: 2
axiom-native build /tmp/edge.ax --target x86_64 -o /tmp/edge_bin; echo rc=$?  # esperado: 2
axiom-native run /tmp/edge.ax --ints=5; echo rc=$?  # esperado: 2
axiom-native hash /tmp/edge.ax; echo rc=$?    # esperado: 0 (sem gate)
# Variantes: @stochastic @tensor @async @multitheory nos 4 comandos;
# profile válido com DOMAIN: proibido por nó (deve continuar aceito se a
# matriz só restringe o profile do programa — confira doc×comportamento);
# case/espaços extras no header.
```

Evidência mínima da rodada 2: os dois PoCs acima (rc e stderr),
`.venv/bin/python3 -m unittest tests.test_native_subset_matrix`
(esperado: verde, incluindo os dois testes novos da rodada) e a suíte
completa (`discover -s tests`), com números brutos. Veredito no mesmo
formato, restrito aos IDs P0-01 e P2-07 mais qualquer regressão que
você encontrar: se os dois bloqueios estiverem fechados sem bypass
novo e a suíte estiver verde, recomende `CLOSED_VERIFIED` com os
textos de promoção; senão, `REJECTED_WITH_BLOCKERS` com PoC.
