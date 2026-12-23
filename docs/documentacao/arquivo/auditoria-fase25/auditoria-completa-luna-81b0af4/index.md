---
title: Auditoria adversarial completa — AXIOM-0
tier: archive
lang: pt
source: docs/project/auditoria-fase25/AUDITORIA_COMPLETA_LUNA_81b0af4.md
html: documentacao/arquivo/auditoria-fase25/auditoria-completa-luna-81b0af4/index.html
---

# Auditoria adversarial completa — AXIOM-0

Data: 14/12/2026 Repositório: verticecyber/AXIOM-0 Branch: main Commit examinado: 81b0af45c8b00c7cf0c55cf10edd4f5297bf3ca2 Parecer: reprovado para alegações de prova universal e promoção sem correções Código de produção alterado: não. Nenhum commit foi feito.

## Resumo executivo

Foram confirmados três defeitos P0:

- O SMT Python retorna PROVED para programas @core sem POST.

- O SMT Python retorna PROVED quando guardas contraditórias deixam zero caminhos de retorno normal.

- O parser C11 aceita fonte truncada após POST:, anuncia INTERVAL_VERIFIED, gera executável e retorna zero para qualquer entrada.

Também foram confirmados dois P1: escrita arbitrária condicionada por symlink no manifesto do cache Merkle; status do site público atrasado em relação às fases fechadas no repositório. Dois P2: falha intermitente UNKNOWN_TIMEOUT no conjunto completo e heurística estreita no playground para PRE impossível.

A auditoria percorreu A–H: parser/semântica/SMT; capacidades e fluxo de informação; registry, Merkle, assinatura, importação e linker; parser/compilador nativo; aritmética/backends; transporte e protocolo; avaliação empírica; documentação e site. Foram executadas suítes por fase, matriz congelada, mutações, fuzzing com sanitizadores, diferenciais entre implementações, testes TLS locais e reprodução dos achados críticos.

O checkout estava limpo antes da auditoria. Nenhum código de produção foi alterado. Resultados positivos são restritos às amostras e ambientes documentados; não provam ausência de outros defeitos.

### Divergência de referência

O pedido apontava HEAD 8103b9c. O checkout estava em 81b0af45c8b00c7cf0c55cf10edd4f5297bf3ca2, igual a origin/main. As conclusões valem para esse SHA. Se a referência pretendida era outro commit, é necessário repetir a auditoria nele.

## Escopo e método

Venv descartável em /tmp/axiom0-audit-81b0af45-20261214; requirements.lock instalada com --require-hashes. C11 compilado com ASan e UBSan. Artefatos temporários em /tmp. Nenhum código ou dado do corpus alterado.

- A — semântica/SMT: parse, obrigações, PRE/POST, PROVED/UNKNOWN/REJECTED, guards e publicação.

- B — capacidades/informação: taint, declassificação, helpers, GATE, collections e políticas.

- C — registry/integridade: serialização, Merkle, assinatura, ciclos, fetch, import/link e cache.

- D — compilador C11: subset, parser, truncamentos, perfis, x86_64, fuzz e sanitizadores.

- E — numérica/backends: Int64, Decimal, shifts, diferenciais, Wasm e AArch64.

- F — fronteiras: TLS, certificados, UCAN, DID, sandbox, rate limit, timeout e replay.

- G — avaliação: baselines, held-outs, endpoint e integridade de métricas.

- H — comunicação: documentação, status, site, playground e alegações.

Revisão conduzida pela mesma família de ferramenta que implementa o projeto; não equivale a revisão independente por outra implementação. Rede somente em loopback; nenhum endpoint externo configurado.

## Achados

### AX-A-001 — P0 — PROVED sem obrigação POST

Efeito: @core recebe PROVED sem provar a pós-condição anunciada.

Em axiomc/smt_verifier.py, verify_node_smt constrói obrigações e retorna PROVED sem exigir POST para @core. O gate de POST de @verified não cobre esse caminho.

| SPEC | Resultado |
| --- | --- |
| vazio | PROVED; 1 obrigação; CLI rc=0 |
| somente PRE | PROVED; 1 obrigação; CLI rc=0 |
| somente INV: x == x | PROVED; 2 obrigações; CLI rc=0 |
| somente TEST | PROVED; 1 obrigação; CLI rc=0 |

