# Auditoria Arquitetural — task-manager-api

- **Status do snapshot de auditoria da Fase 2:** concluída; naquele momento, nenhum arquivo de aplicação havia sido modificado. **Estado atual da Fase 3 (2026-12-23): INCOMPLETE**; ver a atualização mais recente no fim deste relatório.
- **Revisão/branch:** snapshot inicial indicava `work/refactor-arch-challenge`; SHA não registrado neste relatório.
- **Escopo:** `app.py`, `database.py`, `requirements.txt`, `README.md`, `models/`, `routes/`, `services/` e `utils/helpers.py`.
- **Stack:** Python (versão do runtime não declarada), Flask `3.0.0`, Flask-SQLAlchemy `3.1.1`, Flask-CORS `4.0.0`, Marshmallow `3.20.1`; SQLite via SQLAlchemy.
- **Domínio:** API de gerenciamento de tarefas, usuários, categorias, notificações e relatórios.
- **Arquivos examinados:** 14 arquivos (manifesto, README, aplicação/database, 3 modelos, 3 módulos de rotas, 2 arquivos de serviços e helpers; inventário do escopo obtido via arquivos versionados).
- **Testes/boot descobertos:** README orienta instalar `requirements.txt`, executar `seed.py` e iniciar `app.py`. Nenhum comando de instalação, seed, teste ou boot foi executado nesta fase.

## Arquitetura atual e fluxo de requisição

- `app.py` cria/configura a aplicação, fixa URI do SQLite e chave Flask, configura CORS, registra blueprints, cria tabelas durante o import e inicia o servidor de desenvolvimento em `0.0.0.0` com debug quando executado diretamente.
- `routes/` contém endpoints, validação de payload, consultas ORM, regras de negócio, serialização, loops de agregação, commits e impressão de logs.
- `models/` define entidades e alguns helpers; `User.to_dict()` inclui o campo de senha e `User.set_password()`/`check_password()` usam MD5. `Task.is_overdue()` existe, enquanto a regra equivalente também é repetida nas rotas.
- `services/notification_service.py` implementa envio SMTP e armazenamento de notificações em uma lista local; credenciais SMTP estão definidas no código. Não foi observado no escopo um ponto de chamada desse serviço.
- Fluxo representativo: `POST /tasks` → handler valida campos parcialmente, consulta usuários/categorias, cria `Task`, faz commit e monta resposta. Transporte, validação de domínio, persistência, orquestração e resposta HTTP ficam concentrados no handler.
- Nenhum middleware/decorator de autenticação/autorização foi observado nas rotas e na composição examinadas. A constatação é limitada ao código deste escopo; não avalia proxy ou infraestrutura externa.

## Inventário de rotas (contrato observado no código-fonte)

| Método | Caminho | Handler/arquivo | Resposta/status evidenciados no código | Mutação/perigo/autorização |
|---|---|---|---|---|
| GET | `/` | `app.index` — `app.py:26-28` | 200 com mensagem e versão | Leitura; sem autorização observada |
| GET | `/health` | `app.health` — `app.py:22-24` | 200 com status e timestamp | Leitura; sem autorização observada |
| GET | `/tasks` | `get_tasks` — `routes/task_routes.py:11-63` | 200 array; exceção → 500 genérico | Lista todos sem paginação, consulta user/category por tarefa; sem autorização observada |
| GET | `/tasks/<int:task_id>` | `get_task` — `routes/task_routes.py:65-83` | 200 objeto ou 404 | Leitura; sem autorização observada |
| POST | `/tasks` | `create_task` — `routes/task_routes.py:85-154` | 201 objeto; validação → 400; referência ausente → 404; persistência → 500 | Cria task e aceita IDs de user/category do cliente após existência; sem autorização observada |
| PUT | `/tasks/<int:task_id>` | `update_task` — `routes/task_routes.py:156-223` | 200 objeto; inválido → 400; ausente → 404; persistência → 500 | Atualiza task e associações; sem autorização/propriedade observada |
| DELETE | `/tasks/<int:task_id>` | `delete_task` — `routes/task_routes.py:225-238` | 200 mensagem; ausente → 404; falha → 500 | Exclui task; sem autorização/propriedade observada |
| GET | `/tasks/search` | `search_tasks` — `routes/task_routes.py:240-271` | 200 array; conversões inválidas de `priority`/`user_id` podem falhar sem tratamento | Busca sem limite/paginação; sem autorização observada |
| GET | `/tasks/stats` | `task_stats` — `routes/task_routes.py:273-299` | 200 objeto de contagens/taxa | Lê todos os registros para calcular atrasos; sem autorização observada |
| GET | `/users` | `get_users` — `routes/user_routes.py:10-25` | 200 array com contagem de tasks | Lista usuários; sem autorização observada |
| GET | `/users/<int:user_id>` | `get_user` — `routes/user_routes.py:27-40` | 200 com usuário e tasks ou 404 | Serializa via `User.to_dict()` incluindo senha/hash, ver F-3; sem autorização observada |
| POST | `/users` | `create_user` — `routes/user_routes.py:42-90` | 201 objeto; validação → 400; e-mail duplicado → 409; falha → 500 | Cria usuário e aceita role do payload, ver F-1; resposta inclui senha/hash, ver F-3; sem autorização observada |
| PUT | `/users/<int:user_id>` | `update_user` — `routes/user_routes.py:92-132` | 200 objeto; inválido → 400; ausente → 404; falha → 500 | Altera dados, senha, role e active; resposta inclui senha/hash; sem autorização/propriedade observada |
| DELETE | `/users/<int:user_id>` | `delete_user` — `routes/user_routes.py:134-151` | 200 mensagem; ausente → 404; falha → 500 | Exclui usuário e suas tasks em transação ORM; sem autorização observada |
| GET | `/users/<int:user_id>/tasks` | `get_user_tasks` — `routes/user_routes.py:153-183` | 200 array ou 404 | Lê tasks por ID informado; sem autorização/propriedade observada |
| POST | `/login` | `login` — `routes/user_routes.py:185-212` | 200 com usuário e token literal previsível; credencial inválida → 401; usuário inativo → 403; payload incompleto → 400 | Autentica usuário; resposta inclui hash via `to_dict()` e token não assinado; sem middleware que valide token observado |
| GET | `/reports/summary` | `summary_report` — `routes/report_routes.py:12-101` | 200 com overview, distribuições, atrasos, atividade e produtividade | Carrega todos os tasks e consulta tasks por usuário; sem autorização observada |
| GET | `/reports/user/<int:user_id>` | `user_report` — `routes/report_routes.py:103-155` | 200 com usuário/estatísticas ou 404 | Dados de outro usuário podem ser consultados por ID; autorização/propriedade não observada |
| GET | `/categories` | `get_categories` — `routes/report_routes.py:157-165` | 200 array | Consulta contagem de tasks por categoria; sem paginação/autorização observada |
| POST | `/categories` | `create_category` — `routes/report_routes.py:167-188` | 201 objeto; validação → 400; falha → 500 | Cria categoria; sem autorização observada |
| PUT | `/categories/<int:cat_id>` | `update_category` — `routes/report_routes.py:190-209` | 200 objeto; ausente → 404; falha → 500 | Atualiza categoria; sem autorização observada |
| DELETE | `/categories/<int:cat_id>` | `delete_category` — `routes/report_routes.py:211-223` | 200 mensagem; ausente → 404; falha → 500 | Exclui categoria; sem autorização observada |

O inventário é derivado do código-fonte e não comprova boot ou resposta em runtime.

## Achados (maior severidade primeiro)

