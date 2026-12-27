# Auditoria Arquitetural — code-smells-project

- **Status atual:** Fase 3 **COMPLETE**, com base na validação pós-F-12 registrada neste relatório (26 testes, boot isolado e 16 verificações HTTP seguras) e na confirmação do usuário nesta conversa de que F-5 e F-11 foram verificados e resolvidos operacionalmente. Essa confirmação não foi verificada independentemente pelo auditor; nenhum banco, segredo ou deployment foi acessado nesta continuação. F-17 a F-19 permanecem findings MEDIUM e não bloqueiam o gate de CRITICAL/HIGH.
- **Baseline da Fase 2:** auditoria estática da revisão original, sem modificações de aplicação durante aquela fase; concluída. As contagens e findings da seção histórica abaixo descrevem somente o código anterior, não o estado atual.
- **Revisão/branch:** `main`, HEAD `3800f2c`; o checkout contém alterações staged no projeto e neste relatório. A validação atual considera o conteúdo do checkout, não apenas o commit HEAD.
- **Escopo da implementação/validação anterior:** `app.py`, `routes.py`, `controllers.py`, `services.py`, `models.py`, `database.py`, `password_migrations.py`, `money_email_migrations.py`, `requirements.txt`, `README.md` e `test_app.py`.
- **Stack declarada e instalada:** Python 3.14.6; Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9 instalados em virtualenv temporário; persistência SQLite via biblioteca padrão `sqlite3`. Não há ORM declarado no manifesto.
- **Domínio:** API de e-commerce para produtos, usuários, autenticação, pedidos e relatório de vendas.
- **Arquivos examinados:** 11 arquivos do escopo da implementação/validação anterior. A reauditoria estática complementar também conferiu novamente os arquivos relevantes, sem executar código nesta continuação.
- **Testes/boot atuais pós-F-12:** ambiente temporário com os pins declarados; `python -m unittest -v test_app` — 26 testes passaram, 0 falharam. O entrypoint `python -u app.py` iniciou em loopback com configuração e banco temporários; 16 verificações HTTP não destrutivas passaram. Um `ResourceWarning` de conexão SQLite não fechada ocorreu durante um teste, sem falha.

## Arquitetura e fluxo atuais (revisão estática)

- `app.py` é a factory/composition root Flask, configura CORS e registra o Blueprint. `INITIALIZE_DATABASE` é `False` por padrão; o schema não é criado ao abrir conexão nem no startup padrão. A inicialização é explícita via `flask --app app init-db` (ou configuração explícita da factory).
- `routes.py` declara as rotas e o middleware `before_request`: somente `GET /health`, `POST /usuarios` e `POST /login` são públicos; as demais rotas requerem Bearer token ativo. `admin_required` protege as operações administrativas, e os controllers verificam propriedade nos recursos de usuário/pedido aplicáveis.
- `controllers.py` valida dados de transporte e mapeia os resultados para respostas HTTP. `services.py` concentra a regra/transação de criação de pedidos. `models.py` contém persistência SQLite e serialização allowlist; parte de relatórios e validações permanece fora do serviço, portanto a separação MVC é incremental.
- `database.py` associa a conexão SQLite ao contexto Flask (`g`) e a fecha no teardown. As queries examinadas em `models.py` usam placeholders e parâmetros. A factory não insere dados de exemplo.
- Fluxo representativo: `POST /pedidos` → middleware valida token e estabelece `g.current_user` → controller deriva a identidade do usuário autenticado e valida o payload → serviço agrupa linhas repetidas, valida quantidades/estoque e executa as escritas numa transação `BEGIN IMMEDIATE` → modelos persistem pedido/itens/estoque. Essa descrição é estática; não foi exercitada em runtime nesta revisão.
- `/admin/reset-db` e `/admin/query` passam primeiro pela exigência de Bearer token e depois retornam 410 fixo. O handler de desativação não lê o corpo nem acessa o banco. Não foram chamadas durante esta revisão.
- O inventário atual abaixo deriva do código-fonte e não prova o comportamento em runtime. Os achados e a tabela de inventário do baseline original são históricos; não descrevem as rotas atuais.

## Inventário atual de rotas (derivado estaticamente)

O middleware global exige Bearer token ativo em todas as rotas, exceto `GET /health`, `POST /usuarios` e `POST /login`. O inventário deriva do código; as verificações runtime atuais estão discriminadas abaixo e cobriram os fluxos seguros indicados, sem provar estado de deployments/dados operacionais.

