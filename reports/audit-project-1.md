# Auditoria Arquitetural — code-smells-project

- **Status atual:** Fase 3 **INCOMPLETE**. A revisão estática confirma autenticação/autorização, hash para novas senhas e migração explícita no código. Nenhum banco operacional foi inspecionado ou migrado; nenhuma suíte, boot ou smoke foi executado após as mudanças atuais.
- **Baseline da Fase 2:** auditoria estática da revisão original, sem modificações de aplicação durante aquela fase; concluída. As contagens e findings da seção histórica abaixo descrevem somente o código anterior, não o estado atual.
- **Revisão/branch:** `main`, HEAD `3800f2c`; o checkout contém alterações staged no projeto e neste relatório. A análise atual considera o conteúdo dessas alterações no checkout, não apenas o commit HEAD.
- **Escopo atual:** `app.py`, `routes.py`, `controllers.py`, `services.py`, `models.py`, `database.py`, `password_migrations.py`, `requirements.txt`, `README.md` e `test_app.py`.
- **Stack declarada:** Python 3.10 ou superior (README), Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9; persistência SQLite via biblioteca padrão `sqlite3`. O runtime instalado não foi verificado nesta revisão. Não há ORM declarado no manifesto examinado.
- **Domínio:** API de e-commerce para produtos, usuários, autenticação, pedidos e relatório de vendas.
- **Arquivos examinados:** 10 arquivos do escopo atual.
- **Testes/boot atuais:** não executados nesta revisão. `test_app.py` contém 23 métodos de teste e configura bancos SQLite temporários; a presença dos testes não constitui resultado runtime. Evidências runtime históricas anteriores à autenticação atual estão separadas no fim do relatório.

## Arquitetura e fluxo atuais (revisão estática)

- `app.py` é a factory/composition root Flask, configura CORS e registra o Blueprint. `INITIALIZE_DATABASE` é `False` por padrão; o schema não é criado ao abrir conexão nem no startup padrão. A inicialização é explícita via `flask --app app init-db` (ou configuração explícita da factory).
- `routes.py` declara as rotas e o middleware `before_request`: somente `GET /health`, `POST /usuarios` e `POST /login` são públicos; as demais rotas requerem Bearer token ativo. `admin_required` protege as operações administrativas, e os controllers verificam propriedade nos recursos de usuário/pedido aplicáveis.
- `controllers.py` valida dados de transporte e mapeia os resultados para respostas HTTP. `services.py` concentra a regra/transação de criação de pedidos. `models.py` contém persistência SQLite e serialização allowlist; parte de relatórios e validações permanece fora do serviço, portanto a separação MVC é incremental.
- `database.py` associa a conexão SQLite ao contexto Flask (`g`) e a fecha no teardown. As queries examinadas em `models.py` usam placeholders e parâmetros. A factory não insere dados de exemplo.
- Fluxo representativo: `POST /pedidos` → middleware valida token e estabelece `g.current_user` → controller deriva a identidade do usuário autenticado e valida o payload → serviço agrupa linhas repetidas, valida quantidades/estoque e executa as escritas numa transação `BEGIN IMMEDIATE` → modelos persistem pedido/itens/estoque. Essa descrição é estática; não foi exercitada em runtime nesta revisão.
- `/admin/reset-db` e `/admin/query` passam primeiro pela exigência de Bearer token e depois retornam 410 fixo. O handler de desativação não lê o corpo nem acessa o banco. Não foram chamadas durante esta revisão.
- O inventário atual abaixo deriva do código-fonte e não prova o comportamento em runtime. Os achados e a tabela de inventário do baseline original são históricos; não descrevem as rotas atuais.

## Inventário atual de rotas (derivado estaticamente)

O middleware global exige Bearer token ativo em todas as rotas, exceto `GET /health`, `POST /usuarios` e `POST /login`. Respostas e permissões abaixo são expectativas derivadas da implementação, não resultados runtime desta revisão.

