# ARCHITECTURE AUDIT REPORT — task-manager-api

## Fase 1 — Análise

- Base: `6d1ce6248c3e956801010a89d8bdaab48029bf30`. Caminhos e linhas relativos à raiz de `task-manager-api/` nesse commit.
- Stack: Python / Flask 3.0.0 e Flask-SQLAlchemy 3.1.1 declarados; SQLAlchemy transitivo sem lock. Runtime da aplicação não executado.
- Domínio: Task Manager: tarefas, usuários, categorias, autenticação e relatórios de produtividade.
- Arquitetura: Separação parcial models/routes/services/utils, mas rotas concentram consultas, regras, DTOs e transações; app cria tabelas ao importar.
- Banco: SQLite; tabelas: categories, tasks, users.
- Escopo: 15 arquivos fonte / 1158 linhas físicas. Inclui arquivos init vazios e seed; exclui skill, dependências, ambientes, git e bancos gerados.
- Entry point: `app.py`.
- Método: leitura semântica do código e inventário estático reproduzível em [inventory-project-3.json](inventory-project-3.json).
- Limites: nenhuma dependência instalada ou aplicação iniciada nesta fase. Não há resultados de boot, regressão ou CLI Claude Code; skill aplicada por leitura e raciocínio do agente Codex.

## Resumo

| CRITICAL | HIGH | MEDIUM | LOW | Total |
|---|---|---|---|---|
| 3 | 1 | 3 | 2 | 9 |

## Findings

### P3-F01 — [CRITICAL] MD5 de senha e hash no DTO público (AP04)

- Arquivo: `models/user.py:16-32`; `routes/user_routes.py:85-86`; `routes/user_routes.py:207-210`.
- Evidência: set/check_password usam MD5 e to_dict inclui password, reutilizado em create/detail/login.
- Impacto: Hash fraco vaza ao cliente e facilita ataque offline.
- Recomendação: Hash com salt seguro, DTO sem password e migração/reset das senhas legadas (T04). No Padrão 6, senhas novas e alteradas devem ter mínimo de 12 caracteres; contas legadas podem permanecer compatíveis no login até migração/rehash.
- Aceitação: Nenhum endpoint retorna senha/hash; login correto/errado e migração/reset testados; 11 caracteres são rejeitados e 12 aceitos em cadastro/alteração, com login legado preservado quando aplicável.

### P3-F02 — [CRITICAL] Autenticação fictícia e privilégios controlados pelo cliente (AP05)

- Arquivo: `routes/user_routes.py:44-78`; `routes/user_routes.py:119-122`; `routes/user_routes.py:207-211`.
- Evidência: Cadastro aceita role admin; update altera role sem autenticação; login devolve token previsível não verificado nas rotas.
- Impacto: Não há fronteira real de identidade ou privilégio; cliente escolhe papel administrativo.
- Recomendação: Token/sessão assinada com expiração, autorização por papel e cadastro público restrito (T05).
- Aceitação: Anônimo não eleva role; token adulterado/expirado recusado; acesso autorizado preservado.

### P3-F03 — [CRITICAL] Configuração com segredos fixos e debug público (AP02)

- Arquivo: `app.py:11-13`; `app.py:33-34`; `services/notification_service.py:7-10`.
- Evidência: App contém SECRET_KEY literal e debug=True com bind público; serviço SMTP contém credencial literal.
- Impacto: Configuração insegura e exposição de credenciais se serviço for utilizado.
- Recomendação: Extrair config e SMTP por ambiente, debug desligado; notificação injetável (T02).
- Aceitação: Sem segredos no fonte e debug false por padrão; nenhum SMTP real em testes.

### P3-F04 — [HIGH] Rotas acumulam acesso a dados e regras (AP08)

- Arquivo: `routes/task_routes.py:94-155`; `routes/report_routes.py:12-101`; `routes/user_routes.py:44-91`.
- Evidência: Handlers validam domínio, consultam entidades, agregam produtividade e fazem commit/rollback.
- Impacto: Camadas nominais não permitem testar regras sem contexto Flask/DB.
- Recomendação: Controllers coordenam; services validam casos de uso; models/repositories acessam dados; views serializam (T03).
- Aceitação: Rotas finas, serviços testáveis isoladamente e contratos preservados.

### P3-F05 — [MEDIUM] N+1 em listagens e relatórios (AP09)

- Arquivo: `routes/task_routes.py:16-59`; `routes/report_routes.py:53-64`; `routes/report_routes.py:158-165`; `routes/user_routes.py:11-23`.
- Evidência: Relações são consultadas por tarefa/usuário/categoria; len(u.tasks) pode lazy-load por usuário.
- Impacto: Custo cresce com cardinalidade mesmo com organização em pastas.
- Recomendação: Eager loading/consultas em lote e agregação SQL, respeitando identity map (T08).
- Aceitação: Medir query count com múltiplos usuários/tarefas; manter contagens e campos das respostas.

### P3-F06 — [MEDIUM] Tipos e conteúdo não validados consistentemente (AP10)