| Método | Caminho | Handler | Resposta/status derivados do código | Acesso/efeito observado no código |
|---|---|---|---|---|
| GET | `/` | `controllers.index` | 200: `mensagem`, `versao`, `endpoints`. | Bearer requerido; leitura do índice da API. |
| GET | `/produtos` | `controllers.listar_produtos` | 200: `dados[]`, `sucesso`; sem paginação nos parâmetros HTTP. | Bearer requerido; leitura limitada a 100 por padrão. |
| GET | `/produtos/busca` | `controllers.buscar_produtos` | 200: `dados[]`, `total` (quantidade retornada), `sucesso`; 400: faixa de preço inválida. | Bearer requerido; filtros e limite fixo padrão 100, sem paginação. |
| GET | `/produtos/<int:id>` | `controllers.buscar_produto` | 200: `dados`, `sucesso`; 404: erro de não encontrado. | Bearer requerido; leitura de produto. |
| POST | `/produtos` | `controllers.criar_produto` | 201: `dados.id`, `sucesso`, `mensagem`; 400: validação. | Bearer + admin; cria produto. |
| PUT | `/produtos/<int:id>` | `controllers.atualizar_produto` | 200: `sucesso`, `mensagem`; 400: validação; 404: produto ausente ou não atualizado. | Bearer + admin; atualiza produto. |
| DELETE | `/produtos/<int:id>` | `controllers.deletar_produto` | 200: `sucesso`, `mensagem`; 404: produto ausente ou não removido. | Bearer + admin; exclui produto. |
| GET | `/usuarios` | `controllers.listar_usuarios` | 200: `dados[]`, `sucesso`; sem paginação nos parâmetros HTTP. | Bearer + admin; serialização pública sem senha/hash; limite fixo padrão 100. |
| GET | `/usuarios/<int:id>` | `controllers.buscar_usuario` | 200: `dados`, `sucesso`; 404: ausente ou não pertencente ao cliente. | Bearer; somente o próprio usuário ou admin. |
| POST | `/usuarios` | `controllers.criar_usuario` | 201: `dados.id`, `sucesso`; 400: payload inválido; 409: email duplicado. | Público; cria conta ativa com papel `cliente` e senha com hash. |
| POST | `/login` | `controllers.login` | 200: `dados`, `sucesso`, `mensagem`, `access_token`, `token_type`, `expires_at`; 400: payload inválido; 401: credenciais inválidas. | Público; valida credenciais com `check_password_hash` e emite token. |
| POST | `/logout` | `controllers.logout` | 200: `sucesso`, `mensagem`. | Bearer requerido; revoga o token atual. |
| POST | `/pedidos` | `controllers.criar_pedido` | 201: `dados`, `sucesso`, `mensagem`; 400: validação. | Bearer requerido; usa a identidade autenticada, não o `usuario_id` do corpo; cria pedido e altera estoque transacionalmente. |
| GET | `/pedidos` | `controllers.listar_todos_pedidos` | 200: `dados[]`, `sucesso`, `paginacao`; 400: paginação inválida. | Bearer + admin; página configurável, padrão 100 por resposta. |
| GET | `/pedidos/usuario/<int:usuario_id>` | `controllers.listar_pedidos_usuario` | 200: `dados[]`, `sucesso`, `paginacao`; 400: paginação inválida; 404: usuário ausente ou não proprietário. | Bearer; somente os próprios pedidos ou admin; página configurável, padrão 100. |
| PUT | `/pedidos/<int:pedido_id>/status` | `controllers.atualizar_status_pedido` | 200: `sucesso`, `mensagem`; 400: status inválido; 404: pedido ausente. | Bearer + admin; altera status. |
| GET | `/relatorios/vendas` | `controllers.relatorio_vendas` | 200: `dados`, `sucesso`. | Bearer + admin; retorna agregados de vendas. |
| GET | `/health` | `controllers.health_check` | 200: `status`, `database`, `versao`; 503: status de erro e detalhe genérico. | Público; consulta `SELECT 1`; resposta mínima. |
| POST | `/admin/reset-db` | `routes.reset_database` | 410: erro fixo com `sucesso: false`; sem token válido, middleware responde 401. | Bearer requerido; sem autorização administrativa adicional; não lê corpo nem acessa banco. |
| POST | `/admin/query` | `routes.executar_query` | 410: erro fixo com `sucesso: false`; sem token válido, middleware responde 401. | Bearer requerido; sem autorização administrativa adicional; não lê corpo nem acessa banco. |

As rotas GET também recebem os métodos automáticos `HEAD`/`OPTIONS` do Flask quando aplicáveis; o middleware de autenticação continua executando antes do handler automático. O efeito de `OPTIONS` em clientes browser cross-origin é analisado no F-19.

## Reauditoria Fase 2 — política de senha (2026-12-23, read-only)

Esta reauditoria focada verificou a conformidade atual do cadastro com o Standard 6, agora alinhado à decisão de exigir 12 caracteres para senhas novas/alteradas. Nenhum arquivo de aplicação foi alterado nesta fase. Os findings históricos F-1 a F-11 abaixo continuam identificados como baseline; as pendências operacionais atuais de F-5 e F-11 permanecem descritas no checklist e na conclusão da Fase 3.

### [MEDIUM] F-12 — cadastro aceita senha nova abaixo do mínimo definido — `code-smells-project/controllers.py:137-148`; `test_app.py:130-147`
- **Evidência:** `criar_usuario()` verifica somente que nome, email e senha são strings não vazias (linhas 141-145) e então persiste a senha via `models.criar_usuario()` (147). Não há validação de comprimento. O teste de cadastro público usa `senha-nova` (10 caracteres) e espera HTTP 201 (134, 139), apesar do Standard 6 definir o mínimo de 12 para senhas novas.
- **Cenário/impacto:** um cliente anônimo pode cadastrar uma conta com senha entre 1 e 11 caracteres; valores curtos reduzem a resistência contra tentativa de adivinhação caso a credencial seja atacada. O código atual armazena hash, o que reduz exposição de texto puro, mas não satisfaz o limite de política acordado.
- **Por que esta severidade:** lacuna de validação de política de credenciais no cadastro, sem evidência de bypass de autenticação ou exposição direta no estado atual; impacto menor que os achados HIGH/CRITICAL históricos.
- **Recomendação:** aplicar mínimo de 12 caracteres apenas a senhas novas/alteradas; adicionar testes de fronteira rejeitando 11 e aceitando 12; documentar o limite. Não aplicar a regra ao login nem à verificação/rehash transparente de senha legada após sucesso.
- **Compatibilidade:** cadastros com senha inferior a 12 passarão de sucesso para erro de validação HTTP 400; cadastro válido mantém o contrato HTTP 201 e o shape atual. O contrato do login não deve mudar para contas existentes com senhas curtas.

**Contagem desta reauditoria focal:** 0 novos CRITICAL, 0 novos HIGH, 1 novo MEDIUM, 0 novos LOW (1 finding). As pendências de alta severidade F-5 e F-11 já registradas permanecem bloqueadas por verificações operacionais não autorizadas; esta reauditoria não as marca como resolvidas.

## Findings do baseline original (históricos; não representam o código atual)

Os achados F-1 a F-11 abaixo foram identificados na auditoria estática do código original. A disposição atual de cada um está na tabela da Fase 3; a contagem ao final desta seção é apenas a contagem histórica do baseline. Não interpretar como findings ativos atuais sem considerar essa disposição.

### [CRITICAL] F-1 — Execução de SQL arbitrário acessível por rota sem autorização — `code-smells-project/app.py:59-78`
- **Evidência:** a rota POST lê `dados["sql"]` (fallback vazio), passa o texto diretamente a `cursor.execute()`; classifica apenas pelo prefixo `SELECT`, retorna linhas para consultas e chama `commit()` para os demais comandos. Não há autorização nesta função nem na inscrição da rota examinada.
- **Cenário/impacto:** um cliente que alcance a rota pode escolher uma instrução SQL contra o banco da aplicação; além de consultar dados, pode alterar/excluir registros e confirmar a alteração. A resposta de erro também devolve texto da exceção.
- **Por que esta severidade:** há caminho HTTP sem autorização observada para execução de consulta/operação arbitrária com leitura e escrita no banco, alinhado à definição CRITICAL do catálogo.
- **Recomendação:** remover esta rota da aplicação exposta. Se houver necessidade operacional legítima, substituí-la por operações administrativas específicas, autenticadas, autorizadas, auditadas e sem SQL arbitrário.
- **Compatibilidade:** não preservar a capacidade de executar SQL arbitrário; documentar a remoção ou responder com negação segura. Não testar enviando SQL.

