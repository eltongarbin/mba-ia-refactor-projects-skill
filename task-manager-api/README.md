# task-manager-api

API de gerenciamento de tarefas em Python/Flask, usada como terceiro projeto do desafio `refactor-arch`. A aplicação separa composição (`app.py`), rotas HTTP (`routes/`), casos de uso (`controllers.py`), modelos/persistência e serviço de notificação.

## Requisitos

- Python compatível com as versões fixadas em `requirements.txt`.
- Dependências do projeto instaladas no ambiente virtual local.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

## Configuração e execução local

Configure uma chave Flask fora do repositório e, se desejado, escolha uma URI SQLite nova para o desenvolvimento. A aplicação usa `sqlite:///tasks.db` se `DATABASE_URI` não for definida; o comando de inicialização abaixo cria tabelas no banco apontado pela URI configurada.

```bash
export FLASK_SECRET_KEY='<chave-local-forte>'
export DATABASE_URI='sqlite:///tasks-local.db'
python -m flask --app app init-db
python app.py
```

O servidor de desenvolvimento escuta em `127.0.0.1:5000` por padrão, com debug desabilitado. `FLASK_HOST`, `FLASK_PORT` e `FLASK_DEBUG` permitem ajustar esses valores para uso local. A importação da aplicação não cria tabelas; `init-db` é uma inicialização explícita e idempotente para tabelas ausentes. Não é necessário executar `seed.py`: sem dados, as coleções retornam vazias até que sejam criados registros pelas rotas.

Para habilitar notificações SMTP, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` e, opcionalmente, `SMTP_TIMEOUT` no ambiente. Sem host, usuário ou senha, o serviço não tenta conectar e retorna falha de envio. Não armazene credenciais no código nem as compartilhe em logs.

## Paginação

Coleções pagináveis aceitam `limit` e `offset`; o padrão é `limit=50` e `offset=0`, com teto padrão de `100` itens por página. O teto pode ser configurado por `MAX_PAGE_SIZE` e o padrão por `DEFAULT_PAGE_SIZE`. Valores fora do intervalo, `limit` não positivo ou `offset` negativo retornam HTTP 400. Respostas de coleção top-level preservam o array JSON e incluem `X-Total-Count`. Arrays de tarefas aninhados em detalhes de usuário e relatórios mantêm seus nomes e incluem metadados de total/truncamento.

Exemplo: `GET /tasks?limit=25&offset=25`.

## Contrato e limitações de segurança

- Rotas, caminhos e métodos HTTP existentes são mantidos. Respostas públicas de usuário não incluem senha/hash; o login não emite token demonstrativo.
- Criação pública de usuário não permite atribuir papéis privilegiados. Atualizações públicas de `role`, `active` ou senha retornam HTTP 403, pois o projeto não implementa autenticação/autorização que permita proteger essas operações.
- A ausência de middleware de autenticação/autorização para as demais rotas permanece um risco. Esta aplicação é um projeto de demonstração/desafio e não deve ser considerada pronta para produção.
- Entradas numéricas/paginação inválidas e JSON ausente ou inválido em `PUT /categories/<id>` retornam HTTP 400.

## Testes

A suíte de regressão configura `TESTING=True` e usa SQLite em memória; não acessa o banco local configurado para a aplicação:

```bash
python -m unittest -v test_app
```

Os testes simulam a integração SMTP. Não use credenciais reais ou envie e-mails para validar a suíte.
