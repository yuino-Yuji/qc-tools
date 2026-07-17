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

**フェーズ別のチェック対象：**
- `build`（構築後）: Step 3 の HTML/CSS チェックのみ実行。Step 2（Playwright）はスキップ。
- `server`（サーバー後）: Step 2（Playwright）+ Step 3 の HTML/CSS チェックを両方実行。

以下の手順でWebサイトの品質チェックを実行し、全66項目のレポートを出力してください。

---

## Step 1: WordPress 自動検出（cms 未指定の場合のみ）

cms 引数が指定されている場合はこのステップをスキップして IS_WP を引数から設定してください。

cms 未指定の場合は以下を実行してください：

```bash
curl -s -o /dev/null -w "%{http_code}" {TARGET_URL}wp-json/wp/v2/ 2>/dev/null
```

- `200` → IS_WP=true（WordPress を検出）
- その他 → IS_WP=false（Static サイトとして扱う）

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

以下のJavaScriptを `/tmp/qc_playwright.js` に書き込み、`node /tmp/qc_playwright.js "{TARGET_URL}"` で実行してください。

```javascript
const { chromium } = require(require('os').homedir() + '/.qc-tools/node_modules/playwright');

const url = process.argv[2];
if (!url) { console.log(JSON.stringify({ error: 'URL未指定' })); process.exit(1); }

const VIEWPORTS = [
  { name: 'mobile',  width: 375,  height: 812 },
  { name: 'tablet',  width: 768,  height: 1024 },
  { name: 'desktop', width: 1280, height: 800 },
];

async function main() {
  const browser = await chromium.launch({ headless: true });
  const results = { url, viewports: {} };
  const allConsoleErrors = [], allNetworkErrors = [];

  for (const vp of VIEWPORTS) {
    const page = await browser.newContext().then(c => c.newPage());
    await page.setViewportSize({ width: vp.width, height: vp.height });
    const ce = [], ne = [];
    page.on('console', m => { if (m.type() === 'error') ce.push(m.text().slice(0, 200)); });
    page.on('requestfailed', r => ne.push({ url: r.url().slice(0, 200), error: r.failure()?.errorText }));

    try {
      await page.goto(url, { waitUntil: 'networkidle', timeout: 30000 });
      await page.waitForTimeout(800);

      const horizontalScroll = await page.evaluate(() =>
        document.documentElement.scrollWidth > document.documentElement.clientWidth + 2
      );
      const hasAnimations = await page.evaluate(() =>
        Array.from(document.querySelectorAll('*')).some(el => {
          const s = window.getComputedStyle(el);
          return s.animationName !== 'none' || parseFloat(s.transitionDuration) > 0;
        })
      );

      // B7: ハンバーガーメニューの存在確認（mobile のみ）
      let hamburgerExists = false;
      if (vp.name === 'mobile') {
        hamburgerExists = await page.evaluate(() => {
          const selectors = [
            '[class*="hamburger"]', '[class*="burger"]', '[class*="menu-toggle"]',
            '[class*="nav-toggle"]', '[aria-label*="メニュー"]', '[aria-label*="menu"]',
            'button[class*="nav"]', '[class*="drawer"]'
          ];
          return selectors.some(s => document.querySelector(s) !== null);
        });
      }

      const ssPath = `/tmp/qc_ss_${vp.name}.png`;
      await page.screenshot({ path: ssPath, fullPage: false });

      results.viewports[vp.name] = {
        horizontal_scroll: horizontalScroll,
        has_animations: hasAnimations,
        hamburger_exists: hamburgerExists,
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
  results.check_B5 = { ok: ok_vps.length === VIEWPORTS.length, per_viewport: Object.fromEntries(Object.entries(results.viewports).filter(([,v])=>!v.error).map(([k,v])=>[k, v.horizontal_scroll ? 'NG' : 'OK'])) };
  results.check_B6 = { ok: ok_vps.every(v => !v.horizontal_scroll), detail: Object.fromEntries(Object.entries(results.viewports).filter(([,v])=>!v.error).map(([k,v])=>[k, v.horizontal_scroll ? '水平スクロールあり' : 'OK'])) };
  results.check_B7 = { hamburger_on_mobile: results.viewports['mobile']?.hamburger_exists ?? null };
  results.check_B9 = { animations_detected: ok_vps.some(v => v.has_animations) };
  results.check_B11_console = { ok: allConsoleErrors.length === 0, errors: [...new Set(allConsoleErrors)].slice(0, 10) };
  results.check_B11_network = { ok: allNetworkErrors.length === 0, errors: [...new Map(allNetworkErrors.map(e=>[e.url,e])).values()].slice(0, 10) };
  results.screenshots = VIEWPORTS.filter(vp => !results.viewports[vp.name]?.error).map(vp => ({ viewport: vp.name, path: results.viewports[vp.name]?.screenshot }));

  console.log(JSON.stringify(results, null, 2));
}
main().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
```