### [CRITICAL] F-2 — Rota pública de reset apaga todas as tabelas de negócio — `code-smells-project/app.py:47-57`
- **Evidência:** handler POST executa `DELETE` em `itens_pedido`, `pedidos`, `produtos` e `usuarios` e confirma com `commit()`. Nenhuma checagem de autorização é visível.
- **Cenário/impacto:** qualquer cliente que alcance a rota pode apagar os dados de negócio de todas as quatro tabelas, sem mecanismo de recuperação implementado no handler.
- **Por que esta severidade:** operação destrutiva global está exposta por HTTP sem autorização observada; o impacto abrange o conjunto principal de dados da aplicação.
- **Recomendação:** remover a rota de runtime distribuído. Para desenvolvimento, usar fixture/comando fora da aplicação e restrito a banco descartável; qualquer ferramenta operacional precisa de autenticação forte e controles explícitos.
- **Compatibilidade:** não manter o efeito de reset público. Não invocar esta rota durante auditoria ou validação.

### [HIGH] F-3 — SQL injection em operações comuns de produto, usuário, login e busca — `code-smells-project/models.py:47-50, 57-60, 109-110, 126-129, 289-299`
- **Evidência:** valores textuais provenientes dos handlers são concatenados na string SQL em criação/atualização de produto, login, criação de usuário e busca; `cursor.execute()` recebe a string resultante. Os handlers aceitam esses campos da requisição e não fazem escaping SQL.
- **Cenário/impacto:** uma entrada textual com sintaxe SQL pode alterar a interpretação de uma consulta ou causar erro em fluxos acessíveis por HTTP; no login, a condição de autenticação também é construída com os valores fornecidos pelo cliente. A API SQLite pode rejeitar múltiplas instruções em uma chamada, mas isso não neutraliza a alteração da instrução única montada por concatenação.
- **Por que esta severidade:** entradas remotas não confiáveis alcançam várias consultas de leitura e escrita, incluindo autenticação, com impacto de confidencialidade/integridade.
- **Recomendação:** substituir toda concatenação de dados por placeholders `?` e parâmetros separados; selecionar apenas as colunas necessárias e adicionar testes com entradas contendo caracteres especiais, sem executar payloads contra o ambiente real.
- **Compatibilidade:** manter rotas, status e formatos válidos; entradas inválidas devem falhar com erro seguro e sem revelar detalhes SQL.

### [HIGH] F-4 — Endpoints de consulta de usuário serializam senha — `code-smells-project/models.py:72-103`; `controllers.py:128-144`
- **Evidência:** os mapeamentos de `get_todos_usuarios()` e `get_usuario_por_id()` incluem a chave `senha`; os handlers retornam esses objetos diretamente em `GET /usuarios` e `GET /usuarios/<int:id>`. A inscrição dessas rotas não mostra proteção de acesso.
- **Cenário/impacto:** um consumidor que chame um desses endpoints recebe a credencial armazenada de cada usuário ou do usuário escolhido, em vez de somente dados públicos.
- **Por que esta severidade:** campo de autenticação é exposto diretamente pela fronteira HTTP, em endpoints sem autorização observada.
- **Recomendação:** usar serializador público allowlist sem senha/hash; restringir listagem e consulta de usuários a papéis autorizados; adicionar testes que garantam ausência do campo em qualquer resposta pública.
- **Compatibilidade:** remover o campo sensível é uma mudança intencional de segurança; demais campos e formatos podem permanecer.

### [HIGH] F-5 — Senhas armazenadas e verificadas em texto puro — `code-smells-project/database.py:27-34, 75-84`; `models.py:122-131, 105-120`
- **Evidência:** a coluna é `senha TEXT`; a criação do usuário grava o valor recebido diretamente e o login compara o valor recebido com a coluna em SQL. O seed inicial também grava valores diretamente, sem função de hash.
- **Cenário/impacto:** acesso ao arquivo SQLite, backup ou vazamento de dump revela credenciais reutilizáveis em texto legível; a recuperação da base também expõe senhas sem custo de quebra.
- **Por que esta severidade:** armazenamento e verificação de credencial não usam KDF/hash próprio para senha e afetam todas as contas persistidas.
- **Recomendação:** adotar KDF apropriado (por exemplo, utilitários Werkzeug já adequados à versão Flask declarada), verificar hashes no login e planejar migração segura; não registrar nem devolver senha/hash. Invalidar/rotacionar credenciais de demonstração conforme ambiente.
- **Compatibilidade:** login precisa preservar contrato de sucesso/falha; migração dos registros existentes deve ser explícita, sem reset automático de dados.

### [HIGH] F-11 — Health check público devolve segredo ativo e detalhes internos — `code-smells-project/controllers.py:264-292`; `app.py:6-8, 30`
- **Evidência:** a rota `GET /health` é registrada sem proteção observável; a resposta inclui contagens, caminho do banco, estado de debug e o valor configurado como `SECRET_KEY` no app. No erro, também devolve o texto da exceção.
- **Cenário/impacto:** um cliente que alcance o endpoint pode obter a chave de assinatura configurada e metadados da implantação; se a aplicação usar essa chave para assinar sessões/tokens, a exposição permite falsificação, além de revelar detalhes operacionais.
- **Por que esta severidade:** há divulgação direta de configuração sensível pela resposta HTTP pública, com potencial impacto de autenticação e informação interna.
- **Recomendação:** remover segredo, caminho, debug e exceções da resposta; retornar apenas estado mínimo, carregar/rotacionar segredo por configuração segura e manter diagnósticos apenas nos logs internos.
- **Compatibilidade:** manter um health check simples de disponibilidade; omitir campos sensíveis é uma mudança intencional de segurança.

### [MEDIUM] F-6 — Quantidade negativa permite pedido de total negativo e aumenta estoque — `code-smells-project/models.py:139-146, 154-166`
- **Evidência:** a regra só verifica se `estoque < quantidade`; não há validação de que `quantidade` seja inteiro positivo. O total multiplica preço pela quantidade e a atualização calcula `estoque - quantidade`.
- **Cenário/impacto:** um item com quantidade negativa passa na comparação de estoque, subtrai valor do total do pedido e, ao persistir, subtrai um número negativo do estoque, aumentando-o.
- **Por que esta severidade:** entrada inválida produz diretamente estado comercial incorreto, mas exige que o cliente envie um pedido com quantidade negativa e o impacto fica limitado às operações afetadas.
- **Recomendação:** validar schema e regra de domínio antes de qualquer escrita (`quantidade` inteiro e maior que zero); reforçar a invariante também no serviço/modelo e cobrir casos de fronteira.
- **Compatibilidade:** pedidos válidos mantêm formato e status; quantidades não positivas devem retornar erro de validação 400, não criar pedido.

