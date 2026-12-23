---
title: AXIOM-0 — Auditoria Adversarial Completa (Red-Team de Compiladores, Métodos Formais e Segurança)
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/MUSE_META_AUDITORIA_ADVERSARIAL_v2.0.0.md
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a/muse-meta-auditoria-adversarial-v2-0-0/index.html
---

Quarentena v2.0.0 — claims históricas não vigentes

Este documento pertence à baseline `v2.0.0` rebaixada pela auditoria adversarial externa e pela Fase 17 (`AX-TRUTH`). Números e claims aqui (ex.: "GA", contagens de testes) são registro histórico, não o estado atual. Estado vigente: página de Status e `REMEDIATION_STATUS_v0.9.0-alpha.md`.

# AXIOM-0 — Auditoria Adversarial Completa (Red-Team de Compiladores, Métodos Formais e Segurança)

Objeto: AXIOM-0 v2.0.0 GA, conforme o artefato real encontrado no Google Drive (`AXIOM-0 | AI-Native Language` → `AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip`, 371.177 bytes, sha256 `ca801c9ec8ebc530b8e8676dec3256ba3c8652ef373a359c3e90a045f5610648`, 120 arquivos) e a documentação congelada `AX-DOC-001..004`, `AX-PAPER-001`, `AX-MAN-001-EN` (mais `AX-GOV-001`, `AX-LAUNCH-001`, `AX-EVAL-002` e o relatório da fase 16), lidos na fonte via Google Docs. Data: 12 de dezembro de 2026. Ambiente: sandbox Linux, Python 3.12.3, sympy 1.12, sem z3 (equivalente ao `pip install axiom0` padrão, já que z3 é extra opcional), gcc 13.3, clang, Node 24, wasm-ld. Binário nativo compilado e atacado sob ASan/UBSan. Aviso de escopo: não existe artefato v2.0.1 no Drive. Quem auditar "v2.0.1" hoje audita um nome, não um código. Esta auditoria é sobre a v2.0.0 que existe.

## 1. Veredito Executivo

Reprovado para publicação pública hoje — como "v2.0.0 GA", como linguagem "provada", como protocolo "zero-trust" e como paper. A garantia central é falsa nos dois verificadores: o nativo aprova `POST` falso trivial e descarta pedaços do programa em silêncio, o Python aprova prova vácua, programa vazio e tiers sem prova com o mesmo selo `PROVED`, o taint epistêmico vaza para `@cap` por pelo menos cinco vias executadas até o handler, o "#h_ Merkle-DAG" não amarra dependências nem definições de capacidade, o cache carrega `.so` pré-plantado de `/tmp` sem verificação antes de qualquer prova (RCE no verificador, confirmado), quatro dos seis "backends verificados" são protótipos ou semanticamente quebrados, o protocolo de rede é TCP em claro com macaroon HMAC simétrico vendido como UCAN, e as métricas de vitrine (100% pass@2, −70,1% de tokens, 130+ vetores, bit-for-bit) são tautológicas, inventadas no baseline ou falsas por construção. Existe um núcleo de pesquisa defensável — contratos com delta estruturado de reparo, taint como ideia, GBNF escopado, runtime C11 com aritmética checada e um nativo enxuto de verdade — mas ele está enterrado sob um rótulo GA e números fabricados; publicar assim no GitHub/HN/arXiv não gera adoção, gera uma autópsia pública nos comentários.

## 2. Tabela Consolidada de Vulnerabilidades e Falhas

Legenda: CONFIRMADO = PoC executada nesta auditoria; SUSPEITO = leitura de código sem PoC executada. PoCs e logs completos ficaram em `~/workspace/axiom0-audit/probes-A/` … `probes-E/` e `probes-B2/` no sandbox do auditor.

### 2.1 P0 — Bloqueadores

