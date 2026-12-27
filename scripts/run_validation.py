#!/usr/bin/env python3
"""Run all suites, actual boot probes and immutable-contract coverage."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
PROJECTS=('code-smells-project','ecommerce-api-legacy','task-manager-api')


def contract_regex(path):
    result=re.escape(path)
    result=re.sub(r'<int:[^>]+>',r'\\d+',result)
    result=re.sub(r':[A-Za-z_][A-Za-z_0-9]*',r'\\d+',result)
    return re.compile('^'+result+'$')


def main():
    results=[]
    for number,project in enumerate(PROJECTS,1):
        cwd=ROOT/project
        command=['npm','test'] if number==2 else [str(cwd/'.venv/bin/python'),'-W','error::DeprecationWarning','-m','unittest','discover','-s','tests','-v']
        process=subprocess.run(command,cwd=cwd,capture_output=True,text=True)
        text='$ '+('npm test' if number==2 else '.venv/bin/python -W error::DeprecationWarning -m unittest discover -s tests -v')+'\n'+process.stdout+process.stderr
        (ROOT/f'reports/validation-project-{number}.log').write_text(text)
        print(project,'suite','PASS' if process.returncode==0 else 'FAIL')
        if process.returncode:
            print(text);raise SystemExit(process.returncode)
        version_command=['node','-e',"console.log(JSON.stringify({node:process.version,express:require('express/package.json').version,sqlite:require('node:sqlite').DatabaseSync? 'node:sqlite':'unknown'}))"] if number==2 else [str(cwd/'.venv/bin/python'),'-c',"import sys,json,importlib.metadata as m;print(json.dumps({'python':sys.version.split()[0],'packages':{d.metadata['Name']:d.version for d in m.distributions() if d.metadata['Name']!='pip'}}))"]
        versions=json.loads(subprocess.check_output(version_command,cwd=cwd,text=True))
        test_count=int(re.search(r'(?:Ran (\d+) tests|tests (\d+))',text).group(1 if number!=2 else 2))
        results.append({'project':project,'suite':'PASS','tests':test_count,'runtime':versions})
    for name,command in [('inventory',[sys.executable,'-m','unittest','discover','-s','tests','-v']),('boot',[sys.executable,'scripts/boot_smoke.py'])]:
        process=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
        (ROOT/f'reports/validation-{name}.log').write_text('$ '+' '.join(command)+'\n'+process.stdout+process.stderr)
        print(name,'PASS' if process.returncode==0 else 'FAIL')
        if process.returncode: print(process.stdout+process.stderr);raise SystemExit(process.returncode)
    covered=0
    for number,result in enumerate(results,1):
        inventory=json.loads((ROOT/f'reports/inventory-project-{number}.json').read_text())
        calls=json.loads((ROOT/f'reports/http-project-{number}.json').read_text())
        contracts=[]
        for route in inventory['route_candidates']:
            for method in route['methods']:
                matches=[call for call in calls if call['method']==method and contract_regex(route['path']).match(call['path'].split('?')[0])]
                allowed={403} if route['path']=='/admin/query' else {200,201}
                status='PASS' if any(call['status'] in allowed for call in matches) else 'FAIL'
                contracts.append({'method':method,'path':route['path'],'status':status,'expected_success_statuses':sorted(allowed)})
        missing=[route for route in contracts if route['status']!='PASS']
        if missing: raise RuntimeError(f'Uncovered contracts: {missing}')
        covered+=len(contracts)
        result.update(http_requests=len(calls),original_contracts=contracts,boot='PASS')
        print(result['project'],len(contracts),'original method/path contracts PASS;',len(calls),'HTTP requests')
    summary={'status':'PASS','approval':'sim — explicit user confirmation after publication of all three plans',
             'checkpoint_commit':'6d6dfbc8004a37b4a0f26d52ba44fe14e5378493',
             'projects':results,'application_tests':sum(result['tests'] for result in results),
             'inventory_tests':5,'original_contracts_covered':covered,
             'limits':['Payment gateway and notifications are injected/simulated; no real charge or SMTP',
                       'No separate Claude CLI invocation; Codex followed SKILL.md phases',
                       'Checks run locally; no remote CI result claimed']}
    (ROOT/'reports/phase-3-validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print('PASS',summary['application_tests'],'application tests + 5 inventory tests;',covered,'original contracts')


if __name__=='__main__':main()
