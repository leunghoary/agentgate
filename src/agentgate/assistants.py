"""Opt-in desktop integrations. No prompt, transcript or raw session ID is persisted."""
import json
from pathlib import Path
import shlex
import sys
import time
import uuid

from . import core, store

EVENTS = {'claude': ('UserPromptSubmit', 'Stop'), 'cursor': ('beforeSubmitPrompt', 'stop')}
LABEL = {'claude': 'Claude Code', 'cursor': 'Cursor'}
CONFLICT = '配置已变动、格式不支持或已有同名接入。已保留原文件，请检查配置与本机备份。'


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(CONFLICT)
    return obj


def read(path):
    if path.is_symlink() or path.parent.is_symlink() or any(getattr(p, 'is_junction', lambda: False)() for p in (path, path.parent)):
        raise ValueError(CONFLICT)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError(CONFLICT)
    return path.read_bytes()


def parse(raw):
    try:
        value = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique) if raw is not None else {}
        if isinstance(value, dict):
            json.dumps(value, allow_nan=False)
            return value
    except (ValueError, RecursionError):
        pass
    raise ValueError(CONFLICT)


def config(tool):
    return Path.home() / ('.claude/settings.json' if tool == 'claude' else '.cursor/hooks.json')


def marker(tool):
    return store.HOME / (tool + '-desktop.json')


def entries(tool, launcher):
    # Never interpolate repository names or event data into a shell command.
    if any(c in str(launcher) for c in '\r\n'):
        raise ValueError('请使用普通安装路径。')
    if launcher.suffix.lower() == '.py':
        if any(c in str(launcher) for c in '"`$%!'):
            raise ValueError('安装路径包含不支持的特殊字符。')
        exe = (launcher.parent/'python/python.exe').as_posix()
        prefix = f'"{exe}" -ISB -X utf8 "{launcher.as_posix()}"'
    else:
        prefix = shlex.quote(str(launcher))
    result = {}
    for event in EVENTS[tool]:
        cmd = f'{prefix} --assistant {tool} {event}'
        result[event] = ({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 30}]}
                         if tool == 'claude' else {'command': cmd})
    return result


def manage(tool, action, launcher, repo=None):
    if tool not in EVENTS or action not in ('status', 'connect', 'disconnect'):
        raise ValueError('无效操作。')
    path, state = config(tool), marker(tool)
    original, record = read(path), read(state)
    cfg, meta = parse(original), parse(record)
    hooks = cfg.get('hooks', {})
    owned = entries(tool, launcher)
    if (not isinstance(hooks, dict) or any(not isinstance(hooks.get(e, []), list) for e in owned)
            or (tool == 'cursor' and cfg.get('version', 1) != 1)):
        raise ValueError(CONFLICT)
    installed = record is not None
    if installed:
        if meta.get('entries') == owned and 'agentgate' not in store.encode(hooks).lower():
            # The editor may already have removed our commands. Do not rewrite its new config.
            if action == 'disconnect' and read(state) == record and read(path) == original:
                state.unlink()
                return dict(installed=False, message='助手中已无接入命令，已清除本地登记。')
            if action == 'status':
                return dict(installed=True, repo=meta.get('repo', ''), message='未找到命令，请解除接入。')
            raise ValueError(CONFLICT)
        if (meta.get('entries') != owned or not isinstance(meta.get('repo'), str)
                or any(hooks.get(e, []).count(item) != 1 for e, item in owned.items())):
            raise ValueError(CONFLICT)
    elif 'agentgate' in store.encode(hooks).lower():
        raise ValueError(CONFLICT)
    if action == 'status':
        return dict(installed=installed, repo=meta.get('repo', ''), message='已登记，请重启助手并确认 Hooks。' if installed else '选择项目后可接入。')
    if installed != (action == 'disconnect'):
        raise ValueError(CONFLICT)
    if installed:
        for event, entry in owned.items():
            hooks[event].remove(entry)
            if not hooks[event] and event not in meta['existing']:
                del hooks[event]
        if not hooks and not meta['had_hooks']:
            cfg.pop('hooks', None)
        if tool == 'cursor' and not meta['had_version'] and (
                not hooks or store.digest(store.encode(hooks).encode()) == meta.get('original_hooks')):
            cfg.pop('version', None)
        message = '已解除接入。请重启助手。本机报告与配置备份已保留。'
    else:
        if not path.parent.is_dir():
            raise ValueError('请先安装并启动一次 '+LABEL[tool]+'，仅支持默认用户配置目录。')
        if cfg.get('disableAllHooks'):
            raise ValueError('助手已禁用 Hooks，未改动任何设置。')
        if not repo or not Path(repo).is_absolute() or core.root(repo) != Path(repo).resolve():
            raise ValueError('请选择可信 Git 仓库根目录。')
        root = Path(repo).resolve()
        core.rev(root)
        meta = dict(repo=str(root), common=core.common(root), entries=owned, existing=list(hooks),
                    had_hooks='hooks' in cfg, had_version='version' in cfg, created=original is None,
                    original_hooks=store.digest(store.encode(hooks).encode()), token=uuid.uuid4().hex)
        if tool == 'cursor':
            cfg['version'] = 1
        cfg['hooks'] = hooks
        for event, entry in owned.items():
            hooks.setdefault(event, []).append(entry)
        message = '已登记。请重启 '+LABEL[tool]+' 并审核 Hooks。完成一次真实修改后在控制台核实报告。'
    # Keep private backups out of both the repository and the report server.
    if original is not None:
        backup = store.HOME/'backups'/(tool+'-'+uuid.uuid4().hex+'.bak')
        backup.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with backup.open('xb') as f:
            f.write(original)
    if read(path) != original or read(state) != record:
        raise ValueError(CONFLICT)
    if not installed:
        store.atomic(state, store.encode(meta))
    try:
        if installed and not cfg and meta['created']:
            path.unlink()
        else:
            store.atomic(path, json.dumps(cfg, ensure_ascii=False, indent=2)+'\n')
    except Exception:
        if not installed:
            state.unlink(missing_ok=True)
        raise
    if installed:
        state.unlink()
    return dict(installed=not installed, message=message)


