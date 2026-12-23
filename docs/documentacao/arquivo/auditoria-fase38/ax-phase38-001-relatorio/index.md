---
title: F38 — relatório de execução
tier: archive
lang: pt
source: docs/project/auditoria-fase38/AX-PHASE38-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase38/ax-phase38-001-relatorio/index.html
---

# F38 — relatório de execução

Estado do candidato: CLOSED_VERIFIED nesta publicação (peer R4/R5 sobre o candidato `c15ddfd0`, publicado byte-idêntico como `5b2c4083` na main). Sonda fria real, CI remoto verde (run 51333307421) e Pages do candidato (10/10, hashes iguais) foram observados antes da promoção; BF38-PEER-01 corrigido regenerando sobre a história vigente. Não declarar READY_FOR_REAUDIT ou CLOSED_VERIFIED enquanto houver gate obrigatório pendente.

## Origem e ambiente

- Base: 07f1678db645e735ce64627db84162d0efb3bc7e. Worktree f38/exec retomado em ac92f8f90593eabf3a83ed54a5427a3b3fd8e0c6, seguido pelo commit parcial 7d79c783f4d7aecf78780bb96c8e7d13d4cad4fd e pelas alterações da execução atual. A autorização consta em AX-PHASE38-000_ABERTURA.md. O Terra 6.1 interrompeu por limite de uso, conforme o prompt de retomada.

- Linux x86_64; gcc 15.2.0; CPython 3.11.14 e 3.12.12; Node v22.20.0. Locks específicos requirements-f38-linux-x86_64-py311.lock e requirements-f38-linux-x86_64-py312.lock. Os logs abaixo foram sanitizados para substituir o diretório pessoal por /home/operator/.

- A página Quickstart histórica executa e documenta o pin fc2d7e128b4e4f55d87d07bb8e231e7b2a772811; ele não é o candidato F38. O piso atual é 3.11. As receitas de F38 usam os locks da fase.

## Matriz dos gates

| Gate | Ambiente e revisão | Positivo / contraprova | Observado e evidência | Estado |
| --- | --- | --- | --- | --- |
| G38-INSTALL | Linux x86_64, 3.11.14 e 3.12.12, árvore candidata baseada em 7d79c783 | Venvs novos, instalação por hashes, pip check, primer, check e MCP; wheel em 3.10 | Ambos os ambientes limpos passaram. 3.10.19 recusou wheel sem índice/dependências por Requires-Python &gt;=3.11; SHA-256 665979197cdf3b6fec7a5a5391da28a17181d46d008fe109735dc0a3a331f00f. Ver evidencias/instalacoes-limpas.log e recusa-python310.log. | Local PASS |
| G38-CI | 3.11/3.12 local; GitHub remoto | Smoke em ambos; full em 3.12 | Smoke passou em ambos; full após correção: 9 testes F38, make test com 510 e 377 testes OK, sem skips de unittest. Workflow versionado não é execução remota. Logs smoke-py311.log, smoke-py312.log e full-py312-reteste.log. | Local PASS; runner remoto pendente |
| G38-SITE | Site gerado localmente em 3.12, árvore candidata | 13 capítulos, documentos normativos, rotas e contraprovas | Gate estrutural comparou 42 documentos, 2.338 elementos, sem divergência; POST removida, comparador e célula adulterados e destino ausente foram recusados. F36/F37/F26 e dois builds estritos executados; detalhes abaixo. | Local PASS; Pages candidato pendente |
| G38-PILOTOS | C11 local, Python 3.12 | Duas provas e fixtures; POST falsa em cada cápsula | Driver e suíte F38 passaram. As mutações temporárias foram recusadas em POST com testemunhas, não por sintaxe: evidencias/contraprovas-post.log. PROVED cobre cada cápsula sob sua PRE, não o loop Python ou efeitos. | Local PASS |
| G38-BASELINE | Fixture local, não agente frio | Prova e execução 7→30; POST falsa e reparo; recibos inválidos | Fixture exercitou a CLI e o validador; seu recibo é sintético. Não houve sessão nova cega ou recibo comprovável de agente real. | Pendente ação externa |

## Resultados, contraprovas e limitações

O primeiro conjunto F36/F37/F26 executado nesta retomada teve 32 aprovações e uma falha em 33 testes: a faixa do Modo Agente havia perdido o link de estado. O arquivo temporário do resultado ficou indisponível após reinicialização do WSL. O link foi corrigido e o teste afetado passou.

A primeira execução full em 3.12 terminou a primeira descoberta com 510 testes, quatro falhas e um erro, sem chegar à segunda: o builder incorporava logs em gravação e provocava drift; um processo Node excedeu 30 segundos. O resultado inicial foi preservado em evidencias/full-py312-primeira.log. O builder passou a excluir especificamente a pasta de evidências F38 das páginas geradas, mantendo os logs no repositório. Os cinco testes afetados passaram depois (reteste-falhas-full.log). O full repetido terminou com 510 e 377 testes OK, sem skips de unittest. As linhas 'skipped' de telemetria no log referem-se a nós de grafo não revalidados, não a testes ignorados.

