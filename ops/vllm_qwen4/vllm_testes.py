import json, time, base64, io, urllib.request, concurrent.futures as cf
V="http://127.0.0.1:8802/v1/chat/completions"; O="http://127.0.0.1:11434/api/chat"
def post(u,d,t=600):
    r=urllib.request.Request(u,json.dumps(d).encode(),{"Content-Type":"application/json"}); return json.load(urllib.request.urlopen(r,timeout=t))
def v(msgs,**k):
    d={"model":"qwen4-vllm","messages":msgs,"max_tokens":k.pop("max_tokens",400),"temperature":0.2,"chat_template_kwargs":{"enable_thinking":False}}; d.update(k); return post(V,d)
def o(msgs,n=400):
    return post(O,{"model":"qwen4:latest","messages":msgs,"stream":False,"think":False,"options":{"num_predict":n,"temperature":0.2}})
# 1 texto PT
t=time.time(); r=v([{"role":"user","content":"Em português de Portugal, em 2 frases: o que é uma laje aligeirada?"}])
m=r["choices"][0]["message"]; print("T1 texto %.1fs:"%(time.time()-t), (m.get("content") or "")[:300].replace("\n"," "), "| reasoning:", bool(m.get("reasoning_content") or m.get("reasoning")))
# 2 ferramenta
tools=[{"type":"function","function":{"name":"calcular_area","description":"Calcula a área de um compartimento retangular","parameters":{"type":"object","properties":{"largura":{"type":"number"},"comprimento":{"type":"number"}},"required":["largura","comprimento"]}}}]
r=v([{"role":"user","content":"Qual é a área de uma sala com 3,5 m por 4,2 m? Usa a ferramenta."}],tools=tools)
print("T2 ferramenta:", json.dumps(r["choices"][0]["message"].get("tool_calls"),ensure_ascii=False)[:300])
# 3 JSON
r=v([{"role":"user","content":"Devolve só JSON com as chaves cidade e pais para Braga."}],response_format={"type":"json_object"})
c=r["choices"][0]["message"]["content"]
try: json.loads(c); print("T3 JSON válido:", c[:120])
except Exception: print("T3 JSON INVALIDO:", c[:200])
# 4 imagem
try:
    from PIL import Image, ImageDraw, ImageFont
    im=Image.new("RGB",(700,300),"white"); dr=ImageDraw.Draw(im)
    try: f=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",34)
    except Exception: f=None
    dr.rectangle([20,20,680,280],outline="black",width=4); dr.text((60,80),"SALA",fill="black",font=f); dr.text((60,140),"A = 23,45 m²",fill="black",font=f); dr.text((400,80),"QUARTO 1",fill="black",font=f); dr.text((400,140),"A = 12,08 m²",fill="black",font=f)
    b=io.BytesIO(); im.save(b,"PNG"); u="data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
    r=v([{"role":"user","content":[{"type":"text","text":"Lista os compartimentos e as áreas desta planta."},{"type":"image_url","image_url":{"url":u}}]}])
    print("T4 imagem:", r["choices"][0]["message"]["content"][:300].replace("\n"," "))
except Exception as e: print("T4 erro", e)
# 5 concorrência: 12 pedidos iguais em paralelo, vLLM vs Ollama
def corre(f,n):
    t=time.time()
    with cf.ThreadPoolExecutor(n) as ex: res=list(ex.map(lambda i: f([{"role":"user","content":f"Escreve 150 palavras sobre impermeabilização de coberturas planas, variante {i}."}],300) if f is o else f([{"role":"user","content":f"Escreve 150 palavras sobre impermeabilização de coberturas planas, variante {i}."}],max_tokens=300), range(n)))
    return time.time()-t
for n in (1,6,12):
    tv=corre(v,n); to=corre(o,n); print(f"T5 {n:2d} pedidos em paralelo: vLLM {tv:5.1f}s | Ollama {to:5.1f}s")
