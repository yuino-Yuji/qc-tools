#!/bin/bash
set -e

QC_DIR="$HOME/.qc-tools"
CLAUDE_CMD_DIR="$HOME/.claude/commands"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== qc-tools セットアップ開始 ==="
echo ""

# ~/.qc-tools の作成
mkdir -p "$QC_DIR"

# スクリプトのコピー
cp "$SCRIPT_DIR/qc_sheets_writer.py" "$QC_DIR/"
echo "✅ qc_sheets_writer.py を $QC_DIR にコピーしました"
cp "$SCRIPT_DIR/qc_setup_server.py" "$QC_DIR/"
echo "✅ qc_setup_server.py を $QC_DIR にコピーしました"
cp "$SCRIPT_DIR/qc-setup.html" "$QC_DIR/"
echo "✅ qc-setup.html を $QC_DIR にコピーしました"

# ~/.claude/commands の作成とコマンドファイルのコピー
mkdir -p "$CLAUDE_CMD_DIR"
cp "$SCRIPT_DIR/quality-check.md" "$CLAUDE_CMD_DIR/"
echo "✅ quality-check.md を $CLAUDE_CMD_DIR にコピーしました"

# Node.js の確認
if ! command -v node &>/dev/null; then
  echo "⚠️  Node.js が見つかりません。https://nodejs.org/ からインストールしてください。"
  echo "   インストール後、このスクリプトを再実行してください。"
  exit 1
fi

# Playwright のインストール
echo ""
echo "Playwright をインストール中（数分かかる場合があります）..."
npm install playwright --prefix "$QC_DIR" --silent
npx --prefix "$QC_DIR" playwright install chromium
echo "✅ Playwright のインストール完了"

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