A variante sem cabeçalho SPEC foi rejeitada; a falha é ausência de POST dentro de SPEC aceito. O defeito atravessou publicação: AxiomMerkleRegistry.publish aceitou o programa, informou ACCEPTED e emitiu pacote L0 de 109 bytes, após PROVED com uma obrigação.

Localização: axiomc/smt_verifier.py, verify_node_smt, aprox. linhas 1206–1255; retorno PROVED perto da 1255. Publicação em axiomc/registry.py.

Correção: exigir POST real e a prova dessa obrigação antes de PROVED. Regressar SPEC vazio, só PRE, só INV, só TEST, POST malformado/falso/verdadeiro e tentativa de publicação.

### AX-A-002 — P0 — PROVED com zero retornos normais viáveis

Efeito: especificação “provada” sob guardas impossíveis.

```
!AXIOM v0.1 @core
@node #n
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: []
  SPEC:
    POST: OUT >= 0
  BODY:
    %g1 = GUARD (x >= 0) ELSE RET Rejected(0)
    %g2 = GUARD (x < 0) ELSE RET Rejected(0)
    %0 = VAL x
    RET %0
```

As guardas exigem x &gt;= 0 e x &lt; 0 simultaneamente. verify_program_smt retornou PROVED com duas obrigações. eval_node_concrete retornou REJECTED para x=-1, 0 e 1. C11 rejeitou a mesma fonte: “empty interval for 'x' ([0, -1]) - PRE/GUARD unsatisfiable”.

Localização: axiomc/smt_verifier.py, _execute_qfbv_capsule ramo GUARD, aprox. linhas 668–681; retorno PROVED perto da 1255. Adiciona a condição verdadeira, mas não exige saída normal viável.

Correção: PROVED requer ao menos uma execução normal viável após PRE e GUARD. Cobrir PRE insatisfatível, guards contraditórios, múltiplos ramos e todos os ramos Rejected.

### AX-D-001 — P0 — truncamento C11 em POST: vira binário constante

Efeito: prefixo incompleto passa por verificado e gera binário incompatível com a fonte.

```
!AXIOM v0.1 @core
@node #n
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: []
  SPEC:
    PRE: x >= 0 AND x <= 10
    POST: OUT >= 0
  BODY:
    %0 = VAL x
    RET %0
```

Prefixo de 126 bytes termina em POST:. Prefixo de 127 bytes termina em POST mais espaço. Ambos passaram em check (rc=0, INTERVAL_VERIFIED), geraram ELF com build rc=0 e executaram 0, 5 e -1 como OK(val=0, err=0). O comando hash isolado também retorna rc=0; não é gate de prova.

Foram testados todos os prefixos de 0 a 169 bytes da fonte de 170 bytes. Comprimentos 126 e 127 foram aceitos indevidamente; 169, que só remove a quebra de linha final, também foi aceito. Os demais foram rejeitados.

Localização: native/axiom_native.c, ax_parse_source aprox. linhas 831–833 copia POST vazio e incrementa n_post; verificador só rejeita n_post==0 perto das linhas 1374–1376. Contagem aceita sem validar expressão.

Correção: rejeitar POST vazio/truncado antes de incrementar contadores; regressar prefixos 126/127 e limites de PRE, BODY, RET e tokens. Reexecutar check, build e binários.

### AX-C-001 — P1 — manifesto do cache segue symlink na escrita

Efeito: quem puder plantar symlink no cache ativo pode fazer rebuild sobrescrever arquivo externo.

PoC em cache temporário: criar entrada válida com AxiomMerkleCache.build_verified; criar canário externo KEEP-ME; remover manifesto e apontá-lo por symlink para o canário; reconstruir. Resultado: cache_hit=False, manifesto continuou symlink e canário externo foi substituído por JSON com cache_key, nodes, policy_hash e MAC.

axiomc/merkle_cache.py lê com _read_bytes_nofollow perto da linha 120, mas rebuild abre manifest com open(man_p, "w") perto da linha 161, seguindo symlink. Teste separado para caminho .so substituiu o symlink pelo arquivo regular e deixou o alvo intacto.

