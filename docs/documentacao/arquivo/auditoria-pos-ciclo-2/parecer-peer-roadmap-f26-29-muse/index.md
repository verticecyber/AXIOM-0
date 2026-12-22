---
title: Parecer peer — Roadmap AXIOM-0 Fases 26–29
tier: archive
lang: pt
source: docs/project/auditoria-pos-ciclo-2/PARECER_PEER_ROADMAP_F26-29_MUSE.md
html: documentacao/arquivo/auditoria-pos-ciclo-2/parecer-peer-roadmap-f26-29-muse/index.html
---

# Parecer peer — Roadmap AXIOM-0 Fases 26–29

Data: 14/12/2026 Baseline examinado: branch `main`, commit `01dd067afbc28c9332992a17ac9b39a5ee5a38b0` sobre `cf26092` Veredito: APROVADO COM RESSALVAS condicionantes. O desenho está certo e pode ser aprovado pelo dono; três emendas baratas devem entrar num commit de ajuste antes de abrir a Fase 26. Nenhum bloqueador de desenho. Nada editado/commitado nesta análise; cópia limpa, execução com autorização do dono.

Fases novas PLANNED: 26 AX-TIER-FIDELITY (F-01, F-03, N-01–N-04), 27 AX-FUZZ-PROPERTY (F-02), 28 AX-FIRST-CONTACT (F-04, F-05, F-07, F-08), 29 AX-DIAGNOSTICS (F-06). F-09 em backlog. Ciclo v0.10 renumerado de 26–28 para 30–32.

## O que está certo

- Cobertura sem dissolução: F-01, F-03, N-01–N-04 → 26; F-02 → 27; F-04, F-05, F-07, F-08 → 28; F-06 → 29; F-09 backlog. Nenhum achado sumiu, nenhum guarda-chuva. Fora de escopo declarado com justificativa em cada fase (runtime sem POST fora da 27 por decisão de produto; completion fora da 29; v1.0 é a 30, não a 28).

- Critérios de aceite executáveis de verdade nas fases 26 e 27: status exato por superfície, controle SMT, PoC nomeado, regressões exigidas, matriz + suíte completa verdes. Não é promessa vaga.

- Gate como regra, não intenção: cada fase nasce PLANNED, entrega no máximo `READY_FOR_REAUDIT`, `CLOSED_VERIFIED` só após re-auditoria externa reexecutar os PoCs, PROVED e compostos reservados a SMT, abertura da 26 condicionada à aprovação do dono. Escrito no PLAN §9/§10 e na nota do GOV.

- F-09 bem mapeado: backlog sem fase, casas futuras 30/31/32 (que já têm especificação detalhada no ADR-002.3–002.7, não é gaveta vaga), sem data, abertura exige métricas do AX-EVAL-PROTO-001, sem duplicar o OLHAR_DE_USUARIO_IA.

- Renumeração nas fontes consistente: PLAN §11/§12 e decisões do ADR-002 renumerados com tags e entregáveis atualizados, nota + mapa 26→30/27→31/28→32, changelogs históricos preservados como registro. Conflito declarado em vez de escondido — comportamento correto.

## Ressalvas condicionantes (emenda antes de abrir a 26)

- A regra "PROVED reservado a SMT" não cobre todo o código — e já há violação fora do escopo da 26. Executei: `synthesize_program_cegis` numa cápsula sem holes e com POST falso (`OUT >= 100`, identidade) retorna `SYNTHESIZED_PROVED` só com análise estática, sem SMT (`axiomc/synth.py:184`). E `swarm.py:126-129` / `net_swarm.py:552-560` registram tentativa como `PROVED`/`ALL_GATES_PROVED` a partir de `is_accepted_verdict`, que aceita tier fraco. A Fase 26 lista arquivos fechados (mcp/graph/smt_verifier-equiv/registry/lsp) — synth e swarm ficam fora, e o aceite não exige varredura. Emenda: aceite da 26 ganha grep em todo `axiomc/` por status contendo `PROVED`, cada um ou SMT-gated ou renomeado, com `synth.py`/`swarm.py`/`net_swarm.py` nomeados no escopo.

