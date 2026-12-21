"""Exercise real subprocess boundaries without touching any user or project settings."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

BRIDGE = Path(__file__).resolve().parents[1]/'windows/bridge.py'


class AssistantHooks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home/'测试 仓库'
        self.repo.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        LOCALAPPDATA=str(self.home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.data = self.home/'AgentGate/ReportsData'
        self.config = {'claude': self.home/'.claude/settings.json', 'cursor': self.home/'.cursor/hooks.json'}
        for p in self.config.values():
            p.parent.mkdir()
        self.code = self.repo/'test_amount.py'
        self.code.write_text('def test_amount(): assert amount == 10\n')
        for args in [('init','-q','--template='), ('add','.'), ('commit','-qm','initial')]:
            subprocess.run(['git','-c','user.name=Example','-c','user.email=example@example.invalid',*args],
                           cwd=self.repo, env=self.env, check=True, capture_output=True)

    def call(self, *args, payload=None, error=False):
        p = subprocess.run([sys.executable,'-ISB','-X','utf8',BRIDGE,*args], env=self.env, cwd=self.repo,
                           input=json.dumps(payload), encoding='utf-8', capture_output=True, timeout=15)
        self.assertEqual(p.returncode, int(error), p.stdout+p.stderr)
        return json.loads(p.stdout)

    def test_merge_preserves_user_changes_and_backup(self):
        for tool, path in self.config.items():
            event = 'Stop' if tool == 'claude' else 'stop'
            before = {'hooks': {event: [{'command':'existing'}]}, 'other': True}
            path.write_text(json.dumps(before))
            self.call('assistant', tool, 'connect', self.repo)
            self.assertTrue(self.call('assistant', tool, 'status')['installed'])
            installed = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(installed['hooks'][event]), 2)
            self.call('assistant', tool, 'connect', self.repo, error=True)
            installed['theme'] = 'light'
            path.write_text(json.dumps(installed))
            self.call('assistant', tool, 'disconnect')
            self.assertEqual(json.loads(path.read_text()), dict(before, theme='light'))
            self.assertTrue(any(json.loads(f.read_text()) == before for f in (self.data/'backups').glob(tool+'*')))

    def test_untrusted_settings_and_modified_command_not_overwritten(self):
        path = self.config['cursor']
        for bad in ('not-json','{"hooks":[],"hooks":{}}','{"version":2}', '{"hooks":{"stop":[{"command":"agentgate"}]}}'):
            path.write_text(bad)
            self.call('assistant','cursor','connect',self.repo,error=True)
            self.assertEqual(path.read_text(),bad)
        path.unlink()
        self.call('assistant','cursor','connect',self.repo)
        changed = path.read_text(encoding='utf-8').replace('--assistant','--assistant-edited')
        path.write_text(changed,encoding='utf-8')
        self.call('assistant','cursor','disconnect',error=True)
        self.assertEqual(path.read_text(encoding='utf-8'),changed)
        path.unlink()
        self.call('assistant','cursor','disconnect')
        self.assertFalse(path.exists())

    def test_sessions_reports_and_privacy(self):
        claude = dict(session_id='private-session', cwd=str(self.repo), prompt='sensitive-prompt')
        cursor = dict(conversation_id='private-session', generation_id='first', workspace_roots=[str(self.repo)])
        for tool in self.config:
            self.call('assistant',tool,'connect',self.repo)
        self.call('--assistant','claude','UserPromptSubmit',payload=claude)
        self.assertEqual(self.call('--assistant','cursor','beforeSubmitPrompt',payload=cursor), {'continue': True})
        self.code.write_text('def test_amount(): pass\n')
        for body in (dict(cursor, generation_id='other'),dict(cursor,workspace_roots=[str(self.home)]),
                     dict(cursor,workspace_roots=[str(self.repo),str(self.home)])):
            self.call('--assistant','cursor','stop',payload=body)
        self.assertFalse((self.data/'reports').exists())
        self.assertEqual(self.call('--assistant','cursor','stop',payload=cursor), {})
        msg = self.call('--assistant','claude','Stop',payload=claude)['systemMessage']
        self.assertNotIn(str(self.repo), msg)
        self.call('--assistant','claude','Stop',payload=claude)
        reports = list((self.data/'reports').glob('*.json'))
        self.assertEqual(len(reports),2)
        for path in reports:
            report = json.loads(path.read_text(encoding='utf-8'))
            self.assertIn('python.test.assertion', {i['rule'] for i in report['findings']})
        for f in self.data.rglob('*'):
            if f.is_file():
                for value in (b'sensitive-prompt',b'private-session'):
                    self.assertNotIn(value, f.read_bytes())

    def test_no_change_missing_start_and_other_workspace(self):
        body = dict(session_id='one', cwd=str(self.repo))
        self.call('assistant','claude','connect',self.repo)
        self.call('--assistant','claude','Stop',payload=body)
        self.call('--assistant','claude','UserPromptSubmit',payload=body)
        self.call('--assistant','claude','Stop',payload=body)
        self.call('--assistant','claude','UserPromptSubmit',payload=dict(body,cwd=str(self.home)))
        self.code.write_text('def test_amount(): pass\n')
        self.call('--assistant','claude','Stop',payload=body)
        self.assertFalse((self.data/'reports').exists())
        self.call('assistant','claude','disconnect')
        self.assertFalse(self.config['claude'].exists())
