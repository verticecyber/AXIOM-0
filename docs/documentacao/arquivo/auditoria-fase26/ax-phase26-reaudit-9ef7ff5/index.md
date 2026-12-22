---
title: Reauditoria adversarial — Fase 26 AX-TIER-FIDELITY
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_9EF7FF5.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-9ef7ff5/index.html
---

# Reauditoria adversarial — Fase 26 AX-TIER-FIDELITY

Data: 15/12/2026 Repositório: verticecyber/AXIOM-0 Branch / HEAD: main / 9ef7ff5e619045628779bfd78724bf39237b66f8 Estado inicial e final: main alinhada a origin/main, árvore versionada limpa. Alterações desta auditoria: nenhuma edição intencional no checkout; contraprovas executadas em fixtures/cópias temporárias. O estado final não foi relido após todos os testes.

## Parecer

## REPROVADO — não promover para CLOSED_VERIFIED

A rodada corrigiu os problemas anteriores no recibo do swarm e no upsert de declarações, conforme a inspeção do diff e o passe da suíte F26. Porém, a nova varredura ainda aceita uma ocorrência PROVED adicional dentro da mesma função já inventariada. Também reproduzi um falso negativo no teste Phase 5: qualquer diretório chamado .docs-build é excluído, inclusive sob uma árvore de código. A suíte completa, F24 estrita e o gerador oficial de documentação passaram; esses bypasses ainda invalidam alegações de inventário exato e de cobertura do scanner.

Fase 26 deve permanecer READY_FOR_REAUDIT. Não recomendo CLOSED_VERIFIED.

## Bloqueadores

### BF26-01 — A varredura ainda colapsa ocorrências no mesmo contexto

A chave efetiva do inventário é um conjunto com caminho, contexto de função/classe e literal truncado a 80 caracteres. Ela não registra linha, coluna ou ordinal de ocorrência.

Contraprova em cópia temporária: inseri uma ocorrência adicional de SYNTHESIZED_PROVED no contexto existente synthesize_program_cegis. A contagem bruta de constantes PROVED nesse contexto subiu de 5 para 6, mas o conjunto de sítios não mudou. Resultado: unexpected_sites vazio, stale_sites vazio; a mutação foi aceita pelo oracle.

Saída bruta:

```
{
  "same_function_injected": true,
  "raw_proved_constants_before": 5,
  "raw_proved_constants_after": 6,
  "expected_site_set_unchanged_for_synth": true,
  "unexpected_sites": [],
  "stale_sites": [],
  "sweep_oracle_accepts_mutation": true
}
```

A ocorrência foi colocada num ramo deliberadamente inalcançável. Portanto, esta contraprova prova a insuficiência do inventário estático para novas ocorrências; não é uma execução runtime de status falso. A contraprova publicada testa função nova, mas não ocorrência nova na função já allowlisted.

Correção mínima: inventariar ocorrências individuais usando linha/coluna ou ordinal por contexto, e adicionar teste same-function/same-literal que deve reprovar. O truncamento do literal em 80 caracteres também pode colidir prefixos diferentes por inspeção do código; não executei essa variante específica.

### BF26-02 — O teste Phase 5 pode esconder marcadores em diretório aninhado

A alteração de tests/test_phase5_packaging_suite.py exclui pelo nome qualquer diretório .docs-build, em qualquer parte da árvore, não apenas o staging gerado na raiz.

Contraprova executada: numa raiz temporária criei axiomc/.docs-build/hidden_source.md contendo “Rascunho”, direcionei test_03_oss_governance_and_100pct_english_audit para essa raiz e executei o método.

Saída bruta:

```
[100% ENGLISH] Audited 0 repository files — 0 non-English strings found
NESTED_DOCS_BUILD_MARKER=Rascunho
TEST_METHOD=PASS despite hidden marker
```

O gate passa sem examinar o arquivo marcado. Correção mínima: excluir apenas o caminho conhecido do staging na raiz e adicionar esta contraprova.

## Matriz da rodada corretiva

| Item | Evidência | Julgamento |
| --- | --- | --- |
| Varredura PROVED por sítio | Suíte F26 passa, mas mutação no mesmo contexto aumenta constantes de 5 para 6 sem mudar o inventário | REPROVADO — BF26-01 |
| Recibo swarm com tier real | Diff condiciona o texto PROVED ao agregado formal do arquiteto; suíte F26 passou | Aprovado pelo gate da suíte; fixtures de loopback não foram repetidas fora dela |
| Upsert não-nó neutro | Diff retorna APPLIED_VALIDATED sem garantia formal inventada; suíte F26 passou | Aprovado pelo gate da suíte; PoCs graph não repetidos fora dela |
| Exporter vazio, graph SMT-falso, equivalência fuzz sem propriedade | Relatório corretivo diz que os ramos foram adicionados; suíte F26 passou | Cobertos segundo o gate; não reproduzi manualmente cada variante |
| Guard F-02, agregados, runtime, proofs e build | Testes F26 e suíte completa passaram nesta árvore | Aprovados no alcance coberto; nenhum endpoint externo foi testado |
| Teste de idioma Phase 5 | Passa na árvore real, mas passa também quando um marcador está dentro de .docs-build aninhado | REPROVADO — BF26-02 |
| Estado público | Arquivos principais ainda dizem “corrective round in progress”; página de documentação diz “peer verdict still pending” | Divergência documental R26-DOC-01 |
| Higiene do teste F26 | O coletor abre arquivos sem fechar e emite ResourceWarning | Ressalva R26-HYG-01 |

