# AXIOM-0 — Blueprint do site (GitHub Pages) + documentação + playground

> **Estado (atualizado em 2026-12-13):** Pages ATIVO (branch `main`,
> pasta `/docs`) com a landing minimalista/sóbria/séria em
> `docs/index.html`, e documentação completa navegável em
> `https://verticecyber.github.io/AXIOM-0/documentacao/`, gerada por
> `scripts/build_documentacao.py` (MkDocs Material, build `--strict`,
> HTML commitado em `docs/documentacao/` como fallback enquanto os
> workflows não estão ativos). Playground P2/P3 e deploy via Actions
> seguem como plano abaixo.
>
> **Status honesto do projeto (vale para todo o site, 2026-12-22):** Fases 17–37 CLOSED_VERIFIED.
> A Fase 26 foi fechada após reauditoria independente do
> HEAD 72d9a2960f06ae21e040cca13798c457bb50283f; parecer: docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md. A Fase 27 foi fechada após reauditoria peer independente do HEAD 24abd7e95567764ebd880d17c78b354cded1df7a; parecer: docs/project/auditoria-fase27/AX-PHASE27-002_VEREDITO_PEER_R1.md. A Fase 28 foi fechada após reauditoria peer independente do HEAD 7338103d46ce3e9a419f85e536a15f20e19a4bd5; parecer: docs/project/auditoria-fase28/AX-PHASE28-002_VEREDITO_PEER_R1.md. A Fase 29 foi fechada após reauditoria peer independente do HEAD c9be9b4fdf2b80882329795c46de15c5adcaf06f; parecer: docs/project/auditoria-fase29/AX-PHASE29-002_VEREDITO_PEER_R1.md. A Fase 30 foi fechada após reauditoria peer independente do HEAD 1ed7f85ea11072268841b601761b01b628e9ef79; parecer: docs/project/auditoria-fase30/AX-PHASE30-002_VEREDITO_PEER_R1.md. A Fase 31 foi fechada após reauditoria peer independente do HEAD 6164fcd74b519910e2fab93360af87148f65d949; parecer: docs/project/auditoria-fase31/AX-PHASE31-002_VEREDITO_PEER_R1.md. A Fase 32 foi fechada após reauditoria peer independente R2 do HEAD `69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2` (AX-NEGOTIATE; parecer: docs/project/auditoria-fase32/AX-PHASE32-002_VEREDITO_PEER_R2.md): máquina `!AXIOM-MSG v0.3` in-process, canal autenticado modelado por `authenticated_channel=True`; transporte mTLS real fora do escopo da Fase 32. A Fase 33 foi fechada após reauditoria peer independente R2 do HEAD `4c30ed3b29c379fe2e4a260eaf70d7a9e136939d` (AX-TRANSPORT-REAL; parecer: docs/project/auditoria-fase33/AX-PHASE33-002_VEREDITO_PEER_R2.md): mTLS real com binding por fingerprint vinculado ao DID via `verify_peer_binding` e cliente MCP subprocesso real. A Fase 34 foi fechada após reauditoria peer independente R1 do HEAD `5c2fda961913719a1f7f291a340bd925374d3794` (AX-NEGOTIATE-MP; parecer: docs/project/auditoria-fase34/AX-PHASE34-002_VEREDITO_PEER_R1.md): negociação entre processos separados sobre mTLS real via `axiom negotiate`, sem garantia de freshness cross-session declarada. A Fase 35 foi fechada após reauditoria peer independente R2 do HEAD `348685d2d677a27aefa08cad8809c21df12c159e` (AX-DOC-EXAMPLES; parecer: docs/project/auditoria-fase35/AX-PHASE35-002_VEREDITO_PEER_R2.md): documentação completa e trinta casos de uso reais executáveis verificados pela CLI completa, com seção “Exemplos práticos” no site. A Fase 36 foi fechada após reauditoria peer independente R2 do HEAD `87422bc9f3132019be34397a1f5dee6047ceef29` (AX-SITE-TRUTH-AND-AI-FIRST; parecer: docs/project/auditoria-fase36/AX-PHASE36-002_VEREDITO_PEER_R2.md), sem correção obrigatória: verdade única no site live, faixa compacta, busca corrigida, lexer `.ax` e AI-only gerado, com o deploy no Pages declarado não verificado. A Fase 37 foi fechada após reauditoria peer independente R2 do HEAD `59123bd4b9cef034b3802cd131a22e59484b53bf` (AX-AGENT-MODE; parecer: docs/project/auditoria-fase37/AX-PHASE37-003_VEREDITO_PEER_R2.md), com a correção obrigatória do `AGENTS.md` aplicada na promoção. Fase 38 segue PLANNED.
> Nenhuma página pode tratar zero-trust, PROVED ou paridade de backends
> como fato além do veredito da fase que os registrou.

