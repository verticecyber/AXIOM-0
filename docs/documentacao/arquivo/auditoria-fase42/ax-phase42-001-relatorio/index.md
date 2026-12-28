---
title: AX-PHASE42-001 — Relatório da candidata AX-STDLIB-RELEASE
tier: archive
lang: pt
source: docs/project/auditoria-fase42/AX-PHASE42-001_RELATORIO.md
html: documentacao/arquivo/auditoria-fase42/ax-phase42-001-relatorio/index.html
---

# AX-PHASE42-001 — Relatório da candidata AX-STDLIB-RELEASE

Candidata local `READY_FOR_REAUDIT`. A F42 segue `IN_PROGRESS` para aceite do operador. Base F41 promovida `cc507f1028b4be0171b2b621437d035e011a942a`. Abertura `37c791c386438cfab441d6d00d7be7e3cffb2c16`. Implementação `755cce9d589e3b2d9fd088151e4cb8548c3d4535`. Candidato executável `5eb19ae39e1cc667a05a966a302632bcf0c7ac40`, árvore `d10e6e9160f6b751d28d24b11d086e2081d9612f`. Artefatos gerados do commit candidato em checkout limpo.

## Retomada e correções

O worktree da rodada interrompida continha a stdlib, o exemplo, as cápsulas, locks e scripts. O gate dedicado passou antes do commit. Esses recibos são históricos. A matriz encontrada sob o nome F42 tinha caminhos e mutantes da F41, por isso foi excluída da evidência de F42. A matriz desta entrega usa 12 controles da F42 em checkout isolado, com restauração por SHA-256. Na primeira execução, M01 abortou com IndexError antes da asserção prevista. O driver passou a isolar o primeiro índice inválido numa vista não vazia. A suíte e o código testados permanecem iguais.

Na primeira instalação fria vinculada a um commit, importar o módulo de workspace em CPython 3.11 mostrou duas f-strings herdadas que exigiam 3.12. O ajuste altera somente a delimitação das chaves e mantém a AST em Python 3.12. A instalação fria verifica a sintaxe de todos os módulos com o intérprete instalado. O exemplo distribui fixtures e seis manifestos F40 de uma cápsula cada. A CLI instalada executa as provas, o exemplo e o build de workspace offline.

## Gates da entrega

| Gate | Resultado observado |
| --- | --- |
| G42-STDLIB | Lote válido produziu os dois totais por chave e total 1.80. Controles tipados preservam os limites, lifetime, fila, mapa e overflow. O negativo instalado recusou a terceira casa sem resultado parcial |
| G42-PROOF | Seis cápsulas com recibos e VCs iguais nas instalações 3.11/3.12. Controle de obrigação ausente/alterada, divergência de digest e pós-condição falsa refutada. Replay F39 6/6 |
| G42-INSTALL | Wheels instalados a frio fora do checkout, via mirror e locks por hash. Execução OCI em artefato carregado, com rede desativada e usuário 65534. A retirada da roda de Z3 produziu diagnóstico de dependência ausente |
| G42-REPRO | Dois wheels iguais com SHA-256 `2ca2a6822868053ca6a31589f56edf810bd5c69aa5db911d51120a7da8aac972`. Dois layouts OCI com manifesto `sha256:32a9106a0fc6c5f089b5370c89b26b559421569718cf983c4d1cde750646d094`. Configuração, blobs e vista Docker load verificados. SBOM SPDX 2.3 por Python e proveniência verificados antes de consumir |
| G42-TARGETS | CLI da instalação executou a mesma cápsula de soma em C11 e Wasm e produziu 200. O perfil puro recusou módulo com imports de host pelo verificador de perfil e pelo runner existente |
| G42-COMPAT | Wheel anterior da base promovida gerou estado de teste F41. A candidata reabriu a cópia e o retorno à versão anterior preservou o estado restaurado, com um efeito por chave. Backup adulterado recusou antes de criar destino |
| G42-FUBU | O processo iniciado fora do checkout, com wheel, locks e mirror, localizou recursos no pacote instalado, provou as cápsulas e executou o exemplo |

