from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app
from store.database import get_db
from store.auth import token
from tests.http_support import HttpClient, save_calls

CALLS = []


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp.name)/'store.db')
        self.password = secrets.token_hex(12)
        self.app = create_app({'TESTING':True,'SECRET_KEY':secrets.token_hex(32),'DATABASE':self.database})
        self.client = HttpClient(self.app)
        with self.app.app_context():
            with get_db() as db:
                self.admin_id = db.execute('INSERT INTO usuarios (nome,email,senha,tipo) VALUES (?,?,?,?)',
                    ('Admin','admin@example.com',generate_password_hash(self.password),'admin')).lastrowid
            self.admin = {'Authorization':'Bearer '+token(self.admin_id)}
        self.client.default_headers = self.admin
        self.product = {'nome':"Produto d'água",'descricao':'Teste','preco':10,'estoque':10,'categoria':'geral'}

    def tearDown(self):
        CALLS.extend(dict(call, test=self._testMethodName) for call in self.client.calls)
        self.client.close()
        self.temp.cleanup()

    def create_product(self, **values):
        response = self.client.post('/produtos',json=self.product | values)
        self.assertEqual(response.status_code,201,response.json)
        return response.json['dados']['id']

    def test_all_19_original_method_path_contracts(self):
        for path in ('/','/health','/produtos','/produtos/busca?q=produto','/usuarios','/pedidos','/pedidos/usuario/1','/relatorios/vendas'):
            self.assertEqual(self.client.get(path).status_code,200,path)
        product_id=self.create_product()
        self.assertEqual(self.client.get(f'/produtos/{product_id}').json['dados']['nome'],self.product['nome'])
        self.assertEqual(self.client.put(f'/produtos/{product_id}',json=self.product | {'preco':11}).status_code,200)
        user=self.client.post('/usuarios',json={'nome':'Usuário','email':'new@example.com','senha':self.password})
        self.assertEqual(user.status_code,201)
        user_id=user.json['dados']['id']
        self.assertNotIn('senha',self.client.get(f'/usuarios/{user_id}').json['dados'])
        login=self.client.post('/login',json={'email':'new@example.com','senha':self.password})
        self.assertEqual(login.status_code,200)
        self.assertIn('token',login.json)
        order=self.client.post('/pedidos',json={'usuario_id':user_id,'itens':[{'produto_id':product_id,'quantidade':2}]})
        self.assertEqual(order.status_code,201,order.json)
        self.assertEqual(order.json['dados']['total'],22)
        order_id=order.json['dados']['pedido_id']
        self.assertEqual(self.client.put(f'/pedidos/{order_id}/status',json={'status':'aprovado'}).status_code,200)
        self.assertEqual(self.client.get('/relatorios/vendas').json['dados']['faturamento_bruto'],22)
        other=self.create_product(nome='Descartável')
        self.assertEqual(self.client.delete(f'/produtos/{other}').status_code,200)
        self.assertEqual(self.client.post('/admin/query',json={'sql':'SELECT 1'},headers=self.admin).status_code,403)
        self.assertEqual(self.client.post('/admin/reset-db',headers=self.admin).status_code,200)
        self.assertEqual(self.client.get('/health').json['counts'],{'produtos':0,'usuarios':0,'pedidos':0})

    def test_authentication_permissions_tamper_and_expiry(self):
        self.assertEqual(self.client.post('/admin/reset-db',headers={}).status_code,401)
        self.assertEqual(self.client.post('/admin/reset-db',headers={'Authorization':'Bearer invalid'}).status_code,401)
        with self.app.app_context():
            uid=1+int(get_db().execute('SELECT MAX(id) FROM usuarios').fetchone()[0])
            with get_db() as db:
                db.execute('INSERT INTO usuarios (id,nome,email,senha,tipo) VALUES (?,?,?,?,?)',
                           (uid,'Normal','normal@example.com',generate_password_hash(self.password),'cliente'))
            ordinary={'Authorization':'Bearer '+token(uid)}
        self.assertEqual(self.client.post('/admin/reset-db',headers=ordinary).status_code,403)
        self.app.config['TOKEN_MAX_AGE']=-1
        self.assertEqual(self.client.post('/admin/reset-db',headers=self.admin).status_code,401)

    def test_sql_injection_and_passwords_do_not_leak(self):
        self.create_product()
        self.assertEqual(self.client.get('/produtos/busca?q=%27%20OR%201=1--').json['dados'],[])
        self.assertEqual(self.client.post('/login',json={'email':"' OR 1=1 --",'senha':'wrong'}).status_code,401)
        self.assertEqual(self.client.post('/login',json={'email':'admin@example.com','senha':'wrong'}).status_code,401)
        self.assertNotIn('senha',str(self.client.get('/usuarios').json))
        self.assertNotIn('secret_key',self.client.get('/health').json)
        spaced=' '+self.password+' '
        self.assertEqual(self.client.post('/usuarios',json={'nome':'Spaces','email':'spaces@example.com','senha':spaced}).status_code,201)
        self.assertEqual(self.client.post('/login',json={'email':'spaces@example.com','senha':spaced}).status_code,200)
        self.assertEqual(self.client.post('/login',json={'email':'spaces@example.com','senha':spaced.strip()}).status_code,401)
        with self.app.app_context():
            stored=get_db().execute('SELECT senha FROM usuarios WHERE id=?',(self.admin_id,)).fetchone()[0]
            self.assertNotEqual(stored,self.password)
            self.assertTrue(check_password_hash(stored,self.password))

    def test_plaintext_legacy_credentials_are_upgraded_only_after_valid_login(self):
        with self.app.app_context():
            with get_db() as db:
                db.execute('INSERT INTO usuarios (nome,email,senha) VALUES (?,?,?)',('Old','old@example.com',self.password))
        self.assertEqual(self.client.post('/login',json={'email':'old@example.com','senha':'wrong'}).status_code,401)
        self.assertEqual(self.client.post('/login',json={'email':'old@example.com','senha':self.password}).status_code,200)
        with self.app.app_context():
            stored=get_db().execute('SELECT senha FROM usuarios WHERE email=?',('old@example.com',)).fetchone()[0]
            self.assertTrue(stored.startswith('scrypt:'))
            self.assertTrue(check_password_hash(stored,self.password))

    def test_validation_is_shared_by_create_update_and_filters(self):
        product_id=self.create_product()
        for invalid in ({'preco':'abc'},{'estoque':True},{'categoria':[]},{'nome':'x'},{'preco':float('inf')},{'estoque':-1},{'estoque':2**63}):
            for method,path in (('POST','/produtos'),('PUT',f'/produtos/{product_id}')):
                self.assertEqual(self.client.open(path,method=method,json=self.product|invalid).status_code,400)
        for method,path in (('POST','/produtos'),('POST','/login'),('POST','/pedidos'),('POST','/usuarios')):
            self.assertEqual(self.client.open(path,method=method,json=[]).status_code,400)
        self.assertEqual(self.client.get('/produtos/busca?preco_min=bad').status_code,400)
        self.assertEqual(self.client.get('/produtos/busca?preco_min=0').status_code,200)
        self.assertEqual(self.client.get('/produtos/9999').status_code,404)
        self.assertEqual(self.client.post('/produtos',data='{bad',content_type='application/json').status_code,400)

    def test_stock_duplicates_cancellation_and_missing_user(self):
        product_id=self.create_product(estoque=3)
        body={'usuario_id':self.admin_id,'itens':[{'produto_id':product_id,'quantidade':2}]*2}
        self.assertEqual(self.client.post('/pedidos',json=body).status_code,400)
        body['itens']=[{'produto_id':product_id,'quantidade':1}]*2
        order=self.client.post('/pedidos',json=body)
        self.assertEqual(order.status_code,201)
        self.assertEqual(self.client.get(f'/produtos/{product_id}').json['dados']['estoque'],1)
        path=f"/pedidos/{order.json['dados']['pedido_id']}/status"
        for _ in range(2): self.assertEqual(self.client.put(path,json={'status':'cancelado'}).status_code,200)
        self.assertEqual(self.client.get(f'/produtos/{product_id}').json['dados']['estoque'],3)
        self.assertEqual(self.client.put(path,json={'status':'aprovado'}).status_code,409)
        body['usuario_id']=9999
        self.assertEqual(self.client.post('/pedidos',json=body).status_code,404)
        body['usuario_id']=self.admin_id;body['itens'][0]['quantidade']=-1
        self.assertEqual(self.client.post('/pedidos',json=body).status_code,400)

    def test_failure_after_stock_update_rolls_back_every_write(self):
        product_id=self.create_product(estoque=3)
        with self.app.app_context():
            get_db().execute("CREATE TRIGGER fail_items BEFORE INSERT ON itens_pedido BEGIN SELECT RAISE(ABORT,'injected'); END")
            get_db().commit()
        result=self.client.post('/pedidos',json={'usuario_id':self.admin_id,'itens':[{'produto_id':product_id,'quantidade':1}]})
        self.assertEqual(result.status_code,409)
        self.assertNotIn('injected',str(result.json))
        self.assertEqual(self.client.get('/pedidos').json['dados'],[])
        self.assertEqual(self.client.get(f'/produtos/{product_id}').json['dados']['estoque'],3)

    def test_concurrent_orders_do_not_oversell(self):
        product_id=self.create_product(estoque=1)
        # Separate Flask request contexts/connections exercise the SQLite write lock.
        def place(_):
            with self.app.test_client() as client:
                return client.post('/pedidos',headers=self.admin,json={'usuario_id':self.admin_id,'itens':[{'produto_id':product_id,'quantidade':1}]}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(place,range(2)))
        self.assertEqual(sorted(statuses),[201,400])
        self.assertEqual(self.client.get(f'/produtos/{product_id}').json['dados']['estoque'],0)

    def test_query_count_is_constant_and_data_survives_app_restart(self):
        product_id=self.create_product()
        counts=[]
        for index in range(20):
            self.assertEqual(self.client.post('/pedidos',json={'usuario_id':self.admin_id,'itens':[{'produto_id':product_id,'quantidade':1}]}).status_code,201 if index<10 else 400)
        with self.app.app_context():
            db=get_db();db.set_trace_callback(lambda sql: counts.append(sql) if sql.lstrip().upper().startswith('SELECT') else None)
            from store.models.orders import list_orders
            self.assertEqual(len(list_orders()),10)
            self.assertEqual(len(counts),2)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        restarted=create_app({'SECRET_KEY':secrets.token_hex(32),'DATABASE':self.database})
        with restarted.app_context(): self.assertEqual(get_db().execute('SELECT COUNT(*) FROM pedidos').fetchone()[0],10)
        print('METRIC store: 10 orders -> 2 SELECTs (legacy grows by order/item)')

    def test_offline_migration_preserves_ids_hashes_passwords_and_rejects_orphans(self):
        from store.migration import migrate
        from store.database import SCHEMA
        legacy=Path(self.temp.name)/'legacy.db'
        with sqlite3.connect(legacy) as db:
            db.executescript(SCHEMA)
            db.execute('INSERT INTO usuarios (id,nome,email,senha) VALUES (?,?,?,?)',(42,'Legacy','legacy@example.com',self.password))
        backup=migrate(legacy)
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.stat().st_mode & 0o777,0o600)
        with sqlite3.connect(legacy) as db:
            row=db.execute('SELECT id,senha FROM usuarios').fetchone()
            self.assertEqual(row[0],42);self.assertTrue(check_password_hash(row[1],self.password))
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        with self.assertRaises(ValueError): migrate(legacy)
        invalid=Path(self.temp.name)/'orphans.db'
        with sqlite3.connect(invalid) as db:
            db.executescript(SCHEMA)
            db.execute('INSERT INTO pedidos (usuario_id,total) VALUES (?,?)',(9999,10))
        with self.assertRaises(sqlite3.IntegrityError): migrate(invalid)
        with sqlite3.connect(invalid) as db:
            self.assertEqual(db.execute('SELECT usuario_id FROM pedidos').fetchone()[0],9999)

    def test_customer_cannot_act_as_another_customer_or_admin(self):
        self.assertEqual(self.client.get('/usuarios',headers={}).status_code,401)
        self.assertEqual(self.client.post('/produtos',json=self.product,headers={}).status_code,401)
        self.client.post('/usuarios',json={'nome':'Customer','email':'customer@example.com','senha':self.password})
        login=self.client.post('/login',json={'email':'customer@example.com','senha':self.password}).json
        headers={'Authorization':'Bearer '+login['token']};uid=login['dados']['id']
        self.assertEqual(self.client.get(f'/usuarios/{uid}',headers=headers).status_code,200)
        self.assertEqual(self.client.get('/usuarios/1',headers=headers).status_code,403)
        self.assertEqual(self.client.post('/produtos',json=self.product,headers=headers).status_code,403)
        self.assertEqual(self.client.get('/relatorios/vendas',headers=headers).status_code,403)
        self.assertEqual(self.client.get('/pedidos/usuario/1',headers=headers).status_code,403)
        self.assertEqual(self.client.post('/pedidos',json={'usuario_id':1,'itens':[]},headers=headers).status_code,403)
        self.assertEqual(self.client.put('/pedidos/1/status',json={'status':'cancelado'},headers=headers).status_code,403)

    def test_admin_cli_normalizes_email(self):
        with patch.dict(os.environ,{'ADMIN_PASSWORD':self.password}):
            result=self.app.test_cli_runner().invoke(args=['create-admin','Mixed@Example.com'])
        self.assertEqual(result.exit_code,0,result.output)
        self.assertEqual(self.client.post('/login',json={'email':'MIXED@example.com','senha':self.password}).status_code,200)

    def test_order_listing_has_a_consistent_snapshot_during_concurrent_insert(self):
        import threading
        product_id=self.create_product()
        order=self.client.post('/pedidos',json={'usuario_id':self.admin_id,'itens':[{'produto_id':product_id,'quantidade':1}]})
        self.assertEqual(order.status_code,201)
        threads=[]
        def writer():
            with sqlite3.connect(self.database,timeout=5) as db:
                oid=db.execute('INSERT INTO pedidos (usuario_id,total) VALUES (?,?)',(self.admin_id,10)).lastrowid
                db.execute('INSERT INTO itens_pedido (pedido_id,produto_id,quantidade,preco_unitario) VALUES (?,?,?,?)',(oid,product_id,1,10))
        def trace(sql):
            if 'FROM itens_pedido i LEFT JOIN' in sql and not threads:
                thread=threading.Thread(target=writer);threads.append(thread);thread.start()
        with self.app.app_context():
            get_db().set_trace_callback(trace)
            from store.models.orders import list_orders
            self.assertEqual(len(list_orders()),1)
        for thread in threads:thread.join(timeout=5);self.assertFalse(thread.is_alive())
        self.assertEqual(len(self.client.get('/pedidos').json['dados']),2)

    def test_sales_discount_keeps_legacy_strict_thresholds(self):
        for revenue,discount in ((1000,0),(1000.01,20),(5000,100),(5000.01,250),(10000,500),(10000.01,1000)):
            values={'total_pedidos':1,'faturamento':revenue,'pendentes':1,'aprovados':0,'cancelados':0}
            with patch('store.services.orders.orders.sales_totals',return_value=values):
                response=self.client.get('/relatorios/vendas')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json['dados']['desconto_aplicavel'],discount)

    def test_request_connections_are_closed_and_configuration_is_required(self):
        with self.app.app_context(): connection=get_db()
        with self.assertRaises(sqlite3.ProgrammingError): connection.execute('SELECT 1')
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError): create_app()


def tearDownModule():
    save_calls(Path(__file__).resolve().parents[2]/'reports/http-project-1.json',CALLS)


if __name__=='__main__': unittest.main()
