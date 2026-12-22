# Análise Manual dos Projetos

Esta análise registra problemas observados no código-fonte antes de qualquer refatoração. As evidências e linhas abaixo são detalhadas nos respectivos relatórios (`audit-project-1.md`, `audit-project-2.md` e `audit-project-3.md`). Esta seleção não é uma contagem adicional de findings: ela contextualiza os problemas usados para construir e avaliar a skill. As severidades foram atribuídas conforme a escala do desafio, considerando o caminho observável no código e o impacto concreto; nenhuma rota perigosa foi executada.

## Projeto 1 — `code-smells-project` (Python/Flask, SQLite)

| Severidade | Achado e evidência | Relevância |
|---|---|---|
| CRITICAL | Execução de SQL arbitrário a partir do corpo HTTP em `app.py:59-78` (F-1). | Um cliente que alcance a rota pode escolher leitura ou escrita no banco sem autorização observada; compromete confidencialidade e integridade. A rota não foi chamada. |
| CRITICAL | Reset de todas as tabelas de negócio por endpoint HTTP em `app.py:47-57` (F-2). | Operação destrutiva global sem autorização observada; pode apagar usuários, produtos, pedidos e itens. A rota não foi chamada. |
| HIGH | Consultas SQL concatenam dados de requisição em operações comuns, incluindo login, em `models.py:47-60, 109-110, 126-129, 289-299` (F-3). | Entradas não confiáveis alteram a consulta montada, com alcance em leitura/escrita/autenticação; usar parâmetros vinculados. |
| MEDIUM | Quantidade de item não é validada como positiva em `models.py:139-166` (F-6). | Quantidade negativa pode produzir total negativo e aumentar estoque ao persistir pedido. |
| MEDIUM | Escritas do pedido não têm rollback explícito para falhas intermediárias em `models.py:148-168` (F-7). | Pedido, itens e estoque podem ficar inconsistentes após falha de persistência; a conexão global amplia o risco de transação pendente. |
| LOW | Verificação de lista vazia redundante em `controllers.py:198-201` (F-9). | Duplicação local dificulta leitura, sem mudança funcional observada. |
| LOW | Import de `sqlite3` não utilizado em `models.py:1-2` (F-10). | Ruído de manutenção sem impacto funcional material observado. |

## Projeto 2 — `ecommerce-api-legacy` (Node.js/Express, SQLite)

| Severidade | Achado e evidência | Relevância |
|---|---|---|
| HIGH | Checkout associa operação a conta existente usando e-mail sem prova de identidade em `src/AppManager.js:28-42, 66-78` (F-1). | Permite executar inscrição relacionada a uma conta sem autenticar quem controla essa conta. |
| HIGH | O resultado do pagamento é decidido por prefixo informado no cartão, sem processador observável, em `src/AppManager.js:45-61` (F-2). | Dados do cliente determinam estado comercial/financeiro sem confirmação confiável de pagamento. |
| HIGH | Dados de pagamento e configuração são escritos em logs em `src/AppManager.js:40-47` (F-3). | Logs e seus sistemas de retenção/acesso passam a expor dados que não são necessários para diagnóstico; os valores foram omitidos. |
| MEDIUM | Inscrição, pagamento e auditoria são gravados em etapas sem transação atômica em `src/AppManager.js:50-61` (F-5). | Falha intermediária pode deixar registros relacionados inconsistentes ou ainda resultar em resposta de sucesso. |
| MEDIUM | Relatório financeiro consulta usuário/pagamento por inscrição e não limita resultados em `src/AppManager.js:80-129` (F-6). | Número de consultas e memória crescem com inscrições, elevando latência conforme o conjunto aumenta. |
| LOW | Import de `totalRevenue` sem uso no módulo examinado em `src/AppManager.js:1-3` (F-8). | Ruído de manutenção; a remoção exige confirmar todos os consumidores do escopo. |
| LOW | Criação da aplicação e início do listener estão juntos em `src/app.js:1-30` (F-9). | Importar o módulo para testes/reuso pode iniciar o servidor como efeito colateral, prejudicando composição e isolamento. |

## Projeto 3 — `task-manager-api` (Python/Flask, Flask-SQLAlchemy/SQLite)

| Severidade | Achado e evidência | Relevância |
|---|---|---|
| HIGH | Criação/atualização de usuário aceita alteração de `role` e `active` sem autorização observável em `routes/user_routes.py:42-79, 92-125` (F-1). | Um cliente sem prova de identidade pode atribuir papel privilegiado ou alterar estado de conta; papéis não devem ser confiados ao payload. |
| HIGH | Senhas são armazenadas/verificadas com MD5 em `models/user.py:27-32` (F-2). | Hash rápido sem KDF apropriada torna credenciais persistidas mais suscetíveis a tentativa offline se a base for obtida. |
| HIGH | `User.to_dict()` inclui `password` e seus handlers retornam esse dicionário em `models/user.py:16-25` e `routes/user_routes.py:27-40, 74-90, 92-132, 185-212` (F-3). | Respostas HTTP expõem o valor de autenticação armazenado, sem necessidade funcional; o relatório não reproduz hashes. |
| MEDIUM | Listagem de tarefas é ilimitada e consulta usuário/categoria dentro do loop em `routes/task_routes.py:11-63` (F-6). | A rota materializa tudo e pode executar até `1 + 2N` consultas para `N` tarefas. |
| MEDIUM | Relatório de resumo carrega conjuntos completos e consulta tarefas por usuário em `routes/report_routes.py:12-101` (F-7). | Agregação e dados detalhados crescem com tarefas e usuários sem limite de resposta observado. |
| LOW | Regra de atraso repete condição existente em `Task.is_overdue()` em `routes/task_routes.py:30-39, 71-80`, `routes/user_routes.py:171-180` e `models/task.py:50-61` (F-9). | Alterações futuras podem divergir entre endpoints; centralizar evita inconsistência de manutenção. |
| LOW | Imports sem referência observada em `routes/task_routes.py:7` e `routes/report_routes.py:8` (F-10). | Limpeza localizada, após confirmar ausência de uso dinâmico, sem impacto funcional material. |

## Limites e estado

- Esta análise e as evidências acima descrevem os snapshots estáticos originais registrados nas Fases 1 e 2; não constituem uma contagem adicional de findings.
- Na auditoria original, não houve instalação, teste, seed, boot ou chamada de API. As validações posteriores dos Projetos 1 e 2 estão documentadas separadamente em `audit-project-1.md` e `audit-project-2.md`; o Projeto 3 continua sem boot ou testes.
- Houve alterações de aplicação autorizadas e registradas nos Projetos 1 e 2. O Projeto 3 permanece sem alterações de aplicação e requer autorização específica para a Fase 3.
- Em particular, `/admin/reset-db` e `/admin/query` do Projeto 1 não foram invocados.
