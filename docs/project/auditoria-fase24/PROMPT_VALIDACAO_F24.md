# Prompt — Re-auditoria Externa da Fase 24 (AX-PROTO-ZERO-TRUST)

Copie tudo abaixo do divisor para o modelo validador. Ele não deve
editar código: só ler, executar PoCs em diretório temporário e emitir
veredito. A promoção para `CLOSED_VERIFIED` depende deste veredito.

---

Você é um auditor adversarial independente. Re-audite a entrega da
Fase 24 do AXIOM-0 (repositório público `verticecyber/AXIOM-0`) sobre
o commit de entrega `READY_FOR_REAUDIT` indicado pelo operador (o HEAD
de `main` no momento da auditoria; fixe o SHA completo no seu parecer).

**Regra de confiança zero:** não aceite os números do relatório
(`AX-PHASE24-001_RELATORIO.md`) como evidência. Reexecute tudo. Para
cada reprovação, entregue um PoC executável mínimo reproduzível.
Declare explicitamente tudo o que você **não** executou.

## Setup mínimo

```bash
git clone https://github.com/verticecyber/AXIOM-0.git && cd AXIOM-0
git rev-parse HEAD   # registre no parecer
python3 -m venv .venv && .venv/bin/pip install -r requirements.lock
```

## Obrigatório reexecutar

1. Matriz congelada F24:
   `.venv/bin/python3 -m unittest tests.adversarial.test_p0_regression_matrix -v`
   — P0-21..P0-25 devem passar sem `expectedFailure`.
2. Suíte da fase: `tests.adversarial.test_phase24_zero_trust_suite`.
3. Suíte completa: `.venv/bin/python3 -m unittest discover -s tests -p "test_*.py"`
   — registre comando, contagens, tempo, versões.
4. Confira o diff contra a fase anterior: as únicas mudanças de
   asserção permitidas são as migrações de setup declaradas no
   relatório (atenuações com `signer_key`, servidores com
   `root_key`, tokens p/ pull/push, PRE limitado no P0-23).

## PoCs obrigatórios (reexecute e crie variantes fora do roteiro)

1. **P0-21 dispatch**: token lixo, token vencido, token para outro
   `aud`, token certo mas `hole_name` fora do escopo — o worker
   **nunca** pode executar (conte execuções). Servidor sem nenhum
   verificador configurado deve recusar tudo (fail-closed).
2. **mTLS**: gere sua própria CA+certs descartáveis; cliente claro
   contra servidor TLS deve falhar no handshake sem executar nada;
   cliente com cert de outra CA deve falhar; cliente válido com
   UCAN válido deve resolver o hole. Confira `minimum_version`
   TLS 1.3 dos dois lados por inspeção do contexto.
3. **P0-22 replay/assinaturas**: mesmo wire 2× no mesmo verificador
   (2ª falha); mesmo `token_id` com assinatura diferente; token
   adulterado no payload e na cadeia (remover passo, trocar ordem,
   editar caveat e rehashear sem chave); atenuação assinada por
   terceiro que não é o `aud` anterior; verificador só com públicas
   tentando `mint` (não deve existir caminho — confira por inspeção
   + tentativa de forjar root com a pública).
4. **Atenuação/budget (P1-17)**: escale caps/allow/deny/holes/TTL e
   budget (valor maior **e chave nova**); fill com 3 CALLs locais
   sob `Calls<=1`; fill estourando `Steps`/`Mem` estáticos; LOOP sem
   Steps sob orçamento `Fuel`.
5. **P0-23 tapes**: `targets=()` e `("bogus",)`; tape com outcome
   adulterado + root recalculado (sem assinatura e com assinatura
   de outra chave); tape assinada válida em modo
   `require_signature=True`; tape do programa com POST falso
   (self-consistent) rejeitada no pré-replay SMT mesmo com
   `targets=("wasm",)`; tape legada sem assinatura em modo legado
   (deve passar só nesse modo).
6. **P0-24 MCP**: `graph_commit` para `../escape`, absoluto fora,
   symlink dentro do root apontando para fora, e caminho interno
   válido; `serve_stdio` com `[]`, `"str"`, `42`, JSON quebrado no
   meio do stream (o loop deve responder erro e continuar);
   `graph_open` duplicado; `transactional: false` do cliente deve
   ser ignorado.
7. **P0-25/papéis**: com `role_pubkeys` configurado, upsert que
   apaga `TEST:` ou enfraquece `POST` com token worker ⇒ rejeitado;
   com token architect ⇒ aplicado; sem token ⇒ worker (rejeitado);
   token de outra audiência/expirado/replayed ⇒ worker.
   `axiom_pkg_publish` de worker ⇒ rejeitado. Confira também que,
   sem `role_pubkeys`, o canal local segue architect (modo legado
   documentado).
8. **P1-18 framing**: header parcial (slowloris) com timeout curto
   configurado — a thread deve liberar e o servidor seguir
   atendendo; payload `{"bogus":1}` ⇒ `MSG_ERROR` sem derrubar a
   conexão; frame com SHA adulterado (MITM recalculando não vale:
   adulte o body sem recalcular e com recalcular — o segundo deve
   morrer na auth, não no checksum); payload >16MiB declarado no
   header ⇒ rejeição sem ler o corpo inteiro.
9. **P2-10 rate-limit/eco**: rajada de dispatches acima do limite
   configurado ⇒ `RATE_LIMITED` e execuções ≤ limite; servidor
   falso devolvendo `hole_name`/`attempt`/stream errados ⇒ cliente
   recusa com erro de protocolo, sem aceitar o fill.
10. **Proof artifact**: `axiom_check` devolve `proofs[]` cujo
    `smt2_sha256` confere com o texto SMT-LIB retornado, e o SMT-LIB
    é o das obrigações do programa (gere com `axiom_smt2` e compare
    o digest); `MSG_FILL_ACCEPTED` carrega `proof_digest` coerente.

## Veredito (formato obrigatório)

- Veredito por ID (`P0-21`, `P0-22`, `P0-23`, `P0-24`, `P0-25`,
  `P1-17`, `P1-18`, `P2-09`, `P2-10`): **APROVADA** ou **REPROVADA**,
  cada reprovação com PoC executável e saída bruta.
- Números brutos: SHA do commit, versões (Python/z3/cryptography/gcc),
  comandos exatos, contagens e tempos das três execuções.
- Seções: "variantes além do roteiro" e "limitações desta auditoria".
- Critério de promoção: só recomende `CLOSED_VERIFIED` se **todos**
  os IDs estiverem aprovados, sem bypass novo, com a suíte completa
  verde. Nesse caso, anexe os textos exatos de atualização para
  `REMEDIATION_STATUS`/`AX-GOV-001`/`AX-PLAN-001` liberando a Fase 25.
  Qualquer bypass executável (execução sem auth, replay aceito,
  escrita fora do root, tape forjada aceita, veredito sem prova)
  ⇒ `REJECTED_WITH_BLOCKERS`.