| Método | Caminho | Handler | Acesso/efeito observado no código |
|---|---|---|---|
| GET | `/` | `controllers.index` | Bearer requerido; leitura do índice da API. |
| GET | `/produtos` | `controllers.listar_produtos` | Bearer requerido; leitura limitada a 100 por padrão. |
| GET | `/produtos/busca` | `controllers.buscar_produtos` | Bearer requerido; busca com filtros e limite padrão 100. |
| GET | `/produtos/<int:id>` | `controllers.buscar_produto` | Bearer requerido; leitura de produto. |
| POST | `/produtos` | `controllers.criar_produto` | Bearer + admin; cria produto. |
| PUT | `/produtos/<int:id>` | `controllers.atualizar_produto` | Bearer + admin; atualiza produto. |
| DELETE | `/produtos/<int:id>` | `controllers.deletar_produto` | Bearer + admin; exclui produto. |
| GET | `/usuarios` | `controllers.listar_usuarios` | Bearer + admin; retorna serialização pública sem senha/hash. |
| GET | `/usuarios/<int:id>` | `controllers.buscar_usuario` | Bearer; somente o próprio usuário ou admin. |
| POST | `/usuarios` | `controllers.criar_usuario` | Público; cria conta ativa com papel `cliente` e senha com hash. |
| POST | `/login` | `controllers.login` | Público; valida credenciais com `check_password_hash` e emite token. |
| POST | `/logout` | `controllers.logout` | Bearer requerido; revoga o token atual. |
| POST | `/pedidos` | `controllers.criar_pedido` | Bearer requerido; usa a identidade autenticada, não o `usuario_id` do corpo. |
| GET | `/pedidos` | `controllers.listar_todos_pedidos` | Bearer + admin; listagem limitada por padrão a 100 pedidos. |
| GET | `/pedidos/usuario/<int:usuario_id>` | `controllers.listar_pedidos_usuario` | Bearer; somente os próprios pedidos ou admin; limitado por padrão a 100 pedidos. |
| PUT | `/pedidos/<int:pedido_id>/status` | `controllers.atualizar_status_pedido` | Bearer + admin; altera status. |
| GET | `/relatorios/vendas` | `controllers.relatorio_vendas` | Bearer + admin; retorna agregados de vendas. |
| GET | `/health` | `controllers.health_check` | Público; retorna estado mínimo; no erro, resposta genérica 503. |
| POST | `/admin/reset-db` | `routes.reset_database` | Bearer requerido; retorna 410 fixo sem ler corpo nem acessar banco. |
| POST | `/admin/query` | `routes.executar_query` | Bearer requerido; retorna 410 fixo sem ler corpo nem acessar banco. |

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

## Plano de validação atual (pendente de aprovação específica da Fase 3)

1. Criar ambiente Python e banco SQLite temporários fora do repositório; não tocar em `loja.db`, outros bancos persistentes ou dados reais. Não aplicar migração a banco operacional.
2. Instalar somente as dependências já fixadas em `requirements.txt` no ambiente isolado e executar `python -m unittest -v test_app`.
3. Fazer boot em loopback com configuração temporária e executar smoke requests somente contra a instância isolada. Cobrir health/login e leitura autenticada; qualquer criação de conta/pedido ocorrerá apenas no banco descartável.
4. Para `/admin/reset-db` e `/admin/query`, testar somente respostas de rejeição/410 sem enviar SQL executável nem solicitar reset. Não chamar endpoints externos ou serviços de pagamento.
5. Registrar comandos e respostas observadas; interromper e reportar qualquer falha sem prosseguir para ações destrutivas. Essa etapa ainda não foi autorizada/executada nesta revisão.

## Fase 3 — refatoração e validação observadas

A seção acima preserva a auditoria e a contagem da Fase 2 como baseline do código original. A aplicação foi refatorada posteriormente em `app.py`, `routes.py`, `controllers.py`, `services.py`, `models.py` e `database.py`; o README do projeto descreve configuração, execução, testes e limitações atuais.

### Disposição dos findings

As disposições abaixo refletem a inspeção estática do checkout atual. Referências a testes nesta tabela descrevem casos presentes em `test_app.py`, mas a suíte atual não foi executada nesta revisão. Resultados runtime antigos são discriminados separadamente na seção de evidências históricas.

