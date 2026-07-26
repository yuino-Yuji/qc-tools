# Webサイト品質チェック

引数: $ARGUMENTS

## Step 0: プロジェクト設定の読み込み（最初に必ず実行）

カレントディレクトリの `.qc-config.json` を確認してください：

```bash
python3 -c "
import json, os
p = os.path.join(os.getcwd(), '.qc-config.json')
print(json.dumps(json.load(open(p)), ensure_ascii=False) if os.path.exists(p) else 'NOT_FOUND')
"
```

### NOT_FOUND の場合（初回のみ）

以下を実行してください（ブラウザが自動で開き、設定画面が表示されます）：

```bash
python3 ~/.qc-tools/qc_setup_server.py "$(pwd)"
```

ブラウザで設定を完了し「保存」ボタンをクリックしてください。サーバーが自動終了します。その後、このチェックを最初からやり直してください。

### ユーザーが「設定を変えたい」「項目を選び直したい」と言った場合

**同じコマンドを実行するだけでよい**（`.qc-config.json` を削除しないこと）。既存設定は設定画面に読み込まれるので、そこから差分を変更して保存できる。削除を案内すると、前回どの項目を外したかが失われる。

```bash
python3 ~/.qc-tools/qc_setup_server.py "$(pwd)"
```

変更内容が具体的に指示されている場合（例「A5 と B10 を外して」）は、GUI を開かず非対話で更新してよい。既存ファイルを上書きするため `--force` が必要：

```bash
python3 ~/.qc-tools/qc_setup_server.py --non-interactive --force \
  --cms wp --blog --skip A5,B10 "$(pwd)"
```

このとき **`--skip` は差分ではなく全置換**なので、既存の skip を引き継ぐ場合は現在値と合わせた一覧を渡すこと（Step 0 で読んだ JSON の `skip` を基準にする）。

### 設定が見つかった場合

JSON から以下の変数を設定してください：

- `QC_SKIP`: `skip` 配列の値（例: `["B7", "I1", "I2", "I3"]`）
- `QC_CMS`: `cms` の値 — 引数で明示された場合は引数を優先
- `QC_BLOG`: `blog` の値 — 引数で明示された場合は引数を優先

**以降の全ステップで：`QC_SKIP` に含まれる項目番号は `➖ 設定によりスキップ` として記録し、チェック自体は実行しないでください。**

---

## 引数のパース（最初に必ず実行）

$ARGUMENTS を以下のルールで解析してください：

```
書式: [phase] [cms] [blog] <target_url>

phase     : "build" または "server"（省略時は "server"）
cms       : "wp" または "static"（省略時は Step 1 で自動検出）
blog      : "blog"（指定時はブログ項目 I1〜I3 を有効化）
target_url: チェック対象のURL（http/https で始まる、または補完する）
```

例：
- `https://example.com/` → phase=server, cms=auto, blog=false
- `build wp https://localhost/` → phase=build, cms=wp, blog=false
- `server wp blog https://example.com/` → phase=server, cms=wp, blog=true

以降の手順では以下の変数を使用してください：
- `TARGET_URL`: 解析したターゲットURL
- `IS_WP`: cms=wp または Step 1 の自動検出でWordPressを確認した場合 true
- `HAS_BLOG`: blog 指定時 true

**フェーズ別のチェック対象（各 Step の実行可否を機械的に判定）：**

| Step | 内容 | build | server |
|---|---|:---:|:---:|
| Step 1 | WordPress 自動検出 | 実行 | 実行 |
| Step 1.5 | 一時ディレクトリ作成 | 実行 | 実行 |
| Step 2 | Playwright 有無確認 | スキップ | 実行 |
| Step 3 | Playwright チェック（B5・B6・B7・B9・B11） | スキップ | 実行 |
| Step 4 | HTML/CSS 自動チェック（Python） | 実行 | 実行 |
| Step 5 | W3C バリデーター（B1） | 実行 | 実行 |
| Step 6 | PageSpeed（F1・F2） | スキップ | 実行 |
| Step 6.5 | WP-CLI（ローカルのみ） | 実行 | 実行 |

- `build`（構築後・ローカル確認）: Playwright（Step 2/3）と PageSpeed（Step 6）を**スキップ**。対象の B5・B6・B7・B9・B11・F1・F2 は `🚫 未測定（build フェーズ対象外）` とする。
- `server`（サーバー後・省略時）: 全 Step を実行。

以下の手順でWebサイトの品質チェックを実行し、全66項目のレポートを出力してください。

---

## Step 1: WordPress 自動検出（cms 未指定の場合のみ）

cms 引数が指定されている場合はこのステップをスキップして IS_WP を引数から設定してください。

cms 未指定の場合は以下を実行してください（`curl` に依存せず、他ステップと同じ Python の HTTP クライアントで判定します）：

```bash
python3 - "{TARGET_URL}" <<'PY'
import sys, ssl
from urllib.request import urlopen, Request
from urllib.parse import urljoin
from urllib.error import HTTPError
url = sys.argv[1]
if not url.startswith(('http://', 'https://')): url = 'https://' + url
if not url.endswith('/'): url += '/'
api = urljoin(url, 'wp-json/wp/v2/')   # 文字列連結ではなく urljoin（末尾スラッシュ有無に強い）
ctx = ssl.create_default_context()
try:
    r = urlopen(Request(api, headers={'User-Agent': 'Mozilla/5.0'}), context=ctx, timeout=8)
    code = getattr(r, 'status', getattr(r, 'code', 0))
except HTTPError as e:
    code = e.code
except Exception:
    code = None
# REST API が 200、または 401/403（存在するが制限）→ WordPress。到達不能 → 検出不能。
if code == 200 or code in (401, 403): print('WORDPRESS')
elif code is None: print('UNKNOWN')
else: print('STATIC')
PY
```

- `WORDPRESS` → IS_WP=true（WordPress を検出）
- `STATIC` → IS_WP=false（Static サイトとして扱う）
- `UNKNOWN` → 到達不能（ネットワーク/証明書エラー等）で**自動判定できず**。Static と決めつけず、ユーザーに `cms` の明示（`wp` / `static`）を依頼するか、レポートに「CMS 自動判定不能」と明記すること。

---

## Step 1.5: 一時ファイル用の作業ディレクトリを作成（毎回必須）

このチェック実行で生成する一時ファイル（Playwright スクリプト・スクリーンショット・HTML チェックスクリプト・Sheets 用 JSON）は、**実行ごとに一意なディレクトリ**へ置く。固定名（`/tmp/qc_*`）だと、複数サイトを同時にチェックした際に後発の実行が先発のファイルを上書きし、別サイトのスクリプト・スクショ・結果が混線する。

以下を最初に一度だけ実行し、以降の全ステップで `$QC_RUN_DIR` を使うこと：

```bash
QC_RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/qc.XXXXXX")"
echo "作業ディレクトリ: $QC_RUN_DIR"
```

- 以降の一時ファイルは必ず `$QC_RUN_DIR/` 配下に作成する（`/tmp/qc_*` の固定名は使わない）。
- チェック完了後、`rm -rf "$QC_RUN_DIR"` で**この実行が作成したディレクトリだけ**を削除する（他ジョブのファイルに触れない）。残したい証跡（スクショ等）は削除前に恒久的な出力先へコピーする。

---

## Step 2: Playwright の有無を確認

以下を実行して Playwright が使えるか確認してください：

```bash
node -e "require(require('os').homedir() + '/.qc-tools/node_modules/playwright'); console.log('PLAYWRIGHT_OK')" 2>/dev/null || echo "PLAYWRIGHT_NOT_FOUND"
```

- `PLAYWRIGHT_OK` → Step 3 に進む（server フェーズのみ）
- `PLAYWRIGHT_NOT_FOUND` → Step 3 をスキップし、対象項目（B5・B6・B7・B9・B11）を「👁 手動確認」として記録してから Step 4 へ

**Playwright が入っていない場合の案内文（レポートに記載）：**
> 以下の項目は Playwright 未導入のため手動確認が必要です。
> `mkdir -p ~/.qc-tools && npm install playwright --prefix ~/.qc-tools && npx playwright install chromium` を実行後に再チェックできます。

---

## Step 3: Playwright チェック（B5・B6・B7・B9・B11）

server フェーズかつ Playwright が使用可能な場合のみ実行してください。

以下のJavaScriptを `$QC_RUN_DIR/qc_playwright.js` に書き込み、`node "$QC_RUN_DIR/qc_playwright.js" "{TARGET_URL}" "$QC_RUN_DIR"` で実行してください（第2引数の出力ディレクトリにスクリーンショットが保存されます）。

