"""List the newest model repositories of selected Hugging Face organisations, with the licence each repo DECLARES.
Standard library only; metadata only (no weights).

  python3 docs/aurora-omega/tools/hf_discovery.py > docs/aurora-omega/evidence/hf_discovery_<date>.json

Used to anchor 'current version' claims on the official hub instead of memory. Output keeps, per repo: id, lastModified,
createdAt, downloads, likes, pipeline_tag, gated, licence tag(s).
"""
import json, sys, time, urllib.parse, urllib.request

AUTHORS = ["Qwen", "deepseek-ai", "nvidia", "moonshotai", "openai", "zai-org", "mistralai", "MiniMaxAI", "ibm-granite", "google",
           "microsoft", "allenai", "CohereLabs", "LiquidAI", "OpenGVLab", "openbmb", "facebook", "IDEA-Research", "PaddlePaddle",
           "rednote-hilab", "tencent", "lightonai", "opendatalab", "docling-project", "depth-anything", "Ruicheng", "naver",
           "BAAI", "vidore", "black-forest-labs", "Tongyi-MAI", "Wan-AI", "meta-llama", "jinaai", "nomic-ai", "Alibaba-NLP",
           "datalab-to", "stepfun-ai", "baidu", "lerobot", "apple", "Snowflake", "mixedbread-ai", "ByteDance-Seed", "ByteDance"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "python-urllib-metadata-client"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())


def main():
    out = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": "https://huggingface.co/api/models", "authors": {}}
    for a in AUTHORS:
        rows = {}
        for sort in ("lastModified", "downloads"):
            q = urllib.parse.urlencode({"author": a, "sort": sort, "direction": -1, "limit": 40, "full": "false", "config": "false"})
            try: data = get("https://huggingface.co/api/models?" + q + "&expand[]=lastModified&expand[]=createdAt&expand[]=downloads&expand[]=likes&expand[]=pipeline_tag&expand[]=gated&expand[]=tags")
            except Exception as e:
                print("ERR", a, e, file=sys.stderr); continue
            for m in data:
                rows[m["id"]] = {"lastModified": m.get("lastModified"), "createdAt": m.get("createdAt"), "downloads": m.get("downloads"),
                                 "likes": m.get("likes"), "pipeline_tag": m.get("pipeline_tag"), "gated": m.get("gated"),
                                 "license": [t.split(":", 1)[1] for t in m.get("tags", []) if t.startswith("license:")]}
        out["authors"][a] = dict(sorted(rows.items(), key=lambda kv: kv[1].get("createdAt") or "", reverse=True))
        print(a, len(rows), file=sys.stderr)
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