## 1. Objetivo e público

Um site público em `https://verticecyber.github.io/AXIOM-0/` que sirva,
ao mesmo tempo:

1. **Humanos avaliando o projeto** — o que é, o que já foi provado, o que
   ainda não, como rodar, como auditar.
2. **Agentes de IA** — o cliente primário do AXIOM-0 (FUBU). O site é também
   uma interface legível por máquina: `llms.txt` na raiz, páginas com
   estrutura previsível, exemplos copiáveis, status em texto puro.
3. **Auditores externos** — trilha completa de governança: plano, relatórios
   de fase, auditoria adversarial, prompts de re-auditoria e vereditos,
   sem maquiagem.

### Princípios

- **Honestidade de status é feature, não disclaimer.** Toda página que
  menciona uma capacidade mostra o gate que a sustenta (fase + estado).
  Capacidade sem gate fechado aparece como "em remediação" ou "planejado".
- **Docs como fonte única no repo.** O site é gerado a partir dos arquivos
  do repositório (`docs/`, `docs/project/`, `spec/`). Nada de conteúdo que
  só exista no site: se não está no repo, não está no site.
- **FUBU — For Us, By Us.** A documentação é escrita para agentes primeiro
  (contratos, exemplos executáveis, IDs estáveis AX-*) e legível por
  humanos sem tradução.
- **Zero custo de operação.** GitHub Pages + build estático. Sem backend,
  sem analytics invasivo, sem dependência de serviço pago.

## 2. Arquitetura

### Estado atual (2026-12-13)

- `docs/index.html` — landing estática com playground estrutural
  (valida forma da cápsula no browser, nunca emite `PROVED`).
- `docs/*.md` — 17 páginas de documentação técnica + `docs/index.md`.
- `docs/project/` — 82 arquivos de documentação completa exportada do Drive
  (governança, plano, specs AX-*, relatórios, auditoria, prompts) com
  índice em `docs/project/README.md`.
- `mkdocs.yml` — configuração MkDocs Material já presente, com navegação
  das páginas técnicas.
- `.github/workflows/docs.yml` — workflow de docs existe no repo local,
  mas **não está ativo no caminho real**: o GitHub App não tem permissão
  `workflows` (403). O conteúdo está em
  `docs/project/ci-workflows/docs.yml.txt` para o mantenedor ativar.
- GitHub Pages **ativo** desde 2026-12-13 (branch `main`, pasta
  `/docs`); landing e documentação completa no ar. HTML dos docs é
  gerado localmente e commitado em `docs/documentacao/` como fallback
  até os workflows serem ativados — trade-off declarado, não escondido.

### Rota recomendada: MkDocs Material + GitHub Actions (com fallback)

| Rota | Prós | Contras |
| :--- | :--- | :--- |
| **A. Pages direto de `/docs` (branch)** | Zero build; funciona hoje só ativando Pages; `index.html` atual vai ao ar como está | Markdown vira página só via Jekyll (tema pobre, sem busca decente); `docs/project/` fica cru; navegação manual |
| **B. MkDocs Material via Actions (recomendada)** | Busca, navegação, tema escuro, código copiável, `llms.txt` gerado; usa o `mkdocs.yml` que já existe; deploy reproduzível | Depende de o mantenedor ativar workflows + Pages com source "GitHub Actions" |
| **C. Gerador customizado** | Controle total | Custo de manutenção sem ganho real nesta fase — **não fazer** |

**Decisão do blueprint:** rota **B** como alvo, rota **A** como fallback
imediato (ativar Pages de `/docs` já coloca a landing no ar enquanto os
workflows não são ativados; migrar depois trocando a source do Pages).

### Estrutura de URLs (alvo)

```text
/                              landing (hero, status, playground embutido)
/docs/                         documentação técnica (MkDocs)
/docs/quickstart/              primeiros passos
/docs/language/                referência da linguagem e ISA
/docs/verification/            verificação formal QF_BV, tiers de veredito
/docs/taint-capabilities/      taint, GATE, políticas @cap (Fase 20)
/docs/governance/              plano, governança, auditoria, vereditos
/docs/reference/               spec normativa, primer, GBNF
/docs/project/                 arquivo completo AX-* (histórico + normativo)
/playground/                   playground (ver seção 4)
/llms.txt                      índice para agentes
```

