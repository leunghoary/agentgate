"""Offline Windows installer cross-build. See windows/README.md for pinned inputs."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from zipfile import ZipFile
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = ROOT/'.venv/win'
OUT = ROOT/'dist'
VERSION = '0.3.0'
NAME = f'AgentGate-{VERSION}-Windows-x64-Setup.exe'
ARCHIVES = {
    'fw48.nupkg': '8a7e348538e7eb91351696911689f49e3d4f63f8bab517432bbe159b8b1104a2',
    'python.zip': '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964',
    'runtime10-win-x64.zip': '49d59abed15d08c1369a9b8b4441dc472ef95a915d38c0c1090d0b2d6b5fa9e430cf4e6a410629afeab54dac4b3b0d102ebcdc07ae3930f5954dcf8fe0c30858',
}
SOURCES = ('__init__.py','console.py','core.py','store.py','languages.py','brace_rules.py','assistants.py','evidence.py','python_rules.py',
           'ui/index.html','ui/style.css','ui/app.js','ui/local.js','ui/demo.js')
ROSLYN = Path('roslyn/bin/Release/net8.0')


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive(name):
    path = CACHE/name
    expected = ARCHIVES[name]
    actual = hashlib.new('sha512' if len(expected)==128 else 'sha256', path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError('Input checksum mismatch: '+name)
    return ZipFile(path)


def copy(src, dst):
    if not src.is_file() or src.is_symlink():
        raise ValueError(src.name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def compile_app(tmp, stage):
    art = Image.new('RGBA', (256, 256))
    pen = ImageDraw.Draw(art)
    pen.rounded_rectangle((0,0,255,255), radius=56, fill='#4e42d5')
    pen.polygon([(128,30),(211,62),(207,142),(181,188),(128,227),(75,188),(49,142),(45,62)], fill='#26d6c5')
    pen.line([(84,125),(114,157),(175,90)], fill='white', width=20, joint='curve')
    art.save(tmp/'AgentGate.ico', sizes=[(n,n) for n in (16,32,48,64,128,256)])
    refs = []
    with archive('fw48.nupkg') as fw:
        for lib in ('mscorlib','System','System.Core','System.Drawing','System.Windows.Forms','System.Web.Extensions'):
            dst = tmp/(lib+'.dll')
            dst.write_bytes(fw.read('build/.NETFramework/v4.8/'+dst.name))
            refs.append('-r:'+dst.name)
    dotnet = Path(shutil.which('dotnet')).resolve()
    sdk = subprocess.check_output([dotnet,'--version'], text=True, cwd=tmp).strip()
    csc = dotnet.parent/'sdk'/sdk/'Roslyn/bincore/csc.dll'
    copy(HERE/'Main.cs',tmp/'Main.cs')
    run(dotnet,csc,'-noconfig','-nostdlib+','-nologo','-target:winexe','-platform:x64','-optimize+',
        '-deterministic','-debug-','-win32icon:AgentGate.ico','-out:AgentGate.exe',*refs,'Main.cs',cwd=tmp)
    copy(tmp/'AgentGate.exe',stage/'AgentGate.exe')
    for rel in ('NuGet.Config','roslyn/Program.cs','roslyn/AgentGate.Roslyn.csproj'):
        copy(ROOT/rel,tmp/rel)
    env = dict(os.environ, HOME=str(tmp),DOTNET_CLI_HOME=str(tmp), DOTNET_CLI_TELEMETRY_OPTOUT='1',
               DOTNET_NOLOGO='1', DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1')
    run(dotnet,'build','roslyn/AgentGate.Roslyn.csproj','-c','Release','--configfile','NuGet.Config',
        '-p:NuGetAudit=false','-p:DebugType=None','-p:UseAppHost=false','-p:UseSharedCompilation=false',
        '-p:PathMap='+str(tmp)+'=/build',cwd=tmp,env=env)
    for name in ('AgentGate.Roslyn.dll','AgentGate.Roslyn.deps.json','Microsoft.CodeAnalysis.dll',
                 'Microsoft.CodeAnalysis.CSharp.dll','AgentGate.Roslyn.runtimeconfig.json'):
        copy(tmp/ROSLYN/name,stage/ROSLYN/name)
    # The Windows package embeds a newer private runtime; leave other platforms alone.
    config = stage/ROSLYN/'AgentGate.Roslyn.runtimeconfig.json'
    data = json.loads(config.read_text())
    data['runtimeOptions']['rollForward'] = 'Major'
    config.write_text(json.dumps(data))


def audit(stage):
    needles = [s.encode(enc) for enc in ('utf-8','utf-16le') for s in
               (str(ROOT),str(Path.home()),str(stage.parent),'@qq.com')]
    def check(name, data):
        if any(s in data for s in needles):
            raise ValueError('Local marker in '+name)
    paths = sorted(p for p in stage.rglob('*') if p.is_file())
    for p in paths:
        if p.is_symlink() or p.suffix in ('.pdb','.sqlite3','.env','.pem','.key','.trx'):
            raise ValueError(p.name)
        raw=p.read_bytes()
        check(p.name, raw)
        if p.suffix=='.zip':
            with ZipFile(io.BytesIO(raw)) as z:
                for name in z.namelist():
                    check(name,z.read(name))
        if p.name in ('AgentGate.exe','python.exe','dotnet.exe'):
            offset = struct.unpack_from('<I', raw, 60)[0]
            if raw[offset:offset+6] != b'PE\0\0\x64\x86':
                raise ValueError('Expected AMD64 PE: '+p.name)
    return {p.relative_to(stage).as_posix(): digest(p) for p in paths}


def build(tmp):
    stage = tmp/'payload'
    stage.mkdir()
    for name in SOURCES:
        copy(ROOT/'src/agentgate'/name,stage/'src/agentgate'/name)
    for name in ('bridge.py','使用说明.txt'):
        copy(HERE/name,stage/name)
    copy(ROOT/'rules.yaml',stage/'rules.yaml')
    for name, sub in [('python.zip','python'), ('runtime10-win-x64.zip','runtime')]:
        with archive(name) as z:
            z.extractall(stage/sub)
    compile_app(tmp,stage)
    manifest = audit(stage)
    dirs = set()
    install, remove = [], []
    for name in sorted(manifest, key=lambda n: (str(Path(n).parent), n)):
        path = Path(name)
        if any(c in name for c in "'$\n\r*"):
            raise ValueError(name)
        if path.parent not in dirs:
            if path.parent == Path('.'):
                install.append("SetOutPath '$INSTDIR'")
            else:
                install.append("SetOutPath '$INSTDIR\\"+str(path.parent).replace('/','\\')+"'")
            dirs.add(path.parent)
        install.append("File 'payload/"+name+"'")
        remove.append("Delete '$INSTDIR\\"+name.replace('/','\\')+"'")
    parents = {parent for name in manifest for parent in Path(name).parents if parent != Path('.')}
    for parent in sorted(parents, key=lambda x: (-len(x.parts),str(x))):
        remove.append("RMDir '$INSTDIR\\"+str(parent).replace('/','\\')+"'")
    for label,lines in [('install',install),('uninstall',remove)]:
        (tmp/(label+'-files.nsh')).write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
    copy(HERE/'installer.nsi',tmp/'installer.nsi')
    nsis = CACHE/'makensis/3.13'
    env=dict(os.environ)
    if (nsis/'bin/makensis').is_file():
        compiler = nsis/'bin/makensis'
        env['NSISDIR']=str(nsis/'share/nsis')
    else:
        compiler='makensis'
    run(compiler,'-V3','-INPUTCHARSET','UTF8','-DVERSION='+VERSION,'installer.nsi',cwd=tmp,env=env)
    package=tmp/'AgentGate-x64.exe'
    if package.read_bytes()[:2]!=b'MZ' or package.stat().st_size<10000000:
        raise ValueError('Invalid installer')
    # Verify actual NSIS output, not only the staging tree: wrong SetOutPath
    # state can silently move required files into a different directory.
    seven = CACHE/'seven/7zz'
    unpack = tmp/'unpacked'
    run(seven if seven.is_file() else '7zz', 'x','-o'+str(unpack),package)
    for name, expected in manifest.items():
        if digest(unpack/name) != expected:
            raise ValueError('Packaged file mismatch: '+name)
    extra = [p for p in unpack.rglob('*') if p.is_file() and p.relative_to(unpack).as_posix() not in manifest
             and '$PLUGINSDIR' not in p.parts and p.name != 'Uninstall.exe']
    if extra: raise ValueError('Unexpected payload files')
    OUT.mkdir(exist_ok=True)
    copy(package,OUT/NAME)
    (OUT/(NAME+'.sha256')).write_text(digest(package)+'  '+NAME+'\n')
    (CACHE/'payload.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print('Built', NAME, len(manifest),'files',digest(package))


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        build(Path(folder).resolve())
