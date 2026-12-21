"""One-line UTF-8 JSON interface for the Windows desktop client, without Codex hooks."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE/'src/agentgate').is_dir() else HERE.parent
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
NO_GIT = '未找到可用的 Git。请安装 Git for Windows 并重新打开 AgentGate。'


class UserError(Exception):
    pass


def emit(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def configure():
    # Never use the selected working tree as the executable or module search root.
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT/'src'))
    local = os.environ.get('LOCALAPPDATA')
    if not local or not Path(local).is_absolute():
        raise UserError('无法定位本机应用数据文件夹，请检查 Windows 用户配置。')
    home = Path(local)/'AgentGate/ReportsData'
    for key in list(os.environ):
        if key.upper().startswith(('GIT_', 'DOTNET_')):
            del os.environ[key]
    os.environ.update(AGENTGATE_HOME=str(home), DOTNET_CLI_TELEMETRY_OPTOUT='1',
                      DOTNET_NOLOGO='1', DOTNET_MULTILEVEL_LOOKUP='0',
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
                      GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1',
                      GIT_CONFIG_COUNT='3', GIT_CONFIG_KEY_0='core.hooksPath',
                      GIT_CONFIG_VALUE_0=str(home/'disabled-hooks'),
                      GIT_CONFIG_KEY_1='core.fsmonitor', GIT_CONFIG_VALUE_1='false',
                      GIT_CONFIG_KEY_2='protocol.allow', GIT_CONFIG_VALUE_2='never')
    paths = [Path(p.strip('"')) for p in os.environ.get('PATH', '').split(os.pathsep)
             if p and Path(p.strip('"')).is_absolute()]
    if os.name == 'nt':
        os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'
        os.environ['PATHEXT'] = '.EXE'
        for key in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
            if os.environ.get(key):
                paths.append(Path(os.environ[key])/'Git/cmd')
        paths.append(Path(local)/'Programs/Git/cmd')
    executable = 'git.exe' if os.name == 'nt' else 'git'
    git = next((p/executable for p in paths if (p/executable).is_file() and os.access(p/executable, os.X_OK)), None)
    runtime = ROOT/'runtime'
    if os.name == 'nt' and (runtime/'dotnet.exe').is_file():
        paths = [runtime] + ([git.parent] if git else [])
        if os.environ.get('SystemRoot'):
            paths.extend([Path(os.environ['SystemRoot'])/'System32', Path(os.environ['SystemRoot'])])
        os.environ['DOTNET_ROOT'] = str(runtime)
    os.environ['PATH'] = os.pathsep.join(map(str, paths))
    return git


def run_git(git, *args, cwd=ROOT):
    subprocess.run([str(git), *args], cwd=cwd, creationflags=NO_WINDOW, check=True,
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=12)


def replay(path):
    from agentgate import core
    if not path.is_absolute() or not path.is_dir():
        raise UserError('请选择本机可信的 Git 仓库根目录。')
    try:
        repo = core.root(path)
    except ValueError:
        raise UserError('无法读取 Git 工作区，请确认所选项目是你信任且可访问的本机仓库。') from None
    if repo != path.resolve():
        raise UserError('请选择 Git 仓库根目录，而不是其中的子目录。')
    try:
        commit = core.rev(repo)
        core.rev(repo, commit+'^1')
    except ValueError:
        raise UserError('需要至少两次提交，请选择有完整历史的 Git 仓库。') from None
    report = core.replay(repo, commit)
    items = report['findings']
    def priority(item):
        if item['level'] == 'H':
            return 0
        return 2 if item['rule'].startswith('incomplete.') or item['rule'] == 'analysis.incomplete' else 1
    findings = []
    for item in sorted(items, key=priority)[:20]:
        location = item.get('path', '')[:160]
        if item.get('line'):
            location += ':' + str(item['line'])
        findings.append(f"[{item['level']}] {item['message'][:180]}  {location}")
    message = f"{len(report['changed_files'])} 个变更文件 · {len(items)} 项提示 · 未运行测试。"
    if not report['complete']:
        message += '检查不完整，请在控制台核对未分析的文件。'
    elif not items:
        message += '规则未命中，不代表业务验收通过。'
    if len(items) > len(findings):
        message += '仅列前 20 项，更多见控制台。'
    return dict(result=report['result'], commit=commit[:10], coverage=report['coverage']['summary'],
                findings=findings, message=message)


def demo(git):
    samples = {
        'Program.cs': ('class App { void Init(){ services.AddSingleton<IOrder,Order>(); } }',
                       'class App { void Init(){} }'),
        'PriceTest.java': ('class PriceTest { @Test void price(){ assertEquals(123, price); } }',
                           'class PriceTest { @Test void price(){} }'),
        'test_price.py': ('def test_price():\n    assert price == 123', 'def test_price(): pass'),
        'cart.test.js': ('it("cart", () => expect(2).toBe(2));', 'it.skip("cart", () => expect(2).toBe(2));'),
        'price.ts': ('let price: number = 123;', '// @ts-ignore\nlet price: number = "123";'),
    }
    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp).resolve()/'AgentGate 多语言示例'
        repo.mkdir()
        run_git(git, 'init', '-q', '--template=', cwd=repo)
        for i, label in enumerate(('Sample baseline', 'Example changes')):
            for name, pair in samples.items():
                (repo/name).write_text(pair[i]+'\n', encoding='utf-8')
            run_git(git, 'add', '--', *samples, cwd=repo)
            run_git(git, '-c', 'user.name=AgentGate Demo', '-c', 'user.email=demo@example.invalid',
                    'commit', '--no-gpg-sign', '-qm', label, cwd=repo)
        result = replay(repo)
        result['message'] = '虚构示例 · '+result['message']
        return result


def main(args):
    try:
        git = configure()
        if args[:1] == ['--assistant']:
            from agentgate import assistants
            assistants.dispatch(args[1:])
            return 0
        if args[:1] == ['assistant'] and len(args) in (3, 4):
            from agentgate import assistants
            try:
                emit(ok=True, **assistants.manage(args[1], args[2], HERE/'bridge.py', *args[3:]))
            except ValueError as exc:
                raise UserError(str(exc)) from None
            return 0
        if args == ['console']:
            from agentgate.console import server
            with server(standalone=True) as http:
                emit(ok=True, url=f'http://127.0.0.1:{http.server_port}{http.prefix}')
                http.serve_forever()
            return 0
        is_replay = len(args) == 2 and args[0] == 'replay'
        if args not in (['status'], ['demo']) and not is_replay:
            raise UserError('不支持的操作。')
        if is_replay and git and git.resolve().is_relative_to(Path(args[1]).resolve()):
            raise UserError('不能使用所选项目内的 Git，请检查 Git 安装路径。')
        if git:
            try:
                run_git(git, '--version')
            except (OSError, subprocess.SubprocessError):
                git = None
        if args == ['status']:
            emit(ok=True, git=bool(git), message='Git 可用。请选择可信仓库，或体验多语言示例。' if git else NO_GIT)
        elif not git:
            raise UserError(NO_GIT)
        elif is_replay:
            emit(ok=True, **replay(Path(args[1])))
        else:
            emit(ok=True, **demo(git))
        return 0
    except UserError as error:
        emit(ok=False, message=str(error))
    except (ValueError, OSError, RuntimeError, sqlite3.Error, subprocess.SubprocessError, ImportError):
        emit(ok=False, message='操作未完成，请检查 Git、文件权限、运行库和提交历史。')
    return 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
