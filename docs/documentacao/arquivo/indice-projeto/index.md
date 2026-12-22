---
title: AXIOM-0 — documentação completa do projeto
tier: archive
lang: pt
source: docs/project/README.md
html: documentacao/arquivo/indice-projeto/index.html
---

# AXIOM-0 — documentação completa do projeto

Exportada do Google Drive (`AXIOM-0 | AI-Native Language`) e dos artefatos locais em 2026-12-13, para validação local. Google Docs foram exportados como Markdown de texto (formatação simplificada, tabelas preservadas). Nomes preservam os IDs AX-*.

Status honesto (2026-12-15): Fases 17–25 `CLOSED_VERIFIED` (Fase 20 na rodada 4, `c89b6b7`; 21–25 por re-auditoria peer em 2026-12-14). Fase 26 `READY_FOR_REAUDIT`: a rodada 2 (`9db85df`) foi rejeitada (BF26-R2-01) e a rodada corretiva 3 está em curso. Fases 27–29 `PLANNED`. O manual em inglês é o estado corrente; esta árvore pode repetir a numeração de 13/12. Site: https://verticecyber.github.io/AXIOM-0/documentacao/ (gerada por `scripts/build_documentacao.py`).

Blueprint do site + playground: `SITE_BLUEPRINT.md` — plano executável do site GitHub Pages com documentação completa e playground em fases.

## Estrutura

- `00_Governanca_e_Auditoria/` — AX-GOV-001, AX-PAPER-001, AX-MAN-001(-EN), AX-LAUNCH-001, ADRs, análise do Grok

- `01_Planejamento_e_Roadmap/` — AX-PLAN-001 (plano mestre), AX-PLAN-002, AX-DOC-004

- `02_Especificacoes_Tecnicas/` — AX-DOC-001..003, AX-SPEC-001..004, primer

- `03_Prototipos_e_Benchmarks/` — relatórios de fase (Fases 2–20), patches F17–F20, AX-EVAL-002, evidência AX-SEC-002A extraída como texto

- `auditoria-fase20/` — relatórios das rodadas 1–4 da Fase 20, prompts de re-auditoria e o veredito externo de aprovação da rodada 4 (`AX-PHASE20-004_VEREDITO_R4.md`; Fase 20 `CLOSED_VERIFIED` naquele documento, de 13/12/2026)

- `auditoria-adversarial/` — auditoria adversarial original da v2.0.0 e revisões

## Arquivos de documentação incluídos (82)

- `docs/project/00_Governanca_e_Auditoria/AX-ADR-001_Auditoria_Pos-v1.0.0_e_Arquitetura_do_Ciclo_v2.0_AI-First_(AXIOM-0).md`

- `docs/project/00_Governanca_e_Auditoria/AX-ADR-002A_v1.0_Nota_Muse_Olhar_de_Usuario_IA_AXIOM0.md`

- `docs/project/00_Governanca_e_Auditoria/AX-ADR-002_Ergonomia_Cognitiva_AI-First_e_Camada_FUBU_v0.10_(Revisao_de_Utilizador_IA___Muse).md`

- `docs/project/00_Governanca_e_Auditoria/AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md`

- `docs/project/00_Governanca_e_Auditoria/AX-LAUNCH-001_Launch_Pack__Show_HN__Reddit_Drafts___Wave_2_Validation_Checklist.md`

- `docs/project/00_Governanca_e_Auditoria/AX-MAN-001-EN_The_AXIOM-0_Manifesto__For_Us__By_Us_(FUBU).md`

- `docs/project/00_Governanca_e_Auditoria/AX-MAN-001_Manifesto_AI-First_FUBU_(AXIOM-0).md`

- `docs/project/00_Governanca_e_Auditoria/AX-PAPER-001_AXIOM-0__An_AI-Native_Programming_Language_and_Verifiable_Inter-Agent_Protocol_(arXiv_Draft).md`

- `docs/project/00_Governanca_e_Auditoria/AXIOM0_Analise_Adversarial_Grok.md`

- `docs/project/01_Planejamento_e_Roadmap/AX-DOC-004_v2.0.0_OpenSource_Release_Verification_and_Operations_Playbook.md`

- `docs/project/01_Planejamento_e_Roadmap/AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md`

- `docs/project/01_Planejamento_e_Roadmap/AX-PLAN-002_v1.0_Plano_Mestre_Documentacao_Oficial_Completa_v2.0.0_GA.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-DOC-001_v2.0.0_AXIOM0_Language_Reference_Manual.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-DOC-002_v2.0.0_Compiler_Backends_and_Runtime_Architecture_Guide.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-DOC-003_v2.0.0_AI_First_DX_GBNF_and_InterAgent_MCP_Protocol_Spec.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-SPEC-001_v1.0_Rascunho_Estrutural_Zero_Friction.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-SPEC-002_v2.0_Especificacao_Universal_Multi_Modelo.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-SPEC-003_v3.0_Tokenizacao_Binaria_Infer_Lens_Benchmarks.md`

