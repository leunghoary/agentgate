import os, shutil, subprocess, json, fnmatch, re, time, uuid, stat
from pathlib import Path
from xml.etree import ElementTree as ET
from . import languages
from .store import ROOT, RULES, active, db, digest, encode, prune, save, sid

DLL=ROOT/'roslyn/bin/Release/net8.0/AgentGate.Roslyn.dll'
LIMIT=2*1024*1024

def tool(name, *args, **kwargs):
    if os.name == 'nt':
        exe = shutil.which(name + '.exe', path=os.environ.get('PATH', ''))
        if not exe or not os.path.isabs(exe):
            raise FileNotFoundError(name)
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    else:
        exe = name
    return subprocess.run([exe, *args], **kwargs)

def git(repo,*args,check=True):
    p=tool('git','--no-optional-locks','-C',str(repo),*args,capture_output=True,timeout=12,
        env={**os.environ,'GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'})
    if check and p.returncode: raise ValueError('Git '+args[0]+' 失败，无法核对基线或目录')
    return p.stdout

def root(path):
    return Path(git(path,'rev-parse','--show-toplevel').decode().strip()).resolve()

def common(path):
    return str(Path(git(path,'rev-parse','--path-format=absolute','--git-common-dir').decode().strip()).resolve())

def rev(repo,ref='HEAD'):
    return git(repo,'rev-parse','--verify','--end-of-options',ref+'^{commit}').decode().strip()

def split(raw):
    return set(raw.decode().rstrip('\0').split('\0')) if raw else set()

def diff(repo,*args):
    return split(git(repo,'diff','--no-ext-diff','--no-textconv','--no-renames','--name-only','-z',*args,'--'))

def private(path):
    return any(re.search(r'(^\.env|credential|secret|password|^appsettings|^id_rsa|\.(pfx|pem|key|p12|env)$)',s,re.I) for s in Path(path).parts)

def local(repo,name):
    p=repo/name
    if private(name) or p.is_symlink() or not p.resolve().is_relative_to(repo): return None
    try:
        st=p.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_size>LIMIT: return None
        return p.read_bytes()
    except FileNotFoundError: return b''

def blobs(repo,ref,paths):
    names=sorted(x for x in paths if not private(x) and '\n' not in x and '\r' not in x)
    if not names: return {}
    req=''.join(f'{ref}:{x}\n' for x in names).encode()
    def call(flag):
        p=tool('git','--no-optional-locks','-C',str(repo),'cat-file',flag,input=req,capture_output=True,timeout=15,env={**os.environ,'GIT_NO_LAZY_FETCH':'1'})
        if p.returncode: raise ValueError('无法读取 Git 对象')
        return p.stdout
    entries=call('--batch-check').splitlines()
    if len(entries)!=len(names): raise ValueError('Git 对象数量不一致')
    data={}; wanted=[]; total=0
    for name,row in zip(names,entries):
        if row.endswith(b' missing'): data[name]=b''; continue
        _,kind,size=row.split(); total+=int(size)
        if kind==b'blob' and int(size)<=LIMIT and total<=32*LIMIT: wanted.append(name)
    if wanted:
        req=''.join(f'{ref}:{x}\n' for x in wanted).encode(); raw=call('--batch'); offset=0
        for name in wanted:
            end=raw.index(b'\n',offset); _,kind,size=raw[offset:end].split(); offset=end+1
            if kind!=b'blob': raise ValueError('Git 对象不完整')
            data[name]=raw[offset:offset+int(size)]; offset+=int(size)+1
    return data

def snapshot(repo,base):
    head=rev(repo)
    if git(repo,'merge-base',base,head).decode().strip()!=base: raise ValueError('分支历史已重写，检查不完整，请人工核对后重新登记')
    if git(repo,'ls-files','-u','-z'): raise ValueError('存在未解决的合并冲突，检查不完整')
    omit=[':(exclude,top)'+x+'/**' for x in RULES['omit_untracked']]
    extra=split(git(repo,'ls-files','--others','--exclude-standard','-z','--','.',*omit))
    names=extra|diff(repo,base)|diff(repo,'--cached',base)|diff(repo,base,head)|diff(repo)
    if len(names)>1500: raise ValueError('工作区超过 1500 个变化，请使用独立干净 worktree')
    staged=diff(repo,'--cached',head); index=blobs(repo,'',staged)
    tree={}; fingerprint={}; size=0
    for x in sorted(names):
        val=local(repo,x); size+=len(val or b'')
        if size>64*LIMIT: raise ValueError('工作区差异过大，需拆分')
        tree[x]=val
        fingerprint[x]=[digest(val) if val is not None else None,digest(index[x]) if x in index else None,(repo/x).exists()]
    if head!=rev(repo): raise ValueError('检查期间 HEAD 已改变')
    return head,tree,index,fingerprint

def start(repo,title,paths,exclude,session=None,*,automatic=False):
    prune(); repo=root(repo); base=rev(repo)
    if not paths or not title.strip() or len(title)>160: raise ValueError('请给出简短任务名和范围')
    if active(repo,session): raise ValueError('已有任务，请继续 check / extend 或先 finish，不能重置基线')
    t=baseline(repo,base,title,paths,exclude,session,automatic)
    with db() as c:
        c.execute('INSERT INTO tasks VALUES(?,?,?,?,?,1)',(t['id'],t['sid'],str(repo),time.time(),encode(t)))
    return t

def baseline(repo,base,title,paths,exclude,session,automatic):
    _,tree,index,marks=snapshot(repo,base)
    # 保存旧差异的指纹；不持久化任何源文件。重叠修改无法精确归因。
    t=dict(id=uuid.uuid4().hex[:12],repo=str(repo),common=common(repo),title=title,scope=dict(paths=paths,exclude=exclude),base=base,baseline=marks,extensions=[],sid=sid(session))
    if automatic: t['automatic']=True
    return t

