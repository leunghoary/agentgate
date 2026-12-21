import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from agentgate import store
from agentgate.core import start,check,replay,root
from agentgate import integration
from agentgate.integration import install,uninstall,EVENTS,entry,process
from agentgate.evidence import remember,read_trx

class GateTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
  home=Path(self.temp.name)/'home'; store.HOME=home; store.DB=home/'checks.sqlite3'
  repo=Path(self.temp.name)/'repo'; repo.mkdir(); self.repo=repo
  self.git('init','-q'); self.git('config','user.name','Test'); self.git('config','user.email','test@example.invalid')
  (repo/'src').mkdir(); (repo/'src/app.txt').write_text('base\n'); self.git('add','.'); self.git('commit','-qm','base')
 def git(self,*args): return subprocess.run(['git','-C',str(self.repo),*args],capture_output=True,check=True).stdout
 def task(self,paths=['src/**']): return start(self.repo,'test',paths,[],session='s1')
 def test_scope_and_preexisting_fingerprint(self):
  (self.repo/'src/old.txt').write_text('already here'); t=self.task()
  (self.repo/'src/new.txt').write_text('new'); r=check(t)
  self.assertIn('src/new.txt',r['changed_files']); self.assertNotIn('src/old.txt',r['changed_files'])
  self.assertFalse(any(x['rule']=='scope.outside' for x in r['findings']))
 def test_scope_escape(self):
  t=start(self.repo,'test',['src/allowed/**'],[],session='s2'); (self.repo/'src/app.txt').write_text('x')
  r=check(t); self.assertTrue(any(x['rule']=='scope.outside' for x in r['findings']))
 def test_missing_and_stale_test_evidence(self):
  from agentgate.core import snapshot,fingerprint
  t=self.task(); (self.repo/'src/app.txt').write_text('changed')
  r=check(t); self.assertTrue(any(x['rule']=='evidence.missing' for x in r['findings']))
  snap=snapshot(self.repo,t['base'])
  remember(t,'test',dict(fingerprint='obsolete',fresh=True,exit_code=0,passed=2,failed=0,skipped=0))
  r=check(t); self.assertTrue(any(x['rule']=='evidence.stale' for x in r['findings']))
 def test_replay_exact_commit_tree(self):
  (self.repo/'src/Module.cs').write_text('class X { void Configure(){ options.ReplaceDbContext(typeof(IFoo)); } }')
  self.git('add','.'); self.git('commit','-qm','add registration'); c=self.git('rev-parse','HEAD').decode().strip()
  # Current worktree differs from the historical commit. Replay must still inspect commit, not disk.
  (self.repo/'src/Module.cs').write_text('class X { void Configure(){ } }')
  r=replay(self.repo,c); self.assertTrue(any(f['level']=='H' and 'IFoo' in f['message'] for f in r['findings']))
 def test_trx_counts_pass_fail_skip(self):
  trx=Path(self.temp.name)/'a.trx'; trx.write_text('<TestRun><Results><UnitTestResult outcome="Passed"/><UnitTestResult outcome="Failed"/><UnitTestResult outcome="NotExecuted"/></Results></TestRun>')
  self.assertEqual(read_trx([trx]),{'passed':1,'failed':1,'skipped':1})
 def test_codex_hook_lifecycle_reminds_warns_and_checks(self):
  old=integration.PILOT; integration.PILOT=store.HOME/'pilot.json'
  try:
   integration.PILOT.parent.mkdir(parents=True,exist_ok=True); integration.PILOT.write_text(json.dumps({'common':__import__('agentgate.core',fromlist=['common']).common(self.repo),'repo':str(self.repo)}))
   reminder=process('UserPromptSubmit',{'hook_event_name':'UserPromptSubmit','cwd':str(self.repo),'prompt':'调整示例服务','session_id':'codex-session','turn_id':'turn1'})
   self.assertEqual(reminder['hookSpecificOutput']['hookEventName'],'UserPromptSubmit')
   warning=process('PreToolUse',{'hook_event_name':'PreToolUse','cwd':str(self.repo),'session_id':'unregistered','turn_id':'turn2','tool_name':'Bash','tool_input':{'command':'cat > src/app.txt'}})
   self.assertIn('systemMessage',warning)
   start(self.repo,'hook task',['src/**'],[],session='codex-session')
   result=process('Stop',{'hook_event_name':'Stop','cwd':str(self.repo),'prompt':'调整示例服务','session_id':'codex-session','turn_id':'turn1','stop_hook_active':False})
   self.assertIn('systemMessage',result)
  finally: integration.PILOT=old
 def test_install_uninstall_preserves_existing_hooks(self):
  codex=Path(self.temp.name)/'codex'; codex.mkdir()
  oldenv=os.environ.pop('AGENTGATE_CODEX_DIR',None); oldbin=os.environ.pop('AGENTGATE_BIN',None)
  prev=(integration.CODEX,integration.CONFIG,integration.SKILL,integration.LINK,integration.PILOT)
  integration.CODEX=codex; integration.CONFIG=codex/'hooks.json'; integration.SKILL=codex/'skills/agentgate/SKILL.md'; integration.LINK=Path(self.temp.name)/'bin/agentgate'; integration.PILOT=store.HOME/'pilot.json'
  try:
   integration.CONFIG.write_text(json.dumps({'hooks':{'PreToolUse':[{'matcher':'Bash','hooks':[{'type':'command','command':'keep'}]}]}}))
   install(self.repo); raw=integration.CONFIG.read_text(); self.assertIn('keep',raw)
   data=json.loads(raw); self.assertTrue(all(entry(ev) in data['hooks'][ev] for ev in EVENTS))
   uninstall(); raw=integration.CONFIG.read_text(); self.assertIn('keep',raw)
   self.assertFalse(any(entry(ev) in json.loads(raw)['hooks'].get(ev,[]) for ev in EVENTS))
  finally:
   integration.CODEX,integration.CONFIG,integration.SKILL,integration.LINK,integration.PILOT=prev
   if oldenv is not None: os.environ['AGENTGATE_CODEX_DIR']=oldenv
   if oldbin is not None: os.environ['AGENTGATE_BIN']=oldbin
if __name__=='__main__': unittest.main(verbosity=2)
