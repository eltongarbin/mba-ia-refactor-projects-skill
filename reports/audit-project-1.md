# Auditoria Arquitetural — code-smells-project

- **Status:** Fase 2 concluída; Fase 3 posteriormente implementada e validada (evidências separadas ao final deste relatório).
- **Baseline da Fase 2:** auditoria estática da revisão original, sem modificações de aplicação durante aquela fase; contagens e findings abaixo permanecem históricos.
- **Revisão/branch:** `work/refactor-arch-challenge` (revisão atual do checkout; sem SHA registrado neste relatório).
- **Escopo:** `app.py`, `controllers.py`, `models.py`, `database.py`, `requirements.txt` e `README.md` do projeto.
- **Stack:** Python (versão do runtime não declarada), Flask 3.1.1, Flask-CORS 5.0.1; persistência SQLite via biblioteca padrão `sqlite3`. Não há ORM declarado no manifesto examinado.
- **Domínio:** API de e-commerce para produtos, usuários, autenticação, pedidos e relatório de vendas.
- **Arquivos examinados:** 6 arquivos listados no escopo.
- **Testes/boot na Fase 2:** a busca por nomes tracked contendo `test`/`tests` não retornou correspondências; isso não provava que não existiam testes fora desse padrão. Nenhum comando de teste ou boot foi executado naquela fase. O README original descrevia execução Flask, e o entrypoint original chamava `get_db()` antes de iniciar o servidor. A Fase 3 acrescentou testes; resultados runtime estão documentados separadamente abaixo.

## Arquitetura atual e fluxo de requisição

- `app.py` cria a aplicação Flask, configura CORS, registra as rotas e também implementa diretamente as rotas de índice e administração. Também fixa configurações de execução no módulo.
- `controllers.py` atua como handler HTTP, mas agrega leitura/validação de payload, decisões de negócio, chamadas a modelos, serialização, `print` de eventos e captura ampla de exceções.
- `models.py` concentra queries SQLite e serialização de linhas, mas também contém orquestração do caso de uso de pedido e cálculos de relatório. SQL é montado por concatenação em várias funções.
- `database.py` guarda uma conexão global mutável, abre o arquivo relativo `loja.db`, cria tabelas e insere dados iniciais quando a conexão é aberta pela primeira vez.
- Fluxo representativo: `POST /pedidos` → `controllers.criar_pedido()` lê e verifica parte do payload → `models.criar_pedido()` consulta produtos, calcula total, grava pedido/itens e atualiza estoque → `get_db()` retorna a conexão global → controller serializa a resposta. A fronteira HTTP, a regra de domínio e a coordenação transacional não estão isoladas.
- `POST /admin/query` é ainda mais direto: a própria função de rota em `app.py` lê o SQL do corpo e executa-o na conexão.
- O inventário abaixo é derivado da inscrição de rotas e handlers. Não constitui evidência de boot ou teste em runtime. Não foi encontrado middleware/decorator de autenticação/autorização nas rotas/handlers examinados; trate essa constatação como limitada ao código inspecionado.

## Inventário de rotas (contrato observado no código-fonte)

