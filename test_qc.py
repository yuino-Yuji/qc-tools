#!/usr/bin/env python3
"""qc-tools 回帰テスト（標準ライブラリの unittest のみ。ネットワーク不要）。

実行: python3 test_qc.py

カバー範囲:
- 設定検証（validate_config）: 型・許可値・未知キー・サイズ・空APIキーの扱い
- phase 整合: 項目キーが複数 phase に重複しないこと／phase 外キー検出
- HTMLAnalyzer: void 要素でスタックが崩れないこと（BUG-012）
- 混在コンテンツ判定ロジックの素片（BUG-005 の正規表現）
"""
import os, re, sys, unittest
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
QC_MD = os.path.join(HERE, 'quality-check.md')


def _extract_block(marker):
    src = open(QC_MD, encoding='utf-8').read()
    for code in re.findall(r'```python\n(.*?)```', src, re.S):
        if marker in code:
            return code
    raise AssertionError(f'marker {marker!r} を含む python ブロックが見つからない')


class TestValidateConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import qc_setup_server as s
        cls.s = s

    def test_valid(self):
        cfg, key = self.s.validate_config({'cms': 'wp', 'blog': True, 'skip': ['A5', 'B10']})
        self.assertEqual(cfg['cms'], 'wp')
        self.assertTrue(cfg['blog'])
        self.assertEqual(cfg['skip'], ['A5', 'B10'])
        self.assertIsNone(key)

    def test_invalid_cms(self):
        with self.assertRaises(self.s.ConfigError):
            self.s.validate_config({'cms': 'drupal'})

    def test_invalid_skip_id(self):
        with self.assertRaises(self.s.ConfigError):
            self.s.validate_config({'cms': 'wp', 'skip': ['ZZ9']})

    def test_skip_must_be_list(self):
        with self.assertRaises(self.s.ConfigError):
            self.s.validate_config({'cms': 'wp', 'skip': 'A5'})

    def test_unknown_key_rejected(self):
        with self.assertRaises(self.s.ConfigError):
            self.s.validate_config({'cms': 'wp', 'evil': 1})

    def test_notes_size_limit(self):
        with self.assertRaises(self.s.ConfigError):
            self.s.validate_config({'cms': 'wp', 'notes': 'x' * 2001})

    def test_empty_api_key_means_no_change(self):
        _, key = self.s.validate_config({'cms': 'wp', 'pagespeed_api_key': '   '})
        self.assertIsNone(key)

    def test_api_key_passthrough(self):
        _, key = self.s.validate_config({'cms': 'wp', 'pagespeed_api_key': 'AIzaXYZ'})
        self.assertEqual(key, 'AIzaXYZ')


class TestPhaseIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import qc_sheets_writer as w
        except Exception as e:  # google ライブラリ未導入環境ではスキップ
            raise unittest.SkipTest(f'qc_sheets_writer をインポートできない: {e}')
        cls.w = w

    def test_no_key_in_two_phases(self):
        seen = {}
        for phase, items in self.w.PHASE_SECTIONS.items():
            for (k, _, _) in items:
                self.assertNotIn(k, seen, f'{k} が {seen.get(k)} と {phase} に重複')
                seen[k] = phase

    def test_foreign_key_detection(self):
        # build に server 項目 C1 を混ぜたら「phase 外」と検出できる
        allowed = {k for (k, _, _) in self.w.PHASE_SECTIONS['build']}
        items = {'A4': {}, 'C1': {}}
        foreign = [k for k in items if k not in allowed]
        self.assertEqual(foreign, ['C1'])


class TestHTMLAnalyzerVoid(unittest.TestCase):
    """BUG-012: void 要素でパーサのスタックが崩れないこと。"""
    @classmethod
    def setUpClass(cls):
        code = _extract_block('class HTMLAnalyzer')
        # クラス定義と VOID_ELEMENTS までを抽出して exec（ネットワーク部分は含めない）
        m = re.search(r'(VOID_ELEMENTS=.*?)(?=\n# ── ページ取得|\nstart=time)', code, re.S)
        assert m, 'HTMLAnalyzer 抽出に失敗'
        ns = {'HTMLParser': HTMLParser}
        exec(m.group(1), ns)
        cls.Analyzer = ns['HTMLAnalyzer']
        cls.VOID = ns['VOID_ELEMENTS']

    def test_void_not_on_stack(self):
        p = self.Analyzer()
        p.feed('<body><div><img src="a.png"><br><input><h2>見出し</h2></div></body>')
        # 終了後、スタックは空に戻る（void を積んでいたら残る）
        self.assertEqual(p._stack, [])
        # 見出しテキストが正しく取れている（void が積まれていると top がずれて取れない）
        self.assertEqual([h['text'] for h in p.h_tags], ['見出し'])

    def test_images_and_links(self):
        p = self.Analyzer()
        p.feed('<body><img src="x.jpg" alt="a"><a href="/y">link</a></body>')
        self.assertEqual(p.images[0]['src'], 'x.jpg')
        self.assertTrue(p.images[0]['has_alt'])
        self.assertIn('/y', p.links)


class TestMixedContentRegex(unittest.TestCase):
    """BUG-005: サブリソースの http:// を拾い、<a href> は拾わないこと。"""
    SUBRES = r'<(?:script|iframe|source|video|audio|embed|track|input|object)\b[^>]*?\b(?:src|poster|srcset|data)\s*=\s*["\']?(http://[^"\'\s>]+)'

    def test_detects_http_script(self):
        html = '<script src="http://cdn.example/a.js"></script>'
        self.assertTrue(re.search(self.SUBRES, html, re.I))

    def test_ignores_anchor_href(self):
        html = '<a href="http://external.example/">link</a>'
        self.assertIsNone(re.search(self.SUBRES, html, re.I))


if __name__ == '__main__':
    unittest.main(verbosity=2)
