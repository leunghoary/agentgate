import argparse, json, sys, time
from .store import db, active, load_report, markdown, encode, prune
from .core import root, start, check, replay
from .integration import install,uninstall,doctor,process
from .evidence import run

def main():
    if sys.argv[1:2]==['--hook']:
        try:
            out=process(sys.argv[2],json.load(sys.stdin))
            if out: print(encode(out))
        except Exception: print(encode({'systemMessage':'AgentGate 未完成检查，请执行 agentgate doctor'}))
        return 0
    p=argparse.ArgumentParser(prog='agentgate'); subs=p.add_subparsers(required=True,dest='cmd')
    for name in ['doctor','install','uninstall','start','check','extend','finish','test','replay','report','history','feedback']:
        sub=subs.add_parser(name)
        if name in ['start','check','extend','finish','test','replay','install']:
            sub.add_argument('--repo',required=name=='install',default='.')
            sub.add_argument('--session')
        if name in ['start','extend']: sub.add_argument('--paths',nargs='+',required=True)
        if name=='start':
            sub.add_argument('--title',required=True); sub.add_argument('--exclude',nargs='*',default=[])
        if name=='extend': sub.add_argument('--reason',required=True)
        if name=='test': sub.add_argument('args',nargs=argparse.REMAINDER)
        if name=='replay': sub.add_argument('--commit',required=True)
        if name in ('report','feedback'): sub.add_argument('--id')
        if name=='feedback':
            sub.add_argument('issue'); sub.add_argument('verdict',choices=['valid','false-positive'])
        if name in ['report','check','replay','history']: sub.add_argument('--json',action='store_true')
    dashboard=subs.add_parser('console',help='启动只读本机控制台')
    dashboard.add_argument('--port',type=int,default=0)
    dashboard.add_argument('--no-open',action='store_true')
    subs.add_parser('demo',help='生成可独立分享的虚构演示 HTML')
    a=p.parse_args(); cmd=a.cmd
    if cmd in ('console','demo'):
        from .console import serve,export_demo
        if cmd=='demo': return export_demo()
        return serve(a.port,a.no_open)
    try:
        if cmd=='install': return install(a.repo)
        if cmd=='uninstall': return uninstall()
        if cmd=='doctor': return doctor()
        prune()
        if cmd=='start':
            t=start(a.repo,a.title,a.paths,a.exclude,a.session)
            print('任务',t['id'],'基线',t['base'],'开工前差异',len(t['baseline']),'项'); return 0
        if cmd=='history':
            with db() as c:
                rows=[dict(r) for r in c.execute("SELECT id, json_extract(body,'$.title') title,json_extract(body,'$.result') result,(select count(*) from feedback f where f.report=reports.id) feedback FROM reports ORDER BY created DESC LIMIT 30")]
            print(encode(rows) if a.json else '\n'.join(f"{r['id']} {r['result']} {r['title']} 反馈:{r['feedback']}" for r in rows)); return 0
        if cmd in ('report','feedback'):
            r=load_report(a.id)
            if not r: raise ValueError('未找到报告')
            if cmd=='feedback':
                if not any(f['id']==a.issue for f in r['findings']): raise ValueError('报告中没有这个问题编号')
                with db() as c: c.execute('INSERT OR REPLACE INTO feedback VALUES(?,?,?)',(r['id'],a.issue,a.verdict))
                print('已记录反馈，不影响规则判定'); return 0
        elif cmd=='replay': r=replay(a.repo,a.commit)
        else:
            tasks=active(root(a.repo),a.session)
            if len(tasks)!=1: raise ValueError('当前会话与 worktree 没有匹配任务；请先 start，检查未完成')
            t=tasks[0]
            if cmd=='extend':
                if not a.reason.strip(): raise ValueError('缺少范围扩展原因')
                t['extensions'].append(dict(paths=a.paths,reason=a.reason,time=time.time()))
                with db() as c: c.execute('UPDATE tasks SET body=? WHERE id=?',(encode(t),t['id']))
                print('已保留原始声明和扩展原因'); return 0
            if cmd=='test':
                e=run(t,a.args); print(encode(e)); return int(not e['fresh'] or e['exit_code']!=0 or not e.get('passed',1) or e.get('failed',0) or e.get('skipped',0))
            if cmd=='finish':
                with db() as c: c.execute('UPDATE tasks SET active=0 WHERE id=?',(t['id'],))
                print('结束任务，保留报告'); return 0
            r=check(t)
        print(encode(r) if a.json else markdown(r)+'\n'+r['report'])
        if cmd=='check': return {'HIGH_RISK':2,'INCOMPLETE':3,'REVIEW':1,'NO_FINDINGS':0}[r['result']]
        return int(not r['complete'])
    except Exception as exc:
        print('AgentGate 未完成：',exc,file=sys.stderr); return 3