```javascript
const { chromium } = require(require('os').homedir() + '/.qc-tools/node_modules/playwright');

const url = process.argv[2];
if (!url) { console.log(JSON.stringify({ error: 'URL未指定' })); process.exit(1); }
// スクリーンショットの出力先（実行ごとに一意なディレクトリ。未指定時のみ OS の一時領域）
const outDir = process.argv[3] || require('os').tmpdir();

const VIEWPORTS = [
  { name: 'mobile',  width: 375,  height: 812 },
  { name: 'tablet',  width: 768,  height: 1024 },
  { name: 'desktop', width: 1280, height: 800 },
];

async function main() {
  const browser = await chromium.launch({ headless: true });
  const results = { url, viewports: {} };
  const allConsoleErrors = [], allNetworkErrors = [];
  const navFallback = [];   // networkidle が成立せず load で計測したビューポート名

  for (const vp of VIEWPORTS) {
    const page = await browser.newContext().then(c => c.newPage());
    await page.setViewportSize({ width: vp.width, height: vp.height });
    const ce = [], ne = [];
    page.on('console', m => { if (m.type() === 'error') ce.push(m.text().slice(0, 200)); });
    page.on('requestfailed', r => ne.push({ url: r.url().slice(0, 200), error: r.failure()?.errorText }));

    try {
      // networkidle は「常時接続を持つサイト」では永久に成立しない。
      // Cloudflare Turnstile / チャットウィジェット / WebSocket / 計測ビーコン等が
      // 該当し、その場合 goto がタイムアウトして全ビューポートが未測定になる
      // （＝サイトを一切測れない）。まず networkidle を短めに試し、
      // 成立しなければ load で続行して測定を成立させる。
      let navMode = 'networkidle';
      try {
        await page.goto(url, { waitUntil: 'networkidle', timeout: 15000 });
      } catch (navErr) {
        await page.goto(url, { waitUntil: 'load', timeout: 30000 });
        navMode = 'load-fallback';
        navFallback.push(vp.name);
      }
      // networkidle を諦めた場合は描画・遅延読込の落ち着きを待つ時間を長めに取る
      await page.waitForTimeout(navMode === 'networkidle' ? 800 : 1500);

      const horizontalScroll = await page.evaluate(() =>
        document.documentElement.scrollWidth > document.documentElement.clientWidth + 2
      );
      // B5: 水平スクロール以外の崩れの手がかりとして、ビューポート幅を超えて
      // はみ出している要素を拾う（自動判定の補助。最終判断はスクショ目視）。
      const overflowElements = await page.evaluate((vw) => {
        const bad = [];
        document.querySelectorAll('body *').forEach(el => {
          const r = el.getBoundingClientRect();
          if (r.width > 0 && r.right > vw + 2) {
            bad.push({ tag: el.tagName.toLowerCase(), cls: (el.className && el.className.toString().slice(0, 40)) || '', right: Math.round(r.right) });
          }
        });
        return bad.slice(0, 10);
      }, vp.width);
      // B9: アニメーション「定義の有無」のみ自動判定（挙動の正しさは目視）。
      // prefers-reduced-motion 対応の有無も拾う。
      const anim = await page.evaluate(() => {
        const defined = Array.from(document.querySelectorAll('*')).some(el => {
          const s = window.getComputedStyle(el);
          return s.animationName !== 'none' || parseFloat(s.transitionDuration) > 0;
        });
        const reducedMotionHandled = Array.from(document.styleSheets).some(ss => {
          try { return Array.from(ss.cssRules).some(r => r.conditionText && r.conditionText.includes('prefers-reduced-motion')); }
          catch (e) { return false; }
        });
        return { defined, reducedMotionHandled };
      });

      // スクリーンショットは B7 の実操作より前に撮る。後に撮ると mobile が
      // 「ハンバーガーを押した後」の状態（×アイコン・メニュー展開中）になり、
      // 目視用の証跡として初期表示を確認できない。
      const ssPath = `${outDir}/qc_ss_${vp.name}.png`;
      await page.screenshot({ path: ssPath, fullPage: false });

      // B7: ハンバーガーメニューを実際に操作して「開くか」まで確認（mobile のみ）
      let b7 = { toggle_found: false, opens: null };
      if (vp.name === 'mobile') {
        b7 = await page.evaluate(async (vw) => {
          const sels = ['[class*="hamburger"]', '[class*="burger"]', '[class*="menu-toggle"]',
            '[class*="nav-toggle"]', '[aria-label*="メニュー"]', '[aria-label*="menu"]',
            'button[class*="nav"]', '[class*="drawer-toggle"]', '[class*="toggle"]'];
          let toggle = null;
          for (const s of sels) { const el = document.querySelector(s); if (el) { toggle = el; break; } }
          if (!toggle) return { toggle_found: false, opens: null };
          // 属性セレクタは既定で大文字小文字を区別するため、`headerNav`・`spNavi`・
          // `gNav` のような命名を [class*="nav"] では拾えず、nav 候補が空集合になって
          // 開閉を検出できない（実際に headerNav を取り落とした）。i フラグで無視する。
          // トグル自身とその祖先（header 等）は除く。祖先を含めると開閉に関係なく
          // 常に画面内に居るため、面積・件数の差分が出ずに判定が鈍る。
          const navs = Array.from(document.querySelectorAll(
            'nav, [class*="nav" i], [class*="menu" i], [class*="drawer" i], [id*="nav" i], [id*="menu" i]'
          )).filter(el => el !== toggle && !el.contains(toggle));
          // 「表示中の nav 数」ではなく「ビューポート内に入っている nav 数」で測る。
          // off-canvas（left/translate で画面外に置き、開くと画面内へ寄せる）方式の
          // メニューは display/visibility/opacity が常に可視のままなので、
          // 可視数の増減では開閉を検出できず「開かない」と誤判定する。
          const inViewCount = () => navs.reduce((a, n) => {
            const s = getComputedStyle(n);
            const r = n.getBoundingClientRect();
            const painted = s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
            const inView = r.width > 0 && r.height > 0 && r.right > 0 && r.left < vw;
            return a + (painted && inView ? 1 : 0);
          }, 0);
          // 面積ベースでも見る（nav 自体は常に1つで、位置だけ動くサイト向け）
          const inViewArea = () => navs.reduce((a, n) => {
            const r = n.getBoundingClientRect();
            const w = Math.max(0, Math.min(r.right, vw) - Math.max(r.left, 0));
            return a + w * Math.max(0, r.height);
          }, 0);
          const beforeCount = inViewCount(), beforeArea = inViewArea();
          const beforeCls = toggle.className || '';
          try { toggle.click(); } catch (e) {}
          // 固定待機にしないこと。スライドイン型のメニューは transition が長く、
          // 実測で「画面内に入るまで約0.9秒・静止まで約2秒」かかる例がある。
          // 600ms 等で打ち切ると、正常に開くメニューを「開かない」と誤判定する。
          // 変化を検知したら即抜ける（速いサイトを待たされない）。
          let afterCount = beforeCount, afterArea = beforeArea, expanded = null, waited = 0;
          for (let i = 0; i < 20; i++) {                 // 最大 20×150ms = 3秒
            await new Promise(r => setTimeout(r, 150));
            waited += 150;
            afterCount = inViewCount(); afterArea = inViewArea();
            expanded = toggle.getAttribute('aria-expanded');
            if (afterCount > beforeCount || afterArea > beforeArea * 1.2 || expanded === 'true') break;
          }
          const classChanged = (toggle.className || '') !== beforeCls;
          const opens = afterCount > beforeCount
            || afterArea > beforeArea * 1.2
            || expanded === 'true'
            || classChanged;                             // .active 等の状態クラス付与
          return {
            toggle_found: true, opens,
            // class 変化だけで opens=true になった場合は「トグルは反応したが、
            // メニューが画面内に現れたことは確認できていない」ため目視対象にする。
            weak_evidence_only: opens && !(afterCount > beforeCount || afterArea > beforeArea * 1.2 || expanded === 'true'),
            evidence: { beforeCount, afterCount, beforeArea: Math.round(beforeArea), afterArea: Math.round(afterArea),
                        aria_expanded: expanded, class_changed: classChanged, waited_ms: waited },
            tap_size: (r => ({ w: Math.round(r.width), h: Math.round(r.height) }))(toggle.getBoundingClientRect())
          };
        }, vp.width);
      }

      results.viewports[vp.name] = {
        horizontal_scroll: horizontalScroll,
        overflow_elements: overflowElements,
        has_animations: anim.defined,
        reduced_motion_handled: anim.reducedMotionHandled,
        hamburger: b7,
        screenshot: ssPath,
        console_errors: ce,
        network_errors: ne
      };
      allConsoleErrors.push(...ce);
      allNetworkErrors.push(...ne);
    } catch(e) {
      results.viewports[vp.name] = { error: e.message };
    }
    await page.close();
  }

  await browser.close();

  const ok_vps = Object.values(results.viewports).filter(v => !v.error);
  // 全ビューポートで読込に成功していなければ「判定不能」とし、合格にしない。
  // （空配列に対する .every() は true を返すため、読込全滅を誤合格に変換してしまう）
  const all_ok = ok_vps.length === VIEWPORTS.length;
  const nav_errors = Object.fromEntries(Object.entries(results.viewports).filter(([,v])=>v.error).map(([k,v])=>[k, v.error]));
  // B5 は水平スクロール＋はみ出し要素を自動で拾うが、崩れ全般（重なり・文字切れ等）は
  // 自動判定しきれないため partial 扱い。最終判断はスクショ目視（レポートで 🔍/👁）。
  const overflow_detail = Object.fromEntries(Object.entries(results.viewports).filter(([,v])=>!v.error).map(([k,v])=>[k, v.overflow_elements||[]]));
  const any_overflow = ok_vps.some(v => v.horizontal_scroll || (v.overflow_elements||[]).length>0);
  results.check_B5 = { ok: all_ok, partial: true, measured: ok_vps.length, expected: VIEWPORTS.length, nav_errors, overflow_signals: any_overflow, overflow_detail, note: '崩れ全般はスクショ目視で確認' };
  results.check_B6 = { ok: all_ok && ok_vps.every(v => !v.horizontal_scroll), measured: ok_vps.length, expected: VIEWPORTS.length, nav_errors, detail: Object.fromEntries(Object.entries(results.viewports).filter(([,v])=>!v.error).map(([k,v])=>[k, v.horizontal_scroll ? '水平スクロールあり' : 'OK'])) };
  // B7 は「開く」まで自動確認できたら ok、トグル未検出/操作不能は判定不能（👁）。
  const m = results.viewports['mobile'];
  const b7 = m && !m.error ? m.hamburger : null;
  // B7 は開閉に加えてタップ領域も報告する（44×44px 未満は推奨違反として備考へ）。
  results.check_B7 = { toggle_found: b7 ? b7.toggle_found : null, opens: b7 ? b7.opens : null, ok: b7 && b7.toggle_found ? b7.opens : null, evidence: b7 ? b7.evidence : null, tap_size: b7 ? b7.tap_size : null, weak_evidence_only: b7 ? !!b7.weak_evidence_only : null,
    note: b7 && b7.toggle_found ? (b7.weak_evidence_only ? '状態クラスの変化のみ検出。メニュー出現は目視で確認' : '') : 'トグル未検出のため目視確認' };
  // B9 は「アニメーション定義の有無」のみ自動判定。挙動の正しさは目視。
  results.check_B9 = { animations_defined: ok_vps.some(v => v.has_animations), reduced_motion_handled: ok_vps.some(v => v.reduced_motion_handled), measured: ok_vps.length, expected: VIEWPORTS.length, note: '定義有無のみ自動。挙動の正しさは目視（👁）' };
  results.check_B11_console = { ok: all_ok && allConsoleErrors.length === 0, measured: ok_vps.length, expected: VIEWPORTS.length, errors: [...new Set(allConsoleErrors)].slice(0, 10) };
  results.check_B11_network = { ok: all_ok && allNetworkErrors.length === 0, measured: ok_vps.length, expected: VIEWPORTS.length, errors: [...new Map(allNetworkErrors.map(e=>[e.url,e])).values()].slice(0, 10) };
  results.screenshots = VIEWPORTS.filter(vp => !results.viewports[vp.name]?.error).map(vp => ({ viewport: vp.name, path: results.viewports[vp.name]?.screenshot }));
  // networkidle を諦めたビューポートはレポートの備考に必ず書く（計測条件の明示）。
  results.nav_fallback = navFallback;
  // Cloudflare Turnstile / 計測ビーコンの ERR_ABORTED は「サイトの不具合」ではないため
  // B11 の判定から除外し、参考情報として別に残す（除外しないと毎回 ❌ になる）。
  const NOISE_HOSTS = ['challenges.cloudflare.com', 'google-analytics.com', 'googletagmanager.com', 'doubleclick.net', 'facebook.net'];
  const isNoise = e => (e.error === 'net::ERR_ABORTED') && NOISE_HOSTS.some(h => (e.url || '').includes(h));
  const realNet = allNetworkErrors.filter(e => !isNoise(e));
  results.check_B11_network = { ok: all_ok && realNet.length === 0, measured: ok_vps.length, expected: VIEWPORTS.length,
    errors: [...new Map(realNet.map(e=>[e.url,e])).values()].slice(0, 10),
    ignored_noise: [...new Map(allNetworkErrors.filter(isNoise).map(e=>[e.url,e])).values()].slice(0, 5),
    note: '計測/ボット対策ビーコンの ERR_ABORTED は除外（ignored_noise に記録）' };

  console.log(JSON.stringify(results, null, 2));
}
main().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
```

