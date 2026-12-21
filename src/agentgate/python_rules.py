"""Compare Python syntax without importing or executing the inspected project."""
import ast
import warnings
from collections import Counter
from hashlib import sha256


# Deleted markers point to the old file. Newly introduced markers point to the new one.
_REMOVED = {
    'test.assertion': ('原版本中的断言已删除或替换', '确认关键行为仍有有效断言覆盖'),
    'test.removed': ('原版本中的测试函数已删除或改名', '核对测试收集结果和覆盖范围'),
}
_ADDED = {
    'test.skipped': ('新增或更改跳过测试或预期失败标记', '确认跳过条件合理，并核对实际执行的测试数量'),
    'test.constant': ('新增恒真断言', '改为验证实际结果'),
    'exception.suppressed': ('新增空的宽泛异常处理', '核实是否需要记录、处理或重新抛出异常'),
}
_SKIP = {'pytest.mark.skip', 'pytest.mark.skipif', 'pytest.mark.xfail', 'pytest.skip',
         'pytest.xfail', 'unittest.skip', 'unittest.skipIf', 'unittest.skipUnless',
         'unittest.SkipTest', 'unittest.expectedFailure', 'self.skipTest'}


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _name(node.value) + '.' + node.attr
    return ''


def _signature(node):
    # Bound retained memory even for nested assertions and long string literals.
    return sha256(ast.dump(node).encode('utf-8')).digest()


def _broad(node):
    if isinstance(node, ast.Tuple):
        return any(_broad(item) for item in node.elts)
    return node is None or _name(node) in {'Exception', 'BaseException', 'builtins.Exception', 'builtins.BaseException'}


class _Markers(ast.NodeVisitor):
    def __init__(self, tree):
        self.scope = ()
        self.markers = []
        self.aliases = {}
        for count, node in enumerate(ast.walk(tree), 1):
            if count > 50000:
                raise ValueError('Python AST 过大')
            if isinstance(node, ast.ImportFrom) and node.module in {'pytest', 'unittest'} and not node.level:
                for item in node.names:
                    self.aliases[item.asname or item.name] = node.module + '.' + item.name
            elif isinstance(node, ast.Import):
                for item in node.names:
                    if item.asname and item.name in {'pytest', 'unittest'}:
                        self.aliases[item.asname] = item.name
        self.visit(tree)

    def name(self, node):
        root, dot, tail = _name(node).partition('.')
        return self.aliases.get(root, root) + dot + tail

    def mark(self, rule, node, signature=''):
        if len(self.markers) >= 2000:
            raise ValueError('Python 检查项过多')
        self.markers.append(((rule, self.scope, signature), node.lineno))

    def visit_FunctionDef(self, node):
        if node.name.startswith('test'):
            self.mark('test.removed', node, node.name)
        self.visit_ClassDef(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.scope += (node.name,)
        for decorator in node.decorator_list:
            self.bare_skip(decorator)
        self.generic_visit(node)
        self.scope = self.scope[:-1]

    def visit_Assert(self, node):
        self.mark('test.assertion', node, _signature(node.test))
        if isinstance(node.test, ast.Constant) and node.test.value is True:
            self.mark('test.constant', node)
        self.generic_visit(node)

    def visit_Call(self, node):
        name = self.name(node.func)
        if name in _SKIP:
            self.mark('test.skipped', node, _signature(node))
        elif name == 'pytest.raises' or name.startswith('self.assert'):
            self.mark('test.assertion', node, _signature(node))
            if node.args and isinstance(node.args[0], ast.Constant):
                if ((name == 'self.assertTrue' and node.args[0].value is True) or
                        (name == 'self.assertFalse' and node.args[0].value is False)):
                    self.mark('test.constant', node)
        self.generic_visit(node)

    def bare_skip(self, node):
        # A marker such as @pytest.mark.skip works without parentheses.
        if isinstance(node, (ast.Name, ast.Attribute)) and self.name(node) in _SKIP:
            self.mark('test.skipped', node, _signature(node))

    def visit_Raise(self, node):
        if self.name(node.exc) == 'unittest.SkipTest':
            self.bare_skip(node.exc)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if any(_name(target) == 'pytestmark' for target in node.targets):
            for value in getattr(node.value, 'elts', [node.value]):
                self.bare_skip(value)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if _broad(node.type) and all(isinstance(s, ast.Pass) or
                (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
                for s in node.body):
            self.mark('exception.suppressed', node)
        self.generic_visit(node)


def _scan(text):
    if len(text) > 512 * 1024:
        raise ValueError('Python 文件过大')
    try:
        # Parser warnings may otherwise echo a source line on stderr.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            tree = ast.parse(text)
        return _Markers(tree).markers
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        raise ValueError('Python 语法解析不完整') from None


def analyze(path, before, after):
    """Return changes to syntax markers, ignoring comments, formatting and ordering."""
    old, new = _scan(before), _scan(after)
    findings = []
    for source, target, rules in ((old, new, _REMOVED), (new, old, _ADDED)):
        remaining = Counter(key for key, _ in target)
        for key, line in source:
            rule = key[0]
            if rule not in rules:
                continue
            if remaining[key]:
                remaining[key] -= 1
                continue
            message, advice = rules[rule]
            findings.append(dict(path=path, line=line, level='M', rule='python.' + rule,
                                 message=message, advice=advice))
    return findings
