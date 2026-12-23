---
title: Relatório Técnico — Fase 24 (AX-PROTO-ZERO-TRUST) — `READY_FOR_REAUDIT`
tier: archive
lang: pt
source: docs/project/auditoria-fase24/AX-PHASE24-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase24/ax-phase24-001-relatorio/index.html
---

# Relatório Técnico — Fase 24 (AX-PROTO-ZERO-TRUST) — `READY_FOR_REAUDIT`

Baseline: `01bf1d5` (Fase 23 `CLOSED_VERIFIED`). Status final: `READY_FOR_REAUDIT` — não promovido. Promoção somente após validação por outro modelo (`PROMPT_VALIDACAO_F24.md`). Design: `AX-PHASE24-000_DESIGN.md`. Ambiente: WSL/ext4, `.venv` do repo, z3 4.13.4, cryptography 44.0.0.

## 1. Mapa ID → correção → evidência executada

| ID | Correção | Evidência |
| --- | --- | --- |
| P0-21 | Servidor verifica UCAN antes de executar o worker (fail-closed sem verificador); TLS 1.3 mútuo opcional (`ssl_context` cliente+servidor, `CERT_REQUIRED`); registry push/pull exigem token quando há verificador | Matriz `test_P0_21` verde; suíte F24: dispatch válido executa, garbage não, TLS mútuo com PKI gerada (plaintext não handshake-a), registry sem/com token |
| P0-22 | axucan2: Ed25519 assimétrico (verificador só com públicas, não cunha), cadeia de atenuação assinada por delegador, `jti` único com replay guard single-use | Matriz `test_P0_22` verde; suíte F24: cadeia arch→relay→worker verifica, signer errado falha, replay do mesmo wire falha na 2ª verificação |
| P0-23 | `targets` vazio/desconhecido ⇒ `ReplayError`; SMT pré-replay obrigatório (todas as vias, incl. wasm-only); tapes assináveis Ed25519 sobre a raiz Merkle, verificáveis por pubkeys/`root_key`, `require_signature` fail-closed | Matriz `test_P0_23` verde; suíte F24: tape assinada verifica, outcome adulterado+root recalculado falha na assinatura, tape com POST falso rejeita no SMT pré-replay |
| P0-24 | `workspace_root` (default cache_dir) com confinamento realpath anti-escape/symlink no `graph_commit`; `transactional` forçado `True`; `serve_stdio`/`handle_request` robustos a não-dict; `graph_open` não clobbera id existente | Matriz `test_P0_24` verde; suíte F24: escape `../` e absoluto rejeitados, caminho interno commita, stdio `[]` vira erro JSON-RPC sem crash |
| P0-25 | Fingerprint de contrato inclui TEST+DECREASES (apagar teste = `CONTRACT_CHANGE`); MCP: upsert `CONTRACT_CHANGE` exige papel architect via role_token axucan2 | Matriz `test_P0_25` verde; suíte F24: worker rejeitado no upsert que enfraquece POST, architect aprova, `axiom_pkg_publish` de worker rejeitado |
| P1-17 | `enforce_ucan_on_fill` conta CALLs locais; tetos estáticos Steps (LOOP cobra seu budget) e Mem (slots+literais); atenuação rejeita chaves de budget novas no pai | Suíte F24: 3 CALLs locais &gt; `Calls<=1` rejeita; fill &gt; `Steps<=2` rejeita; budget-key nova na atenuação rejeita no verify |
| P1-18 | Framing: `conn_timeout` por socket (slowloris morre no timeout), pool limitado de conexões (semáforo), handler try/except por mensagem → `MSG_ERROR` | Suíte F24: header parcial expira e libera a thread; payload `{"bogus":1}` recebe `MSG_ERROR` sem matar a conexão |
| P2-09 | Schema estrito de token (tipos exatos, sem bool-as-int, sem chaves desconhecidas); wire com teto de 1MiB no decode UCAN (framing AXM1 já tinha 16MiB) | Suíte F24: `exp=true` e chave extra rejeitados na decodificação |
| P2-10 | Rate-limit por conexão (janela deslizante configurável); cliente valida eco `hole_name`/`attempt`/stream da resposta | Suíte F24: 5 dispatches com limite 3 ⇒ ≤3 execuções + `RATE_LIMITED`; servidor falso com eco errado ⇒ cliente recusa |
| v5.3 | Artefato de prova: `axiom_check` inclui `proofs[]` (SMT-LIB exportado + `sha256`); `MSG_FILL_ACCEPTED` carrega `proof_digest` do aceite | Suíte F24: digest confere com o SMT-LIB retornado |

## 2. Compatibilidade e migrações declaradas

- `mint_root_ucan(root_key)` mantém assinatura e passa a cunhar axucan2 (derivação documentada em `ed25519_priv_from_material`); tokens são efêmeros em memória — nenhum artefato persistido usa o formato antigo. Decodificação aceita `axucan1.` legado; verificação legada só com `root_key` (shim) e desligável por policy (`allow_legacy=False`).

- Suítes legadas migradas como setup (asserções intactas): F11 `test_03` passa `signer_key=root_key` nas atenuações diretas; F11 `test_04`/`test_05` e o showcase da F11 configuram `root_key` nos servidores com a mesma chave dos clientes e cunham tokens p/ pull/push de registry.

- Replay guard: consumo ocorre no verificador do recurso (servidor worker consome o `jti` no dispatch; o cliente cunha token novo por tentativa e verifica o eco só criptograficamente com `replay_guard=False`). `verify_ucan_chain` direto usa o guard default do módulo (comportamento do teste congelado P0-22).

## 3. Números brutos (execução desta entrega)

```
Matriz F24 (P0-21..P0-25):               Ran 5 tests   OK
Suíte test_phase24_zero_trust_suite:     Ran 11 tests  OK
Suíte completa (discover -s tests):      Ran 276 tests OK
                                         (expected failures=2)
```

## 4. Limitações declaradas

- TLS é opt-in por configuração dos dois lados (sem `ssl_context`, o transporte é loopback claro com auth UCAN — o modo dev documentado); a emissão de certificados do cluster (CA dedicada, TTL≤24h, mTLS de curta duração do plano §8.4) é operacional do operador — o código aceita qualquer PKI válida via contextos `ssl`, e a suíte gera CA+certs descartáveis para provar o caminho.

- Confinamento MCP usa realpath + checagem de ancestre pré-commit; a escrita em si segue pelo `commit` da biblioteca (path-based), com janela TOCTOU residual documentada — `dir_fd` ponta-a-ponta no `graph_workspace.commit` é endurecimento futuro nomeado.

- Estimativas estáticas de Steps/Mem no `enforce_ucan_on_fill` são limites superiores simples (documentados no código), não análise de custo exata; enforcement de runtime (fuel/mem reais) segue nos backends.

- `allow_legacy` mantém verificação axucan1 por compatibilidade; desligar é decisão de política do operador/verificador.

- Replay de tape sem assinatura segue aceito no modo legado (`require_signature=False`, default p/ compatibilidade com tapes pré-F24); produção deve exigir assinatura.