## Números brutos e ambiente

| Execução | Comando | Resultado |
| --- | --- | --- |
| Suíte F26 | .venv/bin/python -m unittest tests.adversarial.test_phase26_tier_fidelity_suite | 29 testes OK em 7,635 s; emitiu muitos ResourceWarning do coletor |
| F26 com warnings estritos | .venv/bin/python -W error::ResourceWarning -m unittest tests.adversarial.test_phase26_tier_fidelity_suite | 29 testes OK em 8,068 s, mas imprime “Exception ignored while finalizing file ... ResourceWarning: unclosed file” |
| Suíte completa | .venv/bin/python3 -m unittest discover -s tests -p "test_*.py" | 342 testes OK, 1 skipped, 318,103 s |
| F24 com warnings estritos | .venv/bin/python3 -W error::ResourceWarning -m unittest tests.adversarial.test_phase24_zero_trust_suite | 14 testes OK em 5,827 s; zero warnings fatais |
| MkDocs strict | scripts/build_documentacao.py --output /tmp/axiom-f26-9ef7ff5-site-audit | OK: 159 páginas-fonte, 204 arquivos, 23,66 MiB; MkDocs concluiu em 3,90 s |
| Skip | test_playground_detector_generic_and_executable | Node ausente |
| Contraprova BF26-01 | Cópia temporária + coletor | 5 constantes antes, 6 depois; sítio não muda; oracle aceita |
| Contraprova BF26-02 | Fixture temporária para test_03 | Marcador ignorado; teste passa após auditar zero arquivos |

Versões observadas: Python 3.14.4, Z3 4.13.4, GCC 15.2.0; Node não instalado.

Durante a suíte completa também surgiram ResourceWarning de testes anteriores (Phase 3, 4 e 14). Os avisos emitidos pelo coletor F26 são separados: são causados pelo próprio arquivo de teste em linhas 83 e 100.

## Divergência documental — R26-DOC-01

O relatório corretivo declara a rodada corretiva publicada e aguarda reauditoria. Porém README.md linha 103, REMEDIATION_STATUS linha 16, PLAN §9, GOV e docs/study/status.html ainda descrevem a rodada como “in progress”. A página docs/documentacao/index.html linha 5661 ainda informa que o parecer peer está pendente.

A formulação factual que posso sustentar é: correção publicada em 9ef7ff5; esta reauditoria independente encontrou BF26-01 e BF26-02; a fase continua READY_FOR_REAUDIT, sem fechamento. As superfícies públicas citadas não estão sincronizadas com essa formulação. Elas não afirmam CLOSED_VERIFIED, mas contradizem a alegação de estado completo e sincronizado.

## Limitações verificáveis

- O comando direto .venv/bin/mkdocs build --strict --site-dir /tmp/... falhou antes de gerar o staging: docs_dir .docs-build/src não existe. A configuração documenta que a geração deve começar por scripts/build_documentacao.py; executando esse fluxo oficial, MkDocs strict passou com os números da tabela. A saída de site foi direcionada para /tmp, sem substituir HTML versionado. O diretório /tmp não estava mais presente na leitura posterior.

- Swarm só em loopback, conforme o escopo reportado; nenhum serviço externo.

- Timeout real de solver não foi provocado; o caso continua sintético.

- Os ramos corrigidos de exporter, graph e equivalência foram exercitados pela suíte reportada/passada, não por PoCs manuais independentes nesta rodada.

- Estado final confirmado após os gates: git status --short --branch mostrou apenas ## main...origin/main, sem alterações versionadas ou não versionadas.

- Nenhuma implementação, publicação ou commit foi feito nesta auditoria.

## Destravamento mínimo

- Fazer o inventário PROVED registrar cada ocorrência, sem colapso por contexto/literal.

- Restringir a exclusão .docs-build ao staging conhecido na raiz e adicionar o teste aninhado.

- Fechar os arquivos no coletor F26 e garantir execução sem ResourceWarning.

- Sincronizar README, REMEDIATION, PLAN, GOV e páginas geradas para “correção publicada; reauditoria reprovada; CLOSED_VERIFIED vedado”.

- Reexecutar F26, suíte completa, F24 com -W error::ResourceWarning e MkDocs strict no novo HEAD.

Conclusão: há progresso comprovado, mas BF26-01 e BF26-02 são bypasses reproduzidos. Não aprovo CLOSED_VERIFIED.
