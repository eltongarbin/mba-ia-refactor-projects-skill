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

A aplicação usa `DATABASE_PATH` (padrão: `loja.db` na pasta do projeto), `DATABASE_TIMEOUT` (padrão: `5` segundos) e `DATABASE_URI` (padrão: desativado). A fábrica `create_app()` **não inicializa nem altera o schema automaticamente**. Para uma instalação nova, configure `DATABASE_PATH` e `FLASK_SECRET_KEY` e execute `flask --app app init-db` explicitamente antes de iniciar `python app.py`; o comando cria tabelas ausentes e pode adicionar colunas de compatibilidade ao banco apontado. Confirme cuidadosamente o caminho antes de executá-lo. Esse processo **não insere usuários nem produtos de exemplo**. Não use um banco com dados importantes para testes.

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

A refatoração parametrizou as consultas, tornou a criação do pedido transacional, limitou listagens e removeu credenciais da serialização pública. Novas senhas são armazenadas com hash de senha do Werkzeug e verificadas com `check_password_hash`. Para migrar credenciais legadas, use a operação explícita e versionada no banco SQLite escolhido: `python password_migrations.py --database "$DATABASE_PATH"`. O comando exige um arquivo existente, usa transação, preserva hashes Werkzeug reconhecidos, aborta sem alterações se encontrar valores ambíguos e pode ser repetido com segurança. Faça backup e siga um procedimento operacional aprovado antes de executar em qualquer banco com dados importantes; a validação automatizada usa somente bancos temporários. Essa migração **não foi executada em nenhum banco operacional**. Enquanto ela não for executada em um banco legado, o login de contas ainda armazenadas em texto puro é rejeitado (mudança intencional para nunca comparar a senha fornecida com texto armazenado).

## Estrutura atual

- `app.py`: fábrica Flask, configuração e composição da aplicação/entrypoint.
- `routes.py`: Blueprint e mapeamento HTTP para controllers.
- `controllers.py`: validação de transporte e mapeamento dos resultados para respostas HTTP.
- `services.py`: regras e transação do caso de uso de criação de pedidos.
- `models.py`: consultas SQLite parametrizadas e serialização allowlist.
- `database.py`: conexão por contexto da requisição, teardown e criação explícita do schema.
- `password_migrations.py`: migração explícita, versionada e transacional das credenciais legadas.
- `test_app.py`: testes com armazenamento temporário.
