from pathlib import Path
from decimal import Decimal
import json, hashlib
import httpx
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from server.compute import concrete_volume
ROOT=Path(__file__).resolve().parent.parent
EXPECTED={"granite3.3:2b":"Apache-2.0","granite3.3:8b":"Apache-2.0","mistral:7b":"Apache-2.0","qwen3:4b":"Apache-2.0","qwen3:4b-instruct-2507-q4_K_M":"Apache-2.0","qwen2.5:7b":"Apache-2.0","qwen2.5-coder:7b":"Apache-2.0","bge-m3:latest":"MIT"}
class Volume(BaseModel):
    area_m2: Decimal = Field(gt=0,le=1000000000,max_digits=18,decimal_places=6)
    thickness_cm: Decimal = Field(gt=0,le=100000,max_digits=12,decimal_places=6)
    extra_percent: Decimal = Field(default=Decimal(0),ge=0,le=1000,max_digits=10,decimal_places=6)

def read_report(path):
    try: return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError,ValueError): raise HTTPException(503,"Registry unavailable")

def routes(authenticate):
    api=APIRouter()
    @api.post("/v1/compute/concrete-volume")
    async def volume(body:Volume,request:Request):
        authenticate(request)
        return concrete_volume(body.area_m2,body.thickness_cm,body.extra_percent)
    @api.get("/v1/lab/benchmark")
    async def benchmark(request:Request):
        authenticate(request)
        return {"scope":"preliminary five tests per model","results":read_report(ROOT/"learning/evaluations/model_benchmark.json")}
    @api.get("/v1/lab/knowledge")
    async def knowledge(request:Request):
        authenticate(request)
        reg=read_report(ROOT/"knowledge/registry/packages.json")
        db=read_report(ROOT/"knowledge/registry/construpilot_database_20261201.json")
        return {"technical_packages":reg.get("total_packages"),"technical_files":reg.get("total_files"),"database_records":db.get("records"),"database_collections":db.get("collection_count"),"database_activation":db.get("activation"),"database_rag_approved":db.get("rag_approved"),"database_training_approved":db.get("training_approved"),"technical_rag_approved":reg.get("approved_for_rag"),"technical_training_approved":reg.get("approved_for_training")}
    @api.get("/v1/lab/models")
    async def models(request:Request):
        authenticate(request)
        try:
            async with httpx.AsyncClient(timeout=15,trust_env=False,follow_redirects=False) as c:
                r=await c.get("http://127.0.0.1:11434/api/tags"); r.raise_for_status()
                items=[]
                for m in r.json()["models"]:
                    name=m["name"]; expected=EXPECTED.get(name)
                    item={"name":name,"digest":m.get("digest"),"expected_license":expected,"approval":"pending_manual_review","license_guard_enforced":False}
                    if expected:
                        try:
                            s=await c.post("http://127.0.0.1:11434/api/show",json={"model":name}); s.raise_for_status()
                            license_text=s.json().get("license","")
                            item["license_text_sha256"]=hashlib.sha256(license_text.encode()).hexdigest() if license_text else None
                            item["license_text"]=license_text
                        except (httpx.HTTPError,ValueError,TypeError,AttributeError): item["license_read_error"]=True
                    items.append(item)
                return {"models":items,"policy":"Apache-2.0/MIT/BSD permissive only; manual approval pending; not gateway enforcement"}
        except (httpx.HTTPError,ValueError,KeyError,TypeError): raise HTTPException(503,"Ollama inventory unavailable")
    return api