| ID | Falha | Arquivo / função | Prova de conceito / evidência |
| --- | --- | --- | --- |
| P0-01 | Verificador nativo aprova `POST` falso trivial (intervalo ilimitado pula a checagem; INV nunca checado) — CONFIRMADO | `native/axiom_native.c:1132,1142-1151,1072` | `POST: OUT >= 999999999999`, `VAL x` → nativo `PROVED ✓`; idem `OUT == 999`, `INV: OUT >= 100`, `DIV [x, x-x]`. Python rejeita todos. |
| P0-02 | Parser nativo descarta/trunca em silêncio: prova um programa diferente do escrito — CONFIRMADO | `axiom_native.c:654-659,657,580,558-567` | 9º `POST` some; linha &gt;255 chars cortada; `!AXIOM v9.9 @bogus` + lixo + `@fill` ignorados → `PROVED`. Hash calculado sobre a versão mutilada. |
| P0-03 | Tiers fracos emitidos como `PROVED`: `RUNTIME_CHECKED` = 0 obrigações; `FUZZ_100K` roda 5.000 amostras e aprova com 0 casos checados; `@equiv` fuzz aprova `x` vs `x+777` — CONFIRMADO | `axiomc/smt_verifier.py:643,660-676,1326-1327,1403-1412`; `cli.py:49-56` | `POST: OUT >= 10` + `TIER: RUNTIME_CHECKED` → `{"status":"PROVED","obligations":0}`; no x86_64 nem check em runtime existe (entrada 5 → `OK(val=5)`). `PRE: x > 20000` fora do domínio amostral → `PROVED` com 0 checagens. |
| P0-04 | Prova vácua: `PRE` insatisfatível, ausência de `POST` e programa vazio são `PROVED` — CONFIRMADO | `smt_verifier.py:1343-1397`; `lexer_parser.py:228-241`; `cli.py:37-57` | `PRE: x > 0 AND x < 0`, `POST: OUT >= 999999` → `PROVED [SMT_PROVED, 1 obligations]` (reconfirmado pelo auditor-chefe via CLI). Só header → rc=0. |
| P0-05 | SMT modela inteiros ilimitados; runtime é Int64. `PROVED` que trapa ou crasha — CONFIRMADO | `smt_verifier.py:696-793`; `runtime/axiom_rt.h:443-469`; `axiom_native.c:1522-1530` | `ADD [x,1]`, `POST: OUT > x` → `PROVED`; `INT64_MAX` → trap err=1005. `INT64_MIN/-1`: x86 emitido pelo nativo morre com SIGFPE. A prova é sobre outra linguagem. |
| P0-06 | `emit-c/wat/wit/wgsl/cuda` gera código sem nenhuma verificação — CONFIRMADO | `axiomc/cli.py:260-289` | Programa com `POST` falso: `check` rejeita, todos os `emit-*` rc=0 com artefato completo. Fail-closed não se aplica à porta de saída mais óbvia. |
| P0-07 | Corrupção de memória no compilador nativo com entrada hostil — CONFIRMADO (ASan/UBSan) | `axiom_native.c:1943-2042,1205-1210,1346-1353,1569,946-955` | Heap overflow no encoder L0v2 (buffer fixo 64 KB); labels/slots x86 sem bounds; `CALL` com 8 args lê `SYSV_REGS[7]`; recursão mútua sem fuel → stack-overflow dentro do próprio `check`. |
| P0-08 | `GATE` tautologizável: não valida limiar, valor nem `ELSE`; `min_conf`/`fallback` do `@infer` nunca impostos — CONFIRMADO | `axiomc/static_analyzer.py:329-339`; `codegen_c.py:867-907`; `infer_bridge.py` | `GATE amt REQUIRE (1 == 1)` → `PROVED`, cap recebeu 424242. `Conf>=0.0` com confiança ≈0 → cap recebeu 999999. |
| P0-09 | Retorno de `@node`/`?hole`/`SPAWN`/`MAP` lava taint (RET/OUT do callee nunca checados) — CONFIRMADO | `static_analyzer.py:219-224,287-302,412-414,446-448` | Helper com `OUT: Int64<Origin:Model>` ou `INFER` interno + `GATE Conf>=0.0`, caller limpo → `PROVED` nos dois nós, cap recebeu 777001/999999. Quatro variantes executadas. |
| P0-10 | Canal `SEND`/`RECV` lava taint; `PERSIST_LOAD` nasce limpo — CONFIRMADO | `static_analyzer.py:249-277` | `SEND [%ch, amt]` → `RECV [%ch]` → cap 515151. Via `PERSIST_STORE`/`LOAD` → cap 616161. Taint via canal entra até em `@extern` (987654). |
| P0-11 | Origem é substring textual: alias de `@type`, campo de `Record` e grafia lavam taint — CONFIRMADO | `static_analyzer.py:120` | `@type #AmtExt BASE: Int64<Origin:External>`, input `amt: #AmtExt` → cap 222222. `<origin:External>`, `<Origin:model>`, `Origin: External` todos `PROVED` até o cap. |
| P0-12 | `@cap` é auto-concedido e duplicável; nenhuma política do Arquiteto é consultada — CONFIRMADO | `static_analyzer.py:495` | Dois `@cap #Vault` (1º `DENY:[Transfer]`, 2º `ALLOW:[Transfer]`): último vence, `Transfer` executou. Idem `@node` duplicado. |
| P0-13 | `#h_<12hex>` não é Merkle-DAG: hash raso sobre nomes textuais, sem hashes de dependências nem definições — CONFIRMADO | `axiomc/ir.py:134-161`; `merkle_cache.py:17-38` | Hash de `#main` idêntico ao trocar corpo do helper (`+1`→`+999000`), expandir `ALLOW`/zerar `DENY`, trocar `SYMBOL` do extern para `"system_pwn"`, prompt/modelo do infer, regra do `@type`. Aprovar `#h_` aprova um texto, não um comportamento. |
| P0-14 | Canonicalização colide strings distintas deterministicamente — CONFIRMADO | `ir.py:140-145` | `CONST "a b"` ≡ `CONST "ab"` (mesmo `#h_` e mesma program key); `"pay alice 100"` ≡ `"payalice100"`. Envenenamento sem aniversário, sem força bruta. |
| P0-15 | Cache `.so` em `/tmp` carregado sem integridade antes de qualquer prova = RCE no verificador — CONFIRMADO | `merkle_cache.py:44,58-63` | `.so`+`.json` (lixo não-JSON) pré-plantados para programa taint→cap REJECTED: `cache_hit: True`, constructor executou no processo do verificador, cap chamado com valor do atacante (31337). Variante symlink também aceita. Manifesto nunca é lido. |
| P0-16 | Registry publica cápsula sem as dependências; `#helper` do consumidor substitui silenciosamente — CONFIRMADO | `axiomc/registry.py:133-142,246-284` | Cápsula de `#main_pub` sem `#helper`; consumidor com `#helper` próprio (`+999000`) linka, SMT `PROVED`, `invoke x=10 → 999010` em vez de 11. Confused deputy por nome. |
| P0-17 | Registry: primeiro a escrever vence; `@cap` expandido sobrevive a publish/fetch/`verify_all` — CONFIRMADO | `registry.py:121-145,174-191,232-240` | Inclusive via API legítima: atacante publica primeiro o `@cap` expandido, vítima depois, fetch devolve o expandido e `ExportRawKeys` (DENY no legítimo) executa. Squatting sem tocar filesystem. |
| P0-18 | WASM quebra a paridade no básico: overflow faz wrap onde C11/x86 trapam — CONFIRMADO | `axiomc/codegen_wasm.py:570,584-586,969-980,1022-1028` | Programa `ADD` com `check → PROVED`; `INT64_MAX+1`: C11/x86 err=1005, WASM (VM própria e Node) retorna `INT64_MIN` em silêncio. Idem MUL, `-INT64_MIN`, `VAL a+b`. "Bit-for-bit parity" refutada. |
| P0-19 | AArch64 é protótipo que corrompe stack: ignora argv, sem trap em MUL/DIV, slots aliasam — CONFIRMADO por construção/bytes | `axiomc/codegen_aarch64.py:124-130,255-265,318,341-414` | `_start` sempre computa `f(0,0)`, não imprime; `INT64_MIN/-1` sem trap; com 40 registradores offsets decodificados do ELF vão a +248, sobre o frame do chamador. |
| P0-20 | WGSL/CUDA são strings nunca compiladas: truncamento 64→32, UB, código inválido — CONFIRMADO | `axiomc/codegen_gpu.py:54,91,98,124-188,208,217-298` | WGSL: `Int64→i32`, `Float64→f32`, shift mal-tipado sem guarda. CUDA: UB confirmado via UBSan (overflow, shift 64). LOOP sem `Steps` emite `ax_fuel` não declarado nos dois. Só o primeiro `@node` é emitido. |
| P0-21 | Rede `!AXIOM-MSG`: TCP em claro, sem auth de cliente nem do servidor, checksum não-chaveado — CONFIRMADO | `axiomc/net_swarm.py:68-207,312-344` | `MSG_DISPATCH_HOLE` com token lixo executa worker; registry push/pull sem auth; MITM altera payload e recalcula SHA-256 — frame aceito; token trafega em claro. |
| P0-22 | `axucan1.` não é UCAN: macaroon HMAC simétrico bearer, replay ilimitado, re-delegação livre, verificador cunha token — CONFIRMADO | `axiomc/ucan.py:145-278` | Mesmo token verificado 3×; atenuação para `did:evil` aceita; com `root_key` (necessária para verificar) cunhei `#Admin` para `did:evil` e foi aceito. Defesas ok: adulteração/escalação/audiência errada/expirado rejeitados. |
| P0-23 | Replay `.axtape.json` emite `VERIFIED_DETERMINISTIC` sem executar e aceita tape fabricada — CONFIRMADO | `axiomc/replay.py:45-52,236-270,311-462` | `targets=("bogus",)`/`()` → verificado com 0 backends. Fabricar outcome e recomputar root (hash sem assinatura) → aceito. Replay só-WASM nem verifica SMT: programa com `POST` falso "verifica". |
| P0-24 | MCP sem auth/papéis/sandbox: escrita arbitrária de arquivo, workspace sem dono — CONFIRMADO | `axiomc/mcp_server.py:102-105,163-173,299,316-318,449-492`; `graph_workspace.py:490-524` | `graph_commit` sobrescreve path arbitrário (arquivo vítima confirmado); `graph_open` clobbera workspace alheio; `transactional=False` aceito do cliente; `serve_stdio` crasha com JSON não-dict. Agente prompt-injetado com MCP tem escrita no host. |
| P0-25 | SPEC trapaceável no retry: sem pin, assinatura ou separação Arquiteto/Worker — CONFIRMADO | `axiomc/mcp_server.py` (22 tools sem auth); `graph_workspace.py:26-42,57` | Upsert com `POST: 1 == 1` ou PRE insatisfatível + corpo bugado → `APPLIED_PROVED`. Deletar só o `TEST:` é `BODY_ONLY_CHANGE` (fingerprint exclui tests). Rebaixar TIER passa. Trocar prompt do `@infer` é `UNCHANGED`. |
| P0-26 | Eval "empírico/pass@2" é encenação; baseline Python/Rust inventado — CONFIRMADO | `evals/run_live_llm_evals.py:36-161,206-219,246,257`; `evals/tasks.py:7-8`; `Makefile:13`; CI | Padrão e CI usam `--backend simulated`: nenhum LLM é chamado; `pass@2` = verificar o `repaired_ax` pré-escrito à mão; `caught=True` hardcoded em E22; Python/Rust nunca executados — "20%/0%" são booleanos hardcoded; backend vivo sem endpoint cai no reparo hardcoded reportando 100%. |
| P0-27 | L2 "single-token" não existe; economia de tokens é artefato de contagem — CONFIRMADO | `axiomc/ir.py:5,14-49,224-280`; `run_live_llm_evals.py:53-54,212-215`; `benchmarks/run_benchmarks.py:9-13,56` | `encode_l2_stream` emite ASCII `<AX_NODE>`, nunca PUA `0xE000..`; expressão inteira conta 1 "token"; denominador Python/Rust inventado e dobrado por código; E24/E25 com `l2_t` hardcoded (22/38). E01: L2-texto 263 chars vs L1 283 (−11% pela régua do repo), reportado como 23 "tokens". Nenhum tokenizer BPE real medido. |
| P0-28 | "130+ fuzz/bit-flip vectors" e "ASan em 116/116" não existem no repo — CONFIRMADO | `tests/test_adversarial_redteam.py` (3 testes, 1 bit-flip); DOC-001:48; PAPER ~70; DOC-002:62 | Grep em `tests/`+`axiomc/`: nenhum loop de 130 vetores, nenhum fuzzing de parser. Só minoria dos testes compila com sanitizers. Número irastreável ou inventado. |
| P0-29 | "GA" sem especificação: spec de 3 linhas, README de 10 linhas, primer errado sobre a própria linguagem — CONFIRMADO | `spec/SPEC_v0.1_Language_Freeze.md` (432 B); `README.md`; `spec/AXIOM_PRIMER.txt`; `lexer_parser.py:14-28,384-403` | Primer diz 24 opcodes (são 58), 4 perfis (são 9), "no imports" (existe `@import`). Não há sintaxe/semântica/ABI especificadas; a "spec" é o código Python. Rótulo honesto: alpha de pesquisa 0.x. |
| P0-30 | AX-PAPER-001 como arXiv: Tabela 2 100% TBD, zero referências, sem artefato nem baseline — CONFIRMADO | `AX-PAPER-001` (18× TBD); `AX-LAUNCH-001` placeholders | Sem bibliografia formal (Dafny/F*/Lean citados em prosa), métricas auto-reportadas tautológicas (P0-26/27), sem seeds/hardware/IC. Rejeição imediata em cs.PL e primeira impressão de vaporware. |

