# Prompt — Re-auditoria Externa da Fase 21 (AX-MERKLE-SEC)

Copie tudo abaixo do divisor para o modelo validador. Ele não deve
editar código: só ler, executar PoCs em diretório temporário e emitir
veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito.

---

Você é um auditor adversarial independente. Re-audite a entrega da
Fase 21 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre o
commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD
de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

**Regra de confiança zero:** não aceite os números do relatório
(`AX-PHASE21-001_RELATORIO.md`) como evidência. Reexecute tudo. Para
cada reprovação, entregue um PoC executável mínimo (comando ou script
curto) que um terceiro possa rodar e reproduzir. Declare explicitamente
tudo o que você **não** executou.

## Setup mínimo

```bash
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
.venv/bin/python3 -c "import z3, cryptography; print(z3.get_version_string(), cryptography.__version__)"
```

## Obrigatório reexecutar

1. Matriz congelada da fase:
   `.venv/bin/python3 -m unittest tests.adversarial.test_p0_regression_matrix -v`
   — P0-13/P0-14/P0-15/P0-16/P0-17 devem passar **sem** `expectedFailure`.
2. Suíte da fase: `tests.adversarial.test_phase21_merkle_sec_suite`.
3. Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"`
   — registre comando, contagens, tempo e versões. Qualquer falha nova
   além das `expected failures` remanescentes (Fases 22–25) é achado.
4. Golden: regenere o blob de `tests/golden/l0v3/golden1.ax` com
   `encode_l0_v3_binary` e compare byte a byte com `golden1.l0bin` e
   com o `blob_sha256` do manifesto.

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

1. **P0-13 transitivo**: troca de corpos em profundidade 2 e 3
   (A→B→C, troque só a folha), troca de callee via `SPAWN` e via `MAP`,
   e troca só do `@cap` (allow expandido) — o hash do chamador e a
   chave de cache devem mudar em todos os casos.
2. **P0-14 strings**: `"a b"` × `"ab"` × `"a  b"` × `"a\tb"`, string com
   vírgula/colchete, string com texto de registrador (`"%0 = ADD"`)
   dentro das aspas, e string UTF-8 multibyte (o comprimento é em
   bytes). Nenhuma colisão; dois programas iguais devem dar o mesmo hash.
3. **P1-09 decoder**: truncar um blob válido em **todos** os comprimentos
   de prefixo; virar cada byte do header/payload um por um — toda
   falha deve ser `ValueError` (ou subclasse), nunca `IndexError`,
   `struct.error`, hang ou sucesso silencioso. Varint com 10.000 bytes
   `0xFF` e framing SHA válido deve falhar em <2 s. Ids de
   profile/tier/domain/ABI fora das tabelas, opcode desconhecido, lixo
   final: rejeitar. Artefatos `AX0x01`/`AX0x02` e refs `#h_<12hex>`:
   rejeitar em decode, parser, registry e ingest.
4. **P0-15 cache**: plantar `.so` + manifesto forjado (inclusive com
   HMAC calculado sobre conteúdo errado), `.cache_secret` como symlink,
   manifesto como symlink, e diretório de cache pré-criado modo 0755.
   Nada plantado pode executar; symlink deve ser recusado.
5. **P0-16 fecho/link**: sequestro por `#helper` do consumidor em 2
   hops; conflito de `@cap` (allow diferente) e de `@type` (base
   diferente) entre importado e consumidor; import por pacote
   (`#pkg3_`) com helper adulterado no consumidor. O comportamento
   importado deve prevalecer sempre.
6. **P0-17 squatting**: mesmo corpo, `@cap` expandido depois do
   legítimo — hashes distintos e `link` não pode confundir os dois.
7. **Registry assinado**: publique com chave em trust store e tente:
   adulterar 1 bit da assinatura, trocar assinaturas entre dois
   pacotes, signer revogado, signer expirado (`not_after` no passado),
   signer só com papel `recorder`, publisher desconhecido, pacote sem
   assinatura com trust configurada, e pacote íntegro sem trust store
   (modo operador local deve continuar funcionando).
8. **P1-10 grafo**: mude só o `PROMPT`/`MODEL`/`FALLBACK` do `@infer`,
   só o `SYMBOL` do `@extern` e só o `ALLOW` do `@cap` — a raiz deve
   mudar nos três. Troque o corpo de um helper mantendo o contrato e
   confirme que o `commit` re-verifica o chamador (proof-cache não
   pode reutilizar o `PROVED` velho).
9. **Paridade nativa**: compile `native/axiom_native.c` com
   `-Wall -Wextra -Werror` e confira `hash` Python×C nos arquivos de
   `examples/` usados pelo teste da Fase 16, mais um sintético com
   literal string com espaço/vírgula e um com `DECREASES:`; o
   transcode do C deve decodificar no Python com o mesmo hash.
10. **Latency**: mudar só `Latency<=` não pode mudar nenhum hash;
    mudar `Calls<=` tem de mudar. Confira também no fill.
11. **Fill**: mesmo corpo de fill, contrato do hole diferente
    (PRE/POST/TEST) — o hash do fill deve mudar.
12. **Ciclo**: programa com recursão mútua `#a`↔`#b` — o cálculo de
    hashes deve terminar (sem recursão infinita) e ser determinístico
    para a mesma entrada.

## Veredito (formato obrigatório)

- Veredito por ID (`P0-13`, `P0-14`, `P0-15`, `P0-16`, `P0-17`,
  `P1-09`, `P1-10`, `P1-14`, incrementos v5.3): **APROVADA** ou
  **REPROVADA**, cada reprovação com seu PoC executável e saída bruta.
- Números brutos: SHA do commit, versões (Python/z3/cryptography/gcc),
  comandos exatos, contagens e tempos das três execuções.
- Seções: "variantes além do roteiro" (o que você tentou quebrar além
  desta lista) e "limitações desta auditoria" (o que não executou).
- Critério de promoção: só recomende `CLOSED_VERIFIED` se **todos**
  os IDs estiverem aprovados, sem bypass novo, com a suíte completa
  verde. Nesse caso, anexe os textos exatos de atualização para
  `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001` liberando o status.
  Qualquer bypass executável ⇒ `REJECTED_WITH_BLOCKERS`, sem promover.