### [HIGH] F-1 — Endpoints de usuário permitem atribuir role privilegiado sem autorização — `task-manager-api/routes/user_routes.py:42-79, 92-125`; `app.py:15-20`
- **Evidência:** a criação aceita `role` no payload (incluindo `admin` e `manager`) e persiste esse valor; a atualização também permite alterar `role` e `active`. A composição registra os blueprints sem middleware de autenticação/autorização visível.
- **Cenário/impacto:** um cliente sem prova de identidade pode criar uma conta com papel privilegiado ou alterar o papel/estado de uma conta pelo endpoint de usuário. Não foi observada checagem de autorização nessas operações.
- **Por que esta severidade:** a fronteira HTTP permite escrita em atributos usados para representar privilégio sem controle de acesso no código examinado.
- **Recomendação:** autenticar todas as operações privadas; permitir criação pública somente com papel básico; exigir autorização administrativa para alterar papel/estado; não confiar em `role` enviado pelo cliente.
- **Compatibilidade:** manter os endpoints e a representação de usuário; alterações de role/admin passam a exigir credenciais e permissões explícitas.

### [HIGH] F-2 — Senhas são armazenadas com MD5 — `task-manager-api/models/user.py:27-32`
- **Evidência:** `set_password()` armazena `hashlib.md5(...).hexdigest()` e `check_password()` compara com o mesmo hash rápido, sem KDF específico para senha nem salt individual configurado.
- **Cenário/impacto:** se o banco ou backup for obtido, hashes baratos de calcular podem ser testados em grande escala contra senhas comuns/fracas; o endpoint ainda aceita senha mínima de quatro caracteres.
- **Por que esta severidade:** todas as credenciais persistidas usam algoritmo inadequado para armazenamento de senha, com risco de comprometimento de contas.
- **Recomendação:** adotar KDF de senha suportada e adequada à stack (ex.: funções de hash/verificação do Werkzeug), planejar migração/re-hash no login e aumentar política de senha sem expor credenciais.
- **Compatibilidade:** manter sucesso/falha do login; migração explícita e progressiva, sem resetar contas nem alterar o banco de forma destrutiva.

### [HIGH] F-3 — Serializador de usuário devolve senha/hash em respostas HTTP — `task-manager-api/models/user.py:16-25`; `routes/user_routes.py:27-40, 74-90, 92-132, 185-212`
- **Evidência:** `User.to_dict()` inclui `password`; `get_user`, criação, atualização e login retornam esse dicionário. O hash é o valor armazenado após `set_password()`.
- **Cenário/impacto:** chamadas a esses endpoints expõem a credencial armazenada (hash atual), permitindo coleta em massa por operações de usuário e uso em tentativas offline se a resposta for capturada.
- **Por que esta severidade:** campo de autenticação cruza diretamente a fronteira HTTP, sem necessidade funcional para clientes.
- **Recomendação:** substituir `to_dict()` por serializador público allowlist que jamais inclua senha/hash; usar DTOs distintos para respostas administrativas e públicas; testar que nenhuma resposta contém o campo.
- **Compatibilidade:** remoção da propriedade sensível é uma mudança intencional de segurança; preservar os demais campos e status válidos.

### [HIGH] F-4 — Servidor inicia com debug habilitado e escuta em todas as interfaces — `task-manager-api/app.py:33-34`
- **Evidência:** ao executar o comando de inicialização documentado, `app.run()` usa `debug=True` e `host='0.0.0.0'`, sem distinção de ambiente.
- **Cenário/impacto:** se o host/porta forem alcançáveis por uma rede não confiável, o servidor de desenvolvimento e diagnósticos de debug ficam expostos além de loopback; o código não restringe esse modo a desenvolvimento local.
- **Por que esta severidade:** a configuração amplia a superfície de ataque de deployment e pode divulgar detalhes internos; o risco depende da exposição de rede, que não foi testada.
- **Recomendação:** desabilitar debug por padrão; servir por WSGI de produção; configurar host/porta explicitamente por ambiente e não expor o servidor de desenvolvimento em rede compartilhada.
- **Compatibilidade:** manter porta/rotas no ambiente local; comportamento de produção deve ser definido pelo servidor WSGI/configuração de deployment.

### [MEDIUM] F-5 — Token de login é literal previsível e não há validação de bearer observável — `task-manager-api/routes/user_routes.py:207-211`; `app.py:15-20`
- **Evidência:** o login retorna uma string formada por prefixo fixo e ID do usuário; não há assinatura, expiração ou middleware de autenticação registrado na aplicação examinada.
- **Cenário/impacto:** consumidores que usem esse campo como bearer token não recebem uma credencial criptograficamente verificável; IDs previsíveis permitem reproduzir o formato. Também não há proteção de rotas derivada desse token visível no servidor.
- **Por que esta severidade:** o login aparenta emitir uma credencial, mas o valor não prova autenticidade e não está associado a autorização de endpoints no escopo observado.
- **Recomendação:** emitir sessão/token assinado por biblioteca consolidada com expiração e validação, ou usar sessão server-side; proteger rotas privadas e não serializar hash junto do token.
- **Compatibilidade:** clientes precisarão migrar do valor demonstrativo para fluxo real de autenticação; documentar expiração e erros de autorização.

### [MEDIUM] F-6 — Listagem de tasks é ilimitada e faz consultas por linha — `task-manager-api/routes/task_routes.py:11-63`; `models/task.py:20-21`
- **Evidência:** `Task.query.all()` carrega todas as tarefas; dentro do loop consulta `User` e `Category` separadamente para cada item. Não há paginação ou limite na resposta.
- **Cenário/impacto:** com `N` tarefas, a rota faz até `1 + 2N` consultas e materializa todos os resultados em memória, aumentando latência e consumo conforme cresce o banco.
- **Por que esta severidade:** custo não limitado em uma rota de leitura normal e padrão query-per-row confirmado no código.
- **Recomendação:** definir paginação ordenada e limite; usar relações/eager loading ou consultas agrupadas compatíveis com a versão instalada; manter os nomes de campos atuais.
- **Compatibilidade:** adicionar parâmetros opcionais com defaults/documentação e preservar o shape dos objetos de tarefa.

### [MEDIUM] F-7 — Relatório de resumo carrega todos os dados e consulta tarefas por usuário — `task-manager-api/routes/report_routes.py:12-101`
- **Evidência:** carrega todas as tarefas para calcular atrasos, carrega todos os usuários e, para cada usuário, consulta e materializa novamente suas tasks; o relatório inclui toda a lista de tarefas atrasadas e produtividade de todos os usuários.
- **Cenário/impacto:** o custo de memória/consultas cresce com o conjunto completo de tarefas e usuários, e o endpoint não limita o volume do relatório.
- **Por que esta severidade:** endpoint de relatório tem agregação por linha e pode sofrer degradação com crescimento normal do banco.
- **Recomendação:** calcular contagens e agregados no banco, consultar em lote e limitar/paginar os detalhes de atrasos; manter os campos de resumo estáveis.
- **Compatibilidade:** conservar contagens/nomes do relatório; definir limites e paginação para coleções de detalhes.

### [MEDIUM] F-8 — Parâmetros de busca numéricos inválidos não são tratados como erro de validação — `task-manager-api/routes/task_routes.py:240-271`
- **Evidência:** `priority` e `user_id` são convertidos com `int()` diretamente; o handler não captura `ValueError` nem retorna 400.
- **Cenário/impacto:** query string com valor não numérico alcança `int()` e gera exceção não tratada pelo handler, resultando em resposta 500 em vez de erro de cliente previsível.
- **Por que esta severidade:** entrada malformada causa resposta 500 e stack de erro do servidor, embora não haja alteração persistida.
- **Recomendação:** validar formato, intervalo e tipo antes da consulta; responder 400 com mensagem segura e consistente.
- **Compatibilidade:** buscas válidas continuam com o mesmo filtro e formato; entrada inválida passa a retornar 400.

### [MEDIUM] F-11 — Credenciais SMTP estão codificadas no serviço de notificação — `task-manager-api/services/notification_service.py:4-19`
- **Evidência:** o serviço define usuário e senha SMTP como literais de instância e os passa diretamente a `server.login()`. Os valores não são reproduzidos aqui e sua validade/atividade não foi verificada.
- **Cenário/impacto:** caso a credencial seja válida em algum ambiente, leitores do repositório ou artefatos de distribuição podem usá-la para acessar a conta SMTP; mesmo que seja fixture, o código não separa configuração de demonstração e produção.
- **Por que esta severidade:** segredo operacional é consumido diretamente de um valor embutido; impacto depende da validade real, que permanece não confirmada.
- **Recomendação:** carregar segredo do ambiente/secret manager com validação no startup e sem log; rotacionar se a credencial tiver sido real, e substituir fixtures por valores explicitamente inertes.
- **Compatibilidade:** preservar o envio e o tratamento de falha; configuração ausente deve falhar de modo seguro sem imprimir o segredo.

