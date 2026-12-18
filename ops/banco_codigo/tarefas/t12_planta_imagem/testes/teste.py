from visao import preparar_pdf
txt_planta = "ÉCHELLE 1/100  Chambre 15,10 m²  Séjour 29,98 m² " + "cota 2.40 " * 60
paginas = [
    {"texto": "Notice descriptive " * 40, "imagem": b"A", "tracos": 3},
    {"texto": txt_planta, "imagem": b"B", "tracos": 120},
    {"texto": "x" * 300, "imagem": b"C", "tracos": 22000},
    {"texto": "foto", "imagem": b"D", "tracos": 0},
    {"texto": "y" * 9000 + " 1:50 12,5 m2", "imagem": b"E", "tracos": 10},
]
r = preparar_pdf(paginas)
assert [x["pagina"] for x in r] == [1, 2, 3, 4, 5]
assert r[0] == {"pagina": 1, "texto": paginas[0]["texto"], "imagem": None, "planta": False}, r[0]
assert r[1]["planta"] and r[1]["imagem"] == b"B" and r[1]["texto"].startswith("ÉCHELLE"), r[1]
assert r[2]["planta"] and r[2]["imagem"] == b"C" and r[2]["texto"] == "x" * 300
assert r[3] == {"pagina": 4, "texto": None, "imagem": b"D", "planta": False}, r[3]
assert r[4]["planta"] and r[4]["imagem"] == b"E" and len(r[4]["texto"]) == 8000, (r[4]["planta"], len(r[4]["texto"] or ""))
print("OK")
