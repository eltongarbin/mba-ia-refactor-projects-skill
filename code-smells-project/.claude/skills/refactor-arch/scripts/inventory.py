#!/usr/bin/env python3
"""Read-only project inventory; heuristic evidence, never an audit verdict."""
import argparse
import ast
from collections import Counter
import json
from pathlib import Path
import re

EXCLUDED = {'.git', '.claude', '.agents', '.venv', 'venv', 'node_modules',
            '__pycache__', 'dist', 'build', 'vendor', 'coverage', 'instance'}
LANGUAGES = {'.py': 'Python', '.js': 'JavaScript', '.ts': 'TypeScript',
             '.java': 'Java', '.cs': 'C#', '.go': 'Go', '.rb': 'Ruby', '.php': 'PHP'}
HTTP_METHODS = {'get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'all'}


def inventory(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Project directory does not exist')
    files, texts = [], {}
    for path in sorted(root.rglob('*')):
        rel = path.relative_to(root)
        if path.is_symlink() or any(part in EXCLUDED for part in rel.parts):
            continue
        # Reject paths traversing a symlink directory outside the target.
        if not path.resolve().is_relative_to(root):
            continue
        if path.is_file() and path.suffix in LANGUAGES:
            source = path.read_text(encoding='utf-8')
            texts[rel.as_posix()] = source
            files.append({'path': rel.as_posix(), 'language': LANGUAGES[path.suffix],
                          'lines': len(source.splitlines())})
    frameworks, routes, syntax_errors = [], [], []
    for name, source in texts.items():
        if name.endswith('.py'):
            try:
                tree = ast.parse(source, filename=name)
            except SyntaxError as error:
                syntax_errors.append({'file': name, 'line': error.lineno})
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    if node.module in {'flask', 'fastapi', 'django'}:
                        frameworks.append({'framework': node.module, 'file': name,
                                           'line': node.lineno})
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                attr = node.func.attr
                if attr not in HTTP_METHODS | {'route', 'add_url_rule'} or not node.args:
                    continue
                first = node.args[0]
                if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
                    continue
                if not first.value.startswith('/'):
                    continue
                methods = [attr.upper()] if attr in HTTP_METHODS else ['GET']
                for keyword in node.keywords:
                    if keyword.arg == 'methods':
                        try:
                            methods = ast.literal_eval(keyword.value)
                        except (ValueError, TypeError):
                            methods = ['UNKNOWN']
                routes.append({'file': name, 'line': node.lineno,
                               'path': first.value, 'methods': methods})
        else:
            for framework in ('express', '@nestjs/core'):
                match = re.search(r'''(?:require\(\s*|from\s*)['"]''' +
                                  re.escape(framework) + r'''['"]''', source)
                if match:
                    frameworks.append({'framework': framework, 'file': name,
                                       'line': source[:match.start()].count('\n') + 1})
            for match in re.finditer(r'''\b(?:app|router)\.(get|post|put|patch|delete|head|options|all)\(\s*['"]([^'"]+)['"]''', source):
                routes.append({'file': name, 'line': source[:match.start()].count('\n') + 1,
                               'path': match[2], 'methods': [match[1].upper()]})
    manifests = {}
    for filename in ('requirements.txt', 'pyproject.toml', 'package.json',
                     'go.mod', 'pom.xml', 'Gemfile', 'composer.json'):
        path = root / filename
        if path.is_file() and not path.is_symlink():
            manifests[filename] = path.read_text(encoding='utf-8')
    declared = {}
    if 'package.json' in manifests:
        package = json.loads(manifests['package.json'])
        declared.update(package.get('dependencies', {}))
    for line in manifests.get('requirements.txt', '').splitlines():
        if line.strip() and not line.startswith('#'):
            match = re.match(r'([\w-]+)\s*(.*)', line)
            if match:
                declared[match[1]] = match[2]
    locked = {}
    lock = root / 'package-lock.json'
    if lock.is_file() and not lock.is_symlink():
        data = json.loads(lock.read_text(encoding='utf-8'))
        for dep in declared:
            version = data.get('packages', {}).get('node_modules/' + dep, {}).get('version')
            if not version:
                version = data.get('dependencies', {}).get(dep, {}).get('version')
            if version:
                locked[dep] = version
    combined = '\n'.join(texts.values())
    tables = sorted(set(re.findall(r'CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(\w+)', combined, re.I)
                        + re.findall(r'''__tablename__\s*=\s*['"](\w+)''', combined)))
    return {'project': root.name, 'source_files': len(files),
            'physical_lines': sum(file['lines'] for file in files),
            'languages': dict(Counter(file['language'] for file in files)),
            'framework_evidence': frameworks, 'declared_dependencies': declared,
            'locked_dependencies': locked, 'installed_versions': 'NOT_EXECUTED',
            'tables': tables, 'files': files, 'route_candidates': routes,
            'syntax_errors': syntax_errors,
            'limits': ['Heuristic inventory; manual semantic analysis required',
                       'Routes may miss prefixes, dynamic registration and other frameworks',
                       'No application code imported or executed'],
            'excluded_directories': sorted(EXCLUDED)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', nargs='?', default='.')
    args = parser.parse_args()
    try:
        result = inventory(args.project)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
