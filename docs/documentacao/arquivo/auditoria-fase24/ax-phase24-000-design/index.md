---
title: Fase 24 (AX-PROTO-ZERO-TRUST) — Design e Mapa de Implementação
tier: archive
lang: pt
source: docs/project/auditoria-fase24/AX-PHASE24-000_DESIGN.md
html: documentacao/arquivo/auditoria-fase24/ax-phase24-000-design/index.html
---

# Fase 24 (AX-PROTO-ZERO-TRUST) — Design e Mapa de Implementação

Status: `READY_FOR_REAUDIT` ao final. Promoção somente após validação por outro modelo. Baseline: `01bf1d5` (F23 fechada).

## IDs (AX-PLAN-001 §10.8 + matriz congelada)

| ID | Defeito | Correção |
| --- | --- | --- |
| P0-21 | `!AXIOM-MSG` TCP claro, sem auth cliente/servidor; checksum não-chaveado (MITM recalcula) | Servidor verifica UCAN antes de executar o worker (fail-closed sem verificador configurado); transporte TLS 1.3 mútuo opcional via `ssl_context` (certs do cluster); registry push/pull exigem token quando o servidor tem verificador |
| P0-22 | `axucan1` HMAC simétrico: replay ilimitado, verificador cunha root | axucan2: Ed25519 assimétrico (verificador só com chaves públicas), `jti` único por token com replay guard (consumo no verify bem-sucedido), cadeia de atenuação assinada por cada delegador. Shim compatível `mint_root_ucan(root_key)` deriva a chave de `SHA256(root_key)` p/ os testes legados |
| P0-23 | Replay emite `VERIFIED_DETERMINISTIC` sem executar nada (targets bogus/vazio), aceita tape fabricada, replay só-Wasm não verifica SMT | `targets` vazio/desconhecido ⇒ `ReplayError`; SMT pré-replay obrigatório sobre o programa decodificado; tapes assináveis Ed25519 (`signing_key`/`signer_did`) e verificáveis (`trusted_pubkeys`/`root_key`/`require_signature`) |
| P0-24 | MCP sem sandbox: `graph_commit` escreve path arbitrário; `serve_stdio` crasha com JSON não-dict; `transactional=False` do cliente aceito | `workspace_root` no servidor (default = cache_dir) com confinamento via realpath + recusa de symlink escape; transactional forçado `True`; stdio robusto (erro JSON-RPC por mensagem, nunca crash); `graph_open` não clobbera workspace existente |
| P0-25 | Worker enfraquece SPEC no retry (apaga TEST = `BODY_ONLY_CHANGE`; POST tautológico/`TIER` rebaixado passam) | Fingerprint de contrato inclui TEST+DECREASES (apagar teste ⇒ `CONTRACT_CHANGE`); no MCP, upsert `CONTRACT_CHANGE` exige papel architect (role_token Ed25519) |
| P1-17 | `enforce_ucan_on_fill` não conta CALL local; Mem/Fuel não impostos; atenuação adiciona chaves de budget | Contagem inclui CALLs locais; tetos estáticos de Steps (nº de instruções) e Mem (estimativa por registrador/literal) quando presentes no budget; atenuação rejeita chaves de budget novas |
| P1-18 | Framing: slowloris, threads ilimitadas, payload malformado mata thread sem `MSG_ERROR` | `conn_timeout` por socket, pool limitado de conexões, handler com try/except por mensagem → `MSG_ERROR`, validação de chaves obrigatórias |
| P2-09 | Maleabilidade UCAN (tipos malformados canonicalizam igual); `decode_wire` sem teto | Schema estrito na decodificação (tipos exatos, sem bool-as-int, chaves desconhecidas rejeitadas); framing já tinha teto de 16MB (conferido) |
| P2-10 | Sem rate-limit; push sem auth; cliente não confere hole/attempt da resposta | Rate-limit por conexão no servidor (janela deslizante); registry push/pull autenticados quando há verificador; cliente valida `hole_name`/`attempt`/stream ecoados |

Incremento v5.3: artefato de prova verificável nas respostas — `axiom_check` passa a incluir `proofs[]` com SMT-LIB exportado por nó + `sha256` do artefato; `MSG_FILL_ACCEPTED` carrega `proof_digest` equivalente calculado pelo cliente no Gate 4 (SMT).

## Compatibilidade (migrações declaradas)

- `mint_root_ucan`/`verify_ucan_chain` mantêm assinaturas; o formato do token muda para `axucan2.` (tokens são efêmeros em memória; nenhum artefato persistido no repo usa o formato antigo).

- `AxiomWorkerNodeServer(root_key=...)`: suítes legadas da F11 e o showcase passam a configurar o verificador com a mesma chave do cliente (setup, sem mudar asserções). `p2p_pull/push` ganham `ucan_token` opcional.

- `AxiomMCPServer(workspace_root=cache_dir)` default: commits MCP legados sem path (só `workspace_id`) não são afetados.

## Replay guard — semântica

Consumo acontece uma vez por apresentação completa e válida (chave + cadeia + audiência + expiração), na instância-guard pertencente ao verificador (servidor = ponto de recurso). O cliente swarm cunha token novo por tentativa e verifica o eco só criptograficamente (`replay_guard=None` explícito), para não consumir o `jti` duas vezes no mesmo processo de teste. `verify_ucan_chain` sem guard explícito usa o guard default do módulo (comportamento exigido pelo teste congelado P0-22).
