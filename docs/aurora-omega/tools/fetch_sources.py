"""Fetch licence evidence from OFFICIAL sources and record provenance. Standard library only. Reads no model weights.

  python3 docs/aurora-omega/tools/fetch_sources.py [--only id1,id2]

Input : docs/aurora-omega/catalog/sources.json  -> [{"id", "role": code|weights|dataset|data, "type": hf|raw|nuget|pypi, "ref"}]
Output: docs/aurora-omega/licenses/texts/<id>__<role>.txt   exact bytes served by the source
        docs/aurora-omega/licenses/provenance.json            url, retrieved_utc, sha256, http status, pinned revision,
                                                              licence DECLARED by the source (HF card / registry metadata)
Types:
  hf    ref = "org/repo"      model card metadata from the Hugging Face API, pinned to the repo commit (sha); licence file
                              LICENSE / LICENSE.md / LICENSE.txt / LICENSE-MODEL read at that commit when present
  raw   ref = full URL        a licence file on raw.githubusercontent.com (prefer URLs pinned to a commit or tag)
  nuget ref = "id/version"    .nuspec licence expression and repository commit
  pypi  ref = "name"          latest release and declared licence from the PyPI JSON API (metadata only, nothing installed)
Every value is what the SOURCE declares. Whether a licence permits Aurora's commercial use is decided in the catalogue.
"""
import argparse, hashlib, json, re, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "catalog" / "sources.json"
TEXTS = ROOT / "licenses" / "texts"
PROV = ROOT / "licenses" / "provenance.json"
UA = {"User-Agent": "python-urllib-metadata-client"}
HF_FILES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE-MODEL", "LICENSE_MODEL", "LICENCE")


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, b""
    except (urllib.error.URLError, TimeoutError, OSError) as e: return 0, str(e).encode()


def now(): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def store(item, data):
    TEXTS.mkdir(parents=True, exist_ok=True)
    name = "%s__%s.txt" % (item["id"], item["role"])
    (TEXTS / name).write_bytes(data)
    return name, hashlib.sha256(data).hexdigest()


def do_hf(item):
    repo = item["ref"]
    st, body = get("https://huggingface.co/api/models/%s" % repo)
    rec = {"type": "hf", "ref": repo, "api_status": st}
    if st != 200: return rec
    m = json.loads(body)
    card = m.get("cardData") or {}
    rec.update(revision=m.get("sha"), last_modified=m.get("lastModified"), gated=m.get("gated"),
               declared=card.get("license") or next((t.split(":", 1)[1] for t in m.get("tags", []) if t.startswith("license:")), None),
               license_name=card.get("license_name"), license_link=card.get("license_link"),
               base_model=card.get("base_model"), datasets=card.get("datasets"),
               card_url="https://huggingface.co/%s/blob/%s/README.md" % (repo, m.get("sha")))
    files = {s.get("rfilename") for s in m.get("siblings") or []}
    for f in HF_FILES:
        if f in files:
            url = "https://huggingface.co/%s/raw/%s/%s" % (repo, m.get("sha"), f)
            s2, data = get(url)
            rec.update(license_file=f, url=url, http_status=s2)
            if s2 == 200 and data: rec["stored_as"], rec["sha256"] = store(item, data)
            break
    else:
        rec["license_file"] = None   # licence only declared in the card metadata (or behind a gate)
    return rec


def do_raw(item):
    st, data = get(item["ref"])
    rec = {"type": "raw", "url": item["ref"], "http_status": st}
    if st == 200 and data: rec["stored_as"], rec["sha256"] = store(item, data)
    return rec


def do_nuget(item):
    pid, ver = item["ref"].lower().split("/")
    url = "https://api.nuget.org/v3-flatcontainer/%s/%s/%s.nuspec" % (pid, ver, pid)
    st, data = get(url)
    rec = {"type": "nuget", "url": url, "http_status": st}
    if st == 200:
        x = data.decode("utf-8", "replace")
        m = re.search(r'<license type="expression">([^<]+)</license>', x); rec["declared"] = m.group(1) if m else None
        m = re.search(r'<repository [^>]*url="([^"]+)"[^>]*commit="([0-9a-f]+)"', x)
        if m: rec["repository"], rec["revision"] = m.group(1), m.group(2)
        rec["nuspec_sha256"] = hashlib.sha256(data).hexdigest()
    return rec


def do_pypi(item):
    url = "https://pypi.org/pypi/%s/json" % item["ref"]
    st, data = get(url)
    rec = {"type": "pypi", "url": url, "http_status": st}
    if st == 200:
        info = json.loads(data)["info"]
        lic = info.get("license_expression") or info.get("license") or ""
        cls = [c.split("::")[-1].strip() for c in info.get("classifiers") or [] if c.startswith("License ::")]
        rec.update(latest_version=info.get("version"), declared=(lic if lic and len(lic) < 120 else None), classifiers=cls,
                   project_urls=info.get("project_urls"), requires_python=info.get("requires_python"))
    return rec


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only"); a = ap.parse_args()
    items = json.loads(SRC.read_text(encoding="utf-8"))
    only = set(a.only.split(",")) if a.only else None
    prov = json.loads(PROV.read_text(encoding="utf-8")) if PROV.exists() else {}
    for it in items:
        if only and it["id"] not in only: continue
        rec = {"hf": do_hf, "raw": do_raw, "nuget": do_nuget, "pypi": do_pypi}[it["type"]](it)
        rec["retrieved_utc"] = now()
        prov["%s__%s" % (it["id"], it["role"])] = rec
        ok = rec.get("sha256") or rec.get("declared") or rec.get("latest_version")
        print("%-44s %-7s %s" % (it["id"] + "/" + it["role"], "ok" if ok else "MISSING", rec.get("declared") or rec.get("sha256", "")[:12] or rec.get("http_status", rec.get("api_status"))))
    PROV.parent.mkdir(parents=True, exist_ok=True)
    PROV.write_text(json.dumps(dict(sorted(prov.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
