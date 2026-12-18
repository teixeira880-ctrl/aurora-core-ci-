"""Testes do chat com imagens (v2). Sai com 1 se algum pedido der erro HTTP. A qualidade é medida e relatada."""
import json, base64, time, sys, os, re, urllib.request
import pymupdf
sys.path.insert(0, "/opt/aurora/core/aurora_unified")
for l in open("/etc/aurora/aurora.env"):
    if "=" in l and not l.startswith("#"): k, v = l.strip().split("=", 1); os.environ.setdefault(k, v.strip('"'))
import keystore, config
REF18 = [15.1, 10.2, 4.47, 29.98, 12.23, 5.4, 31.49, 3.18, 1.22, 3.35, 47.61, 65.83]
d = pymupdf.open("/scratch/banco_plantas/originais/Conflans_PC.pdf")
def png(p, dpi=150): return base64.b64encode(d[p - 1].get_pixmap(dpi=dpi).tobytes("png")).decode()
def iurl(p, dpi=150): return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + png(p, dpi)}}
sub = pymupdf.open(); sub.insert_pdf(d, from_page=16, to_page=18); pdf64 = base64.b64encode(sub.tobytes()).decode()
esc = [s for s in config.SCOPES if s in ("chat", "vision", "plans", "inference", "models")] or list(config.SCOPES)
k, kid = keystore.create(label="teste-visao2-temp", scopes=esc, rate_chat=30)
ok = True
def chat(corpo, rota="/v1/chat/completions"):
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790" + rota, json.dumps(corpo).encode(),
                    {"Content-Type": "application/json", "Authorization": "Bearer " + k, "anthropic-version": "2023-06-01"}), timeout=600))
    return r, time.time() - t
def nums(t): return [float(x.replace(",", ".")) for x in re.findall(r"(?<![\d.,])\d{1,3}[.,]\d{2}(?![\d])", t or "")]
try:
    print("-- T1 imagem, PT: transcrever áreas")
    r, s = chat({"model": "aurora-pro", "messages": [{"role": "user", "content": [{"type": "text", "text": "Lista todas as divisões desta planta com a área escrita (m²), tal como está escrito."}, iurl(18)]}], "max_tokens": 1500})
    t = r["choices"][0]["message"]["content"]; n = nums(t)
    print("   %.0fs certos %d/%d, números fora da planta %s" % (s, len(set(n) & set(REF18)), len(REF18), sorted(set(x for x in n if x not in REF18))[:10])); print("   >", t[:300].replace("\n", " | "))
    print("-- T2 imagem + ferramentas (mesmo turno)")
    tools = [{"type": "function", "function": {"name": "calcular_pavimento", "description": "Motor do ConstruPilot: calcula a quantidade de pavimento de uma divisão a partir da área.",
              "parameters": {"type": "object", "properties": {"divisao": {"type": "string"}, "area_m2": {"type": "number"}}, "required": ["divisao", "area_m2"]}}}]
    r, s = chat({"model": "aurora-pro", "tools": tools, "messages": [{"role": "user", "content": [{"type": "text", "text": "Quero o pavimento da maior divisão desta planta. Usa a ferramenta."}, iurl(18)]}]})
    m = r["choices"][0]["message"]; print("   %.0fs fim=%s chamadas=%s" % (s, r["choices"][0]["finish_reason"], [(c["function"]["name"], c["function"]["arguments"]) for c in m.get("tool_calls") or []]))
    print("-- T3 json_schema estrito")
    sch = {"type": "object", "additionalProperties": False, "required": ["divisoes"], "properties": {"divisoes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["nome", "area_m2"], "properties": {"nome": {"type": "string"}, "area_m2": {"type": "number"}}}}}}
    r, s = chat({"model": "aurora-pro", "response_format": {"type": "json_schema", "json_schema": {"name": "areas", "strict": True, "schema": sch}},
                 "messages": [{"role": "user", "content": [{"type": "text", "text": "Extrai as divisões e áreas desta planta."}, iurl(17)]}]})
    try:
        j = json.loads(r["choices"][0]["message"]["content"]); from jsonschema import validate; validate(j, sch); print("   %.0fs JSON VÁLIDO, %d divisões: %s" % (s, len(j["divisoes"]), [(x["nome"], x["area_m2"]) for x in j["divisoes"]][:6]))
    except Exception as e: print("   %.0fs JSON INVÁLIDO %s" % (s, str(e)[:100]))
    print("-- T4 língua (FR)")
    r, s = chat({"model": "aurora-pro", "messages": [{"role": "user", "content": [{"type": "text", "text": "Quelle est la surface du séjour sur ce plan ?"}, iurl(18)]}], "max_tokens": 400})
    t = r["choices"][0]["message"]["content"]; print("   %.0fs >" % s, t[:200].replace("\n", " "))
    print("-- T5 três imagens no mesmo pedido")
    r, s = chat({"model": "aurora-pro", "messages": [{"role": "user", "content": [{"type": "text", "text": "Que nível mostra cada uma destas três plantas?"}, iurl(17, 110), iurl(18, 110), iurl(19, 110)]}], "max_tokens": 600})
    print("   %.0fs >" % s, r["choices"][0]["message"]["content"][:250].replace("\n", " "))
    print("-- T6 PDF anexado (3 páginas)")
    r, s = chat({"model": "aurora-pro", "messages": [{"role": "user", "content": [{"type": "text", "text": "Qual é a área de cada divisão do R+1?"}, {"type": "file", "file": {"filename": "conflans_p17_19.pdf", "file_data": "data:application/pdf;base64," + pdf64}}]}], "max_tokens": 1500})
    t = r["choices"][0]["message"]["content"]; n = nums(t); print("   %.0fs certos %d/%d, fora %s" % (s, len(set(n) & set(REF18)), len(REF18), sorted(set(x for x in n if x not in REF18 + [280.3, 10.61, 14.4, 6.6, 3.43, 14.09, 9.89, 4.29, 29.1, 11.63, 28.55, 3.25, 46.13, 59.52, 61.29, 182.45]))[:10]))
    print("-- T7 Anthropic /v1/messages com imagem + ferramenta")
    r, s = chat({"model": "aurora-pro", "max_tokens": 800, "tools": [{"name": "calcular_pavimento", "description": "Motor do ConstruPilot: pavimento de uma divisão.", "input_schema": tools[0]["function"]["parameters"]}],
                 "messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": png(17)}}, {"type": "text", "text": "Calcula o pavimento da maior divisão com a ferramenta."}]}]}, "/v1/messages")
    print("   %.0fs stop=%s %s" % (s, r.get("stop_reason"), [(c.get("name"), c.get("input")) for c in r.get("content", []) if c.get("type") == "tool_use"]))
except urllib.error.HTTPError as e:
    ok = False; print("ERRO HTTP", e.code, e.read()[:300])
except Exception as e:
    ok = False; print("ERRO", type(e).__name__, str(e)[:300])
finally:
    keystore.revoke(kid)
print("TESTES_VISAO2", "OK" if ok else "FALHOU"); sys.exit(0 if ok else 1)
