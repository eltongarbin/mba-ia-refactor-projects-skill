import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'code-smells-project/.claude/skills/refactor-arch/scripts/inventory.py'
spec = importlib.util.spec_from_file_location('inventory', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class InventoryTests(unittest.TestCase):
    def test_flask_inventory_is_read_only_and_does_not_execute_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'app.py').write_text("from flask import Flask\napp = Flask(__name__)\n@app.route('/items', methods=['GET', 'POST'])\ndef items(): pass\nraise RuntimeError('MUST NOT EXECUTE')\n")
            (root / 'requirements.txt').write_text('Flask==3.1.1\n')
            (root / 'node_modules').mkdir()
            (root / 'node_modules/ignored.js').write_text('x')
            (root / '.claude').mkdir()
            (root / '.claude/ignored.py').write_text('x')
            before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            result = module.inventory(root)
            after = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            self.assertEqual(before, after)
            self.assertEqual(result['source_files'], 1)
            self.assertEqual(result['declared_dependencies']['Flask'], '==3.1.1')
            self.assertEqual(result['framework_evidence'][0]['framework'], 'flask')
            self.assertEqual(result['route_candidates'][0]['methods'], ['GET', 'POST'])
            self.assertEqual(result['route_candidates'][0]['line'], 3)

    def test_node_distinguishes_declared_and_locked_versions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'app.js').write_text("const express = require('express');\napp.post('/checkout', handler);\n")
            (root / 'package.json').write_text(json.dumps({'dependencies': {'express': '^4.18.2'}}))
            (root / 'package-lock.json').write_text(json.dumps({'packages': {'node_modules/express': {'version': '4.22.1'}}}))
            result = module.inventory(root)
            self.assertEqual(result['locked_dependencies']['express'], '4.22.1')
            self.assertEqual(result['installed_versions'], 'NOT_EXECUTED')
            self.assertEqual(result['route_candidates'][0]['path'], '/checkout')

    def test_unknown_framework_stays_unknown_and_syntax_error_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'broken.py').write_text('def broken(:')
            (root / 'Main.java').write_text('class Main {}')
            result = module.inventory(root)
            self.assertEqual(result['framework_evidence'], [])
            self.assertEqual(result['languages'], {'Java': 1, 'Python': 1})
            self.assertEqual(result['syntax_errors'], [{'file': 'broken.py', 'line': 1}])

    def test_symlink_does_not_include_external_source(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as external:
            root = Path(temp)
            target = Path(external) / 'secret.py'
            target.write_text('raise RuntimeError()')
            (root / 'alias.py').symlink_to(target)
            (root / 'external').symlink_to(Path(external), target_is_directory=True)
            self.assertEqual(module.inventory(root)['source_files'], 0)

    def test_all_three_saved_inventories_match_immutable_baseline(self):
        import subprocess
        for number, project in enumerate(('code-smells-project', 'ecommerce-api-legacy', 'task-manager-api'), 1):
            with self.subTest(project=project), tempfile.TemporaryDirectory() as temp:
                expected = json.loads((ROOT / f'reports/inventory-project-{number}.json').read_text())
                baseline = Path(temp) / project
                baseline.mkdir()
                paths = [file['path'] for file in expected['files']]
                paths += ['requirements.txt'] if number != 2 else ['package.json', 'package-lock.json']
                for name in paths:
                    content = subprocess.check_output(['git', '-C', str(ROOT), 'show',
                        f'6d1ce6248c3e956801010a89d8bdaab48029bf30:{project}/{name}'])
                    target = baseline / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                self.assertEqual(module.inventory(baseline), expected)


if __name__ == '__main__':
    unittest.main()