O comparador de fidelidade verifica hierarquia de títulos, itens, código inline, blocos com espaço relevante e linhas/células das tabelas, além do capítulo integral de contratos no bundle e das rotas do roteador. Ignora navegação, botões, scripts, estilo, barra de estado, links de permalink e os controles do playground da landing. O HTML do Modo Agente e a landing têm fontes especiais e foram tratados explicitamente. O gate compara HTML e Markdown publicados; não comprova semântica do texto, estado do deploy ou conteúdo de interface excluído. Os gates herdados verificam alternates, hashes, cópias e os 30 exemplos anteriores.

O teste F37 test_builder_twice_leaves_tree_clean executou dois builds strict e comparou caminhos e bytes dos tipos de arquivo observados, sem drift; F26 comparou o site gerado ao builder. A evidência final deve distinguir árvore gerada local de Pages remoto. Os espaços finais em HTML de navegação gerado foram apontados por git diff --check antes do commit; não foram removidos do código de exemplo ou mascarados no gate.

Após o commit de site f1a5a5a39d87c5ff334ccb31a735472a093d0ee6, F26 detectou drift somente em sitemap.xml: as datas de llms.txt e docs/index.md passaram de 2026-12-22 a 2026-12-23 ao serem commitados. Falha reproduzida em evidencias/f26-apos-commit-site.log; o site é reconstruído sobre esse histórico antes da verificação final. A comparação integral de 588 caminhos e bytes dos dois builds sobre o commit de fontes está em evidencias/builds-byte-a-byte.log; os 42 testes F38/F36/F37/F26 após o commit de fontes estão em evidencias/gates-pos-commit-fontes.log.

A prévia HTTP em loopback do HEAD f6d092e3654f438041087ec8a6cb2958d6135b62 respondeu 10/10 HTTP 200, com bytes iguais aos arquivos locais, incluindo as duas rotas de exemplos. Caminhos e SHA-256 constam em evidencias/preview-loopback.log. Essa prévia não representa o Pages remoto.

## Evidência anterior, separada

O Terra relatou duas cápsulas PROVED/SMT_PROVED com 9 e 4 obrigações, driver correto, instalações limpas 3.11.14 e 3.12.12 com CLI/MCP, 15 testes dirigidos F38+F20 em 3.11 e 33 testes herdados F36/F37 mais F26 em 3.12. Os logs brutos dessa sessão não foram localizados; são relato, não prova do HEAD final.

A sondagem independente anterior relatou os casos (100,30,20,51)→-1 e (30,27)→-3 e rejeição das POSTs falsas com testemunhas. O teste Python 3.10 anterior usou wheel de c2c1181 com SHA-256 de547f4dc610d963044564472072f9600845ff073e4a1bac805ec87babb5bdb4; seu log bruto estava indisponível. A sessão atual repetiu a recusa com o wheel e hash informados acima.

O Pages da base 07f1678 foi relatado com 10/10 GET 200 e bytes iguais à base, em sondagem anterior. Isso não comprova o Pages nem uma prévia HTTP do candidato. Workflow local e smoke não comprovam um runner GitHub.

## Pendências externas e fronteira

- G38-BASELINE: observado — sessão fria real separada (adendo abaixo): cápsula PROVED/SMT_PROVED em 66s, run 7→30, variante de POST rejeitada com testemunha q=5 e reparo com PRE idêntica; recibo real validado.

- G38-CI: observado — workflow executado no remoto sobre o candidato (runs 51329850854 e 51331771387 com falhas de ambiente registradas e corrigidas; run 51333307421 success nos três jobs).

- G38-SITE: observado — candidato publicado na main por decisão de Juan (squash `5b2c4083`, árvore idêntica a `c15ddfd0`) e Pages do candidato verificado 10/10 HTTP 200 com SHA-256 iguais aos de `docs/` na main.

O ledger local registra F17–37 CLOSED_VERIFIED e F38 IN_PROGRESS; F39–44 permanecem PLANNED. Cortes pré-aprovados: social preview, topics, Discussions, rótulos administrativos, polimento visual e métricas extras não necessárias aos gates. Permanece o teto de três rodadas corretivas; testes e correções locais não representam parecer de revisão. A sessão de revisão independente e a promoção não foram executadas.

## Adendo executivo (2026-12-23) — evidências externas observadas

### Sonda fria real (G38-BASELINE)

