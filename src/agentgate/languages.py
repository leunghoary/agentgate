"""Language routing and per-file coverage of the actual Git diff (not the project)."""
from collections import Counter
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from . import brace_rules, python_rules

DOTNET = {'.cs', '.csproj', '.props', '.targets'}
LANGUAGES = {
    '.cs': ('C#', 'Roslyn'),
    **{ext: ('.NET', 'XML') for ext in DOTNET - {'.cs'}},
    '.py': ('Python', 'AST'),
    '.java': ('Java', '词法'),
    **{ext: ('JavaScript', '词法') for ext in ('.js', '.jsx', '.mjs', '.cjs')},
    **{ext: ('TypeScript', '词法') for ext in ('.ts', '.tsx', '.mts', '.cts')},
}
MANIFESTS = {'pom.xml': ('Maven', 'XML'), 'package.json': ('npm', 'JSON'),
             'requirements.txt': ('Python', '依赖清单')}
# Documents and static assets do not claim source coverage, but shouldn't
# make an otherwise complete code comparison fail.
ASSETS = {'.txt', '.md', '.rst', '.jpg', '.jpeg', '.gif', '.png', '.webp', '.ico', '.pdf'}


def identify(path):
    p = Path(path)
    return MANIFESTS.get(p.name.lower()) or LANGUAGES.get(p.suffix.lower(), ('其他', '仅路径'))


def is_asset(path):
    return Path(path).suffix.lower() in ASSETS and identify(path)[0] == '其他'


def coverage(paths, inspected, findings):
    # Count a path only once across working/staged/committed layers. An error
    # in any layer takes precedence over a successful comparison elsewhere.
    failed = {f.get('path') for f in findings if f['rule'] in
              ('incomplete.file', 'incomplete.parse', 'analysis.incomplete', 'incomplete.roslyn')}
    rows, counts = [], Counter()
    for path in sorted(paths):
        lang, method = identify(path)
        if path in failed or (lang == 'C#' and '' in failed):
            status, method = 'incomplete', '未完成'
        elif path not in inspected or method == '仅路径':
            status, method = 'path_only', '仅路径'
        else:
            status = 'checked'
        counts[f'{lang} {method}' if lang != '其他' else method] += 1
        rows.append(dict(path=path, language=lang, method=method, status=status))
    summary = ' · '.join(f'{k} {n}' for k, n in sorted(counts.items())) or '无变更文件'
    return dict(summary=summary, files=rows)


def _manifest(lang, text):
    if lang == 'npm':
        data = json.loads(text or '{}')
        if not isinstance(data, dict):
            raise ValueError('package.json must be an object')
        return {k: data.get(k) for k in ('dependencies', 'devDependencies', 'peerDependencies',
                                        'optionalDependencies', 'overrides', 'resolutions')}
    if lang == 'Maven':
        root = ET.fromstring(text or '<project/>')
        def signature(node):
            return (node.tag, (node.text or '').strip(), tuple(signature(c) for c in node))
        return [signature(n) for n in root.iter() if n.tag.split('}')[-1] in ('dependency', 'properties', 'parent')]
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')]


def analyze(path, before, after):
    lang, method = identify(path)
    if method == 'AST':
        return python_rules.analyze(path, before, after)
    if method == '词法':
        return brace_rules.analyze(path, before, after)
    if Path(path).name.lower() not in MANIFESTS:
        raise ValueError('No analyzer')
    if _manifest(lang, before) == _manifest(lang, after):
        return []
    return [dict(path=path, rule=lang.lower()+'.dependency', level='M',
                 message=lang+' 依赖声明或关联配置变化', advice='核对版本、兼容性及实际解析的依赖')]
