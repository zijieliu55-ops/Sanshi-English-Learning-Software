"""Checks for the visible 2.0.0 brand and compatibility with existing local records."""
from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class BrandRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        cls.app_js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        cls.growth_js = (ROOT / "static" / "growth.js").read_text(encoding="utf-8")
        cls.desktop = (ROOT / "desktop.py").read_text(encoding="utf-8")

    def test_page_uses_new_wordmark_and_has_no_old_monogram(self):
        self.assertIn("<title>叁拾英语 · 每天走一小阶</title>", self.index)
        self.assertIn('class="brand-name">叁拾英语</div>', self.index)
        self.assertIn('src="/static/icons/sanshi-128.png"', self.index)
        self.assertNotIn('class="brand-mark">拾', self.index)
        self.assertNotIn("data:image/svg+xml", self.index)

    def test_favicon_and_installable_manifest_are_linked_to_real_files(self):
        for ref in ("favicon.ico", "favicon-16x16.png", "favicon-32x32.png", "apple-touch-icon.png"):
            self.assertIn(f'/static/{ref}', self.index)
            self.assertGreater((ROOT / "static" / ref).stat().st_size, 100)
        manifest = json.loads((ROOT / "static" / "site.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "叁拾英语")
        self.assertEqual(manifest["short_name"], "叁拾英语")
        for icon in manifest["icons"]:
            path = ROOT / "static" / icon["src"].removeprefix("/static/")
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_windows_ico_contains_multiple_rendered_sizes(self):
        data = (ROOT / "assets" / "sanshi.ico").read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind), (0, 1))
        self.assertGreaterEqual(count, 5)
        sizes = set()
        for i in range(count):
            width, height = struct.unpack_from("<BB", data, 6 + i * 16)
            sizes.add((width or 256, height or 256))
        self.assertTrue({(16, 16), (32, 32), (48, 48), (256, 256)}.issubset(sizes))

    def test_js_uses_new_namespace_and_reads_old_local_drafts_as_fallback(self):
        self.assertIn("window.Sanshi = {", self.app_js)
        self.assertNotIn("window.Shiji", self.app_js)
        self.assertIn("localStorage.getItem(draftKey(key)) || localStorage.getItem(`shiji-draft:${key}`)", self.app_js)
        self.assertIn("sessionStorage.getItem('sanshi-active') || sessionStorage.getItem('shiji-active')", self.app_js)
        self.assertIn("window.Sanshi", self.growth_js)

    def test_desktop_uses_new_app_id_and_custom_icons(self):
        self.assertIn('APP_NAME = "叁拾英语"', self.desktop)
        self.assertIn('APP_USER_MODEL_ID = "Sanshi.English.Study"', self.desktop)
        self.assertIn("SetCurrentProcessExplicitAppUserModelID", self.desktop)
        self.assertIn('"sanshi.ico"', self.desktop)
        self.assertIn('"sanshi-64.png"', self.desktop)
        self.assertNotIn('"app.ico"', self.desktop)
        self.assertNotIn('text="拾"', self.desktop)


if __name__ == "__main__":
    unittest.main()