### [LOW] F-9 — Regra de atraso repetida em handlers apesar de existir no modelo — `task-manager-api/routes/task_routes.py:30-39, 71-80`; `routes/user_routes.py:171-180`; `models/task.py:50-61`
- **Evidência:** a condição de atraso/status é implementada repetidamente nas rotas, enquanto `Task.is_overdue()` contém regra equivalente no modelo.
- **Cenário/impacto:** alteração futura de regra pode atualizar alguns endpoints e deixar outros com definição diferente de atraso.
- **Por que esta severidade:** risco de manutenção e divergência, sem defeito de comportamento específico comprovado no snapshot.
- **Recomendação:** centralizar a regra no serviço/domínio ou propriedade do modelo e reutilizá-la nos serializadores; evitar misturar regra de negócio em cada handler.
- **Compatibilidade:** preservar o valor booleano `overdue` e o tratamento de tasks concluídas/canceladas.

### [LOW] F-10 — Imports não utilizados em módulos de rota — `task-manager-api/routes/task_routes.py:7`; `routes/report_routes.py:8`
- **Evidência:** `json`, `os`, `sys` e `time` são importados no módulo de tasks sem referência no restante do arquivo; `json` também é importado e não referenciado no módulo de relatórios.
- **Cenário/impacto:** ruído de manutenção e dependências aparentes desnecessárias; sem falha funcional direta confirmada.
- **Por que esta severidade:** limpeza localizada, sem impacto material no contrato ou na segurança.
- **Recomendação:** remover imports após confirmar novamente referências no arquivo inteiro e ausência de uso dinâmico.
- **Compatibilidade:** nenhuma mudança de comportamento esperada.

## Revisão de APIs deprecated

- **APIs deprecated/removidas confirmadas:** nenhuma confirmada nesta auditoria estática.
- **Candidato não confirmado:** há chamadas `Model.query.get()` em vários handlers. `requirements.txt` fixa Flask-SQLAlchemy `3.1.1`, mas não fixa a versão transitiva efetivamente resolvida de SQLAlchemy e não foi consultado um changelog oficial para essa resolução. Portanto, este relatório não classifica `Query.get()` como deprecated.
- **Limitações:** não foram instaladas dependências nem executados testes de compatibilidade; nenhuma substituição de API foi proposta sem confirmar versão e semântica de retorno/exceção.

## Contagem de severidade

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 0 | 4 | 5 | 2 | 11 |

## MVC proposto

- `app.py`/`create_app()`: composição, configuração validada por ambiente, registro de blueprints e error handlers; sem criação de schema como efeito colateral de import.
- `routes/`: mapeamento de URLs/métodos, parsing de transporte, autenticação/autorização e serialização pública.
- `controllers/` (ou funções de rota enxutas, idiomáticas ao Flask): delegação dos casos de uso e tradução de resultados/erros HTTP.
- `services/`: casos de uso de tarefas, usuários, categorias e relatórios; política de autorização e regras de atraso/estado; transações quando necessárias.
- `repositories/` ou consultas nos modelos: persistência, agregações e eager loading, sem objetos `request`/`jsonify`.
- `models/`: entidades e invariantes locais; serialização pública separada da entidade.
- `services/notification_service.py`: credenciais configuradas externamente, cliente SMTP gerenciado/fechado com segurança e observabilidade redigida.

## Plano de validação (não executado na Fase 2)

1. Usar configuração isolada e banco SQLite temporário/em memória; não executar `seed.py` contra banco existente nem usar `tasks.db` de dados reais.
2. Criar dados sintéticos e testar serialização (nenhuma senha/hash), hash/verificação de senha, role básico/admin e acesso sem autenticação.
3. Fazer boot de teste com debug desligado para configuração de produção; exercitar os métodos/status/shape do inventário em banco descartável.
4. Testar paginação/eager loading, agregações de relatório, query string numérica inválida e respostas seguras de falha.
5. Testar notificação com servidor SMTP mockado e credenciais de teste; nunca enviar e-mail real nem imprimir valores de segredo.
6. Confirmar versão SQLAlchemy efetivamente resolvida e consultar documentação oficial antes de classificar ou substituir qualquer API deprecated.

## Gate de aprovação

Nenhum código da aplicação foi alterado. A Fase 2 está completa para este projeto. Aguardar confirmação humana explícita e específica antes de iniciar a Fase 3/refatoração.

## Registro histórico de implementação e validação — 2026-12-22 (superado pela atualização de 2026-12-23)

Esta seção complementa o snapshot histórico da Fase 2 acima; não reescreve os achados originais. As referências, contagens e severidades da Fase 2 permanecem evidência histórica do baseline anterior à refatoração, não uma afirmação de que todos esses defeitos continuam presentes no código atual.

### Rotas e cobertura preparada

A revisão anterior à implementação de autenticação registrava 22 pares método/caminho: `GET /`, `GET /health`; `GET /tasks`, `POST /tasks`, `GET /tasks/<int:task_id>`, `PUT /tasks/<int:task_id>`, `DELETE /tasks/<int:task_id>`, `GET /tasks/search`, `GET /tasks/stats`; `GET /users`, `POST /users`, `GET /users/<int:user_id>`, `PUT /users/<int:user_id>`, `DELETE /users/<int:user_id>`, `GET /users/<int:user_id>/tasks`, `POST /login`; `GET /reports/summary`, `GET /reports/user/<int:user_id>`; `GET /categories`, `POST /categories`, `PUT /categories/<int:cat_id>`, `DELETE /categories/<int:cat_id>`. O código-fonte atual inclui também `POST /logout`, totalizando 23 pares método/caminho.

`test_app.py` foi ampliado para conferir o registro das rotas e incluir testes de contrato HTTP com dados sintéticos. O arquivo atual também contém casos de autenticação/autorização, inclusive acesso admin às tarefas aninhadas de outro usuário, e o contrato agora contempla os 23 pares. Os endpoints DELETE são exercitados apenas com IDs sentinela inexistentes e o SMTP continua mockado. A suíte e as asserções adicionadas para a política de autenticação não foram executadas após as últimas mudanças; a existência de testes no arquivo não é evidência de aprovação.

### Validação executada e bloqueada

- Uma verificação de sintaxe por `ast.parse` em `test_app.py` concluiu com sucesso.
- Na raiz de `task-manager-api`, `python3 -m unittest -v test_app` não conseguiu importar a suíte: `ModuleNotFoundError: No module named 'sqlalchemy'`. O comando `python` também não está disponível neste ambiente.
- Não foram instaladas dependências. Por isso, os testes de integração com Flask/SQLAlchemy e o boot isolado do servidor não puderam ser executados; nenhuma requisição de endpoint foi observada em runtime.
- A validação de boot permanece pendente até que exista um ambiente autorizado com as dependências listadas em `requirements.txt`. Não foi usado o banco padrão `tasks.db`, não foi executado `seed.py`, nenhum e-mail real foi enviado e nenhum DELETE de sucesso foi chamado.

### Situação dos critérios de aceite

- **Fase 1 — detecção da stack:** atendida no relatório histórico (Python, Flask, Flask-SQLAlchemy/SQLAlchemy e SQLite).
- **Fase 2 — mínimo de cinco achados e pelo menos um HIGH/CRITICAL:** atendida no baseline histórico (11 achados, incluindo 4 HIGH).
- **Fase 3 — aplicação funcionando após a refatoração:** **não verificada**. A suíte foi preparada para cobrir todos os 22 pares de rota/método, mas sua execução e o boot do servidor foram bloqueados pela ausência de SQLAlchemy no ambiente. Portanto, este relatório não declara o critério da Fase 3 como atendido.

