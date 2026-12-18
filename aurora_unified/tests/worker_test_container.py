"""LABEL: REAL engines (rc575 tree, pypdfium2, tesseract) in the Linux container; inputs are synthetic fixtures."""
import base64, json, httpx, sys
W = "http://127.0.0.1:8002/run"; H = {"X-Worker-Token": "wtok"}
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:150])
def run(op, **p):
    r = httpx.post(W, json={"op": op, "params": p}, headers=H, timeout=60); return r.status_code, r.json()
b = lambda f: base64.b64encode(open("fx/" + f, "rb").read()).decode()
c, r = run("pdf.read", data=b("native.pdf")); t("pdf native text", c == 200 and "18 cm" in r["result"]["pages"][0]["native_text"] and r["result"]["pages"][0]["status"] == "native_text", r["result"]["pages"][0]["status"] if c == 200 else r)
c, r = run("pdf.read", data=b("scan.pdf")); pg = r["result"]["pages"][0] if c == 200 else {}
t("pdf scanned -> OCR fallback", pg.get("status") == "ocr_text" and "46.224" in pg.get("ocr_text", ""), pg.get("ocr_text"))
c, r = run("pdf.search", data=b("native.pdf"), query="steel grade"); ev = r["result"]["evidence"] if c == 200 else []
t("pdf.search evidence with page + verified citation", ev and ev[0]["page"] == 2 and ev[0]["method"] == "native", ev)
c, r = run("ocr.read", data=b("ocr.png")); t("ocr image", c == 200 and "46.224" in r["result"]["text"], r["result"].get("text") if c == 200 else r)
c, r = run("table.analyze", data=base64.b64encode(open("fx/t.csv", "rb").read()).decode(), operation="sum", column="volume", filter_column="element", equals="slab"); t("table exact sum 53.2", c == 200 and r["result"]["value"] == "266/5", r["result"].get("value"))
c, r = run("science.eval", operation="derivative", nodes=[0, 1, 2], values=[0, 1, 4], point=1, order=1); t("science exact derivative x^2 at 1 = 2", r["result"]["value"] == "2", r["result"])
c, r = run("science.eval", operation="integral", nodes=["0", "1", "2"], values=["0", "1", "4"], bounds=[0, 2]); t("science exact integral x^2 0..2 = 8/3", r["result"]["value"] == "8/3", r["result"])
c, r = run("science.eval", operation="derivative", nodes=[0.5, 1], values=[1, 2], point=1, order=1); t("floats rejected (exactness)", c == 422)
c, r = run("research.search", documents={"a.txt": "O betão C30/37 tem resistência 30 MPa.\nAço B500B."}, query="betão resistência"); t("research evidence", c == 200 and r["result"]["status"] == "evidence")
c, r = run("memory", owner="aaaaaaaaaaaa", action="put", name="nota1", text="Obra da Rua X usa betão C25/30"); c2, r2 = run("memory", owner="bbbbbbbbbbbb", action="search", query="betão")
c3, r3 = run("memory", owner="aaaaaaaaaaaa", action="search", query="betão")
t("memory isolation per owner", r2["result"]["status"] == "abstained" and r3["result"]["status"] == "evidence")
c, r = run("memory", owner="../../etc", action="list"); t("memory owner traversal rejected", c == 422)
c, r = run("memory", owner="aaaaaaaaaaaa", action="put", name="../x", text="a"); t("memory name traversal rejected", c == 422)
c, r = run("pdf.read", data=base64.b64encode(b"not a pdf").decode()); t("invalid PDF rejected", c == 422)
c, r = run("plans.inspect", kind="ifc", data=b("t.csv")); t("plans: engine not built here -> 500 explicit (no simulation)", c in (500, 422), r.get("detail"))
t("no token -> 401", httpx.post(W, json={"op": "status"}).status_code == 401)
print(sum(res), "/", len(res))