---

## Step 4: HTML/CSS 自動チェック

以下のPythonスクリプトを `$QC_RUN_DIR/qc_html.py` に書き込み、`python3 "$QC_RUN_DIR/qc_html.py" "{TARGET_URL}"` で実行してください。
**Python標準ライブラリのみ（pip install 不要）**

```python
#!/usr/bin/env python3
import sys, json, ssl, time, re
from urllib.request import urlopen, Request, build_opener, HTTPRedirectHandler, HTTPSHandler, HTTPHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse, urlsplit, urlunsplit, quote
from html.parser import HTMLParser

TARGET = sys.argv[1] if len(sys.argv) > 1 else ''
if not TARGET.startswith(('http://', 'https://')):
    TARGET = 'https://' + TARGET

# 証明書検証は既定で有効（ホスト名・チェーンを検証）。ctx_insecure は
# 「証明書エラーを検出したうえで、HTML だけは解析するため」のフォールバック専用。
ctx = ssl.create_default_context()
ctx_insecure = ssl._create_unverified_context()
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; SiteQualityChecker/1.0)', 'Accept': 'text/html,*/*;q=0.9', 'Accept-Language': 'ja,en;q=0.8'}

def _classify_err(e):
    # urlopen は SSL 証明書エラーを URLError でラップするため reason を見て分類する。
    # 証明書エラーはリンク切れ/403と区別できるよう専用プレフィックスで返す。
    reason = getattr(e, 'reason', e)
    if isinstance(reason, ssl.SSLCertVerificationError) or isinstance(e, ssl.SSLCertVerificationError):
        src = reason if isinstance(reason, ssl.SSLError) else e
        return 'CERT_ERROR:' + str(getattr(src, 'verify_message', None) or getattr(src, 'reason', src))
    if isinstance(reason, ssl.SSLError) or isinstance(e, ssl.SSLError):
        return f'SSL_ERROR:{reason}'
    return str(reason)

def _encode_url(url):
    # 非ASCII（日本語ファイル名等）を含む URL は percent-encode しないと
    # urlopen が UnicodeEncodeError で落ち、「到達不能＝リンク切れ/画像切れ」に
    # 誤判定される。日本語ファイル名は WP 案件で日常的なので必ず通す。
    # 既に %xx で encode 済みの部分を二重エンコードしないよう safe に % を含める。
    try:
        p = urlsplit(url)
        host = p.netloc
        try:
            host = p.netloc.encode('idna').decode('ascii')   # 国際化ドメインも punycode 化
        except Exception:
            pass
        return urlunsplit((p.scheme, host,
                           quote(p.path, safe="/%:@&=+$,~*()'!"),
                           quote(p.query, safe="/%:@&=+$,?~*()'!"),
                           quote(p.fragment, safe="/%:@&=+$,?~*()'!")))
    except Exception:
        return url

def fetch(url, method='GET', timeout=10, verify=True):
    context = ctx if verify else ctx_insecure
    try:
        req = Request(_encode_url(url), headers=HEADERS, method=method)
        resp = urlopen(req, context=context, timeout=timeout)
        return resp, None
    except HTTPError as e:
        return e, None
    except (URLError, ssl.SSLError) as e:
        return None, _classify_err(e)
    except Exception as e:
        return None, str(e)

class _NoRedirect(HTTPRedirectHandler):
    # リダイレクトを追跡せず、最初のレスポンス（301/308 等）をそのまま返す
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch_no_redirect(url, method='HEAD', timeout=8, verify=True):
    context = ctx if verify else ctx_insecure
    try:
        opener = build_opener(_NoRedirect, HTTPSHandler(context=context), HTTPHandler)
        req = Request(_encode_url(url), headers=HEADERS, method=method)
        resp = opener.open(req, timeout=timeout)
        return resp, None
    except HTTPError as e:
        # redirect_request=None のため 3xx は HTTPError（e.code に 301/308 が入る）
        return e, None
    except Exception as e:
        return None, str(e)

VOID_ELEMENTS={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

class HTMLAnalyzer(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head=True; self.in_title=False; self.in_script=False; self.in_noscript=False
        self.script_type=''; self._cur_script=[]; self._stack=[]
        self.title=''; self.metas={}; self.has_favicon=False; self.canonical=''
        self.images=[]; self.links=[]; self.forms=[]; self.structured_data=[]
        self.has_main=False; self.has_nav=False; self.has_header=False; self.has_footer=False
        self.h_tags=[]; self._texts=[]; self.css_links=[]

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        # void 要素（終了タグを持たない）はスタックに積まない。積むと終了タグ処理で
        # pop されず、以降の見出しテキスト抽出・階層判定がずれる（BUG-012）。
        if tag not in VOID_ELEMENTS: self._stack.append(tag)
        if tag=='body': self.in_head=False
        elif tag=='title': self.in_title=True
        elif tag=='meta':
            n=a.get('name',a.get('property',''))
            if n: self.metas[n.lower()]=a.get('content','')
        elif tag=='link':
            rel=a.get('rel','')
            if 'icon' in rel: self.has_favicon=True
            if rel=='canonical': self.canonical=a.get('href','')
            if a.get('type','')=='text/css' or rel=='stylesheet':
                href=a.get('href','')
                if href: self.css_links.append(href)
        elif tag=='img': self.images.append({'src':a.get('src',''),'has_alt':'alt' in a,'alt':a.get('alt','')})
        elif tag=='a':
            h=a.get('href','')
            if h: self.links.append(h)
        elif tag=='form': self.forms.append({'action':a.get('action',''),'method':a.get('method','get'),'id':a.get('id','')})
        elif tag=='script': self.in_script=True; self.script_type=a.get('type',''); self._cur_script=[]
        elif tag=='noscript': self.in_noscript=True
        elif tag=='main': self.has_main=True
        elif tag=='nav': self.has_nav=True
        elif tag=='header': self.has_header=True
        elif tag=='footer': self.has_footer=True
        elif tag in ('h1','h2','h3','h4','h5','h6'): self.h_tags.append({'level':int(tag[1]),'text':''})

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1]==tag: self._stack.pop()
        if tag=='title': self.in_title=False
        elif tag=='script':
            self.in_script=False
            if self.script_type=='application/ld+json': self.structured_data.append(''.join(self._cur_script))
            self._cur_script=[]
        elif tag=='noscript': self.in_noscript=False

    def handle_data(self, data):
        if self.in_title: self.title+=data
        if self.in_script: self._cur_script.append(data)
        if not self.in_head and not self.in_script and not self.in_noscript:
            s=data.strip()
            if s:
                self._texts.append(s)
                if self._stack and self._stack[-1] in ('h1','h2','h3','h4','h5','h6') and self.h_tags:
                    self.h_tags[-1]['text']+=s

# ── ページ取得 ──
start=time.time()
cert_error=None
resp,err=fetch(TARGET)
if err and err.startswith('CERT_ERROR'):
    # 証明書エラーを記録したうえで、HTML 解析のためだけに検証なしで再取得する。
    # E1 は cert_error があれば不合格にする（検証なし取得を「合格」にはしない）。
    cert_error=err.split(':',1)[1] if ':' in err else err
    resp,err=fetch(TARGET, verify=False)
load_time=round(time.time()-start,2)
if err or resp is None:
    print(json.dumps({'error':f'取得失敗:{err}','cert_error':cert_error},ensure_ascii=False)); sys.exit(1)

html=resp.read().decode('utf-8',errors='replace')
status=getattr(resp,'status',getattr(resp,'code',0))
resp_headers={k.lower():v for k,v in dict(getattr(resp,'headers',{})).items()}

parser=HTMLAnalyzer()
parse_error=None
try: parser.feed(html)
except Exception as e: parse_error=str(e)[:120]  # 握りつぶさず記録する（BUG-012）

full_text=' '.join(parser._texts)
parsed=urlparse(TARGET)
R={'url':TARGET,'status':status,'load_time_sec':load_time}

# [B2] alt属性
missing_alt=[i['src'] for i in parser.images if not i['has_alt']]
R['check_B2']={'ok':len(missing_alt)==0,'missing':missing_alt[:10],'total':len(parser.images)}

# [B3] title/meta/viewport/favicon
R['check_B3']={'has_title':bool(parser.title.strip()),'title':parser.title.strip(),'has_description':'description' in parser.metas,'description':parser.metas.get('description',''),'has_viewport':'viewport' in parser.metas,'viewport':parser.metas.get('viewport',''),'has_favicon':parser.has_favicon}

# [B4] HTML構造
R['check_B4']={'has_main':parser.has_main,'has_nav':parser.has_nav,'has_header':parser.has_header,'has_footer':parser.has_footer,'h1_count':len([h for h in parser.h_tags if h['level']==1]),'h_structure':parser.h_tags[:15]}

# [A4] ダミーテキスト
DUMMY=['lorem ipsum','ダミーテキスト','サンプルテキスト','ここにテキスト','テキストが入ります','dummy text']
found_dummy=[p for p in DUMMY if p in full_text.lower()]
R['check_A4']={'ok':len(found_dummy)==0,'found':found_dummy}

def check_resource(full, timeout=6):
    # HEAD で確認し、405/403/エラー/0 のときは GET にフォールバックする。
    r,e=fetch(full,method='HEAD',timeout=timeout)
    code=getattr(r,'code',getattr(r,'status',0)) if r else 0
    if e or code in (403,405) or code==0:
        r,e=fetch(full,method='GET',timeout=timeout+2)
        code=getattr(r,'code',getattr(r,'status',0)) if r else 0
    ctype=''
    try: ctype=dict(getattr(r,'headers',{})).get('Content-Type','') if r else ''
    except Exception: pass
    return code,e,ctype

# [C1] 画像取得確認（重複排除した全画像 = <img> src + srcset + CSS背景。HEAD失敗時はGETフォールバック）
C1_CAP=40
img_urls=[]; _seen=set()
for i in parser.images:
    if i['src']: img_urls.append(i['src'])
for m in re.finditer(r'srcset\s*=\s*["\']([^"\']+)["\']', html, re.I):
    for cand in m.group(1).split(','):
        u=cand.strip().split(' ')[0]
        if u: img_urls.append(u)
for m in re.finditer(r'url\(\s*["\']?([^"\')]+\.(?:png|jpe?g|gif|webp|svg|avif)[^"\')]*)', html, re.I):
    img_urls.append(m.group(1))
_imgs=[]
for u in img_urls:
    if u.startswith('data:'): continue
    full=urljoin(TARGET,u)
    if not full.startswith('http') or full in _seen: continue
    _seen.add(full); _imgs.append(full)
broken_imgs=[]; protected_imgs=[]
for full in _imgs[:C1_CAP]:
    code,e,ctype=check_resource(full)
    if code in (401,403):
        # C2 と同じ理由で、認証・アクセス制限は「画像切れ」と分けて記録する。
        protected_imgs.append({'url':full,'status':code})
    elif e or code>=400:
        broken_imgs.append({'url':full,'status':code,'error':(e or '')[:60]})
    elif ctype and 'image' not in ctype.lower() and 'svg' not in ctype.lower() and 'octet-stream' not in ctype.lower():
        broken_imgs.append({'url':full,'status':code,'note':f'非画像Content-Type:{ctype}'})
c1_checked=min(len(_imgs),C1_CAP)
# checked < total は部分確認。レポートでは 🔍 とし checked/total を明記する。
R['check_C1']={'ok':len(broken_imgs)==0,'broken':broken_imgs[:20],'protected':protected_imgs[:20],'checked':c1_checked,'total':len(_imgs),'capped':len(_imgs)>C1_CAP,'partial':c1_checked<len(_imgs),'note':'srcset・CSS背景も対象。JS遅延読込分は静的検査対象外。401/403 は protected に分離'}

# [C2] リンク切れ（内部リンクは全件、外部は上限付き。重複排除・HEAD失敗時GETフォールバック）
INT_CAP=60; EXT_CAP=30
_seenl=set(); internal=[]; external=[]
for href in parser.links:
    if href.startswith(('#','mailto:','tel:','javascript:','data:')): continue
    full=urljoin(TARGET,href)
    if not full.startswith('http'): continue
    full=full.split('#')[0]
    if full in _seenl: continue
    _seenl.add(full)
    (internal if urlparse(full).netloc==parsed.netloc else external).append(full)
to_check=internal[:INT_CAP]+external[:EXT_CAP]
broken_links=[]; protected_links=[]
for full in to_check:
    code,e,_=check_resource(full)
    scope='internal' if urlparse(full).netloc==parsed.netloc else 'external'
    if e: broken_links.append({'url':full,'scope':scope,'error':str(e)[:60]})
    # 401/403 は「リンク切れ」ではなく「認証・アクセス制限で到達確認ができない」。
    # BASIC 認証を掛けたテスト環境や実績置き場が該当し、切れていると混ぜると
    # 意図的な保護を不具合として報告してしまう（逆に、公開されるべきページが
    # 保護されたままの取り違えは見逃せないので protected として必ず残す）。
    elif code in (401,403): protected_links.append({'url':full,'scope':scope,'status':code})
    elif code>=400: broken_links.append({'url':full,'scope':scope,'status':code})
R['check_C2']={'ok':len(broken_links)==0,'broken':broken_links[:20],'protected':protected_links[:20],'has_protected':len(protected_links)>0,'checked':len(to_check),'unique_total':len(_seenl),'internal':len(internal),'external':len(external),'capped':len(internal)>INT_CAP or len(external)>EXT_CAP,'note':'401/403 は broken ではなく protected に分離（意図の確認が必要）'}

# [C4/C5] フォーム構造
form_issues=[]
for f in parser.forms:
    if not f['action']: form_issues.append(f'action属性なし (id={f["id"] or "不明"})')
R['check_C4_C5']={'forms_count':len(parser.forms),'issues':form_issues}

# [C8] 404ページ（ステータスと独自デザイン/導線を分けて評価。デザイン最終判断は目視）
test_404=f"{parsed.scheme}://{parsed.netloc}/qc-test-nonexistent-page-99999"
r404,_=fetch(test_404,timeout=8)
code404=getattr(r404,'code',getattr(r404,'status',0)) if r404 else 0
body404=''
try: body404=r404.read().decode('utf-8',errors='replace')[:20000] if r404 else ''
except Exception: pass
R['check_C8']={'ok':code404==404,'received_status':code404,'soft_404':code404==200,'has_layout':bool(re.search(r'<nav\b|<header\b|<footer\b',body404,re.I)),'has_home_link':bool(re.search(r'href=["\']?/(?:["\'\s>]|$)',body404,re.I)),'note':'ステータスのみ自動。独自デザイン/導線は目視'}

# [D1] OGP（title/image/description を分けて評価。og:image の到達性も確認）
og_title=parser.metas.get('og:title','')
og_image=parser.metas.get('og:image','')
og_description=parser.metas.get('og:description','')
og_url=parser.metas.get('og:url','')
img_ok=None
if og_image:
    code,e,_=check_resource(urljoin(TARGET,og_image))
    img_ok=(not e) and code<400
R['check_D1']={'ok':bool(og_title and og_image),'complete':bool(og_title and og_image and og_description),'og_title':og_title,'og_image':og_image,'og_image_reachable':img_ok,'og_description':og_description,'og_url':og_url,'note':'ok=title+image。descriptionを含む完全性はcomplete'}

# [D2] canonical + www リダイレクト
# リダイレクトを追跡すると 301 が最終 200 に化けて「正規化されていない」と誤判定するため、
# fetch_no_redirect で最初のレスポンス（301/308）を直接見る。
netloc=parsed.netloc
if netloc.startswith('www.'):
    alt_url=f"{parsed.scheme}://{netloc[4:]}{parsed.path}"
else:
    alt_url=f"{parsed.scheme}://www.{netloc}{parsed.path}"
r_alt,e_alt=fetch_no_redirect(alt_url,method='HEAD',timeout=8)
alt_status=getattr(r_alt,'status',getattr(r_alt,'code',0)) if r_alt else 0
alt_location=''
try: alt_location=dict(getattr(r_alt,'headers',{})).get('Location','') or ''
except Exception: pass
R['check_D2']={'canonical':parser.canonical,'canonical_set':bool(parser.canonical),'www_alt_status':alt_status,'www_alt_location':alt_location,'www_alt_error':e_alt,'www_normalized':alt_status in (301,308)}

# [D3] sitemap.xml（存在＋XML本文の妥当性）
sitemap_url=f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
r_sm,_=fetch(sitemap_url,timeout=8)
sm_status=getattr(r_sm,'status',getattr(r_sm,'code',0)) if r_sm else 0
sm_body=''; sm_ctype=''
try:
    if r_sm and sm_status==200:
        sm_body=r_sm.read().decode('utf-8',errors='replace')[:5000]
        sm_ctype=dict(getattr(r_sm,'headers',{})).get('Content-Type','')
except Exception: pass
sm_is_xml=sm_body.lstrip().startswith('<?xml') or '<urlset' in sm_body or '<sitemapindex' in sm_body
R['check_D3']={'ok':sm_status==200 and sm_is_xml,'status':sm_status,'content_type':sm_ctype,'looks_like_xml':sm_is_xml,'note':'200かつXML本文で合格'}

# [D4] robots.txt（存在＋内容：Sitemap行・全体Disallow）
robots_url=f"{parsed.scheme}://{parsed.netloc}/robots.txt"
r_rb,_=fetch(robots_url,timeout=8)
rb_status=getattr(r_rb,'status',getattr(r_rb,'code',0)) if r_rb else 0
rb_body=''
try:
    if r_rb and rb_status==200: rb_body=r_rb.read().decode('utf-8',errors='replace')[:5000]
except Exception: pass
R['check_D4']={'ok':rb_status==200,'status':rb_status,'has_sitemap_directive':bool(re.search(r'(?im)^\s*sitemap\s*:',rb_body)),'disallow_root':bool(re.search(r'(?im)^\s*disallow:\s*/\s*$',rb_body)),'note':'200で設置。Sitemap行有無・Disallow:/ の有無も記載'}

# [D5] no-index チェック（meta robots + X-Robots-Tag ヘッダー。トップページのみ・下層は別途）
robots_meta=parser.metas.get('robots','')
x_robots=resp_headers.get('x-robots-tag','')
_noindex=('noindex' in robots_meta.lower()) or ('noindex' in x_robots.lower())
R['check_D5']={'ok':not _noindex,'robots_meta':robots_meta,'x_robots_tag':x_robots,'scope':'top-page-only','note':'meta と X-Robots-Tag 両方を確認。下層ページは未検査'}

# [D6] 構造化データ
R['check_D6']={'ok':len(parser.structured_data)>0,'count':len(parser.structured_data)}

# [E1/E2] セキュリティ
# 混在コンテンツ：HTTPS ページ内で http:// からロードされる「サブリソース」を検出する。
# <a href> のナビゲーションリンクは混在コンテンツではないので対象外。
# 検出範囲は静的 HTML のみ（JS で後から挿入されるリソースは対象外＝別途 Playwright/目視）。
mixed=[]
if TARGET.startswith('https://'):
    for i in parser.images:
        if i['src'].startswith('http://'): mixed.append(i['src'])
    for c in parser.css_links:
        if c.startswith('http://'): mixed.append(c)
    for m in re.finditer(r'<(?:script|iframe|source|video|audio|embed|track|input|object)\b[^>]*?\b(?:src|poster|srcset|data)\s*=\s*["\']?(http://[^"\'\s>]+)', html, re.I):
        mixed.append(m.group(1))
    for m in re.finditer(r'url\(\s*["\']?(http://[^"\')\s]+)', html, re.I):
        mixed.append(m.group(1))
    mixed=[u for u in dict.fromkeys(mixed)][:20]
R['check_E1']={'ok':TARGET.startswith('https://') and cert_error is None and len(mixed)==0,'is_https':TARGET.startswith('https://'),'hsts':bool(resp_headers.get('strict-transport-security')),'cert_valid':cert_error is None,'cert_error':cert_error,'mixed_content':mixed,'mixed_content_scope':'static-html-only','note':'混在は静的HTMLのみ検査。JS注入分はPlaywright/目視で確認'}
R['check_E2']={'x_content_type_options':bool(resp_headers.get('x-content-type-options')),'x_frame_options':bool(resp_headers.get('x-frame-options')),'csp':bool(resp_headers.get('content-security-policy')),'referrer_policy':bool(resp_headers.get('referrer-policy')),'permissions_policy':bool(resp_headers.get('permissions-policy')),'checked_headers':['X-Content-Type-Options','X-Frame-Options','Content-Security-Policy','Referrer-Policy','Permissions-Policy'],'note':'この5ヘッダーのみ自動確認。未列挙ヘッダーを確認済みと記載しない'}

# [F3] レスポンスタイム
# [F3] TTFB（サーバー応答時間の中央値。ページ全体の表示時間ではない）
ttfbs=[]
for _ in range(3):
    _t=time.time(); _r,_e=fetch(TARGET,method='HEAD',timeout=10)
    if _r is not None: ttfbs.append(time.time()-_t)
if ttfbs:
    _s=sorted(ttfbs); ttfb=round(_s[len(_s)//2] if len(_s)%2 else (_s[len(_s)//2-1]+_s[len(_s)//2])/2,3)
else:
    ttfb=load_time
R['check_F3']={'ok':ttfb<1.5,'ttfb_sec':ttfb,'samples':[round(x,3) for x in ttfbs],'metric':'TTFB','note':'TTFB(サーバー応答)。表示速度はPageSpeed/Navigation Timingで別測定'}

# [H1] GA4 / GA タグ検出
ga_found=any(k in html for k in ['gtag(','G-','UA-','google-analytics.com/analytics','googletagmanager.com/gtag'])
R['check_H1']={'detected':ga_found}

# [H2] GTM 検出
gtm_found='GTM-' in html or ('googletagmanager.com' in html and 'gtm.js' in html)
R['check_H2']={'detected':gtm_found}

# AI分析用データ
R['_parse_error']=parse_error   # HTML パースで例外が出た場合の記録（None が正常）
R['_text']=full_text[:4000]
R['_html_head']=html[:2000]
R['_css_links']=[urljoin(TARGET,c) for c in parser.css_links[:5]]
R['_forms_count']=len(parser.forms)

print(json.dumps(R,ensure_ascii=False,indent=2))
```

