# Contratos e mudanças de segurança

Todos os paths originais continuam registrados. As rotas sensíveis agora exigem
identidade/papel; preservá-las não significa manter acesso anônimo inseguro.
Os testes verificam sucesso autorizado, recusa anônima e recusa entre usuários.

## E-commerce Flask — 19 pares

Autenticar por `POST /login` (`email`, `senha`); enviar o token em
`Authorization: Bearer <token>`. Token expira em 3600 segundos e o papel atual
é consultado no banco. Cadastro não aceita promover administradores.

| Método/path | Acesso | Entrada principal | Sucesso |
|---|---|---|---|
| GET `/` | Público | — | 200 mensagem, versão e endpoints |
| GET `/health` | Público | — | 200 status, DB conectado e contagens, sem segredo/path/debug |
| GET `/produtos` | Público | — | 200 `{dados:[...],sucesso:true}` |
| GET `/produtos/busca` | Público | query `q`, `categoria`, `preco_min`, `preco_max` opcionais | 200 dados, total e sucesso |
| GET `/produtos/<id>` | Público | ID inteiro positivo | 200 dados do produto |
| POST `/produtos` | Admin | nome 2..200, preco >=0 finito, estoque inteiro >=0; descricao/categoria opcionais | 201 dados.id |
| PUT `/produtos/<id>` | Admin | Mesmo schema do create | 200 mensagem |
| DELETE `/produtos/<id>` | Admin | ID | 200 mensagem; produto vinculado tem exclusão restrita |
| GET `/usuarios` | Admin | — | 200 dados sem senha/hash |
| GET `/usuarios/<id>` | Próprio usuário/admin | ID | 200 dados sem senha/hash |
| POST `/usuarios` | Público | nome, email, senha 8..200; papel sempre cliente | 201 dados.id |
| POST `/login` | Público | email, senha exata, sem trim | 200 dados públicos, sucesso, mensagem, token |
| GET `/pedidos` | Admin | — | 200 pedidos com itens |
| GET `/pedidos/usuario/<id>` | Próprio usuário/admin | ID | 200 pedidos com itens |
| POST `/pedidos` | Proprietário/admin | usuario_id, itens [{produto_id,quantidade inteira >0}], 1..100 itens | 201 dados.pedido_id/total |
| PUT `/pedidos/<id>/status` | Admin | status pendente/aprovado/enviado/entregue/cancelado | 200 mensagem |
| GET `/relatorios/vendas` | Admin | — | 200 agregados em dados |
| POST `/admin/reset-db` | Admin | — | 200 sucesso; apaga dados explicitamente |
| POST `/admin/query` | Sempre bloqueado | Qualquer | 403; SQL jamais executado |

Erros usam `{erro,sucesso:false}`: 400 validação/faixa/tipos/estoque,
401 identidade/token inválidos, 403 permissão, 404 ausente, 409 conflito de
integridade/reativação de cancelado, 500 interno sem detalhes. JSON inválido é
400 e content-type não suportado pode ser 415. Emails novos são normalizados;
colisões canônicas legadas exigem saneamento, sem escolher conta arbitrariamente.

Itens duplicados são agregados antes da reserva. Pedido inteiro tem rollback em
falha. Cancelamento restaura estoque uma vez; reativação de cancelado é 409.
Listagens usam snapshot consistente e duas consultas em lote, sem N+1.
IDs/estoque/quantidades respeitam faixa int64 do SQLite; preços devem ser finitos.

## LMS Express — 3 pares

Runtime: Node 24+, Express 4 e `node:sqlite`. Pagamento é um simulador local:
cartão composto por 13..19 dígitos começando por 4 é aprovado; outros prefixos
são recusados. Cartão/chave/senha não são armazenados em logs. Não é gateway real.

| Método/path | Acesso | Entrada | Sucesso |
|---|---|---|---|
| POST `/api/checkout` | Cadastro novo ou senha correta de usuário existente | `{usr,eml,pwd,c_id,card}`; pwd obrigatória 8..200, c_id positivo | 200 `{msg:"Sucesso",enrollment_id}` |
| GET `/api/admin/financial-report` | `Bearer <ADMIN_TOKEN>` configurado no servidor | — | 200 `[{course,revenue,students:[{student,paid}]}]` |
| DELETE `/api/users/:id` | Credencial administrativa | ID positivo | 200 texto; ausente 404, com matrícula 409 |

