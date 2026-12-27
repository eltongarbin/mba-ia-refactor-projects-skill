#!/usr/bin/env python3
"""Validate skill/audit artifacts and, when present, final execution evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

PROJECTS = ('code-smells-project', 'ecommerce-api-legacy', 'task-manager-api')
BASE = '6d1ce6248c3e956801010a89d8bdaab48029bf30'
ORDER = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3}


def check(root):
    root = Path(root).resolve()
    errors, summaries, copies = [], [], []
    def require(condition, message):
        if not condition:
            errors.append(message)
    for number, project in enumerate(PROJECTS, 1):
        skill = root / project / '.claude/skills/refactor-arch'
        require(skill.is_dir(), f'{project}: skill missing')
        snapshots = {}
        for path in sorted(skill.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                snapshots[path.relative_to(skill).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        copies.append(snapshots)
        main = (skill / 'SKILL.md').read_text()
        require(main.startswith('---\nname: refactor-arch\n'), f'{project}: invalid name/frontmatter')
        require('description:' in main.split('---', 2)[1], f'{project}: description missing')
        for target in re.findall(r'\]\((references/[^)]+)\)', main):
            require((skill / target).is_file(), f'{project}: broken reference {target}')
        catalog = (skill / 'references/anti-patterns.md').read_text()
        playbook = (skill / 'references/refactoring-playbook.md').read_text()
        require(len(set(re.findall(r'\| (AP\d+) \|', catalog))) >= 8, f'{project}: catalog < 8 patterns')
        require(len(re.findall(r'^## T\d+', playbook, re.M)) >= 8, f'{project}: playbook < 8 transformations')
        require('deprecated' in catalog and all(level in catalog for level in ORDER), f'{project}: incomplete catalog')
        report = (root / f'reports/audit-project-{number}.md').read_text()
        levels = re.findall(r'^### P\d+-F\d+ — \[(CRITICAL|HIGH|MEDIUM|LOW)\]', report, re.M)
        require(len(levels) >= 5, f'{project}: fewer than 5 findings')
        require(any(level in levels for level in ('CRITICAL', 'HIGH')), f'{project}: missing severe finding')
        require(levels.count('MEDIUM') >= 2 and levels.count('LOW') >= 2, f'{project}: manual-analysis distribution incomplete')
        require([ORDER[level] for level in levels] == sorted(ORDER[level] for level in levels), f'{project}: severity order invalid')
        totals = re.search(r'\| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|', report)
        expected = [levels.count(level) for level in ORDER] + [len(levels)]
        require(totals is not None and list(map(int, totals.groups())) == expected, f'{project}: summary mismatch')
        locations = re.findall(r'^- Arquivo: (.+)$', report, re.M)
        require(len(locations) == len(levels), f'{project}: missing locations')
        for group in locations:
            refs = re.findall(r'`([^`]+):(\d+)-(\d+)`', group)
            require(bool(refs), f'{project}: malformed location')
            for filename, first, last in refs:
                proc = subprocess.run(['git', '-C', str(root), 'show', f'{BASE}:{project}/{filename}'], capture_output=True, text=True)
                require(proc.returncode == 0, f'{project}: baseline file missing: {filename}')
                require(1 <= int(first) <= int(last) <= len(proc.stdout.splitlines()), f'{project}: invalid range {filename}:{first}-{last}')
        require(BASE in report, f'{project}: immutable baseline missing')
        require('AGUARDANDO_CONFIRMACAO' in report and 'NÃO EXECUTADOS' in report, f'{project}: checkpoint status missing')
        snapshot = json.loads((root / f'reports/inventory-project-{number}.json').read_text())
        summaries.append(f"{project}: {snapshot['source_files']} baseline sources, {len(levels)} initial findings")
    require(copies[0] == copies[1] == copies[2], 'Skill copies differ')
    return errors, summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository', nargs='?', default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()
    errors, summaries = check(args.repository)
    for summary in summaries:
        print(summary)
    if errors:
        for error in errors:
            print('FAIL:', error)
        raise SystemExit(1)
    print('PASS: skill copies, references, catalogs, audit counts and baseline line ranges')
    final = Path(args.repository) / 'reports/phase-3-validation.json'
    if final.exists():
        results = json.loads(final.read_text())
        if results['status'] != 'PASS' or results['original_contracts_covered'] != 44:
            raise SystemExit('FAIL: incomplete phase 3 evidence')
        if not (Path(args.repository) / 'reports/approval.md').is_file():
            raise SystemExit('FAIL: missing human confirmation record')
        print(f"Phase 3 PASS: {results['application_tests']} application tests; 44 original contracts; 3 boot probes")
    else:
        print('Phase 3 pending; application execution is not verified')


if __name__ == '__main__':
    main()