Regras: URL estável por página; renomear página exige redirect
(`mkdocs-redirects`) ou nota no changelog; IDs AX-* aparecem na URL ou no
título para citação estável por agentes.

### Deploy

1. **Agora (fallback):** Settings → Pages → Deploy from a branch →
   `main` / `/docs`. Landing atual no ar sem build.
2. **Alvo:** mantenedor copia `docs/project/ci-workflows/*.yml.txt` para
   `.github/workflows/` (sem `.txt`), commita com a própria conta; Pages
   source vira "GitHub Actions"; `docs.yml` builda o MkDocs e publica.
3. Build deve falhar em link quebrado (`mkdocs build --strict`) — link
   morto em doc de auditoria é defeito, não detalhe.

## 3. Mapa de conteúdo

### Seções e fontes

| Seção do site | Fontes no repo | Natureza |
| :--- | :--- | :--- |
| Comece aqui | `README.md`, `docs/quickstart.md`, `docs/index.md` | Normativo/atual |
| Linguagem | `docs/isa-reference.md`, `spec/SPEC_v0.9_Semantic_Draft.md`, `spec/AXIOM_PRIMER.txt`, `spec/axiom0_v0.1.gbnf` | Normativo |
| Verificação formal | `docs/security.md`, relatórios F19 em `docs/project/03_*` | Normativo + evidência |
| Taint & Capabilities | `docs/project/auditoria-fase20/*`, relatórios F20, `examples/operator_policy.py`, `examples/policy.axpolicy.json` | Evidência — Fase 20 `CLOSED_VERIFIED` (r4), trilha completa visível |
| Backends & runtime | `docs/autonomous-multi-backend.md`, `docs/ffi-and-wasm.md`, `docs/numeric-and-fuel.md`, `docs/async-streams-persist.md` | Maturidade por alvo (tabela do README) |
| MCP/LSP & agentes | `docs/mcp-lsp-query.md`, `AGENTS.md`, `llms.txt` | Normativo |
| Governança e auditoria | `docs/project/00_Governanca_e_Auditoria/*`, `docs/project/auditoria-adversarial/*`, `REMEDIATION_STATUS_v0.9.0-alpha.md` | Evidência; vereditos literais |
| Projeto / roadmap | `docs/project/01_Planejamento_e_Roadmap/*` (AX-PLAN-001/002), `AX-MAN-001(-EN)`, `AX-PAPER-001` | Plano e manifesto |
| Arquivo completo | `docs/project/` inteiro (82 arquivos) com índice | Histórico + normativo, rotulado por arquivo |

### Normativo vs. histórico

- Todo documento AX-* ganha um selo no topo da página gerada:
  `normativo` (spec vigente), `evidência` (relatório/veredito de fase),
  `histórico` (baseline quarentenada, drafts v2.0.0) ou `plano`.
- Documentos da baseline v2.0.0 quarentenada **nunca** aparecem sem o selo
  de quarentena e link para a auditoria que os rebaixou. Claim antiga sem
  contexto é o defeito que a Fase 17 existiu para matar.
- A página de status é gerada de uma fonte única
  (`REMEDIATION_STATUS_v0.9.0-alpha.md` + tabela do README): um lugar para
  atualizar quando um veredito chegar, site inteiro consistente.

### Busca, idiomas, versionamento

- **Busca:** busca nativa do MkDocs Material (client-side, sem serviço).
- **PT/EN:** o repo já mistura os dois (técnico em EN, governança em PT,
  `AX-MAN-001-EN` existe). Curto prazo: declarar o idioma por página e
  manter; médio prazo: `mkdocs-static-i18n` só para Comece aqui +
  Linguagem. Não traduzir arquivo histórico.
- **Versionamento:** por fase/gate, não por release semântica ainda.
  Snapshot do site a cada fechamento de fase (`mike` ou tag + artefato),
  para auditor citar o estado exato que re-auditou.

## 4. Playground

Evolução do validador estrutural que já vive em `docs/index.html`.
Regra de ouro, em todas as fases: **o playground nunca emite `PROVED`
sem prova real executada**; tiers fracos usam as palavras fracas
(`STRUCTURE_OK`, `FUZZ_BOUNDED`, `RUNTIME_CHECKED`), nunca a forte.

### Fase P1 — Validador de cápsula + exemplos guiados (client-side puro)

- Editor com destaque de sintaxe leve, validação estrutural em JS
  (cabeçalho, `IN/OUT/CAPS/BUDGET`, `PRE/POST`, registradores SSA nomeados,
  operandos balanceados) com erros estruturados e localizados.
