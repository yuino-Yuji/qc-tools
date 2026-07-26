#!/usr/bin/env python3
"""
品質チェック結果を Google Sheets に書き込む
Usage: python3 qc_sheets_writer.py <results_json_path>

シート構造:
  行1        : サイト URL
  行2        : 列見出し（No | カテゴリ | チェック項目 | 判定 | 備考）
  行3        : ▼ 構築後チェック項目（自動）  ← セクションヘッダー（チェック日時付き）
  行4〜15    : 構築後自動チェック項目 12件
  行16       : ▼ 構築後目視確認チェック項目
  行17〜23   : 構築後目視チェック項目 7件
  行24       : ▼ サーバーアップ後チェック項目（自動）
  行25〜55   : サーバーアップ後自動チェック項目 31件
  行56       : ▼ サーバーアップ後目視確認チェック項目
  行57〜72   : サーバーアップ後目視チェック項目 16件（完全手動のみ）

フェーズ（phase）の値:
  build         → 構築後（自動）セクション
  build_visual  → 構築後目視確認セクション
  server        → サーバーアップ後（自動）セクション
  server_visual → サーバーアップ後目視確認セクション
"""

import sys
import json
import os
import gspread
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import pickle
from urllib.parse import urlparse

CREDS_PATH    = os.path.expanduser('~/.qc-tools/sheets_credentials.json')
TOKEN_PATH    = os.path.expanduser('~/.qc-tools/sheets_token.pickle')
SITE_MAP_PATH = os.path.expanduser('~/.qc-tools/site_sheets.json')

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

# ── セクション別チェック項目定義は項目マスター（qc_items.py）から読む ──
# 項目定義を1ファイルに一元化し、複数ファイルでの重複・不整合を避ける（BUG-034）。
from qc_items import (
    BUILD_ITEMS, BUILD_VISUAL_ITEMS, SERVER_ITEMS, SERVER_VISUAL_ITEMS, PHASE_SECTIONS,
)

PHASE_TITLES = {
    'build':         '▼ 構築後チェック項目（自動）',
    'build_visual':  '▼ 構築後目視確認チェック項目',
    'server':        '▼ サーバーアップ後チェック項目（自動）',
    'server_visual': '▼ サーバーアップ後目視確認チェック項目',
}

# ── 行番号を動的に計算 ──────────────────────────────────────────────
# 行1: サイト、行2: 列見出し、行3〜: セクション

PHASE_HEADER_ROW = {}  # phase → セクションヘッダーの行番号
ITEM_TO_ROW = {}       # キー → 行番号

_cur = 2  # 列見出し行
for _phase in ('build', 'build_visual', 'server', 'server_visual'):
    _cur += 1                              # セクションヘッダー行
    PHASE_HEADER_ROW[_phase] = _cur
    _start = _cur + 1
    for _i, (_key, _, _) in enumerate(PHASE_SECTIONS[_phase]):
        ITEM_TO_ROW[_key] = _start + _i
    _cur = _start + len(PHASE_SECTIONS[_phase]) - 1

VERDICT_COL = 4   # D: 判定
NOTE_COL    = 5   # E: 備考 / セクションヘッダー行ではチェック日時


# ── ユーティリティ ────────────────────────────────────────────────────

def get_domain(url: str) -> str:
    parsed = urlparse(url)
    return parsed.netloc or url


def load_site_map() -> dict:
    if os.path.exists(SITE_MAP_PATH):
        with open(SITE_MAP_PATH, encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_site_map(site_map: dict):
    with open(SITE_MAP_PATH, 'w', encoding='utf-8') as f:
        json.dump(site_map, f, ensure_ascii=False, indent=2)


def get_credentials():
    creds = None
    if os.path.exists(TOKEN_PATH):
        with open(TOKEN_PATH, 'rb') as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, 'wb') as token:
            pickle.dump(creds, token)
    return creds


