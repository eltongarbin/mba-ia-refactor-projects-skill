# Playbook de refatoração

Exemplos são recortes didáticos. Adaptar imports, erros, lifecycle e contratos ao
projeto. Ler todas as referências antes de aplicar; executar só após aprovação.

## T01 — Parametrizar SQL (AP01)

Antes (Python):
```python
cursor.execute("SELECT * FROM users WHERE email = '" + email + "'")
```
Depois:
```python
cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
```
Node/sqlite3: `await repo.get('SELECT * FROM users WHERE email = ?', [email])`.
Allowlist para nomes de tabela/coluna; placeholders não parametrizam identifiers.
Testar apóstrofos e tentativa de injection, inclusive filtros e login.

## T02 — Extrair segredos/configuração (AP02)

Antes:
```javascript
const config = { paymentGatewayKey: 'literal-secret', port: 3000 };
console.log(config.paymentGatewayKey);
```
Depois:
```javascript
const config = { paymentGatewayKey: process.env.PAYMENT_GATEWAY_KEY,
  port: Number(process.env.PORT || 3000) };
if (!config.paymentGatewayKey) throw new Error('PAYMENT_GATEWAY_KEY obrigatória');
```
Não logar a chave. Se simulador não precisa de chave, remover esse requisito.
Python: `os.environ['SECRET_KEY']`, sem fallback público. Validar porta e ambiente.

## T03 — Extrair caso de uso e MVC (AP03/AP08)

Antes:
```javascript
app.post('/checkout', (req, res) => {
  db.run('INSERT INTO enrollments ...');
  res.json({ status: 'ok' });
});
```
Depois (compor dependencies na factory):
```javascript
function controller(checkout) {
  return async (req, res, next) => {
    try { res.json(await checkout.execute(req.body)); }
    catch (error) { next(error); }
  };
}
router.post('/checkout', controller(checkoutService));
```
Serviço recebe repositório/gateway; repositório encapsula SQL. No Flask usar
blueprint → controller → serviço, com DTO sem campos de senha.

## T04 — Hash seguro e DTO público (AP04)

Antes:
```python
self.password = hashlib.md5(password.encode()).hexdigest()
return {'id': self.id, 'password': self.password}
```
Depois (Werkzeug):
```python
from werkzeug.security import generate_password_hash, check_password_hash
self.password = generate_password_hash(password)
# login: check_password_hash(self.password, supplied_password)
return {'id': self.id, 'name': self.name, 'email': self.email}
```
Node: scrypt assíncrono com salt aleatório e timingSafeEqual na verificação,
ou biblioteca adequada. Testar salts distintos, senha errada e campos omitidos.
Hash legado: reset explícito ou verificação transitória + rehash no login;
nunca comparar MD5 com scrypt diretamente nem imprimir credenciais antigas.

### Padrão 6 — política de senha

Quando o projeto adota o Padrão 6, senhas novas e senhas alteradas devem ter
no mínimo 12 caracteres. Aplicar a regra em cadastro e alteração, mas não
impor o limite retrospectivamente a credenciais legadas durante o login:

```python
MIN_PASSWORD_LENGTH = 12

def password(value):
    if not isinstance(value, str) or len(value) < MIN_PASSWORD_LENGTH:
        raise DomainError('Senha inválida')
    return value
```

Testar 11 caracteres rejeitados e 12 aceitos em cadastro e alteração; contas
existentes podem continuar verificadas para migração progressiva no login.
Não afirmar conformidade apenas por alterar o helper: cobrir criação, atualização,
login legado e a superfície HTTP que realmente chama a validação.

## T05 — Autorizar operações privilegiadas (AP05)

Antes:
```python
@app.post('/admin/query')
def query():
    return run_sql(request.json['sql'])
```
Depois:
```python
@admin_bp.post('/admin/query')
@require_admin
def query():
    return {'erro': 'SQL arbitrário desabilitado'}, 403
```
Decorator precisa verificar identidade autenticada e papel no servidor, não
um header role fornecido pelo cliente. Login usa token assinado/expirável ou
sessão verificada, jamais `fake-token-id`. Proibir autoatribuição de admin.
Testar anônimo, usuário comum, token adulterado/expirado e admin real.

## T06 — Transação atômica (AP06)

Antes:
```python
create_order(); db.commit()
decrease_stock(); db.commit()
```
Depois (sqlite3, sem transação ativa):
```python
try:
    db.execute('BEGIN IMMEDIATE')
    order_id = insert_order(db, items)
    reserve_stock_conditionally(db, items)  # update ... where estoque >= ?
    db.commit()
except Exception:
    db.rollback()
    raise
```
Agrupar itens duplicados, validar quantidade positiva e usuário existente.
Na conexão compartilhada Node, enfileirar unidades de trabalho inteiras ou
usar conexão por transação: BEGIN/COMMIT isolados não impedem interleaving.
Injetar falha após matrícula/itens e provar que nenhuma escrita parcial ficou.