| Finding | Disposição pós-refatoração | Evidência/verificação |
|---|---|---|
| F-1 — SQL arbitrário em `/admin/query` | Mitigado no código: após autenticação, a rota retorna 410 fixo, sem ler o corpo ou acessar persistência. | `test_app.py` contém caso que espera 410 e configura falhas via patch em `controllers.get_db` e `flask.Request.get_json`; a suíte não foi executada nesta revisão. O histórico de smoke antigo está abaixo e antecede a autenticação atual. |
| F-2 — reset público em `/admin/reset-db` | Mitigado no código: após autenticação, a rota retorna 410 fixo, sem reset, leitura do corpo ou acesso ao banco. | Mesma instrumentação de teste descrita em F-1; teste atual não executado nesta revisão. O smoke antigo está abaixo e não valida a revisão atual. |
| F-3 — SQL injection | Mitigado no código nas consultas examinadas: valores variáveis são passados por placeholders e parâmetros separados. | `test_app.py` contém casos de busca e login com entradas SQL-looking; não executados nesta revisão. |
| F-4 — exposição de senha | Mitigado no código por serialização allowlist; os seletores públicos não incluem senha/hash. | `test_app.py` contém caso para listagem, detalhe e login; não executado nesta revisão. |
| F-5 — senha em texto puro | **Correção de código implementada; estado operacional desconhecido e pendente.** Novas contas armazenam hash Werkzeug e o login usa `check_password_hash`, rejeitando valores ainda em plaintext. Existe migração explícita, versionada, transacional e idempotente para banco legado, mas não foi executada nem verificada em banco operacional. Não há evidência se os dados existentes contêm contas legadas. | `test_app.py` contém casos de hash/login, migração, idempotência, rejeição pré-migração, valor ambíguo e rollback; não foram executados nesta revisão. O registro histórico de 15 testes e migração sintética está abaixo e pertence à revisão anterior à autenticação atual. README documenta a limitação; nenhum banco operacional foi lido ou alterado. |
| F-6 — quantidade inválida | Mitigado no código do serviço: valida tipos e quantidades positivas antes das escritas; estoque também é atualizado condicionalmente. | `test_app.py` contém casos de quantidade negativa e linhas duplicadas; não executados nesta revisão. |
| F-7 — falta de rollback | Mitigado no código para criação de pedido: fluxo transacional com rollback em falha. | `test_app.py` contém caso de falha simulada e verifica pedido/itens/estoque; não executado nesta revisão. |
| F-8 — listagem ilimitada/N+1 de pedidos | Parcialmente mitigado: há teto padrão de 100 pedidos e consulta agrupada com `JOIN`, com o limite aplicado antes do join. **Permanece sem paginação configurável.** | `test_app.py` contém caso que prepara pedido com 101 itens; não executado nesta revisão. |
| F-9 — condição redundante | Corrigido. | Inspeção do controller atualizado. |
| F-10 — import não utilizado | Corrigido. | Inspeção do módulo `models.py` atualizado. |
| F-11 — health check expõe detalhes | Mitigado no código: `/health` retorna status mínimo, estado de conexão e versão; erro de banco não revela configuração. | `test_app.py` contém asserção do JSON exato e ausência de chave/caminho/contagens; não executada nesta revisão. O boot/smoke histórico está abaixo e antecede a autenticação atual. |

### Arquitetura e limites residuais