---

## Step 5: W3C バリデーター（B1）

以下のURLにWebFetchでアクセスし、HTMLの構文エラーを確認してください（`TARGET_URL` には解析済みURLを使用）：

```
https://validator.w3.org/nu/?doc={TARGET_URL}&out=json
```

取得したJSONから `messages` 配列を確認し、`type: "error"` の件数と内容を記録してください。
（APIが応答しない場合はスキップしてその旨を記載）

---

## Step 6: PageSpeed Insights（F1・F2）

**APIキーを画面（＝会話ログ）に出さないこと。** キーを読み出して WebFetch の URL に埋めると、キーが transcript に平文で残る。以下のスクリプトを `$QC_RUN_DIR/qc_pagespeed.py` に書き込み、`python3 "$QC_RUN_DIR/qc_pagespeed.py" "{TARGET_URL}"` で実行する（キーはプロセス内でのみ使い、出力は指標だけ）。

```python
#!/usr/bin/env python3
import json, os, ssl, sys, urllib.parse, urllib.request

TARGET = sys.argv[1] if len(sys.argv) > 1 else ''
STRATEGY = sys.argv[2] if len(sys.argv) > 2 else 'mobile'
try:
    key = json.load(open(os.path.expanduser('~/.qc-tools/config.json'))).get('pagespeed_api_key', '')
except Exception:
    key = ''
q = {'url': TARGET, 'strategy': STRATEGY}
if key: q['key'] = key          # キーは URL 生成にのみ使用し、絶対に print しない
url = 'https://www.googleapis.com/pagespeedonline/v5/runPagespeed?' + urllib.parse.urlencode(q)
try:
    raw = urllib.request.urlopen(url, context=ssl.create_default_context(), timeout=120).read()
except Exception as e:
    # 429/タイムアウト/キー未設定は「未測定」。合否には数えない（レポートでは 🚫）。
    print(json.dumps({'measured': False, 'reason': type(e).__name__, 'http_code': getattr(e, 'code', None),
                      'key_configured': bool(key)}, ensure_ascii=False)); raise SystemExit(0)

lr = json.loads(raw).get('lighthouseResult', {})
a = lr.get('audits', {})
def au(*keys):
    # Lighthouse は audit 名を改名・削除する（例: uses-webp-images / uses-optimized-images は
    # v13 で廃止され *-insight 系へ統合）。旧名を1つ決め打ちすると、本来測れる F2 が
    # 「未測定」に化ける。候補を順に探し、実在したものを使う。
    for k in keys:
        if k in a:
            return {'audit': k, 'score': a[k].get('score'), 'display': a[k].get('displayValue')}
    return {'audit': None, 'score': None, 'display': None, 'note': f'該当auditなし({"/".join(keys)})'}

out = {
    'measured': True,
    'lighthouse_version': lr.get('lighthouseVersion'),
    'strategy': STRATEGY,
    'performance_score': lr.get('categories', {}).get('performance', {}).get('score'),
    # F1 の内訳
    'lcp': au('largest-contentful-paint'), 'fcp': au('first-contentful-paint'),
    'tbt': au('total-blocking-time'), 'cls': au('cumulative-layout-shift'),
    'speed_index': au('speed-index'),
    # F2（画像最適化）: 新名 → 旧名の順で探す
    'image_delivery': au('image-delivery-insight', 'modern-image-formats', 'uses-webp-images'),
    'image_encode': au('efficiently-encode-images', 'uses-optimized-images'),
    'responsive_images': au('uses-responsive-images', 'unsized-images'),
    # F4（キャッシュ・Minify）の裏付けにも使う
    'cache': au('cache-insight', 'uses-long-cache-ttl'),
    'render_blocking': au('render-blocking-insight', 'render-blocking-resources'),
    'unminified_css': au('unminified-css'), 'unminified_js': au('unminified-javascript'),
    'text_compression': au('uses-text-compression'),
}
print(json.dumps(out, ensure_ascii=False, indent=2))
```