Condição: requer capacidade de plantar/trocar symlink em cache_dir. Cache padrão é privado, modo 0700, reduzindo exposição local usual; escrita arbitrária é reproduzível em diretório compartilhado, permissões incorretas ou corrida.

Correção: escrita atômica sem seguir symlink, validação de diretório/componentes contra TOCTOU e repetição do canário externo.

### AX-H-001 — P1 — status público não reflete repositório

No site https://verticecyber.github.io/AXIOM-0/, fase 21 aparecia “Released, not started” e fases 22–25 “Planned”. docs/study/agents.html:39 dizia F24 não fechada; linha 44 dizia F24 não iniciada. README e REMEDIATION_STATUS_v0.9.0-alpha.md do commit auditado dizem fases 17–25 CLOSED_VERIFIED.

Correção: alinhar e publicar status aprovado; conferir a página após atualização. Esta auditoria não publicou mudanças.

### AX-H-002 — P2 — suite completa tem UNKNOWN_TIMEOUT intermitente

make test com Python limpo executou 297 testes em 338,278 s: 1 falha, 0 erros, 0 expected failures. Falhou test_03_taint_launder_smt_fail_closed_and_l0_bitflip em tests/test_adversarial_redteam.py:40: esperava REJECTED para produto não linear e recebeu UNKNOWN_TIMEOUT.

O mesmo teste isolado logo depois passou em 0,095 s. UNKNOWN_TIMEOUT é fail-closed; não houve falsa aceitação. O achado é instabilidade acumulada e não reprodução do status “297 OK”. Descoberta independente tests/adversarial passou 164 testes em 149,424 s.

Correção: diagnosticar instabilidade, repetir com ambiente registrado e atualizar alegação com resultado bruto reproduzível.

### AX-H-003 — P2 — playground detecta só uma forma de PRE impossível

docs/study/site.js:40 tem regex para mesma variável comparada como &gt; 0 e &lt; 0. No Chrome, x &gt; 0 AND x &lt; 0 gerou aviso. x &gt; 5 AND x &lt; 3 mostrou “Shape is complete. This page does not prove it. Proof runs in axiom check, with Z3.”

A página não declara PROVED e avisa que não faz prova, limitando risco; a promessa de detectar PRE impossível é mais ampla que a heurística.

Correção: ampliar detector ou restringir promessa; validar no Chrome.

## Resultados por área

### A — parser, semântica e SMT

POST falso, atom não suportado x =~ 0 e POST malformado foram rejeitados. Em contrapartida, os dois P0 são reproduzíveis e publicação aceitou programa sem POST. Python e C11 divergem para guards incompatíveis: PROVED versus rejeição fail-closed.

Parecer A: falha de soundness. PROVED do caminho Python não é confiável até correção.

### B — capacidades, taint, helpers e coleções

Quatro suítes Fase 20: 12, 12, 21 e 14 testes, 59 no total. Casos: tautologias GATE disfarçadas; Record &lt; e &gt;; limites simbólicos; teto de largura de declassificação; conf_floor por ADD/SEND/RECV; helpers de dois saltos e ordem superior; MAP, PAR_MAP, FILTER, FOLD; @cap concedida a si próprio; interseção ALLOW/DENY; Escalated e Union. Nenhuma divergência encontrada nas suítes.

Comparação gramática/opcodes: parser 58, _KNOWN_OPS 57; somente GBNF: nenhum; somente parser: RET, sintaxe de retorno e não opcode SSA. Gerador delega à análise estática. Evidência limitada, não cobertura total.

### C — blob, Merkle, assinatura, registry e linker

- Blob dourado: 440 bytes; SHA-256 a88034caad76c095895ecee9ef3ba2690e1345cddb35c166ae0ce0eb94597ee2; bytes idênticos ao manifesto.

- Truncamentos do blob de 0 a 439 bytes: todos rejeitados.

- 3.520 mutações de um bit: todas rejeitadas.

- Strings a b, ab, a,b, a:b, a#b, a%b, a|b e vazia: hashes h3 distintos.

- Troca de assinaturas entre dois pacotes: ambos fetches rejeitados.

- Signatários expirado, ainda não válido, recorder-only e revogado: rejeitados na publicação.

- Ciclo #a ↔ #b: CALL_GRAPH_CYCLE_CHECK.