Sessão separada e nova (subagente general, contexto limpo) recebeu somente a URL inicial http://127.0.0.1:8765/llms.txt (prévia loopback dos bytes do candidato em 19e73a6d, não Pages implantado), o enunciado verbatim da tarefa (custo 4 por item + 2, quantidade 0 a 100, saída 2 a 402, entrada 7 → 30) e ferramentas de shell/web. Nenhum caminho interno ou solução foi entregue (ver f38_cold_probe contract). A sessão instalou pelo quickstart servido (clone novo, checkout pinado fc2d7e12, venv próprio, pip install -e ".[smt,dev]") e entregou a cápsula #custo_itens PROVED/SMT_PROVED em TTFP_s=66, run 7 → 30 rc=0. URLs consultadas constam no recibo (5, com 2×404 de descoberta em caminhos .ax do host de docs, registrados honestamente; http_404_count=2).

O avaliador trocou somente a POST por um teto de saída 10 (POST: OUT &lt;= 10): o solver rejeitou com rc=1, testemunha q=5 (OUT=22), delta SMT_SPEC_CHECK. A mesma sessão fria reparou somente a POST (1 turno; PRE byte-idêntica), re-PROVED e run 7 → 30. O operador reexecutou independentemente no clone frio: sha256 da cápsula original e da reparada idênticos (85e5882b...f4584, diff vazio), PRE sha256 (representação: texto da cláusula sem newline) b08cdf1a...f41 em ambas, check/run rc=0 nas duas pontas. Recibo real em evidencias/f38-cold-baseline-receipt.json validado por scripts/f38_cold_probe.py validate (rc=0); log bruto em evidencias/f38-cold-baseline.log. Limites declarados: tokens unavailable (o adaptador não expõe contagens ao operador); node ausente do PATH da sessão fria (suíte quickstart não rodada por ela); bytes iniciais foram prévia loopback do candidato, não Pages implantado.

### GitHub Actions remoto (G38-CI) — PR #1, run 51329850854 sobre 19e73a6d

PR verticecyber/AXIOM-0#1 (f38/exec → main, aberto apenas para disparar o workflow; sem merge). Run 51329850854: smoke (3.11) success, smoke (3.12) success, full (3.12) failure — 510 testes, 4 falhas: (1) test_reference_baselines_actually_executed (rust_reference_executed False no runner para H01_affine_scale); (2) test_generated_docs_match_builder_output e (3) test_builder_twice_leaves_tree_clean (drift somente em sitemap.xml); (4) test_quickstart_pins_commit_venv_and_executed_primer_mcp (ancestralidade do pin). Causas: checkout raso padrão do actions/checkout omitia o histórico que deriva datas do sitemap e a ancestralidade do pin (2–4); rustc do runner presente mas falhando no probe de compilação/execução do baseline (1). Correção versionada neste candidato: checkout com fetch-depth: 0 nos dois jobs e passo no job full que sonda rustc com um programa mínimo e, se falhar, instala rustc via apt antes do full. A reexecução remota sobre o novo HEAD é a prova exigida; o run 1 permanece registrado como falha observada (não apagada). Pages do candidato continua pendente: exige merge/publicação, decisão de Juan.

Run 2 (51331771387, sobre d7b1a4f4): smoke 3.11/3.12 success; full com 510 testes e 1 falha (test_reference_baselines_actually_executed). O histórico completo resolveu sitemap/pin (3 falhas do run 1 sumiram) e o probe confirmou rustc 1.100.1 funcional no runner. A falha restante expôs bug latente em evals/heldout_eval.py::_rs_ref: gerava println!("v0 * 3 + 7") (literal), não o valor — invisível onde rustc está ausente (ok=None) e reprovado onde rustc existe. Correção mínima: println!("{}", expr). Verificação remota na reexecução seguinte; localmente o fonte gerado foi conferido e a suíte F25 passa pelo caminho unavailable sem rustc local.

## Fechamento (2026-12-23) — BF38-PEER-01 e promoção

O peer R5 reprovou o fechamento sobre `5b2c4083` por um único bloqueador, BF38-PEER-01: o gate do builder falhava na main publicada porque o squash merge colapsou o histórico do candidato num commit de 2026-12-23, derivando duas datas `lastmod` do sitemap (2026-12-22 → 2026-12-23) e quebrando a reprodutibilidade byte-idêntica a partir da história da main (o mesmo teste passava no candidato `c15ddfd0`). Correção mínima aplicada nesta promoção: o site foi regenerado sobre a main atual (`5b2c4083`), este relatório foi atualizado com os desfechos finais e o estado da F38 foi promovido nas superfícies travadas. Run remoto final sobre o candidato: 51333307421 success (smoke 3.11, smoke 3.12, full 3.12). Merge de publicação: PR #1 squash `5b2c408313f2a1ca1d5c1912f4bfdd8cf5035060`, árvore idêntica a `c15ddfd0` (diff = 0 linhas). Pages do candidato: 10/10 rotas anunciadas HTTP 200 com hashes iguais aos arquivos de `docs/` na main. Nenhuma evidência foi refeita além da regeneração; nenhuma pendência foi promovida.
