# Auditoria Arquitetural — task-manager-api

- **Status da auditoria:** Fase 2 concluída; nenhum arquivo da aplicação foi modificado.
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

## Estado após refatoração e validação — 2026-12-22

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

## Atualização da Fase 3 — validação posterior — 2026-12-22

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

## Revisão estática atual pós-autenticação — 2026-12-22

- **Autenticação/autorização:** a revisão atual do código encontrou Bearer auth nas rotas privadas, rotas públicas limitadas a health/cadastro/login, restrições de propriedade para usuários/gerentes e permissões administrativas para gestão de usuários, categorias, relatórios globais e acesso global a tarefas. `manager` não equivale a `admin`; o relatório pessoal permanece limitado ao titular. O finding HIGH anterior de ausência de autenticação/autorização está **mitigado no código-fonte revisado**, mas não foi confirmado em runtime após as mudanças.
- **Contrato de rotas:** `POST /logout` foi adicionado; total atual de 23 pares método/caminho. O teste de acesso admin a tarefas aninhadas de outro usuário existe no arquivo, mas não foi executado após a alteração.
- **Evidência runtime:** os 13 testes, boot isolado e smoke descritos acima antecedem as mudanças de autenticação. Não há execução atual de testes, boot ou smoke após essas alterações. A suíte completa, o boot isolado e o smoke seguro permanecem pendentes.
- **F-2 — hashes MD5 legados:** novas senhas usam Werkzeug e um login válido re-hasha o hash legado; contas dormentes podem continuar armazenando MD5. Nenhum banco operacional foi inspecionado, migrado ou redefinido. O estado dessas contas permanece desconhecido e operacionalmente pendente.
- **Gate atual:** Fase 3 **INCOMPLETE** até validar runtime após autenticação e tratar a incerteza operacional de contas legadas por processo confiável. Nenhum banco real foi acessado ou alterado; `seed.py` não foi executado.
