# code-smells-project

API de e-commerce em Python/Flask com SQLite, usada como Projeto 1 do desafio `refactor-arch`.

## Requisitos

- Python 3.10 ou superior
- `pip`

## Instalação e execução

Na pasta `code-smells-project/`:

```bash
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
export DATABASE_PATH="$(pwd)/loja.db"  # PowerShell: $env:DATABASE_PATH = "$PWD/loja.db"
export FLASK_SECRET_KEY="<configure-uma-chave-segura>"  # configure um segredo fora do código
python app.py
```

Por padrão, a API atende em `http://127.0.0.1:5000`. A porta pode ser alterada com `PORT`; o modo de depuração é controlado por `FLASK_DEBUG` (`1`/`true` para habilitar). Configure `FLASK_SECRET_KEY` com um valor seguro e externo ao repositório nos ambientes que dependam da chave de sessão.

A aplicação lê `DATABASE_PATH` (padrão: `loja.db` na pasta do projeto). O timeout SQLite padrão é de 5 segundos (`DATABASE_TIMEOUT`) e o modo URI é desabilitado por padrão (`DATABASE_URI`); esses valores podem ser substituídos ao chamar `create_app(config=...)` e não são variáveis de ambiente. A fábrica `create_app()` **não inicializa nem altera o schema automaticamente**. Para uma instalação nova, configure `DATABASE_PATH` e `FLASK_SECRET_KEY` e execute `flask --app app init-db` explicitamente antes de iniciar `python app.py`; o comando cria tabelas ausentes e pode adicionar colunas de compatibilidade ao banco apontado. Confirme cuidadosamente o caminho antes de executá-lo. Esse processo **não insere usuários nem produtos de exemplo**. Não use um banco com dados importantes para testes.

### Bancos existentes: centavos e unicidade de email

O schema novo já grava valores monetários também em colunas inteiras de centavos e impede emails duplicados com comparação sensível a maiúsculas/minúsculas. Bancos SQLite legados **não são migrados automaticamente**. Antes de colocar a versão nova em uso, faça backup, valide a migração em uma cópia e execute-a somente pelo procedimento operacional aprovado, apontando explicitamente para o arquivo existente:

```bash
python money_email_migrations.py --database "$DATABASE_PATH"
```

O comando não escolhe um banco padrão. Ele valida emails duplicados e valores monetários legados; dados ambíguos, inválidos ou com fração de centavo fazem a migração abortar integralmente, sem alteração de schema ou dados. Totais antigos de pedidos com apenas ruído de ponto flutuante podem ser normalizados para a soma exata dos itens, dentro de uma tolerância de precisão de máquina; totais divergentes abortam. Resolva os dados sinalizados e repita a migração somente após revisar a cópia. A execução automatizada desta migração usa SQLite temporário; ela **não foi executada em nenhum banco operacional**.

## Testes

Com as dependências instaladas:

```bash
python -m unittest -v test_app
```

A suíte cria um SQLite temporário isolado por teste e remove-o ao final. O smoke test manual documentado no relatório também usou banco temporário; não depende de `loja.db`.

## API e segurança operacional

A API expõe rotas de produtos, usuários, login/logout, pedidos, relatório de vendas, índice e health check. Todas as rotas exigem `Authorization: Bearer <token>`, exceto `GET /health`, `POST /usuarios` (cadastro) e `POST /login`. Login emite um token opaco com validade de uma hora; somente o SHA-256 do token é persistido. `POST /logout` revoga o token atual. Contas desativadas deixam de autenticar imediatamente, inclusive com tokens emitidos antes da desativação.

Clientes autenticados podem consultar produtos e acessar apenas seu próprio perfil (`GET /usuarios/<id>`) e seus próprios pedidos (`GET /pedidos/usuario/<id>`). O `usuario_id` enviado ao criar pedido é ignorado: a API usa a identidade autenticada. Diretório de usuários, listagem global de pedidos, relatórios, mutações de produtos e atualização de status de pedido são restritos a administradores. Cadastros públicos sempre criam contas ativas com papel `cliente`; campos enviados como `tipo`, `ativo` ou `is_admin` não alteram esses valores. A promoção de contas a administrador e a desativação de contas devem ocorrer por um processo confiável fora do cadastro público.

