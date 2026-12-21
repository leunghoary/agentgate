import json, os, subprocess, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class LocalFlow(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.parent=Path(temp.name).resolve(); self.repo=self.parent/'sample-project'; self.wt=self.parent/'linked tree'
        self.env={**os.environ,'AGENTGATE_HOME':str(self.parent/'data'),'AGENTGATE_CODEX_DIR':str(self.parent/'codex'),'AGENTGATE_BIN':str(self.parent/'bin'),'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1'}
        self.repo.mkdir(); self.git('init','-q'); self.git('config','user.name','local'); self.git('config','user.email','local@example.invalid')
        (self.repo/'keep.txt').write_text('old'); self.git('add','.');self.git('commit','-qm','seed');self.git('worktree','add','--detach','-q',str(self.wt))
        self.config=self.parent/'codex/hooks.json'; self.config.parent.mkdir()
        self.before={'hooks':{'PreToolUse':[{'hooks':[{'command':'echo existing','type':'command'}]}]}}
        self.config.write_text(json.dumps(self.before)); self.cli('install','--repo',self.repo);self.cli('install','--repo',self.repo)
        self.assertEqual(len(json.loads(self.config.read_text())['hooks']['PreToolUse']),2)
    def git(self,*args): subprocess.run(['git','-C',str(self.repo),*args],env=self.env,check=True,capture_output=True)
    def cli(self,*args,code=0,data=None):
        r=subprocess.run([str(ROOT/'agentgate'),*map(str,args)],env=self.env,cwd=self.parent,input=data,capture_output=True,text=True)
        self.assertEqual(r.returncode,code,r.stderr+r.stdout[:350]);return r.stdout
    def event(self,event,turn='1',**fields):
        data=dict(session_id='team',turn_id=turn,hook_event_name=event,cwd=str(fields.pop('cwd',self.repo)),**fields)
        return json.loads(self.cli('--hook',event,data=json.dumps(data)) or '{}')
    def start(self,repo,title):self.cli('start','--session','team','--repo',repo,'--title',title,'--paths','src/**')
    def test_only_registered_repository_is_eligible(self):
        other=self.parent/'other'
        other.mkdir()
        subprocess.run(['git','init','-q',str(other)],check=True,env=self.env)
        config=self.config.read_bytes()
        self.cli('install','--repo',other,code=3)
        self.cli('install',code=2)
        self.assertEqual(config,self.config.read_bytes())
        for cwd in (other,self.parent):
            self.assertEqual(self.event('UserPromptSubmit',cwd=cwd,prompt=self.repo.name),{})
            self.assertEqual(self.event('Stop',cwd=cwd),{})
        self.assertEqual(self.event('PreToolUse',tool_name='write',tool_input={'workdir':str(other)}),{})
        self.assertIn('team',str(self.event('UserPromptSubmit',cwd=self.wt,prompt='review changes')))
    def test_selects_linked_worktree_and_preserves_hooks(self):
        self.assertIn('team',str(self.event('UserPromptSubmit',prompt='修改示例服务')))
        self.start(self.repo,'A'); fields=dict(tool_name='exec_command',tool_input={'cmd':'cat > file','workdir':str(self.wt)})
        self.assertIn('尚未建立',str(self.event('PreToolUse',**fields))); self.assertIn('缺少基线',str(self.event('Stop')))
        self.start(self.wt,'B'); self.event('PreToolUse','2',**fields); (self.wt/'keep.txt').unlink();self.event('PostToolUse','2',**fields)
        stop=self.event('Stop','2')['systemMessage']; self.assertIn('REVIEW',stop);self.assertIn('缺少可核对',stop)
        history=json.loads(self.cli('history','--json')); self.assertEqual([r['title'] for r in history],['B'])
        data=json.loads(self.cli('report','--id',history[0]['id'],'--json'));self.assertEqual(data['changed_files'],['keep.txt']); self.assertIn('超出',Path(data['report']).read_text())
        self.cli('feedback','--id',data['id'],data['findings'][0]['id'],'valid'); self.assertEqual(json.loads(self.cli('history','--json'))[0]['feedback'],1)
        self.cli('extend','--repo',self.wt,'--session','team','--paths','keep.txt','--reason','补充删除范围')
        again=json.loads(self.cli('check','--repo',self.wt,'--session','team','--json',code=1));self.assertTrue(again['delta']['已解决']); self.assertEqual(again['scope'],data['scope'])
        self.cli('check','--repo',self.wt,'--session','someone_else',code=3)
        self.cli('uninstall');self.cli('uninstall');self.assertEqual(json.loads(self.config.read_text()),self.before)
    def test_staged_reverse_and_committed_high_risk_do_not_log_arguments(self):
        self.start(self.repo,'staged');path=self.repo/'Program.cs';path.write_text('class X {void Init(){ services.AddSingleton("do-not-log-this"); }}');self.git('add','Program.cs');path.unlink()
        for layer in ['暂存区','已提交']:
            r=json.loads(self.cli('check','--repo',self.repo,'--session','team','--json',code=2))
            self.assertTrue(any(f['level']=='H' and f['layer']==layer for f in r['findings']));self.assertNotIn('do-not-log-this',str(r)+Path(r['report']).read_text())
            if layer=='暂存区':self.git('commit','-qm','staged')
    def test_assertion_and_formatting(self):
        module=self.repo/'Program.cs';module.write_text('class X{void M(){s.AddScoped<A,B>();}}'); test=self.repo/'Tests.cs';test.write_text('class X{[Fact] void M(){Assert.True(true);}}');self.git('add','.');self.git('commit','-qm','init')
        self.start(self.repo,'changes');module.write_text('class X{void M(){s.AddScoped<A, /* note */ B>();}}');test.write_text('class X{[Fact][Ignore] void M(){Assert.True(true); Assert.False(false);}}')
        r=json.loads(self.cli('check','--repo',self.repo,'--session','team','--json',code=1));rules=[f['rule'] for f in r['findings']];self.assertEqual(rules.count('dotnet.test.constant'),1);self.assertIn('dotnet.test.skipped',rules);self.assertNotIn('dotnet.global_behavior',rules)

    def test_real_offline_xunit(self):
        if os.environ.get('AGENTGATE_TEST_XUNIT')!='1':
            self.skipTest('Optional: pre-cache xUnit packages and set AGENTGATE_TEST_XUNIT=1')
        project=self.repo/'Local.Tests.csproj'
        project.write_text("""<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><IsTestProject>true</IsTestProject></PropertyGroup><ItemGroup><PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.11.1"/><PackageReference Include="xunit" Version="2.9.2"/><PackageReference Include="xunit.runner.visualstudio" Version="2.8.2"/></ItemGroup></Project>""")
        (self.repo/'.gitignore').write_text('bin/\nobj/\nTestResults/\n')
        self.env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1')
        restore=subprocess.run(['dotnet','restore',str(project),'--configfile',str(ROOT/'NuGet.Config'),'-p:NuGetAudit=false'],cwd=self.repo,env=self.env,capture_output=True,text=True)
        self.assertEqual(restore.returncode,0,restore.stdout[-900:])
        self.git('add','.');self.git('commit','-qm','seed test project');self.start(self.repo,'offline-test')
        args=['--repo',self.repo,'--session','team'];case=self.repo/'src/Checks.cs';case.parent.mkdir(exist_ok=True)
        case.write_text('using Xunit; public class Checks {[Fact] public void Pass(){ Assert.Equal(2,1+1); }}')
        passed=json.loads(self.cli('test',*args,'--','dotnet','test',project,'--no-restore'));self.assertEqual(passed['passed'],1)
        self.assertEqual(json.loads(self.cli('check',*args,'--json'))['result'],'NO_FINDINGS')
        case.write_text('using Xunit; public class Checks { [Fact] public void Pass(){} [Fact] public void Fail(){Assert.Equal(2,3);} [Fact(Skip="offline")] public void Skip(){} }')
        stale=json.loads(self.cli('check',*args,'--json',code=1));self.assertIn('evidence.stale',[f['rule'] for f in stale['findings']])
        result=json.loads(self.cli('test',*args,'--','dotnet','test',project,'--no-restore',code=1))
        self.assertEqual([result[x] for x in ('passed','failed','skipped')],[1,1,1]);self.assertNotEqual(result['exit_code'],0)
        self.assertIn('evidence.unverified',[f['rule'] for f in json.loads(self.cli('check',*args,'--json',code=1))['findings']])
