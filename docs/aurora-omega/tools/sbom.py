"""SBOM for Aurora (CycloneDX 1.5 JSON). Standard library only.

Run it WITH the interpreter of the environment to inventory (a clean venv built from requirements*.txt), so the
installed distributions are exactly the shipped ones:

  <venv>/bin/python docs/aurora-omega/tools/sbom.py --name aurora-core --manifest docs/aurora-omega/catalog/production_manifest.json \
      --out docs/aurora-omega/sbom/aurora-core.cdx.json --texts docs/aurora-omega/licenses/texts/python

Python components: name, version, declared licence (License-Expression > License > classifiers) and every licence file the
distribution ships (copied to --texts with its sha256). Non-Python components (NuGet, runtimes, models) come from the manifest.
The SBOM records what is DECLARED by each component. It is not a legal assessment: that lives in the catalogue.
"""
import argparse, hashlib, json, re, sys, time
from importlib import metadata
from pathlib import Path

SKIP = {"pip", "setuptools", "wheel"}   # tooling of the venv, not shipped by Aurora


def declared(md):
    expr = md.get("License-Expression")
    if expr: return expr.strip(), "License-Expression"
    lic = (md.get("License") or "").strip()
    if lic and len(lic) < 120 and "\n" not in lic: return lic, "License"
    cls = [c.split("::")[-1].strip() for c in (md.get_all("Classifier") or []) if c.startswith("License ::")]
    if cls: return "; ".join(cls), "Classifier"
    if lic: return "SEE LICENSE FILE (long License field)", "License(long)"
    return "UNDECLARED", "none"


def licence_files(dist):
    names = set(dist.metadata.get_all("License-File") or [])
    out = []
    for f in dist.files or []:
        p = str(f)
        base = p.rsplit("/", 1)[-1]
        in_licenses_dir = ".dist-info/licenses/" in p
        if in_licenses_dir or base in names or re.match(r"(?i)^(licen[cs]es?|copying|notice|authors)(\.|$|-|_)", base):
            if ".dist-info/" in p or base in names:
                out.append(f)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--manifest"); ap.add_argument("--texts")
    ap.add_argument("--site", help="read distributions from this directory instead of the running interpreter (e.g. a "
                    "'pip install --target DIR --platform win_amd64 --python-version 3.12 --only-binary=:all:' tree: "
                    "wheels are unpacked, never executed)")
    ap.add_argument("--target", default="", help="label for the target platform/python, recorded in the SBOM metadata")
    a = ap.parse_args()
    comps = []
    texts = Path(a.texts) if a.texts else None
    for d in sorted(metadata.distributions(**({"path": [a.site]} if a.site else {})), key=lambda d: d.metadata["Name"].lower()):
        name = d.metadata["Name"]
        if name.lower() in SKIP: continue
        lic, src = declared(d.metadata)
        files = []
        for f in licence_files(d):
            try: data = Path(f.locate()).read_bytes()
            except OSError: continue
            h = hashlib.sha256(data).hexdigest()
            entry = {"file": str(f), "sha256": h}
            if texts:
                dst = texts / ("%s-%s__%s" % (name.lower(), d.version, str(f).replace("/", "__")))
                dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(data); entry["stored_as"] = dst.name
            files.append(entry)
        comps.append({"type": "library", "name": name, "version": d.version, "purl": "pkg:pypi/%s@%s" % (name.lower(), d.version),
                      "licenses": [{"expression": lic}] if "UNDECLARED" not in lic else [],
                      "properties": [{"name": "aurora:license_source", "value": src},
                                     {"name": "aurora:license_files", "value": json.dumps(files)}]})
    if a.manifest:
        for c in json.loads(Path(a.manifest).read_text(encoding="utf-8"))["components"]:
            comps.append({"type": c["type"], "name": c["name"], "version": c["version"], **({"purl": c["purl"]} if c.get("purl") else {}),
                          "licenses": [{"expression": c["declared_license"]}] if c.get("declared_license") else [],
                          "properties": [{"name": "aurora:catalog_id", "value": c["catalog_id"]},
                                         {"name": "aurora:license_source", "value": c.get("license_source", "")}]})
    bom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
           "metadata": {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "component": {"type": "application", "name": a.name},
                        "properties": [{"name": "aurora:python", "value": sys.version.split()[0]},
                                       {"name": "aurora:target", "value": a.target or "running interpreter (%s)" % sys.platform},
                                       {"name": "aurora:source", "value": "site " + a.site if a.site else "installed environment"}]},
           "components": comps}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(bom, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("%d components -> %s" % (len(comps), a.out))


if __name__ == "__main__":
    main()
