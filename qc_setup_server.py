#!/usr/bin/env python3
"""qc-tools 設定ツール（対話サーバー / 非対話CLI）

対話モード（既定）:
    python3 qc_setup_server.py <project_dir>

非対話モード（GUIなし・CI向け）:
    python3 qc_setup_server.py <project_dir> --non-interactive --cms wp --blog --skip A5,B10
    python3 qc_setup_server.py <project_dir> --config '{"cms":"wp","blog":true,"skip":["A5"]}'
"""
import sys, json, os, re, argparse, secrets, webbrowser, threading, signal
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

QC_DIR = Path.home() / '.qc-tools'
GLOBAL_CONFIG = QC_DIR / 'config.json'
SETUP_HTML = QC_DIR / 'qc-setup.html'
PORT = 0                 # OS に空きポートを割り当てさせる（固定ポート競合を防ぐ）
IDLE_TIMEOUT = 600       # 未保存で放置された場合に自動終了するまでの秒数
MAX_BODY = 64 * 1024     # /save リクエストボディの上限

ALLOWED_CMS = {'wp', 'static'}
ITEM_ID = re.compile(r'^[A-J]([1-9]|1[0-9])$')

_server = None
_watchdog = None
_token = None            # ワンタイムトークン（対話モードのみ）
_project_dir = None


class ConfigError(ValueError):
    pass


def validate_config(raw):
    """UI / CLI 共通の設定検証。不正なら ConfigError を送出する。
    戻り値 (project用config, pagespeed_api_key or None)。
    api_key が空文字/未指定なら None（＝既存キーを上書きしない）。"""
    if not isinstance(raw, dict):
        raise ConfigError('設定はオブジェクトである必要があります')
    allowed = {'pagespeed_api_key', 'preset', 'cms', 'blog', 'skip', 'notes'}
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f'未知の項目: {", ".join(sorted(unknown))}')

    api_key = raw.get('pagespeed_api_key')
    if api_key is not None and not isinstance(api_key, str):
        raise ConfigError('pagespeed_api_key は文字列である必要があります')

    cms = raw.get('cms', 'wp')
    if cms not in ALLOWED_CMS:
        raise ConfigError(f'cms は {sorted(ALLOWED_CMS)} のいずれか（実際: {cms!r}）')

    blog = raw.get('blog', False)
    if not isinstance(blog, bool):
        raise ConfigError('blog は真偽値である必要があります')

    preset = raw.get('preset', 'custom')
    if not isinstance(preset, str) or len(preset) > 40:
        raise ConfigError('preset は40文字以内の文字列である必要があります')

    skip = raw.get('skip', [])
    if not isinstance(skip, list):
        raise ConfigError('skip は配列である必要があります')
    clean_skip = []
    for s in skip:
        if not isinstance(s, str) or not ITEM_ID.match(s):
            raise ConfigError(f'skip の項目IDが不正です: {s!r}')
        clean_skip.append(s)

    notes = raw.get('notes', '')
    if not isinstance(notes, str) or len(notes) > 2000:
        raise ConfigError('notes は2000文字以内の文字列である必要があります')

    config = {'preset': preset, 'cms': cms, 'blog': blog, 'skip': clean_skip, 'notes': notes}
    key = api_key if (isinstance(api_key, str) and api_key.strip()) else None
    return config, key