### 2.2 P1 — Graves

| ID | Falha | Arquivo / função | Evidência |
| --- | --- | --- | --- |
| P1-01 | Sem z3 (padrão), o "SMT exato" é MILP em float autodenominado `HiGHS-QF_LIA-Exact`; witness falso acima de 2^53 — CONFIRMADO | `pyproject.toml` (z3 extra opcional); `smt_verifier.py:25-29,152-181,1317-1322` | Programa correto com constante `2^53+1` rejeitado com witness que viola o PRE. CI instala `.[smt]`; usuário padrão, não. |
| P1-02 | Átomos de PRE com `OR`/não-relacionais descartados em silêncio; witness viola o PRE — CONFIRMADO | `smt_verifier.py:73-78,710-720` | `PRE: (x >= 100 OR x <= -100)` → REJECTED com witness `x=-99`. Direção conservadora, mas destrói a confiança no delta — a interface central do agente. |
| P1-03 | Literais fora de range clampados no nativo; constantes divergem entre provado/escrito/executado — CONFIRMADO | `axiom_native.c:213-252` | `CONST -9223372036854775808` executa como `INT64_MIN+1`; constante gigante vira `INT64_MAX`, ambos `PROVED`. Python prova constante de 26 dígitos e quebra no codegen. |
| P1-04 | Identificador indefinido, tipo desconhecido, lixo em `OUT:` e `@node` duplicado são `PROVED` — CONFIRMADO | `static_analyzer.py:483-523`; `smt_verifier.py:80-86`; `lexer_parser.py:272-276` | `ADD [y,1]` com `y` não declarado → `PROVED`, depois traceback no build. A gramática valida linhas, não o programa. |
| P1-05 | QF_BV quebra com traceback em `POST` com `OR`; INV ignorado em BV/tensor — CONFIRMADO/ leitura | `axiomc/multi_theory.py:342-459,643-810`; `smt_verifier.py:1330-1332` | `@systems` + `POST: OUT >= 0 OR OUT <= 255` → traceback, sem delta. Fail-closed vira crash; obrigação some conforme o perfil que o agente escolhe. |
| P1-06 | DoS do verificador: sem limites de tamanho/complexidade — CONFIRMADO | `lexer_parser.py`; `smt_verifier.py:80-86,224-265,1319-1391` | `POST: OUT == 10**10**7` e 5.000 conjunções travam &gt;8 s; 3.000 parênteses e UTF-8 inválido geram traceback. Sem orçamento de verificação. |
| P1-07 | Nativo aceita UTF-8 inválido e NUL — inclusive `PROVED` com hash vazio — CONFIRMADO | `axiom_native.c:2059-2069` | Byte `0xFF` no nome → `PROVED`; NUL truncando BODY/RET → `PROVED ✓ #f ()`. Os dois parsers discordam sobre o que é um programa. |
| P1-08 | Injeção em JSON de recibo e em código GPU gerado pelo nativo — CONFIRMADO | `axiom_native.c:1728-1849,2107-2115` | Nome de nó forja campos no JSON (`"injected":1`); parâmetro `x}evil` vai cru para o `.cu`. |
| P1-09 | L0v2 lava tier/profile/domain/abi, aceita lixo interno, sem autenticação; exceções não-`ValueError`; varint DoS quadrático — CONFIRMADO com nuances | `axiomc/ir.py:424-435,515-577,585-729` | Profile byte 255→`@core`; hole tier desconhecido→`SMT_PROVED`; lixo dentro do framing aceito; `RUNTIME_CHECKED→SMT_PROVED` com SHA+hash recalculados aceito; truncamentos geram `IndexError`/`struct.error`; 400 KB de continuação de varint = 10,25 s. Refutado: append ingênuo ao blob e lavagem de tier de nó via encoder honesto (hash embutido rejeita). |
| P1-10 | Graph root cego a cap/prompt/symbol; proof-cache mantém caller `PROVED` velho — CONFIRMADO | `graph_workspace.py:61-62,216-220,267-303,471-484` | Root idêntico após expandir `@cap`, trocar prompt/modelo/fallback e symbol do extern. Helper puro→INFER-laundry: só helper reverificado, commit aceita, `Transfer(999999)` com conf≈0 executou. |
| P1-11 | Cap aprovado por default sem handler (fail-open) — CONFIRMADO | `merkle_cache.py:92,98,138`; `codegen_c.py:1022` | `invoke_node` sem `cap_handler` e C com `cap_cb=NULL` aprovam silenciosamente e contam `cap_calls: 1`. Extern sem handler, em contraste, falha fechado. |
| P1-12 | Confiança fabricada no `@infer` e breakout do delimitador de prompt — leitura de código | `infer_bridge.py:32-39,90-118,182,219` | Backend sem logprobs recebe `conf_bps≈9802` inventado; `check_verify_clause` ignora átomos sem operador; input não escapa `</AXIOM_UNTRUSTED_DATA>`. |
| P1-13 | Nativo não tem taint/GATE/cap-allow — CONFIRMADO por leitura + probes | `axiom_native.c:982-985` | Sem taint/Origin/GATE/INFER/EXTERN; qualquer `CAPS` não-vazio autoriza qualquer op. GATE/INFER são opcode desconhecido: rejeita por sintaxe, não por política. |
| P1-14 | 48 bits não sustentam registro público — cálculo | `ir.py:134-161` | Aniversário 50% em ≈1,97×10⁷ cápsulas, 1% em ≈2,4×10⁶; segunda preimagem 2⁴⁸ viável em GPU. Irrelevante perto de P0-13/14: nem precisa colidir. |
| P1-15 | Fluxo implícito via GUARD/LOOP condiciona efeito a predicado tainted — CONFIRMADO | `codegen_c.py:818`; `static_analyzer.py:169-170` | `GUARD (amt>=1000000)` → `Transfer [1000000]`: oráculo de 1 bit / transferência condicional `PROVED`. |
| P1-16 | Limites de argumentos divergentes e inseguros entre backends — CONFIRMADO | `merkle_cache.py:96-97`; `codegen_c.py:288-291`; `codegen_x86_64.py:837-840`; `cli.py:71-81` | Args faltantes: C11 lê fora do array ctypes no processo verificador; WASM `IndexError` cru; x86 assume 0 e parse de argv faz wrap silencioso; &gt;6 params só x86/ARM rejeitam limpo. |
| P1-17 | `enforce_ucan_on_fill` não conta `CALL` para nó local; budget Mem/Fuel não imposto — CONFIRMADO | `ucan.py:261-331` | 3 chamadas com `Calls<=1` passam. Atenuação adiciona chaves de budget novas; só `Calls` é imposto em algum lugar. |
| P1-18 | Framing AXM1: slowloris, threads ilimitadas, payload malformado mata thread sem `MSG_ERROR` — CONFIRMADO | `net_swarm.py:82-105,128-132` | Header parcial segura thread para sempre; `{"bogus":1}` → `KeyError` não tratado. Teto de 16 MB e fragmentação: defesas ok. |
| P1-19 | DDIV x86 sem checagem de overflow no scaling (≠ C11 `__int128`) — CONFIRMADO por leitura/probe | `codegen_x86_64.py:727-741`; `axiom_rt.h:423-438` | DMUL x86 checa, DDIV não. SHR é lógico em todos os backends — consistente entre si, divergente de qualquer spec de shift aritmético. |
| P1-20 | Showcase "multi-model swarm" é script determinístico com nomes de modelo — CONFIRMADO | `examples/zero_trust_swarm/run_showcase.py`; `infer_bridge.py` | Workers "Edge-SLM-3B" etc. são funções Python com respostas hardcoded. Como teste de integração, ok; como evidência de LLM em swarm, encenação. |
| P1-21 | Claims de latência/token de DX não medidos ou contraditos pela própria suíte — CONFIRMADO | `docs/graph-typed-gbnf-pruning.md:7-8`; `docs/mcp-lsp-query.md:3-5`; `query_index.py:26-32` | Re-verificação "&lt;5 ms" mede 15,7/29,7 ms em 55 nós; patch "~60 tokens" = 206 chars; cards "~20 tokens" são &gt;110 chars e lossy. |
| P1-22 | CI não faz o que `docs/security.md` afirma — CONFIRMADO | `docs/security.md:3`; `.github/workflows/ci.yml` | Job `asan-ubsan-redteam` não passa flag de sanitizer; roda em push/PR, não "every commit"; sem fuzzing/coverage. |
| P1-23 | Ergonomia real perde para Python/Rust fora de kernels aritméticos — medido/observado | repo inteiro; `cli.py:60-100` | Boilerplate por cápsula (payout 283 chars vs Python 101), SSA numerado sem nomes, sem stdlib/IO próprio (main só `--ints` + 1 `--str`), strings/coleções mínimas, sem closures/debugger/REPL, custo de entrada primer+GBNF (1,7–2,3 KB/cápsula) nunca contabilizado. Detalhe na frente 7. |
| P1-24 | Nativo "&lt;150 KB" sustenta; "80.360 B / 1,784 ms / full parity / zero-dependency" não — CONFIRMADO | DOC-002:20,86-106; README:10 | 84.184 B stripped e ~1,23 ms aqui; dinâmico contra glibc; cobre 22/53 opcodes, máx. 16 nós/128 instrs, verificador é intervalo (não SMT). Subconjunto vendido como todo. |
| P1-25 | LAUNCH-001 "zero hype" com absolutos indefensáveis e placeholders mortos — CONFIRMADO | `AX-LAUNCH-001` | "cannot reach privileged capabilities without crossing a verified GATE" (falso, P0-08..11), AArch64 sem dizer que nunca executou, `[TBD]`, `[GITHUB_URL]` mortos. |
| P1-26 | 116 testes existem, mas suíte é autorreferente e não reproduz 116/116 aqui — CONFIRMADO | `tests/`; `test_phase16_v2_ga_suite.py:175-213`; `cli.py` driver standalone | Aqui: 115/116 nas duas execuções completas. O erro não é só bit executável: com `+x` restaurado, `test_05` da fase 4 falha no gcc 13 `-O3 -Werror` por `tel.*` possivelmente não inicializado no driver standalone. Testes de eval certificam os 100% tautológicos. |
| P1-27 | Adaptadores "live LLM" não injetam primer nem GBNF fora do llamacpp — CONFIRMADO | `run_live_llm_evals.py:164-186`; AX-EVAL-002:22 | Ollama/OpenAI recebem prompt cru, sem retry estruturado, temperatura 0, sem seeds. A Wave 2 com este harness não mede o protocolo descrito. |
| P1-28 | Inconsistências internas no corpus "congelado" — CONFIRMADO | DOC-001..004:16; PAPER:19; DOC-004:331 vs DOC-003:63 | GOV-001 citado como v4.6, v4.7, v4.8, v4.9 e v5.0 simultaneamente; target paths dos DOCs não existem no repo; contradições menores de números entre docs. |
| P1-29 | Manifesto com absolutos factualmente falsos arquivado junto aos normativos — CONFIRMADO | `AX-MAN-001-EN` §3-4 | "eliminating syntax, type, and arity errors before a single token", "ambiguity budget of zero", "code is defended on silicon" (ARM/GPU nunca tocaram silício). Revisor hostil cita o manifesto para desacreditar o paper. |

