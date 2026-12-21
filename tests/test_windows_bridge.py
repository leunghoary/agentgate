"""Run the desktop JSON protocol with disposable Git, app data and home directories."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, '-ISB', '-X', 'utf8', str(ROOT/'windows/bridge.py')]


class WindowsBridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home/'项目 & 示例'
        self.repo.mkdir()
        self.local = self.home/'本机 数据'
        self.local.mkdir()
        self.data = self.local/'AgentGate/ReportsData'
        self.env = dict(os.environ, LOCALAPPDATA=str(self.local), HOME=str(self.home),
                        USERPROFILE=str(self.home), AGENTGATE_HOME=str(self.home/'other'),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
                        DOTNET_CLI_HOME=str(self.home), DOTNET_NOLOGO='1')

    def call(self, *args, ok=True):
        proc = subprocess.run(COMMAND + list(args), env=self.env, cwd=self.repo, timeout=30,
                              capture_output=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr + proc.stdout[:500])
        self.assertEqual(len(proc.stdout.splitlines()), 1)
        response = json.loads(proc.stdout)
        self.assertEqual(response['ok'], ok, response)
        return response

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=Demo', '-c', 'user.email=demo@example.invalid', *args],
                       cwd=self.repo, env=self.env, capture_output=True, check=True, timeout=10)

    def test_demo_isolated_and_report_reachable_from_console(self):
        # Imported Git variables must not redirect the disposable repo or sign commits.
        self.env.update(GIT_DIR=str(self.home/'wrong'), GIT_WORK_TREE=str(self.repo),
                        GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='commit.gpgsign', GIT_CONFIG_VALUE_0='true')
        self.assertTrue(self.call('status')['git'])
        sample = self.call('demo')
        self.assertEqual(sample['result'], 'HIGH_RISK')
        self.assertIn('虚构示例', sample['message'])
        for method in ('Python AST', 'C# Roslyn', 'Java 词法', 'JavaScript 词法', 'TypeScript 词法'):
            self.assertIn(method, sample['coverage'])
        self.assertEqual(len(sample['findings']), 5)
        self.assertEqual(list(self.repo.iterdir()), [])
        self.assertFalse((self.home/'other').exists())
        self.assertFalse((self.home/'wrong').exists())
        self.assertTrue((self.data/'checks.sqlite3').is_file())
        report = json.loads(next((self.data/'reports').glob('*.json')).read_text(encoding='utf-8'))
        self.assertFalse(Path(report['repo']).exists())
        with subprocess.Popen(COMMAND + ['console'], env=self.env, cwd=self.repo,
                              stdout=subprocess.PIPE, encoding='utf-8') as server:
            try:
                first = json.loads(server.stdout.readline())
                self.assertTrue(first['ok'])
                self.assertTrue(first['url'].startswith('http://127.0.0.1:'))
                request = urllib.request.Request(first['url']+'reports', headers={'X-AgentGate': 'dashboard'})
                http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with http.open(first['url'], timeout=3) as response:
                    self.assertIn('const standalone = true;', response.read().decode())
                with http.open(request, timeout=3) as response:
                    row = json.load(response)[0]
                self.assertEqual(row['coverage']['summary'], sample['coverage'])
                self.assertEqual(row['id'], report['id'])
                self.assertNotIn(str(self.home), str(row))
            finally:
                server.terminate()
                server.wait(timeout=5)

    def test_replay_uses_commit_not_live_files(self):
        self.git('init', '-q', '--template=')
        source = self.repo/'test_金额.py'
        source.write_text('def test_price(): assert price == 123', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-qm', 'first')
        self.assertIn('至少两次', self.call('replay', self.repo, ok=False)['message'])
        source.write_text('def test_price(): pass', encoding='utf-8')
        self.git('commit', '-qam', 'second')
        source.write_text('def unfinished(', encoding='utf-8')
        report = self.call('replay', self.repo)
        self.assertEqual(report['result'], 'REVIEW')
        self.assertIn('test_金额.py:1', report['findings'][0])
        self.assertEqual(source.read_text(encoding='utf-8'), 'def unfinished(')
        sub = self.repo/'sub'
        sub.mkdir()
        self.assertIn('根目录', self.call('replay', sub, ok=False)['message'])
        self.assertFalse(self.call('replay', '.', ok=False)['ok'])
        self.assertFalse(self.call('install', ok=False)['ok'])

    def test_missing_git_and_malformed_command_do_not_create_data(self):
        self.env.update(PATH='', ProgramW6432='', ProgramFiles='')
        self.env['ProgramFiles(x86)'] = ''
        self.assertFalse(self.call('status')['git'])
        self.assertIn('Git for Windows', self.call('demo', ok=False)['message'])
        self.assertFalse(self.call('replay', ok=False)['ok'])
        self.assertFalse(self.data.exists())
