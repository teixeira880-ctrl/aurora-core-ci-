"""Reads the FULL licence file of each candidate at its pinned revision (HF API; metadata only, no weights) and records
sha256, length and whether the standard text's closing marker is present. Apache-2.0: 'END OF TERMS AND CONDITIONS';
MIT: the warranty disclaimer 'THE SOFTWARE IS PROVIDED "AS IS"'. Same-licence files are also compared by hash, raw and after normalising line endings and trailing spaces.
Run: python licence_files.py ../candidates_p3.raw.json  (writes licence_check field in place)"""
import hashlib, json, sys, urllib.request
UA = {"User-Agent": "python-urllib-metadata-client"}
MARK = {"apache-2.0": "END OF TERMS AND CONDITIONS", "mit": 'THE SOFTWARE IS PROVIDED "AS IS"'}
p = sys.argv[1]; d = json.load(open(p))
for m, v in d.items():
    if not v.get("license_file"):
        v["licence_check"] = {"file": None, "status": "no LICENSE file at the pinned revision: tag only"}; continue
    f = v["license_file"][0]
    raw = urllib.request.urlopen(urllib.request.Request("https://huggingface.co/%s/resolve/%s/%s" % (m, v["sha"], f), headers=UA), timeout=30).read()
    t = raw.decode("utf-8", "replace")
    mk = MARK.get(v["license_tag"])
    norm = "\n".join(x.rstrip() for x in raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")).strip().encode()
    v["licence_check"] = {"file": f, "sha256": hashlib.sha256(raw).hexdigest(), "sha256_normalised_eol": hashlib.sha256(norm).hexdigest(), "bytes": len(raw),
                          "standard_marker_present": bool(mk) and mk.upper() in t.upper(), "marker": mk}
    print(m, v["licence_check"]["sha256"][:12], v["licence_check"]["bytes"], v["licence_check"]["standard_marker_present"])
json.dump(d, open(p, "w"), indent=1)