- `docs/project/02_Especificacoes_Tecnicas/AX-SPEC-004_v1.0_Language_Freeze_ISA_GBNF_Primer.md`

- `docs/project/02_Especificacoes_Tecnicas/AXIOM_PRIMER.txt`

- `docs/project/03_Prototipos_e_Benchmarks/AX-ASYNC-001_v0.10.0_Phase10_Report_Async_Streams_Persist.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-COMP-001_v0.2_Relatorio_Fase2_Compiler_SMT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-CORE-001_v0.6.0_Phase6_Report_Core_and_FUBU.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-DATA-001_v1.1.0_Relatorio_Fase13_ABI_Algebrica_HigherOrder_Structured_IO.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-DX-001_v0.7.0_Phase7_Report_DX_Evals_Launch.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-EVAL-001_v0.7.0_AntiSlop_Eval_Report.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-EVAL-002_v2.0.0_Relatorio_Benchmark_Empirico_MultiDominio_25_Tarefas.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-FFI-001_v0.8.0_Phase8_Report_FFI_and_Wasm.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-GRAPH-001_v1.3.0_Relatorio_Fase15_GrafoVivo_GBNFTipada_PodaUNSAT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-NET-001_v0.11.0_Phase11_Report_Registry_NetSwarm_Replay.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-NUM-001_v0.9.0_Phase9_Report_Numeric_and_Fuel.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE17-001B_v0.9.0-alpha_AX-TRUTH.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE17-001_Relatorio_Tecnico_Fase_17_(AX-TRUTH)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE18-001B_v0.9.0-alpha_AX-PARSE-SAFE.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE18-001_Relatorio_Tecnico_Fase_18_(AX-PARSE-SAFE)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT_2026-12-13.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT_2026-12-13.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001_Relatorio_Tecnico_Fase_19_(AX-SOUND-SMT)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001_Relatorio_Tecnico_Fase_19_(AX-SOUND-SMT)___READY_FOR_REAUDIT_2026-12-13.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001_Relatorio_Tecnico_Fase_19_(AX-SOUND-SMT)___READY_FOR_REAUDIT_2026-12-13.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-001B_v0.9.0-alpha_AX-TAINT-CAP.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-001_Relatorio_Tecnico_Fase_20_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-002B_v0.9.0-alpha_AX-TAINT-CAP.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-002_Relatorio_Tecnico_Fase_20_Rodada_2_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-003B_v0.9.0-alpha_AX-TAINT-CAP.patch`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PHASE20-003_Relatorio_Tecnico_Fase_20_Rodada_3_(AX-TAINT-CAP)___READY_FOR_REAUDIT.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-PROTO-001_v0.3_Toolchain_Prototipo_e_Benchmark.py`

- `docs/project/03_Prototipos_e_Benchmarks/AX-RT-001_v0.3_Relatorio_Fase3_Runtime_Cache_Infer.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-001_v0.5_Adversarial_RedTeam_Audit.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/MANIFEST_AX_SEC_002A.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/MUSE_META_AUDITORIA_ADVERSARIAL_v2.0.0.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/live_c11_asan_ubsan_RT03_RT04_RT05_RT06.log`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-01_sympify_rce.ax`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-02_unclosed_bracket.ax`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-03_native_ubsan_interval_overflow.ax`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/pocs/RT-05_native_asan_stack_overflow.ax`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/redteam_v2_deep_audit.py`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/transcript_session1_RT01_RT02_raw.log`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SWARM-001_v0.4_Relatorio_Fase4_Swarm_Lens_CLI.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-SYNTH-001_v1.2.0_Relatorio_Fase14_MultiTeoria_CEGIS_FaultSlice_TrapTrace.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-V1-001_v1.0.0_Phase12_Report_Autonomous_MultiBackend.md`

- `docs/project/03_Prototipos_e_Benchmarks/AX-V2-001_v2.0.0_Relatorio_Fase16_L0v2_NativeParity_AArch64_ReleaseGA.md`

- `docs/project/auditoria-adversarial/AXIOM-0_AUDITORIA_ADVERSARIAL_v2.0.0.md`

- `docs/project/auditoria-adversarial/META_ANALISE_GROK.md`

- `docs/project/auditoria-adversarial/OLHAR_DE_USUARIO_IA_AXIOM0.md`

- `docs/project/auditoria-adversarial/REVISAO_FASES_17-25_E_PROMPT_CARBON.md`

- `docs/project/auditoria-adversarial/REVISAO_PLANO_v5.1_CARBON.md`

- `docs/project/auditoria-fase20/AX-PHASE20-001_RELATORIO.md`

- `docs/project/auditoria-fase20/AX-PHASE20-002_RELATORIO.md`

- `docs/project/auditoria-fase20/AX-PHASE20-003_RELATORIO.md`

- `docs/project/auditoria-fase20/AX-PHASE20-004_RELATORIO.md`