Gate `scripts/check_phase42.sh` rc 0, suíte `15/15`, log `3a2db87044cb06baf2b07f1a65e89937b162cd83a45f6e623d48ef9b9bcbd7ea`. Matriz `12/12`, manifesto `b8821924041655e3a363e79634edb39ca4c4b75ab6da69202cb6f5a0fd422e27`. `make test`: 611 + 478 OK no candidato executável, log `8611e56fd7398a919cafae504cea845235f94c56017de29ea279999e0e425262`. Replay F39 `dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5`.

## Regressões

A cobertura do gate F38 em modo full foi repartida em smoke versionado, suíte F38 e as duas descobertas de make test no mesmo SHA. O smoke usou o checkout com a instalação editável. A suíte e o make rodaram no checkout separado.

| Execução | Contagem ou rc | SHA-256 do log |
| --- | --- | --- |
| gate40 | 35 | `2bffdf8d75ecf37d9f6d73e7eb6b4c07a795ba2397e4ec9c22a94d4e12f71852` |
| gate41 | 33 | `f5977d9914a0746fa4a1c4a2e409bfe1d4376c57838c42b66e33679acf5076ad` |
| gate38-smoke | rc 0 | `59ba461ba762ff82f0cd6df1954840775e720b2834f4e769225633c5fb40302f` |
| tests.adversarial.test_phase26_tier_fidelity_suite | 40 | `4687fa90dbddc2269478aacd909a71015b51a82261fadc2638cb405b65af8c20` |
| tests.adversarial.test_phase31_edit_algebra_suite | 14 | `455193140d20c9d2cc65a2a8b42280bf024ad4758e60d0b9b3ad3a96bb320fa0` |
| tests.adversarial.test_phase36_site_truth_suite | 9 | `afe34719d0cc582d2aea38827affbe9b30edb7ca094b45de686a1ef63127cab7` |
| tests.adversarial.test_phase37_agent_mode_suite | 23 | `51b253800bd897f1faef1a1681f3ff556734ecb8b9f7d34cb8c39d33d2e56c63` |
| tests.adversarial.test_phase38_adoption_suite | 9 | `d37116309029095afd74b3a17ad6e0907c830f8a1c60db216902edf42ea35a4d` |
| tests.adversarial.test_phase39_local_oracle_suite | 18 | `00a8ec6f1e8a5797bf978f2ff8cf3bcccc29d506546cebc2f7e673e4b5bf6b42` |
| tests.test_phase10_async_streams_persist_suite | 8 | `dd1ad13a34eaeb011763d2164f5fc1dd040941f34b69bf27eed70eb31b090237` |
| tests.test_phase11_registry_net_replay_suite | 8 | `dcb81689629cce31df941e7ccbea72e53151e83b14adc16387fb7563c42b3845` |
| tests.test_phase15_graph_gbnf_prune_suite | 8 | `d76b42b3af9fa8036ceb488cd4052791832568dcfb98c28e4ad6638927737b44` |
| tests.test_phase8_ffi_wasm_suite | 8 | `f3b6ebe1a66a7b7521a5ad9426a5b2d6f5967bd4f2a51a3a4474e2fd7e916ce0` |

A primeira execução da F41 excedeu o prazo no braço positivo do teste de contenção. O código e a suíte da F41 coincidem com a base promovida. O controle passou em processo isolado e a suíte dedicada foi reexecutada integralmente. Os logs das três execuções estão no pacote.

O pacote de evidências inclui wheel, OCI, mirror, locks, SBOMs, proveniência, exemplo, recibos, logs, readbacks, mutações e README. A matriz de suporte verificada é Linux x86_64 com CPython 3.11/3.12, C11 no host e Wasm no perfil puro. A prova da cápsula cobre as propriedades declaradas no manual. Lifetime, instalação, restore e a operação do adaptador têm evidência de execução. F43–F44 seguem `PLANNED`.
