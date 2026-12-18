"""Aurora Design System: AA contrast of every text token pair in both themes, identical light blocks, app copies in sync."""
import subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DesignSystem(unittest.TestCase):
    def test_tokens_contrast_and_copies(self):
        r = subprocess.run([sys.executable, "-B", str(ROOT / "ops" / "dev" / "ds_check.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_client_uses_synced_copy_and_no_external_assets(self):
        html = (ROOT / "apps" / "aurora-universal" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="ds/aurora-ds.css"', html)
        self.assertNotRegex(html, r'(src|href)="https?://')          # no CDN: CSP is default-src 'self'
        for a in ("assets/aurora-mark.webp", "assets/aurora-mark-256.webp", "assets/favicon.png", "assets/apple-touch-icon.png"):
            self.assertIn(a, html); self.assertTrue((ROOT / "apps" / "aurora-universal" / "web" / a).is_file(), a)


if __name__ == "__main__":
    unittest.main()