| Método | Caminho | Handler | Resposta/status evidenciados no código | Mutação/perigo/autorização |
|---|---|---|---|---|
| GET | `/` | `app.index` | 200, objeto com mensagem, versão e mapa de endpoints | Leitura; sem autorização observada |
| GET | `/produtos` | `controllers.listar_produtos` | 200 `{dados, sucesso}`; exceção → 500 com texto da exceção | Leitura sem limite/paginação; sem autorização observada |
| GET | `/produtos/busca` | `controllers.buscar_produtos` | 200 `{dados, total, sucesso}`; erro de conversão/query → 500 | Leitura; filtros vêm da query string; sem autorização observada |
| GET | `/produtos/<int:id>` | `controllers.buscar_produto` | 200 `{dados, sucesso}` ou 404; exceção → 500 | Leitura; sem autorização observada |
| POST | `/produtos` | `controllers.criar_produto` | 201 `{dados: {id}, sucesso, mensagem}`; validação → 400; exceção → 500 | Cria produto; sem autorização observada |
| PUT | `/produtos/<int:id>` | `controllers.atualizar_produto` | 200 ou 404/400; exceção → 500 | Atualiza produto; sem autorização observada |
| DELETE | `/produtos/<int:id>` | `controllers.deletar_produto` | 200 ou 404; exceção → 500 | Exclui produto; sem autorização observada |
| GET | `/usuarios` | `controllers.listar_usuarios` | 200 `{dados, sucesso}`; exceção → 500 | Retorna registros de usuário; inclui campo sensível, ver F-4; sem autorização observada |
| GET | `/usuarios/<int:id>` | `controllers.buscar_usuario` | 200 `{dados, sucesso}` ou 404; exceção → 500 | Retorna registro de usuário; inclui campo sensível, ver F-4; sem autorização observada |
| POST | `/usuarios` | `controllers.criar_usuario` | 201 `{dados: {id}, sucesso}`; validação → 400; exceção → 500 | Cria usuário; credencial é persistida em texto puro, ver F-5; sem autorização observada |
| POST | `/login` | `controllers.login` | 200 `{dados, sucesso, mensagem}` ou 401; campos ausentes → 400; exceção → 500 | Autentica por comparação direta no banco; SQL interpolado, ver F-3; armazenamento em texto puro, ver F-5; sem limitação observada |
| POST | `/pedidos` | `controllers.criar_pedido` | 201 `{dados, sucesso, mensagem}`; erros de regra → 400; exceção → 500 | Cria pedido/itens e altera estoque; aceita IDs fornecidos pelo cliente; sem autorização observada |
| GET | `/pedidos` | `controllers.listar_todos_pedidos` | 200 `{dados, sucesso}`; exceção → 500 | Retorna todos os pedidos sem paginação; consulta N+1, ver F-8; sem autorização observada |
| GET | `/pedidos/usuario/<int:usuario_id>` | `controllers.listar_pedidos_usuario` | 200 `{dados, sucesso}`; exceção → 500 | Retorna pedidos para ID informado, sem paginação; consulta N+1, ver F-8; sem verificação de propriedade observada |
| PUT | `/pedidos/<int:pedido_id>/status` | `controllers.atualizar_status_pedido` | 200; status fora da lista → 400; exceção → 500 | Altera status; não verifica autorização/estado anterior no código examinado |
| GET | `/relatorios/vendas` | `controllers.relatorio_vendas` | 200 `{dados, sucesso}`; exceção → 500 | Agregados de vendas; sem autorização observada |
| GET | `/health` | `controllers.health_check` | 200 com status, contagens e metadados; exceção → 500 com detalhes | Expõe detalhes internos e configuração sensível, ver F-11; sem autorização observada |
| POST | `/admin/reset-db` | `app.reset_database` | 200 `{mensagem, sucesso}` | Exclui todos os itens, pedidos, produtos e usuários; sem autorização observada; não executar |
| POST | `/admin/query` | `app.executar_query` | Sem SQL → 400; SELECT → 200 `{dados, sucesso}`; demais comandos → commit e 200; exceção → 500 com texto | Executa SQL recebido do cliente, incluindo escrita; sem autorização observada; não executar |

## Achados (maior severidade primeiro)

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

## Contagem de severidade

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

## Plano de validação (não executado na Fase 2)

1. Configurar conexão isolada em banco temporário ou em memória antes da primeira chamada a `get_db()`; não tocar em `loja.db` nem em dados reais.
2. Executar testes unitários para parâmetros SQL, serialização pública de usuário, hash/verificação de senha, quantidades inválidas e rollback do pedido usando banco descartável.
3. Fazer boot de teste e smoke tests não destrutivos para rotas de leitura/criação em dados temporários, conferindo métodos, status e shape das respostas contra o inventário.
4. Verificar por teste/inspeção que rotas administrativas perigosas não oferecem execução SQL arbitrária nem reset público. Não chamar `/admin/query` com SQL e não chamar `/admin/reset-db`.
5. Executar os checks automatizados encontrados ou documentar que não há suite identificada; registrar resultados reais, sem alegar boot ou cobertura não realizados.

## Fase 3 — refatoração e validação observadas

A seção acima preserva a auditoria e a contagem da Fase 2 como baseline do código original. A aplicação foi refatorada posteriormente em `app.py`, `routes.py`, `controllers.py`, `services.py`, `models.py` e `database.py`; o README do projeto descreve configuração, execução, testes e limitações atuais.

### Disposição dos findings

