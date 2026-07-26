#!/bin/bash
set -e

QC_DIR="$HOME/.qc-tools"
# Claude Code のコマンド設置先は CLAUDE_CONFIG_DIR に従う（未設定なら ~/.claude）。
# 固定で ~/.claude/commands に置くと、CLAUDE_CONFIG_DIR を使う環境で
# スラッシュコマンドが読み込まれない（インストール成功なのに認識されない）。
CONFIG_ROOT="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
CLAUDE_CMD_DIR="${CONFIG_ROOT%/}/commands"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== qc-tools セットアップ開始 ==="
echo ""

# ~/.qc-tools の作成
mkdir -p "$QC_DIR"

# スクリプトのコピー
cp "$SCRIPT_DIR/qc_sheets_writer.py" "$QC_DIR/"
echo "✅ qc_sheets_writer.py を $QC_DIR にコピーしました"
cp "$SCRIPT_DIR/qc_items.py" "$QC_DIR/"      # 項目マスター（writer が import）
echo "✅ qc_items.py を $QC_DIR にコピーしました"
cp "$SCRIPT_DIR/qc_setup_server.py" "$QC_DIR/"
echo "✅ qc_setup_server.py を $QC_DIR にコピーしました"
cp "$SCRIPT_DIR/qc-setup.html" "$QC_DIR/"
echo "✅ qc-setup.html を $QC_DIR にコピーしました"
# 依存定義（バージョン固定）も配置する
[ -f "$SCRIPT_DIR/package.json" ] && cp "$SCRIPT_DIR/package.json" "$QC_DIR/"
[ -f "$SCRIPT_DIR/package-lock.json" ] && cp "$SCRIPT_DIR/package-lock.json" "$QC_DIR/"
[ -f "$SCRIPT_DIR/requirements.txt" ] && cp "$SCRIPT_DIR/requirements.txt" "$QC_DIR/"

# コマンドファイルのコピー（設置先を明示し、コピー後に存在検証する）
if [ -n "$CLAUDE_CONFIG_DIR" ]; then
  echo "ℹ️  CLAUDE_CONFIG_DIR を検出： $CONFIG_ROOT"
fi
echo "コマンド設置先： $CLAUDE_CMD_DIR"
mkdir -p "$CLAUDE_CMD_DIR"
cp "$SCRIPT_DIR/quality-check.md" "$CLAUDE_CMD_DIR/"
if [ -f "$CLAUDE_CMD_DIR/quality-check.md" ]; then
  echo "✅ quality-check.md を $CLAUDE_CMD_DIR にコピーしました"
else
  echo "❌ quality-check.md の設置に失敗しました： $CLAUDE_CMD_DIR"
  echo "   CLAUDE_CONFIG_DIR の値、または書き込み権限を確認してください。"
  exit 1
fi

# Node.js の確認
if ! command -v node &>/dev/null; then
  echo "⚠️  Node.js が見つかりません。https://nodejs.org/ からインストールしてください。"
  echo "   インストール後、このスクリプトを再実行してください。"
  exit 1
fi

# Playwright のインストール（package.json でバージョン固定・lockfile 生成）
echo ""
echo "Playwright をインストール中（数分かかる場合があります）..."
if [ -f "$QC_DIR/package.json" ]; then
  ( cd "$QC_DIR" && npm install --silent )   # package.json/lock に従い固定版を導入
else
  npm install playwright@1.60.0 --prefix "$QC_DIR" --silent
fi
npx --prefix "$QC_DIR" playwright install chromium
echo "✅ Playwright のインストール完了"

# Google Sheets 連携用の Python 依存（任意機能。失敗しても本体チェックは動く）
if [ -f "$QC_DIR/requirements.txt" ]; then
  echo ""
  echo "Google Sheets 連携用の Python 依存を確認中（任意）..."
  if command -v pip3 &>/dev/null; then
    pip3 install -r "$QC_DIR/requirements.txt" --quiet 2>/dev/null \
      || pip3 install -r "$QC_DIR/requirements.txt" --user --quiet 2>/dev/null \
      || echo "⚠️  Python 依存の自動導入に失敗しました。Sheets 連携を使う場合のみ、手動で 'pip3 install -r ~/.qc-tools/requirements.txt' を実行してください。"
  else
    echo "ℹ️  pip3 が見つかりません。Sheets 連携を使う場合は Python 依存を手動導入してください（~/.qc-tools/requirements.txt）。"
  fi
fi

# config.json の初期化（未作成の場合のみ）
if [ ! -f "$QC_DIR/config.json" ]; then
  echo '{"pagespeed_api_key": ""}' > "$QC_DIR/config.json"
  echo "✅ config.json を作成しました"
fi

echo ""
echo "=== セットアップ完了 ==="
echo ""
echo "Claude Code を開いて、チェックしたいサイトのURLを伝えてください。"
echo "例：「https://example.com/ をチェックして」"
echo ""
echo "Google Sheets への記録が必要な場合は、CCに「シートに記録して」と伝えてください。"
