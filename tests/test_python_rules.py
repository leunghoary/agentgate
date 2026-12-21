import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from agentgate.python_rules import analyze


def scan(before='', after=''):
    return analyze('test_cart.py', before, after)


class PythonRulesTests(unittest.TestCase):
    def test_deleted_assert_does_not_expose_source(self):
        findings = scan('def test_price():\n    assert price == 123, "private-text"',
                        'def test_price():\n    pass')
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]['rule'], 'python.test.assertion')
        self.assertEqual(findings[0]['line'], 2)
        self.assertEqual(findings[0]['path'], 'test_cart.py')
        for text in ('123', 'price', 'private-text'):
            self.assertNotIn(text, str(findings))

    def test_duplicate_assertion_and_replacement(self):
        self.assertEqual(len(scan('assert x\nassert x', 'assert x')), 1)
        self.assertEqual({f['rule'] for f in scan('assert x', 'assert True')},
                         {'python.test.constant', 'python.test.assertion'})
        self.assertEqual([f['rule'] for f in scan('self.assertEqual(x, 2)', 'self.assertFalse(False)')],
                         ['python.test.assertion', 'python.test.constant'])

    def test_test_removal_and_test_scope(self):
        before = ('class A:\n async def test_x(self):\n  self.assertEqual(x, 2)\n'
                  'class B:\n def test_x(self):\n  pass')
        after = 'class B:\n def test_x(self):\n  self.assertEqual(x, 2)'
        self.assertEqual([f['rule'] for f in scan(before, after)],
                         ['python.test.removed', 'python.test.assertion'])

    def test_skip_forms(self):
        for source in ('import pytest as pt\n@pt.mark.skip\ndef test_x(): pass',
                       '@pytest.mark.xfail(reason="private")\ndef test_x(): pass',
                       '@pytest.mark.skipif(x)\ndef test_x(): pass',
                       'from unittest import skipUnless\n@skipUnless(x, "x")\ndef test_y(): pass',
                       '@unittest.expectedFailure\ndef test_x(): pass',
                       'self.skipTest("x")', 'pytest.skip()', 'pytest.xfail()',
                       'from unittest import SkipTest\nraise SkipTest',
                       'raise unittest.SkipTest()', 'pytestmark = [pytest.mark.skip]'):
            with self.subTest(source=source):
                self.assertEqual([f['rule'] for f in scan(after=source)], ['python.test.skipped'])
                self.assertFalse(scan(source, '# comment\n' + source))

    def test_raises_and_swallowed_exception(self):
        self.assertEqual(scan('with pytest.raises(ValueError): f()')[0]['rule'], 'python.test.assertion')
        for handler in ('except: pass', 'except Exception as e: ...', 'except (OSError, BaseException): pass'):
            self.assertEqual(scan(after='try: f()\n' + handler)[0]['rule'], 'python.exception.suppressed')
        self.assertFalse(scan(after='try: f()\nexcept KeyError: pass\nexcept Exception: raise'))

    def test_reordering_formatting_comments_and_strings(self):
        old = 'def test_x():\n assert x == 2\n assert y\ndef test_y(): pass'
        new = 'def test_y(): pass\n\ndef test_x():\n assert y\n assert (x==2) # no change'
        self.assertFalse(scan(old, new))
        self.assertFalse(scan('"assert x"', '"pytest.skip()"\n# self.assertTrue(True)'))
        self.assertFalse(scan(after='thing.skip()\nfrom pytest import skip\nref = skip'))

    def test_invalid_and_oversized_do_not_look_clean(self):
        for text in ('def test_x(: pass', '\x00', '#' * (512 * 1024 + 1), 'pass\n' * 50001):
            with self.assertRaises(ValueError):
                scan(after=text)
            with self.assertRaises(ValueError):
                scan(before=text)


if __name__ == '__main__':
    unittest.main()
