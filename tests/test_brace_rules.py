import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from agentgate.brace_rules import analyze


class BraceRulesTests(unittest.TestCase):
    def rules(self, path, before, after):
        findings = analyze(path, before, after)
        for item in findings:
            self.assertEqual(set(item), {'path', 'rule', 'line', 'level', 'message', 'advice'})
            self.assertEqual(item['path'], path)
            self.assertGreaterEqual(item['line'], 1)
            self.assertIn(item['level'], ('H', 'M'))
            self.assertNotIn('sensitiveMarker', str(item))
        return {item['rule']: item['line'] for item in findings}

    def test_java_assertion_and_transaction(self):
        before = '''class InventoryTest {
          @org.springframework.transaction.annotation.Transactional
          @Test void price() {
            Assertions.assertEquals /* check */ (
              123, sensitiveMarker);
          }
        }'''
        after = '''class InventoryTest {
          @Test void price() { /* assertEquals(123, sensitiveMarker); */ }
        }'''
        self.assertEqual(self.rules('InventoryTest.java', before, after),
                         {'java.transaction': 2, 'java.test.assertion': 4})

    def test_java_removed_and_skipped(self):
        self.assertEqual(self.rules('X.java', '@org.junit.Test\nvoid a(){}', 'void a(){}'),
                         {'java.test.removed': 1})
        for marker in ('@Ignore', '@org.junit.jupiter.api.Disabled("reason")'):
            self.assertEqual(self.rules('X.java', '@Test void x(){}', marker + '\n@Test void x(){}'),
                             {'java.test.skipped': 1})

    def test_javascript_typescript_extensions(self):
        for lang, extensions in [('javascript', ('js', 'jsx', 'cjs', 'mjs')),
                                 ('typescript', ('ts', 'tsx', 'cts', 'mts'))]:
            for ext in extensions:
                with self.subTest(ext=ext):
                    before = 'test("sensitiveMarker", () => {\n expect\n(5).toBe(5)\n});'
                    after = 'test /* hi */ .skip\n("name", () => {})'
                    path = 'checkout.test.' + ext
                    self.assertEqual(self.rules(path, before, after),
                                     {lang + '.test.skipped': 1, lang + '.test.assertion': 2})
                    self.assertEqual(self.rules(path, before, ''),
                                     {lang + '.test.removed': 1, lang + '.test.assertion': 2})

    def test_only_skip_and_typescript_suppression(self):
        code = '''// @ts-nocheck
        describe.only('focus', () => {
           it.concurrent.skip('temp', async () => {})
        })'''
        self.assertEqual(self.rules('cart.tsx', '', code),
                         {'typescript.type.ignore': 1, 'typescript.test.only': 2, 'typescript.test.skipped': 3})
        for directive in ('// @ts-ignore', '/* @ts-expect-error: temporarily */'):
            self.assertEqual(self.rules('a.ts', '', directive), {'typescript.type.ignore': 1})
        self.assertEqual(self.rules('a.js', '', "xit('x', () => {})"), {'javascript.test.skipped': 1})

    def test_ignore_comments_and_strings(self):
        java = '''// @Test @Disabled
        String s = "@Test assertEquals(x, y)";
        String t = """
        @Transactional
        assertTrue(a);
        """;
        /* @Test
           @Transactional */'''
        js = r'''const foo = 'it.skip(\'x\')'; const txt = "test.only(\"a\")";
        const source = `// @ts-ignore
          expect(x).toBe(1)`;
        /* expect(x); test.skip('x'); */
        const pattern = /it.skip(hello)[/]/g;
        pattern.test(x);
        const component = <span>{value / 2}</span>;'''
        for path, text in [('T.java', java), ('f.tsx', js)]:
            self.assertEqual(analyze(path, '', text), [])
            self.assertEqual(analyze(path, text, ''), [])

    def test_reformat_and_reorder_do_not_report(self):
        self.assertEqual(analyze('Test.java', '@Test void f(){ assertTrue(x); assertFalse(y); }',
                                 '@Test\nvoid f(){ assertFalse(y); /* note */ assertTrue\n(x); }'), [])
        self.assertEqual(analyze('t.js', 'it("a", () => { expect(x).toBe(true) })',
                                 'it ( "a", () => {\n expect /* note */ (x).toBe(true);\n})'), [])

    def test_obviously_broken_files_are_incomplete(self):
        for text in ('/* unfinished', 'expect(x', 'foo(]', 'class X {', 'let s = "', '\0'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                analyze('f.ts', '', text)


if __name__ == '__main__':
    unittest.main()
