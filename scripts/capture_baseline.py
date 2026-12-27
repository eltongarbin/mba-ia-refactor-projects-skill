#!/usr/bin/env python3
"""Characterize the immutable legacy commit in disposable copies, never production."""
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
BASE = '6d1ce6248c3e956801010a89d8bdaab48029bf30'


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def request(port, method, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(f'http://127.0.0.1:{port}{path}', data=body, method=method,
                  headers={'Content-Type':'application/json'})
    try: response = urlopen(req, timeout=5)
    except HTTPError as error: response = error
    with response:
        raw = response.read()
        try: result = json.loads(raw)
        except ValueError: result = None
        return response.status, result, response.headers.get('X-Query-Count')


def run(project, source):
    port = free_port()
    env = os.environ.copy()
    directory = source / project
    if project == 'ecommerce-api-legacy':
        # Original entry point fixes port to 3000; intercept config only in memory.
        wrapper = f"""
const path=require('node:path');
const express=require('express');
let count=0;
const sqlite=require('sqlite3');
for(const name of ['run','get','all']) {{ const original=sqlite.Database.prototype[name]; sqlite.Database.prototype[name]=function(...args){{count++; return original.apply(this,args);}}; }}
require.cache[require.resolve('express')].exports=(...args)=>{{const app=express(...args);app.use((req,res,next)=>{{const start=count;const end=res.end;res.end=function(...a){{res.setHeader('X-Query-Count',String(count-start));return end.apply(this,a);}};next();}});return app;}};
Object.assign(require.cache[require.resolve('express')].exports,express);
require(path.resolve('src/utils.js')).config.port={port};
require(path.resolve('src/app.js'));
"""
        legacy_path = os.environ.get('LEGACY_NODE_PATH')
        if legacy_path is None:
            subprocess.run(['npm','ci','--no-audit'],cwd=directory,env=env,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=180)
            legacy_path = str(directory/'node_modules')
        env['NODE_PATH'] = legacy_path
        command = ['node', '-e', wrapper]
        ready='/api/admin/financial-report'
    else:
        wrapper = '''import sys
sys.path.insert(0,'.')
from app import app
count=[0]
'''
        if project == 'task-manager-api':
            wrapper += '''from seed import seed_data
seed_data()
from sqlalchemy import event
from database import db
with app.app_context():
    event.listen(db.engine,'before_cursor_execute',lambda *args: count.__setitem__(0,count[0]+1))
'''
        else:
            wrapper += '''from database import get_db
get_db().set_trace_callback(lambda statement: count.__setitem__(0,count[0]+1) if statement.lstrip().upper().startswith('SELECT') else None)
'''
        wrapper += f'''@app.before_request
def reset_count(): count[0]=0
@app.after_request
def query_count(response):
    response.headers['X-Query-Count']=str(count[0])
    return response
app.run(host='127.0.0.1',port={port},debug=False,use_reloader=False)
'''
        command=[str(ROOT/project/'.venv/bin/python'),'-c',wrapper]
        ready='/health'
    process=subprocess.Popen(command,cwd=directory,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    rows=[]
    def call(method,path,data=None):
        status,result,count=request(port,method,path,data)
        # Capture schema/status, never password/token/card values.
        rows.append({'method':method,'path':path,'status':status,
                     'top_level_fields':sorted(result) if isinstance(result,dict) else 'array' if isinstance(result,list) else 'text',
                     'queries':int(count) if count is not None else None})
        return result
    try:
        for attempt in range(100):
            if process.poll() is not None: raise RuntimeError(f'{project}: legacy process failed')
            try:
                if request(port,'GET',ready)[0]==200: break
            except (OSError,URLError): pass
            time.sleep(.05)
        else: raise RuntimeError('Baseline readiness timeout')
        if project=='code-smells-project':
            for path in ('/','/health','/produtos','/produtos/busca?q=Mouse','/produtos/1','/usuarios','/usuarios/1'):
                call('GET',path)
            product=call('POST','/produtos',{'nome':'Produto teste','preco':10,'estoque':5})['dados']['id']
            call('PUT',f'/produtos/{product}',{'nome':'Produto atualizado','preco':11,'estoque':5})
            call('POST','/usuarios',{'nome':'Teste','email':'teste@example.com','senha':'baseline-password'})
            call('POST','/login',{'email':'teste@example.com','senha':'baseline-password'})
            order=call('POST','/pedidos',{'usuario_id':1,'itens':[{'produto_id':1,'quantidade':1},{'produto_id':2,'quantidade':1}]})['dados']['pedido_id']
            call('GET','/pedidos');call('GET','/pedidos/usuario/1')
            call('PUT',f'/pedidos/{order}/status',{'status':'aprovado'})
            call('GET','/relatorios/vendas')
            call('DELETE',f'/produtos/{product}')
            call('POST','/admin/query',{'sql':'SELECT 1'})
            call('POST','/admin/reset-db',{})
            call('POST','/produtos',{'nome':'Bug','preco':'not-a-number','estoque':1})
        elif project=='ecommerce-api-legacy':
            call('POST','/api/checkout',{'usr':'Teste','eml':'teste@example.com','pwd':'baseline-password','c_id':2,'card':'4111111111111111'})
            call('GET','/api/admin/financial-report')
            call('DELETE','/api/users/2')
        else:
            for path in ('/','/health','/tasks','/tasks/1','/tasks/search?q=API','/tasks/stats','/users','/users/1','/users/1/tasks','/reports/summary','/reports/user/1','/categories'):
                call('GET',path)
            task=call('POST','/tasks',{'title':'Teste baseline','user_id':1})['id']
            call('PUT',f'/tasks/{task}',{'status':'done'})
            call('DELETE',f'/tasks/{task}')
            user=call('POST','/users',{'name':'Teste','email':'teste@example.com','password':'baseline-password'})['id']
            call('PUT',f'/users/{user}',{'name':'Atualizado'})
            call('POST','/login',{'email':'teste@example.com','password':'baseline-password'})
            call('DELETE',f'/users/{user}')
            cat=call('POST','/categories',{'name':'Testes'})['id']
            call('PUT',f'/categories/{cat}',{'color':'#ffffff'})
            call('DELETE',f'/categories/{cat}')
            call('GET','/tasks/search?priority=bad')
        return {'project':project,'base':BASE,'boot':'PASS','http_calls':rows}
    finally:
        process.terminate()
        try: process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill();process.wait()


def main():
    archive=subprocess.check_output(['git','-C',str(ROOT),'archive',BASE])
    with tempfile.TemporaryDirectory(prefix='legacy-baseline-') as directory:
        source=Path(directory)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(source,filter='data')
        results=[run(project,source) for project in ('code-smells-project','ecommerce-api-legacy','task-manager-api')]
    output={'baseline':BASE,'method':'real HTTP, isolated legacy copies; values redacted','projects':results}
    (ROOT/'reports/baseline-http.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
    for project in results:
        counts={}
        for row in project['http_calls']:
            counts[row['status']]=counts.get(row['status'],0)+1
        print(project['project'], 'boot PASS',len(project['http_calls']),'HTTP calls',counts)


if __name__=='__main__': main()
