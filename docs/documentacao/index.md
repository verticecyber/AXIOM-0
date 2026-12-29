---
title: Documentação AXIOM-0
tier: archive
lang: pt
source: docs/documentacao/index.md
html: documentacao/index.html
---

# Documentação AXIOM-0

Intent as Contract. Proof as Compiler. Documentação completa da linguagem e do protocolo inter-agentes AXIOM-0, no padrão de manual de linguagem: comece aqui, referência, verificação, governança e o arquivo completo `AX-*`, indexado e pesquisável.

Status honesto, sem maquiagem

Fases 17–42 CLOSED_VERIFIED · Fase 43 IN_PROGRESS · Fase 44 PLANNED. O ledger completo de auditorias vive em Status e remediação. Ressalvas declaradas: uma falha operacional de latência de cache em WSL `/mnt/c` (`test_phase3`, 5,78ms vs teto de 5,0ms), workflows de CI ainda não ativados no caminho real, linhagem dos zips do Drive não verificável a partir do clone e ataque em runtime ao `.cache_secret` não executado.

## Como esta documentação está organizada

| Seção | O que contém | Selo predominante |
| --- | --- | --- |
| Comece aqui | Visão geral, quickstart, status, README, contribuição e segurança | normativo |
| Linguagem | ISA e gramática de cápsulas, dados algébricos, domínios numéricos e fuel, GBNF tipado | normativo |
| Exemplos práticos (30 casos executáveis) | Trinta casos de uso reais verificados pela CLI completa, um por ponto da linguagem | normativo |
| Referência da linguagem e ISA | Spec semântica v0.9 vigente, primer, gramática GBNF e especificações `AX-*` | normativo / histórico |
| Verificação formal | Modelo de segurança, QF_BV bit-preciso, multi-teoria/CEGIS, evals e benchmarks | normativo + evidência |
| Taint & Capabilities | Trilha completa da Fase 20: relatórios das rodadas 1–4, prompts de re-auditoria e veredito externo | evidência |
| Runtime e backends | Backends, FFI/Wasm, async/streams, registry/net/replay, swarm e lens | normativo |
| Agentes: MCP, LSP e protocolo | Interface para agentes, notas operacionais e `llms.txt` | normativo |
| Governança e auditoria | `AX-GOV-001`, ADRs, manifesto, paper e auditoria adversarial da v2.0.0 | governança / evidência |
| Projeto e roadmap | Plano mestre, blueprint do site e workflows de CI | plano |
| Arquivo completo AX-* | Todos os documentos e artefatos do projeto, indexados por fonte | todos os selos |

## Selos de cada página

- normativo — spec e documentação vigente da `0.9.0-alpha`.

- evidência — relatório, veredito, prompt de re-auditoria ou artefato de uma fase; vale pelo que foi executado e declarado.

- histórico — baseline v2.0.0 quarentenada — documento anterior ao rebaixamento; claims não são o estado atual e a página traz o aviso.

- plano — roadmap, blueprint, ADR ou manifesto; intenção registrada, não capacidade entregue.

Superfícies: `/study/` (em inglês, na raiz do Pages) é a rota canônica do manual para agentes; esta árvore `/documentacao/` é o arquivo completo em português, gerado dos mesmos fontes. O status canônico por fase (versão, commit, data, estado) vive em `REMEDIATION_STATUS_v0.9.0-alpha.md`; a faixa compacta de cada página aponta para ele. Sem playground hospedado que prove, sem pacote estável publicado e sem I/O geral — limites declarados na página de status do estudo.

Cada página declara a fonte no repositório. Nada existe só no site: a documentação é gerada dos arquivos do repo por `scripts/build_documentacao.py` (266 páginas). Enquanto os workflows de CI não estão ativos, o HTML gerado é commitado em `docs/documentacao/` como fallback do GitHub Pages (branch `main`, pasta `/docs`); com Actions ativo, o build passa a ser no CI e o HTML commitado pode sair. Busca no topo indexa todas as páginas, exceto patches e logs brutos do arquivo, que ficam fora do índice de propósito e acessíveis pelo índice completo.
