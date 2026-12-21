"""Read-only, loopback-only dashboard. The portable demo has no local adapter."""
import hashlib
import json
import secrets
import sqlite3
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .store import DB

FIELDS = ('id', 'task_id', 'title', 'checked_at', 'base', 'changed_files', 'findings',
          'evidence', 'complete', 'result', 'delta', 'scope', 'extensions')

UI = Path(__file__).with_name('ui')
DEMO = 'AgentGate-演示版.html'


def snapshot(db=DB):
    if not db.exists():
        return []
    records = []
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro', uri=True, timeout=2)) as conn:
        for (body,) in conn.execute('SELECT body FROM reports ORDER BY created DESC, rowid DESC'):
            r = json.loads(body)
            row = {k: r[k] for k in FIELDS}
            coverage = r.get('coverage')
            if isinstance(coverage, dict):
                # Older reports lack coverage. Forward only display fields, not raw analyzer data.
                row['coverage'] = dict(summary=coverage.get('summary', ''), files=[
                    {k: item.get(k, '') for k in ('path', 'language', 'method', 'status')}
                    for item in coverage.get('files', []) if isinstance(item, dict)
                ])
            row['repo'] = Path(r['repo']).name
            # Keep same-named worktrees distinct and filters stable across refreshes.
            row['group'] = hashlib.sha256(r['repo'].encode()).hexdigest()[:16]
            records.append(row)
    return records


def page(demo=False, standalone=False):
    def read(name):
        return (UI / name).read_text(encoding='utf-8')
    return (read('index.html').replace('/*STYLES*/', read('style.css'))
            .replace('/*SOURCE*/', read('demo.js' if demo else 'local.js'))
            .replace('/*APP*/', ('const standalone = true;\n' if standalone else '')+read('app.js')).replace('CONNECT_SRC', "'none'" if demo else "'self'"))


def export_demo():
    dest = UI.parents[2] / DEMO
    dest.write_text(page(True), encoding='utf-8')
    print('离线演示版：', dest)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log the private URL.

    def reply(self, code, content='', kind='text/plain'):
        body = content.encode('utf-8')
        self.send_response(code)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', kind+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        host = '127.0.0.1:'+str(self.server.server_port)
        if self.headers.get('Host') != host or self.headers.get('Origin', 'http://'+host) != 'http://'+host:
            return self.reply(403)
        path = urlsplit(self.path).path
        if path == '/demo.html':
            return self.reply(200, page(True), 'text/html')
        if path == self.server.prefix:
            return self.reply(200, page(standalone=self.server.standalone), 'text/html')
        if path == self.server.prefix+'reports' and self.headers.get('X-AgentGate') == 'dashboard':
            try:
                return self.reply(200, json.dumps(snapshot(), ensure_ascii=False), 'application/json')
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                return self.reply(503, '无法读取本机报告库')
        return self.reply(404)


def server(port=0, standalone=False):
    http = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    http.standalone = standalone
    http.prefix = '/' + secrets.token_urlsafe(24) + '/'
    return http


def serve(port, no_open):
    with server(port) as http:
        url = 'http://127.0.0.1:'+str(http.server_port)+http.prefix
        print('AgentGate · 仅在本机可用，请勿分享本机链接。按 Ctrl+C 关闭。', flush=True)
        print(url, flush=True)
        if not no_open:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