---

## Step 4: HTML/CSS 自動チェック

以下のPythonスクリプトを `/tmp/qc_html.py` に書き込み、`python3 /tmp/qc_html.py "{TARGET_URL}"` で実行してください。
**Python標準ライブラリのみ（pip install 不要）**

```python
#!/usr/bin/env python3
import sys, json, ssl, time, re
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser

TARGET = sys.argv[1] if len(sys.argv) > 1 else ''
if not TARGET.startswith(('http://', 'https://')):
    TARGET = 'https://' + TARGET

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; SiteQualityChecker/1.0)', 'Accept': 'text/html,*/*;q=0.9', 'Accept-Language': 'ja,en;q=0.8'}

def fetch(url, method='GET', timeout=10):
    try:
        req = Request(url, headers=HEADERS, method=method)
        resp = urlopen(req, context=ctx, timeout=timeout)
        return resp, None
    except HTTPError as e:
        return e, None
    except Exception as e:
        return None, str(e)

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
        a=dict(attrs); self._stack.append(tag)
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
resp,err=fetch(TARGET)
load_time=round(time.time()-start,2)
if err or resp is None:
    print(json.dumps({'error':f'取得失敗:{err}'})); sys.exit(1)

html=resp.read().decode('utf-8',errors='replace')
status=getattr(resp,'status',getattr(resp,'code',0))
resp_headers={k.lower():v for k,v in dict(getattr(resp,'headers',{})).items()}

parser=HTMLAnalyzer()
try: parser.feed(html)
except: pass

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

# [C1] 画像取得確認（最大8件）
broken_imgs=[]
for img in parser.images[:8]:
    src=img['src']
    if not src or src.startswith('data:'): continue
    r,e=fetch(urljoin(TARGET,src),method='HEAD',timeout=6)
    code=getattr(r,'code',getattr(r,'status',0)) if r else 0
    if e or code>=400: broken_imgs.append(src)
R['check_C1']={'ok':len(broken_imgs)==0,'broken':broken_imgs}

# [C2] リンク切れ（最大15件）
broken_links,checked=[],0
for href in parser.links:
    if href.startswith(('#','mailto:','tel:','javascript:','data:')): continue
    full_link=urljoin(TARGET,href)
    if not full_link.startswith('http'): continue
    r,e=fetch(full_link,method='HEAD',timeout=6)
    code=getattr(r,'code',getattr(r,'status',0)) if r else 0
    if e: broken_links.append({'url':full_link,'error':str(e)[:60]})
    elif code>=400: broken_links.append({'url':full_link,'status':code})
    checked+=1
    if checked>=15: break
R['check_C2']={'ok':len(broken_links)==0,'broken':broken_links,'checked':checked,'total':len(parser.links)}

# [C4/C5] フォーム構造
form_issues=[]
for f in parser.forms:
    if not f['action']: form_issues.append(f'action属性なし (id={f["id"] or "不明"})')
R['check_C4_C5']={'forms_count':len(parser.forms),'issues':form_issues}

# [C8] 404ページ
test_404=f"{parsed.scheme}://{parsed.netloc}/qc-test-nonexistent-page-99999"
r404,_=fetch(test_404,timeout=8)
code404=getattr(r404,'code',getattr(r404,'status',0)) if r404 else 0
R['check_C8']={'ok':code404==404,'received_status':code404}

# [D1] OGP
og_title=parser.metas.get('og:title','')
og_image=parser.metas.get('og:image','')
og_description=parser.metas.get('og:description','')
R['check_D1']={'ok':bool(og_title and og_image),'og_title':og_title,'og_image':og_image,'og_description':og_description}

# [D2] canonical + www リダイレクト
netloc=parsed.netloc
if netloc.startswith('www.'):
    alt_url=f"{parsed.scheme}://{netloc[4:]}{parsed.path}"
else:
    alt_url=f"{parsed.scheme}://www.{netloc}{parsed.path}"
r_alt,_=fetch(alt_url,method='HEAD',timeout=8)
alt_status=getattr(r_alt,'status',getattr(r_alt,'code',0)) if r_alt else 0
R['check_D2']={'canonical':parser.canonical,'canonical_set':bool(parser.canonical),'www_alt_status':alt_status,'www_normalized':alt_status in (301,308)}

# [D3] sitemap.xml
sitemap_url=f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
r_sm,_=fetch(sitemap_url,timeout=8)
sm_status=getattr(r_sm,'status',getattr(r_sm,'code',0)) if r_sm else 0
R['check_D3']={'ok':sm_status==200,'status':sm_status}

# [D4] robots.txt
robots_url=f"{parsed.scheme}://{parsed.netloc}/robots.txt"
r_rb,_=fetch(robots_url,timeout=8)
rb_status=getattr(r_rb,'status',getattr(r_rb,'code',0)) if r_rb else 0
R['check_D4']={'ok':rb_status==200}

# [D5] no-index チェック
robots_meta=parser.metas.get('robots','')
R['check_D5']={'ok':'noindex' not in robots_meta.lower(),'robots_meta':robots_meta}

# [D6] 構造化データ
R['check_D6']={'ok':len(parser.structured_data)>0,'count':len(parser.structured_data)}

# [E1/E2] セキュリティ
R['check_E1']={'is_https':TARGET.startswith('https://'),'hsts':bool(resp_headers.get('strict-transport-security'))}
R['check_E2']={'x_content_type_options':bool(resp_headers.get('x-content-type-options')),'x_frame_options':bool(resp_headers.get('x-frame-options')),'csp':bool(resp_headers.get('content-security-policy'))}

# [F3] レスポンスタイム
R['check_F3']={'ok':load_time<3.0,'load_time_sec':load_time,'note':'3秒未満で合格'}

# [H1] GA4 / GA タグ検出
ga_found=any(k in html for k in ['gtag(','G-','UA-','google-analytics.com/analytics','googletagmanager.com/gtag'])
R['check_H1']={'detected':ga_found}

# [H2] GTM 検出
gtm_found='GTM-' in html or ('googletagmanager.com' in html and 'gtm.js' in html)
R['check_H2']={'detected':gtm_found}

# AI分析用データ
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

まず APIキーを読み込んでください：

```bash
python3 -c "
import json, os
p = os.path.expanduser('~/.qc-tools/config.json')
try:
    k = json.load(open(p)).get('pagespeed_api_key','')
    print(k if k else 'NO_KEY')