def process(tool, event, payload, notify=None):
    if event not in EVENTS[tool] or payload.get('hook_event_name', event) != event:
        return {}
    meta = parse(read(marker(tool)))
    if not meta:
        return {}
    repo = Path(meta['repo'])
    if tool == 'cursor':
        roots = payload.get('workspace_roots')
        if not isinstance(roots, list) or len(roots) != 1:
            return {}
        cwd, session = roots[0], payload.get('conversation_id')
    else:
        cwd, session = payload.get('cwd'), payload.get('session_id')
    if not isinstance(session, str) or not session or not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return {}
    # Avoid even invoking Git for other workspaces. Do not follow a nested repo or another worktree.
    where = Path(cwd).resolve()
    if not where.is_relative_to(repo) or core.root(where) != repo or core.common(repo) != meta['common']:
        return {}
    generation = payload.get('generation_id') if tool == 'cursor' else None
    key = store.sid(store.encode([tool, meta['token'], session, generation]))
    start = event == EVENTS[tool][0]
    with store.db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS assistant_turns (key TEXT PRIMARY KEY, at REAL, body TEXT)')
        db.execute('DELETE FROM assistant_turns WHERE at < ?', (time.time()-86400,))
        row = db.execute('SELECT body FROM assistant_turns WHERE key=?', (key,)).fetchone()
        db.execute('DELETE FROM assistant_turns WHERE key=?', (key,))
    if start:
        store.prune()
        task = core.baseline(repo, core.rev(repo), LABEL[tool]+' 自动复查 · 未声明需求范围', ['**'], [], key, True)
        with store.db() as db:
            db.execute('INSERT OR REPLACE INTO assistant_turns VALUES(?,?,?)', (key, time.time(), store.encode(task)))
        return {'continue': True} if tool == 'cursor' else {}
    if not row:
        return {}
    task = json.loads(row[0])
    if task['repo'] != str(repo) or task['common'] != meta['common']:
        raise ValueError(CONFLICT)
    if core.snapshot(repo, task['base'])[3] == task['baseline']:
        return {}
    report = core.check(task)
    risks = [f for f in report['findings'] if f['rule'] != 'evidence.missing']
    if risks and notify:
        notify()
    if risks and tool == 'claude':
        return {'systemMessage': 'AgentGate：发现需复核的变更，请打开本地控制台。未核对需求范围或执行测试。'}
    return {}


def dispatch(args, notify=None):
    # Hooks are advisory. Never block a prompt or send code, filenames or followups to the assistant.
    fallback = {'continue': True} if args == ['cursor', 'beforeSubmitPrompt'] else {}
    try:
        raw = sys.stdin.buffer.read(4*1024*1024+1)
        if len(raw) > 4*1024*1024:
            raise ValueError()
        out = process(*args, json.loads(raw), notify=notify)
    except Exception:
        out = {'systemMessage': 'AgentGate：自动复查未完成，请手动核对。'} if args[:1] == ['claude'] else fallback
    print(json.dumps(out or fallback), flush=True)
