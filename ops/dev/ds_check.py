"""Aurora Design System checks (stdlib only).

  python -B ops/dev/ds_check.py          # check: AA contrast of text tokens in both themes, light blocks identical, app copies in sync
  python -B ops/dev/ds_check.py --sync   # write the app copies from design/aurora-ds/aurora-ds.css, then check
Exit code 0 = all checks pass.
"""
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "design" / "aurora-ds" / "aurora-ds.css"
COPIES = [ROOT / "apps" / "aurora-universal" / "web" / "ds" / "aurora-ds.css"]

# (foreground, background) pairs that carry text. 4.5:1 = WCAG 2.2 AA for normal text.
PAIRS = [("au-ink", b) for b in ("au-bg", "au-surface", "au-surface-2", "au-surface-3")] + \
        [("au-ink-2", b) for b in ("au-bg", "au-surface", "au-surface-2")] + \
        [("au-mute", b) for b in ("au-bg", "au-surface", "au-surface-2")] + \
        [("au-accent", b) for b in ("au-bg", "au-surface", "au-surface-2")] + \
        [("au-primary-ink", "au-primary"), ("au-primary-ink", "au-primary-hover")] + \
        [(c, "au-surface") for c in ("au-ok", "au-warn", "au-bad")] + [(c, "au-bg") for c in ("au-ok", "au-warn", "au-bad")]
WHITE_ON = ["au-bad-bg"]


def lum(hexc):
    h = hexc.lstrip("#"); r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True); return (la + 0.05) / (lb + 0.05)


def block(css, selector):
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\n\s*\}", css, re.S)
    if not m: raise SystemExit("block not found: " + selector)
    return dict(re.findall(r"--(au-[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", m.group(1)))


def main():
    if "--sync" in sys.argv:
        for c in COPIES: c.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(SRC, c)
    css = SRC.read_text(encoding="utf-8")
    themes = {"dark": block(css, ':root,[data-theme="dark"]'), "light": block(css, '[data-theme="light"]')}
    media_light = block(css, ':root:not([data-theme="dark"])')
    res = {"pairs": [], "ok": True}
    if media_light != themes["light"]:
        res["ok"] = False; res["light_blocks_differ"] = sorted(set(media_light.items()) ^ set(themes["light"].items()))
    for name, t in themes.items():
        for fg, bg in PAIRS:
            r = ratio(t[fg], t[bg]); ok = r >= 4.5
            res["pairs"].append({"theme": name, "fg": fg, "bg": bg, "ratio": round(r, 2), "aa": ok}); res["ok"] &= ok
        for bg in WHITE_ON:
            r = ratio("#ffffff", t[bg]); ok = r >= 4.5
            res["pairs"].append({"theme": name, "fg": "#ffffff", "bg": bg, "ratio": round(r, 2), "aa": ok}); res["ok"] &= ok
    for c in COPIES:
        same = c.exists() and c.read_bytes() == SRC.read_bytes()
        res.setdefault("copies", {})[str(c.relative_to(ROOT))] = same; res["ok"] &= same
    bad = [p for p in res["pairs"] if not p["aa"]]
    print(json.dumps({"ok": res["ok"], "failing": bad, "copies": res.get("copies"), "light_blocks_differ": res.get("light_blocks_differ"),
                      "min_ratio": min(p["ratio"] for p in res["pairs"])}, indent=1))
    if "--report" in sys.argv: Path(sys.argv[sys.argv.index("--report") + 1]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
