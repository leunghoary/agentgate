"""Build an offline, ad-hoc signed Apple Silicon preview. No network or user configuration required."""
import hashlib
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT/'dist'
VERSION = '0.3.0'
PYTHON = Path(os.environ.get('AG_PYTHON', Path.home()/'.local/share/uv/python/cpython-3.14.9-macos-aarch64-none')).resolve()
NET = Path(shutil.which('dotnet')).resolve().parent
RUNTIME = max((NET/'shared/Microsoft.NETCore.App').glob('8.0.*'), key=lambda p: int(p.name.split('.')[-1]))
SOURCE = ['__init__.py', 'cli.py', 'core.py', 'console.py', 'evidence.py', 'integration.py', 'store.py',
          'languages.py', 'python_rules.py', 'brace_rules.py','assistants.py',
          'ui/index.html', 'ui/style.css', 'ui/app.js', 'ui/local.js', 'ui/demo.js']


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def copy(src, target):
    if src.is_symlink() or not src.is_file():
        raise ValueError(f'Not a regular file: {src.name}')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    target.chmod(0o755 if os.access(src, os.X_OK) else 0o644)


def icon(tmp, res):
    icons = tmp/'AppIcon.iconset'
    icons.mkdir()
    image = Image.new('RGBA', (1024,1024))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((90,90,934,934), radius=193, fill='#11243e')
    d.line([(278,717),(278,374),(512,255),(746,374),(746,717)], fill='#f1f8ff', width=72, joint='curve')
    d.line([(383,550),(480,645),(663,444)],fill='#48e2b3',width=68,joint='curve')
    for size in (16,32,128,256,512):
        for factor, suffix in [(1,''),(2,'@2x')]:
            image.resize((size*factor,)*2,Image.Resampling.LANCZOS).save(icons/f'icon_{size}x{size}{suffix}.png')
    run('iconutil','-c','icns',icons,'-o',res/'AppIcon.icns')


def runtime(res):
    # This standalone CPython build has its required extension modules linked in.
    binary = PYTHON/'bin/python3.14'
    if any(x.startswith('/') and not x.startswith(('/System/', '/usr/lib/')) for x in
           (line.strip().split(' ')[0] for line in subprocess.check_output(['otool','-L',binary],text=True).splitlines()[1:])):
        raise ValueError('Python needs an external library')
    copy(binary, res/'python/bin/python3.14')
    stdlib = PYTHON/'lib/python3.14'
    copy(stdlib/'LICENSE.txt', res/'python/LICENSE.txt')
    lib = res/'python/lib'
    (lib/'python3.14/lib-dynload').mkdir(parents=True)
    (lib/'python3.14/lib-dynload/.empty').touch()
    with ZipFile(lib/'python314.zip','w',compression=ZIP_DEFLATED) as z:
        for path in sorted(stdlib.rglob('*.py')):
            rel = path.relative_to(stdlib)
            if {'site-packages','__pycache__','test','tests','tkinter','idlelib','turtledemo','ensurepip','venv'} & set(rel.parts):
                continue
            if path.is_symlink() or path.name.startswith('_sysconfigdata'):
                continue
            z.writestr(str(rel),path.read_bytes())
    for name in ['dotnet','LICENSE.txt','ThirdPartyNotices.txt',f'host/fxr/{RUNTIME.name}/libhostfxr.dylib']:
        copy(NET/name,res/'runtime'/name)
    for path in RUNTIME.iterdir():
        if path.suffix in ('.dll','.dylib','.json'):
            copy(path,res/'runtime'/path.relative_to(NET))


def analyzer(tmp,res):
    # Build from a fresh directory: never package local obj/, PDBs or SDK state.
    stage = tmp/'analyzer'
    for name in ('roslyn/AgentGate.Roslyn.csproj','roslyn/Program.cs','NuGet.Config'):
        copy(ROOT/name,stage/name)
    env = dict(os.environ,HOME=str(tmp),DOTNET_CLI_HOME=str(tmp),DOTNET_NOLOGO='1',
               DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1')
    run(NET/'dotnet','build','roslyn/AgentGate.Roslyn.csproj','-c','Release','--configfile','NuGet.Config',
        '-p:NuGetAudit=false','-p:DebugType=None','-p:UseAppHost=false','-p:UseSharedCompilation=false',
        '-p:PathMap='+str(tmp)+'=/build',cwd=stage,env=env)
    for name in ('AgentGate.Roslyn.dll','AgentGate.Roslyn.runtimeconfig.json','AgentGate.Roslyn.deps.json',
                 'Microsoft.CodeAnalysis.CSharp.dll','Microsoft.CodeAnalysis.dll'):
        path = Path('roslyn/bin/Release/net8.0')/name
        copy(stage/path,res/path)


def build(tmp):
    volume = tmp/'volume'
    app = volume/'AgentGate.app'
    contents = app/'Contents'
    res = contents/'Resources'
    exe = contents/'MacOS/AgentGate'
    exe.parent.mkdir(parents=True)
    res.mkdir()
    (volume/'Applications').symlink_to('/Applications')
    copy(HERE/'使用说明.txt',volume/'使用说明.txt')
    (contents/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleExecutable='AgentGate',
        CFBundleName='AgentGate',CFBundlePackageType='APPL',CFBundleIconFile='AppIcon',
        CFBundleIdentifier='io.github.agentgate.desktop',CFBundleDevelopmentRegion='zh_CN',
        CFBundleShortVersionString=VERSION,CFBundleVersion='3',LSMinimumSystemVersion='14.0',
        NSHighResolutionCapable=True,NSPrincipalClass='NSApplication')))
    for name in SOURCE:
        copy(ROOT/'src/agentgate'/name,res/'src/agentgate'/name)
    for name in ['rules.yaml','SKILL.md']:
        copy(ROOT/name,res/name)
    for name in ['agentgate','desktop.py']:
        copy(HERE/name,res/name)
    icon(tmp,res)
    runtime(res)
    analyzer(tmp,res)
    run('swiftc','-O','-target','arm64-apple-macosx14.0','-module-name','AgentGate',
        '-file-prefix-map',str(ROOT)+'=/build','macos/main.swift','-o',exe,cwd=ROOT)
    run('codesign','--force','--sign','-','--timestamp=none',app)
    run('codesign','--verify','--deep','--strict',app)
    run('/usr/bin/python3', HERE/'smoke.py',app)
    dmg = tmp/f'AgentGate-{VERSION}-macOS-arm64.dmg'
    run('hdiutil','create','-fs','HFS+','-format','UDZO','-volname','AgentGate '+VERSION,'-srcfolder',volume,dmg)
    run('hdiutil','verify',dmg,stdout=subprocess.DEVNULL)
    DIST.mkdir(exist_ok=True)
    digest = hashlib.sha256(dmg.read_bytes()).hexdigest()
    shutil.move(str(dmg),DIST/dmg.name)
    (DIST/(dmg.name+'.sha256')).write_text(digest+'  '+dmg.name+'\n')
    print('Built',dmg.name,digest)


if __name__ == '__main__':
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise SystemExit('Use an Apple Silicon Mac')
    with tempfile.TemporaryDirectory() as folder:
        build(Path(folder).resolve())
