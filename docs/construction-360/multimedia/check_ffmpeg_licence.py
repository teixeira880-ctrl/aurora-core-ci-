"""Refuses an FFmpeg binary whose build is not LGPL-compatible for commercial redistribution (Phase IV, §11).
Reads `ffmpeg -version` (configuration line) and `ffmpeg -encoders`, and reports:
  * build licence: GPL if --enable-gpl, NON-REDISTRIBUTABLE if --enable-nonfree, LGPL-3 if --enable-version3 without gpl, else LGPL-2.1+;
  * GPL-only or non-free external libraries compiled in (x264, x265, xvid, fdk-aac, ...);
  * encoders with known patent-pool exposure (H.264, HEVC, AAC, MP3), flagged for legal review, not refused here.
Exit 0 = compatible (LGPL, no GPL/nonfree libs); 1 = refused; 2 = cannot run ffmpeg.
Usage: python check_ffmpeg_licence.py [/path/to/ffmpeg]   (stdlib only; no network)"""
import json, re, shutil, subprocess, sys

GPL_LIBS = {"libx264", "libx265", "libxvid", "libvidstab", "libxavs", "libxavs2", "librubberband", "libdavs2", "frei0r", "libcdio", "avisynth"}
NONFREE_LIBS = {"libfdk-aac", "libnpp", "cuda-nvcc", "decklink"}
PATENT_ENCODERS = {"libx264": "H.264 (pools: Via LA/Access Advance)", "libopenh264": "H.264 (Cisco binary licence covers patents only for Cisco-built binaries)",
                   "h264_vaapi": "H.264", "h264_nvenc": "H.264", "libx265": "HEVC", "hevc_nvenc": "HEVC", "aac": "AAC", "libmp3lame": "MP3 (patents expired, verify)"}


def inspect(exe):
    v = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True, text=True, timeout=30).stdout
    enc = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30).stdout
    conf = re.search(r"^configuration:(.*)$", v, re.M)
    flags = conf.group(1).split() if conf else []
    enabled = {f[len("--enable-"):] for f in flags if f.startswith("--enable-")}
    encoders = {ln.split()[1] for ln in enc.splitlines() if re.match(r"^ [VAS][.F][.S][.X][.B][.D] ", ln)}
    lic = "NON-REDISTRIBUTABLE (nonfree)" if "nonfree" in enabled else "GPL" if "gpl" in enabled else ("LGPL-3.0-or-later" if "version3" in enabled else "LGPL-2.1-or-later")
    gpl_libs = sorted(GPL_LIBS & enabled); nonfree = sorted(NONFREE_LIBS & enabled)
    problems = ([] if lic.startswith("LGPL") else ["build licence is %s" % lic]) + ["GPL-only library: %s" % x for x in gpl_libs] + ["non-free library: %s" % x for x in nonfree]
    return {"version": v.splitlines()[0] if v else None, "licence": lic, "gpl_only_libraries": gpl_libs, "nonfree_libraries": nonfree,
            "patent_review_encoders": {e: PATENT_ENCODERS[e] for e in sorted(encoders & set(PATENT_ENCODERS))},
            "compatible": not problems, "problems": problems}


if __name__ == "__main__":
    exe = sys.argv[1] if len(sys.argv) > 1 else shutil.which("ffmpeg")
    if not exe: print(json.dumps({"error": "ffmpeg not found"})); sys.exit(2)
    try: r = inspect(exe)
    except (OSError, subprocess.SubprocessError) as e: print(json.dumps({"error": repr(e)})); sys.exit(2)
    print(json.dumps(r, indent=1)); sys.exit(0 if r["compatible"] else 1)