- Arquivo: `routes/task_routes.py:94-114`; `routes/task_routes.py:140-144`; `routes/task_routes.py:260-264`; `routes/report_routes.py:192-204`.
- Evidência: priority é comparada antes de validar tipo; tags aceita lista sem validar itens; int de filtros e corpo de update_category não são protegidos.
- Impacto: JSON de tipos inesperados e filtros textuais podem gerar 500.
- Recomendação: Validação compartilhada de objeto/tipos/enums/datas/tags com 400 (T09).
- Aceitação: priority string/bool, tags não-string, q/filtros inválidos e corpo nulo têm resposta controlada.

### P3-F07 — [MEDIUM] Uso de APIs legacy/deprecated (AP12)

- Arquivo: `routes/user_routes.py:29-29`; `routes/task_routes.py:67-67`; `models/user.py:14-14`; `models/task.py:16-17`.
- Evidência: Model.query.get é legacy no SQLAlchemy 2; datetime.utcnow ocorre em defaults e comparações.
- Impacto: Acumula dívida de compatibilidade e warnings; migração de datas descuidada pode quebrar comparações.
- Recomendação: Usar session.get e relógio UTC coerente após confirmar versões/armazenamento (T11).
- Aceitação: None/404 preservado; defaults e roundtrip SQLite coerentes; sem warnings das APIs substituídas na versão aplicável.

### P3-F08 — [LOW] Imports sem uso e agrupados (AP14)

- Arquivo: `app.py:7-7`; `models/task.py:3-3`; `utils/helpers.py:3-7`.
- Evidência: Módulos não usados são importados e diversas dependências agrupadas em uma linha.
- Impacto: Ruído dificulta entender dependências reais.
- Recomendação: Remover imports mortos e separar os necessários (T12).
- Aceitação: Checagem estática sem imports não usados e aplicação mantém importabilidade.

### P3-F09 — [LOW] DTO e cálculo de atraso duplicados (AP15)

- Arquivo: `routes/task_routes.py:17-39`; `routes/task_routes.py:69-81`; `routes/user_routes.py:162-185`; `models/task.py:21-36`.
- Evidência: Campos e condicionais de atraso são montados repetidamente em rotas apesar de métodos no model.
- Impacto: Mudança de representação ou política pode divergir entre endpoints.
- Recomendação: Serializer público e política de atraso reutilizáveis sem misturar HTTP com ORM (T12).
- Aceitação: Tarefa atrasada/feita/cancelada/sem prazo tem comportamento consistente nos endpoints.

## APIs deprecated

Query.get é documentado como legacy desde SQLAlchemy 2.0 (https://docs.sqlalchemy.org/en/20/orm/queryguide/query.html#sqlalchemy.orm.Query.get); a versão transitiva instalada deve ser confirmada antes da migração. datetime.utcnow é deprecated a partir de Python 3.12 (https://docs.python.org/3.12/library/datetime.html#datetime.datetime.utcnow); como o projeto não fixa Python, essa parte do finding é condicional ao runtime. Equivalentes: db.session.get(Model, id) e datetime.now(timezone.utc), com estratégia coerente para datas naive persistidas.

## Contratos e plano para a Fase 3

Preservar models, adicionar controllers/services/repositories por domínio e serializers de views; rotas ficam responsáveis pelo registro/middleware. Application factory/config, handler central, eager loading e validação compartilhada. Manter 22 pares método/path do inventário. Mudanças de segurança propostas: omitir password, substituir token fictício, cadastro público com papel user e alteração de roles restrita a admin autenticado. Definir permissões das operações antes de testes. Migração explícita de MD5 e timestamps (SQLite pode devolver naive); preservar IDs/dados, sem executar seed destrutivo. Validar todo CRUD, busca, stats, relatórios e categorias, com autorização e rollback.

### Inventário HTTP atual

Métodos implícitos HEAD/OPTIONS não contam como contratos explícitos. Paths abaixo são literais do fonte; não constituem validação de execução.

| Método | Path | Localização |
|---|---|---|
| GET | `/health` | `app.py:22` |
| GET | `/` | `app.py:26` |
| GET | `/reports/summary` | `routes/report_routes.py:12` |
| GET | `/reports/user/<int:user_id>` | `routes/report_routes.py:103` |
| GET | `/categories` | `routes/report_routes.py:157` |
| POST | `/categories` | `routes/report_routes.py:167` |
| PUT | `/categories/<int:cat_id>` | `routes/report_routes.py:190` |
| DELETE | `/categories/<int:cat_id>` | `routes/report_routes.py:211` |
| GET | `/tasks` | `routes/task_routes.py:11` |
| GET | `/tasks/<int:task_id>` | `routes/task_routes.py:65` |
| POST | `/tasks` | `routes/task_routes.py:85` |
| PUT | `/tasks/<int:task_id>` | `routes/task_routes.py:156` |
| DELETE | `/tasks/<int:task_id>` | `routes/task_routes.py:225` |
| GET | `/tasks/search` | `routes/task_routes.py:240` |
| GET | `/tasks/stats` | `routes/task_routes.py:273` |
| GET | `/users` | `routes/user_routes.py:10` |
| GET | `/users/<int:user_id>` | `routes/user_routes.py:27` |
| POST | `/users` | `routes/user_routes.py:42` |
| PUT | `/users/<int:user_id>` | `routes/user_routes.py:92` |
| DELETE | `/users/<int:user_id>` | `routes/user_routes.py:134` |
| GET | `/users/<int:user_id>/tasks` | `routes/user_routes.py:153` |
| POST | `/login` | `routes/user_routes.py:185` |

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