### [MEDIUM] F-7 — Pedido multi-escrita não executa rollback explícito ao falhar — `code-smells-project/models.py:148-168`; `controllers.py:218-220`; `database.py:4-11`
- **Evidência:** após o primeiro INSERT, o fluxo cria itens e altera estoque e só confirma no final. Não há `try/rollback` local; o controller captura a exceção e responde 500. A conexão é global e compartilhada pelo módulo.
- **Cenário/impacto:** se uma escrita posterior ao primeiro INSERT falhar, o handler retorna 500 sem rollback explícito; a conexão global pode continuar com transação pendente e uma operação futura que use a mesma conexão pode interagir com essas alterações não confirmadas.
- **Por que esta severidade:** falha no meio de uma operação composta pode comprometer consistência transacional; é um risco de confiabilidade com pré-condição de erro de persistência durante o fluxo.
- **Recomendação:** envolver todo o caso de uso em transação explícita com rollback em qualquer falha e evitar conexão global compartilhada entre requisições; testar falha induzida em banco temporário e confirmar estado integralmente revertido.
- **Compatibilidade:** sucesso permanece 201 com pedido criado; falha deve continuar falhando, sem persistência parcial ou resposta de sucesso.

### [MEDIUM] F-8 — Listagens de pedidos sem limite e com consultas por pedido/item — `code-smells-project/models.py:171-201, 203-233`; `controllers.py:222-235`
- **Evidência:** as duas funções buscam todos os pedidos sem `LIMIT`/paginação. Para cada pedido consultam itens e, para cada item, consultam o nome do produto em novo cursor.
- **Cenário/impacto:** com `N` pedidos e `I` itens no total, a montagem exige aproximadamente `1 + N + I` consultas, além de materializar todas as linhas na memória e resposta HTTP.
- **Por que esta severidade:** custo e memória crescem com os dados e afetam listagens normais; não há limite de domínio identificado no código examinado.
- **Recomendação:** estabelecer paginação com ordenação estável e carregar itens/produtos por consulta agrupada/join; preservar a estrutura JSON dos pedidos.
- **Compatibilidade:** adicionar parâmetros opcionais de paginação e documentar o comportamento; manter o shape de cada pedido e definir claramente defaults/limites.

### [LOW] F-9 — Verificação duplicada de lista vazia — `code-smells-project/controllers.py:198-201`
- **Evidência:** `if not itens or len(itens) == 0` repete a condição de vazio; para listas, `not itens` já cobre o caso.
- **Cenário/impacto:** não muda o resultado observado, mas duplica lógica e distrai na validação do pedido.
- **Por que esta severidade:** redundância local sem impacto de segurança ou comportamento.
- **Recomendação:** manter uma única checagem e conservar a mesma mensagem/status 400.
- **Compatibilidade:** nenhuma alteração de contrato esperada.

### [LOW] F-10 — Import `sqlite3` não utilizado no módulo de modelos — `code-smells-project/models.py:1-2`
- **Evidência:** após verificar o módulo inteiro, `sqlite3` aparece apenas na instrução de import; as operações usam a conexão retornada por `get_db()` e não referenciam o símbolo.
- **Cenário/impacto:** import desnecessário e pequena carga/ruído de manutenção.
- **Por que esta severidade:** limpeza localizada sem impacto funcional material.
- **Recomendação:** remover o import após confirmar que não há referência dinâmica (nenhuma foi observada no módulo auditado).
- **Compatibilidade:** nenhuma alteração de contrato esperada.

## Revisão de APIs deprecated

- **APIs deprecated/removidas verificadas:** nenhuma identificada nas chamadas dos arquivos de aplicação examinados.
- **Versões verificadas:** `requirements.txt` declara Flask 3.1.1 e Flask-CORS 5.0.1. Não declara SQLAlchemy ou outra ORM; o SQLite é usado pela biblioteca padrão.
- **Limitações/candidatos não verificados:** versão exata do runtime Python e versões efetivamente instaladas não estão declaradas/examinadas. Portanto, não se afirma ausência de depreciações em ambiente instalado, apenas que nenhum uso deprecated foi confirmado no escopo estático e nos pins declarados.

## Contagem de severidade do baseline histórico

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 2 | 4 | 3 | 2 | 11 |

## MVC proposto

- `src/config/`: configuração por ambiente e composição via `create_app`; sem segredo embutido; conexão/banco configuráveis.
- `src/views/` ou Blueprints: rotas HTTP e parsing/serialização, com autenticação/autorização e schemas.
- `src/controllers/`: coordenação de requisição e mapeamento de resultados/erros para respostas HTTP.
- `src/services/`: casos de uso de pedidos, usuários/autenticação, produtos e relatórios; invariantes de domínio e fronteira transacional.
- `src/repositories/` ou `src/models/`: consultas SQLite parametrizadas e mapeamento de persistência, sem objetos Flask.
- `src/errors/`: tradução centralizada para respostas seguras; logs internos sem credenciais/SQL sensível.
- Inicialização de schema/seed fora do fluxo de requisição, com migração/fixture explícita; não apagar dados no boot.

## Validação anterior à correção de F-12 (2026-12-23)

- Ambiente isolado: virtualenv temporário `/tmp/code-smells-validation.PwkPvW/venv`; instalados os pins de `requirements.txt` (Flask 3.1.1, Flask-CORS 5.0.1, Werkzeug 3.1.9). Python reportado: 3.14.6.
- Suíte: `$VENV/bin/python -m unittest -v test_app` — **23 testes passaram, 0 falharam**, em 3,442 s. Foi emitido um `ResourceWarning` de conexão SQLite não fechada no teste `test_customers_cannot_read_another_users_profile_or_orders`; o teste e a suíte passaram.
- Banco/schema: `flask --app app init-db` executado com configuração temporária apontando para SQLite recém-criado fora do repositório. Nenhum banco operacional ou arquivo `loja.db` foi aberto. Migração foi exercitada apenas pela suíte, em dados sintéticos; não houve migração contra banco persistente.
- Boot: entrypoint real `python app.py`, `127.0.0.1`, porta efêmera, segredo de teste e debug desligado.
- Smoke: **24 verificações HTTP passaram** na instância isolada: health 200 com JSON mínimo; raiz sem token 401; cadastro/login públicos 201/200; leitura/busca de produtos, perfil e pedidos próprios; acesso de cliente à listagem global de pedidos 403; criação/listagem/relatório administrativos; update/delete somente com IDs sentinela inexistentes (404); `/admin/reset-db` e `/admin/query` sem token 401 e admin autenticado 410 fixo; logout 200. As rotas administrativas perigosas não receberam SQL executável nem solicitação de reset. Nenhum DELETE bem-sucedido ocorreu.
- A primeira tentativa de criação de produto no smoke usou categoria inválida e recebeu 400; o fixture sintético foi corrigido para a categoria permitida `geral` e as verificações repetidas passaram. Nenhum código foi alterado por essa correção.
- Dados temporários foram descartados ao fim do smoke. Serviços externos não foram chamados. Esses resultados pertencem à validação anterior à correção de F-12; a evidência pós-correção está registrada na seção de validação pós-F-12.