## T07 — Lifecycle e injeção (AP07)

Antes:
```python
connection = sqlite3.connect('store.db', check_same_thread=False)
def controller():
    return connection.execute('SELECT 1').fetchone()
```
Depois (Flask, importar g/current_app/sqlite3):
```python
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'])
    return g.db

def close_db(error=None):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()
# app.teardown_appcontext(close_db)
```
Service pode receber `get_db` como factory; não importar Flask no domínio.
Remover cache inútil ou encapsular com limite e TTL; testar isolamento de apps.

## T08 — Eliminar N+1 (AP09)

Antes:
```python
for task in Task.query.all():
    user = User.query.get(task.user_id)
```
Depois (SQLAlchemy 2):
```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload
tasks = db.session.scalars(select(Task).options(selectinload(Task.user))).all()
# serializar task.user sem lookup por item
```
SQL puro: JOIN para itens/produtos ou busca em lote de todos os IDs. Agregar
relatórios por GROUP BY, cuidando de duplicação de valores em joins 1:N.
Medir número de queries com 1 e 20 entidades; preservar entidades sem filhos.

## T09 — Validar na borda e reutilizar regras (AP10)

Antes:
```python
if data['priority'] < 1 or data['priority'] > 5:
    return {'error': 'invalid'}, 400
```
Depois:
```python
priority = data.get('priority', DEFAULT_PRIORITY)
if type(priority) is not int or not 1 <= priority <= 5:
    raise ValidationError('Prioridade deve ser inteiro entre 1 e 5')
```
Definir ValidationError e mapear para 400. Exigir objeto JSON antes de `.get`;
validar string, tamanho, enum, lista, datas e números finitos. Reutilizar no
create/update sem apagar campos omitidos. Não deixar int('abc') virar 500.

## T10 — Centralizar erros (AP11)

Antes:
```python
except Exception as error:
    return {'error': str(error)}, 500
```
Depois (Flask):
```python
@app.errorhandler(ValidationError)
def validation_error(error):
    return {'error': str(error)}, 400

@app.errorhandler(Exception)
def unexpected_error(error):
    if isinstance(error, HTTPException):
        return {'error': error.name}, error.code
    rollback_if_needed()
    app.logger.exception('Falha interna')
    return {'error': 'Erro interno'}, 500
```
Importar HTTPException de werkzeug.exceptions; sanitizar logs de dados sensíveis.
Express: middleware `(err, req, res, next)` após rotas, tratar JSON inválido,
respeitar headersSent; não engolir erro de callback. Testar 400/404/409/500.

## T11 — Modernizar APIs (AP12)

Antes:
```python
user = User.query.get(user_id)
now = datetime.utcnow()
```
Depois:
```python
user = db.session.get(User, user_id)
now = datetime.now(timezone.utc)
```
Importar datetime/timezone; aplicar só com versão compatível. Definir UTC no
armazenamento, normalizar datas naive históricas de forma documentada e atualizar
comparações. Testar roundtrip SQLite, timezone, datas antigas e None/404.
Consultar fontes oficiais do catálogo antes de alegar deprecação.

## T12 — Constantes, nomes e representação (AP13/AP14/AP15)

Antes:
```python
if len(title) > 200:
    return False
if role == 'admin':
    return True
else:
    return False
```
Depois:
```python
MAX_TITLE_LENGTH = 200
is_valid_title = len(title) <= MAX_TITLE_LENGTH
is_admin = role == 'admin'
```
Renomear usr/cid localmente para user_name/course_id, preservando nomes públicos
do payload por compatibilidade. Remover imports mortos. Usar DTO/serializer
compartilhado só quando campos públicos forem iguais; não expor campos privados.

### Complemento T11 — Driver SQLite descontinuado em Node

Antes (driver explicitamente deprecated pelo mantenedor):
```javascript
const sqlite3 = require('sqlite3');
const db = new sqlite3.Database(filename);
db.get('SELECT * FROM users WHERE id=?', [id], callback);
```
Depois (adaptador em Node 24+, contrato do repository preservado):
```javascript
const { DatabaseSync } = require('node:sqlite');
const db = new DatabaseSync(filename);
const user = db.prepare('SELECT * FROM users WHERE id=?').get(id);
```
Métodos síncronos bloqueiam o event loop durante a consulta. Usar somente quando
adequado ao porte do projeto, ou isolar em worker/driver mantido em aplicações
com carga maior. Enfileirar a unidade de trabalho inteira se houver awaits
entre BEGIN/COMMIT. Testar erros, rollback, concorrência, resultados e fechamento.
Remover dependência antiga e atualizar lockfile e requisito de runtime juntos.
