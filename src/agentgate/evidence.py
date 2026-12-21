import json, subprocess, tempfile, time, sys
from pathlib import Path
from xml.etree import ElementTree as ET
from . import languages
from .core import snapshot, fingerprint, problem
from .store import db, encode


def read_trx(paths):
    counts={'passed':0,'failed':0,'skipped':0}
    for path in paths:
        root=ET.parse(path).getroot()
        cases=root.findall('.//{*}UnitTestResult')
        for case in cases:
            result=case.get('outcome')
            key='passed' if result=='Passed' else 'skipped' if result in ['NotExecuted','Skipped'] else 'failed'
            counts[key]+=1
    return counts


def remember(t,kind,record):
    with db() as c:
        c.execute('INSERT OR REPLACE INTO evidence VALUES(?,?,?)',(t['id'],kind,encode(record)))


def run(t,args):
    if args[:1]==['--']: args=args[1:]
    kind=args[1] if args[:2] in (['dotnet','test'],['dotnet','build']) else None
    if not kind or any(x.startswith(('--logger','--results-directory','--no-build','-r:','-l:')) or x in ['-r','-l','--'] for x in args[2:]):
        raise ValueError('只支持 dotnet test 或 dotnet build；测试由工具管理 TRX 并重建')
    repo=Path(t['repo']); fp=lambda:fingerprint(t,snapshot(repo,t['base']))
    before=fp(); record=dict(exit_code=None,fingerprint=before,fresh=False,recorded_at=time.time(),kind=kind)
    remember(t,kind,record)
    with tempfile.TemporaryDirectory() as folder:
        extra=['--logger','trx','--results-directory',folder] if kind=='test' else []
        code=subprocess.run(args+extra,cwd=repo,stdout=sys.stderr).returncode
        record.update(exit_code=code,fresh=before==fp())
        if kind=='test': record.update(read_trx(Path(folder).rglob('*.trx')))
    remember(t,kind,record)
    return record


def verify(t,current,files):
    with db() as c:
        rows=c.execute('SELECT kind,body FROM evidence WHERE task=?',(t['id'],)).fetchall()
    results={}; alerts=[]
    for kind,raw in rows:
        if kind not in ('test','build'): continue
        r=json.loads(raw); ok=r['fingerprint']==current and r['fresh']
        if not ok:
            alerts.append(problem('evidence.stale',kind+' 证据失效或执行未完成','重新运行并核对当前代码')); continue
        results[kind]={k:v for k,v in r.items() if k in ['passed','failed','skipped','exit_code','recorded_at']}
        if (r['exit_code']!=0 or kind=='test' and (not r['passed'] or r['failed'] or r['skipped'])):
            alerts.append(problem('evidence.unverified',kind+' 失败、跳过或没有可确认用例','核对构建、TRX 以及未运行项'))
    other=any(Path(f).suffix.lower() not in languages.DOTNET and not languages.is_asset(f) for f in files)
    if files and 'test' not in results:
        advice='请自行运行相应测试；自动采证仅支持 .NET' if other else '通过 agentgate test 运行 dotnet test'
        alerts.append(problem('evidence.missing','缺少可核对的测试证据',advice))
    elif other:
        alerts.append(problem('evidence.partial','现有测试证据仅来自 .NET','请另行核实其他语言的测试结果'))
    if files and 'build' not in results: results['build_status']='未单独验证'
    return results,alerts
