from decimal import Decimal
import re, unicodedata, json
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from server.compute import concrete_volume
ROOT=Path(__file__).resolve().parent.parent
# Deliberately narrow grammar: no free-form engineering interpretation.
NUM=r"[0-9]{1,7}(?:[.,][0-9]{1,4})?"
def parse_volume(text):
    t=unicodedata.normalize('NFKC',text).casefold().strip()
    t=''.join(c for c in unicodedata.normalize('NFD',t) if not unicodedata.combining(c))
    pattern=rf"(?:laje|dalle)\s*[:;]?\s*(?P<a>{NUM})\s*m2\s*[,;]\s*(?P<h>{NUM})\s*cm\s*[,;]\s*(?P<e>{NUM})\s*%\s*(?:extra|margem|marge|supplement)\s*[.!]?"
    m=re.fullmatch(pattern,t)
    if not m: return None
    a,h,e=[Decimal(m[k].replace(',','.')) for k in ('a','h','e')]
    if not (0<a<=1000000 and 0<h<=1000 and 0<=e<=100): return None
    return a,h,e
class VolumeRequest(BaseModel):
    question:str=Field(min_length=1,max_length=500)
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/v8/status')
    def status(request:Request):
        authenticate(request)
        data=json.loads((ROOT/'learning/evaluations/v8/review_summary.json').read_text(encoding='utf-8'))
        return {'version':'0.8.0-lab','scope':'local review and restricted parameter pilot','knowledge':data,'training_active':False,'rag_active':False,'tool_execution':False}
    @router.post('/v1/v8/volume-from-text')
    def volume(request:Request,body:VolumeRequest):
        authenticate(request)
        parsed=parse_volume(body.question)
        if parsed is None: raise HTTPException(status_code=422,detail='Provide exactly: laje 240 m2; 18 cm; 7% extra (or dalle 240 m2; 18 cm; 7% marge). All values required.')
        a,h,e=parsed
        return {'parameters':{'area_m2':str(a),'thickness_cm':str(h),'extra_percent':str(e)},'result':concrete_volume(a,h,e),'engineering_verified':False,'scope':'quantity only; no structural design'}
    return router