## Fase 3 — refatoração e validação observadas

A seção acima preserva a auditoria e a contagem da Fase 2 como baseline do código original. A aplicação foi refatorada posteriormente em `app.py`, `routes.py`, `controllers.py`, `services.py`, `models.py` e `database.py`; o README do projeto descreve configuração, execução, testes e limitações atuais.

### Validação pós-F-12 — 2026-12-23

- Ambiente isolado: `/tmp/refactor-code-smells-p3-20261223`; instalado `requirements.txt` com Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9 em Python 3.14.6.
- Suíte: `$VENV/bin/python -m unittest -v test_app` — **26 testes passaram, 0 falharam**, em 4,019 s. Foi observado um `ResourceWarning` de conexão SQLite não fechada em `test_customers_cannot_read_another_users_profile_or_orders`; sem falha nos testes.
- Inicialização: `flask --app app init-db` apontando para banco SQLite recém-criado em diretório temporário; boot do entrypoint real `$VENV/bin/python -u app.py` em `127.0.0.1:56825`, `FLASK_DEBUG=0`, segredo dummy e banco temporário.
- Smoke não destrutivo: **16 verificações passaram** — health 200; raiz anônima 401; cadastro com 11 caracteres 400 e com 12 caracteres 201; login da conta nova com 12 caracteres 200 e de conta existente com 11 caracteres 200; perfil próprio, listagem/busca de produtos e pedidos próprios 200; listagem global de pedidos e relatório por cliente 403; pedido vazio 400 sem escrita; `/admin/reset-db` e `/admin/query` autenticados responderam 410 fixo; logout 200.
- A primeira passagem do harness esperava 403 para os endpoints aposentados de reset/query, mas observou a resposta fixa 410 já definida no código; nenhum reset ou SQL foi enviado. O smoke foi repetido com a expectativa correta e os 16 checks passaram.
- Não foram acessados bancos persistentes, dados ou segredos operacionais, nem serviços externos. O banco temporário foi descartado. Esses resultados não resolvem a migração desconhecida de F-5 nem a rotação operacional de F-11.

### Disposição dos findings

As disposições abaixo combinam inspeção do checkout com a suíte e smoke executados em 2026-12-23. A evidência é isolada e não dá acesso a dados, segredos ou deployments operacionais.

| Finding | Disposição pós-refatoração | Evidência/verificação |
|---|---|---|
| F-1 — SQL arbitrário em `/admin/query` | Resolvido no runtime atual: a rota está aposentada e retorna 410 fixo após autenticação; não lê corpo nem acessa persistência. | Teste atual instrumenta `get_db`/`get_json` para falhar caso sejam chamados; suíte passou. Smoke: anônimo 401, admin 410. Nenhum SQL executável foi enviado. |
| F-2 — reset público em `/admin/reset-db` | Resolvido no runtime atual: rota aposentada, sem efeito de reset, resposta 410 após autenticação. | Teste atual verifica que não lê corpo nem acessa banco; suíte passou. Smoke: anônimo 401, admin 410. Nenhuma operação de reset foi solicitada. |
| F-3 — SQL injection | Resolvido no código para as consultas examinadas: entradas são parâmetros separados em placeholders; consultas usam colunas explícitas onde aplicável. | Inspeção atual de `models.py`; testes de busca/login com entradas SQL-looking dentro da suíte atual de 26 testes; smoke incluiu busca de produto. |
| F-4 — exposição de senha | Resolvido no código: serializador allowlist, consultas de usuário selecionam colunas públicas, listagem restrita a admin e detalhe restrito ao próprio usuário/admin. | Testes atuais de listagem, detalhe e login sem senha/hash passaram; smoke verificou perfil próprio. |
| F-5 — senha em texto puro | Mitigação de código verificada; **resolução operacional confirmada pelo usuário em 2026-12-23**. | A suíte registrada cobre hash/login e migração sintética. O usuário informou que verificou e resolveu a pendência operacional; detalhes e evidência independente não foram fornecidos nesta conversa, e nenhum banco operacional foi acessado pelo auditor. |
| F-6 — quantidade inválida | Mitigado: valida tipos/quantidades antes de escrita e condiciona atualização de estoque. | Testes de quantidade negativa e linhas duplicadas passaram na suíte atual. |
| F-7 — falta de rollback | Mitigado: criação do pedido usa transação e rollback em falha. | Teste de falha simulada verificando pedido/itens/estoque passou na suíte atual. |
| F-8 — listagem ilimitada/N+1 de pedidos | Resolvido no código atual: consultas agrupadas com `JOIN`, limite e paginação configurável por `page`/`per_page`, com metadados de total. | Inspeção de `controllers.py:59-71, 287-312` e `models.py:226-290`; o registro pós-F-12 também documenta teste de paginação com 101 pedidos. Nesta reauditoria não houve nova execução. |
| F-9 — condição redundante | Corrigido. | Inspeção do controller atualizado. |
| F-10 — import não utilizado | Corrigido. | Inspeção do módulo `models.py` atualizado. |
| F-11 — health check expõe detalhes | Mitigação de código verificada; **resolução operacional confirmada pelo usuário em 2026-12-23**. | Teste do JSON mínimo e smoke pós-F-12 estão registrados. O usuário informou que verificou e resolveu a pendência operacional; detalhes e evidência independente não foram fornecidos nesta conversa, e nenhum segredo/deployment foi acessado pelo auditor. A invalidação de sessões só é aplicável se sessões assinadas por esse segredo eram usadas. |
| F-12 — mínimo de senha nova ausente | Resolvido no código e documentado: cadastro rejeita senhas com menos de 12 caracteres; login permanece compatível com contas existentes curtas. | Testes de fronteira 11→400 e 12→201/login 200 passaram; smoke também verificou login com conta existente de 11 caracteres. README atualizado. |

### Checklist dos findings CRITICAL/HIGH

