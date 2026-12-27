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

## Autenticação e autorização

- `GET /health`, `POST /users` (registro) e `POST /login` são os únicos endpoints públicos. A raiz (`GET /`) e as demais rotas exigem autenticação Bearer.
- O registro público sempre cria contas `user`; tentativas de registrar `admin` ou `manager` são rejeitadas. A criação e alteração de papéis deve ocorrer por um fluxo administrativo autenticado.
- O login retorna um token opaco aleatório. O banco guarda somente o SHA-256 do token, a conta associada, datas de criação/expiração e estado de revogação. Configure `AUTH_TOKEN_TTL_SECONDS` para ajustar a validade (padrão: 3600 segundos). Envie o valor bruto em `Authorization: Bearer <token>` e use `POST /logout` para revogar a sessão.
- Cada requisição protegida confere validade, expiração, revogação e estado atual da conta. Alterações administrativas de senha, papel ou estado ativo revogam os tokens existentes. Conta inativa, token ausente, inválido, expirado ou revogado resulta em HTTP 401; HTTP 403 fica reservado a uma conta ativa e autenticada sem o papel/permissão necessária.
- Usuários comuns e `manager` veem e alteram somente suas próprias tarefas; o `user_id` fornecido pelo cliente é ignorado para determinar o proprietário. Administradores podem consultar tarefas globalmente, inclusive pela rota de tarefas aninhada `/users/<id>/tasks`. O relatório pessoal `/reports/user/<id>` só permite acesso ao próprio titular.
- Diretório e gerenciamento de usuários, relatório global e todas as operações de categorias são exclusivos de `admin`. `manager` não equivale a `admin`. O endpoint `GET /users/<id>` permite ao titular consultar seu próprio perfil, além do acesso administrativo.
- Senhas novas precisam ter **no mínimo 12 caracteres**, tanto no cadastro quanto na alteração de senha; senhas com menos caracteres retornam HTTP 400. O login não aplica a validação de senha nova, e hashes MD5 legados são re-hasheados com Werkzeug somente após autenticação bem-sucedida. Contas dormentes que não consigam autenticar devem passar por recuperação/reinscrição com verificação de titularidade por um administrador, sem reativação baseada apenas em uma solicitação pública; tarefas só devem ser reassociadas após essa verificação. A migração de todos os hashes/contas existentes não foi verificada nem deve ser presumida.
- Entradas numéricas/paginação inválidas e JSON ausente ou inválido em `PUT /categories/<id>` retornam HTTP 400. A aplicação continua sendo um projeto de demonstração e requer revisão operacional antes de produção, incluindo provisionamento seguro dos administradores e uma migração de esquema planejada para a nova tabela de tokens.

## Testes

A suíte de regressão configura `TESTING=True` e usa SQLite em memória; não acessa o banco local configurado para a aplicação:

```bash
python -m unittest -v test_app
```

Os testes simulam a integração SMTP. Não use credenciais reais ou envie e-mails para validar a suíte.