出力の使い方：

- `performance_score` → F1（0.9以上で✅）
- `image_delivery` / `image_encode` / `responsive_images` → F2（`audit` フィールドに実際に使われた audit 名が入るので、備考にそれを書く）
- `cache` / `render_blocking` / `unminified_css` / `unminified_js` / `text_compression` → F4 の裏付け
- `measured: false` の場合は F1・F2 を `🚫 未測定` とし、`reason` と `key_configured` を備考に書く
- **測定できなかった場合（`NO_KEY`・429・タイムアウト・API エラー等）**：F1・F2 は `⚠️ 要確認` にせず **`🚫 未測定`** とする（「問題の可能性あり」ではなく「測っていない」だから）。合否件数には数えない。429/未設定なら `~/.qc-tools/config.json` に `pagespeed_api_key` を設定して再測定できる旨を備考に書く。

---

## Step 6-5: WP-CLI チェック（G1・G2・G3・C10・G4・J1）

**IS_WP=true かつ TARGET_URL がローカル環境（`*.local` ドメインまたは `localhost` を含む）の場合のみ実行してください。**

以下のPythonスクリプトを `$QC_RUN_DIR/qc_wpcli.py` に書き込み、`python3 "$QC_RUN_DIR/qc_wpcli.py" "{TARGET_URL}"` で実行してください。