- **F-1 (CRITICAL):** remover SQL arbitrário do runtime — atendido; operações administrativas específicas em substituição — nenhuma necessidade funcional foi identificada, rota responde 410; compatibility — comportamento inseguro não preservado e resposta segura documentada; verificação — testes de rejeição sem leitura do corpo/banco + 401/410 em loopback.
- **F-2 (CRITICAL):** remover reset do runtime — atendido; fixture/comando de desenvolvimento restrito a banco descartável — schema é inicializado explicitamente e sem reset automático; controles explícitos em runtime — rota aposentada; verificação — teste e 401/410 sem solicitar reset.
- **F-3 (HIGH):** parametrizar valores em SQL — inspecionado; selecionar colunas necessárias — consultas examinadas usam colunas explícitas; entradas especiais — casos de busca/login passaram; preservar contratos válidos e erro SQL seguro — suíte e smoke atuais passaram.
- **F-4 (HIGH):** serializador allowlist sem credencial — atendido; proteger listagem/detalhe — admin/owner enforced; ausência de campo em respostas — testes passaram.
- **F-5 (HIGH histórico):** KDF, verificação de hash, não exposição e migração explícita — código/testes sintéticos verificados; o usuário confirmou nesta conversa que também verificou e resolveu a pendência operacional. O auditor não acessou banco ou credenciais persistentes e registra a resolução como confirmação do usuário, sem validação independente.
- **F-11 (HIGH histórico):** health mínimo e sem detalhes — código/teste/smoke verificados; segredo externo — fonte lê `FLASK_SECRET_KEY`; o usuário confirmou nesta conversa que verificou e resolveu a pendência operacional. O auditor não acessou segredo ou deployment e registra a resolução como confirmação do usuário, sem validação independente. Invalidação de sessões só é aplicável se sessões assinadas por esse segredo eram usadas.

Com a confirmação do usuário, F-5 e F-11 deixam de bloquear o gate CRITICAL/HIGH; esta disposição não afirma que o auditor executou ou verificou as operações externas.

### Revalidação independente complementar — 2026-12-23

- Foi criada uma cópia temporária a partir dos 16 arquivos regulares rastreados do projeto; nenhum arquivo ignorado, `.gitignore`, banco do repositório ou segredo real foi lido ou copiado. Ambiente: Python 3.14.6; Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9, instalados na virtualenv temporária.
- `python -m unittest -v test_app` na cópia isolada: **23 testes passaram, 0 falharam**. Para evitar executar SQL da fixture, somente a cópia temporária do teste substituiu o corpo de `/admin/query` por payload inerte; o teste continuou verificando que a rota aposentada ignora o corpo. Nenhum arquivo do checkout foi alterado.
- O entrypoint real `python -u app.py` iniciou em loopback com `FLASK_DEBUG=0`, chave dummy e banco SQLite temporário; o listener observado foi `127.0.0.1:54676`. O banner da aplicação imprimiu porta 5000 apesar do bind observado na porta efêmera 54676.
- Quatro verificações HTTP não destrutivas passaram: `GET /health` → 200; `GET /` sem token → 401; `POST /login` com `{}` → 400; `POST /usuarios` com `{}` → 400. Durante o smoke TCP não foram enviados fluxos válidos de escrita nem chamadas às rotas administrativas perigosas; não houve migração nem DELETE bem-sucedido. A suíte executou em ambiente de teste isolado. Esta execução é uma revalidação independente complementar; o smoke mais amplo de 24 verificações documentado acima permanece como evidência separada.
- Avisos: `ResourceWarning` de conexão SQLite não fechada em um teste que passou e o aviso padrão do servidor de desenvolvimento; o processo foi encerrado intencionalmente. Bancos persistentes, segredos/deployments e serviços externos não foram acessados.

### Revalidação isolada adicional do checkout atual — 2026-12-23

- Em uma cópia temporária dos arquivos rastreados e do conteúdo atual do checkout, o ambiente virtual isolado instalou as dependências declaradas. `python -m unittest -v` — **26 testes passaram, 0 falharam**, em aproximadamente 5,1 s. A suíte emitiu um `ResourceWarning` de conexão SQLite não fechada em um teste; não afetou o resultado.
- O entrypoint real `python app.py` iniciou em `127.0.0.1:43101`, com `FLASK_DEBUG=false`, chave dummy exclusiva da validação e `DATABASE_PATH` em SQLite temporário fora do checkout. Dois probes HTTP seguros: `GET /health` → **200** (`status: ok`, `database: connected`) e `GET /relatorios/vendas` sem autenticação → **401**.
- Esta execução complementar não repetiu o smoke amplo de 16 probes nem os quatro probes da revalidação independente anterior; ambos permanecem evidências separadas. Nenhuma rota administrativa perigosa, escrita válida, migração ou banco persistente foi acionado. Não foram lidos arquivos ignorados, credenciais ou configurações operacionais.
- O resultado confirma testes, boot e os dois contratos HTTP acima na instância temporária; não comprova migração de credenciais persistentes, rotação de segredo de deployment ou invalidação de sessões. F-5 e F-11 continuam bloqueando o gate.

### Arquitetura e limites residuais

- `app.py` é a composition root/factory Flask e entrypoint; `routes.py` declara o Blueprint; `controllers.py` valida transporte e mapeia respostas; `services.py` coordena o caso de uso de pedido e a transação; `models.py` contém persistência SQLite; `database.py` gerencia conexão por contexto e criação explícita do schema.
- A extração é incremental, não uma separação perfeita: validações de produto e partes do relatório/cálculos permanecem em controller/model. A revisão atual confirmou em runtime, na instância isolada, autenticação Bearer fora da allowlist pública e autorização administrativa/proprietária nos fluxos cobertos. Novas contas usam hash e o login não compara senha enviada com plaintext. Contas legadas só deixam de permanecer em texto puro após migração explícita no banco correspondente; nenhum banco operacional foi inspecionado ou migrado, portanto o estado dos dados é desconhecido.
- O schema **não** é inicializado por padrão: `INITIALIZE_DATABASE=False`; `init-db` é explícito. Os testes configuram inicialização em arquivos temporários isolados.
- **Documentação de configuração — corrigida nesta revisão:** o README agora documenta `DATABASE_PATH`, `FLASK_SECRET_KEY`, `FLASK_DEBUG` e `PORT`, as variáveis lidas do ambiente; também esclarece que o timeout SQLite é fixo em 5 segundos (`DATABASE_TIMEOUT` não é configurável) e que `DATABASE_URI` não é lida/suportada. Nenhum valor secreto foi lido.

### Evidência runtime anterior às mudanças de autenticação/autorização

