# ARCHITECTURE AUDIT REPORT — code-smells-project

## Fase 1 — Análise

- Base: `6d1ce6248c3e956801010a89d8bdaab48029bf30`. Caminhos e linhas relativos à raiz de `code-smells-project/` nesse commit.
- Stack: Python / Flask 3.1.1 declarado; flask-cors 5.0.1 declarado. Runtime da aplicação não executado.
- Domínio: API de e-commerce: produtos, usuários, pedidos e relatório de vendas.
- Arquitetura: Módulos horizontais app/controllers/models/database; models reúne SQL, DTOs e regras de pedidos; entry point mistura rotas e acesso direto ao banco.
- Banco: SQLite; tabelas: itens_pedido, pedidos, produtos, usuarios.
- Escopo: 4 arquivos fonte / 780 linhas físicas. Inclui arquivos init vazios e seed; exclui skill, dependências, ambientes, git e bancos gerados.
- Entry point: `app.py`.
- Método: leitura semântica do código e inventário estático reproduzível em [inventory-project-1.json](inventory-project-1.json).
- Limites: nenhuma dependência instalada ou aplicação iniciada nesta fase. Não há resultados de boot, regressão ou CLI Claude Code; skill aplicada por leitura e raciocínio do agente Codex.

## Resumo

| CRITICAL | HIGH | MEDIUM | LOW | Total |
|---|---|---|---|---|
| 4 | 3 | 3 | 2 | 12 |

## Findings

### P1-F01 — [CRITICAL] SQL Injection em autenticação e busca (AP01)

- Arquivo: `models.py:105-113`; `models.py:285-299`.
- Evidência: Email/senha e filtros de busca são concatenados em SQL executado.
- Impacto: Entrada pode alterar predicados de autenticação e consulta.
- Recomendação: Parametrizar todas as queries e valores de filtros (T01).
- Aceitação: Login com payload de injection falha; nome com apóstrofo é salvo; busca não muda o predicado.

### P1-F02 — [CRITICAL] Segredo hardcoded e exposto no health (AP02)

- Arquivo: `app.py:6-9`; `controllers.py:264-290`.
- Evidência: Config define chave literal; health devolve secret_key e detalhes internos, inclusive debug.
- Impacto: Qualquer cliente lê segredo; debug público agrava exposição.
- Recomendação: Extrair config, desligar debug por padrão e reduzir health (T02).
- Aceitação: Health não contém secret_key/db_path; app usa configuração de ambiente.

### P1-F03 — [CRITICAL] Senhas em texto claro e nas respostas (AP04)

- Arquivo: `models.py:72-103`; `models.py:122-130`; `database.py:75-83`.
- Evidência: Usuários são persistidos sem hash e serializers incluem senha.
- Impacto: Leitura de usuários ou do banco revela credenciais.
- Recomendação: Hash adequado, DTO público sem senha e migração/reset dos dados legados (T04).
- Aceitação: Senha/hash ausentes de todas as respostas; login correto/errado e estratégia de migração testados.

### P1-F04 — [CRITICAL] Admin sem autorização e execução de SQL arbitrário (AP05)

- Arquivo: `app.py:47-78`.
- Evidência: Reset de tabelas e cursor.execute de SQL fornecido pelo cliente não exigem identidade/papel.
- Impacto: Cliente anônimo pode ler ou destruir dados.
- Recomendação: Bloquear SQL arbitrário e proteger reset com autorização admin verificada (T05).
- Aceitação: Anônimo/usuário comum não executa reset; SQL arbitrário retorna recusa mesmo autenticado.

### P1-F05 — [HIGH] Conexão SQLite global mutável sem teardown (AP07)

- Arquivo: `database.py:4-12`; `database.py:84-86`.
- Evidência: Uma conexão global usa check_same_thread=False e é reutilizada entre requests.
- Impacto: Transações e estado de requests podem interferir; lifecycle não fecha conexão.
- Recomendação: Conexão por contexto/factory com teardown (T07).
- Aceitação: Requests/apps isolados não compartilham conexão indevidamente; fechamento confirmado.

### P1-F06 — [HIGH] Pedido sem rollback e reserva de estoque segura (AP06)

- Arquivo: `models.py:133-169`.
- Evidência: Valida itens individualmente antes de gravar, não agrega produtos repetidos e não trata rollback em falha intermediária.
- Impacto: Itens duplicados/quantidades negativas podem violar estoque; erro pode deixar transação parcial aberta.
- Recomendação: Serviço transacional, validação positiva e reserva condicional; agrupar duplicatas (T06/T09).
- Aceitação: Duplicatas não ultrapassam estoque; falha injetada desfaz pedido, itens e reserva; concorrência testada.

### P1-F07 — [HIGH] Controllers com regras e efeitos de domínio (AP08)

- Arquivo: `controllers.py:24-58`; `controllers.py:188-216`; `controllers.py:237-252`.
- Evidência: Handler decide validações de produto, notificação de pedido e reação a mudança de status.
- Impacto: Fluxo de negócio depende de Flask e se dispersa entre controller e model.
- Recomendação: Extrair serviços por domínio; controller coordena HTTP e resultado (T03).
- Aceitação: Serviço testável sem request; contratos públicos de produto/pedido preservados.

### P1-F08 — [MEDIUM] Consultas N+1 ao listar pedidos (AP09)

- Arquivo: `models.py:171-232`.
- Evidência: Para cada pedido consulta itens e, para cada item, consulta nome de produto.
- Impacto: Custo de consultas cresce com pedidos e itens.
- Recomendação: Buscar itens/produtos por JOIN e agrupar por pedido; reutilizar listagem (T08).
- Aceitação: Mesma resposta para pedidos vazios e completos; número de consultas não cresce por item.

