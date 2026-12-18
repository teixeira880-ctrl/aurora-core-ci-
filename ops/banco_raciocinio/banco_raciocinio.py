"""Banco de raciocínio geral (20 perguntas com resposta exata, PT/FR/ES/EN). Uso: python banco_raciocinio.py <modelo> [url] [chave-env]"""
import json, re, sys, time, os, urllib.request
P = [
 ("Um comboio parte às 14h35 e chega às 17h10. Quantos minutos dura a viagem? Responde só com o número.", "155"),
 ("Se 3 pedreiros levantam um muro em 12 dias, quantos dias levam 4 pedreiros ao mesmo ritmo? Só o número.", "9"),
 ("Qual é o próximo número: 2, 6, 12, 20, 30, ? Só o número.", "42"),
 ("A Ana é mais velha que o Bruno. O Bruno é mais velho que a Carla. Quem é o mais novo? Só o nome.", "Carla"),
 ("Quantos números primos há entre 10 e 30? Só o número.", "6"),
 ("Une pièce de 4,5 m sur 3,2 m : quelle est sa surface en m² ? Réponds seulement le nombre avec une virgule.", "14,4"),
 ("Un artículo cuesta 80 € y tiene un descuento del 15 %. ¿Cuánto se paga? Sólo el número.", "68"),
 ("If all bloops are razzies and all razzies are lazzies, are all bloops definitely lazzies? Answer yes or no.", "yes"),
 ("Quantos dias tem um ano bissexto? Só o número.", "366"),
 ("Escreve a palavra 'betão' ao contrário.", "oãteb"),
 ("Um rectângulo tem perímetro 30 m e um lado de 6 m. Qual é a área em m²? Só o número.", "54"),
 ("Quanto é 17 × 23? Só o número.", "391"),
 ("Si aujourd'hui est mercredi, quel jour serons-nous dans 10 jours ? Un seul mot.", "samedi"),
 ("Uma escada tem 18 degraus de 17 cm. Qual é a altura total em metros? Só o número com vírgula.", "3,06"),
 ("Quantas vezes aparece a letra 'r' em 'carregar'? Só o número.", "3"),
 ("Um tanque enche em 6 h com a torneira A e em 3 h com a B. As duas juntas, quantas horas? Só o número.", "2"),
 ("Ordena por ordem crescente: 0,5; 0,45; 0,405. Responde com os três separados por ponto e vírgula.", "0,405; 0,45; 0,5"),
 ("Qual é a raiz quadrada de 1 764? Só o número.", "42"),
 ("Pedro tem o dobro da idade da Rita. Daqui a 10 anos a soma das idades será 50. Quantos anos tem a Rita? Só o número.", "10"),
 ("Quantos segundos há em 2,5 horas? Só o número.", "9000"),
]
def norm(s): return re.sub(r"\s+", " ", re.sub(r"<think>.*?</think>", "", s or "", flags=re.S)).strip().lower().rstrip(".")
modelo = sys.argv[1]; url = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8790/v1/chat/completions"; chave = os.environ.get(sys.argv[3] if len(sys.argv) > 3 else "BANCO_KEY", "")
ok = 0; t0 = time.time()
for q, a in P:
    corpo = {"model": modelo, "messages": [{"role": "user", "content": q}], "max_tokens": 2000}
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(url, json.dumps(corpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + chave}), timeout=300))
        resp = norm(r["choices"][0]["message"]["content"])
    except Exception as e: resp = "ERRO " + str(e)[:60]
    certo = norm(a) in resp and len(resp) < 200 or resp == norm(a)
    ok += certo; print("%s %-40s | %s" % ("OK " if certo else "ERR", resp[:40], q[:50]))
print("RESUMO %s: %d/%d certos em %.0fs" % (modelo, ok, len(P), time.time() - t0))