| Finding | Disposição pós-refatoração | Evidência/verificação |
|---|---|---|
| F-1 — SQL arbitrário em `/admin/query` | Mitigado: a rota preserva caminho/método e retorna 410 fixo, sem ler o corpo ou acessar persistência. | Teste verifica resposta 410 e substitui `database.get_db` por falha para provar ausência de acesso. Smoke check com corpo não executável também recebeu 410. |
| F-2 — reset público em `/admin/reset-db` | Mitigado: rejeição fixa 410, sem operação de reset nem acesso ao banco. | Mesmo teste de isolamento de persistência e smoke check não destrutivo. |
| F-3 — SQL injection | Mitigado nas consultas abrangidas: consultas usam placeholders e parâmetros separados. | Testes de busca com entrada SQL-looking retornam zero resultados; login com credencial SQL-looking retorna 401. |
| F-4 — exposição de senha | Mitigado na serialização/respostas públicas por allowlist de campos. | Teste cobre listagem, detalhe e login e confirma que a resposta não contém campo/valor de senha. |
| F-5 — senha em texto puro | **Pendente.** Armazenamento e comparação permanecem em texto puro; não foi feita migração de credenciais. | Limitação confirmada na implementação e documentada no README do projeto. |
| F-6 — quantidade inválida | Mitigado no serviço: valida tipos e quantidades positivas antes das escritas; estoque também é atualizado condicionalmente. | Teste de quantidade negativa recebe 400 e confirma ausência de pedido/itens. Teste de linhas duplicadas confirma que não há retirada acima do estoque. |
| F-7 — falta de rollback | Mitigado para criação de pedido: fluxo transacional com rollback em falha. | Falha simulada na atualização de estoque retorna 500 genérico; pedido, itens e alteração de estoque não persistem. |
| F-8 — listagem ilimitada/N+1 de pedidos | Parcialmente mitigado: há teto padrão de 100 pedidos, consulta agrupada com `JOIN` e limite aplicado antes do join. Não há paginação configurável. | Teste confirma que um pedido com 101 linhas de item não é truncado pelo limite de pedidos. |
| F-9 — condição redundante | Corrigido. | Inspeção do controller atualizado. |
| F-10 — import não utilizado | Corrigido. | Inspeção do módulo `models.py` atualizado. |
| F-11 — health check expõe detalhes | Mitigado: `/health` retorna apenas status, estado de conexão e versão; erro de banco não revela configuração. | Teste compara o JSON exato e confirma ausência de chave, caminho e contagens. Boot/smoke recebeu 200 com `database: connected`. |

### Arquitetura e limites residuais

- `app.py` é a composition root/factory Flask e entrypoint; `routes.py` declara o Blueprint; `controllers.py` valida transporte e mapeia respostas; `services.py` coordena o caso de uso de pedido e a transação; `models.py` contém persistência SQLite; `database.py` gerencia conexão por contexto e criação do schema.
- A extração é incremental, não uma separação perfeita: validações de produto e partes do relatório/cálculos permanecem em controller/model. A aplicação não implementa autorização/autenticação para os demais endpoints. Senhas continuam em texto puro. Essas limitações não são consideradas resolvidas pela refatoração.
- O schema é criado no startup por padrão, sem seed automático. Os testes usam armazenamento temporário isolado.

### Evidência runtime

- **Suíte:** `python -m unittest -v test_app` — 10 testes passaram (`Ran 10 tests in 0.100s`, `OK`). Os testes usam SQLite temporário por teste.
- **Boot:** entrypoint Flask iniciado com configuração e banco temporários; `/health` retornou 200 (`{"database":"connected","status":"ok","versao":"1.0.0"}`) e `/` retornou 200.
- **Smoke:** 19 combinações de endpoint/método verificadas com SQLite temporário; todas responderam conforme esperado: GET `/`, `/health`, `/produtos`, `/produtos/busca`, `/produtos/1`, `/usuarios`, `/usuarios/1`, `/pedidos`, `/pedidos/usuario/1`, `/relatorios/vendas` (200); POST `/produtos`, `/usuarios`, `/pedidos`, `/login` (201, 201, 201, 200); PUT `/produtos/1` e `/pedidos/1/status` (200); DELETE `/produtos/1` (200); POST `/admin/reset-db` e `/admin/query` (410). Os recursos criados foram efêmeros; nenhuma rota perigosa executou ação destrutiva ou SQL.
- **Inicialização do ambiente de teste:** as dependências Flask declaradas foram instaladas somente em virtualenv temporário fora do repositório, pois não estavam disponíveis no Python global. Nenhuma dependência foi adicionada ao repositório.

### Conclusão da Fase 3

A aplicação inicia e as rotas verificadas respondem em configuração isolada. Os resultados demonstram validação runtime para este projeto, não para os Projetos 2 e 3. F-5 permanece pendente e F-8 é parcial; ausência de autorização nos demais endpoints também permanece como risco. Não houve commit nem push nesta execução.