def write_config(project_dir, config, pagespeed_api_key):
    # APIキーはプロジェクト設定ではなくグローバル config.json に置く（秘密情報）。
    if pagespeed_api_key is not None:
        gc = {}
        if GLOBAL_CONFIG.exists():
            try:
                gc = json.loads(GLOBAL_CONFIG.read_text())
            except Exception:
                gc = {}
        gc['pagespeed_api_key'] = pagespeed_api_key
        GLOBAL_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        with open(GLOBAL_CONFIG, 'w', encoding='utf-8') as f:
            json.dump(gc, f, ensure_ascii=False, indent=2)
    path = Path(project_dir) / '.qc-config.json'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    return path


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _origin_ok(self):
        # 別オリジンからの CSRF を防ぐ：Origin があれば自オリジン限定
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        return not origin or origin == f'http://{host}'

    def _token_ok(self):
        # ワンタイムトークン一致を要求（悪意あるローカルページからの操作を防ぐ）
        supplied = self.headers.get('X-QC-Token') or ''
        if not supplied:
            supplied = (parse_qs(urlparse(self.path).query).get('t') or [''])[0]
        return _token is not None and secrets.compare_digest(supplied, _token)

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/info':
            if not self._token_ok():
                return self._json(403, {'error': 'invalid token'})
            has_key = False
            if GLOBAL_CONFIG.exists():
                try:
                    has_key = bool(json.loads(GLOBAL_CONFIG.read_text()).get('pagespeed_api_key', ''))
                except Exception:
                    pass
            # 既存の .qc-config.json があれば内容も返し、画面に復元させる。
            # 返さないと再度開くたび既定プリセットから選び直しになり、
            # 「前回の設定を土台に1項目だけ変える」ができない。
            current = None
            try:
                p = Path(_project_dir) / '.qc-config.json'
                if p.exists():
                    raw = json.loads(p.read_text())
                    # 表示に必要なキーだけ渡す（APIキーは project 側には保存していない）
                    current = {k: raw.get(k) for k in ('preset', 'cms', 'blog', 'skip', 'notes') if k in raw}
            except Exception:
                current = None
            # APIキーの値そのものはブラウザへ返さない（露出防止）。有無だけ返す。
            return self._json(200, {'project': _project_dir, 'has_pagespeed_api_key': has_key, 'current': current})
        # それ以外は設定 HTML を返す（静的資産・トークン不要）
        try:
            content = SETUP_HTML.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'qc-setup.html not found in ~/.qc-tools/')

    def do_POST(self):
        if urlparse(self.path).path != '/save':
            self.send_response(404)
            self.end_headers()
            return
        if not self._origin_ok():
            return self._json(403, {'error': 'bad origin'})
        if not self._token_ok():
            return self._json(403, {'error': 'invalid token'})
        length = int(self.headers.get('Content-Length', 0) or 0)
        if length > MAX_BODY:
            return self._json(413, {'error': 'body too large'})
        body = self.rfile.read(length)
        try:
            config, key = validate_config(json.loads(body))
        except (json.JSONDecodeError, ConfigError) as e:
            return self._json(400, {'error': f'設定が不正です: {e}'})
        try:
            path = write_config(_project_dir, config, key)
        except Exception:
            return self._json(500, {'error': '設定の保存に失敗しました'})
        self._json(200, {'ok': True, 'path': str(path)})
        if _watchdog is not None:
            _watchdog.cancel()
        threading.Thread(target=_server.shutdown, daemon=True).start()


def run_server(project_dir):
    global _server, _watchdog, _token
    _token = secrets.token_urlsafe(24)
    _server = HTTPServer(('127.0.0.1', PORT), Handler)
    actual_port = _server.server_address[1]
    url = f'http://127.0.0.1:{actual_port}/?t={_token}'

    def _shutdown(*_):
        threading.Thread(target=_server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    _watchdog = threading.Timer(IDLE_TIMEOUT, _shutdown)
    _watchdog.daemon = True
    _watchdog.start()

    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    print(f'設定画面を開いています... {url}')
    print(f'プロジェクト: {project_dir}')
    print(f'ブラウザで設定を完了・保存してください（{IDLE_TIMEOUT // 60}分間保存されない場合は自動終了します）。')
    _server.serve_forever()
    if _watchdog is not None:
        _watchdog.cancel()
    print(f'✅ 設定サーバーを終了しました（保存した場合: {project_dir}/.qc-config.json）')


def run_cli(project_dir, ns):
    if ns.config:
        raw = json.loads(ns.config)
    else:
        raw = {
            'cms': ns.cms,
            'blog': ns.blog,
            'preset': ns.preset,
            'skip': [s for s in (ns.skip.split(',') if ns.skip else []) if s],
            'notes': ns.notes or '',
        }
        if ns.pagespeed_api_key is not None:
            raw['pagespeed_api_key'] = ns.pagespeed_api_key
    config, key = validate_config(raw)
    target = Path(project_dir) / '.qc-config.json'
    if target.exists() and not ns.force:
        raise ConfigError(f'{target} は既に存在します（上書きするには --force）')
    path = write_config(project_dir, config, key)
    print(f'✅ 設定を書き出しました: {path}')


def main():
    global _project_dir
    ap = argparse.ArgumentParser(description='qc-tools 設定（対話サーバー / 非対話CLI）')
    ap.add_argument('project_dir', nargs='?', default=os.getcwd())
    ap.add_argument('--non-interactive', action='store_true', help='GUIを使わず設定を書き出す')
    ap.add_argument('--config', help='設定JSON文字列（指定時は他フラグより優先）')
    ap.add_argument('--cms', choices=sorted(ALLOWED_CMS), default='wp')
    ap.add_argument('--blog', action='store_true')
    ap.add_argument('--preset', default='custom')
    ap.add_argument('--skip', default='', help='スキップ項目ID（カンマ区切り 例: A5,B10）')
    ap.add_argument('--notes', default='')
    ap.add_argument('--pagespeed-api-key', dest='pagespeed_api_key', default=None)
    ap.add_argument('--force', action='store_true', help='既存 .qc-config.json を上書き')
    ns = ap.parse_args()
    _project_dir = ns.project_dir

    if ns.non_interactive or ns.config:
        try:
            run_cli(ns.project_dir, ns)
        except (ConfigError, json.JSONDecodeError) as e:
            print(f'❌ {e}', file=sys.stderr)
            sys.exit(2)
    else:
        run_server(ns.project_dir)


if __name__ == '__main__':
    main()
