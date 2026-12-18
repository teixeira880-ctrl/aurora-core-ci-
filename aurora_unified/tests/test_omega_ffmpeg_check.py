"""check_ffmpeg_licence.py refuses GPL / non-free builds and accepts an LGPL build (fake ffmpeg executables, no real
FFmpeg needed). Run: python -B -m unittest discover -s tests -p 'test_omega_ffmpeg_check.py'"""
import os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path

CHK = Path(__file__).resolve().parents[2] / "docs" / "construction-360" / "multimedia" / "check_ffmpeg_licence.py"
ENC = " V....D libvpx-vp9           libvpx VP9 (codec vp9)\\n A....D libopus              libopus Opus (codec opus)\\n A....D aac                  AAC (Advanced Audio Coding)"


def fake(conf):
    d = tempfile.mkdtemp(prefix="fakeff-"); p = Path(d) / "ffmpeg"
    p.write_text('#!/bin/sh\nif [ "$2" = "-version" ]; then printf "ffmpeg version 7.0-fake\\nconfiguration: %s\\n"; else printf "Encoders:\\n%s\\n"; fi\n' % (conf, ENC))
    p.chmod(p.stat().st_mode | stat.S_IEXEC); return str(p)


def run(conf):
    r = subprocess.run([sys.executable, "-I", str(CHK), fake(conf)], capture_output=True, text=True)
    import json; return r.returncode, json.loads(r.stdout)


@unittest.skipIf(os.name == "nt", "fake executable is a POSIX shell script")
class FfmpegLicenceCheck(unittest.TestCase):
    def test_lgpl_build_accepted_with_patent_review_flag(self):
        rc, r = run("--enable-shared --disable-gpl --enable-libvpx --enable-libopus")
        self.assertEqual((rc, r["licence"], r["compatible"]), (0, "LGPL-2.1-or-later", True))
        self.assertEqual(r["patent_review_encoders"], {"aac": "AAC"})

    def test_gpl_and_x264_refused(self):
        rc, r = run("--enable-gpl --enable-libx264")
        self.assertEqual(rc, 1); self.assertIn("build licence is GPL", r["problems"]); self.assertIn("GPL-only library: libx264", r["problems"])

    def test_nonfree_refused_and_version3_is_lgpl3(self):
        self.assertEqual(run("--enable-nonfree --enable-libfdk-aac")[0], 1)
        rc, r = run("--enable-version3 --enable-libvpx")
        self.assertEqual((rc, r["licence"]), (0, "LGPL-3.0-or-later"))


if __name__ == "__main__":
    unittest.main()
