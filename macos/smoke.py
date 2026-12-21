"""Exercise a relocated .app without inheriting any real Codex, Git or runtime configuration."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request


def verify(app, home):
    repo = home/'沙盒 仓库'
    repo.mkdir()
    command = app/'Contents/Resources/agentgate'
    cfg = home/'.codex/hooks.json'
    cfg.parent.mkdir()
    data = home/'.agentgate-desktop'
    link = home/'.local/bin/agentgate'
    env = dict(HOME=str(home), PATH='/usr/bin:/bin', LANG='en_US.UTF-8',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', AGENTGATE_NO_NOTIFY='1',
               AGENTGATE_CODEX_DIR=str(cfg.parent), AGENTGATE_HOME=str(data), AGENTGATE_BIN=str(link.parent))

    def call(*args, payload=None, code=0):
        p = subprocess.run(args, text=True, input=payload, capture_output=True, cwd=repo, env=env, timeout=30)
        assert p.returncode == code, (args[1:3],p.returncode,p.stderr[:500],p.stdout[:250])
        return p.stdout

    def desktop(*args, ok=True):
        answer = json.loads(call(command, 'desktop', *args, code=0 if ok else 1))
        assert answer['ok'] == ok, answer
        return answer

    def git(*args):
        return call('/usr/bin/git', *args)

    def event(name, **fields):
        body = dict(hook_event_name=name, session_id='sample', turn_id='1', cwd=str(repo), **fields)
        return json.loads(call(link,'--hook',name,payload=json.dumps(body)) or '{}')

    existing = {'hooks':{'Stop':[{'hooks':[{'type':'command','command':'echo preserved'}]}], 'PreToolUse':[]},'other':True}
    cfg.write_text(json.dumps(existing))
    assert desktop('status')['git'] and not desktop('status')['conflict']
    desktop('replay','--repo',repo,ok=False)
    git('init','-q'); git('config','user.name','Sample'); git('config','user.email','sample@example.invalid')
    code = repo/'Program.cs'
    original = 'class C {void Setup(){ services.AddSingleton<IOrder, Order>(); }}'
    code.write_text(original)
    git('add','.'); git('commit','-qm','initial')
    assert '至少两次' in desktop('replay','--repo',repo,ok=False)['message']
    code.write_text('class C {void Setup(){ }}')
    git('commit','-qam','remove registration')
    head = git('rev-parse','HEAD').strip()
    report = desktop('replay','--repo',repo)
    assert report['result']=='HIGH_RISK' and head.startswith(report['commit']), report
    assert any('Program.cs' in line for line in report['findings'])
    assert git('status','--porcelain') == '' and json.loads(cfg.read_text()) == existing
    with subprocess.Popen([command,'desktop','console'],stdout=subprocess.PIPE,env=env,cwd=home) as proc:
        try:
            addr = json.loads(proc.stdout.readline())['url']
            assert addr.startswith('http://127.0.0.1:')
            http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(addr+'reports',headers={'X-AgentGate':'dashboard'})
            with http.open(req,timeout=3) as response:
                assert json.load(response)[0]['result']=='HIGH_RISK'
        finally:
            proc.terminate(); proc.wait(timeout=5)
    link.parent.mkdir(parents=True); link.symlink_to(home/'existing')
    assert desktop('status')['conflict']
    desktop('install','--repo',repo,ok=False); desktop('uninstall',ok=False)
    assert link.is_symlink() and json.loads(cfg.read_text())==existing
    link.unlink()
    desktop('install','--repo',repo)
    assert desktop('status')['installed'] and link.resolve()==command
    desktop('install','--repo',repo,ok=False)
    call(link,'doctor')
    assert event('UserPromptSubmit').get('hookSpecificOutput')
    assert not event('PreToolUse',tool_name='apply_patch')
    code.write_text(original)
    event('PostToolUse',tool_name='apply_patch')
    summary = event('Stop')['systemMessage']
    assert 'HIGH_RISK' in summary and '未核对需求范围' in summary,summary
    assert not event('Stop')
    cfg_data=json.loads(cfg.read_text()); cfg_data['later']='keep'; cfg.write_text(json.dumps(cfg_data))
    desktop('uninstall')
    assert json.loads(cfg.read_text())==dict(existing,later='keep') and not link.is_symlink()
    assert not (cfg.parent/'skills/agentgate/SKILL.md').is_symlink() and not (data/'pilot.json').exists()
    assert len(list((data/'reports').glob('*.json'))) == 2 and code.read_text()==original
    cfg.unlink(); desktop('install','--repo',repo); desktop('uninstall'); assert not cfg.exists()
    cfg.write_text('invalid'); assert desktop('status')['conflict']; desktop('install','--repo',repo,ok=False)
    assert cfg.read_text()=='invalid'
    # Exercise bundled analyzers with only system tool paths, no project SDKs.
    samples = {
        'test_price.py': ('def test_price(): assert price == 123', 'def test_price(): pass'),
        'PriceTest.java': ('class PriceTest { @Test void f(){assertEquals(123, price);} }',
                           'class PriceTest { @Test void f(){} }'),
        'price.test.js': ('it("price", () => {})', 'it.skip("price", () => {})'),
        'price.ts': ('let price = 0', '// @ts-ignore\nlet price = 0'),
        'Program.cs': (original, 'class C {void Setup(){ }}'),
    }
    for index in (0, 1):
        for name, versions in samples.items():
            (repo/name).write_text(versions[index])
        git('add', '.'); git('commit','-qm', 'mixed sample ' + str(index))
    report = desktop('replay','--repo',repo)
    assert report['result']=='HIGH_RISK' and all(any(name in line for line in report['findings'])
                                              for name in samples), report
    assert all(word in report['coverage'] for word in ('Python AST','Java 词法','JavaScript 词法',
                                                        'TypeScript 词法','C# Roslyn')), report
    (repo/'app.go').write_text('package app')
    git('add','.'); git('commit','-qm','unknown source')
    incomplete = desktop('replay','--repo',repo)
    assert incomplete['result']=='INCOMPLETE' and '仅路径' in incomplete['coverage'], incomplete
    assert git('status','--porcelain')=='' and cfg.read_text()=='invalid'
    for tool, first, last, config in [('claude','UserPromptSubmit','Stop','.claude/settings.json'),
                                      ('cursor','beforeSubmitPrompt','stop','.cursor/hooks.json')]:
        path = home/config
        path.parent.mkdir()
        desktop('assistant',tool,'connect',repo)
        assert desktop('assistant',tool,'status')['installed']
        rules = json.loads(path.read_text())['hooks']
        def trigger(name):
            entry = rules[name][0]
            cmd = (entry['hooks'][0] if tool == 'claude' else entry)['command']
            obj = dict(hook_event_name=name, cwd=str(repo), session_id='session',
                       conversation_id='example', workspace_roots=[str(repo)], generation_id='one')
            return json.loads(call('/bin/sh', '-c', cmd, payload=json.dumps(obj)))
        before = set((data/'reports').glob('*.json'))
        code.write_text(original)
        git('commit','-qam','restore demo registration')
        trigger(first)
        code.write_text('class C {void Setup(){ }}')
        reply = trigger(last)
        assert 'followup_message' not in reply and 'Program.cs' not in str(reply)
        added = set((data/'reports').glob('*.json')) - before
        assert len(added)==1 and json.loads(added.pop().read_text())['result']=='HIGH_RISK'
        desktop('assistant',tool,'disconnect')
        assert not path.exists() and cfg.read_text()=='invalid'
        git('commit','-qam','remove demo registration')
    print('PASS: registered Claude Code and Cursor commands, injected events, local reports and disconnect')
    print('PASS: isolated Git, bundled Roslyn/Python/Java/JS/TS, unknown language, dashboard, conflict, Hooks, automatic baseline, safe removal')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        home=Path(folder).resolve()
        app=home/'测试 Applications/AgentGate.app'
        shutil.copytree(Path(sys.argv[1]).resolve(),app,symlinks=True)
        subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
        verify(app,home)