- `docs/project/auditoria-fase20/AX-PHASE20-004_VEREDITO_R4.md`

- `docs/project/auditoria-fase20/PROMPT_REAUDITORIA_F20_R4.md`

- `docs/project/auditoria-fase20/PROMPT_CARBON_REAUDITORIA_F20.md`

- `docs/project/auditoria-fase20/PROMPT_CARBON_REAUDITORIA_F20_R2.md`

- `docs/project/auditoria-fase20/PROMPT_CARBON_REAUDITORIA_F20_R3.md`

- `docs/project/auditoria-fase20/PROMPT_GROK_REAUDITORIA_F20_R3.md`

- `docs/project/auditoria-fase20/PROMPT_SONNET_REAUDITORIA_F20_R3.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-1-1-gate-p0-08.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-2-2-conf-p0-08b.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-3-3-taint-p0-09-10.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-4-4-policy-p0-12.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-5-5-pctaint-abstencao.md`

- `docs/project/auditoria-fase20/prompts-gemini-fatiados/FATIA-6-6-suites-regressao.md`

## Não incluídos (35) — e por quê

- `03_Prototipos_e_Benchmarks/AX-ASYNC-001A_v0.10.0_AXIOM0_Monorepo.zip` — zip archive (196640 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-ASYNC-001B_v0.10.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (692385 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-COMP-001_v0.2_axiomc_Core_Compiler_SMT.zip` — zip archive (17134 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-CORE-001_v0.6.0_AXIOM0_Monorepo.zip` — zip archive (92546 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-DATA-001A_v1.1.0_AXIOM0_Monorepo.zip` — zip archive (297422 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-DATA-001B_v1.1.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (1087837 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-DX-001B_v0.7.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (356926 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-DX-001C_v0.7.0_AXIOM0_v0.1.0-alpha_Monorepo_Synced.zip` — zip archive (116071 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-DX-001_v0.7.0_AXIOM0_v0.1.0-alpha_Monorepo.zip` — zip archive (118821 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-FFI-001A_v0.8.0_AXIOM0_Monorepo.zip` — zip archive (145910 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-FFI-001B_v0.8.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (476065 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-GRAPH-001A_v1.3.0_AXIOM0_Monorepo.zip` — zip archive (335107 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-GRAPH-001B_v1.3.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (1217006 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-NET-001A_v0.11.0_AXIOM0_Monorepo.zip` — zip archive (230308 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-NET-001B_v0.11.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (807769 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-NUM-001A_v0.9.0_AXIOM0_Monorepo.zip` — zip archive (178969 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-NUM-001B_v0.9.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (616801 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-PHASE17-001A_v0.9.0-alpha_AX-TRUTH.zip` — zip archive (1309588 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE18-001A_v0.9.0-alpha_AX-PARSE-SAFE.zip` — zip archive (1028534 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE19-001A_v0.9.0-alpha_AX-SOUND-SMT.zip` — zip archive (1220324 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE19-001A_v0.9.0-alpha_AX-SOUND-SMT.zip` — zip archive (1220160 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE19-001A_v0.9.0-alpha_AX-SOUND-SMT.zip` — zip archive (1221968 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE20-001A_v0.9.0-alpha_AX-TAINT-CAP.zip` — zip archive (1350560 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE20-002A_v0.9.0-alpha_AX-TAINT-CAP.zip` — zip archive (1595999 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PHASE20-003A_v0.9.0-alpha_AX-TAINT-CAP.zip` — zip archive (1734875 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-PKG-001_v0.5.5_AXIOM0_OpenSource_Monorepo.zip` — zip archive (85134 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-RT-001_v0.3_Native_Runtime_Codegen_Cache_Infer.zip` — zip archive (39533 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-SRC-001_v0.7.0_Complete_Source_Snapshot.md` — plaintext source snapshot (339479 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-SWARM-001_v0.4_Swarm_Lens_CLI.zip` — zip archive (58792 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-SYNTH-001A_v1.2.0_AXIOM0_Monorepo.zip` — zip archive (312214 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-SYNTH-001B_v1.2.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (1132758 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-V1-001A_v1.0.0_AXIOM0_Monorepo.zip` — zip archive (284239 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-V1-001B_v1.0.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (1027865 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

- `03_Prototipos_e_Benchmarks/AX-V2-001A_v2.0.0_AXIOM0_Monorepo.zip` — zip archive (371177 bytes) — code tree in this repo supersedes it; binary archives are not published via the connector

- `03_Prototipos_e_Benchmarks/AX-V2-001B_v2.0.0_Source_Snapshot_Plaintext.md` — plaintext source snapshot (1380120 bytes) — redundant copy of code already in this tree; excluded to stay within the 16 MiB snapshot limit

Assets binários de imagem (.jpg/.png) não sobem pelo conector GitHub; os SVG em `docs/assets/` cobrem README e site. O `banner.png` (1280×640) fica para upload manual como social preview.
