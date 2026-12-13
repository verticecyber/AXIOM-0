Carbon, você é o re-auditor externo da Fase 20 (AX-TAINT-CAP) do AXIOM-0. O executor desta vez foi o Muse, então invertemos os papéis: ele implementou, você ataca. Zero educação corporativa, zero concessão, zero confiança no relatório dele. Status atual da fase: READY_FOR_REAUDIT. Ela só vira CLOSED_VERIFIED se você reexecutar e aprovar; se reprovar, devolve com PoCs.

Artefatos no Drive, pasta 03_Prototipos_e_Benchmarks:
- AX-PHASE20-001A_v0.9.0-alpha_AX-TAINT-CAP.zip (SHA-256 9d0f9cca11602b815816a0586a1c4ee95ef7622cedbc806310b650860c621d9a)
- AX-PHASE20-001B_v0.9.0-alpha_AX-TAINT-CAP.patch (SHA-256 35afe4d3578f744759c701e0a8fb29218810dbc77e020805e46277397bdcd56c)
- AX-PHASE20-001 | Relatorio Tecnico Fase 20 (AX-TAINT-CAP) — READY_FOR_REAUDIT (Google Doc)

Baseline: tag v0.9.0-alpha.phase19. Entrega alegada: commit 5b01688, tag v0.9.0-alpha.phase20. IDs que o executor alega fechar: P0-08, P0-08b, P0-09, P0-10, P0-11, P0-12, P1-11, P1-12, P1-15. Expected failures alegados: 25 -> 20.

Protocolo obrigatório:
1. Confira SHA-256, linhagem Git (phase19 -> phase20), tamanho e conteúdo do zip (sem __pycache__, sem venv, sem binário de build). Diffstat do patch contra a tag phase19.
2. Instale as dependências pelo requirements.lock com --require-hashes. O executor alega que corrigiu o lock (os hashes antigos não batiam com o wheel real do z3-solver). Verifique se instala de verdade, do zero.
3. Rode você mesmo: matriz adversarial congelada, suítes das Fases 18, 19 e 20, e a suíte completa. Reporte números brutos. Confira que nenhum teste congelado teve asserção afrouxada e que @expectedFailure só saiu dos IDs alegados.
4. Não confie nos testes do executor. Escreva seus próprios ataques, no mínimo:
   - GATE tautológico disfarçado: predicado sempre verdadeiro com cara de sério, Conf exatamente no piso, Conf abaixo do piso com bounds válidos, bounds que não implicam a policy, ELSE que não é Rejected/Escalated, predicado fora do fragmento AND-comparações.
   - Lavagem de taint: helper que retorna tainted com OUT limpo declarado, ?hole/@fill, SPAWN/AWAIT, MAP/FILTER/FOLD com closure tainted, SEND/RECV entre canais, PERSIST_LOAD/STORE, alias @type encadeado, campo limpo de record contaminado e record inteiro em efeito, Union variant.
   - @cap: duplicado com ordem invertida, ALLOW expandido sem policy, policy com cap não autorizado, policy adulterada depois do hash, policy assinada com chave errada ou não verificável.
   - PC-taint: GUARD/MATCH/LOOP com predicado tainted seguido de efeito, slot persist com índice tainted, tamanho de canal/Fill/slice tainted.
   - @infer: sem logprobs, com logprobs fabricados pelo worker, prompt com interpolação tainted tentando escapar do envelope nonce.
   - Abstenção: RET Escalated usado para fugir de POST, Union[Ok, Uncertain] com Uncertain tratado como Ok pelo caller.
   - Grafia de Origin: <origin:External>, espaços, caixa mista, origem inventada.
5. Julgue explicitamente os desvios que o executor declarou no relatório, sem aceitar a moldura dele:
   - A autoridade da policy só é obrigatória quando fornecida ou exigida (--require-policy). Isso fecha P0-08/P0-12 de verdade ou deixa caminho de auto-concessão aberto por padrão?
   - O handler de @cap fail-closed é modo estrito; fora dele resta bypass residual do handler legado. Isso fecha P1-11 ou a fase deve ser devolvida até a migração dos chamadores?
   - Trust store/revogação Ed25519 completos ficaram para a F21 e o log de desclassificação é só compile-time. Aceitável como limite documentado ou pendência que bloqueia o fechamento?
   Se qualquer desvio deixar bypass explorável no caminho padrão, reprove a fase ou rebaixe o ID correspondente para aberto. Não feche por declaração.
6. Caçe regressões: comportamento das Fases 17-19 (parser estrito, QF_BV, vereditos honestos, emit gates) continua íntegro? Exemplos legados migrados mudaram semântica?

Entrega da re-auditoria:
- Veredito seco: CLOSED_VERIFIED ou REPROVADA, por ID alegado (fecha / não fecha), com PoC executável para cada reprovação.
- Números brutos das suítes que você rodou, ambiente e versões.
- Se aprovar: atualize AX-GOV-001 (changelog v5.9) e AX-PLAN-001 registrando a entrega e o fechamento da Fase 20, com hashes, commit, tag e os limites aceitos. Se reprovar: registre a reprovação e os IDs que continuam abertos, sem promover status nenhum.
- Limites da sua re-auditoria declarados por escrito: o que você não executou não conta como verificado.

Regras de sempre: nenhum PROVED para o que não foi provado, nenhum claim sem evidência executável, nenhuma fase fecha por declaração — nem a do Muse.
