#!/usr/bin/env python3
"""qc-tools 初回設定サーバー - Usage: python3 qc_setup_server.py <project_dir>"""
import sys, json, os, webbrowser, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

PROJECT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
SETUP_HTML = Path.home() / '.qc-tools' / 'qc-setup.html'
PORT = 3939
_server = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == '/info':
            config_path = Path.home() / '.qc-tools' / 'config.json'
            api_key = ''
            if config_path.exists():
                try:
                    api_key = json.load(open(config_path)).get('pagespeed_api_key', '')
                except Exception:
                    pass
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({'project': PROJECT_DIR, 'pagespeed_api_key': api_key}).encode())
        else:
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

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_POST(self):
        if self.path == '/save':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            try:
                config = json.loads(body)
                pagespeed_api_key = config.pop('pagespeed_api_key', None)
                if pagespeed_api_key is not None:
                    global_config_path = Path.home() / '.qc-tools' / 'config.json'
                    global_config = {}
                    if global_config_path.exists():
                        try:
                            global_config = json.loads(global_config_path.read_text())
                        except Exception:
                            pass
                    global_config['pagespeed_api_key'] = pagespeed_api_key
                    with open(global_config_path, 'w', encoding='utf-8') as f:
                        json.dump(global_config, f, ensure_ascii=False, indent=2)
                config_path = Path(PROJECT_DIR) / '.qc-config.json'
                with open(config_path, 'w', encoding='utf-8') as f:
                    json.dump(config, f, ensure_ascii=False, indent=2)
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps({'ok': True, 'path': str(config_path)}).encode())
                threading.Thread(target=_server.shutdown, daemon=True).start()
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())
        else:
            self.send_response(404)
            self.end_headers()


def main():
    global _server
    _server = HTTPServer(('localhost', PORT), Handler)
    threading.Timer(0.5, lambda: webbrowser.open(f'http://localhost:{PORT}/')).start()
    print(f'設定画面を開いています... http://localhost:{PORT}/')
    print(f'プロジェクト: {PROJECT_DIR}')
    print('ブラウザで設定を完了・保存してください。')
    _server.serve_forever()
    print(f'✅ 設定を保存しました: {PROJECT_DIR}/.qc-config.json')


if __name__ == '__main__':
    main()