- Importação de dois saltos testada com fechamento L0v3 hash-validamente semeado em registry temporário. Root/helper/deep receberam nomes #...__h3..., chamada do root escopada ao helper; x=0 retornou 3 apesar de #helper/#deep maliciosos locais.

- Publicação sintética de três nós + importação excedeu 80 s e foi interrompida. Linker passou isoladamente com fechamento semeado; não equivale ao fluxo ponta a ponta.

- index.json symlink foi seguido na leitura, mas publicação substituiu o link via os.replace e alvo externo não mudou; nenhum exploit demonstrado nesse caminho.

- AX-C-001 é a exceção confirmada no cache.

Parecer C: integridade, assinaturas e ciclos passaram nos cenários; manifesto inseguro e fluxo de três nós não validado ponta a ponta.

### D — compilador C11

Matrizes congeladas: subset nativo 17 + regressões P0 34 = 51, sem falhas. Perfis proibidos canônicos retornaram rc=2 nos comandos de veredito; hash isolado retorna rc=0 e não é gate. Grafias inválidas (@EDGE, sem @, concatenadas) rejeitadas. Linha 4096 aceita, 4097 rejeitada.

Fuzz C11 próprio, seed 0xA22B0A7, 2.000 vetores (1.000 check, 1.000 build): zero crash ASan/UBSan. Check: rc2=149, rc1=747, rc0=104. Build: rc1=587, rc2=158, rc0=255. O P0 foi encontrado fora da matriz e precisa virar regressão.

```
gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -o /tmp/axiom-native-asan
/tmp/axiom-native-asan check /tmp/prefix126.ax
/tmp/axiom-native-asan build /tmp/prefix126.ax --target x86_64 -o /tmp/prefix126
/tmp/prefix126 0
/tmp/prefix126 5
/tmp/prefix126 -1
```

### E — numérica e backends

Fase 23: 6 testes passaram: extremos Int64/negação mínima, VAL, DDIV/DMUL Decimal e divisor negativo, SHR lógico/shift inválido, aridade e x86.

Diferencial próprio: 500 casos, seed 0xE25C0FFEE — 300 aritmética core, 100 sistemas/shifts e 100 Decimal financeiro. Sem divergência fora do trap documentado de DDIV em Wasm. Wasm teve 1.005 traps quando intermediário a*10^S excedia Int64 embora quociente final exato coubesse; C11/x86/oráculo retornaram o valor. Nenhum valor Wasm incorreto observado nos casos comparados.

Geração AArch64 produziu ELF 13.396 bytes, código 13.276 bytes e 3.319 instruções, sem execução. qemu-aarch64, naga e nvcc ausentes; AArch64/GPU não validados por execução.

### F — transporte e fronteiras

Com PKI própria e TLS 1.3 em loopback: plaintext rejeitado; cliente válido aceito; ausência de certificado, CA errada e certificados cliente/servidor expirados rejeitados. UCAN expirado, audience errada e escopo incompatível rejeitados. DID did:Arch, did:arch1, did:arch , did:arch-ops com cap architect rejeitadas em axiom_graph_upsert e axiom_pkg_publish.

Sandbox rejeitou ../, caminho absoluto, symlink e sub/../../ sem arquivo externo. Rate limit 2: duas MSG_SUBMIT_FILL (17), depois duas MSG_ERROR (127) com RATE_LIMITED: dispatch rate exceeded; worker chamou duas vezes. Timeout de 0,5 s para cabeçalho parcial slowloris passou; replay/tape forgery passaram.

Fase 24: 14 testes em 19,205 s, com ResourceWarning SSLSocket. Persistência de leak de descritores não medida; nenhum leak confirmado. Somente loopback.

### G — avaliação empírica

Fase 25: 18 testes passaram em 15,653 s. Endpoint inalcançável/lixo não produz pass@k nem alegação empírica; ausência simulada de chaves pass; drift de primer; baselines executadas; adaptadores seed/primer/GBNF; gates held-out.

Sem endpoint, rustc, tiktoken ou LLM ao vivo, não houve baseline Rust, BPE ou avaliação online. Indisponibilidade foi declarada; não se observou métrica inventada. H01–H04 são públicos; avaliações cegas futuras precisam de tarefas não publicadas.