- **Dependências, suíte e migração sintética (registro de 2026-12-22):** um virtualenv temporário fora do repositório recebeu os pins Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9; o registro reporta 15 testes aprovados (`Ran 15 tests`, `OK`) e migração CLI exercitada em arquivo SQLite temporário (`migrated=1`, depois `migrated=0`). A hash resultante foi verificada com `check_password_hash`. Esses resultados são anteriores às mudanças de autenticação/autorização e não validam o código atual; a migração continua comprovada somente com dados sintéticos.
- **Boot e smoke HTTP anteriores às mudanças de autenticação/autorização:** o registro anterior observou GET `/`, `/health`, `/produtos`, `/produtos/busca?q=teclado`, `/usuarios`, `/pedidos` e `/relatorios/vendas` com 200, POST `/login` para usuário inexistente com 401 e POST `/admin/reset-db` e `/admin/query` com 410. O smoke foi executado em SQLite temporário/loopback, sem writes destrutivos. Como antecede a autenticação atual, não é evidência do comportamento protegido atual.
- **Execução ainda mais antiga:** 10 testes e smoke de 19 combinações em dados descartáveis; registro histórico substituído pela execução de 15 testes antes das mudanças de autenticação. Nenhuma dependência foi adicionada ao repositório.

### Conclusão da Fase 3

A validação pós-F-12 registrada anteriormente teve 26 testes aprovados, boot isolado e 16 verificações HTTP seguras; não foi repetida nesta reauditoria. F-12 está resolvido: cadastro aplica mínimo de 12 caracteres e login existente com senha de 11 caracteres continua funcionando. O usuário confirmou nesta conversa que verificou e resolveu operacionalmente F-5 e F-11; por isso, a Fase 3 é registrada como **COMPLETE** no gate CRITICAL/HIGH, apoiada também pelos testes, boot e smoke anteriores documentados. Essa confirmação é do usuário e não foi verificada independentemente; nenhum banco real, segredo operacional ou deployment foi acessado/modificado pelo auditor nesta continuação. F-8 está resolvido para as listagens de pedidos; F-17 a F-19 registram limitações atuais de severidade MEDIUM, não bloqueadoras para esse gate. As evidências anteriores à correção de F-12 estão marcadas como históricas. Não houve commit nem push.

### Finding HIGH histórico — operações da API sem autenticação/autorização observável

- **Evidência histórica:** no snapshot anterior à implementação de autenticação, as rotas de negócio chamavam controllers diretamente e a criação de pedido usava `usuario_id` do cliente.
- **Reavaliação atual:** a implementação atual tem allowlist explícita para health, cadastro e login, exige Bearer nas demais rotas, restringe operações administrativas e deriva o proprietário do pedido do principal autenticado. Os caminhos administrativos perigosos retornam 410 fixo. A suíte, o boot e os smoke checks atuais confirmam os fluxos cobertos em runtime isolado.
- **Disposição:** mitigação de código e runtime isolado verificadas; o usuário confirmou nesta conversa que a pendência operacional foi verificada e resolvida. O finding do snapshot anterior não descreve a resposta atual do health check. O auditor não acessou nem rotacionou segredo de deployment ou invalidou sessões nesta continuação; a confirmação do usuário não foi validada independentemente. Invalidação de sessões só é aplicável se sessões assinadas por esse segredo eram usadas.

### Verificação autorizada de presença de SQLite local — 2026-12-23

- Busca limitada por nomes terminados em `.db`, `.sqlite` ou `.sqlite3` no nível raiz de `code-smells-project/`: nenhum arquivo correspondente foi encontrado.
- A busca não percorreu `.claude/` nem `__pycache__/`, não resolveu caminhos alternativos definidos por ambiente e não examinou deployments. Nenhum banco foi aberto; portanto, não foram obtidas contagens de contas ou credenciais legadas.
- Esta verificação de presença não comprova inexistência de banco em outros caminhos. Depois desse registro, o usuário confirmou nesta conversa que verificou e resolveu as pendências operacionais de F-5 e F-11; essa confirmação não foi verificada independentemente pelo auditor. O status atual do gate está consolidado na conclusão da reauditoria.

### Reauditoria estática complementar do checkout atual — 2026-12-23

Esta seção atualiza a leitura estática do checkout e substitui disposições anteriores que já não correspondem ao código. O escopo consultado inclui os 11 arquivos de aplicação, migração, configuração, documentação e testes listados no início do relatório. Nesta continuação não foram executados testes, boot, probes HTTP, migrações ou operações de banco; os resultados de runtime registrados em seções anteriores são históricos e não foram repetidos. As referências abaixo descrevem o código atual.

#### Contagem do estado atual

- **Novos findings de código nesta reauditoria:** CRITICAL 0, HIGH 0, MEDIUM 3, LOW 0 (F-17 a F-19).
- **Itens atuais em aberto:** CRITICAL 0, HIGH 0, MEDIUM 3, LOW 0 — **3 no total** (F-17 a F-19). O usuário confirmou nesta conversa que F-5 e F-11 foram verificados e resolvidos operacionalmente; essa confirmação não foi verificada independentemente pelo auditor. F-8 está resolvido quanto à paginação de pedidos; F-12 segue resolvido. F-13 a F-16, registrados em uma reauditoria anterior, são obsoletos no checkout atual e estão encerrados conforme a disposição abaixo.

#### Disposição dos findings suplementares anteriores

- **F-8 — paginação de pedidos:** resolvido no código atual. `controllers.py:59-71, 287-312` valida e expõe `page`/`per_page`, resposta inclui metadados; `models.py:226-290` aplica limite/offset estável e fornece contagens. O finding anterior de que as listagens de pedidos não podiam ser percorridas estava desatualizado. A listagem de produtos, busca de produtos e diretório de usuários continuam sem paginação configurável, agora registrados separadamente em F-17.
- **F-13 — emails duplicados:** encerrado como stale. `database.py:18-26` declara `email TEXT UNIQUE`; `models.py:139-151` converte a violação de unicidade para `DuplicateEmailError`; `controllers.py:217-232` retorna 409. A comparação é sensível a maiúsculas/minúsculas conforme documentado no README.
- **F-14 — nome curto em atualização de produto:** encerrado como stale. `controllers.py:111-125` aplica o mínimo de dois caracteres em `_produto_dados`, chamado tanto por criação quanto atualização; a rota de update verifica o resultado da escrita (`controllers.py:156-165`).
- **F-15 — cálculo monetário inteiramente em ponto flutuante:** encerrado na forma originalmente alegada. O cálculo e armazenamento canônicos usam centavos inteiros (`services.py:55-60`; `models.py:12-13, 197-215, 303-339`). Existe uma conversão para `float` nas fronteiras de resposta (`models.py:21-22`; `services.py:76`), com problema de precisão em valores grandes documentado em F-18; isso não sustenta a alegação anterior de que todo o fluxo de cálculo usa ponto flutuante.
- **F-16 — update/delete pode reportar sucesso após corrida:** encerrado como stale. `models.py:80-94` retorna o resultado de `rowcount`; `controllers.py:156-173` trata escrita sem linha afetada como 404.
- **F-5 e F-11 — findings HIGH históricos:** o usuário confirmou nesta conversa que verificou e resolveu as pendências operacionais. O auditor não acessou banco, credenciais ou deployments e não verificou essa resolução independentemente; ela é registrada conforme informado pelo usuário.

