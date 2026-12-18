import json, os, secrets, socket, subprocess, sys, tempfile, time, base64, httpx
from pathlib import Path
ROOT=Path("/home/user/aurora-core"); SP=Path(sys.argv[1])
def free():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
with tempfile.TemporaryDirectory() as w:
    w=Path(w); (w/"data").mkdir(); pc,pg,pw=free(),free(),free(); key,wt=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    env={k:v for k,v in os.environ.items() if not k.startswith(("AUA_","AURORA_","PYTHON"))}
    env.update(AUA_DATA=str(w/"data"),AUA_LOGS=str(w/"logs"),AURORA_API_KEY=key,AUA_CORE_KEY=key,AUA_WORKER_TOKEN=wt,AUA_CORE_URL=f"http://127.0.0.1:{pc}",AUA_WORKER_URL=f"http://127.0.0.1:{pw}",AUA_GATEWAY_PORT=str(pg),AUA_WORKER_PORT=str(pw),AUA_ENGINES_DIR=str(SP/"eng"))
    k=subprocess.check_output([sys.executable,"-B","-c","import sys;sys.path.insert(0,'aurora_unified');import keystore;print(keystore.create('p',scopes=['orchestrate','plans'])[0])"],env=env,cwd=ROOT,text=True).strip()
    ps=[subprocess.Popen([sys.executable,"-B",*c],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for c in (["-m","uvicorn","server.main:app","--port",str(pc)],["aurora_unified/run_gateway.py"],["aurora_unified/worker.py"])]
    G=f"http://127.0.0.1:{pg}"; H={"Authorization":"Bearer "+k}; out={}
    try:
        for _ in range(100):
            try:
                if httpx.get(G+"/health",headers=H).status_code==200: break
            except httpx.HTTPError: pass
            time.sleep(.2)
        for name,f in (("aurora_test.ifc",ROOT/"engines/ifc/aurora_test.ifc"),("synthetic.dwg",SP/"eng/synthetic.dwg")):
            r=httpx.post(G+"/v1/aurora/run",headers=H,json={"input":"inventário","files":[{"filename":name,"data_base64":base64.b64encode(f.read_bytes()).decode()}]},timeout=120)
            j=r.json(); out[name]={"status":r.status_code,"run_status":j.get("status"),"plan":j.get("plan"),"measurement_authorized":(j.get("result") or {}).get("measurement_authorized"),"inventory_state":((j.get("result") or {}).get("inventory") or {}).get("state"),"limitations":j.get("limitations"),"error":None if r.status_code==200 else r.text[:200]}
        st=httpx.post(f"http://127.0.0.1:{pw}/run",headers={"X-Worker-Token":wt},json={"op":"status"}).json()
        out["worker_status_engines"]={k2:v for k2,v in st["result"]["engines"].items() if k2.endswith(".exe")}
    finally:
        for p in ps: p.terminate()
print(json.dumps(out,indent=1,ensure_ascii=False))
