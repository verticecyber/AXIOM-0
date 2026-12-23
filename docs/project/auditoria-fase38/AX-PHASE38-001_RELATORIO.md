# F38 - relatorio de execucao parcial

Este documento registra trabalho incompleto. F38 nao esta pronta para
reauditoria. Base 07f1678db645e735ce64627db84162d0efb3bc7e; trabalho
retomado na branch f38/exec sobre ac92f8f90593eabf3a83ed54a5427a3b3fd8e0c6,
com alteracoes preexistentes no worktree. A execucao anterior foi interrompida
por limite de uso, conforme o prompt de retomada. A abertura autorizada esta
em AX-PHASE38-000_ABERTURA.md.

| Gate | Ambiente / revisao | Positivo e contraprova | Observado e evidencia | Estado |
|---|---|---|---|---|
| G38-INSTALL | CPython 3.11 e 3.12, revisoes anteriores | Instalacao limpa e CLI/MCP | Resultados relatados pelo Terra no prompt de retomada; logs brutos ainda nao localizados nesta sessao. Recusa 3.10 independente relatada sem log disponivel. | Pendente revalidacao e recibos |
| G38-CI | Local e GitHub | Smoke/full e runner real | Workflow existe; runner remoto nao observado. | Pendente |
| G38-SITE | Worktree parcial sobre ac92f8f | Corpus estrutural e mutacoes | Gate rascunho cobre apenas 13 espelhos e nao satisfaz corpus; Pages da base foi relatado 10/10, nao e Pages do candidato. | Pendente |
| G38-PILOTOS | Python 3.12.12, worktree parcial sobre ac92f8f | Prova e fixtures no teste; contraprovas de POST | Suite desta sessao: evidencias/suite-f38-parcial-py312.txt, 5 testes OK. Contraprovas das POST dos pilotos foram relatadas pela sondagem independente anterior; logs brutos ainda nao localizados. | Pendente validacao completa |
| G38-BASELINE | Fixture local no Python 3.12.12 | CLI prova, executa 7, rejeita POST falsa e volta a provar; recibos inconsistentes recusados | Mesma suite; fixture e sintetica e nao e sessao fria. | Pendente sessao real autorizada e recibo comprovavel |

A sessao de implementacao conhece a tarefa e nao pode contar como agente
frio. A acao minima externa para G38-BASELINE e Juan disponibilizar sessao
separada autorizada ou recibo comprovavel. GitHub Actions e Pages do candidato
exigem publicacao/autorizacao e readback externo; nenhuma dessas evidencias
foi presumida.

O ledger e projecoes ainda precisam da transicao de execucao. F17-37 devem
permanecer fechadas e F39-44 planejadas. O rascunho de fidelidade preexistente
deve ser preservado e concluido; exemplos precisam de site regenerado e
controle de descoberta. Faltam gates estruturais e mutacoes, dois builds,
smoke/full, gates herdados, duas passagens make test, validacao final no HEAD,
revisao do diff e arvore limpa. O git diff --check inicial reportou espacos
finais nos HTML gerados ja modificados; tratar no builder sem descartar o
trabalho preexistente.

Cortes pre-aprovados: social preview, topics, Discussions, rotulos
administrativos, polimento visual e metricas extras nao necessarias para
os gates. A arquitetura e o limite de tres rodadas corretivas permanecem
inalterados. Nenhuma promocao, push, PR ou publicacao foi executada.