#### Findings do checkout atual

##### [MEDIUM] F-17 — listagens de produtos/usuários e busca não permitem percorrer resultados além de 100

- **Evidência:** `models.py:48-52` e `97-102` aplicam `LIMIT 100` às listagens de produtos e usuários; `models.py:351-375` também aplica limite padrão 100 à busca. Os controllers `controllers.py:134-135, 176-201, 204-205` não recebem nem validam parâmetros de paginação para esses três endpoints. Na busca, `total` é calculado como `len(resultados)` (`controllers.py:198-201`), isto é, só conta o subconjunto já limitado.
- **Cenário/impacto:** quando há mais de 100 produtos, usuários ou correspondências, `GET /produtos`, `GET /produtos/busca` e `GET /usuarios` retornam sempre os primeiros 100 registros por ID, sem cursor/offset/página para solicitar os demais. Registros posteriores ficam inacessíveis por essas rotas; na busca, o campo `total` não sinaliza a existência de resultados omitidos. Não há no código um limite de domínio que garanta que as coleções nunca excederão 100.
- **Por que esta severidade:** a resposta fica incompleta em coleções que podem crescer, afetando a descoberta de produtos e o uso administrativo do diretório; não há evidência de corrupção ou exposição de dados.
- **Recomendação:** expor paginação validada e ordenação estável nas três rotas; para busca, retornar a contagem total das correspondências antes do limite. Manter o default atual de até 100 registros pode preservar custo e compatibilidade.
- **Compatibilidade:** conservar caminhos, métodos, shape existente e limite padrão; acrescentar parâmetros opcionais e metadados de paginação de forma documentada. O campo `total` da busca deve passar a significar o total real filtrado, mudança de semântica que precisa ser registrada e coberta por teste.

##### [MEDIUM] F-18 — serialização monetária em float perde centavos em valores aceitos

- **Evidência:** `controllers.py:23-41` aceita valores até `2**63 - 1` centavos e os converte a inteiro; porém `models.py:21-22` converte centavos a unidades principais com `/ 100`, e `services.py:76` faz a mesma conversão para o total retornado na criação de pedido. Produtos, pedidos e relatório serializam valores por essa conversão (`models.py:25-32, 248-266, 329-339`). As colunas de centavos preservam a aritmética interna (`database.py:7-16, 27-33, 47-54`), portanto o problema é a fronteira de saída, não o cálculo canônico.
- **Cenário/impacto:** um preço JSON de `90071992547409.93` corresponde a `9007199254740993` centavos, valor dentro do limite aceito e representável em SQLite INTEGER. Ao dividir esse inteiro por 100 em `float`, a resolução binária nessa magnitude é maior que um centavo; a resposta não consegue preservar o preço enviado ao centavo (o valor serializado arredonda para um decimal adjacente, por exemplo `90071992547409.94`). A mesma limitação alcança totais e relatórios.
- **Por que esta severidade:** há perda reproduzível de precisão financeira para entradas aceitas, embora apenas em valores excepcionalmente grandes; os dados internos em centavos permanecem exatos.
- **Recomendação:** definir uma representação de API que preserve exatidão, por exemplo campos inteiros em centavos ou valores decimais como strings; se o contrato numérico atual precisar ser mantido, limitar explicitamente o domínio a uma faixa cuja saída em duas casas decimais seja segura e testar os limites. Não alterar silenciosamente o contrato existente.
- **Compatibilidade:** qualquer mudança de `preco`, `total` e agregados precisa ser versionada ou acompanhada de campos compatíveis e documentação para consumidores; os cálculos/persistência em centavos podem permanecer inalterados.

##### [MEDIUM] F-19 — middleware Bearer rejeita preflight CORS antes da resposta OPTIONS automática

- **Evidência:** `app.py:29` habilita `CORS(app)`. O middleware `routes.py:14-18, 28-40` permite somente as tuplas exatas `GET /health`, `POST /usuarios` e `POST /login`; qualquer método/endpoint restante sem Bearer válido retorna 401. Como `OPTIONS` não está na allowlist, uma requisição preflight para uma rota protegida é rejeitada pelo `before_request` antes do tratamento OPTIONS automático do Flask e antes de chamar o controller. O preflight do browser não envia o Bearer que seria usado na requisição real.
- **Cenário/impacto:** um frontend browser em outra origem que tente chamar uma rota protegida com `Authorization` ou JSON realiza primeiro um `OPTIONS`; recebe 401, e o browser não envia a requisição real, ainda que o token dessa requisição fosse válido. Isso impede integração cross-origin de rotas protegidas, apesar do CORS habilitado na factory.
- **Por que esta severidade:** bloqueia funcionalidade de clientes browser cross-origin, mas não afeta chamadas same-origin ou clientes que não dependem de preflight browser.
- **Recomendação:** deixar preflight OPTIONS seguir o tratamento CORS sem autenticação de usuário e manter Bearer obrigatório no método real; configurar explicitamente origens, métodos e headers permitidos conforme os clientes suportados.
- **Compatibilidade:** muda somente a resposta ao preflight OPTIONS; autenticação/autorização e contratos dos métodos de negócio devem permanecer intactos. A conclusão é estática nesta reauditoria; não foi executado um probe cross-origin.

#### Revisão de APIs deprecated

Nos arquivos e versões declaradas (`Flask 3.1.1`, `Flask-CORS 5.0.1`, `Werkzeug 3.1.9`), não foi identificado uso confirmado de API deprecated que justifique finding. As chamadas revisadas usam interfaces Flask, `sqlite3` e Werkzeug de uso atual; nenhuma substituição foi proposta com base apenas em lembrança ou documentação de uma versão diferente. Esta revisão é estática; não houve nova instalação ou execução nesta continuação.

#### Conclusão da reauditoria e gate

A revisão atual encerra F-13 a F-16 como findings obsoletos e F-8 como resolvido em relação à paginação das listagens de pedidos; identifica F-17 a F-19 como três findings MEDIUM no checkout. O usuário confirmou nesta conversa que verificou e resolveu operacionalmente F-5 e F-11; com base nessa confirmação e nos testes, boot e smoke anteriores documentados, a Fase 3 é registrada como **COMPLETE** no gate CRITICAL/HIGH. A confirmação não foi verificada independentemente pelo auditor. Esta continuação atualizou somente este relatório e não alterou arquivos de aplicação, executou testes, inicializou banco ou fez probes.