- Exemplos pré-carregados ligados aos docs: cápsula válida, PRE
  contraditória (prova vácua rejeitada), overflow de borda, GATE com
  tautologia (não desclassifica), abstenção tipada `Escalated`.
- Compartilhamento por URL (`#c=` com a cápsula comprimida em base64url),
  sem servidor.
- Critério de aceite: os exemplos produzem exatamente os vereditos
  declarados; nenhum caminho de UI mostra `PROVED`.

### Fase P2 — Parser/AST reais no browser (Pyodide ou WASM)

- Rodar o parser e o analisador estático reais do `axiomc` no browser:
  Pyodide (Python→WASM) carregando o pacote, ou build WASM dedicado.
  Decisão por medição: tamanho do payload, tempo de boot, fidelidade.
- Saída: AST navegável, diagnósticos idênticos aos do CLI, GBNF escopado
  gerado para a cápsula.
- Sandboxing: sem `eval` de código do usuário fora do interpretador
  isolado; limites duros de tamanho de entrada (ex.: 64 KiB), tempo de
  execução e memória; tudo client-side, nada sai do browser.
- Critério de aceite: mesma entrada → mesmos diagnósticos que
  `axiom check` local, numa matriz de casos compartilhada com os testes.

### Fase P3 — Verificação Z3 no browser (se viável, com limites honestos)

- Z3 via WASM (`z3-solver` web build) para obrigações QF_BV pequenas:
  `PROVED` só quando o solver real disser `unsat` na negação, com
  checagem de satisfiabilidade/não-vacuidade igual à do toolchain.
- Timeout fail-closed (`UNKNOWN_TIMEOUT`), teto de complexidade declarado
  na UI; acima do teto, o playground diz "rode local" e entrega o comando.
- Critério de aceite: nenhum `PROVED` sem `unsat` real; casos da matriz
  adversarial P0 reproduzem o veredito do toolchain ou declaram limite.

### Transversal

- Acessibilidade: teclado completo, contraste AA, `prefers-reduced-motion`,
  funciona em mobile (editor empilha, exemplos primeiro).
- Cada exemplo linka para a página de doc que explica o conceito e para o
  teste adversarial correspondente no repo.
- Sem contas, sem telemetria de conteúdo, sem upload de cápsulas.

## 5. Design e identidade

- Assets existentes: `docs/assets/banner.svg`, `gate-taint.svg`,
  `merkle-dag.svg` (SVG, versionados). Binários (logo/banner JPG/PNG)
  ficam fora do repo até upload manual do mantenedor; o site não pode
  depender deles.
- **Direção de design (mantenedor, 2026-12-13): minimalista, sóbrio,
  sério.** Princípio do site e do playground, condizente com verificação
  formal e governança adversarial: paleta contida, tipografia limpa do
  sistema, muito respiro, linhas finas em vez de painéis chamativos, sem
  neon, sem gradiente espalhafatoso, sem textura decorativa competindo
  com o texto. Banner/diagramas SVG podem existir, subordinados ao
  conteúdo. A landing foi ajustada nessa direção junto do status da
  rodada 4 da Fase 20; qualquer tema (claro ou escuro) segue o mesmo
  princípio de contenção.
- Componentes: selo de status por fase, caixa de veredito, bloco de
  cápsula copiável, tabela de maturidade de backends, linha do tempo de
  auditoria (rodadas e vereditos).
- SEO/social: meta description e Open Graph em todas as páginas;
  `banner.png` 1280×640 como social preview (upload manual do mantenedor
  em Settings → General → Social preview); `llms.txt` atualizado a cada
  fase do site.

## 6. Fases de execução

| Fase | Entrega | Depende de | Critério de aceite |
| :--- | :--- | :--- | :--- |
| S0 | Pages no ar com a landing atual (rota A) | Mantenedor ativar Pages (`main`/`/docs`) | ✅ Feito em 2026-12-13 — URL pública no ar com status honesto |
| S1 | MkDocs buildando local e em CI; nav completa incl. `docs/project/` rotulado; link-check `--strict` | Workflows ativados pelo mantenedor | ✅ Build local `--strict` feito (`scripts/build_documentacao.py`, docs em `/documentacao/`); CI pendente de workflows |
| S2 | Deploy via Actions (rota B) + busca + `llms.txt` gerado | S1 + Pages source = Actions | Push em `main` publica; busca encontra AX-PLAN-001 e o prompt r3 |
| S3 | Playground P1 (validador + exemplos + share por URL) | S0 ou S2 | Exemplos com vereditos declarados; nenhum `PROVED` na UI |
| S4 | Página de status gerada de fonte única + linha do tempo de auditoria | S1 | Um arquivo atualizado muda README e site juntos |
| S5 | Playground P2 (parser/AST reais) | S3 + medição Pyodide/WASM | Diagnósticos iguais aos do CLI na matriz compartilhada |
| S6 | Playground P3 (Z3 WASM) — só se viável | S5 | `PROVED` apenas com `unsat` real; timeout fail-closed |
| S7 | i18n PT/EN das seções principais + snapshots por fase | S2 | Comece aqui e Linguagem nos dois idiomas; snapshot citável por gate |

