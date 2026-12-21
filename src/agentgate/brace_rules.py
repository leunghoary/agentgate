"""Local Java and JS/TS token checks. No symbol resolution or test execution.

Compare file-level marker counts so line moves and formatting don't fire.
A replacement with the same number of markers may therefore go unnoticed.
"""
from collections import Counter, defaultdict
from pathlib import Path
import re


# rule -> (flag additions rather than removals, message, advice)
_RULES = {
    'test.assertion': (False, '测试断言调用减少', '核实关键行为仍有断言覆盖'),
    'test.removed': (False, '测试定义减少', '核对用例是否已迁移，并检查实际执行数量'),
    'test.skipped': (True, '新增跳过测试标记', '确认测试未被意外禁用'),
    'test.only': (True, '新增仅运行指定测试的标记', '恢复完整测试集并重新验证'),
    'transaction': (False, '移除了 @Transactional 注解', '核实事务边界和异常回滚是否仍然生效'),
    'type.ignore': (True, '新增 TypeScript 类型检查抑制指令', '确认抑制范围及原因，并复核类型错误'),
}
_JAVA_ASSERTS = set('''assertEquals assertNotEquals assertTrue assertFalse assertNull assertNotNull
    assertSame assertNotSame assertArrayEquals assertThat assertThrows assertThrowsExactly
    assertDoesNotThrow assertAll assertTimeout assertTimeoutPreemptively assertIterableEquals
    assertLinesMatch assertInstanceOf'''.split())
_JAVA_TESTS = {'Test', 'RepeatedTest', 'ParameterizedTest', 'TestFactory', 'TestTemplate'}
_JS_TESTS = {'it', 'test', 'xit', 'xtest', 'fit', 'ftest', 'describe', 'xdescribe', 'fdescribe'}
_REGEX_AFTER = {'', '(', '[', '{', ',', ':', ';', '=', '=>', '!', '&', '|', '?', 'return', 'throw', 'case'}
_TOKEN = re.compile(r'\s+|[\w$]+|//[^\n]*|/\*|=>|.')
_DIRECTIVE = re.compile(r'^\s*[/\*]*\s*@ts-(?:ignore|nocheck|expect-error)\b')
_PAIRS = {')': '(', '}': '{', ']': '['}


def _literal_end(text, pos, quote):
    # Skip literal contents, including template interpolations (heuristic).
    pos += len(quote)
    in_class = False
    while pos < len(text):
        char = text[pos]
        if char == '\\':
            pos += 2
            continue
        if char == '\n' and quote not in ('`', '"""'):
            break
        if quote == '/' and char in '[]':
            in_class = char == '['
        if not in_class and text.startswith(quote, pos):
            return pos + len(quote)
        pos += 1
    raise ValueError('未闭合的字面量')


def _tokens(text, java, found):
    if '\x00' in text:
        raise ValueError('内容不是文本')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    tokens, stack = [], []
    pos, line, previous = 0, 1, ''
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        tok, end = match.group(), match.end()
        if tok.startswith('//') or tok == '/*':
            if tok == '/*':
                stop = text.find('*/', end)
                if stop < 0:
                    raise ValueError('未闭合的注释')
                end = stop + 2
            if not java and _DIRECTIVE.match(text[pos + 2:end]):
                found['type.ignore'].append((line, tok[:2]))
        elif not tok.isspace():
            if tok in ('"', "'", '`') or (not java and tok == '/' and previous in _REGEX_AFTER):
                quote = '"""' if java and text.startswith('"""', pos) else tok
                end = _literal_end(text, pos, quote)
                tok = '<literal>'
            elif tok in _PAIRS:
                if not stack or stack.pop() != _PAIRS[tok]:
                    raise ValueError('括号不匹配')
            elif tok in ('(', '{', '['):
                stack.append(tok)
            if len(tokens) >= 200000:
                raise ValueError('标记过多')
            tokens.append((tok, line))
            previous = tok
        line += text.count('\n', pos, end)
        pos = end
    if stack:
        raise ValueError('括号不匹配')
    return tokens


def _markers(text, java):
    found = defaultdict(list)
    tokens = _tokens(text, java, found)
    words = [t[0] for t in tokens] + ['', '']
    for i, (word, line) in enumerate(tokens):
        if java:
            if word == '@':
                j = i + 1
                while words[j].isidentifier() and words[j + 1] == '.':  # fully qualified annotation
                    j += 2
                name = words[j]
                if name in _JAVA_TESTS:
                    found['test.removed'].append((line, name))
                elif name in ('Disabled', 'Ignore'):
                    found['test.skipped'].append((line, name))
                elif name == 'Transactional':
                    found['transaction'].append((line, name))
            elif word in _JAVA_ASSERTS and words[i + 1] == '(':
                found['test.assertion'].append((line, word))
        elif words[i - 1] != '.':  # don't treat e.g. regex.test() as a test
            if word == 'expect' and (words[i + 1] == '(' or words[i + 1:i + 4] == ['.', 'soft', '(']):
                found['test.assertion'].append((line, word))
            elif word in _JS_TESTS:
                j, modifiers = i + 1, set()
                while words[j] == '.':
                    modifiers.add(words[j + 1])
                    j += 2
                if j >= len(tokens) or words[j] != '(':
                    continue
                if 'describe' not in word and not modifiers.intersection({'beforeEach', 'afterEach', 'beforeAll', 'afterAll', 'use', 'step', 'extend'}):
                    found['test.removed'].append((line, word))
                if word.startswith('x') or modifiers.intersection({'skip', 'todo', 'fixme'}):
                    found['test.skipped'].append((line, word))
                if word.startswith('f') or 'only' in modifiers:
                    found['test.only'].append((line, word))
    return found


def analyze(path, before, after):
    ext = Path(path).suffix.lower()
    language = 'java' if ext == '.java' else 'typescript' if ext.endswith(('ts', 'tsx')) else 'javascript'
    old, new = (_markers(text, language == 'java') for text in (before, after))
    results = []
    for rule, (added, message, advice) in _RULES.items():
        source, other = (new[rule], old[rule]) if added else (old[rule], new[rule])
        delta = len(source) - len(other)
        if delta <= 0:
            continue
        # One finding per rule per file, with a representative line in the
        # relevant revision. Prefer a marker whose name also decreased.
        remaining = Counter(name for _, name in other)
        for line, name in source:
            remaining[name] -= 1
            if remaining[name] < 0:
                break
        side = '新版' if added else '旧版'
        results.append(dict(path=path, rule=language + '.' + rule, line=line,
                            level='H' if rule == 'transaction' else 'M',
                            message=f'{message}（{delta} 处，{side}参考行）', advice=advice))
    return results
