import json, os, shlex, sys, time, shutil
from pathlib import Path
from .store import ROOT, HOME, db, active, sid, atomic, encode, prune
from .core import common, check, DLL, root, start

CODEX=Path(os.environ.get('AGENTGATE_CODEX_DIR',os.environ.get('CODEX_HOME',Path.home()/'.codex')))
CONFIG=CODEX/'hooks.json'
SKILL=CODEX/'skills/agentgate/SKILL.md'
EXE=ROOT/'agentgate'
LINK=Path(os.environ.get('AGENTGATE_BIN',Path.home()/'.local/bin'))/'agentgate'
PILOT=HOME/'pilot.json'
EVENTS=['UserPromptSubmit','PreToolUse','PostToolUse','Stop']

def entry(ev):
    return {'hooks':[{'type':'command','command':shlex.quote(str(EXE))+' --hook '+ev,'timeout':60 if ev=='Stop' else 5}]}

def config():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {'hooks':{}}

def install(repo):
    prune(); repo=root(repo); data=config(); hooks=data.setdefault('hooks',{})
    if PILOT.exists() and json.loads(PILOT.read_text())['common']!=common(repo):
        raise ValueError('已接入其他仓库，请先卸载原接入')
    if not DLL.is_file() or not shutil.which('dotnet'): raise ValueError('先构建 Roslyn')
    if (LINK.exists() or LINK.is_symlink()) and (not LINK.is_symlink() or LINK.resolve()!=EXE): raise ValueError('命令名已占用')
    if SKILL.exists() and SKILL.read_bytes()!=(ROOT/'SKILL.md').read_bytes() and not SKILL.is_symlink(): raise ValueError('已有其他 Skill')
    if SKILL.is_symlink() and SKILL.resolve()!=ROOT/'SKILL.md': raise ValueError('已有其他 Skill 链接')
    if CONFIG.is_symlink(): raise ValueError('保留现有 hooks.json 链接，请人工合并')
    backup=CONFIG.with_name('hooks.json.agentgate-backup')
    if CONFIG.exists() and not backup.exists(): atomic(backup,CONFIG.read_text())
    for ev in EVENTS:
        items=hooks.setdefault(ev,[])
        if entry(ev) not in items: items.append(entry(ev))
    atomic(PILOT,encode({'common':common(repo),'repo':str(repo)}))
    for link,target in [(LINK,EXE),(SKILL,ROOT/'SKILL.md')]:
        link.parent.mkdir(parents=True,exist_ok=True)
        if not link.exists(): link.symlink_to(target)
    atomic(CONFIG,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print('已增量安装，请审核 Hook 命令并仅信任已检查的脚本。')
    if backup.exists(): print('首次备份：',backup)

def uninstall():
    if CONFIG.is_symlink(): raise ValueError('请人工检查配置链接')
    if not PILOT.is_file() or not LINK.is_symlink() or LINK.resolve()!=EXE:
        print('当前副本未接入，保留已有配置'); return
    data=config(); hooks=data.get('hooks',{})
    for ev in EVENTS:
        if entry(ev) in hooks.get(ev,[]):
            hooks[ev].remove(entry(ev))
            if not hooks[ev]: del hooks[ev]
    if CONFIG.exists(): atomic(CONFIG,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    for link,target in [(LINK,EXE),(SKILL,ROOT/'SKILL.md')]:
        if link.is_symlink() and link.resolve()==target: link.unlink()
    PILOT.unlink(missing_ok=True)
    print('已卸载本项目接入，保留本地报告')

def doctor():
    hooks=config().get('hooks',{}); checks={x:entry(x) in hooks.get(x,[]) for x in EVENTS}
    checks.update(launcher=LINK.resolve()==EXE,skill=SKILL.resolve()==ROOT/'SKILL.md',roslyn=DLL.exists() and bool(shutil.which('dotnet')),git=bool(shutil.which('git')),pilot=PILOT.exists() and common(json.loads(PILOT.read_text())['repo'])==json.loads(PILOT.read_text())['common'])
    print('AgentGate · Python',sys.version.split()[0], ' · 配置检查，不代表 Codex 已授权执行')
    for name,ok in checks.items(): print(name,'已就绪' if ok else '缺失')
    return int(not all(checks.values()))

def eligible(cwd,cfg):
    if not cwd: return False
    try: return common(cwd)==cfg['common']
    except (ValueError,OSError): return False

def process(event,p,*,notify=None):
    if not PILOT.exists() or p.get('stop_hook_active') or p.get('hook_event_name')!=event: return
    cfg=json.loads(PILOT.read_text()); cwd=p.get('cwd'); session=p.get('session_id'); turn=p.get('turn_id')
    if not session or not eligible(cwd,cfg): return
    turn=turn or 'current'
    key=sid(session); tid=sid(turn)
    if event=='UserPromptSubmit':
        prune()
        with db() as c:
            c.execute('INSERT OR REPLACE INTO events VALUES(?,?,?,?)',(key,tid,'prompt',time.time()))
        return {'hookSpecificOutput':{'hookEventName':event,'additionalContext':f'已接入仓库的编码任务请使用 agentgate Skill：选定实际 worktree 后首次写入前 agentgate start --session {shlex.quote(session)} --repo <目录> --title <简短任务名> --paths <范围>；已有同任务直接继续。提交、交付前 agentgate check --session {shlex.quote(session)} --repo <目录>。其他项目、只读任务忽略。'}}
    tasks=[t for t in active(session=session) if t['common']==cfg['common']]
    if event in ['PreToolUse','PostToolUse']:
        tool=p.get('tool_input') or {}
        if not isinstance(tool,dict): tool={'patch':str(tool)}
        work=Path(cwd)/(tool.get('workdir') or tool.get('cwd') or cwd)
        name=p.get('tool_name','').lower().replace('_','')
        command=str(tool.get('command') or tool.get('cmd') or '')
        patch=name in ('applypatch','write','edit') or (name in ('bash','execcommand','shell','shellcommand') and
            any(x in command for x in ['apply_patch','cat >','tee ','sed -i','python -c','python3 -c','perl -i',' >']))
        if not eligible(work,cfg): return
        targets={str(root(work))}
        selected={t['id'] for t in tasks if t['repo'] in targets}
        missing=patch and bool(targets-{t['repo'] for t in tasks})
        # Only the desktop onboarding opts in. Never infer a narrow scope from a prompt.
        if missing and event=='PreToolUse' and cfg.get('desktop')==str(EXE):
            try:
                task=start(work,'自动复查 · 未声明需求范围',['**'],[],session,automatic=True)
                selected.add(task['id']); missing=False
            except (OSError,ValueError):
                pass  # Preserve the normal missing-baseline warning.
        if not selected and not missing: return
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT action FROM events WHERE sid=? AND turn=?',(key,tid)).fetchone()
            actions=set(row[0].split(',')) if row else set()
            actions.update(selected)
            if missing: actions.add('unregistered')
            c.execute('INSERT OR REPLACE INTO events VALUES(?,?,?,?)',(key,tid,','.join(sorted(actions)),time.time()))
        if missing and event=='PreToolUse': return {'systemMessage':'AgentGate：尚未建立任务基线，无法确认改动归属。'}
        return
    if event=='Stop':
        lines=[]
        with db() as c:
            row=c.execute('SELECT action FROM events WHERE sid=? AND turn=?',(key,tid)).fetchone()
            c.execute('DELETE FROM events WHERE sid=? AND turn=?',(key,tid))
        actions=set(row[0].split(',')) if row else set()
        if 'unregistered' in actions: lines.append('写入前缺少基线，本轮不可确认完整性')
        actions.discard('prompt')
        here=str(root(cwd))
        tasks=[t for t in tasks if t['id'] in actions or (not actions and t['repo']==here)]
        for t in tasks:
            try:
                r=check(t)
                if t.get('automatic'):
                    lines.append('自动基线：仅复查变更，未核对需求范围')
                    with db() as c: c.execute('UPDATE tasks SET active=0 WHERE id=?',(t['id'],))
                if notify and r['result']=='HIGH_RISK': notify()
                lines.append(f"{r['id']} {r['result']} · {len(r['changed_files'])} 个文件 · {r['report']}")
                lines.append('静态覆盖：'+r['coverage']['summary'])
                lines.extend(f"[{x['level']}] {x['message'][:100]} {x.get('path','')}:{x.get('line','')}" for x in r['findings'][:4])
            except Exception: lines.append('检查未完成，请在任务 worktree 运行 agentgate check')
        if lines: return {'systemMessage':'AgentGate · '+ '\n'.join(lines)[:1600]}