Cada fase é executável por agente local ou por Muse a partir deste
blueprint + repo clonado, sem contexto externo. Quem implementa uma fase
do site não declara o próprio aceite: critério conferido contra a URL
pública e o build.

## 7. Riscos e o que NÃO fazer agora

- **Não** construir gerador customizado, backend, contas ou comentários.
- **Não** publicar claim de capacidade sem gate (zero-trust, paridade,
  "production-ready") — nem em meta tag, nem em alt text.
- **Não** esconder as reprovações: rodadas 1–2 e os bypasses são parte do
  site, linkados da página de status.
- **Não** depender de asset binário que o conector não sobe; SVG primeiro.
- **Não** traduzir o arquivo histórico; traduzir só a superfície atual.
- Risco: MkDocs renderizar os 82 docs AX-* com tabelas/links internos do
  Drive quebrados — mitigação: build `--strict` + selo de arquivo, e
  correção de links na fonte, nunca no HTML gerado.
- Risco: playground P2/P3 pesado demais para mobile — mitigação: carregar
  sob demanda, declarar tamanho, manter P1 como caminho leve permanente.

## 8. Checklist do dono (estado verificado em 2026-12-13, pós-fechamento da Fase 20)

| Item | Estado verificado | Ação |
| :--- | :--- | :--- |
| GitHub Pages | ✅ Ativo (`main` / `/docs`); landing + documentação completa no ar | Nada — migração para Actions quando workflows forem ativados |
| About: descrição | ❌ Vazia (busca do conector não retorna descrição) | Colar a descrição preparada (ver README/checklist entregue) |
| About: topics | ❌ Nenhum visível | Adicionar topics preparados |
| Social preview | ❌ Sem `banner.png` (conector não sobe binário) | Upload manual em Settings → General |
| Workflows de CI/docs | ❌ Não ativos no caminho real (App sem permissão `workflows`, 403) | Copiar `docs/project/ci-workflows/*.yml.txt` → `.github/workflows/` e commitar com a própria conta |
| Validação Fase 20 | ✅ Rodada 4 aprovada por re-auditoria externa; Fase 20 `CLOSED_VERIFIED` em 13/12/2026. Fases 21–25 fecharam depois; Fase 26 foi fechada por reauditoria independente R15 em 2026-12-17 sobre 72d9a2960f06ae21e040cca13798c457bb50283f; Fase 27 foi fechada por reauditoria peer R1 sobre 24abd7e95567764ebd880d17c78b354cded1df7a; Fase 28 foi fechada por reauditoria peer R1 sobre 7338103d46ce3e9a419f85e536a15f20e19a4bd5; Fase 29 foi fechada por reauditoria peer R1 sobre c9be9b4fdf2b80882329795c46de15c5adcaf06f; Fase 30 foi fechada por reauditoria peer R1 sobre 1ed7f85ea11072268841b601761b01b628e9ef79; Fase 31 foi fechada por reauditoria peer R1 sobre 6164fcd74b519910e2fab93360af87148f65d949; Fase 32 fechada por reauditoria peer independente R2 sobre 69a8cb897cadc1cbb953341dbe4f6f2dbd954cf2 (`!AXIOM-MSG v0.3` in-process, `authenticated_channel=True` modelado; mTLS real fora do escopo); Fase 33 fechada por reauditoria peer independente R2 sobre 4c30ed3b29c379fe2e4a260eaf70d7a9e136939d; Fase 34 fechada por reauditoria peer independente R1 sobre 5c2fda961913719a1f7f291a340bd925374d3794; Fase 35 fechada por reauditoria peer independente R2 sobre 348685d2d677a27aefa08cad8809c21df12c159e; Fase 36 fechada por reauditoria peer independente R2 sobre 87422bc9f3132019be34397a1f5dee6047ceef29 (sem correção obrigatória) | Não reabrir a Fase 21 |