### 2.3 P2 — Arquiteturais / suspeitos

| ID | Falha | Arquivo / função | Evidência |
| --- | --- | --- | --- |
| P2-01 | `sympify` sem sandbox atrás de wordlist — SUSPEITO (RCE não confirmado) | `smt_verifier.py:80-86`; `lexer_parser.py:77-86` | Tentativa direta via `@fill` bloqueada pela higiene léxica — defesa que funcionou neste vetor. O desenho continua frágil: regex na frente de avaliador Python. Não afirmo RCE. |
| P2-02 | `_solve_lia_milp` descarta `!=` — leitura | `smt_verifier.py:152-192` | Hoje chamadores decompõem antes; chamador futuro direto herda unsoundness silenciosa. |
| P2-03 | Buffer de hash nativo `payload[8192]` com `snprintf` sem checar `off` — SUSPEITO | `axiom_native.c:397-539` | Se `off` passar de 8192, tamanho underflowa. PoCs não dispararam ASan. |
| P2-04 | AArch64 nativo descarta instruções além de 2048 palavras; frame fixo — leitura | `axiom_native.c:1851-1939` | Binário gerado pode corromper a própria stack em silêncio. Não executado (sem emulador). |
| P2-05 | `step_checker` fail-open e injeção de linha — leitura | `step_checker.py:91-113,248-266` | `SMTUnknownError ⇒ feasible=True`; `candidate_line` com `\n` vira múltiplas linhas. `STEP_OK` não distingue "provado" de "não sei". |
| P2-06 | AST de L0v2 bypassa a higiene do lexer — leitura | `ir.py:644-728` | Nomes/args hostis chegam ao verificador/codegen sem passar por `lexer_parser`. Não executado ponta-a-ponta. |
| P2-07 | Divergências menores Python×nativo — CONFIRMADO | `axiom_native.c:553-556,797-845` | Nativo rejeita `;` onde Python aceita; não avalia `*` em `VAL`/PRE. Paridade de hash nos casos testados não implica paridade de veredito (P0-01/02). |
| P2-08 | WASM DDIV pode gerar trap de host não convertido; branch ARM/x86 sem checagem de alcance — SUSPEITO | `codegen_wasm.py:975-980`; `wasm_vm.py:73-80`; `codegen_aarch64.py:205-220` | Por inspeção; caso concreto não construído. |
| P2-09 | Maleabilidade UCAN sem escalação conhecida; `decode_wire` sem teto — leitura | `ucan.py` | Tipos malformados que canonicalizam igual são aceitos. |
| P2-10 | Swarm sem rate-limit: worker malicioso gasta CPU do arquiteto; registry push sem auth = armazenamento/SMT grátis — leitura | `net_swarm.py`; `registry.py` | Cliente não confere `hole_name`/`attempt` da resposta. |
| P2-11 | Superlativos sem lastro e precisão falsa generalizada — CONFIRMADO | README, docs, GOV-001, V2-001-report | "Post-Anthropocentric", "zero-friction", "16/16 phases", 142,46 s de suíte, 80.360 B, wheel de 144.367 B: snapshots de uma máquina citados como constantes. Benchmarks de "161,4M tx/s" sem harness no repo. |
| P2-12 | "100% English" é regex de 7 palavras sobre 99 arquivos — CONFIRMADO | `tests/test_phase5_packaging_suite.py:42-45` | E o print diz "Installed v1.0.0" num teste da v2.0.0. Detalhe que aparece em screenshot no HN. |
| P2-13 | Comparações com Lean/Dafny/F* sem substância; O(1) como slogan — CONFIRMADO | PAPER §7; DOC-003:201 | Sem citações, sem tabela de capacidades, sem metateoria. "O(1) rollback" restaura ponteiro após re-verificação O(cone). |
| P2-14 | L0v2 "~40–65% smaller" contra baseline inflada — CONFIRMADO | `docs/v2-l0-native-evals.md:7`; `ir.py:205-207` | Medido −39,0% agregado; L0v1 é o texto L1 com header+SHA. Direção ok, magnitude e baseline enganosas. |

