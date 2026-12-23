---
title: Veredito de Re-Auditoria Peer — Fase 21 (AX-MERKLE-SEC)
tier: archive
lang: pt
source: docs/project/auditoria-fase21/AX-PHASE21-001_VEREDITO_PEER.md
html: documentacao/arquivo/auditoria-fase21/ax-phase21-001-veredito-peer/index.html
---

# Veredito de Re-Auditoria Peer — Fase 21 (AX-MERKLE-SEC)

Arquivado em 2026-12-14 a partir do veredito entregue pelo auditor peer independente (executor: Muse Ember; o auditor não escreveu o código da fase). Autorização de execução do clone dada explicitamente por JUAN em 2026-12-14. Este é o veredito que fecha a Fase 21: o executor não fecha a própria fase.

Ressalva de independência declarada pelo próprio auditor: executor e auditor são da mesma família de modelos (Muse); a independência é de processo/execução, não de linhagem. Confirmação por auditor de outra família continua desejável (nota registrada, não bloqueio).

VEREDITO FINAL: APROVADA — recomendada `CLOSED_VERIFIED`.

## Números brutos

- HEAD testado: `65d479fbd2543102de20db6efdc8df52b05ac2b5` ("Phase 21 READY_FOR_REAUDIT")

- Ambiente: Python 3.12.3, z3 4.13.4, cryptography 44.0.0 (venv `--require-hashes -r requirements.lock`), gcc 13.3.0

- Matriz congelada: 34 tests OK (expected failures=15); P0-13/14/15/16/17 sem `expectedFailure`

- Suíte F21: 15 tests OK

- Suíte completa: 242 tests OK (expected failures=15)

- Golden L0v3: blob regenerado byte-idêntico a `golden1.l0bin`, sha256 = manifesto

## Ressalvas de ambiente (declaradas pelo auditor)

- `requirements.lock` NÃO inclui sympy (importado pela matriz) nem setuptools/wheel (phase 5): a primeira execução completa deu 1 failure + 2 errors por isso e por timeout SMT. Instalados sympy/numpy/scipy/setuptools/wheel fora do lock, phase5 (3/3) e redteam `test_03` passaram isolados e a suíte completa fechou verde. Achado de empacotamento: lock incompleto para reproduzir a suíte do zero. Tratado no commit de promoção (lock completado).

- `test_adversarial_redteam.test_03`: `UNKNOWN_TIMEOUT` na primeira corrida completa, OK isolado — flaky de timing/SMT declarado.

## Veredito por ID

| ID | Veredito | Evidência executada |
| --- | --- | --- |
| P0-13 | APROVADA | Folha trocada em profundidade 3 muda hash da raiz e chave de cache; SPAWN e MAP callee swap mudam hash; `@cap` expandido muda hash |
| P0-14 | APROVADA | 9 strings distintas (`"a b"`, `"ab"`, `"a b"`, `"a\tb"`, `"a,b"`, `"[x]"`, `"%0 = ADD"`, `"héllo"`, `"hello"`) → 9 hashes distintos; mesmo programa → mesmo hash |
| P0-15 | APROVADA | `.so` plantado com manifesto HMAC forjado não executou (sem marcador, valor correto 42, cold build); manifesto symlink não confiado (rebuild, val 2); dir 0755 pré-criado não vira execução de plant |
| P0-16 | APROVADA | Sequestro 2 hops: consumidor com `#helper`/`#mid` malignos, importado prevaleceu (10→11, não 999010) |
| P0-17 | APROVADA | Mesmo corpo, `@cap` expandido → hashes distintos |
| P1-09 | APROVADA | Decoder: TODOS os prefixos (141) e TODOS os byte-flips (141) de blob válido → `ValueError`, zero aceites, zero `IndexError`/`struct.error`; varint 10.000×`0xFF` framed → `ValueError` em 0.000s; `AX0x01`/`AX0x02` e `@import #h_<12hex>` rejeitados |
| P1-10 | APROVADA | Raiz do grafo muda com MODEL, FALLBACK e PROMPT do `@infer` (4 raízes distintas); suíte F21 confirma cap/extern e invalidação de proof-cache |
| P1-14 | APROVADA | Digests `#h3_`/`#pkg3_`/`ax3_` de 128 bits publicados, formatos distintos (suíte F21) |
| v5.3 Latency | APROVADA | Latency fora do hash, Calls dentro (suíte F21) |
| v5.3 Fill | APROVADA | Fill liga contrato completo do hole (suíte F21) |
| Registry assinado | APROVADA | Signer expirado rejeitado; papel só `recorder` rejeitado; assinaturas trocadas entre pacotes rejeitadas; revogação/adulteração na suíte F21; modo local sem trust continua funcionando |
| Paridade nativa | APROVADA | `axiom_native.c` compila `-Wall -Wextra -Werror`; suíte phase16 8/8 OK (hash Python×C + transcode) |
| Ciclo `#a↔#b` | APROVADA | Hashes terminam, determinísticos; trocar folha do ciclo muda a raiz |

PoCs do auditor: `pocs_peer.py` (20/20) e `pocs_peer2.py` (6/6) em `~/workspace/axiom0-f21-audit/` (ambiente do auditor; não arquivados neste repo).

## Variantes além do roteiro (auditor)

Decoder fuzz exaustivo por prefixo e por byte (não amostrado); varint 10k; strings com tab/vírgula/colchete/texto-de-registrador/UTF-8; sequestro em 2 hops executado até o valor final; troca de assinaturas entre pacotes; signer expirado e recorder-only; `.so` plantado com constructor marcador; manifesto symlink pós-build legítimo.

## Limitações desta auditoria (declaradas)

- Auditor e executor são da mesma família de modelos (Muse); independência é de processo/execução, não de linhagem. Confirmação por auditor de outra família continua desejável.

- Deps fora do lock instaladas para rodar a suíte (ver ressalvas); versões declaradas acima.

- Não executado: ataque runtime ao `.cache_secret` em uso concorrente, registry HTTP remoto sob rede hostil, AArch64/WGSL/CUDA em hardware.

## Promoção

Fase 21 promovida a `CLOSED_VERIFIED` com base neste veredito (2026-12-14, sobre `65d479f`), com as ressalvas acima registradas em `REMEDIATION_STATUS`. Fase 22 (`AX-NATIVE-SAFE`) liberada.
