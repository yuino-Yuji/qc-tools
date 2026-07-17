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

# ── セクション別チェック項目定義 ──────────────────────────────────────

BUILD_ITEMS = [
    ("A1",  "A. デザイン・コンテンツ", "誤字脱字がないか"),
    ("A2",  "A. デザイン・コンテンツ", "表記ゆれがないか"),
    ("A3",  "A. デザイン・コンテンツ", "コードにスペルミスがないか"),
    ("A4",  "A. デザイン・コンテンツ", "ダミーテキスト・ダミー画像が残っていないか"),
    ("A6",  "A. デザイン・コンテンツ", "色・フォントはカンプ通りか"),
    ("A9",  "A. デザイン・コンテンツ", "本文フォントサイズ16px以上・行間1.5倍以上か"),
    ("B1",  "B. コーディング",         "HTML/CSSの文法は正しいか"),
    ("B2",  "B. コーディング",         "alt属性の書き忘れがないか"),
    ("B3",  "B. コーディング",         "head内にtitle/meta/viewport/faviconが設定されているか"),
    ("B4",  "B. コーディング",         "HTML構造・セマンティクスは正しいか"),
    ("D1",  "D. SEO・メタ",            "OGPが設定されているか（SNSシェア時のタイトル・画像）"),
    ("D6",  "D. SEO・メタ",            "構造化マークアップ（JSON-LD等）が記述されているか"),
]

BUILD_VISUAL_ITEMS = [
    ("A5",  "A. デザイン・コンテンツ", "デザインカンプ通りの見た目か"),
    ("A7",  "A. デザイン・コンテンツ", "画像はカンプ通りか"),
    ("A8",  "A. デザイン・コンテンツ", "デザイン・文章のトーンが統一されているか"),
    ("A10", "A. デザイン・コンテンツ", "必須ページが存在するか（会社情報/プロフィール・プライバシーポリシー等）"),
    ("A11", "A. デザイン・コンテンツ", "ナビゲーション構造が適切か（項目数・名称・パンくず等）"),
    ("A12", "A. デザイン・コンテンツ", "CTAが全ページ・ファーストビューに適切に配置されているか"),
    ("B8",  "B. コーディング",         "文字量・画像変化でレイアウトが崩れないか"),
]

SERVER_ITEMS = [
    ("B5",  "B. コーディング",   "レスポンシブで表示崩れがないか（SP/タブ/PC）"),
    ("B6",  "B. コーディング",   "水平スクロールが発生していないか"),
    ("B7",  "B. コーディング",   "スマホUIが適切か（ハンバーガー・タップサイズ等）"),
    ("B9",  "B. コーディング",   "アニメーションの挙動は正しいか"),
    ("B10", "B. コーディング",   "各種ブラウザで表示崩れがないか（Chrome/Firefox/Safari/Edge）"),
    ("B11", "B. コーディング",   "コンソール・ネットワークエラーが起きていないか"),
    ("C1",  "C. 機能・動作",     "表示されていない画像がないか"),
    ("C2",  "C. 機能・動作",     "リンク切れがないか（内部・外部）"),
    ("C3",  "C. 機能・動作",     "電話番号・メールリンクが正しく動作するか"),
    ("C4",  "C. 機能・動作",     "フォームが正しく動作するか（送信・自動返信・管理者通知）"),
    ("C8",  "C. 機能・動作",     "404ページが独自デザインで表示されるか"),
    ("C9",  "C. 機能・動作",     "処理に時間がかかる動作はないか"),
    ("C10", "C. 機能・動作",     "コメント機能の確認（不要な場合は停止済みか）"),
    ("D2",  "D. SEO・メタ",      "URL正規化の重複コンテンツ対策（301/canonical）"),
    ("D3",  "D. SEO・メタ",      "sitemap.xmlが設置されているか"),
    ("D4",  "D. SEO・メタ",      "robots.txtが適切に設置されているか"),
    ("D5",  "D. SEO・メタ",      "no-indexが意図せず設定されていないか"),
    ("E1",  "E. セキュリティ",   "常時HTTPS化・混在エラーがないか"),
    ("E2",  "E. セキュリティ",   "セキュリティヘッダーが設定されているか"),
    ("E3",  "E. セキュリティ",   "ログイン画面が保護されているか（URL変更・試行制限・2FA）"),
    ("F1",  "F. パフォーマンス", "PageSpeedスコアが合格水準か"),
    ("F2",  "F. パフォーマンス", "画像・動画が最適化されているか（WebP・圧縮）"),
    ("F3",  "F. パフォーマンス", "レスポンスタイムが3秒未満か"),
    ("F4",  "F. パフォーマンス", "キャッシュ・Minifyが設定されているか"),
    ("G1",  "G. WordPress管理",  "サイトタイトル・キャッチフレーズが設定されているか"),
    ("G2",  "G. WordPress管理",  "パーマリンク構造が適切か"),
    ("H1",  "H. 解析・計測",     "Google Analytics（GA4）が設置・設定されているか"),
    ("H2",  "H. 解析・計測",     "GTM・計測タグが正しく設置されているか"),
    ("I1",  "I. ブログ運用",     "記事に投稿日・更新日・著者情報が表示されているか"),
    ("I2",  "I. ブログ運用",     "カテゴリページ・関連記事リンクが設置されているか"),
    ("I3",  "I. ブログ運用",     "ソーシャルシェアボタン・目次が設置されているか"),
]

SERVER_VISUAL_ITEMS = [
    ("C5",  "C. 機能・動作",     "フォームのバリデーションが機能するか"),
    ("C6",  "C. 機能・動作",     "フォームの宛先が本番用になっているか"),
    ("C7",  "C. 機能・動作",     "全ページが意図通り表示されるか（固定・アーカイブ等）"),
    ("E4",  "E. セキュリティ",   "ログインにCAPTCHA等の画像認証が導入されているか"),
    ("E5",  "E. セキュリティ",   "管理者ユーザー名・パスワードが強固か（admin禁止等）"),
    ("E6",  "E. セキュリティ",   "不要なアカウント（テスト・制作者）が削除されているか"),
    ("E7",  "E. セキュリティ",   "ユーザー権限が適切に設定されているか（全員管理者にしない）"),
    ("E8",  "E. セキュリティ",   "クライアントの管理者アカウントでログイン可能か確認"),
    ("F5",  "F. パフォーマンス", "データベースが最適化されているか"),
    ("G3",  "G. WordPress管理",  "管理者メールアドレスが本番用になっているか"),
    ("G4",  "G. WordPress管理",  "テーマ・プラグインが整理・最新化されているか"),
    ("G5",  "G. WordPress管理",  "管理画面に警告・エラーがないか（PHPバージョン等）"),
    ("G6",  "G. WordPress管理",  "エディター設定が適切か・フロントCSSが適用されているか"),
    ("H3",  "H. 解析・計測",     "Google Search Consoleに登録・サイトマップ送信済みか"),
    ("J1",  "J. 引き渡し",       "バックアップが適切に設定されているか"),
    ("J2",  "J. 引き渡し",       "制作者側のサーバー情報・アカウントが整理されているか"),
]

PHASE_SECTIONS = {
    'build':         BUILD_ITEMS,
    'build_visual':  BUILD_VISUAL_ITEMS,
    'server':        SERVER_ITEMS,
    'server_visual': SERVER_VISUAL_ITEMS,
}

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