`/admin/reset-db` e `/admin/query` permanecem registradas para compatibilidade de caminho/método, exigem autenticação e respondem com `410 Gone` fixo sem ler o corpo da requisição nem acessar o banco. Não envie SQL a essas rotas nem use os endpoints de validação contra dados reais.

`GET /health` é público e retorna somente estado mínimo da aplicação/banco, sem segredo, caminho local, estado de debug ou texto de exceção. Em 23/12/2026, o responsável pelo ambiente confirmou que a pendência operacional relacionada à exposição histórica do health check foi verificada e resolvida. Detalhes de segredo e deployment não são registrados aqui; continue fornecendo `FLASK_SECRET_KEY` externamente e seguindo o processo de rotação aplicável ao ambiente.

A refatoração parametrizou as consultas, tornou a criação do pedido transacional e removeu credenciais da serialização pública. Novas senhas são armazenadas com hash de senha do Werkzeug e verificadas com `check_password_hash`. Para migrar credenciais legadas, use a operação explícita e versionada no banco SQLite escolhido: `python password_migrations.py --database "$DATABASE_PATH"`. O comando exige um arquivo existente, usa transação, preserva hashes Werkzeug reconhecidos, aborta sem alterações se encontrar valores ambíguos e pode ser repetido com segurança. Faça backup e siga um procedimento operacional aprovado antes de executar em qualquer banco com dados importantes; a validação automatizada usa somente bancos temporários. **Status operacional:** em 23/12/2026, o responsável pelo ambiente confirmou que a pendência operacional sobre credenciais legadas foi verificada e resolvida. O procedimento e os bancos cobertos não estão detalhados neste README; antes de migrar outro banco, confirme se ele ainda contém credenciais em texto puro e consulte o registro operacional para evitar repetir uma migração já aplicada. Em qualquer banco legado que ainda contenha senhas em texto puro, o login dessas contas é rejeitado até a migração explícita ser executada.

## Limitações conhecidas

- `GET /produtos`, `GET /produtos/busca` e `GET /usuarios` retornam no máximo 100 registros e não aceitam parâmetros de paginação. Na busca, `total` informa quantos resultados foram retornados, não a quantidade total de correspondências além do limite.
- `GET /pedidos` e `GET /pedidos/usuario/<id>` aceitam `page` e `per_page`, retornam metadados de paginação e usam 100 como padrão e máximo por resposta.
- Os valores monetários são calculados e armazenados canonicamente em centavos inteiros, mas algumas respostas os convertem para números JSON em unidades principais. Para valores muito grandes aceitos pela API, essa conversão pode perder precisão de centavos; não presuma representação decimal exata nesses casos.
- Apesar do CORS estar habilitado, o middleware de autenticação também exige Bearer em `OPTIONS` para rotas protegidas. Como browsers não enviam o token de negócio no preflight, chamadas cross-origin a essas rotas podem ser bloqueadas antes da requisição real.

## Estrutura atual

- `app.py`: fábrica Flask, configuração e composição da aplicação/entrypoint.
- `routes.py`: Blueprint e mapeamento HTTP para controllers.
- `controllers.py`: validação de transporte e mapeamento dos resultados para respostas HTTP.
- `services.py`: regras e transação do caso de uso de criação de pedidos.
- `models.py`: consultas SQLite parametrizadas e serialização allowlist.
- `database.py`: conexão por contexto da requisição, teardown e criação explícita do schema.
- `password_migrations.py`: migração explícita, versionada e transacional das credenciais legadas.
- `money_email_migrations.py`: migração explícita de centavos e unicidade de email em bancos SQLite legados.
- `test_app.py`: testes com armazenamento temporário.