### P1-F09 — [MEDIUM] Validação inconsistente e tipos sem checagem (AP10)

- Arquivo: `controllers.py:24-58`; `controllers.py:64-93`; `controllers.py:111-125`.
- Evidência: Create verifica nome/categoria, update não aplica as mesmas regras; preços inválidos passam a float/comparações sem validação de tipo.
- Impacto: Entradas malformadas geram 500 ou gravam dados inconsistentes.
- Recomendação: Validador compartilhado create/update e tratamento de filtros (T09).
- Aceitação: JSON lista, preço string/NaN e categoria inválida retornam 400; create e update usam mesmas regras.

### P1-F10 — [MEDIUM] Erros repetidos expõem detalhes internos (AP11)

- Arquivo: `controllers.py:5-22`; `controllers.py:60-61`; `app.py:77-78`.
- Evidência: Diversos handlers retornam str(e) diretamente e duplicam catch genérico.
- Impacto: Falhas internas vazam detalhes SQL e respostas tornam-se inconsistentes.
- Recomendação: Handler central com códigos de domínio e mensagem pública sanitizada (T10).
- Aceitação: 400/404/409 mantidos e falha SQL vira 500 sem detalhes internos.

### P1-F11 — [LOW] Faixas de desconto sem nomes (AP13)

- Arquivo: `models.py:256-262`.
- Evidência: Limiares e percentuais são números literais no relatório.
- Impacto: A política comercial fica difícil de localizar e revisar.
- Recomendação: Extrair faixas nomeadas em política de desconto testável (T12).
- Aceitação: Testar fronteiras 1000/5000/10000 mantendo regra vigente.

### P1-F12 — [LOW] Serialização de produto duplicada (AP15)

- Arquivo: `models.py:12-22`; `models.py:31-41`; `models.py:304-314`.
- Evidência: Listagem, detalhe e busca repetem o mesmo DTO campo a campo.
- Impacto: Alterar representação exige edições múltiplas suscetíveis a divergência.
- Recomendação: Serializer público único para produto (T12).
- Aceitação: Campos de produto são consistentes nos três endpoints.

## APIs deprecated

Nenhuma API deprecated confirmada na leitura de sqlite3/Flask destes quatro arquivos. Vulnerabilidades de SQL e segredo não são deprecações.

## Contratos e plano para a Fase 3

Criar application factory/config; models por domínio; services para pedido, estoque e desconto; controllers finos e routes/views separados. Centralizar erros e lifecycle SQLite. Manter os 19 pares método/path inventariados, com mudanças explícitas: retirar senha/hash e segredo dos DTOs; bloquear SQL arbitrário; exigir autorização admin no reset. Acrescentar token verificável no login para administração, sem segredo padrão público. Não manter seed automático com credenciais fracas em ambiente normal. Planejar rehash/reset para usuários existentes, banco descartável nos testes e rollback do commit com backup antes de migração.

### Inventário HTTP atual

Métodos implícitos HEAD/OPTIONS não contam como contratos explícitos. Paths abaixo são literais do fonte; não constituem validação de execução.

| Método | Path | Localização |
|---|---|---|
| GET | `/produtos` | `app.py:11` |
| GET | `/produtos/busca` | `app.py:12` |
| GET | `/produtos/<int:id>` | `app.py:13` |
| POST | `/produtos` | `app.py:14` |
| PUT | `/produtos/<int:id>` | `app.py:15` |
| DELETE | `/produtos/<int:id>` | `app.py:16` |
| GET | `/usuarios` | `app.py:18` |
| GET | `/usuarios/<int:id>` | `app.py:19` |
| POST | `/usuarios` | `app.py:20` |
| POST | `/login` | `app.py:21` |
| POST | `/pedidos` | `app.py:23` |
| GET | `/pedidos` | `app.py:24` |
| GET | `/pedidos/usuario/<int:usuario_id>` | `app.py:25` |
| PUT | `/pedidos/<int:pedido_id>/status` | `app.py:26` |
| GET | `/relatorios/vendas` | `app.py:28` |
| GET | `/health` | `app.py:30` |
| GET | `/` | `app.py:32` |
| POST | `/admin/reset-db` | `app.py:47` |
| POST | `/admin/query` | `app.py:59` |

### Validação planejada e rollback

Após confirmação, criar testes de caracterização com banco temporário, executar boot HTTP real e todos os métodos/paths, casos de sucesso/erro e os testes de aceitação por finding. Registrar versões instaladas e saídas reais. Revisar diff por domínio, medir queries, injetar falhas transacionais e reauditar. Preservar auditoria original e anexar resolução/testes. Backup antes de migrar dados; reversão por commit próprio, sem force-push nem reset de trabalho do usuário.

## Confirmação

Status: **AGUARDANDO_CONFIRMACAO**.

Pergunta: **Confirma a Fase 3 deste plano de refatoração?**

Resposta humana: pendente. A solicitação inicial de implementar a tarefa não foi registrada como revisão dos relatórios ainda inexistentes.

Refatoração, boot e regressão: **NÃO EXECUTADOS nesta fase**.


## Resultado da Fase 3

**CONCLUÍDA após confirmação humana “sim”.** O checkpoint pendente acima é
registro histórico da Fase 2, antes da resposta do usuário. Ver
[confirmação](approval.md), [resolução de todos os findings e limitações](phase-3-validation.md)
e [resultados automáticos](phase-3-validation.json).