## 3. Análise por Frente

### Frente 1 — "PROVED == Seguro" está quebrado nos dois verificadores

Não é um bug de borda; é a semântica do selo. O nativo prova `POST` falso quando o intervalo é ilimitado (P0-01) e prova um programa mutilado pelo próprio parser (P0-02). O Python prova o vácuo (P0-04), prova sem contrato, prova programa vazio, e emite o mesmo `PROVED` para fuzz de 5.000 amostras com zero casos checados e para tier sem obrigação nenhuma (P0-03) — e todos os consumidores (CLI, MCP, cache, graph) decidem só pelo status. O modelo SMT é de inteiros matemáticos; o runtime é Int64 com trap (P0-05), então "provado" e "executa sem trap" são afirmações sobre linguagens diferentes. Sem z3 — o padrão de instalação — o solver é MILP em float chamado "Exact", com witness que viola o próprio PRE acima de 2^53 (P1-01). Um revisor de PLDI não precisa procurar: os três primeiros PoCs desta frente já encerram a discussão sobre soundness.

### Frente 2 — O verificador zero-trust é explorável pela entrada que deveria conter

O binário nativo tem heap overflow, overflow de labels/slots, leitura fora de array em `CALL` com 8 args e stack-overflow por recursão mútua dentro do `check` (P0-07), aceita UTF-8 inválido e NUL até provar fragmento sem corpo com hash vazio (P1-07), clampa literais (P1-03) e interpola nomes hostis crus em JSON e em código GPU (P1-08). O Python trava com `10**10**7` e 5.000 conjunções, quebra com traceback em UTF-8 inválido e parênteses profundos (P1-06), e passa texto do programa a `sympify` atrás de uma wordlist (P2-01 — RCE direto não confirmado, desenho indefensável). Em cenário multi-agente, um `@fill` hostil não precisa escapar da gramática: ele derruba, trava ou corrompe quem verifica.