Recusa/entrada inválida 400; identidade existente com senha errada/legada 401;
curso ausente 404; anônimo administrativo 401/token errado 403; conflito 409;
erro interno sanitizado 500. Falha em qualquer escrita de checkout desfaz usuário,
matrícula, pagamento e auditoria. Transações inteiras são enfileiradas para evitar
interleaving na conexão; relatório usa um JOIN e mantém cursos sem matrículas.
A chave administrativa não é token de usuário; rotacioná-la pelo ambiente.

## Task Manager Flask — 22 pares

`POST /login` aceita `{email,password}` e retorna `{message,user,token}` com
assinatura/expiração. Não retorna password. `Authorization: Bearer <token>` nas
rotas protegidas. Acesso privilegiado significa admin ou manager, salvo indicação
explícita de admin. Usuário comum vê e altera suas próprias tarefas.

| Método/path | Acesso | Entrada/saída principal |
|---|---|---|
| GET `/` | Público | 200 message/version |
| GET `/health` | Público | 200 status/timestamp UTC |
| GET `/tasks` | Autenticado | 200 lista filtrada por proprietário, com overdue/user_name/category_name |
| GET `/tasks/<id>` | Proprietário/privilegiado | 200 task/overdue |
| POST `/tasks` | Autenticado; atribuir a outro só privilegiado | 201 tarefa; title 3..200; status/priority/user_id/category_id/due_date/tags opcionais |
| PUT `/tasks/<id>` | Proprietário/privilegiado | 200 atualização parcial; validação compartilhada com create |
| DELETE `/tasks/<id>` | Proprietário/privilegiado | 200 message |
| GET `/tasks/search` | Autenticado, escopo por proprietário | 200 lista; filtros q/status/priority/user_id |
| GET `/tasks/stats` | Autenticado, escopo por proprietário | 200 total, status, overdue, completion_rate |
| GET `/users` | Privilegiado | 200 usuários e task_count, sem hash |
| GET `/users/<id>` | Próprio usuário/privilegiado | 200 usuário e tasks |
| POST `/users` | Público, role user | 201 usuário; name/email/password, senha >=8 |
| PUT `/users/<id>` | Próprio usuário/privilegiado; role/active somente admin | 200 usuário sem hash |
| DELETE `/users/<id>` | Admin | 200 message; apaga tarefas do usuário atomicamente |
| GET `/users/<id>/tasks` | Próprio usuário/privilegiado | 200 lista com overdue |
| POST `/login` | Público | 200 message/user/token |
| GET `/reports/summary` | Privilegiado | 200 overview/status/priority/overdue/recent_activity/user_productivity |
| GET `/reports/user/<id>` | Próprio usuário/privilegiado | 200 user/statistics |
| GET `/categories` | Autenticado | 200 lista com task_count |
| POST `/categories` | Privilegiado | 201 categoria; name, description/color opcionais |
| PUT `/categories/<id>` | Privilegiado | 200 categoria atualizada |
| DELETE `/categories/<id>` | Privilegiado | 200 message; tarefas ficam com category_id null |

Erros usam `{error}` com 400/401/403/404/409/415/500 conforme natureza. Priority
inteira 1..5, IDs int64 positivos, color hexadecimal #RRGGBB, due_date YYYY-MM-DD
ou null, tags string <=500 ou lista de strings sem vírgula. Senhas são opacas,
sem trim. Dados inexistentes ou entrada malformada não devem gerar 500.
Timestamp histórico continua UTC naive no SQLite; comparação e defaults usam
helper único sem datetime.utcnow. DTOs acrescentam overdue onde útil.

## Evidência e compatibilidade

`reports/http-project-*.json` registra método/path/status e teste que o executou,
sem valores sensíveis. `phase-3-validation.json` relaciona os 44 contratos aos
status esperados. Os JSON originais podem receber campos adicionais documentados
(token, overdue); a preservação é dos contratos úteis, com as restrições de
segurança descritas acima. Não se preservam hash público, token fictício, SQL
arbitrário, efeitos parciais ou sucesso falso.
