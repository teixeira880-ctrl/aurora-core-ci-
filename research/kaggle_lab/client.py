"""Local official-CLI bridge. Tokens stay in the user's Kaggle credential store."""
import argparse
import json
import re
import subprocess
from pathlib import Path

from lab import HERE, build_notebook, import_adapter, quota_check, require_provider_authorization, write_json


def kernel_ref(owner):
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,50}",owner): raise ValueError("Invalid Kaggle username")
    return f"{owner}/aurora-construction-lab"


def command(*args):
    # No shell interpolation and no credential arguments. CLI reads its own secure local store.
    return subprocess.run(["kaggle",*map(str,args)], check=True, timeout=600,
                          capture_output=True, text=True).stdout


def prepare(owner, quota_path, destination):
    quota=json.loads(Path(quota_path).read_text(encoding="utf-8"))
    config=json.loads((HERE/"config.json").read_text())
    quota_check(quota,config["session_minutes"]/60)
    destination=Path(destination)
    if destination.exists(): raise ValueError("Use a new empty upload directory")
    destination.mkdir(parents=True)
    build_notebook(destination,quota)
    metadata={"id":kernel_ref(owner), "title":"AURORA-CONSTRUCTION-LAB",
              "code_file":"aurora-construction-lab.ipynb", "language":"python", "kernel_type":"notebook",
              "is_private":True, "enable_gpu":True, "enable_internet":True,
              "dataset_sources":[], "competition_sources":[], "kernel_sources":[]}
    write_json(destination/"kernel-metadata.json",metadata)
    return {"upload_directory":str(destination), "id":metadata["id"], "is_private":True}


def validate_upload(directory,owner):
    directory=Path(directory)
    expected={"aurora-construction-lab.ipynb","kernel-metadata.json"}
    if {p.name for p in directory.iterdir()} != expected: raise ValueError("Upload allowlist violation")
    if any(p.is_symlink() for p in directory.iterdir()): raise ValueError("Symlink upload refused")
    meta=json.loads((directory/"kernel-metadata.json").read_text())
    if meta.get("id") != kernel_ref(owner) or meta.get("is_private") is not True:
        raise ValueError("Private destination required")
    if any(meta.get(k) for k in ("dataset_sources","competition_sources","kernel_sources")):
        raise ValueError("Unreviewed source attachment")
    return meta


def main():
    p=argparse.ArgumentParser(); p.add_argument("action",choices=["prepare","push","status","fetch"])
    p.add_argument("--owner",required=True); p.add_argument("--quota",type=Path)
    p.add_argument("--directory",type=Path,required=True); p.add_argument("--stage",type=Path)
    args=p.parse_args(); ref=kernel_ref(args.owner)
    if args.action=="prepare":
        if args.quota is None: p.error("--quota required")
        result=prepare(args.owner,args.quota,args.directory)
    elif args.action=="push":
        require_provider_authorization()
        if args.quota is None: p.error("--quota required")
        config=json.loads((HERE/"config.json").read_text())
        quota_check(json.loads(args.quota.read_text()),config["session_minutes"]/60)
        validate_upload(args.directory,args.owner)
        # Rebuild from audited allowlist and fresh quota, rather than submitting edited payloads.
        build_notebook(args.directory,json.loads(args.quota.read_text()))
        result={"submitted":command("kernels","push","-p",args.directory),
                "status":command("kernels","status",ref), "completed":False}
    elif args.action=="status": result={"status":command("kernels","status",ref)}
    else:
        if args.directory.exists(): raise ValueError("Download destination must be new")
        args.directory.mkdir(parents=True)
        command("kernels","output",ref,"-p",args.directory)
        exports=list(args.directory.rglob("export-manifest.json"))
        if len(exports)!=1: raise ValueError("Expected one completed export; inspect run status")
        if args.stage is None: p.error("--stage required for safe import")
        result=import_adapter(exports[0].parent,args.stage)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__": main()