def create_sheet_for_site(domain: str, url: str, gc, creds) -> str:
    sheets_service = build('sheets', 'v4', credentials=creds)
    result = sheets_service.spreadsheets().create(body={
        'properties': {'title': f'QC_{domain}'}
    }).execute()
    sheet_id = result['spreadsheetId']

    sh = gc.open_by_key(sheet_id)
    ws = sh.sheet1

    all_rows = [
        ['サイト:', url, '', '', ''],
        ['No', 'カテゴリ', 'チェック項目', '判定', '備考'],
    ]
    for phase in ('build', 'build_visual', 'server', 'server_visual'):
        all_rows.append([PHASE_TITLES[phase], '', '', 'チェック日時：', '未実施'])
        for key, cat, label in PHASE_SECTIONS[phase]:
            all_rows.append([key, cat, label, '', ''])

    ws.update(all_rows, f'A1:E{len(all_rows)}')

    print(f'✅ 新しいシートを作成しました: QC_{domain}')
    print(f'   URL: https://docs.google.com/spreadsheets/d/{sheet_id}/')
    return sheet_id


def main():
    if len(sys.argv) < 2:
        print('Usage: qc_sheets_writer.py <results_json_path>')
        sys.exit(1)

    results_path = sys.argv[1]

    if not os.path.exists(CREDS_PATH):
        print(f'❌ 認証ファイルが見つかりません: {CREDS_PATH}')
        sys.exit(1)

    if not os.path.exists(results_path):
        print(f'❌ 結果ファイルが見つかりません: {results_path}')
        sys.exit(1)

    with open(results_path, encoding='utf-8') as f:
        data = json.load(f)

    phase  = data.get('phase', 'server')
    items  = data.get('items', {})
    url    = data.get('url', '')
    date   = data.get('date', '')
    domain = get_domain(url)

    if phase not in PHASE_SECTIONS:
        print(f'❌ 不明なフェーズ: {phase}')
        print(f'   有効な値: {", ".join(PHASE_SECTIONS.keys())}')
        sys.exit(1)

    # BUG-026: 各項目キーが指定 phase に属するか検証する。
    # ITEM_TO_ROW は全 phase 横断のため、検証しないと別セクションを上書きできてしまう。
    # phase 外の項目が1件でもあれば、シートへ書き込む前に失敗させる。
    allowed_keys = {k for (k, _, _) in PHASE_SECTIONS[phase]}
    foreign = [k for k in items if k not in allowed_keys]
    if foreign:
        print(f'❌ phase={phase} に属さない項目が含まれます: {", ".join(sorted(foreign))}')
        print(f'   このフェーズで許可される項目: {", ".join(sorted(allowed_keys))}')
        sys.exit(1)

    try:
        creds = get_credentials()
        gc    = gspread.authorize(creds)

        site_map = load_site_map()
        if domain not in site_map:
            sheet_id = create_sheet_for_site(domain, url, gc, creds)
            site_map[domain] = sheet_id
            save_site_map(site_map)
        else:
            sheet_id = site_map[domain]

        sh = gc.open_by_key(sheet_id)
        ws = sh.sheet1

    except Exception as e:
        print(f'❌ シートへの接続に失敗しました: {e}')
        sys.exit(1)

    # サイトURL と セクションヘッダーのチェック日時を更新
    ws.update([[url]], 'B1')
    if date:
        ws.update([[date]], gspread.utils.rowcol_to_a1(PHASE_HEADER_ROW[phase], NOTE_COL))

    # チェック結果の書き込み
    updates = []
    count   = 0
    for item_key, result in items.items():
        row = ITEM_TO_ROW.get(item_key)
        if row is None:
            print(f'⚠️  不明なキー: {item_key}（スキップ）')
            continue
        updates.append({'range': gspread.utils.rowcol_to_a1(row, VERDICT_COL), 'values': [[result.get('verdict', '')]]})
        updates.append({'range': gspread.utils.rowcol_to_a1(row, NOTE_COL),    'values': [[result.get('note', '')]]})
        count += 1

    if updates:
        ws.batch_update(updates)

    print(f'✅ {count}件の結果をシートに書き込みました')
    print(f'   フェーズ : {PHASE_TITLES[phase]}')
    print(f'   URL      : {url}')
    print(f'   シートURL: https://docs.google.com/spreadsheets/d/{sheet_id}/')


if __name__ == '__main__':
    main()
