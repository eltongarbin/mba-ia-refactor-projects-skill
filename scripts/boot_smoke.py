#!/usr/bin/env python3
"""Boot all actual entry points with generated credentials and temporary DBs."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT=Path(__file__).resolve().parents[1]


def main():
    results=[]
    for project in ('code-smells-project','ecommerce-api-legacy','task-manager-api'):
        with tempfile.TemporaryDirectory(prefix='mvc-boot-') as temp:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            env=os.environ.copy()
            env.update(HOST='127.0.0.1',PORT=str(port),SECRET_KEY=secrets.token_hex(32),ADMIN_TOKEN=secrets.token_hex(32),DEMO_SEED='0')
            env['DATABASE']=str(Path(temp)/'app.db')
            env['DATABASE_URL']='sqlite:///'+str(Path(temp)/'app.db')
            directory=ROOT/project
            command=['node','src/app.js'] if project=='ecommerce-api-legacy' else [str(directory/'.venv/bin/python'),'app.py']
            probe='/api/admin/financial-report' if project=='ecommerce-api-legacy' else '/health'
            process=subprocess.Popen(command,cwd=directory,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            result={'project':project,'command':' '.join(command[-2:]),'boot':'FAIL','probe':probe,'shutdown':'PENDING'}
            try:
                for _ in range(100):
                    if process.poll() is not None: raise RuntimeError(f'{project}: startup failed')
                    try:
                        req=Request(f'http://127.0.0.1:{port}{probe}',headers={'Authorization':'Bearer '+env['ADMIN_TOKEN']})
                        with urlopen(req,timeout=2) as response:
                            if response.status==200:
                                result.update(boot='PASS',http_status=200)
                                break
                    except (URLError,HTTPError,OSError): pass
                    time.sleep(.05)
                else: raise RuntimeError(f'{project}: readiness timeout')
            finally:
                process.terminate()
                try: process.wait(timeout=5);result['shutdown']='PASS'
                except subprocess.TimeoutExpired:
                    process.kill();process.wait();result['shutdown']='FORCED'
            results.append(result)
            print(project, 'boot',result['boot'],'HTTP',result.get('http_status'),'shutdown',result['shutdown'])
    (ROOT/'reports/boot-smoke.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':main()