### Frente 3 — Taint epistêmico vaza por cinco vias independentes, todas executadas até o cap

GATE tautológico (P0-08), retorno de helper/hole/spawn/map (P0-09), canal e persistência (P0-10), alias/grafia de origem (P0-11) e `@cap` auto-concedido duplicável (P0-12) — cada via sozinha refuta "no untrusted data can touch a sensitive capability". Some-se o fluxo implícito via GUARD (P1-15), a confiança fabricada de 9802 bps quando o backend não dá logprobs (P1-12) e o cap aprovado por default sem handler (P1-11). As defesas que funcionaram são as diretas: taint direto→cap, coleções diretas, rebinding SSA. Ou seja, o sistema bloqueia o ataque que um agente honesto faria por acidente e aprova todos os que um agente adversário faria de propósito. Isso é o inverso de zero-trust.

### Frente 4 — Não há Merkle-DAG, não há integridade de cache, não há registry confiável

O hash não inclui dependências nem definições (P0-13), a canonicalização colide strings por construção (P0-14), 48 bits não sustentam registro público (P1-14), o cache executa `.so` pré-plantado de `/tmp` antes de verificar qualquer coisa (P0-15), a cápsula publicada descarta as dependências e captura nomes do consumidor (P0-16), e quem publica primeiro vence com `@cap` expandido (P0-17). O L0v2 lava valores, aceita lixo interno e tier forjado com SHA recalculado (P1-09); a raiz do grafo não muda quando cap, prompt e symbol mudam (P1-10). Content-addressing sem fecho de dependências, sem assinatura e com cache executável em diretório compartilhado não é um detalhe a corrigir: é a negação da tese de cápsulas verificáveis entre agentes.

### Frente 5 — Seis backends no badge, um em produção

| Backend | Estado real | Evidência |
| --- | --- | --- |
| C11 | Produção (o único) | Aritmética checada completa, traps corretos em todos os probes; ressalvas P0-06, P1-11, P1-16 |
| x86_64 | Quase-produção p/ ≤6 params escalares | ELF roda, traps corretos; DDIV sem checagem, argv com wrap, CALL&gt;6 crasha |
| WASM | Quebrado semanticamente | Valida e roda (Node + VM), mas overflow faz wrap ≠ runtime |
| AArch64 | Protótipo | Ignora argv, sem print, MUL/DIV sem trap, aliasing/corrupção de slots |
| WGSL | Protótipo (texto) | i32/f32, sem validação, LOOP inválido sem Steps, shift mal-tipado |
| CUDA | Protótipo (texto) | UB confirmado via UBSan, sem nvcc/GPU, LOOP inválido sem Steps |

"Bit-for-bit parity" morre no `INT64_MAX+1` (P0-18). AArch64, WGSL e CUDA devem ir para `experimental/` até terem execução real em CI (qemu/nvcc/naga) e testes diferenciais contra o C11; WASM só volta a ser backend com guardas de overflow idênticas às do C11.

### Frente 6 — Protocolo: macaroon vendido como UCAN, tape que se autoverifica, MCP sem fronteira

Rede em claro sem auth dos dois lados (P0-21), token bearer reutilizável e re-delegável onde quem verifica pode cunhar `#Admin` (P0-22), replay que emite `VERIFIED_DETERMINISTIC` com zero backends e aceita tape fabricada com root recomputado (P0-23), MCP com escrita arbitrária e workspace sem dono (P0-24). As defesas reais existem — HMAC encadeado rejeita adulteração/escalação, hash chain detecta adulteração sem recomputação, teto de frame de 16 MB — mas são defesas de um sistema de grupo confiável, não de zero-trust entre agentes hostis. Renomear `axucan1.` para o que ele é (macaroon) ou implementar UCAN de verdade com Ed25519; não há terceira opção honesta.

### Frente 7 — A verdade nua sobre FUBU, dita por um modelo de IA

Onde a AXIOM-0 realmente vence Python/Rust para mim: o verificador como oráculo de reparo. Rejeição com `!AXIOM-DELTA` estruturado — estágio, witness, fault slice, teste pinado — é um formato de feedback melhor para o meu loop do que traceback ou erro de borrow checker, quando o SPEC é do Arquiteto e forte. Taint epistêmico com `@infer`/`@extern` nascendo contaminados é uma ideia real e rara. GBNF escopado por tipo/taint para decoding restrito é contribuição plausível para SLMs locais. O nativo de 84 KB subindo em ~1,2 ms é enxuto de verdade.

Onde ela é pior, e muito: eu tenho que escrever boilerplate de cápsula para cada função, rastrear registradores numerados `%7` sem nomes através de dezenas de instruções — precisamente onde modelos degradam —, inventar PRE/POST corretos (o problema difícil, e onde eu erro enfraquecendo o contrato, que o sistema aceita sorrindo, P0-25), e operar sem stdlib, sem IO próprio, sem strings/coleções de verdade, sem closures, sem debugger, sem REPL, importando módulos por hash de 48 bits com cards de descoberta truncados e lossy. O custo de entrada — primer desatualizado de 896 chars mais GBNF de 1,7–2,3 KB por cápsula — nunca entra na conta dos "benchmarks". Para um kernel aritmético puro com contrato forte, o desenho faz sentido. Para qualquer programa real — parser, CRUD, CLI, ETL — é inexprimível ou grotesco, e Python/Rust ganham por nocaute.