Não se atualiza aqui o status individual dos achados históricos como “aberto” ou “mitigado”; isso exigiria uma revisão completa do código atual e evidência de validação adequada. A ausência de execução nesta etapa não prova que a aplicação esteja quebrada, apenas deixa o critério de funcionamento sem comprovação.

## Registro histórico da Fase 3 — validação posterior — 2026-12-22 (anterior à política de 12 caracteres e à validação atual)

Esta atualização substitui, para o estado atual da Fase 3, a seção histórica acima que não tinha evidência de runtime. O snapshot e a contagem da Fase 2 permanecem históricos.

### Dependências, testes e runtime

- As dependências declaradas em `task-manager-api/requirements.txt` foram instaladas com sucesso em um virtualenv temporário, sem usar o ambiente do repositório.
- `python -m unittest -v test_app` e `python -m unittest discover -v` foram executados nesse virtualenv: **13 testes passaram, 0 falharam**. Os testes usam SQLite em memória/dados sintéticos; verificam contratos HTTP e rejeitam operações DELETE com um ID sentinela inexistente, sem apagar dados.
- A aplicação foi servida por Werkzeug em `127.0.0.1` numa porta efêmera (`65290`) com URI SQLite em memória. Respostas observadas: `GET /health` → **200**; `GET /categories/2147483647` → **405**, coerente com a ausência de uma rota GET de detalhe (o caminho tem PUT/DELETE). Nenhum DELETE de sucesso, seed ou `tasks.db` padrão foi usado.
- A execução em Python 3.14 emitiu avisos de depreciação para `datetime.utcnow()`; não causaram falhas, mas devem ser revistos separadamente. A prova de smoke HTTP cobre essas rotas GET, enquanto a suíte automatizada fornece a cobertura de contrato mais ampla.

### Disposição dos findings CRITICAL/HIGH

- **F-1 — mitigado no vetor originalmente reportado:** criação pública não aceita papel privilegiado e updates rejeitam alteração de `role`, `active` e senha (`controllers.py:283-321`); a suíte passou. Isso não constitui autorização para os demais campos/operações.
- **F-2 — parcialmente mitigado, ainda pendente:** novos hashes usam Werkzeug e um login bem-sucedido re-hasha a credencial MD5 legada (`models/user.py:25-50`; `controllers.py:390-401`). Contas que ainda não autenticaram continuam armazenando MD5. Nenhuma migração/reset de credenciais operacionais foi executado ou verificado; portanto, o risco das contas legadas não é declarado resolvido.
- **F-3 — resolvido no código observado:** `User.to_dict()` usa allowlist e omite senha/hash (`models/user.py:25-34`); os testes de serialização/login passaram.
- **F-4 — mitigado por defaults seguros:** debug desativado e host loopback por padrão, com possibilidade de override explícito por ambiente (`app.py:62-66`). O servidor de smoke foi limitado a loopback.
- **Novo HIGH — autenticação/autorização ausente nas operações da API:** a composição registra blueprints sem middleware visível (`app.py:34-39`); rotas de tarefas/usuários e relatórios permanecem acessíveis sem checagem de identidade/propriedade, incluindo exclusão de tarefa (`routes/task_routes.py:51-54`) e exclusão de usuário com suas tarefas (`controllers.py:356-366`). Não há contrato de identidade/autorização comprovado no escopo consultado; não foi inventado token, provedor ou política. É bloqueio para expor a API a clientes não confiáveis.

### Gate atualizado

- Dependências instaladas, suíte aprovada, boot e smoke HTTP em ambiente descartável: **atendidos somente para a revisão anterior à implementação de autenticação/autorização**; não são evidência runtime para o código atual.
- F-2 permanece operacionalmente pendente para contas ainda em MD5. A constatação anterior de ausência de autorização foi reavaliada estaticamente após a implementação atual, como registrado na atualização abaixo.
- **Fase 3: INCOMPLETE.** Não declarar conclusão antes da validação runtime atual e do tratamento dos riscos operacionais pendentes. A validação anterior não utilizou banco ou credenciais operacionais.

## Registro histórico da revisão estática pós-autenticação — 2026-12-22 (suplantado pela validação atual ao fim do relatório)

- **Autenticação/autorização:** a revisão atual do código encontrou Bearer auth nas rotas privadas, rotas públicas limitadas a health/cadastro/login, restrições de propriedade para usuários/gerentes e permissões administrativas para gestão de usuários, categorias, relatórios globais e acesso global a tarefas. `manager` não equivale a `admin`; o relatório pessoal permanece limitado ao titular. O finding HIGH anterior de ausência de autenticação/autorização está **mitigado no código-fonte revisado**, mas não foi confirmado em runtime após as mudanças.
- **Contrato de rotas:** `POST /logout` foi adicionado; total atual de 23 pares método/caminho. O teste de acesso admin a tarefas aninhadas de outro usuário existe no arquivo, mas não foi executado após a alteração.
- **Evidência runtime:** os 13 testes, boot isolado e smoke descritos acima antecedem as mudanças de autenticação. Não há execução atual de testes, boot ou smoke após essas alterações. A suíte completa, o boot isolado e o smoke seguro permanecem pendentes.
- **F-2 — hashes MD5 legados:** novas senhas usam Werkzeug e um login válido re-hasha o hash legado; contas dormentes podem continuar armazenando MD5. Nenhum banco operacional foi inspecionado, migrado ou redefinido. O estado dessas contas permanece desconhecido e operacionalmente pendente.
- **Gate naquela revisão (2026-12-22):** Fase 3 **INCOMPLETE** até validar runtime após autenticação e tratar a incerteza operacional de contas legadas por processo confiável. Nenhum banco real foi acessado ou alterado; `seed.py` não foi executado.

## Atualização atual da Fase 3 — 2026-12-23

Esta seção substitui os estados de validação pendente registrados acima. Os snapshots da Fase 2 e os resultados runtime anteriores permanecem históricos e não são usados como prova atual.

### Dependências e testes atuais

- Dependências de `requirements.txt` foram instaladas em ambiente temporário isolado. Pins declarados incluem Flask 3.0.0, Flask-SQLAlchemy 3.1.1, Flask-CORS 4.0.0, Marshmallow 3.20.1 e Werkzeug 3.0.1; a versão transitiva de SQLAlchemy resolvida no ambiente foi reportada como 2.1.10. Python runtime: 3.14.6.
- `$VENV/bin/python -m unittest -v test_app` — **19 testes passaram, 0 falharam**. A suíte usa SQLite temporário/sintético. Os casos atuais cobrem autenticação/autorização, serialização, rehash MD5 após login válido e a política de 12 caracteres: 11 rejeitados e 12 aceitos tanto em criação quanto em alteração. Login/rehash de credenciais legadas não passam pelo validador de senha nova.
- A execução emitiu avisos de depreciação para `datetime.utcnow()`; não causaram falhas e não foram alterados nesta tarefa.

### Boot e smoke atuais

- Schema criado com `flask --app app init-db` apontando para SQLite temporário recém-criado; entrypoint real `python app.py` iniciou em loopback (`127.0.0.1`) com configuração isolada, debug desligado e porta efêmera.
- Smoke seguro: **28 requisições HTTP** na instância isolada, cobrindo os **23 pares método/caminho** da rota atual. Observados `/health` → 200, raiz sem token → 401, cadastro sintético → 201 e login → 200; resposta de cadastro não contém a chave `password`. O conjunto verificou os contratos/controles de acesso previstos. Requests DELETE usaram somente IDs sentinela inexistentes; não ocorreu delete bem-sucedido.
- Não foi usado `tasks.db`, não foi executado `seed.py`, nenhum banco operacional foi consultado e SMTP não foi chamado (integração fica mockada nos testes). Nenhum dado ou credencial persistente foi inspecionado/alterado.

### Checklist atual dos findings CRITICAL/HIGH