### H — documentação e alegações

- README.md:42 promete pós-condição universal e não vacuidade; contradito pelos P0 de A.

- REMEDIATION_STATUS_v0.9.0-alpha.md:15 declara “297 OK”; execução atual teve UNKNOWN_TIMEOUT.

- Site e agents.html atrasados (AX-H-001).

- Não foi localizada alegação “130+ fuzz vectors” nos arquivos públicos consultados.

- “116/116” aparece em material anterior qualificado como consistência interna, não superioridade universal. Rascunho tem TBD de Wave2 e pede preenchimento; nenhum TBD encontrado no paper final consultado, cuja alegação de teste passou.

- “Zero-GC” descreve arquitetura de arena e testes ASan/LSan; não prova ausência em todos os backends, especialmente AArch64/GPU não executados.

## Execuções registradas

```
cd /home/juan/work/AXIOM-0
python3.12 -m venv /tmp/axiom0-audit-81b0af45-20261214/venv
/tmp/axiom0-audit-81b0af45-20261214/venv/bin/pip install --require-hashes -r requirements.lock
make test PYTHON=/tmp/axiom0-audit-81b0af45-20261214/venv/bin/python
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 \\
UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1 \\
PYTHONDONTWRITEBYTECODE=1 /tmp/axiom0-audit-81b0af45-20261214/venv/bin/python -B \\
-m unittest discover -s tests/adversarial -p "test_*.py" -v
```

| Execução | Resultado |
| --- | --- |
| Subset nativo + matriz P0 | 51; 0 falhas |
| Fase 18 | 9; passou |
| Fase 19 | 9; passou |
| Fase 20 | 59 em quatro suítes; passou |
| Fase 21 | 15; passou |
| Fase 23 | 6; passou |
| Fase 24 | 14; passou, ResourceWarning |
| Fase 25 | 18; passou |
| tests/adversarial independente | 164; passou |
| make test completo | 297; 1 falha UNKNOWN_TIMEOUT |
| Fuzz C11 ASan/UBSan próprio | 2.000; zero crash |
| Mutações de 1 bit do blob | 3.520 rejeitadas |
| Diferencial aritmético próprio | 500; sem divergência fora trap Wasm |

As suítes por fase podem se sobrepor ao conjunto completo; não somar como testes únicos.

## Limites restantes

- qemu-aarch64, naga e nvcc indisponíveis: AArch64/GPU não executados.

- rustc, tiktoken e endpoint indisponíveis: sem baseline Rust, BPE ou avaliação LLM ao vivo.

- Rede somente em loopback.

- Publicação/importação sintética de três nós interrompida após &gt;80 s; linker testado separado com fechamento L0v3 semeado.

- Sem revisão cruzada por outra família de ferramenta.

- DDIV Wasm tem divergência conservadora documentada; nenhum valor errado observado nos casos testados.

- Fuzz e matrizes são amostras, não prova de ausência geral de defeitos.

## Correções necessárias antes da reavaliação

- P0 / SMT Python: exigir POST e retorno normal viável antes de PROVED; testar publicação.

- P0 / C11: rejeitar POST vazio e prefixos incompletos; regressar comprimentos 126/127 e executar check, build e binário.

- P1 / cache: proteger manifesto contra symlink/TOCTOU e repetir canário externo.

- P2 / suíte: diagnosticar timeout acumulado, repetir make test e atualizar status com resultado reproduzível.

- P1 / site: alinhar ao estado aprovado e confirmar leitura após publicação.

- P2 / playground: ampliar detector ou restringir promessa; validar no Chrome.

- Após mudanças, refazer revisão adversarial de A, C, D e H e regressões completas. Este relatório não autoriza merge ou publicação.

## Parecer final

O commit auditado tem defeitos reproduzíveis que permitem PROVED sem pós-condição ou execução normal viável, além de aceitação de truncamento C11 que produz binário constante. O estado não sustenta alegação confiável de prova universal nem promoção baseada apenas nos status atuais.

Resultados positivos em B, partes de C, E, F e G ficam limitados aos cenários registrados. O teste incompleto de três nós e os limites de backend estão explicitados. Nenhuma alteração de produção, publicação, merge ou commit foi feita.