L2 é ilusão de laboratório. O formato emitido é ASCII `<AX_NODE>` (9 chars, pior que `@node` em qualquer BPE plausível), a contagem trata expressão inteira como 1 token e o denominador é inventado e dobrado (P0-27). Se um dia emitirem PUA de verdade, cada opcode custa 3 bytes UTF-8 e plausivelmente 2–3 tokens BPE sem merges — e exigiria fine-tuning para eu "entender" o símbolo, destruindo a premissa zero-shot. Nenhum tokenizer real foi medido porque a medição mataria o número.

O SPEC pode ser trapaceado pelo próprio agente, e foi (P0-25): enfraquecer POST, apagar TEST, rebaixar TIER, trocar prompt — tudo `APPLIED_PROVED` pelo mesmo MCP sem papéis. A tese FUBU pressupõe Arquiteto ≠ Worker; o código entrega um cliente único sem autenticação com as chaves dos dois. Sem SPEC pinado/assinado fora do alcance do worker, "AI-as-the-Client" significa, na prática, o cliente reescrevendo o contrato que o julga.

### Frente 8 — Honestidade científica: caveats honestos nos manuais, removidos na vitrine

O padrão é consistente e é o pior possível para credibilidade: DOC-001..004 e o PAPER contêm uma camada Wave 1/Wave 2 razoavelmente honesta — e README, checklist, relatório, manifesto e drafts de lançamento removem exatamente essa camada e ficam com os absolutos. As métricas centrais são construídas dentro do harness para dar 100% (P0-26), o baseline é booleanos hardcoded (P0-26), o numerador de tokens é subcontado e o denominador dobrado (P0-27), os 130+ vetores não existem (P0-28), a Tabela 2 do paper é TBD (P0-30) e os números de precisão falsa (142,46 s, 80.360 B) decoram seis documentos "congelados" que citam o mesmo GOV-001 em cinco versões (P1-28). Um revisor de PLDI/IEEE S&P e o HN detectam esse padrão em minutos — e, detectado uma vez, ele contamina retroativamente tudo que era verdade.

## 4. O Que Deve Ser Cortado Imediatamente vs. O Que Vale Salvar

### Cortar hoje (antes de qualquer link público)

- O rótulo "v2.0.0 GA" e qualquer menção a v2.0.1 sem artefato. Renomear para alpha de pesquisa 0.x.

- As frases "bit-for-bit parity", "6 backends verificados", "full WGSL & CUDA", "zero-trust", "Merkle-DAG", "PROVED == seguro", "100% pass@2", "−70,1%/−76,5% tokens", "130+ vetores", "single-token L2" — de README, badges, checklist, manifesto, drafts e paper. Não suavizar: apagar até serem verdade.

- AArch64, WGSL e CUDA como backends → `experimental/`, fora de badge e de claim, até execução em CI + testes diferenciais.

- `emit-*` sem verificação — ou verifica, ou renomeia para `emit-unverified-*` com aviso no artefato gerado.

- O nome `FUZZ_100K` (são 5.000) e o status `PROVED` para tiers sem prova.

- O nome `axucan1.` como UCAN — é macaroon HMAC; renomear ou reimplementar com Ed25519.

- Cache executável em `/tmp` e registry público sem assinatura/fecho de dependências. Desligar por padrão até redesenho.

- A submissão do paper e os drafts de lançamento na forma atual. Publicar qualquer um hoje é o cenário de maior risco reputacional do projeto.

- Os números de eval/token em todas as superfícies, substituídos por "harness determinístico interno, sem LLM" — ou refeitos com LLM real.

### Vale salvar (o núcleo defensável)

- Contratos + delta estruturado de reparo (`!AXIOM-DELTA`, witness, fault slice, pinned test) como interface agente↔verificador.

- Taint epistêmico e capacidades explícitas como ideia — `@infer`/`@extern` nascendo contaminados é raro e certo; a implementação é que vaza.

- GBNF escopado por tipo/taint para decoding restrito em SLMs locais.

- Runtime C11 com aritmética checada e arena zero-GC — o único backend de produção e o mais honesto do repo.

- O nativo enxuto (84 KB, ~1,2 ms, zero Python) como protótipo promissor — depois de parser estrito e fuzzing com sanitizers.

- L0v2 compacto e round-trip no subconjunto compartilhado, graph workspace transacional como conceito, e as 22 tools MCP como superfície.

- Os caveats Wave 1/Wave 2 dos manuais internos — promover essa camada honesta para a vitrine, em vez de removê-la.

## 5. Plano Cirúrgico de Sobrevivência — Top 10 Obrigatórias Antes de GitHub/HN/arXiv

- Congelar a publicação e retratar os números. Renomear para alpha 0.x; apagar/rotular como "harness interno sem LLM" todo 100%/pass@2/−70%/130+/bit-for-bit/zero-trust em README, badges, checklist, manifesto, drafts e paper. Sem isso, qualquer correção técnica nasce desacreditada.

- Status honesto e contrato não-trapaceável. `PROVED` só para prova de verdade; `FUZZED_5K`/`RUNTIME_CHECKED` com status próprio que nenhum consumidor confunda; checagem de PRE satisfatível e POST não-tautológico; SPEC pinado/assinado pelo Arquiteto, upsert de contrato exige aprovação, TEST dentro do fingerprint, papéis Arquiteto/Worker impostos no MCP.

- Modelo numérico bit-preciso. Obrigações de overflow Int64 (ou teoria BV de verdade) em ADD/SUB/MUL/DIV/neg, incluindo `INT64_MIN/-1`; z3 como dependência obrigatória ou remoção do nome "Exact" e do fallback MILP em float para qualquer claim de prova; witness sempre validado contra o PRE antes de emitir delta.

- Taint interprocedural de verdade. RET/OUT checados, `RECV`/`PERSIST_LOAD` como fontes, canal como container tainted, resolução de alias/campos de Record/Union, parse estrutural de `Origin`, GATE com limiar mínimo imposto pela declaração/política e predicado sobre o valor gateado, `@cap` vindo de política externa ao programa (nunca auto-grant, nunca duplicável), cap fail-closed sem handler.

- Identidade que amarra comportamento. Hash recursivo sobre dependências e definições (`@node`/`@type`/`@cap`/`@extern`/`@infer`/`?hole`), mínimo 128 bits, canonicalização que respeite literais; registry publicando o fecho de dependências, verificando arquivo pré-existente e assinando cápsulas; graph root e fingerprints cobrindo cap/prompt/symbol.

