from datetime import timedelta
import hashlib
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
from sqlalchemy import event
from werkzeug.security import check_password_hash
from app import create_app
from auth import issue_token
from database import db
from models import User, Task, Category
from utils.helpers import utc_now
from tests.http_support import HttpClient, save_calls

CALLS=[]


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.uri='sqlite:///'+str(Path(self.temp.name)/'tasks.db')
        self.password=secrets.token_hex(12)
        self.app=create_app({'TESTING':True,'SECRET_KEY':secrets.token_hex(32),'SQLALCHEMY_DATABASE_URI':self.uri})
        with self.app.app_context():
            admin=User(name='Admin',email='admin@example.com',role='admin');admin.set_password(self.password)
            normal=User(name='Normal',email='normal@example.com',role='user');normal.set_password(self.password)
            category=Category(name='Backend')
            db.session.add_all([admin,normal,category]);db.session.flush()
            self.admin_id,self.user_id,self.cat_id=admin.id,normal.id,category.id
            self.admin={'Authorization':'Bearer '+issue_token(admin)}
            self.user={'Authorization':'Bearer '+issue_token(normal)}
            task=Task(title='Tarefa original',user_id=normal.id,category_id=category.id,due_date=utc_now()-timedelta(days=2))
            db.session.add(task);db.session.commit();self.task_id=task.id
        self.client=HttpClient(self.app)

    def tearDown(self):
        CALLS.extend(dict(call, test=self._testMethodName) for call in self.client.calls);self.client.close()
        with self.app.app_context(): db.session.remove();db.engine.dispose()
        self.temp.cleanup()

    def test_all_22_original_method_path_contracts(self):
        for path in ('/','/health','/tasks',f'/tasks/{self.task_id}','/tasks/search?q=Tarefa','/tasks/stats','/users',f'/users/{self.user_id}',f'/users/{self.user_id}/tasks','/reports/summary',f'/reports/user/{self.user_id}','/categories'):
            response=self.client.get(path,headers=self.admin)
            self.assertEqual(response.status_code,200,(path,response.json))
        created=self.client.post('/tasks',headers=self.admin,json={'title':'Nova tarefa','user_id':self.user_id,'category_id':self.cat_id,'tags':['backend','api'],'due_date':'2020-01-01'})
        self.assertEqual(created.status_code,201,created.json);tid=created.json['id'];self.assertTrue(created.json['overdue'])
        self.assertEqual(self.client.put(f'/tasks/{tid}',headers=self.admin,json={'status':'done','priority':1}).status_code,200)
        self.assertFalse(self.client.get(f'/tasks/{tid}',headers=self.admin).json['overdue'])
        self.assertEqual(self.client.delete(f'/tasks/{tid}',headers=self.admin).status_code,200)
        user=self.client.post('/users',json={'name':'Novo usuário','email':'new@example.com','password':self.password})
        self.assertEqual(user.status_code,201,user.json);uid=user.json['id'];self.assertNotIn('password',user.json)
        self.assertEqual(self.client.put(f'/users/{uid}',headers=self.admin,json={'name':'Novo nome'}).status_code,200)
        login=self.client.post('/login',json={'email':'new@example.com','password':self.password})
        self.assertEqual(login.status_code,200);self.assertIn('token',login.json)
        self.assertEqual(self.client.delete(f'/users/{uid}',headers=self.admin).status_code,200)
        category=self.client.post('/categories',headers=self.admin,json={'name':'Testes','color':'#aabbcc'})
        self.assertEqual(category.status_code,201);cid=category.json['id']
        self.assertEqual(self.client.put(f'/categories/{cid}',headers=self.admin,json={'name':'Testes MVC'}).status_code,200)
        self.assertEqual(self.client.delete(f'/categories/{cid}',headers=self.admin).status_code,200)

    def test_authentication_expiry_tamper_and_role_escalation(self):
        self.assertEqual(self.client.get('/tasks').status_code,401)
        for value in ('Bearer fake-jwt-token-1',self.user['Authorization']+'tampered'):
            self.assertEqual(self.client.get('/tasks',headers={'Authorization':value}).status_code,401)
        for path in ('/users','/reports/summary'):
            self.assertEqual(self.client.get(path,headers=self.user).status_code,403)
        self.assertEqual(self.client.put(f'/users/{self.user_id}',headers=self.user,json={'role':'admin'}).status_code,403)
        self.assertEqual(self.client.post('/users',json={'name':'Attacker','email':'attacker@example.com','password':self.password,'role':'admin'}).status_code,403)
        self.app.config['TOKEN_MAX_AGE']=-1
        self.assertEqual(self.client.get('/tasks',headers=self.admin).status_code,401)

    def test_owner_permissions_and_scoped_stats(self):
        self.assertEqual(self.client.get(f'/tasks/{self.task_id}',headers=self.user).status_code,200)
        private=self.client.post('/tasks',headers=self.admin,json={'title':'Admin private','user_id':self.admin_id});self.assertEqual(private.status_code,201)
        tid=private.json['id']
        for method,data in (('GET',None),('PUT',{'title':'Stolen'}),('DELETE',None)):
            self.assertEqual(self.client.open(f'/tasks/{tid}',method=method,json=data,headers=self.user).status_code,403)
        self.assertEqual(len(self.client.get('/tasks',headers=self.user).json),1)
        self.assertEqual(self.client.get('/tasks/stats',headers=self.user).json['total'],1)
        self.assertEqual(self.client.post('/tasks',headers=self.user,json={'title':'Wrong owner','user_id':self.admin_id}).status_code,403)
        for path in (f'/reports/user/{self.admin_id}',f'/users/{self.admin_id}'):
            self.assertEqual(self.client.get(path,headers=self.user).status_code,403)
        self.assertEqual(self.client.post('/categories',headers=self.user,json={'name':'Forbidden'}).status_code,403)

    def test_legacy_md5_upgraded_only_after_verification_and_not_serialized(self):
        legacy=hashlib.md5(self.password.encode(),usedforsecurity=False).hexdigest()
        with self.app.app_context():
            user=db.session.get(User,self.user_id);user.password=legacy;db.session.commit()
        self.assertEqual(self.client.post('/login',json={'email':'normal@example.com','password':'wrong'}).status_code,401)
        with self.app.app_context(): self.assertEqual(db.session.get(User,self.user_id).password,legacy)
        result=self.client.post('/login',json={'email':'normal@example.com','password':self.password})
        self.assertEqual(result.status_code,200);self.assertNotIn('password',result.json['user'])
        self.assertNotIn('password',self.client.get(f'/users/{self.user_id}',headers=self.admin).json)
        with self.app.app_context():
            stored=db.session.get(User,self.user_id).password
            self.assertTrue(stored.startswith('scrypt:'));self.assertTrue(check_password_hash(stored,self.password))
        spaced=' '+self.password+' '
        self.assertEqual(self.client.post('/users',json={'name':'Spaces','email':'spaces@example.com','password':spaced}).status_code,201)
        self.assertEqual(self.client.post('/login',json={'email':'spaces@example.com','password':spaced}).status_code,200)
        self.assertEqual(self.client.post('/login',json={'email':'spaces@example.com','password':spaced.strip()}).status_code,401)

    def test_input_types_dates_filters_and_duplicate_email(self):
        for bad in ({'priority':'high'},{'priority':True},{'priority':6},{'title':[]},{'tags':[1]},{'due_date':'2020-99-99'},{'status':[]},{'user_id':False},{'category_id':'1'},{'user_id':2**63}):
            for method,path in (('POST','/tasks'),('PUT',f'/tasks/{self.task_id}')):
                self.assertEqual(self.client.open(path,method=method,headers=self.admin,json={'title':'Valid title'}|bad).status_code,400,(path,bad))
        for method,path in (('POST','/tasks'),('PUT',f'/tasks/{self.task_id}'),('PUT',f'/categories/{self.cat_id}'),('POST','/login'),('POST','/users')):
            self.assertEqual(self.client.open(path,method=method,headers=self.admin,json=[]).status_code,400,path)
        for query in ('priority=bad','priority=99','user_id=bad'):
            self.assertEqual(self.client.get('/tasks/search?'+query,headers=self.admin).status_code,400)
        self.assertEqual(self.client.get('/tasks/9999',headers=self.admin).status_code,404)
        self.assertEqual(self.client.get('/tasks/'+str(2**63),headers=self.admin).status_code,400)
        self.assertEqual(self.client.post('/categories',headers=self.admin,json={'name':'Valid','color':'#zzzzzz'}).status_code,400)
        self.assertEqual(self.client.post('/users',json={'name':'Duplicate','email':'normal@example.com','password':self.password}).status_code,409)
        self.assertEqual(self.client.post('/tasks',headers=self.admin,data='{bad',content_type='application/json').status_code,400)

    def test_password_standard_6_applies_to_new_and_changed_passwords(self):
        short='A' * 11
        boundary='A' * 12
        self.assertEqual(self.client.post('/users',json={'name':'Short','email':'short@example.com','password':short}).status_code,400)
        created=self.client.post('/users',json={'name':'Boundary','email':'boundary@example.com','password':boundary})
        self.assertEqual(created.status_code,201,created.json)
        self.assertEqual(self.client.put(f"/users/{created.json['id']}",headers=self.admin,json={'password':short}).status_code,400)
        self.assertEqual(self.client.put(f"/users/{created.json['id']}",headers=self.admin,json={'password':boundary}).status_code,200)

    def test_reports_categories_and_overdue_consistency(self):
        summary=self.client.get('/reports/summary',headers=self.admin).json
        self.assertEqual(summary['overview'],{'total_tasks':1,'total_users':2,'total_categories':1})
        self.assertEqual(summary['overdue']['count'],1);self.assertEqual(summary['tasks_by_status']['pending'],1)
        self.assertEqual(self.client.get('/categories',headers=self.admin).json[0]['task_count'],1)
        self.assertEqual(self.client.get(f'/reports/user/{self.user_id}',headers=self.admin).json['statistics']['overdue'],1)
        self.assertTrue(self.client.get(f'/tasks/{self.task_id}',headers=self.user).json['overdue'])
        self.assertEqual(self.client.put(f'/tasks/{self.task_id}',headers=self.user,json={'status':'done'}).status_code,200)
        self.assertEqual(self.client.get('/tasks/stats',headers=self.user).json['completion_rate'],100)
        self.assertEqual(self.client.delete(f'/categories/{self.cat_id}',headers=self.admin).status_code,200)
        self.assertIsNone(self.client.get(f'/tasks/{self.task_id}',headers=self.user).json['category_id'])

    def test_delete_user_with_tasks_is_atomic_on_database_failure(self):
        with self.app.app_context():
            db.session.execute(db.text("CREATE TRIGGER prevent_user_delete BEFORE DELETE ON users BEGIN SELECT RAISE(ABORT,'injected'); END"));db.session.commit()
        response=self.client.delete(f'/users/{self.user_id}',headers=self.admin)
        self.assertEqual(response.status_code,409);self.assertNotIn('injected',str(response.json))
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(User,self.user_id));self.assertIsNotNone(db.session.get(Task,self.task_id))
            self.assertEqual(db.session.execute(db.text('PRAGMA foreign_key_check')).all(),[])

    def test_query_counts_constant_for_distinct_related_users(self):
        def measured(path):
            queries=[]
            def count(*args): queries.append(args[2])
            with self.app.app_context(): engine=db.engine
            event.listen(engine,'before_cursor_execute',count)
            try: self.assertEqual(self.client.get(path,headers=self.admin).status_code,200)
            finally: event.remove(engine,'before_cursor_execute',count)
            return len(queries)
        paths=('/tasks','/users','/categories','/reports/summary');before={path:measured(path) for path in paths}
        with self.app.app_context():
            for index in range(20):
                user=User(name=f'User {index}',email=f'user{index}@example.com',password='reset-required')
                category=Category(name=f'Category {index}')
                db.session.add_all([user,category]);db.session.flush()
                db.session.add(Task(title=f'Task {index}',user_id=user.id,category_id=category.id))
            db.session.commit()
        after={path:measured(path) for path in paths};self.assertEqual(before,after)
        print('METRIC task-manager: 1 -> 21 tasks, query counts',after)

    def test_factory_restart_and_required_configuration(self):
        restarted=create_app({'SECRET_KEY':secrets.token_hex(32),'SQLALCHEMY_DATABASE_URI':self.uri})
        with restarted.app_context():
            task=db.session.get(Task,self.task_id);self.assertTrue(task.is_overdue());self.assertIsNone(task.due_date.tzinfo);db.engine.dispose()
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError): create_app()


def tearDownModule(): save_calls(Path(__file__).resolve().parents[2]/'reports/http-project-3.json',CALLS)
if __name__=='__main__': unittest.main()
