import os, json, sqlite3, time, hashlib, tempfile, uuid
from pathlib import Path
from contextlib import contextmanager, closing

ROOT = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get('AGENTGATE_HOME', Path.home()/'.agentgate-community')).resolve()
DB = HOME/'checks.sqlite3'
RULES = json.loads((ROOT/'rules.yaml').read_text())

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True)

def atomic(path, text):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
        f.write(text)
    os.replace(f.name,path)

@contextmanager
def db():
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    with closing(sqlite3.connect(DB,timeout=3)) as c, c:
        c.row_factory=sqlite3.Row
        c.executescript('''
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,sid TEXT,repo TEXT,created REAL,body TEXT,active INT);
        CREATE UNIQUE INDEX IF NOT EXISTS owner ON tasks(repo) WHERE active=1;
        CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,task TEXT,created REAL,body TEXT);
        CREATE TABLE IF NOT EXISTS evidence(task TEXT,kind TEXT,body TEXT,PRIMARY KEY(task,kind));
        CREATE TABLE IF NOT EXISTS feedback(report TEXT,issue TEXT,verdict TEXT,PRIMARY KEY(report,issue));
        CREATE TABLE IF NOT EXISTS events(sid TEXT,turn TEXT,action TEXT,at REAL,PRIMARY KEY(sid,turn));
        ''')
        yield c

def prune():
    cutoff=time.time()-30*86400
    with db() as c:
        old=c.execute('SELECT id FROM reports WHERE created<?',(cutoff,)).fetchall()
        for row in old:
            for suffix in ['.md','.json']:
                (HOME/'reports'/(row['id']+suffix)).unlink(missing_ok=True)
        c.execute('DELETE FROM reports WHERE created<?',(cutoff,))
        c.execute('DELETE FROM tasks WHERE created<?',(cutoff,))
        c.execute('DELETE FROM evidence WHERE task NOT IN (SELECT id FROM tasks)')
        c.execute('DELETE FROM feedback WHERE report NOT IN (SELECT id FROM reports)')
        c.execute('DELETE FROM events WHERE at<?',(time.time()-86400,))

def sid(value=None):
    return digest((value or os.environ.get('CODEX_THREAD_ID') or 'manual').encode())[:24]

def active(repo=None,session=None):
    sql='SELECT body FROM tasks WHERE active=1 AND sid=?'; params=[sid(session)]
    if repo:
        sql+=' AND repo=?'; params.append(str(repo))
    with db() as c:
        return [json.loads(r['body']) for r in c.execute(sql,params)]

def load_report(rid=None,task=None):
    column,value=('id',rid) if rid else ('task',task)
    with db() as c:
        row=c.execute('SELECT body FROM reports '+('WHERE '+column+'=? ' if value else '')+'ORDER BY created DESC LIMIT 1',(value,) if value else ()).fetchone()
    return json.loads(row[0]) if row else None

def markdown(r):
    lines=['# AgentGate · '+r['title'],'',f"**{r['result']}** · {r['checked_at']} · {len(r['changed_files'])} 个文件",'',
        '编号：'+r['id'],'基线：'+r['base'],'检查范围：'+r['mode'],
        '静态覆盖：'+r.get('coverage',{}).get('summary','旧报告未记录')+'（不代表已执行测试）',
        '原始范围：'+encode(r['scope']),'扩展记录：'+encode(r['extensions']),
        '验证证据：'+encode(r['evidence']), '问题变化：'+encode(r['delta']), '', '## 风险与建议','']
    for f in r['findings']:
        pos=f.get('path','')+(':'+str(f['line']) if f.get('line') else '')
        lines.extend([f"- **{f['level']}** `{f['id']}` {f['message']} `{pos}`（{f.get('layer','工作区')}）",'  '+f['advice']])
    if not r['findings']: lines.append('已配置规则未命中；不代表业务验收通过。')
    labels={x['path']:x['language']+' · '+x['method'] for x in r.get('coverage',{}).get('files',[])}
    lines+=['','## 实际变更','']+['- `'+x+'` '+labels.get(x,'') for x in r['changed_files']]
    return '\n'.join(lines)+'\n'

def save(t,files,findings,evidence,mode,coverage):
    if files and not findings and not any(x['status']=='checked' for x in coverage['files']):
        findings=[dict(level='M',rule='coverage.path_only',path='',message='仅检查路径，没有分析文件内容',
                       advice='请人工确认这些变更',layer='覆盖范围')]
    prior=load_report(task=t['id'])
    issues={}
    for item in findings:
        key=digest(encode([item.get(x) for x in ['path','rule','message','layer','line']]).encode())[:12]
        issues[key]=dict(item,id=key)
    prev={f['id'] for f in prior['findings']} if prior else set()
    now=set(issues)
    delta={'新增':sorted(now-prev),'已解决':sorted(prev-now),'仍存在':sorted(now&prev)}
    complete=not any(f['rule'].startswith('incomplete.') or f['rule']=='analysis.incomplete' for f in findings)
    result='HIGH_RISK' if any(f['level']=='H' for f in findings) else ('INCOMPLETE' if not complete else 'REVIEW' if findings else 'NO_FINDINGS')
    rid=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]
    dest=HOME/'reports'/rid
    r=dict(id=rid,task_id=t['id'],title=t['title'],repo=t['repo'],base=t['base'],scope=t['scope'],extensions=t.get('extensions',[]),mode=mode,coverage=coverage,checked_at=time.strftime('%F %T'),changed_files=sorted(files),findings=sorted(issues.values(),key=lambda f:f['level']),complete=complete,evidence=evidence,result=result,delta=delta,report=str(dest)+'.md')
    atomic(dest.with_suffix('.json'),json.dumps(r,ensure_ascii=False,indent=2))
    atomic(dest.with_suffix('.md'),markdown(r))
    with db() as c:
        c.execute('INSERT INTO reports VALUES(?,?,?,?)',(rid,t['id'],time.time(),encode(r)))
    return r