```python
#!/usr/bin/env python3
import sys, json, os, subprocess
from urllib.parse import urlparse
from pathlib import Path

TARGET = sys.argv[1] if len(sys.argv) > 1 else ''
domain = urlparse(TARGET).netloc

R = {'url': TARGET}

# ── 環境検出 ──
wp_env_json = Path(os.getcwd()) / '.wp-env.json'

if wp_env_json.exists():
    # wp-env 環境
    R['env'] = 'wp-env'
    R['wp_path'] = '(wp-env Docker container)'

    SKIP_PREFIXES = ('Deprecated:', 'PHP Deprecated:', 'ℹ ', 'Running `', '  Running')

    def wp(*args):
        r = subprocess.run(
            ['npx', 'wp-env', 'run', 'cli', 'wp'] + list(args),
            capture_output=True, text=True, cwd=os.getcwd(), timeout=30
        )
        lines = [l for l in r.stdout.splitlines()
                 if not any(l.startswith(p) for p in SKIP_PREFIXES)]
        return '\n'.join(lines).strip()

    check = subprocess.run(
        ['npx', 'wp-env', 'run', 'cli', 'wp', '--info'],
        capture_output=True, text=True, cwd=os.getcwd(), timeout=15
    )
    if check.returncode != 0:
        print(json.dumps({'error': 'wp-env が起動していません。npx wp-env start を実行してください'}))
        sys.exit(1)

else:
    # Local by Flywheel 環境
    R['env'] = 'local'

    SITES_JSON = os.path.expanduser('~/Library/Application Support/Local/sites.json')
    if not os.path.exists(SITES_JSON):
        print(json.dumps({'error': 'ローカル開発環境が見つかりません（Local by Flywheel・wp-env のいずれも未検出）'}))
        sys.exit(1)

    with open(SITES_JSON) as f:
        sites = json.load(f)

    site_id = None
    wp_path = None
    domain_key = domain.replace('.local', '').replace('-', '').replace('_', '').lower()

    for sid, site in sites.items():
        name_key = site.get('name', '').replace(' ', '').replace('-', '').replace('_', '').lower()
        path_key = os.path.basename(site.get('path', '')).replace('-', '').replace('_', '').lower()
        if domain_key in name_key or name_key in domain_key or domain_key in path_key:
            site_id = sid
            wp_path = os.path.join(site.get('path', ''), 'app', 'public')
            break

    if not site_id or not os.path.exists(wp_path or ''):
        print(json.dumps({'error': f'ローカルサイトが見つかりません: {domain}'}))
        sys.exit(1)

    sock = os.path.expanduser(f'~/Library/Application Support/Local/run/{site_id}/mysql/mysqld.sock')
    if not os.path.exists(sock):
        print(json.dumps({'error': 'MySQL ソケットが見つかりません（Local が起動しているか確認）'}))
        sys.exit(1)

    R['wp_path'] = wp_path

    def wp(*args):
        r = subprocess.run(
            ['php', f'-dmysqli.default_socket={sock}', f'-dpdo_mysql.default_socket={sock}',
             '/opt/homebrew/bin/wp', f'--path={wp_path}'] + list(args),
            capture_output=True, text=True
        )
        lines = [l for l in r.stdout.splitlines()
                 if not l.startswith('Deprecated:') and not l.startswith('PHP Deprecated:')]
        return '\n'.join(lines).strip()

# G1: サイトタイトル・キャッチフレーズ
blogname = wp('option', 'get', 'blogname')
blogdesc = wp('option', 'get', 'blogdescription')
R['check_G1'] = {
    'ok': bool(blogname) and blogname != 'Just another WordPress site',
    'blogname': blogname,
    'blogdescription': blogdesc,
}

# G2: パーマリンク構造
permalink = wp('option', 'get', 'permalink_structure')
R['check_G2'] = {
    'ok': permalink not in ('', None),
    'permalink_structure': permalink,
    'note': '/%postname%/ 推奨' if permalink == '/%postname%/' else f'現在: {permalink}',
}

# G3: 管理者メールアドレス
admin_email = wp('option', 'get', 'admin_email')
ng_keywords = ['.local', 'test', 'dev', 'example', 'wpengine']
is_local_email = any(k in admin_email.lower() for k in ng_keywords)
R['check_G3'] = {
    'ok': bool(admin_email) and not is_local_email,
    'admin_email': admin_email,
    'note': 'ローカル用アドレスが残っています' if is_local_email else '',
}

# C10: コメント機能
comment_status = wp('option', 'get', 'default_comment_status')
R['check_C10'] = {
    'ok': comment_status == 'closed',
    'default_comment_status': comment_status,
    'note': 'コメント無効化を推奨' if comment_status == 'open' else 'コメント無効',
}

# G4: プラグイン一覧・更新要否
try:
    plugins = json.loads(wp('plugin', 'list', '--format=json'))
    needs_update = [p['name'] for p in plugins if p.get('update') == 'available']
    R['check_G4'] = {
        'ok': len(needs_update) == 0,
        'active_count': len([p for p in plugins if p.get('status') == 'active']),
        'inactive_count': len([p for p in plugins if p.get('status') == 'inactive']),
        'needs_update': needs_update,
    }
except Exception as e:
    R['check_G4'] = {'error': str(e)}

# J1: バックアップ系プラグイン
BACKUP_KEYWORDS = ['backup', 'updraft', 'backwpup', 'migration', 'duplicator']
try:
    plugins_raw = json.loads(wp('plugin', 'list', '--format=json'))
    backup_plugins = [p['name'] for p in plugins_raw if any(k in p['name'].lower() for k in BACKUP_KEYWORDS) and p.get('status') == 'active']
    R['check_J1'] = {
        'ok': len(backup_plugins) > 0,
        'backup_plugins': backup_plugins,
    }
except Exception as e:
    R['check_J1'] = {'error': str(e)}

