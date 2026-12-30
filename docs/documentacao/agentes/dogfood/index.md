---
title: Pilotos dogfood AXIOM-0
tier: normative
lang: pt
source: docs/dogfood.md
html: documentacao/agentes/dogfood/index.html
---

# Pilotos dogfood AXIOM-0

Os dois pilotos usam dados sintéticos, Linux x86_64, CPython 3.11 ou 3.12 e SQLite. A instalação usa o wheel da candidata e o lock de runtime da versão de Python em um diretório independente do checkout.

## Instalação e preparo

```
python -m venv venv
venv/bin/python -m pip install --no-index --find-links "$WHEELHOUSE" \
  --require-hashes -r requirements-runtime-py312.lock
venv/bin/python -m pip install --no-index --no-deps "$WHEEL"
venv/bin/python prepare_phase44.py --output piloto
```

Para Python 3.11, use o lock py311. O script de preparo acompanha a entrega e materializa os recursos do wheel pelo F40. Ele publica os pacotes no registro local, resolve o lock, executa build offline e ativa o snapshot de entrada por prévia e aplicação autorizadas. Em `piloto/batch`, a política e o lock ficam ao lado de `ws`. Em `piloto/proxy`, os projetos F40 de contabilidade e autorização são separados. Os locks iniciais de referência estão em `examples/fubu_phase44`.

## Proxy MCP

```
venv/bin/axiom dogfood proxy serve --config piloto/proxy/config.json \
  --state-dir piloto/proxy-state
```

Envie um objeto JSON por linha. Use `tools/list` para listar as três ferramentas e `tools/call` para executar. A chamada abaixo registra quatro unidades.

```
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"f44_record","arguments":{"request_id":"tentativa-1","operation_key":"pedido-1","amount":4}}}
```

`f44_status` e `f44_resume` recebem `request_id` e `operation_key`. A chave ASCII identifica o pedido durável. Use um novo ID de correlação ao repetir a consulta. A política F40 inicial aceita inteiros de 1 a 8. O ledger F41 admite até três chaves novas por janela UTC de 60 s e reserva de um saldo total de 10 unidades. As recusas `TOOL_NOT_AUTHORIZED`, `QUOTA_EXCEEDED`, `BUDGET_EXCEEDED`, `KEY_CONFLICT` e `EFFECT_DISABLED` correspondem a fronteiras distintas. O recibo liga a política de ferramenta da admissão ao workspace de contabilidade, saldo e confirmação.

O preparo aceita `--profile consultable` ou `--profile opaque`. O fixture usa exclusivamente 127.0.0.1 e grava efeitos duráveis. Em consultável, `resume` pode obter confirmação pelo GET. No opaco, uma emissão que ficou sem confirmação mantém a reserva pendente. Em ambos, o cliente deve consultar a mesma chave após perder uma resposta. Para desativar efeitos e ler o estado:

```
venv/bin/axiom dogfood proxy disable --state-dir piloto/proxy-state
venv/bin/axiom dogfood proxy export --state-dir piloto/proxy-state --output estado.json
```

O export reúne o modo, saldo, operações admitidas, intenções, confirmações e contagens do fixture. O campo `export_sha256` é o SHA-256 do JSON canônico sem esse campo. Preserve os projetos, configuração e diretório de estado ao reiniciar.

## Lote

```
venv/bin/axiom dogfood batch ingest --workspace piloto/batch/ws \
  --store lote.sqlite3 --input l1.ndjson
venv/bin/axiom dogfood batch report --store lote.sqlite3 --json
venv/bin/axiom dogfood batch migrate --store lote.sqlite3
```

Cada frame tem até 16.384 bytes incluindo LF e contém `batch_id`, `sequence`, `key` e `amount`. O parser aceita `amount` de 0 a 1100 e a política inicial autoriza 0 a 1000. Reenvie a mesma linha após interrupção. Identidade e digest coincidentes retornam duplicata. Trocar o payload de uma identidade existente retorna `IDENTITY_CONFLICT`. O cursor aponta a maior sequência contínua persistida. O relatório v1 apresenta agregados globais. Em v2, inclui também os agregados por lote. Faça backup pelo mecanismo de backup do SQLite antes de migrar e confirme a versão, o relatório e a leitura do backup restaurado.

## Inspeção e mudança

Use o snapshot ativo para `axiom pkg workspace --root DIR graph --snapshot SHA --json` e use `context --snapshot SHA --target PACOTE@VERSAO:EXPORT --json` para ler a definição e o cone de impacto. O comando `axiom oracle describe` publica as entradas do oráculo. O `preview` de reparo examina uma proposta `replace_body` com casos válidos, vinculada ao alvo e à revisão. O `preview` do workspace recebe a autorização de escopo do operador. A aplicação exige o token esperado e um plano admitido. Consulte os manuais de workspace e oráculo para os schemas e exemplos completos.

As mudanças de política em `examples/fubu_phase44` usam `upgrade_package` e alteram a PRE de autorização. Preserve o lock antigo para a comparação e a revisão esperada para rollback. Prove compatibilidade e casos de comportamento no F40, depois exercite a ferramenta ou o ingest normal antes de registrar o upgrade. A versão do store de lote é independente da versão da política.
