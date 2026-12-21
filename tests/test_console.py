import http.client
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from agentgate import console


class ConsoleTests(unittest.TestCase):
    def test_read_only_and_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/'checks.sqlite3'
            self.assertEqual(console.snapshot(db), [])
            self.assertFalse(db.exists())
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute('CREATE TABLE reports(created REAL,body TEXT)')
                for i, repo in enumerate(('/one/shop', '/other/shop', '/one/shop')):
                    record = dict.fromkeys(console.FIELDS, '')
                    record.update(repo=repo, id=str(i), report='/fixture/original.md', extra='secret')
                    conn.execute('INSERT INTO reports VALUES(?,?)', (i, json.dumps(record)))
            before = db.read_bytes()
            rows = console.snapshot(db)
            self.assertEqual(before, db.read_bytes())
            self.assertEqual([r['id'] for r in rows], ['2', '1', '0'])
            self.assertEqual(rows[0]['group'], rows[2]['group'])
            self.assertNotEqual(rows[0]['group'], rows[1]['group'])
            self.assertNotIn('secret', str(rows))
            self.assertNotIn('/', str(rows))

    def setUp(self):
        self.http = console.server()
        self.addCleanup(self.http.server_close)
        threading.Thread(target=self.http.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.http.shutdown)

    def get(self, path, **headers):
        with closing(http.client.HTTPConnection(*self.http.server_address, timeout=3)) as conn:
            conn.request('GET',path, headers=headers)
            response=conn.getresponse()
            self.assertEqual(response.getheader('Cache-Control'), 'no-store')
            self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
            return response.status, response.read().decode()

    @patch.object(console, 'snapshot', side_effect=AssertionError('demo must not read local reports'))
    def test_portable_demo_is_independent(self, mock):
        code, demo = self.get('/demo.html')
        self.assertEqual(code, 200)
        self.assertEqual(demo, console.page(True))
        self.assertIn("connect-src 'none'",demo)
        self.assertIn('虚构数据',demo)
        for token in ('fetch(', '127.0.0.1', str(Path.home()), 'sample-private-repo', 'X-AgentGate', self.http.prefix):
            self.assertNotIn(token,demo)
        self.assertNotIn('orbit-shop', self.get(self.http.prefix)[1])
        mock.assert_not_called()

    @patch.object(console, 'snapshot', return_value=[{'id':'local-only'}])
    def test_private_route_and_origin(self, mock):
        path = self.http.prefix+'reports'
        auth = {'X-AgentGate':'dashboard'}
        for invalid in ('/', '/reports','/demo.html/reports','/../checks.sqlite3', '/.agentgate'):
            self.assertEqual(self.get(invalid, **auth)[0], 404)
        self.assertEqual(self.get(path)[0], 404)
        for field in ('Host','Origin'):
            self.assertEqual(self.get(path, **auth, **{field:'elsewhere.invalid'})[0],403)
        mock.assert_not_called()
        status, text = self.get(path, **auth)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(text),mock.return_value)
        mock.side_effect = sqlite3.OperationalError('/fixture/path')
        status, text = self.get(path, **auth)
        self.assertEqual(status, 503)
        self.assertNotIn('/fixture/path',text)
