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

A aplicação usa `DATABASE_PATH` (padrão: `loja.db` na pasta do projeto), `DATABASE_TIMEOUT` (padrão: `5` segundos) e `DATABASE_URI` (padrão: desativado). A fábrica `create_app()` cria o schema ao iniciar por padrão (`INITIALIZE_DATABASE=True`). Esse processo **não insere usuários nem produtos de exemplo**. Para apontar a aplicação a outro banco, defina `DATABASE_PATH` antes de iniciar. Não use um banco com dados importantes para testes.

## Testes

Com as dependências instaladas:

```bash
python -m unittest -v test_app
```

A suíte cria um SQLite temporário isolado por teste e remove-o ao final. O smoke test manual documentado no relatório também usou banco temporário; não depende de `loja.db`.

## API e segurança operacional

A API expõe rotas de produtos, usuários, login, pedidos, relatório de vendas, índice e health check. `/admin/reset-db` e `/admin/query` permanecem registradas para compatibilidade de caminho/método, mas respondem com `410 Gone` fixo e não acessam o banco. Não envie SQL a essas rotas nem use os endpoints de validação contra dados reais.

A refatoração parametrizou as consultas, tornou a criação do pedido transacional, limitou listagens e removeu credenciais da serialização pública. Ela **não** implementa autorização/autenticação para os demais endpoints, nem migração para hash de senha: as senhas continuam armazenadas em texto puro. Não exponha a API a tráfego não confiável sem tratar esses riscos.

## Estrutura atual

- `app.py`: fábrica Flask, configuração e composição da aplicação/entrypoint.
- `routes.py`: Blueprint e mapeamento HTTP para controllers.
- `controllers.py`: validação de transporte e mapeamento dos resultados para respostas HTTP.
- `services.py`: regras e transação do caso de uso de criação de pedidos.
- `models.py`: consultas SQLite parametrizadas e serialização allowlist.
- `database.py`: conexão por contexto da requisição, teardown e criação explícita do schema.
- `test_app.py`: testes com armazenamento temporário.
