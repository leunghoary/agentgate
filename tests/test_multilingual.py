import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from agentgate import console, core, evidence, store


class MultiLanguageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()/'repo'
        self.repo.mkdir()
        home = self.repo.parent/'local'
        isolated = patch.multiple(store, HOME=home, DB=home/'checks.sqlite3')
        isolated.start()
        self.addCleanup(isolated.stop)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Example')
        self.git('config', 'user.email', 'example@example.invalid')
        self.commit({'test_price.py': 'def test_price():\n    assert price == 123\n',
                     'PriceTest.java': 'class PriceTest { @Test void price(){ assertEquals(123, price); }}',
                     'a.test.js': 'test("price", () => {expect(x).toBe(123)})'})

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        subprocess.run(['git', *args], cwd=self.repo, env=env, capture_output=True, check=True)

    def commit(self, files):
        for name, text in files.items():
            (self.repo/name).write_text(text)
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')

    def latest(self):
        return core.replay(self.repo, 'HEAD')

    def test_mixed_replay_uses_git_versions_dashboard_and_markdown(self):
        self.commit({'test_price.py': 'def test_price(): pass',
                     'PriceTest.java': 'class PriceTest { @Test void price(){} }',
                     'a.test.js': 'test.skip("hiddenFixtureName", () => {})',
                     'a.tsx': '// @ts-ignore\nlet price = 0;', 'guide.md': 'Usage'})
        (self.repo/'test_price.py').write_text('invalid local (((')
        r = self.latest()
        self.assertEqual(r['result'], 'REVIEW')
        self.assertTrue(r['complete'])
        self.assertEqual({f['rule'] for f in r['findings']}, {'python.test.assertion', 'java.test.assertion',
                         'javascript.test.assertion', 'javascript.test.skipped', 'typescript.type.ignore'})
        self.assertEqual(len(r['coverage']['files']), 5)
        self.assertIn('Python AST 1', r['coverage']['summary'])
        self.assertEqual(console.snapshot(store.DB)[0]['coverage'], r['coverage'])
        md = Path(r['report']).read_text()
        self.assertIn('Java 词法 1', md)
        self.assertNotIn('hiddenFixtureName', md + json.dumps(r))
        self.assertEqual(json.loads(Path(r['report']).with_suffix('.json').read_text()), r)

    def test_unknown_language_never_looks_clean(self):
        self.commit({'other.go': 'package example'})
        report = self.latest()
        self.assertEqual(report['result'], 'INCOMPLETE')
        self.assertEqual(report['coverage']['files'][0]['status'], 'path_only')
        self.assertFalse(report['complete'])

    def test_failing_parsers_do_not_hide_other_risks(self):
        self.commit({'Service.java': '@Transactional class Service {}'})
        self.commit({'Service.java': 'class Service {}', 'test_price.py': 'def bad(: pass',
                     'other.ts': 'function foo() {', 'package.json': '{', 'x.cs': 'class X {',
                     'secret.py': 'assert hiddenFixtureName'})
        r = self.latest()
        self.assertEqual(r['result'], 'HIGH_RISK')
        self.assertFalse(r['complete'])
        failed = {x['path'] for x in r['coverage']['files'] if x['status']=='incomplete'}
        self.assertEqual(failed, {'test_price.py', 'other.ts', 'package.json', 'x.cs', 'secret.py'})
        self.assertNotIn('hiddenFixtureName', str(r))

    def test_staging_error_cannot_be_masked_by_good_worktree(self):
        task = core.start(self.repo, 'review', ['**'], [], session='demo')
        file = self.repo/'test_price.py'
        file.write_text('def broken(')
        self.git('add', '.')
        file.write_text('def test_price(): pass')
        r = core.check(task)
        self.assertEqual(r['result'], 'INCOMPLETE')
        self.assertEqual(len(r['coverage']['files']), 1)
        self.assertEqual(r['coverage']['files'][0]['status'], 'incomplete')
        self.assertIn(('暂存区', 'incomplete.parse'), {(f['layer'], f['rule']) for f in r['findings']})
        self.assertNotIn('dotnet test', str(r['findings']))

    def test_dotnet_evidence_is_not_proof_for_python(self):
        task = core.start(self.repo, 'review', ['**'], [], session='demo')
        (self.repo/'a.py').write_text('price = 0')
        fp = core.fingerprint(task, core.snapshot(self.repo, task['base']))
        evidence.remember(task, 'test', dict(fresh=True, fingerprint=fp, exit_code=0, passed=1, failed=0, skipped=0))
        report = core.check(task)
        self.assertEqual(report['result'], 'REVIEW')
        self.assertEqual(report['findings'][0]['rule'], 'evidence.partial')

    def test_manifest_checks_and_no_source_execution(self):
        self.commit({'requirements.txt': 'example==8', 'package.json': '{"dependencies":{"example":"1"}}',
                     'pom.xml': '<project xmlns="urn:example"><dependencies><dependency><version>2</version></dependency></dependencies></project>',
                     'app.py': 'raise RuntimeError("never execute this")'})
        r = self.latest()
        self.assertEqual({f['rule'] for f in r['findings']}, {'npm.dependency','python.dependency','maven.dependency'})
        self.commit({'requirements.txt': '# comment\nexample==8', 'package.json': '{"name":"app", "dependencies":{"example":"1"}}'})
        self.assertEqual(self.latest()['result'], 'NO_FINDINGS')

    def test_path_only_documents_not_described_as_code(self):
        self.commit({'guide.md': 'usage'})
        r = self.latest()
        self.assertEqual(r['result'], 'REVIEW')
        self.assertEqual(r['coverage']['summary'], '仅路径 1')
