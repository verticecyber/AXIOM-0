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

---

## Adendo — Rodada 2 (correção do bloqueador P0-25 R1)

A rodada 1 foi `REJECTED_WITH_BLOCKERS` com **um** bypass executável
P0-25 (auto-promoção a architect por worker confiável autoemitindo
root com `caps=["architect"]`); todos os demais IDs foram aprovados —
não reabra esses caminhos.

**O bypass (reproduza antes de julgar a correção):** com
`role_pubkeys={"did:arch": arch_pub, "did:work": work_pub}`, um worker
cunha um root token axucan2 com a **própria** chave, `iss="did:work"`,
`caps=["architect"]`, audiência `axiom-mcp-server`. A versão R1 de
`_resolve_role` verificava a cadeia contra as pubkeys confiáveis e
concedia `architect` só pela presença do cap — qualquer DID confiável
se auto-promovia. Resultado executado: upsert `CONTRACT_CHANGE`
(enfraquecendo POST) ⇒ `APPLIED_PROVED` pelo worker forjado.

**Correção semântica aplicada (HEAD da rodada 2):** o papel architect
deriva do **emissor autorizado pelo operador**: novo parâmetro
`architect_dids` do `AxiomMCPServer`; `_resolve_role` só concede
`architect` se `token.iss ∈ architect_dids` **e** o cap `architect`
está presente nas caveats efetivas. Sem `architect_dids` configurado
(com `role_pubkeys` ativo), **nenhum** token concede architect
(fail-closed). Sem `role_pubkeys` segue o canal local-operator legado
(documentado). A correção está nos dois consumidores de
`_current_role` (`axiom_graph_upsert` em `CONTRACT_CHANGE` e
`axiom_pkg_publish`) — confira por grep que não há terceiro caminho.
Sem blacklist de strings: a derivação é por identidade configurada.

**Reexecute:**

```bash
# 1) PoC do bypass (deve ser REJECTED nos dois caminhos agora):
#    servidor com role_pubkeys={arch,work} + architect_dids={did:arch};
#    worker cunha iss=did:work caps=["architect"] com a própria chave;
#    axiom_graph_upsert CONTRACT_CHANGE  -> REJECTED (ROLE_AUTHORIZATION)
#    axiom_pkg_publish                   -> REJECTED
# 2) Variantes obrigatórias:
#    - architect legítimo (iss ∈ architect_dids, cap architect) -> APPLIED_PROVED
#    - token de DID não configurado como architect               -> REJECTED
#    - architect_dids vazio/None com pubkeys ativas              -> REJECTED até p/ arch
#    - worker caps=[] / expirado / audiência errada / lixo       -> REJECTED (worker)
# 3) Regressão: suíte F24 (testes novos da rodada inclusos), matriz
#    P0-24/P0-25 e suíte completa verdes.
```

Testes novos na suíte da fase:
`test_mcp_worker_self_promotion_rejected_both_paths`,
`test_mcp_architect_role_fail_closed_without_configured_dids`,
`test_mcp_unconfigured_issuer_token_rejected`.
Status permanece `READY_FOR_REAUDIT`; promoção só com esta
re-auditoria aprovar os dois caminhos + regressão.