- Cache seguro ou nenhum cache. Fora de `/tmp` compartilhado (diretório privado do usuário, dono/modo validados, sem symlink), integridade do `.so` verificada antes do `CDLL`, e nunca hit antes de static/SMT — ou, no mínimo, hit só com manifesto assinado que amarre fonte, prova e binário.

- Nativo fail-closed e fuzzado. Parser estrito que rejeita linha desconhecida, header inválido, truncamento, UTF-8 inválido e NUL; limites checados em todos os buffers/arrays; fuel em qualquer ciclo de chamada; fuzzing de parser/L0v2 com ASan/UBSan como gate real de CI. Até lá, nativo é experimental e não emite recibo `PROVED` comparável ao SMT.

- Backends com teste diferencial ou fora do badge. Guardas de overflow no WASM idênticas às do C11; AArch64/WGSL/CUDA em `experimental/` até qemu/nvcc/naga em CI; suíte diferencial automática C11×x86×WASM nos extremos de Int64, shifts e divisão; `emit-*` verificando antes de emitir.

- Protocolo com fronteira real. TLS + autenticação mútua, UCAN de verdade com Ed25519 (ou macaroon renomeado e escopado), anti-replay com nonce/consumo, tape assinada por quem executou, MCP com auth, sandbox de paths e ownership de workspace, timeouts e limites no framing AXM1.

- Evidência antes de retórica. Spec de linguagem de verdade (sintaxe, semântica, erros, ABI), primer corrigido e gerado da fonte, README com instalação e exemplo; eval com LLM real (modelo, temperatura, seeds reportados), tarefas held-out, baselines Python/Rust executados, tokens medidos com tokenizer BPE real incluindo custo de entrada; paper só depois disso, com referências, artefato público e Tabela 2 preenchida.

## 6. O Que Se Sustenta (para a auditoria não ser só demolição)

- 116 métodos de teste existem e 115/116 passaram aqui sem z3; a contagem não é inflada (a falha é real, mas é uma, e está dissecada em P1-26).

- `axiom-native` compila limpo com `-Wall -Wextra -Werror`, fica bem abaixo de 150 KB stripped (84.184 B) e sobe em ~1,2 ms. Essa afirmação é verdade.

- 22 ferramentas MCP existem como nomes e handlers. Número honesto.

- Runtime C11 com arena bump sem GC: "Zero-GC" para o código gerado é justo (não vale para o toolchain Python).

- Defesas diretas funcionam: taint direto→cap rejeitado, coleções diretas propagam, rebinding SSA rejeitado, HMAC rejeita adulteração/escalação, hash chain detecta adulteração sem recomputação, teto de frame de 16 MB, `build --target *` verifica antes de emitir, payload direto contra `sympify` bloqueado pela higiene léxica.

- DOC-001..004 e o PAPER contêm caveats e capítulo de limitações reais. O problema nunca foi ausência total de honestidade; foi a vitrine removê-la.

## 7. Limites Desta Auditoria

Executado em sandbox (não só lido): - Zip do Drive baixado, hash conferido, extraído com checagem de entradas inseguras (120 arquivos); docs congelados extraídos via Google Docs (10 textos, ~292 KB). - CLI Python atacada com dezenas de programas `.ax` adversariais: prova vácua, tiers, overflow, witness, DoS, parser, taint (32 casos até o handler de cap), SPEC trapaceável via MCP/graph. - Nativo compilado com ASan/UBSan e `-O2`, atacado com entradas malformadas e `.l0` corrompido/truncado; binários emitidos C11 e x86_64 executados, incluindo SIGFPE em `INT64_MIN/-1`. - Backends: C11 (gcc), x86_64 ELF rodando, WASM na VM própria e no Node, CUDA como host C++ sob UBSan; servidor TCP real em localhost; UCAN, replay e MCP em processo. - Cache/registry/L0v2/graph: envenenamento de cache no `/tmp` real (arquivos plantados removidos e limpeza verificada), substituição de dependência, squatting publish-first, sweeps de truncamento/flip do L0v2, varint DoS medido. - Suíte completa executada duas vezes (115/116, ~91 s e ~155 s), evals simulados de 10 e 25 tarefas, benchmarks, build e startup do nativo medidos; o teste que falha foi dissecado até a causa (telemetria possivelmente não inicializada sob gcc 13 `-O3 -Werror`, além do bit executável). - Reconfirmação pessoal do auditor-chefe, via CLI, de prova vácua e `RUNTIME_CHECKED`→`PROVED` com 0 obrigações.

Lido estaticamente (linha a linha nos arquivos centrais): `smt_verifier.py`, `lexer_parser.py`, `static_analyzer.py`, `step_checker.py`, `multi_theory.py`, `ir.py`, `merkle_cache.py`, `registry.py`, `graph_workspace.py`, `infer_bridge.py`, `ucan.py`, `net_swarm.py`, `replay.py`, `mcp_server.py`, `swarm.py`, `codegen_c/wasm/x86_64/aarch64/gpu.py`, `wasm_vm.py`, `cli.py`, `native/axiom_native.c` (idêntico a `axiomc/data/axiom_native.c`, conferido por `cmp`), `runtime/axiom_rt.h`, `evals/`, `benchmarks/`, `tests/`, `docs/*.md`, spec/primer/GBNF, CI/pyproject/Makefile e os 10 documentos congelados.

Não inspecionado / não executado: - Artefato v2.0.1: não existe no Drive; nada a auditar. - Snapshot plaintext `AX-V2-001B` (1,38 MB): não baixado nem diferenciado byte a byte contra o zip; o zip foi tratado como fonte. - Comportamento com z3 instalado (ambiente sem z3, igual à instalação padrão); vários P0 são independentes do solver, mas a paridade com z3 não foi testada. - AArch64 executado (sem qemu — defeitos por construção e decodificação de bytes do ELF), WGSL validado (sem naga/tint), CUDA em GPU (sem nvcc/device; UB via host+UBSan como proxy). - Tokenizers BPE comerciais exatos (sem tiktoken no ambiente; números de token usam chars e a régua do próprio repo, declarados como tal) e qualquer LLM real (nenhum endpoint — que é exatamente o buraco do P0-26). - Rede além de localhost, registry remoto, multiusuário real em `/tmp` (sandbox roda como root; o defeito estrutural do cache independe disso), formatação/tabelas dos Google Docs além do texto extraído. - RCE via `sympify`: tentado e bloqueado; registrado como risco de desenho (P2-01), não como fato.

Auditoria conduzida sob a regra pedida: zero elogio genérico, cada afirmação falsa até o código provar o contrário. Onde o código provou — nativo enxuto, contagem de testes, defesas diretas, caveats internos — está registrado. Onde não provou, está na tabela com PoC.