- Renumeração incompleta em docs vivos. Sobraram referências antigas fora de changelog: PLAN linha 231 ("as Fases 26 a 28 constroem a Camada Cognitiva"), GOV linha 138 (tabela de registro: "FASES 26–28 CONGELADAS"), ADR-002 linha 10 (cabeçalho de evidência). Pior: `docs/documentacao/` gerado continua inteiro na numeração antiga (páginas do PLAN/ADR/GOV servidas no Pages mostram v0.10 como 26–28 e não conhecem as fases novas) — mesma classe do P1 de site atrasado da auditoria Luna. README e REMEDIATION_STATUS também silenciam sobre 26–29 PLANNED. Emenda: corrigir as três linhas, regenerar a documentação ou declarar o atraso, e decidir explicitamente se README/status listam as PLANNED.

- Dependência para a frente entre 26 e 27. O aceite F-01 da 26 exige campo `properties_checked`, que só é definido na 27. Ou a 26 define o campo, ou o aceite move para a 27. Do jeito que está, o executor da 26 inventa semântica que a 27 pode contradizer.

## Ordem 26 → 27: defensável, com custo declarado

O Ember justificou: aceite de registry da 27 usa o status qualificado da 26; PoCs da 26 usam fuzz-com-propriedade para não depender da 27. Coerente. O custo: durante toda a Fase 26, fuzz sem propriedade continua `FUZZ_BOUNDED_5K_OK` aceito e publicável (só deixa de ser chamado PROVED). Inverter mataria o tier vácuo primeiro, que é o defeito mais grave dos dois, ao preço de reabrir o status de publicação na 26. Não é bloqueador; é escolha que o dono deve fazer sabendo do custo. Recomendação: manter a ordem, mas puxar para a 26 um item mínimo da 27 — recusar publicação de fuzz sem propriedade — já que N-03 mexe no ato de publicar de qualquer forma.

## Vaguezas menores (não condicionantes)

- Fase 28: "exemplos de domínio" sem lista fechada e F-08 com aceite "página de entrada com o mapa" sem dizer qual página. Grep de registradores é executável, mas o conjunto auditado fica a critério do executor.

- Fase 29: code actions "além do REPAIR_HOLE para ao menos as classes priorizadas" não nomeia nenhuma ação. Aceite de spans está bom; o de ações é promessa.

- Nomes novos com "ex.:" (`EQUIV_FUZZ_BOUNDED`, `PUBLISHED_*`) não congelados — aceitável, o aceite continua falsificável, mas a re-auditoria não pode aceitar renomeação que esconda tier.

- Aceite da 26 não testa agregado misto (SMT + runtime na mesma chamada), só cápsula fraca isolada e controle SMT; e o escopo cita tools de build do MCP sem aceite correspondente.

- O `ResourceWarning` de socket TLS da análise Luna (§6) não foi mapeado para fase nem backlog. Menor, mas deveria estar declarado em algum lugar.

## Amostra executada (confiança zero)

- F-02 confirmado exato: fuzz sem propriedade, PRE ampla ⇒ `FUZZ_BOUNDED_5K_OK`, `obligations_checked=5000`, `tests_passed=0`.

- N-02 confirmado exato: equivalência de dois nós `FUZZ_BOUNDED` com POST ⇒ `EQUIV_PROVED` / `FUZZ_BOUNDED_5K` (nomes com `#`; sem `#` retorna REJECTED por alvo desconhecido — detalhe de API que o aceite da 26 deveria fixar).

- Novo, fora dos relatórios: `SYNTHESIZED_PROVED` com POST falso, acima.

## Resumo para o dono

Aprova o roadmap, manda a emenda das três ressalvas (varredura PROVED, renumeração residual + docs gerados, `properties_checked`), decide a ordem 26/27 sabendo do custo, e aí a Fase 26 abre.