- `app.py` é a composition root/factory Flask e entrypoint; `routes.py` declara o Blueprint; `controllers.py` valida transporte e mapeia respostas; `services.py` coordena o caso de uso de pedido e a transação; `models.py` contém persistência SQLite; `database.py` gerencia conexão por contexto e criação explícita do schema.
- A extração é incremental, não uma separação perfeita: validações de produto e partes do relatório/cálculos permanecem em controller/model. A revisão estática atual encontrou autenticação Bearer fora da allowlist pública e autorização administrativa/proprietária nos fluxos aplicáveis; isso ainda não foi confirmado em runtime na revisão atual. Novas contas usam hash e o login não compara senha enviada com plaintext. Contas legadas só deixam de permanecer em texto puro após a migração explícita no banco correspondente; nenhum banco operacional foi inspecionado ou migrado, portanto o estado dos dados é desconhecido.
- O schema **não** é inicializado por padrão: `INITIALIZE_DATABASE=False`; `init-db` é explícito. Os testes configuram inicialização em arquivos temporários isolados.
- **Divergência de documentação a corrigir:** o README descreve `DATABASE_TIMEOUT` e `DATABASE_URI` como configurações de ambiente, mas `app.py` define valores padrão diretamente e não lê essas variáveis de ambiente. `DATABASE_PATH`, `FLASK_SECRET_KEY`, `FLASK_DEBUG` e `PORT` são lidas do ambiente. Nenhum valor secreto foi lido.

### Evidência runtime anterior às mudanças de autenticação/autorização

- **Dependências, suíte e migração sintética (registro de 2026-12-22):** um virtualenv temporário fora do repositório recebeu os pins Flask 3.1.1, Flask-CORS 5.0.1 e Werkzeug 3.1.9; o registro reporta 15 testes aprovados (`Ran 15 tests`, `OK`) e migração CLI exercitada em arquivo SQLite temporário (`migrated=1`, depois `migrated=0`). A hash resultante foi verificada com `check_password_hash`. Esses resultados são anteriores às mudanças de autenticação/autorização e não validam o código atual; a migração continua comprovada somente com dados sintéticos.
- **Boot e smoke HTTP anteriores às mudanças de autenticação/autorização:** o registro anterior observou GET `/`, `/health`, `/produtos`, `/produtos/busca?q=teclado`, `/usuarios`, `/pedidos` e `/relatorios/vendas` com 200, POST `/login` para usuário inexistente com 401 e POST `/admin/reset-db` e `/admin/query` com 410. O smoke foi executado em SQLite temporário/loopback, sem writes destrutivos. Como antecede a autenticação atual, não é evidência do comportamento protegido atual.
- **Execução ainda mais antiga:** 10 testes e smoke de 19 combinações em dados descartáveis; registro histórico substituído pela execução de 15 testes antes das mudanças de autenticação. Nenhuma dependência foi adicionada ao repositório.

### Conclusão da Fase 3

O registro de runtime acima comprova testes, boot, smoke e migração sintética em armazenamento temporário apenas para a revisão anterior às mudanças atuais de autenticação/autorização. A suíte atual tem 23 métodos de teste identificados estaticamente, mas nenhum foi executado nesta revisão; também não houve boot ou smoke atual. Portanto, a validação runtime atual permanece pendente e requer aprovação explícita específica para este projeto antes de começar. A correção de código para F-5 está implementada; contudo, F-5 permanece **operacionalmente pendente** porque nenhum banco operacional foi inspecionado ou migrado e a existência de credenciais legadas nesses dados é desconhecida. F-8 permanece parcial (limite fixo, sem paginação configurável), e o README tem a divergência de configuração documentada acima. A Fase 3 deste projeto permanece **INCOMPLETE**. Nenhum banco real foi lido ou alterado; não houve commit nem push.

### Finding HIGH histórico — operações da API sem autenticação/autorização observável

- **Evidência histórica:** no snapshot anterior à implementação de autenticação, as rotas de negócio chamavam controllers diretamente e a criação de pedido usava `usuario_id` do cliente.
- **Reavaliação estática atual:** a implementação atual tem allowlist explícita para health, cadastro e login, exige Bearer nas demais rotas, restringe operações administrativas e deriva o proprietário do pedido do principal autenticado. Os caminhos administrativos perigosos retornam 410 fixo. A revisão é estática e não comprova comportamento em runtime após as mudanças.
- **Disposição:** **MITIGADO NO CÓDIGO-FONTE; validação runtime pendente**. O finding do snapshot anterior não descreve o código-fonte atual; a Fase 3 permanece INCOMPLETE até a execução de testes, boot isolado e smoke com o contrato de autenticação atual.
