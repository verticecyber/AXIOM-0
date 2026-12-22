---
title: Reauditoria adversarial — Fase 26, rodada corretiva 2
tier: archive
lang: pt
source: docs/project/auditoria-fase26/AX-PHASE26-REAUDIT_9DB85DF.md
html: documentacao/arquivo/auditoria-fase26/ax-phase26-reaudit-9db85df/index.html
---

# Reauditoria adversarial — Fase 26, rodada corretiva 2

Data: 15/12/2026 Repositório: verticecyber/AXIOM-0 Branch / HEAD: main / 9db85dfe345d7ce7ce44fa6663d19fe6b3341a3c Estado do checkout: limpo antes e depois dos gates. Nenhuma edição de código, publicação ou commit nesta auditoria.

## Parecer

## REPROVADO — bloqueador residual na varredura de PROVED

A segunda correção fecha os dois bypasses reproduzidos na rodada anterior: a varredura agora distingue ocorrências repetidas no mesmo contexto, e o teste Phase 5 só exclui o staging .docs-build da raiz. O coletor também passa sem ResourceWarning. Esses resultados foram reproduzidos pelas suítes.

Ainda assim, a varredura só vê tokens PROVED presentes como um único literal. Reproduzi em cópia temporária uma função que retorna PROVED por concatenação de "PRO" e "VED": o código emite o rótulo, mas a allowlist não percebe nenhuma ocorrência nova. Como o gate declara cobertura de todos os emissores PROVED sob axiomc/**, essa lacuna impede aprovar a completude da varredura.

Fase 26 permanece READY_FOR_REAUDIT. Não recomendo CLOSED_VERIFIED.

## Bloqueador

### BF26-R2-01 — status PROVED montado em runtime escapa do inventário

O coletor novo percorre constantes de string da AST e procura “PROVED” dentro de cada constante. No teste temporário, adicionei em axiomc/experimental/concat_probe.py:

```
def unauthorized_status():
    return "PRO" + "VED"
```

A função foi executada no harness: o valor retornado foi PROVED. O inventário permaneceu idêntico ao baseline e ao conjunto allowlisted.

Saída bruta:

```
{
  "checkout_inventory_matches_allowlist": true,
  "copied_inventory_matches_allowlist": true,
  "runtime_emitted_status": "PROVED",
  "new_sites_found": [],
  "stale_sites": [],
  "sweep_oracle_accepts_dynamic_proved_emitter": true
}
```

Limite desta evidência: não inseri esse emissor em uma rota de produção já chamada por API/CLI/MCP. A contraprova mostra que um emissor sob o próprio escopo recursivo do teste pode produzir o rótulo proibido sem que o sweep registre o sítio. Não afirmo que a aplicação atual já devolva esse status por uma superfície pública.

Correção mínima: centralizar estados em enumeração/valores tipados e proibir ou detectar composição dinâmica de tokens reservados; acrescentar uma mutação com concatenação cujo resultado seja PROVED e exigir que o gate falhe. Alternativamente, o gate precisa rastrear os pontos de emissão avaliáveis, em vez de apenas procurar substring em cada literal.

## Matriz da rodada corretiva 2

| Item | Evidência independente | Julgamento |
| --- | --- | --- |
| BF26-01 residual — ocorrência repetida na mesma função | A suíte inclui injeção same-function/same-literal e passa; o inventário agora inclui ordinal por contexto | Aprovado para esta variante |
| BF26-02 — marcador em .docs-build aninhado | Teste F26 cria marcador em axiomc/.docs-build e exige que Phase 5 o detecte; teste também confirma exclusão do staging na raiz | Aprovado |
| BF26-02 — condição real com staging raiz presente | Gerador oficial criou staging; a suíte completa passou e registrou auditoria de 5103 arquivos, zero marcadores | Aprovado no checkout |
| Sweep — status montado dinamicamente | Emissor PROVED por concatenação em novo módulo de axiomc/experimental; execução retorna PROVED, mas inventário/oracle não detectam mudança | Reprovado — BF26-R2-01 |
| R26-HYG-01 — handles do coletor | F26 com -W error::ResourceWarning passou sem warnings | Aprovado |
| Recibo swarm | Suíte F26 passou; o diff condiciona CONVERGED_VERIFIED ao arquiteto formal e tentativas aceitas PROVED; demonstração formal do full suite manteve o status formal | Aprovado nos casos cobertos; variantes runtime/fuzz cobertas pela suíte, não repetidas em harness independente |
| Upsert não-nó e outros ramos já corrigidos | Suíte F26 passou, incluindo regressões da rodada corretiva anterior | Aprovado pelos testes do checkout |
| Playground JS / site.js | Checagens estáticas passaram; a execução do harness foi pulada por falta de Node | Não verificado em runtime neste ambiente; condição declarada, sem alegação de verde incondicional |
| Documentação gerada | Gerador oficial strict passou; comparação dos diretórios resultou em 207 arquivos em cada lado, sem ausências e sem divergências de conteúdo | Aprovado quanto à reprodução do HTML commitado |
| Texto de estado público | Ainda diz “second corrective round in progress” em README, REMEDIATION, PLAN e docs de status, embora HEAD 9db85df publique a segunda rodada | Ressalva de precisão documental; READY_FOR_REAUDIT e vedação de fechamento estão corretos |

## Números brutos e ambiente

| Gate | Comando | Resultado |
| --- | --- | --- |
| Fase 26 | .venv/bin/python3 -m unittest tests.adversarial.test_phase26_tier_fidelity_suite | 30 testes OK em 7,690 s |
| Fase 26, warnings estritos | .venv/bin/python3 -W error::ResourceWarning -m unittest tests.adversarial.test_phase26_tier_fidelity_suite | 30 testes OK em 7,251 s, sem warnings |
| Fase 24, warnings estritos | .venv/bin/python3 -W error::ResourceWarning -m unittest tests.adversarial.test_phase24_zero_trust_suite | 14 testes OK em 5,065 s, sem warnings |
| Suíte completa | .venv/bin/python3 -m unittest discover -s tests -p "test_*.py" | 343 testes OK, 1 skip, zero falhas; 368,737 s |
| Playground JavaScript isolado | .venv/bin/python3 -m unittest tests.adversarial.test_postcycle_audit_regression_suite.TestPostCycleAudit.test_playground_detector_generic_and_executable | 1 teste, 1 skip; razão: node unavailable: detector validated statically |
| Documentação | .venv/bin/python3 scripts/build_documentacao.py --output /tmp/axiom-f26-9db85df-site-audit | MkDocs strict OK; 162 páginas-fonte, 207 arquivos, 24,18 MiB; MkDocs em 4,10 s |
| Comparação do HTML | Mesmo gerador com saída em work/f26-generated-docs-audit; comparação SHA-256 por arquivo | 207 arquivos commitados, 207 gerados; only_tracked=[], only_generated=[], different_count=0 |

Ambiente observado: Python 3.14.4; Z3 4.13.4; GCC 15.2.0; Node não instalado. MkDocs emitiu o aviso não fatal de fim de vida do tema Material em 5/5/2027. A suíte completa também emitiu ResourceWarning em testes de fases antigas (Phase 3, 4 e 14); F26 e F24 passaram isoladamente sob warnings estritos.

O skip do Node é explícito e o caso valida antes os predicados estáticos do site.js. O harness JavaScript de dez cenários não foi executado aqui. O relatório da rodada diz que opiniões Muse não foram recebidas como arquivos; não as tratei como evidência independente.

## Status documental

As superfícies mantêm Fase 26 em READY_FOR_REAUDIT e impedem CLOSED_VERIFIED, sem alegar aprovação. README (linha 103), REMEDIATION (bullet da Fase 26), PLAN e docs/study/status.html ainda descrevem a segunda rodada corretiva como em andamento, embora HEAD 9db85df publique essa rodada. GOV não foi atualizado neste commit e ainda preserva a nota anterior que situava a correção sobre c592887. O HTML gerado é byte a byte igual ao que o gerador oficial produz a partir das fontes; portanto, não há drift de build, mas a redação de status deve dizer “correção R2 publicada; aguardando reauditoria independente”.

## Limites

- Não validei o harness JS com Node; ele não está instalado neste ambiente.

- O swarm testado pelo conjunto existente é de loopback; não testei endpoint remoto.

- O timeout real de solver não foi provocado; permanece sintético.

- Não executei novamente a bateria manual completa de cada superfície já aprovada nas rodadas anteriores; nesta rodada executei as suítes atuais e a contraprova dinâmica do inventário.

- A saída de comparação HTML foi removida após a comparação; o checkout permaneceu limpo.

## Destravamento mínimo

- Corrigir BF26-R2-01 para detectar ou impedir estados reservados montados por concatenação e adicionar a mutação de regressão.

- Atualizar as superfícies de estado para dizer que a R2 foi publicada e aguarda reauditoria; preservar READY_FOR_REAUDIT e a vedação de CLOSED_VERIFIED.

- Executar o harness JS com Node em um dos validadores antes de alegar cobertura de runtime do B-R2-02.

- Reexecutar F26, suíte completa, F24 estrita e MkDocs strict após o ajuste do sweep.

Conclusão: as correções de ordinal, caminho aninhado e fechamento de arquivos passaram. O inventário ainda aceita um emissor dinâmico de PROVED; por isso, não aprovo CLOSED_VERIFIED.
