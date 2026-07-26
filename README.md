# qc-tools — Webサイト品質チェック

Claude Code（CC）を使ってWebサイトを66項目で自動チェックするツール（カスタムスラッシュコマンド）です。

> **このリポジトリは「そのまま使えるスナップショット」です。**
> 更新の追従は前提にしていません。チェック項目もチェック方法も、人によって・案件によって最適解が違うものなので、**持っていったら自分用に自由に改変してください**。改変のしかたは[カスタマイズして使う](#カスタマイズして使う)を参照。

## 前提条件

- [Claude Code](https://claude.ai/code) がインストールされていること
- Node.js（v18以上）
- Python 3（macOS標準搭載）

## セットアップ

リポジトリをクローンして `setup.sh` を実行するだけです。

```bash
git clone https://github.com/yuino-Yuji/qc-tools.git
cd qc-tools
chmod +x setup.sh
./setup.sh
```

セットアップが完了すると、以下が自動で配置されます：

- `~/.claude/commands/quality-check.md` — CCのスラッシュコマンド
- `~/.qc-tools/` — チェックツール本体・Playwright

## 使い方

Claude Code を開いて、チェックしたいURLを伝えるだけです。`.qc-config.json` は Claude Code を開いたディレクトリに保存されるので、テーマの作業ディレクトリなど適切なディレクトリで開くことをおすすめします。

```
https://example.com/ をチェックして
```

```
build http://example.local/ をチェックして
```

スラッシュコマンドでも使えます：

```
/quality-check https://example.com/
/quality-check build http://example.local/
```

> **確認プロンプトについて**: 初回実行時にCCから許可を求めるプロンプトが複数回表示されます。省略方法は[こちら](#確認プロンプトを省略する任意)を参照してください。

### フェーズの指定

| フェーズ | 用途 | 実行内容 |
|---------|------|---------|
| `build`（構築後） | サーバーへ上げる前のローカル確認 | HTML/CSS自動チェックのみ |
| `server`（サーバー後） | 本番・ステージングサーバー確認 | Playwright + HTML/CSS自動チェック |

省略時は `server` として実行されます。

## WordPressローカル環境でのWP-CLIチェック

WordPressをローカル環境でチェックする場合、WP-CLI を使った自動チェック（G1〜G4・C10・J1）が追加で実行されます。対応している環境は以下の2つです。

### Local by Flywheel

追加設定は不要です。`example.local` のようなドメインで起動している場合、自動的に検出されます。

### wp-env（@wordpress/env）

1. プロジェクトルート（`.wp-env.json` があるディレクトリ）で Claude Code を起動する
2. `npx wp-env start` で wp-env を起動した状態でチェックを実行する

```
build http://localhost:8888/ をチェックして
```

> **検出の仕組み**: CCを起動したディレクトリに `.wp-env.json` があれば wp-env、なければ Local by Flywheel として動作します。どちらも見つからない場合は該当項目が手動確認になります。

## プロジェクト初回設定（チェック項目のカスタマイズ）

プロジェクトごとに「スキップするチェック項目」をあらかじめ設定しておくことができます。
初回チェック時に `.qc-config.json` が見つからない場合、CCが自動でブラウザを起動して設定画面を開きます。

**設定画面でできること：**

- **プリセット選択**：LP / コーポレート（WP）/ コーポレート（WP+ブログ）/ スタティック
- **CMS選択**：WordPress / 静的サイト
- **個別スキップ**：不要な項目を個別にOFF
- 設定は `.qc-config.json` として Claude Code を開いたディレクトリに保存されます

設定後は次回以降も同じ設定が引き継がれます。

### 設定画面を開き直す

設定を変えたいときは、対象ディレクトリを引数にして設定サーバーを直接起動します。**`.qc-config.json` を削除する必要はありません**（現在の設定が画面に読み込まれ、保存すると上書きされます）。

```bash
python3 ~/.qc-tools/qc_setup_server.py "$(pwd)"
```

GUIを使わずコマンドだけで変えることもできます：

```bash
# 例：A5 と B10 をスキップする設定に変更
python3 ~/.qc-tools/qc_setup_server.py --non-interactive --force \
  --cms wp --blog --skip A5,B10 "$(pwd)"
```

## チェック項目（全66項目）

詳細は [checklist_reference.md](checklist_reference.md) を参照してください。

| カテゴリ | 項目数 | 主な内容 |
|---------|--------|---------|
| A. デザイン・コンテンツ | 12 | 誤字脱字・表記ゆれ・デザイン確認 |
| B. コーディング・フロントエンド | 11 | HTML/CSS・レスポンシブ・ブラウザ対応 |
| C. 機能・動作 | 10 | リンク切れ・フォーム・404ページ |
| D. SEO・メタ情報 | 6 | OGP・canonical・sitemap・robots.txt |
| E. セキュリティ | 8 | HTTPS・セキュリティヘッダー・WPログイン保護 |
| F. パフォーマンス | 5 | PageSpeed・画像最適化・レスポンスタイム |
| G. WordPress管理 | 6 | サイトタイトル・パーマリンク・プラグイン管理 |
| H. 解析・計測 | 3 | GA4・GTM・Search Console |
| I. コンテンツ運用（ブログ） | 3 | 投稿日・カテゴリ・シェアボタン |
| J. 引き渡し・運用準備 | 2 | バックアップ・アカウント整理 |

## カスタマイズして使う

チェック項目もチェックのやり方も、すべて `~/.claude/commands/quality-check.md` の1ファイルに書かれています。これはプログラムではなく **CC への指示書（プロンプト）** なので、**日本語を書き換えるだけで挙動を変えられます**。

クローンしたディレクトリではなく、`setup.sh` が配置した `~/.claude/commands/quality-check.md` が実際に動いている本体です。改変はこちらに対して行ってください（クローン先は消して構いません）。

自分で編集してもいいですが、**CC に頼むのが早い**です：

```
~/.claude/commands/quality-check.md を読んで、
B7（アニメーション動作確認）のチェックを外して、
代わりに「フォームの送信テスト」の項目を追加して
```

改変の例：

- 使わないチェック項目を丸ごと削る（項目数は66である必要はない）
- 自分の案件でよく出る観点を項目として足す
- 判定の基準を変える（この閾値は厳しすぎる、など）
- レポートの出力形式を好みに変える

チェック項目の一覧と定義は [checklist_reference.md](checklist_reference.md) にあります。

> 一時的に項目を無効化したいだけなら、ファイルを書き換えずに[プロジェクト初回設定](#プロジェクト初回設定チェック項目のカスタマイズ)のスキップ設定を使ってください。恒久的に自分のものとして変えたい場合が、この節の対象です。

## PageSpeed API キーの設定（任意）

F1（PageSpeed スコア）の取得には Google PageSpeed Insights API キーが必要です。未設定でも動作しますが、API quota 超過時にF1が取得できなくなります。

1. [Google Cloud Console](https://console.cloud.google.com/) で PageSpeed Insights API を有効化し、APIキーを発行する
2. `~/.qc-tools/config.json` を開いて `pagespeed_api_key` に設定する

```json
{
  "pagespeed_api_key": "YOUR_API_KEY"
}
```

## Google Sheets への記録（任意）

チェック結果をスプレッドシートに記録することもできます。
初回セットアップが必要なため、CCに「シートに記録したい」と伝えて案内に従ってください。

## 確認プロンプトを省略する（任意）

チェック実行中にCCから確認プロンプトが表示される場合、個人の設定でこれを省略できます。
省略したい場合はCCに「このチェック作業に関わる確認プロンプトを省略したい」と伝えて、
一緒に設定を進めてください（`~/.claude/settings.json` に許可ルールを追加します）。

> この設定は個人の環境にのみ適用されます。リポジトリには影響しません。