except: print('NO_KEY')
"
```

- キーが取得できた場合（`NO_KEY` 以外）: 以下の URL を使用

```
https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url={TARGET_URL}&strategy=mobile&key={API_KEY}
```

- `NO_KEY` の場合: `&key=...` なしの URL を使用

上記 URL に WebFetch でアクセスし、以下を取得してください：

- `lighthouseResult.categories.performance.score` → パフォーマンススコア（0〜1、0.9以上で✅）
- `lighthouseResult.audits["uses-webp-images"].score` と `displayValue` → 次世代フォーマット
- `lighthouseResult.audits["uses-optimized-images"].score` と `displayValue` → 画像最適化
- `lighthouseResult.audits["largest-contentful-paint"].displayValue` → LCP
- `lighthouseResult.audits["total-blocking-time"].displayValue` → TBT
- 429エラーの場合：APIキー未設定または上限超過。`~/.qc-tools/config.json` に `pagespeed_api_key` を設定してください。設定方法は README を参照。

---

## Step 6-5: WP-CLI チェック（G1・G2・G3・C10・G4・J1）

**IS_WP=true かつ TARGET_URL がローカル環境（`*.local` ドメインまたは `localhost` を含む）の場合のみ実行してください。**

以下のPythonスクリプトを `/tmp/qc_wpcli.py` に書き込み、`python3 /tmp/qc_wpcli.py "{TARGET_URL}"` で実行してください。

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
- ✅ 合格
- ❌ 不合格（詳細を記載）
- ⚠️ 要確認（問題の可能性あり）
- 👁 目視確認が必要
- ➖ 対象外（理由を記載）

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
| B5 | レスポンシブで表示崩れがないか（SP/タブ/PC） | check_B5 | 各ビューポートの結果を記載 |
| B6 | 水平スクロールが発生していないか | check_B6 | mobile/tablet/desktop 各結果 |
| B7 | スマホUIが適切か（ハンバーガー・タップサイズ等） | check_B7＋👁 | ハンバーガー検出結果を記載 |
| B8 | 文字量・画像変化でレイアウトが崩れないか | 👁 | 目視確認 |
| B9 | アニメーションの挙動は正しいか | check_B9＋👁 | 定義有無を自動確認・挙動は目視 |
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
| D3 | sitemap.xmlが設置されているか | check_D3 | ステータスコードを記載 |
| D4 | robots.txtが適切に設置されているか | check_D4 | |
| D5 | no-indexが意図せず設定されていないか | check_D5 | robots meta の値を記載 |
| D6 | 構造化マークアップ（JSON-LD等）が記述されているか | check_D6 | JSON-LDの件数 |

#### E. セキュリティ

| No | チェック項目 | 判定 | 詳細・備考 |
|----|------------|:----:|----------|
| E1 | 常時HTTPS化・混在エラーがないか | check_E1 | HTTPS対応・HSTS有無 |
| E2 | セキュリティヘッダーが設定されているか | check_E2 | X-Content-Type-Options・X-Frame-Options・CSPの有無 |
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
| F3 | レスポンスタイムが3秒未満か | check_F3 | レスポンスタイムを記載 |
| F4 | キャッシュ・Minifyが設定されているか | 👁／➖ | WP専用 |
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
- ✅ 合格：X件 / ❌ 不合格：X件 / ⚠️ 要確認：X件 / 👁 目視確認：X件 / ➖ 対象外：X件

### スクリーンショット（Playwright使用時）
- mobile（375px）: /tmp/qc_ss_mobile.png
- tablet（768px）: /tmp/qc_ss_tablet.png
- desktop（1280px）: /tmp/qc_ss_desktop.png

### 優先度の高い修正箇所
❌ と ⚠️ の項目を優先度順に箇条書きで列挙する

### 目視確認チェックリスト
👁 の項目を番号付きチェックボックス形式で列挙する（WP・ブログ対象外のものは除く）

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
| `server_visual` | サーバーアップ後目視確認セクション（完全手動16件） | C5・C6・C7・E4・E5・E6・E7・E8・F5・G3・G4・G5・G6・H3・J1・J2 |

#### `build` または `build_visual` チェック時（2ファイル生成）

```json
// /tmp/qc_sheet_build.json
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
// /tmp/qc_sheet_build_visual.json
{
  "phase": "build_visual",
  "url": "<TARGET_URL>",
  "date": "<YYYY-MM-DD HH:MM>",
  "cms": "<wp または static>",
  "items": {
    "A1": { "verdict": "👁", "note": "目視確認" },
    "A5": { "verdict": "👁", "note": "目視確認" }
  }
}
```

#### `server` チェック時（2ファイル生成）

```json
// /tmp/qc_sheet_server.json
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
// /tmp/qc_sheet_server_visual.json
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

各JSONをBashの `cat > /tmp/qc_sheet_xxxx.json << 'EOF'` で書き込んでください。

### 9-2: シートへの書き込み

生成したJSONの数だけライターを実行してください（`build`/`server` チェック時はそれぞれ2回）。

```bash
# build チェック時
python3 ~/.qc-tools/qc_sheets_writer.py /tmp/qc_sheet_build.json
python3 ~/.qc-tools/qc_sheets_writer.py /tmp/qc_sheet_build_visual.json

# server チェック時
python3 ~/.qc-tools/qc_sheets_writer.py /tmp/qc_sheet_server.json
python3 ~/.qc-tools/qc_sheets_writer.py /tmp/qc_sheet_server_visual.json
```

各実行結果を確認し、成功・失敗をユーザーに報告してください。
初回実行時はブラウザが開いて Google 認証が必要になります。
新しいサイトの場合は `QC_{ドメイン名}` というシートが自動作成されます。

**エラーが出た場合の対処：**
- `認証ファイルが見つかりません` → `~/.qc-tools/sheets_credentials.json` が未配置
- `シートへの接続に失敗` → 認証エラーの可能性。`~/.qc-tools/sheets_token.pickle` を削除して再試行