print(json.dumps(R, ensure_ascii=False, indent=2))
```

取得したJSONを Step 8 のレポート出力に使用してください。`error` キーが含まれる場合は `👁 手動確認` と記録してください。

---

## Step 7: AI テキスト・コード分析

Step 4 の `_text`・`_html_head`・`_css_links` を参照し、以下を分析してください。
CSS URLがあれば上位1〜2件をWebFetchで取得して分析に使用してください。

**分析範囲の限界と判定ルール（過大判定の禁止）：**
- 入力は **本文先頭4000字・HTML先頭2000字・CSS上位数件・原則トップページのみ**。これはサイト全体ではない。
- AI 由来項目（A1・A2・A3・A6・A9・B10）は、この範囲で問題が無くても **✅（全体合格）にしない**。「検査した範囲で未検出」＝ **🔍 部分確認** とし、`_text` の文字数・対象ページを備考に明記する。
- **A5・A6・A7 はデザインカンプが無ければ「カンプ通り」を自動判定できない**。カンプ未提供時は ✅ にせず **👁 目視確認** とする（CSS から色・フォントの一覧を出すのは可だが、それは「カンプ一致の証明」ではない）。
- 色・フォント・文字サイズは、CSS の静的文字列だけでなく、可能なら Playwright の `getComputedStyle`（主要要素）で裏取りする。静的抽出のみの場合はその旨を備考に書く。

1. **誤字脱字（A1）**: 明らかなタイポ・不自然な日本語
2. **表記ゆれ（A2）**: 同一概念の表記が混在していないか
3. **スペルミス（A3）**: クラス名・属性値などの英語綴りミス
4. **色一覧（A6）**: CSSから `color` / `background-color` の値を抽出して列挙
5. **フォント一覧（A6）**: CSSから `font-family` の値を抽出して列挙
6. **フォントサイズ・行間（A9）**: CSSから本文要素（body/p等）の `font-size`・`line-height` を確認。16px未満または1.5倍未満のものがあれば報告
7. **OGP品質（D1）**: check_D1 を踏まえ、og:title・og:description の内容が適切か確認
8. **HTML構造（B4）**: check_B4 データを元に見出し階層・セマンティクスの妥当性
9. **HTML文法（B1）**: W3Cバリデーター結果を踏まえた評価
10. **アニメーション（B9）**: Playwright結果（check_B9）に基づき、アニメーション定義の有無を報告
11. **クロスブラウザ（B10）**: ベンダープレフィックス漏れ・非推奨プロパティの有無

---

## Step 8: 最終レポートの出力

以下の形式でレポートを出力してください。

**判定記号:**
- ✅ 合格（PASS）：**要件全体を自動で確認できた**場合のみ使用する
- 🔍 部分確認（PARTIAL）：一部だけを自動確認した（全体の合格ではない）。**検査範囲を必ず併記**する（例「先頭8/全22画像を確認」）
- ❌ 不合格（FAIL）：要件違反を確認（詳細を記載）
- ⚠️ 要確認（問題の可能性あり）
- 👁 目視確認が必要（MANUAL）
- 🚫 未測定（NOT_MEASURED）：APIキー未設定・API失敗・読込失敗などで測定できなかった。**合否件数に数えない**
- ➖ 対象外（理由を記載）

**「合格（✅）」を付けてよい条件（厳守）：**
1. 対応する `check_*` の `ok` が `true` であること。
2. `measured`／`expected` フィールドがある項目（B5・B6・B11 等）は `measured === expected` であること。`measured < expected`（読込失敗等）は ✅ ではなく 🚫 未測定 とする。
3. 備考に「目視推奨」「挙動は目視」「先頭N件のみ」等の**未確認事項がある項目は ✅ にしない**（🔍 部分確認 または 👁 とする）。
4. E1 は `cert_valid=true` かつ `mixed_content` が空のときのみ ✅。証明書エラー／混在ありは ❌。JS 注入分は静的検査対象外のため、疑わしければ 🔍。

**部分検査の項目（✅ にせず 🔍 部分確認 とし、検査件数／総件数を明記する）：**
- C1（画像）：`check_C1` は先頭最大8件のみ。`check_B2.total`（全画像数）と比べ、全件確認でなければ 🔍。
- C2（リンク）：`check_C2` は先頭最大15件（`checked`／`total` を併記）。全件でなければ 🔍。
- E1（混在コンテンツ）：静的HTMLのみ検査。
- A1・A2・A3・A6・A9（AI分析）：本文先頭4000字・原則トップページのみが入力。サイト全体の合格にはしない → 🔍（検査範囲を明記）。

**IS_WP=false の場合:** WP専用項目（C10・E3・E4〜E8・F5・G1〜G6・J1）は `➖ 対象外（WordPress専用）` と記入してください。
**HAS_BLOG=false の場合:** I1〜I3 は `➖ 対象外（ブログ機能なし）` と記入してください。
**QC_SKIP に含まれる項目の場合:** 上記より優先して `➖ 設定によりスキップ` と記入してください。チェック済みの結果があっても無視し、この判定を使用してください。

---

### 品質チェックレポート

**チェック対象:** $ARGUMENTS
**実施日時:** （現在日時）
**CMS:** WordPress / Static（該当する方を残す）
**Playwright:** 使用 / 未使用（該当する方を残す）

#### A. デザイン・コンテンツ品質

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| A1 | 誤字脱字がないか | AI分析 | |
| A2 | 表記ゆれがないか | AI分析 | |
| A3 | コードにスペルミスがないか | AI分析 | |
| A4 | ダミーテキスト・ダミー画像が残っていないか | check_A4 | 検出キーワードを記載 |
| A5 | デザインカンプ通りの見た目か | 👁 | スクリーンショットを参考に目視確認 |
| A6 | 色・フォントはカンプ通りか | AI(CSS抽出) | 使用色・フォント一覧を記載 |
| A7 | 画像はカンプ通りか | 👁 | 目視確認 |
| A8 | デザイン・文章のトーンが統一されているか | 👁 | |
| A9 | 本文フォントサイズ16px以上・行間1.5倍以上か | AI(CSS) | 問題があれば詳細を記載 |
| A10 | 必須ページが存在するか（会社情報/プロフィール・プライバシーポリシー等） | 👁 | |
| A11 | ナビゲーション構造が適切か（項目数・名称・パンくず等） | 👁 | |
| A12 | CTAが全ページ・ファーストビューに適切に配置されているか | 👁 | |

#### B. コーディング・フロントエンド品質

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| B1 | HTML/CSSの文法は正しいか | W3C＋AI | エラー件数を記載 |
| B2 | alt属性の書き忘れがないか | check_B2 | alt未設定の画像URLを列挙 |
| B3 | head内にtitle/meta/viewport/faviconが設定されているか | check_B3 | 各項目の有無を記載 |
| B4 | HTML構造・セマンティクスは正しいか | check_B4＋AI | h1数・セマンティクス要素・見出し階層 |
| B5 | レスポンシブで表示崩れがないか（SP/タブ/PC） | check_B5＋👁 | 部分自動（はみ出し要素を検出）。overflow_signals があれば🔍/❌、崩れ全般はスクショ目視 |
| B6 | 水平スクロールが発生していないか | check_B6 | mobile/tablet/desktop 各結果 |
| B7 | スマホUIが適切か（ハンバーガー・タップサイズ等） | check_B7＋👁 | トグルを実操作。opens=false は❌、toggle未検出は👁。タップサイズは目視 |
| B8 | 文字量・画像変化でレイアウトが崩れないか | 👁 | 目視確認 |
| B9 | アニメーションの挙動は正しいか | check_B9＋👁 | 定義有無のみ自動。挙動の正しさは👁目視。reduced_motion対応も記載 |
| B10 | 各種ブラウザで表示崩れがないか（Chrome/Firefox/Safari/Edge） | AI＋👁 | ベンダープレフィックス確認。実機は目視 |
| B11 | コンソール・ネットワークエラーが起きていないか | check_B11 | エラー内容を列挙 |

#### C. 機能・動作確認

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| C1 | 表示されていない画像がないか | check_C1 | 404画像URLを列挙 |
| C2 | リンク切れがないか（内部・外部） | check_C2 | 切れているURLとステータスを列挙 |
| C3 | 電話番号・メールリンクが正しく動作するか | 👁 | |
| C4 | フォームが正しく動作するか（送信・自動返信・管理者通知） | check_C4_C5＋👁 | フォーム数・実送信テスト |
| C5 | フォームのバリデーションが機能するか | 👁 | |
| C6 | フォームの宛先が本番用になっているか | 👁 | |
| C7 | 全ページが意図通り表示されるか（固定・アーカイブ等） | 👁 | |
| C8 | 404ページが独自デザインで表示されるか | check_C8 | |
| C9 | 処理に時間がかかる動作はないか | 👁 | |
| C10 | コメント機能の確認（不要な場合は停止済みか） | check_C10／➖ | WP専用・ローカルはWP-CLI自動取得 |

#### D. SEO・メタ情報

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| D1 | OGPが設定されているか（SNSシェア時のタイトル・画像） | check_D1＋AI | og:title・og:image・og:description の有無と内容 |
| D2 | URL正規化の重複コンテンツ対策（301/canonical） | check_D2 | www リダイレクト状態・canonical タグの有無 |
| D3 | sitemap.xmlが設置されているか | check_D3 | 200＋XML本文の妥当性。Content-Typeも記載 |
| D4 | robots.txtが適切に設置されているか | check_D4 | 200＋Sitemap行有無・Disallow:/の有無 |
| D5 | no-indexが意図せず設定されていないか | check_D5 | meta robots と X-Robots-Tag（トップのみ・下層は👁） |
| D6 | 構造化マークアップ（JSON-LD等）が記述されているか | check_D6 | JSON-LDの件数 |

#### E. セキュリティ

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| E1 | 常時HTTPS化・混在エラーがないか | check_E1 | HTTPS対応・HSTS有無 |
| E2 | セキュリティヘッダーが設定されているか | check_E2 | 5ヘッダー（XCTO・XFO・CSP・Referrer-Policy・Permissions-Policy）のみ自動。未列挙は確認済みにしない |
| E3 | ログイン画面が保護されているか（URL変更・試行制限・2FA） | 👁／➖ | WP専用 |
| E4 | ログインにCAPTCHA等の画像認証が導入されているか | 👁／➖ | WP専用 |
| E5 | 管理者ユーザー名・パスワードが強固か（admin禁止等） | 👁／➖ | WP専用 |
| E6 | 不要なアカウント（テスト・制作者）が削除されているか | 👁／➖ | WP専用 |
| E7 | ユーザー権限が適切に設定されているか（全員管理者にしない） | 👁／➖ | WP専用 |
| E8 | クライアントの管理者アカウントでログイン可能か確認 | 👁／➖ | WP専用 |

#### F. パフォーマンス

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| F1 | PageSpeedスコアが合格水準か | PageSpeed | スコアを記載 |
| F2 | 画像・動画が最適化されているか（WebP・圧縮） | PageSpeed | WebP対応・圧縮状況 |
| F3 | TTFB（サーバー応答）が速いか | check_F3 | TTFB中央値を記載。ページ表示速度はF1(PageSpeed)で別評価 |
| F4 | キャッシュ・Minifyが設定されているか | 👁 | CMS非依存（静的サイトにも適用。CDN・ビルド・サーバー設定で判断） |
| F5 | データベースが最適化されているか | 👁／➖ | WP専用 |

#### G. WordPress管理・設定

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| G1 | サイトタイトル・キャッチフレーズが設定されているか | check_G1／➖ | WP専用・ローカルはWP-CLI自動取得 |
| G2 | パーマリンク構造が適切か | check_G2／➖ | WP専用・ローカルはWP-CLI自動取得 |
| G3 | 管理者メールアドレスが本番用になっているか | check_G3／➖ | WP専用・ローカルはWP-CLI自動取得 |
| G4 | テーマ・プラグインが整理・最新化されているか | check_G4（部分）／➖ | WP専用・ローカルはWP-CLI自動取得（G5・G6は👁） |
| G5 | 管理画面に警告・エラーがないか（PHPバージョン等） | 👁／➖ | WP専用・管理画面で確認 |
| G6 | エディター設定が適切か・フロントCSSが適用されているか | 👁／➖ | WP専用・管理画面で確認 |

#### H. 解析・計測

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| H1 | Google Analytics（GA4）が設置・設定されているか | check_H1＋👁 | タグ検出結果・IP除外・CV設定は目視 |
| H2 | GTM・計測タグが正しく設置されているか | check_H2＋👁 | タグ検出結果を記載 |
| H3 | Google Search Consoleに登録・サイトマップ送信済みか | 👁 | |

#### I. コンテンツ運用（ブログ）

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| I1 | 記事に投稿日・更新日・著者情報が表示されているか | 👁／➖ | ブログ機能がある場合のみ |
| I2 | カテゴリページ・関連記事リンクが設置されているか | 👁／➖ | ブログ機能がある場合のみ |
| I3 | ソーシャルシェアボタン・目次が設置されているか | 👁／➖ | ブログ機能がある場合のみ |

#### J. 引き渡し・運用準備

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| J1 | バックアップが適切に設定されているか | check_J1／➖ | WP専用・ローカルはWP-CLI自動取得 |
| J2 | 制作者側のサーバー情報・アカウントが整理されているか | 👁 | |

---

レポートの末尾に以下を記載してください：

### 自動チェック結果サマリー
- ✅ 合格：X件 / 🔍 部分確認：X件 / ❌ 不合格：X件 / ⚠️ 要確認：X件 / 👁 目視確認：X件 / 🚫 未測定：X件 / ➖ 対象外：X件
- **未測定（🚫）は合否率の分母に含めない**。合否率は「✅ ÷（✅＋❌）」で算出する。

### 検査範囲（このレポートで実際に確認できた範囲）
- 画像：check_C1 で確認 N件 / 全 {check_B2.total} 件
- リンク：check_C2 で確認 {check_C2.checked} 件 / 全 {check_C2.total} 件
- ビューポート：Playwright 成功 {check_B5.measured} / {check_B5.expected}
- AI分析：本文先頭4000字・{対象ページ}（原則トップページのみ）
- 混在コンテンツ：静的HTMLのみ（JS注入分は未検査）
- **このレポートは「一次チェック結果」であり、🔍 部分確認・👁 目視・🚫 未測定 が残る間は品質保証の完了を意味しない。**

### スクリーンショット（Playwright使用時）
- mobile（375px）: `$QC_RUN_DIR/qc_ss_mobile.png`
- tablet（768px）: `$QC_RUN_DIR/qc_ss_tablet.png`
- desktop（1280px）: `$QC_RUN_DIR/qc_ss_desktop.png`
（`$QC_RUN_DIR` は Step 1.5 で作成した実行ごとの作業ディレクトリ。実際のパスに置き換えて記載する）

### 優先度の高い修正箇所
❌ と ⚠️ の項目を優先度順に箇条書きで列挙する

### 目視確認チェックリスト
👁 の項目を番号付きチェックボックス形式で列挙する（WP・ブログ対象外のものは除く）

### 実行証跡（マニフェスト）

結果の再現・監査のため、以下を **`$QC_RUN_DIR/qc_manifest.json`** に保存し、レポートにパスを記載すること（証跡が無いと「どこまで・どの条件で検査したか」を後から復元できない）。判定と検査状態は別フィールドで持ち、`status`（pass/partial/manual/not_measured/fail/na）と `verdict`（該当すれば ok/ng/unknown）を分けて記録する。

```bash
cat > "$QC_RUN_DIR/qc_manifest.json" <<'EOF'
{
  "executed_at": "<YYYY-MM-DD HH:MM:SS>",
  "arguments": "$ARGUMENTS",
  "phase": "<build|server>",
  "cms": "<wp|static|unknown>",
  "blog": <true|false>,
  "skip": ["..."],
  "playwright_used": <true|false>,
  "tool_versions": { "playwright": "1.60.0", "node": "<node -v>", "python": "<python3 -V>" },
  "checked_urls": { "images_checked": "<N>/<total>", "links_checked": "<N>/<total>", "viewports": "<measured>/<expected>" },
  "screenshots": ["<path>"],
  "results": { "<項目ID>": { "status": "partial", "verdict": "unknown", "checked": 8, "total": 22 } }
}
EOF
```

- `tool_versions` は実測値（`node -v` / `python3 -V` / Playwright の package 版）で埋める。
- スクショ等の残したい証跡は、`rm -rf "$QC_RUN_DIR"` の前に恒久的な出力先へコピーしてから消すこと。

---

## Step 9: Google Sheets への書き込み（任意・CCに相談）

Google Sheets への記録が必要かどうかをユーザーに確認してください。

必要な場合は以下を実行してください。

### 9-1: 結果JSONの生成

シートは **4列**に分かれています。1回の品質チェック実行で2つのJSONを生成し、ライターを2回呼び出してください。

#### フェーズと対象項目の対応

| phase 値 | シート列 | 対象項目 |
|----------|---------|---------|
| `build` | 構築後（自動）セクション | A1・A2・A3・A4・A6・A9・B1・B2・B3・B4・D1・D6 |
| `build_visual` | 構築後目視確認セクション | A5・A7・A8・A10・A11・A12・B8 |
| `server` | サーバーアップ後（自動）セクション | B5・B6・B7・B9・B10・B11・C1・C2・C3・C4・C8・C9・C10・D2・D3・D4・D5・E1・E2・E3・F1・F2・F3・F4・G1・G2・H1・H2・I1・I2・I3 |
| `server_visual` | サーバーアップ後目視確認セクション（目視/手動 16件・G3/G4/J1 はローカル WP-CLI で自動取得可） | C5・C6・C7・E4・E5・E6・E7・E8・F5・G3・G4・G5・G6・H3・J1・J2 |

#### `build` または `build_visual` チェック時（2ファイル生成）

```json
// $QC_RUN_DIR/qc_sheet_build.json
{
  "phase": "build",
  "url": "<TARGET_URL>",
  "date": "<YYYY-MM-DD HH:MM>",
  "cms": "<wp または static>",
  "items": {
    "A4": { "verdict": "✅", "note": "ダミーテキストなし" },
    "B1": { "verdict": "❌", "note": "W3Cエラー3件: ..." },
    "B2": { "verdict": "✅", "note": "全画像にalt設定済み" }
  }
}
```

```json
// $QC_RUN_DIR/qc_sheet_build_visual.json
{
  "phase": "build_visual",
  "url": "<TARGET_URL>",
  "date": "<YYYY-MM-DD HH:MM>",
  "cms": "<wp または static>",
  "items": {
    "A5": { "verdict": "👁", "note": "目視確認" },
    "A7": { "verdict": "👁", "note": "目視確認" }
  }
}
```

#### `server` チェック時（2ファイル生成）

```json
// $QC_RUN_DIR/qc_sheet_server.json
{
  "phase": "server",
  "url": "<TARGET_URL>",
  "date": "<YYYY-MM-DD HH:MM>",
  "cms": "<wp または static>",
  "items": {
    "B5":  { "verdict": "✅", "note": "mobile/tablet/desktop OK" },
    "B11": { "verdict": "❌", "note": "コンソールエラー3件: ..." },
    "C3":  { "verdict": "✅", "note": "tel: / mailto: リンクあり" },
    "E3":  { "verdict": "➖", "note": "対象外（WordPress専用）" },
    "F1":  { "verdict": "✅", "note": "スコア 0.91" },
    "G1":  { "verdict": "➖", "note": "対象外（WordPress専用）" }
  }
}
```

```json
// $QC_RUN_DIR/qc_sheet_server_visual.json
{
  "phase": "server_visual",
  "url": "<TARGET_URL>",
  "date": "<YYYY-MM-DD HH:MM>",
  "cms": "<wp または static>",
  "items": {
    "C5":  { "verdict": "👁", "note": "目視確認" },
    "G3":  { "verdict": "➖", "note": "対象外（WordPress専用）" }
  }
}
```

各JSONをBashの `cat > $QC_RUN_DIR/qc_sheet_xxxx.json << 'EOF'` で書き込んでください。

### 9-2: シートへの書き込み

生成したJSONの数だけライターを実行してください（`build`/`server` チェック時はそれぞれ2回）。

```bash
# build チェック時
python3 ~/.qc-tools/qc_sheets_writer.py $QC_RUN_DIR/qc_sheet_build.json
python3 ~/.qc-tools/qc_sheets_writer.py $QC_RUN_DIR/qc_sheet_build_visual.json

# server チェック時
python3 ~/.qc-tools/qc_sheets_writer.py $QC_RUN_DIR/qc_sheet_server.json
python3 ~/.qc-tools/qc_sheets_writer.py $QC_RUN_DIR/qc_sheet_server_visual.json
```

各実行結果を確認し、成功・失敗をユーザーに報告してください。
初回実行時はブラウザが開いて Google 認証が必要になります。
新しいサイトの場合は `QC_{ドメイン名}` というシートが自動作成されます。

**エラーが出た場合の対処：**
- `認証ファイルが見つかりません` → `~/.qc-tools/sheets_credentials.json` が未配置
- `シートへの接続に失敗` → 認証エラーの可能性。`~/.qc-tools/sheets_token.pickle` を削除して再試行
