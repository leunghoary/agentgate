"""Private JSON bridge between the macOS window and the bundled community CLI."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

os.umask(0o077)
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'src'))
from agentgate import assistants, cli, core, integration as hooks
from agentgate.console import server
from agentgate.store import atomic, encode


def emit(**fields):
    print(encode(fields), flush=True)


def exists(path):
    return path.exists() or path.is_symlink()


def status():
    git = subprocess.run(['git', '--version'], capture_output=True, timeout=6).returncode == 0 if shutil.which('git') else False
    codex = bool(shutil.which('codex') or hooks.CODEX.is_dir() or
                 any((d/'Codex.app').is_dir() for d in (Path('/Applications'), Path.home()/'Applications')))
    state = dict(git=git, codex=codex, installed=False, conflict=False, repo='', message='请选择可信的 Git 仓库。')
    try:
        if hooks.CONFIG.is_symlink() or hooks.PILOT.is_symlink() or hooks.SKILL.parent.is_symlink():
            raise ValueError()
        entries = hooks.config().get('hooks', {})
        if not isinstance(entries, dict) or any(not isinstance(entries.get(ev, []), list) for ev in hooks.EVENTS):
            raise ValueError()
        if hooks.PILOT.is_file() and hooks.LINK.is_symlink() and hooks.LINK.resolve() == hooks.EXE:
            pilot = json.loads(hooks.PILOT.read_text())
            if pilot.get('desktop') == str(hooks.EXE):
                complete = all(hooks.entry(ev) in entries.get(ev, []) for ev in hooks.EVENTS)
                complete = complete and hooks.SKILL.is_symlink() and hooks.SKILL.resolve() == ROOT/'SKILL.md'
                state.update(installed=True, repo=pilot['repo'], message='配置已写入，请确认 Codex 已信任 Hooks。' if complete else '配置不完整，请先解除接入后再试。')
                return state
        if any(exists(x) for x in (hooks.PILOT, hooks.LINK, hooks.SKILL)) or 'agentgate' in encode(entries).lower():
            state.update(conflict=True, message='检测到已有 AgentGate 接入，已保留原配置。仍可独立检查提交。')
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        state.update(conflict=True, message='Codex 配置异常或使用了链接，已禁止改写。仍可独立检查。')
    return state


def connect(repo):
    if '/AppTranslocation/' in str(ROOT) or str(ROOT).startswith('/Volumes/'):
        raise ValueError('请先将 AgentGate 拖到应用程序文件夹，再从那里打开。')
    state = status()
    if state['conflict'] or state['installed']:
        raise ValueError(state['message'])
    if not state['codex']:
        raise ValueError('请先安装并打开一次 Codex。')
    if not state['git'] or not Path(repo).is_dir():
        raise ValueError('请检查 Git 环境并重新选择仓库。')
    selected = Path(repo).resolve()
    repo = core.root(repo)
    if repo != selected:
        raise ValueError('请选择 Git 仓库根目录，而不是其中的子文件夹。')
    core.rev(repo)
    # No pre-existing command, skill or pilot may be claimed by this copy.
    config = hooks.CONFIG
    original = config.read_bytes() if config.exists() else None
    original_data = json.loads(original) if original is not None else {}
    pilot = dict(common=core.common(repo), repo=str(repo), desktop=str(hooks.EXE),
                 config_existed=original is not None, had_hooks='hooks' in original_data,
                 empty=[ev for ev in hooks.EVENTS if original_data.get('hooks', {}).get(ev) == []])
    new_hooks = original_data.setdefault('hooks', {})
    for ev in hooks.EVENTS:
        new_hooks.setdefault(ev, []).append(hooks.entry(ev))
    backup = config.with_name('hooks.json.agentgate-backup')
    if original is not None and not exists(backup):
        atomic(backup, original.decode('utf-8'))
    created = []
    try:
        for link, target in [(hooks.LINK, hooks.EXE), (hooks.SKILL, ROOT/'SKILL.md')]:
            link.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            link.symlink_to(target)
            created.append(link)
        hooks.PILOT.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with hooks.PILOT.open('x') as file:
            created.append(hooks.PILOT)
            file.write(encode(pilot))
        if config.is_symlink() or (config.read_bytes() if config.exists() else None) != original:
            raise ValueError('配置刚刚发生变化，请重新打开应用后重试。')
        atomic(config, json.dumps(original_data, ensure_ascii=False, indent=2)+'\n')
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise
    return '已接入。请重启 Codex，在选定仓库中审阅并信任 AgentGate 的四个 Hooks。'


def disconnect():
    if not status()['installed']:
        raise ValueError('此副本没有可解除的接入，未修改配置。')
    pilot = json.loads(hooks.PILOT.read_text())
    data = hooks.config()
    entries = data.get('hooks', {})
    for ev in hooks.EVENTS:
        if hooks.entry(ev) in entries.get(ev, []):
            entries[ev].remove(hooks.entry(ev))
            if not entries[ev] and ev not in pilot.get('empty', []):
                del entries[ev]
    if not entries and not pilot.get('had_hooks'):
        data.pop('hooks', None)
    if hooks.CONFIG.exists():
        if not data and not pilot.get('config_existed'):
            hooks.CONFIG.unlink()
        else:
            atomic(hooks.CONFIG, json.dumps(data, ensure_ascii=False, indent=2)+'\n')
    for link, target in [(hooks.SKILL, ROOT/'SKILL.md'), (hooks.LINK, hooks.EXE)]:
        if link.is_symlink() and link.resolve() == target:
            link.unlink()
    hooks.PILOT.unlink()
    return '已解除接入，其他 Hooks、备份及本地报告已保留。请重启 Codex。'


def replay(path):
    if not path or not Path(path).is_dir():
        raise ValueError('请选择本机的 Git 仓库文件夹。')
    try:
        repo = core.root(path)
    except ValueError:
        raise ValueError('这个文件夹不是 Git 工作区，请选择可信仓库。') from None
    if Path(path).resolve() != repo:
        raise ValueError('请选择 Git 仓库根目录，而不是其中的子文件夹。')
    try:
        commit = core.rev(repo)
        core.rev(repo, commit+'^1')
    except ValueError:
        raise ValueError('需要至少两次提交，请选择有完整历史的 Git 仓库。') from None
    report = core.replay(repo, commit)
    findings = []
    # Keep actionable risks visible even if many files lack a language analyzer.
    def priority(item):
        if item['level'] == 'H':
            return 0
        return 2 if item['rule'].startswith('incomplete.') or item['rule'] == 'analysis.incomplete' else 1
    for item in sorted(report['findings'], key=priority)[:20]:
        location = item.get('path', '')[:160]
        if item.get('line'):
            location += ':'+str(item['line'])
        findings.append(f"[{item['level']}] {item['message'][:180]}  {location}")
    n = len(report['findings'])
    message = f"{len(report['changed_files'])} 个变更文件 · {n} 项提示 · 未运行测试。"
    if not report['complete']:
        message += '检查不完整，请在控制台查看文件覆盖。'
    elif not n:
        message += '当前规则未命中，不代表业务验收通过。'
    if n > len(findings):
        message += '仅列前 20 项，更多见控制台。'
    return dict(result=report['result'], message=message, findings=findings, commit=commit[:10],
                coverage=(report.get('coverage') or {}).get('summary'))


def desktop(args):
    try:
        if args[:1] == ['assistant'] and len(args) in (3, 4):
            if args[2] == 'connect' and ('/AppTranslocation/' in str(ROOT) or str(ROOT).startswith('/Volumes/')):
                raise ValueError('请先将应用移至应用程序文件夹。')
            emit(ok=True, **assistants.manage(args[1], args[2], ROOT/'agentgate', *args[3:]))
        elif args == ['status']:
            emit(ok=True, **status())
        elif args == ['console']:
            with server() as http:
                emit(ok=True, url=f'http://127.0.0.1:{http.server_port}{http.prefix}', message='已打开控制台。')
                http.serve_forever()
        elif args == ['uninstall']:
            emit(ok=True, message=disconnect())
        elif len(args) == 3 and args[1] == '--repo' and args[0] == 'install':
            emit(ok=True, message=connect(args[2]))
        elif len(args) == 3 and args[1] == '--repo' and args[0] == 'replay':
            emit(ok=True, **replay(args[2]))
        else:
            raise ValueError('无效操作。')
    except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error) as exc:
        emit(ok=False, message=str(exc) if type(exc) is ValueError else '操作未完成。请检查文件权限、Git 和仓库状态后重试。')
        return 1
    return 0


def notify():
    # The notification is deliberately constant: no repository data on the lock screen.
    if os.environ.get('AGENTGATE_NO_NOTIFY') == '1':
        return
    try:
        subprocess.run(['/usr/bin/osascript', '-e',
                        'display notification "发现需复核的变更，请打开本地控制台复核。" with title "AgentGate"'],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        pass  # Notification settings must not invalidate a report.


if __name__ == '__main__':
    if sys.argv[1:2] == ['--assistant']:
        assistants.dispatch(sys.argv[2:], notify)
        sys.exit(0)
    if sys.argv[1:2] == ['--hook']:
        try:
            output = hooks.process(sys.argv[2], json.load(sys.stdin), notify=notify)
            if output:
                emit(**output)
        except Exception:
            emit(systemMessage='AgentGate 检查未完成，请核对仓库和接入配置。')
        sys.exit(0)
    if sys.argv[1:2] == ['desktop']:
        sys.exit(desktop(sys.argv[2:]))
    if sys.argv[1:2] in (['install'], ['uninstall']):
        sys.exit('请在 AgentGate 窗口中管理 Codex 接入。')
    sys.exit(cli.main())