- **F-1 (HIGH — elevação de privilégio por role):** cadastro público rejeita `role` privilegiado e força papel `user` (`controllers.py:307-340`); update/delete/listagem de usuários exigem admin (`routes/user_routes.py:28-64`); fronteira HTTP autenticada e papéis são aplicados por `routes/auth.py:9-51`. Testes atuais passaram. O papel enviado pelo cliente não concede privilégio.
- **F-2 (HIGH — MD5 em senhas):** novas senhas usam `generate_password_hash` (`models/user.py:35-49`) e o login re-hasha MD5 legado depois de credenciais válidas (`controllers.py:424-451`); nova política mínima de 12 caracteres aplica-se igualmente ao cadastro e alteração (`controllers.py:18,30-33,307-324,343-393`). Testes de 11/12 caracteres e rehash passaram. **Bloqueio operacional permanece:** contas dormentes que não autenticaram podem continuar com MD5; nenhum banco ou credencial persistente foi inspecionado, migrado, resetado ou validado. Não se declara resolvida essa parcela do finding.
- **F-3 (HIGH — senha/hash em respostas):** `User.to_dict()` é allowlist sem senha/hash (`models/user.py:24-33`); testes passaram e resposta de cadastro foi verificada em runtime sem `password`.
- **F-4 (HIGH — debug/escuta inseguros):** debug é falso por padrão e host padrão é `127.0.0.1`, com overrides explícitos (`app.py:64-69`); boot atual confirmou loopback e debug desligado.
- **Finding HIGH adicional — autorização ausente nas operações de API:** verificação atual confirmou Bearer nas rotas privadas (`routes/auth.py:9-51`, `routes/task_routes.py:31-65`); acesso administrativo e propriedade são aplicados nas rotas de usuário (`routes/user_routes.py:28-79`) e demais blueprints. A suíte, incluindo cenários de proprietário/admin, e o smoke atual passaram. Não se preserva a falha do snapshot original.

### Disposição atual do finding F-11 (MEDIUM)

O finding histórico F-11 está classificado como **MEDIUM** neste relatório e, portanto, não integra o checklist CRITICAL/HIGH. A configuração atual do serviço SMTP usa variáveis de ambiente, conforme documentado em `task-manager-api/README.md`; isso corrige o uso de credenciais literais no checkout, mas não comprova se a credencial histórica era real/ativa, se foi usada no deployment ou se foi rotacionada. O responsável autorizado pelo deployment deve verificar esse histórico e, se aplicável, rotacionar a credencial e comprovar o rollout. Nenhuma credencial foi lida e nenhum serviço SMTP foi chamado. F-2 continua sendo o bloqueio HIGH operacional que mantém a Fase 3 `INCOMPLETE`.

### APIs deprecated e pendências adicionais