def problem(rule,message,advice,path='',level='M',layer='工作区'):
    return dict(rule=rule,message=message,advice=advice,path=path,level=level,layer=layer)

def matches(path,patterns):
    return any(fnmatch.fnmatchcase(path,p) or path.startswith(p.rstrip('/')+'/') for p in patterns)

def inspect(changes,layer='工作区',inspected=None):
    findings=[]; payload=[]
    for path in sorted(changes):
        old,new=changes[path]
        if old is None or new is None:
            findings.append(problem('incomplete.file','敏感、链接、过大或不可读，已跳过内容','人工核对',path)); continue
        if old==new: continue
        if matches(path,RULES['migration']): findings.append(problem('db.migration','数据库迁移发生变化','核实迁移影响及回滚',path))
        if matches(path,RULES['shared']): findings.append(problem('shared.component','共用组件发生变化','核实影响范围',path))
        ext=Path(path).suffix.lower()
        if languages.identify(path)[1]=='仅路径':
            if not languages.is_asset(path):
                findings.append(problem('incomplete.unsupported','此文件类型仅检查路径，未分析内容','请人工复核文件内容',path))
            continue
        if inspected is not None: inspected.add(path)
        try:
            before,after=(v.decode('utf-8-sig') for v in (old,new))
            if ext not in languages.DOTNET:
                findings.extend(languages.analyze(path,before,after))
            elif ext=='.cs':
                payload.append(dict(path=path,before=before,after=after,infrastructure=matches(path,RULES['infrastructure'])))
            else:
                def tags(s):
                    return {(n.tag.split('}')[-1],tuple(sorted(n.attrib.items())),(n.text or '').strip()) for n in ET.fromstring(s or '<Project/>').iter()}
                a,b=tags(before),tags(after)
                if any(x[0] in ['PackageReference','PackageVersion','ProjectReference','Version'] for x in a^b):
                    findings.append(problem('dotnet.dependency','依赖引用或版本变化','核对兼容性',path))
                if any((k=='Compile' and set(dict(attrs))&{'Remove','Exclude'}) or k in ('IsTestProject','DefaultItemExcludes','EnableDefaultCompileItems') for k,attrs,_ in b-a) or ('test' in path.lower() and (not after or any(k=='Compile' for k,_,_ in a-b))):
                    findings.append(problem('test.exclusion','测试或构建范围可能缩小','核对实际收集用例数量',path))
        except (ValueError,ET.ParseError,RecursionError,OverflowError): findings.append(problem('incomplete.parse','文件无法解析','请人工复核',path))
    if payload:
        try:
            p=tool('dotnet',str(DLL),input=encode(payload).encode(),capture_output=True,check=True,timeout=12)
            items=json.loads(p.stdout)
            if not isinstance(items,list) or any(not {'path','rule','line','level','message','advice'}<=x.keys() for x in items): raise ValueError()
            findings+=items
        except Exception: findings.append(problem('incomplete.roslyn','Roslyn 分析失败','执行 agentgate doctor 后重试'))
    return [dict(f,layer=layer) for f in findings]

def replay(repo,commit):
    prune(); repo=root(repo); target=rev(repo,commit); base=rev(repo,target+'^1')
    files=diff(repo,base,target); old=blobs(repo,base,files); new=blobs(repo,target,files)
    inspected=set()
    findings=inspect({x:(old.get(x),new.get(x)) for x in files},'历史快照',inspected)
    t=dict(id='replay-'+target,repo=str(repo),title='历史回放 '+target,scope={},base=base)
    return save(t,files,findings,{},'仅静态回放，比较第一父提交；需求、测试执行未核实',languages.coverage(files,inspected,findings))

def fingerprint(t,snap):
    return digest(encode([t['id'],snap[0],snap[3]]).encode())

def check(t):
    from .evidence import verify
    repo=Path(t['repo'])
    if common(repo)!=t['common']: raise ValueError('工作区仓库身份不一致')
    snap=snapshot(repo,t['base']); head,tree,idx,marks=snap; initial=t['baseline']
    files={x for x in set(marks)|set(initial) if marks.get(x)!=initial.get(x)}
    findings=[]; allowed=t['scope']['paths']+[p for e in t['extensions'] for p in e['paths']]
    for name in sorted(files):
        if name in initial: findings.append(problem('incomplete.overlap','与开工前修改重叠，不能独立归因','对照人工修改核实，当前提示包含原差异',name))
        if matches(name,t['scope']['exclude']) or not matches(name,allowed): findings.append(problem('scope.outside','超出初始及已登记范围或命中排除项','拆分变更或确认后登记扩展理由',name))
    old=blobs(repo,t['base'],files)
    now={x:tree[x] if x in tree else local(repo,x) for x in files}
    inspected=set()
    findings+=inspect({x:(old.get(x),now[x]) for x in files},inspected=inspected)
    findings+=inspect({x:(old.get(x),idx[x]) for x in files if x in idx and idx[x]!=now[x]},'暂存区',inspected)
    if head!=t['base']:
        committed=blobs(repo,head,files)
        findings+=inspect({x:(old.get(x),committed.get(x)) for x in files if committed.get(x)!=now[x] and (x not in idx or committed.get(x)!=idx[x])},'已提交',inspected)
    evidence,alerts=verify(t,fingerprint(t,snap),files); findings+=alerts
    if fingerprint(t,snapshot(repo,t['base']))!=fingerprint(t,snap): raise ValueError('检查中工作区变化，请重试')
    return save(t,files,findings,evidence,'任务累计差异；同文件业务语义需人工复核',languages.coverage(files,inspected,findings))