- A suspeita histórica de `Model.query.get()` não está presente nos arquivos atuais examinados; o código usa `db.session.get()` em consultas por chave primária, por exemplo `controllers.py:103,294,344`. SQLAlchemy 2.1 documenta `Query.get()` como legado desde 2.0 e aponta `Session.get()` como substituto: [documentação oficial SQLAlchemy 2.1](https://docs.sqlalchemy.org/en/21/orm/queryguide/query.html). Portanto, não há finding ativo de `Query.get()` no checkout atual.
- `datetime.utcnow()` ainda aparece em `app.py:44`, `controllers.py` e defaults de modelos, e a suíte/runtime emitiu `DeprecationWarning`. A documentação oficial do Python 3.12 confirma depreciação desde 3.12 e recomenda `datetime.now(UTC)`: [documentação oficial Python 3.12](https://docs.python.org/3.12/library/datetime.html). Isso permanece como manutenção pendente, fora das mudanças de aplicação autorizadas nesta rodada.

### Conclusão atual

**Fase 3: INCOMPLETE.** Dependências isoladas, 19 testes, boot e smoke seguro atual passaram. O gate HIGH F-2 continua parcialmente bloqueado porque o estado das contas legadas dormentes é desconhecido e a verificação/migração operacional está expressamente fora do escopo. F-11 está classificado como MEDIUM: o checkout usa configuração SMTP por ambiente, mas validade/rotação de credencial histórica permanecem desconhecidas e exigem acompanhamento do responsável pelo deployment; não é contado como finding HIGH resolvido. Os avisos de `datetime.utcnow()` permanecem sem correção. Nenhum dado/segredo operacional foi acessado; nenhum serviço SMTP externo foi chamado; nenhum commit ou push foi feito.

### Revalidação complementar atual — 2026-12-23

- Dependências de `requirements.txt` instaladas com sucesso em virtualenv temporária isolada (Python 3.14; Flask 3.0.0, Flask-SQLAlchemy 3.1.1, Flask-CORS 4.0.0, Marshmallow 3.20.1, Werkzeug 3.0.1 e SQLAlchemy 2.1.10). A execução usou o checkout atual; nenhum arquivo de aplicação foi alterado nesta revalidação.
- Comando de teste: `$VENV/bin/python -m unittest -v test_app` — **19 testes passaram, 0 falharam**, em SQLite em memória e com dados sintéticos. A política de senha confirmou rejeição de 11 e aceitação de 12 caracteres em cadastro e alteração; o teste de hash MD5 legado confirmou rehash somente depois de login válido. SMTP permaneceu mockado.
- O entrypoint real `python app.py` iniciou com `DATABASE_URI=sqlite://`, chave Flask temporária, `FLASK_DEBUG=false`, bind em `127.0.0.1` e porta efêmera. Smoke HTTP seguro: `GET /health` → 200; `GET /` sem bearer → 401; `GET /tasks` sem bearer → 401; `POST /login` com JSON vazio → 400. O processo foi encerrado intencionalmente depois dos probes.
- A suíte voltou a emitir `DeprecationWarning` para `datetime.utcnow()` em aplicação/testes e em defaults do SQLAlchemy. Não causou falhas e não foi corrigido nesta revalidação.
- Não foram executados `init-db` ou `seed.py`, não foi acessado `tasks.db` nem banco operacional, não houve cadastro ou alteração de senha em runtime, chamada SMTP, nem DELETE bem-sucedido. Não foram lidos arquivos ignorados, `.gitignore` ou segredos reais.
- A execução atual confirma o subconjunto de smoke descrito acima; não pretende substituir o resultado anterior de 28 probes/23 pares de rota. O gate permanece **Fase 3: INCOMPLETE**: F-2 segue parcialmente bloqueado até que o responsável autorizado avalie o estado das contas dormentes com hashes MD5 e determine recuperação/migração necessária. Nenhum dado ou credencial operacional foi acessado.

### Revalidação isolada adicional do checkout atual — 2026-12-23

- Em cópia temporária do checkout, as dependências declaradas foram instaladas em virtualenv isolada. `python -m unittest -v` — **19 testes passaram, 0 falharam**, em aproximadamente 3,7 s. Os avisos de `datetime.utcnow()` reapareceram sem falha.
- O entrypoint real `python app.py` iniciou com `DATABASE_URI=sqlite://`, chave dummy temporária, `FLASK_DEBUG=false` e bind em `127.0.0.1:43103`. Dois probes HTTP seguros: `GET /health` → **200** e `GET /tasks` sem bearer → **401**.
- Esta execução não repetiu os quatro probes anteriores nem o smoke mais amplo de 28 requisições; as evidências anteriores permanecem separadas. Não foram executados `init-db` ou `seed.py`, não houve escrita válida ou chamada SMTP e nenhum banco/segredo persistente foi acessado.
- A Fase 3 continua **INCOMPLETE** porque o estado operacional de contas dormentes com MD5 não foi verificado; os testes e probes locais não fecham F-2.

### Verificação autorizada de presença de SQLite local — 2026-12-23

- Busca limitada por nomes terminados em `.db`, `.sqlite` ou `.sqlite3` no nível raiz de `task-manager-api/` e nos diretórios `instance/`, `models/`, `routes/`, `services/` e `utils/`: nenhum arquivo correspondente foi encontrado.
- A busca não percorreu `.claude/` nem `__pycache__/`, não resolveu caminhos alternativos definidos por ambiente e não examinou deployments. Nenhum banco foi aberto; portanto, não foram obtidas contagens de contas com MD5.
- Esta verificação de presença não comprova inexistência de banco em outros caminhos nem resolve F-2. O estado de eventuais contas dormentes continua desconhecido e a Fase 3 permanece **INCOMPLETE**.

## Reauditoria estática do checkout atual — 2026-12-24

- **Status:** Fases 1 e 2 desta reauditoria concluídas; nenhuma alteração em código de aplicação. Este relatório e a seção `Análise Manual` do README raiz receberam uma atualização documental.
- **Revisão:** branch `main`; o working tree já continha modificações antes desta reauditoria. Não foi capturado hash do conteúdo auditado; as conclusões se aplicam aos arquivos efetivamente lidos, não a um commit limpo.
- **Escopo:** 18 arquivos da aplicação, configuração, testes e documentação: `README.md`, `requirements.txt`, `app.py`, `database.py`, `controllers.py`, `models/{auth_token,category,task,user}.py`, `routes/{auth,common,report_routes,task_routes,user_routes}.py`, `services/{auth_service,notification_service}.py`, `utils/helpers.py` e `test_app.py`. Também foram consultadas as referências da skill para análise, catálogo e formato de relatório. Não foram lidos arquivos ignorados nem segredos.
- **Stack:** Python/Flask 3.0.0, Flask-SQLAlchemy 3.1.1, Flask-CORS 4.0.0, Marshmallow 3.20.1, Werkzeug 3.0.1 e SQLite. `requirements.txt` fixa as dependências diretas listadas; Python não está fixado. A execução isolada anterior registrada neste relatório usou Python 3.14.6 e resolveu SQLAlchemy 2.1.10 transitivamente.
- **Domínio/arquitetura:** API de gerenciamento de tarefas. `app.py` compõe a aplicação e registra blueprints; `routes/` trata HTTP e autenticação/escopo; `controllers.py` concentra casos de uso, validação, consultas ORM, transações e parte da serialização; `models/` define entidades; `services/` contém autenticação e notificações; `database.py` configura SQLAlchemy. Não foi encontrada camada de repositório. Não há handler global de erros observado nesta estrutura.
- **Comandos descobertos, não executados nesta reauditoria:** `python -m unittest -v test_app`, `python app.py` e `python -m flask --app app init-db`. A inicialização cria tabelas e não foi executada. Os resultados de teste/boot/smoke de 2026-12-23 acima são evidência histórica separada, não validação nova desta data.

### Arquitetura e fluxos representativos

- `POST /tasks`: rota recebe JSON, exige Bearer e determina o escopo de proprietário (`routes/task_routes.py:48-52`); o caso de uso sobrescreve `user_id` para usuários não-admin, valida campos e referências com `_parse_task_payload`, instancia `Task` e faz `add/commit` (`controllers.py:54-134,172-185`); a rota converte o par payload/status em JSON (`routes/common.py:38-40`).
- `POST /users`: rota pública chama o caso de uso (`routes/user_routes.py:50-53`); valida campos, força `role="user"`, procura email existente, gera hash e grava a conta (`controllers.py:307-340`); `User.to_dict()` restringe a resposta aos campos públicos (`models/user.py:25-34`).
- `POST /login`: rota pública delega ao caso de uso, que verifica credencial/estado, re-hasheia MD5 legado após login válido e solicita emissão do token (`controllers.py:424-451`); `services/auth_service.py:18-35` persiste apenas o digest e metadados do token e retorna o token bruto ao chamador.
- **Limite arquitetural observado:** o fluxo HTTP está majoritariamente separado, porém o único `controllers.py` reúne tarefas, usuários, categorias e relatórios com validação, ORM, commits/rollbacks e montagem de DTOs; `routes/` também aplica a fronteira de autorização e escopo de propriedade. Essa concentração é risco de manutenção, não prova isolada de falha funcional.

### Inventário atual de rotas (derivado do código; não revalidado por HTTP nesta auditoria)

| Método | Caminho | Handler | Resposta/status observados no código | Autorização / efeito |
|---|---|---|---|---|
| GET | `/health` | `health` | objeto JSON, 200 | Público; leitura. |
| GET | `/` | `index` | objeto JSON, 200; sem Bearer, 401 | Bearer; leitura. |
| GET | `/tasks` | `get_tasks` | array JSON + `X-Total-Count`, 200; paginação inválida 400 | Bearer; usuário/manager no próprio escopo, admin global. |
| POST | `/tasks` | `create_task` | objeto Task, 201; validação 400 | Bearer; cria tarefa e fixa proprietário para não-admin. |
| GET | `/tasks/<task_id>` | `get_task` | objeto Task, 200; ausente/fora do escopo 404 | Bearer; leitura com escopo. |
| PUT | `/tasks/<task_id>` | `update_task` | objeto Task, 200; validação 400; ausente/fora do escopo 404 | Bearer; altera tarefa no escopo. |
| DELETE | `/tasks/<task_id>` | `delete_task` | mensagem JSON, 200; ausente/fora do escopo 404 | Bearer; destrutiva. Não invocada nesta auditoria. |
| GET | `/tasks/search` | `search_tasks` | array JSON + `X-Total-Count`, 200; query/paginação inválida 400 | Bearer; usuário/manager no próprio escopo; admin pode filtrar `user_id`. |
| GET | `/tasks/stats` | `task_stats` | objeto JSON, 200 | Bearer; leitura com escopo. |
| GET | `/users` | `get_users` | array JSON + `X-Total-Count`, 200; paginação inválida 400 | Admin; leitura. |
| GET | `/users/<user_id>` | `get_user` | objeto com tarefas e metadados de truncamento, 200; 400/403/404 | Titular ou admin; leitura. |
| POST | `/users` | `create_user` | objeto User, 201; 400/403/409/500 | Público; cria conta comum. |
| PUT | `/users/<user_id>` | `update_user` | objeto User, 200; 400/404/409/500 | Admin; altera conta. |
| DELETE | `/users/<user_id>` | `delete_user` | mensagem JSON, 200; 404/500 | Admin; exclui usuário, tokens e tarefas. Não invocada nesta auditoria. |
| GET | `/users/<user_id>/tasks` | `get_user_tasks` | array JSON + `X-Total-Count`, 200; 400/403/404 | Titular ou admin; leitura paginada. |
| POST | `/login` | `login` | objeto com token Bearer e usuário, 200; 400/401 | Público; autenticação. |
| POST | `/logout` | `logout` | mensagem JSON, 200; 401 | Bearer; revoga sessão. |
| GET | `/reports/summary` | `summary_report` | objeto JSON, 200; paginação inválida 400 | Admin; leitura agregada paginada. |
| GET | `/reports/user/<user_id>` | `user_report` | objeto JSON, 200; 403/404 | Bearer e somente o próprio titular; leitura. |
| GET | `/categories` | `get_categories` | array JSON + `X-Total-Count`, 200; paginação inválida 400 | Admin; leitura. |
| POST | `/categories` | `create_category` | objeto Category, 201; 400/500 | Admin; cria. |
| PUT | `/categories/<cat_id>` | `update_category` | objeto Category, 200; 400/404/500 | Admin; altera. |
| DELETE | `/categories/<cat_id>` | `delete_category` | mensagem JSON, 200; 404/500 | Admin; destrutiva. Não invocada nesta auditoria. |

Respostas de erro de autenticação são JSON e usam 401; usuário autenticado sem papel/escopo recebe 403. O inventário descreve o contrato inferido do source. Requests destrutivas não foram executadas nesta reauditoria.

### Findings ativos nesta reauditoria

#### [HIGH] F-2 — Hashes MD5 legados ainda são aceitos até login válido — `task-manager-api/models/user.py:41-54`; `task-manager-api/controllers.py:431-441`

- **Evidência:** `check_password()` ainda calcula MD5 para hashes legados; `password_needs_rehash()` identifica esses registros, e o upgrade ocorre somente depois de login válido. A verificação operacional anterior não abriu bases nem confirmou quantas contas persistentes, se alguma, ainda usam MD5.
- **Cenário/impacto:** uma conta dormente que ainda tenha hash MD5 permanece com verificação rápida caso seu banco seja exposto; ela não é atualizada por deploy ou por sessão de outros usuários.
- **Por que HIGH:** algoritmo rápido para senha em um fluxo real de autenticação e risco de exposição de credencial; a prevalência no estado persistente continua desconhecida. O finding é carry-over do F-2 existente e é contado apenas uma vez.
- **Recomendação:** manter o estado como operacionalmente desconhecido até que a pessoa responsável por dados verifique, de forma agregada e autorizada, o formato dos hashes; usar recuperação/migração com verificação de titularidade para contas dormentes, preservando IDs e vínculos. Não acessar dados reais como parte desta auditoria.
- **Compatibilidade:** login válido legado continua podendo elevar o hash durante a transição; recovery/migração deve preservar identidade e relações e não deve rebaixar hashes modernos. Nenhuma rota ou resposta foi alterada.

#### [MEDIUM] F-12 — Casos de uso, persistência e DTOs concentrados em um controller — `task-manager-api/controllers.py:1-13,54-134,147-221,274-460,463-676`

- **Evidência:** o mesmo módulo define regras de validação de tarefas/usuários/categorias, consultas SQLAlchemy, operações de transação e montagem de respostas para quatro domínios; por exemplo, criação de tarefa valida, consulta entidades, grava e serializa em `controllers.py:172-185`. Não há repositórios; `routes/` chama diretamente essas funções.
- **Cenário/impacto:** uma mudança em regra, persistência ou DTO de um domínio pode exigir edição e testes em um módulo transversal; diferenças de transação/erro podem se propagar entre fluxos. O risco é de manutenção e testabilidade; não foi observada falha funcional causada somente pelo tamanho do arquivo.
- **Por que MEDIUM:** corresponde ao risco arquitetural A7 de responsabilidades mistas, com escopo amplo mas sem evidência de indisponibilidade ou corrupção atual.
- **Recomendação:** dividir por domínio/caso de uso e separar persistência em repositórios ou adaptadores pequenos, mantendo transações explícitas; manter HTTP, autenticação e códigos de status nas rotas.
- **Compatibilidade:** preservar caminhos, métodos, status, payloads e mensagens atuais; cobrir antes/depois com os testes de contrato existentes.

#### [MEDIUM] F-13 — Serviço de notificação sem chamada no fluxo de produção — `task-manager-api/services/notification_service.py:51-70`; `task-manager-api/controllers.py:172-206`; `task-manager-api/README.md:29`

- **Evidência:** a classe define `notify_task_assigned()` e `notify_task_overdue()`, e o README documenta como habilitar SMTP. A varredura de referências em controllers, rotas, serviços, app e modelos encontrou somente as definições de produção e testes unitários diretos (`test_app.py:493-498`), sem instanciação/chamada em criação/alteração/listagem de tarefas.
- **Cenário/impacto:** configurar SMTP e criar/atribuir ou manter uma tarefa vencida não dispara notificação pelo fluxo da API; a configuração isolada não conecta o serviço ao ciclo de vida da tarefa.
- **Por que MEDIUM:** lacuna funcional provável entre serviço/configuração documentados e os fluxos da aplicação, embora não haja envio externo observado nem afirmação de que o produto exija notificação automática.
- **Recomendação:** confirmar o requisito com a pessoa responsável pelo produto; se notificações automáticas forem esperadas, integrar no caso de uso após commit, com falha isolada/observável e testes SMTP mockados.
- **Compatibilidade:** atualmente não ocorre envio por esses fluxos. Ativar chamadas cria efeitos externos e deve ser tratado como mudança deliberada; manter o mesmo contrato HTTP e nunca enviar e-mail antes do commit.

#### [MEDIUM] F-14 — Corrida de email duplicado termina em HTTP 500 — `task-manager-api/controllers.py:329-340,355-393`; `task-manager-api/models/user.py:17-20`

- **Evidência:** cadastro e atualização consultam o email antes do commit e mapeiam duplicata observada sequencialmente para 409; a coluna `users.email` tem restrição `unique=True`. Uma violação de unicidade no commit cai no `except Exception` genérico e vira erro 500 via `_commit_error`.
- **Cenário/impacto:** duas requisições concorrentes de cadastro do mesmo email podem ambas passar pela consulta inicial; a segunda gravação perde na restrição do banco e recebe 500, embora o mesmo conflito sequencial retorne 409. A mesma janela existe ao alterar emails por fluxo administrativo.
- **Por que MEDIUM:** resultado HTTP incorreto e previsível sob concorrência, limitado a chamadas que disputam a mesma chave; a integridade do banco continua protegida pela restrição única.
- **Recomendação:** capturar `IntegrityError` especificamente após rollback e converter conflito de unicidade de email para 409; manter a restrição única como autoridade e cobrir corrida com teste concorrente em banco temporário compatível.
- **Compatibilidade:** preserva o 409 já observado para duplicata sequencial; padroniza o resultado concorrente para 409 sem mudar rota ou formato do erro.

#### [LOW] F-15 — Uso de `datetime.utcnow()` deprecado desde Python 3.12 — `task-manager-api/app.py:45`; `task-manager-api/services/auth_service.py:26,43,57,64-65`; `task-manager-api/models/task.py:15-16,52`; `task-manager-api/models/user.py:23`; `task-manager-api/models/category.py:11`; `task-manager-api/controllers.py:201,464,557`

- **Evidência:** chamadas e defaults permanecem no código; a revalidação isolada anterior com Python 3.14.6 registrou `DeprecationWarning`. A documentação oficial do Python 3.12 marca `datetime.utcnow()` como deprecated desde 3.12 e recomenda `datetime.now(UTC)`: [datetime — Python 3.12](https://docs.python.org/3.12/library/datetime.html).
- **Cenário/impacto:** boot/testes no runtime atual produzem avisos; uma futura remoção da API pode exigir correção antes de atualizar Python. Não há falha funcional observada atribuível ao aviso nesta execução.
- **Por que LOW:** manutenção e compatibilidade futura localizadas, com execução prévia documentada sem falhas.
- **Recomendação:** substituir por UTC-aware de forma consistente em geração, persistência, parsing e comparação de datas.
- **Compatibilidade:** `DateTime`/SQLite e comparações atuais usam valores sem timezone; não trocar isoladamente para objetos aware sem padronizar conversão, serialização e testes.

#### [LOW] F-16 — Helpers e validadores órfãos mantêm regras obsoletas — `task-manager-api/utils/helpers.py:1-117`; `task-manager-api/models/task.py:3,38-48`

- **Evidência:** a busca em todos os arquivos de aplicação e testes não encontrou consumidores de `utils/helpers.py`; ele ainda contém, por exemplo, `MIN_PASSWORD_LENGTH = 4` (`utils/helpers.py:114`), enquanto o fluxo ativo declara 12 em `controllers.py:18,30-33`. `Task.validate_status()`/`validate_priority()` também não têm callsites de produção; regras ativas estão em `_parse_task_payload` (`controllers.py:76-87`). `json` é importado sem uso aparente em `models/task.py:3`.
- **Cenário/impacto:** um futuro fluxo pode reutilizar por engano constantes/helpers desatualizados; hoje a discrepância de senha não afeta o caminho ativo, mas a duplicação aumenta risco de regressão e confusão.
- **Por que LOW:** código morto/duplicado e import sem uso, sem efeito demonstrado no caminho atual.
- **Recomendação:** remover código sem consumidor ou consolidar regras em uma fonte canônica; deixar validações reutilizáveis explícitas e cobertas por testes.
- **Compatibilidade:** nenhuma rota atual referencia esses helpers; remoção deve ser precedida por busca de consumidores externos ao escopo antes de qualquer alteração.

### Revisão de APIs deprecated

- **Verificado:** `datetime.utcnow()` está deprecated desde Python 3.12; execução isolada anterior em Python 3.14.6 emitiu warnings. Fonte oficial e substituto: [Python 3.12 datetime](https://docs.python.org/3.12/library/datetime.html), `datetime.now(UTC)`, com ressalva de compatibilidade de timezone descrita em F-15.
- **Não encontrado no checkout examinado:** `Model.query.get()`; chamadas por chave primária usam `db.session.get()`, conforme registrado acima. Não há finding ativo para `Query.get()`.
- **Limitação:** Python não está pinado no manifest; a versão 3.14.6 é a do ambiente usado na revalidação isolada documentada anteriormente, não uma exigência declarada pelo projeto.

### Contagem da reauditoria atual

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 0 | 1 | 3 | 2 | 6 |

A contagem inclui F-2 como carry-over ativo e cada causa uma única vez; não altera a contagem histórica dos 11 findings do snapshot original. A lista atual satisfaz o mínimo documental (1 HIGH, 2 MEDIUM e 2 LOW) sem criar achados adicionais para atingir a meta.

### MVC proposto e plano de validação

- **Target:** `routes/` para transporte, autenticação e autorização HTTP; módulos de casos de uso separados por tarefa/usuário/categoria/relatório; `services/` para política de domínio/efeitos externos; `repositories/` ou adaptadores para consultas e persistência; `models/` para entidades e invariantes simples; `app.py`/configuração para composição; mapeamento centralizado de erros sem alterar contratos.
- **Plano:** criar apenas SQLite em memória/temporário e chave dummy; instalar dependências de `requirements.txt` em ambiente isolado; executar `python -m unittest -v test_app`; boot em loopback e verificar `/health`, autenticação nas rotas privadas, paginação e validação com requests não destrutivas. Para endpoints DELETE, testar apenas autenticação/rejeição com IDs sentinela inexistentes. Não executar `seed.py`, gravações destrutivas válidas, queries arbitrárias, migração em banco existente ou conexão SMTP real.
- **Resultado na reauditoria estática (histórico):** naquela etapa, nenhum teste, boot ou request foi executado em 2026-12-24; a evidência de 2026-12-23 permaneceu histórica. A autorização para Fase 3 e sua execução ocorreram posteriormente, conforme o registro abaixo.

### Gate ao final da auditoria estática (histórico)

Naquele momento, a Fase 2 estava encerrada e a Fase 3 aguardava autorização específica para este projeto. A autorização foi recebida posteriormente. O gate atual permanece condicionado à resolução/verificação segura do risco operacional F-2 e à validação descrita abaixo.

## Registro de implementação e validação — 2026-12-24

### Alterações de arquitetura e escopo

- `controllers.py` foi mantido como fachada de compatibilidade para os imports das rotas. Casos de uso foram separados em `services/{task,user,category,report}_service.py`; consultas/gravações ORM foram separadas em `repositories/{task,user,category,report}_repository.py`; helpers compartilhados estão em `services/use_case_helpers.py`.
- Os módulos de rotas, modelos, `services/auth_service.py`, SMTP e schema não foram alterados nesta etapa. Não foi adicionada migração. A política de senha mínima de 12 caracteres e o rehash de MD5 legado somente após login válido permanecem cobertos pelos testes.
- F-14 foi tratado de forma restrita: mantidos os pré-checks; após rollback, somente `IntegrityError` identificada como `UNIQUE constraint failed: users.email` e confirmada por nova consulta (excluindo o próprio usuário em updates) é convertida para o contrato existente `409 {"error":"Email já cadastrado"}`. Outras falhas de integridade permanecem no caminho genérico 500.

### Testes

- Dependências declaradas em `requirements.txt` foram instaladas no virtualenv temporário isolado `/tmp/task-manager-api-phase3.IrI2rQ/venv`.
- `/tmp/task-manager-api-phase3.IrI2rQ/venv/bin/python -m unittest -v test_app` — **22 testes passaram, 0 falharam**, em 4,338s, usando SQLite em memória.
- `/tmp/task-manager-api-phase3.IrI2rQ/venv/bin/python -m unittest discover -v` — **22 testes passaram, 0 falharam**, em 4,701s.
- A cobertura inclui os pares método/caminho esperados, fluxos com dados sintéticos, autenticação/autorização, paginação/validação, política de senha, rehash MD5 após login válido, conflito de email no create/update e rollback de erro de integridade não relacionado.
- Ambas as execuções emitiram `DeprecationWarning` por `datetime.utcnow()` em código existente/movido; os avisos não causaram falhas e não foram alterados por estarem fora do escopo autorizado.

### Boot e smoke não destrutivo

- Um harness Python temporário inicializou um SQLite **novo** sob `TemporaryDirectory`, com `FLASK_SECRET_KEY` dummy e `DATABASE_URI` apontando exclusivamente para esse arquivo; executou `python -m flask --app app init-db` e iniciou `python app.py` em `127.0.0.1` numa porta efêmera.
- Resultados observados via HTTP loopback: `GET /health` 200; `GET /tasks` sem autenticação 401; `DELETE /tasks/2147483647` sem autenticação 401; cadastro sintético em `/users` 201 e login 200; `GET /tasks?limit=2&offset=0` autenticado 200; `GET /tasks?limit=not-a-number` autenticado 400. Um smoke complementar com `test_client` e outro SQLite temporário obteve `GET /reports/summary` 200 para admin sintético.
- O DELETE testado foi rejeitado por autenticação; nenhum DELETE bem-sucedido ocorreu. O arquivo SQLite temporário e os dados sintéticos ficaram restritos aos diretórios temporários criados para a validação. Não foram acessados bancos persistentes, executados `seed.py` ou migrações, nem contatado SMTP.

### Checklist CRITICAL/HIGH e gate atual

- **F-2 (HIGH, carry-over): BLOQUEADO / não resolvido.** Nenhum estado de contas persistentes/dormentes ou hash operacional foi inspecionado. Rehash MD5 continua somente após login válido; testes isolados não provam o estado dos dados operacionais.
- **F-12 (MEDIUM):** separação estrutural implementada; testes, boot/smoke não destrutivos e revisão independente do diff foram concluídos. A revisão não apontou outros problemas além da limitação de dialeto registrada em F-14.
- **F-14 (MEDIUM):** correção implementada e coberta para SQLite, o banco padrão/documentado do projeto: o teste usa restrição `UNIQUE` real em create/update, e erros de integridade sem relação com `users.email` continuam 500 com rollback. A revisão independente observou que `_is_users_email_unique_violation` reconhece apenas a mensagem SQLite. Se `DATABASE_URI` for configurada com outro dialeto SQLAlchemy e driver instalado à parte, a corrida poderá continuar retornando 500. Esse cenário não é documentado nem validado pelo projeto e a limitação já existia antes da mudança; nenhuma alteração foi feita sem suporte/testes para outro dialeto.
- **Fase 3: INCOMPLETE.** Embora testes e smoke isolado tenham passado, F-2 permanece um risco HIGH operacional não verificável sem autorização/acesso seguro a dados persistentes. Nenhum commit ou push foi feito.

### Tentativa autorizada de verificação agregada de F-2 — 2026-12-24

- Foi autorizada uma consulta operacional somente de leitura, limitada a contar hashes no formato MD5 legado (32 caracteres hexadecimais), sem retornar emails ou valores de hash, sem ler credenciais, sem usar o banco local padrão e sem executar escrita/migração.
- A inspeção do código confirmou que o modelo reconhece hashes MD5 por esse formato (`models/user.py:11,52-54`). O processo atual não tinha `DATABASE_URI` explicitamente configurada; a consulta foi interrompida antes de abrir qualquer banco e não houve fallback para `sqlite:///tasks.db`.
- Nenhum banco persistente, arquivo ignorado, credencial ou registro de conta foi acessado. Resultado: não há contagem operacional; F-2 permanece BLOQUEADO e a Fase 3 permanece **INCOMPLETE** até que uma conexão operacional explicitamente configurada e read-only esteja disponível.

