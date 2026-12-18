"""Casos sintéticos do banco com valores certos conhecidos por construção:
- moradia_12x9.dxf: moradia T3 12 × 9 m, divisões com nome e área escrita, cotas.
- predio_6ap.pdf: prédio de 6 apartamentos (3 pisos × 2 fogos), planta vetorial com áreas escritas; predio_6ap_scan.png: a mesma planta digitalizada (150 dpi, ruído, rotação 0,6°).
Gera referencias.json com os valores certos."""
import json, random, ezdxf
from ezdxf.enums import TextEntityAlignment
REF = {}
# ---------- moradia 12 x 9 (DXF, metros) ----------
div = [("Sala", 0, 0, 6.0, 4.5), ("Cozinha", 6.0, 0, 3.5, 4.5), ("Lavandaria", 9.5, 0, 2.5, 2.0), ("I.S. 1", 9.5, 2.0, 2.5, 2.5),
       ("Quarto 1", 0, 4.5, 4.0, 4.5), ("Quarto 2", 4.0, 4.5, 3.5, 4.5), ("Corredor", 7.5, 4.5, 1.2, 4.5), ("Suite", 8.7, 4.5, 3.3, 3.0), ("I.S. 2", 8.7, 7.5, 3.3, 1.5)]
doc = ezdxf.new("R2010", setup=True); doc.header["$INSUNITS"] = 6; msp = doc.modelspace()
msp.add_lwpolyline([(0, 0), (12, 0), (12, 9), (0, 9)], close=True, dxfattribs={"layer": "PAREDES"})
ref_m = []
for n, x, y, w, h in div:
    msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": "DIVISOES"})
    a = round(w * h, 2); ref_m.append([n, a])
    msp.add_text(n, height=0.25, dxfattribs={"layer": "TEXTO"}).set_placement((x + w / 2, y + h / 2 + 0.2), align=TextEntityAlignment.MIDDLE_CENTER)
    msp.add_text("%s m²" % ("%.2f" % a).replace(".", ","), height=0.2, dxfattribs={"layer": "TEXTO"}).set_placement((x + w / 2, y + h / 2 - 0.2), align=TextEntityAlignment.MIDDLE_CENTER)
msp.add_text("Área bruta de construção: 108,00 m²", height=0.3, dxfattribs={"layer": "TEXTO"}).set_placement((0, -1.5))
for p1, p2, base in [((0, 0), (12, 0), (6, -0.8)), ((0, 0), (0, 9), (-0.8, 4.5))]:
    msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=0 if p1[1] == p2[1] else 90, dxfattribs={"layer": "COTAS"}).render()
doc.saveas("moradia_12x9.dxf")
REF["moradia_12x9.dxf"] = {"divisoes": ref_m, "totais": [["Área bruta de construção", 108.0]], "cotas": [9.0, 12.0]}
# ---------- prédio de 6 apartamentos (PDF vetorial, escala 1:100 em A3) ----------
import pymupdf
pt = 72 / 25.4 * 10   # 1 m à escala 1:100 = 10 mm
fogos = {"A": [("Sala", 5.0, 4.2), ("Cozinha", 3.0, 3.2), ("Quarto 1", 3.6, 3.4), ("Quarto 2", 3.0, 3.1), ("I.S.", 2.1, 1.8), ("Hall", 1.6, 3.0)],
         "B": [("Sala", 4.6, 4.0), ("Cozinha", 2.8, 3.4), ("Quarto 1", 3.4, 3.5), ("I.S.", 2.0, 1.9), ("Hall", 1.5, 2.6)]}
pdf = pymupdf.open(); ref_p = {}
for piso in (1, 2, 3):
    pg = pdf.new_page(width=1190.55, height=841.89)   # A3 deitado
    pg.insert_text((60, 60), "PRÉDIO DE 6 APARTAMENTOS — PLANTA DO %d.º PISO" % piso, fontsize=16)
    pg.insert_text((60, 80), "Escala 1:100", fontsize=10)
    lst = []; x0 = 80
    for f, divs in fogos.items():
        y = 130; xs = x0
        for k, (n, w, h) in enumerate(divs):
            r = pymupdf.Rect(xs, y, xs + w * pt, y + h * pt); pg.draw_rect(r, width=1.2)
            a = round(w * h + 0.01 * piso, 2)   # áreas diferentes por piso (evita repetir)
            nome = "%s %d%s" % (n, piso, f) if n.startswith("Quarto") is False else n
            pg.insert_text((r.x0 + 6, r.y0 + 16), n, fontsize=7); pg.insert_text((r.x0 + 6, r.y0 + 26), "%s m²" % ("%.2f" % a).replace(".", ","), fontsize=7)
            lst.append([n, a]); xs += w * pt
            if k == 2: xs = x0; y += 4.6 * pt
        tot = round(sum(v for nn, v in lst if nn in [d[0] for d in divs]), 2)
        x0 += 560
    # totais por fogo
    a_tot = round(sum(round(w * h + 0.01 * piso, 2) for n, w, h in fogos["A"]), 2); b_tot = round(sum(round(w * h + 0.01 * piso, 2) for n, w, h in fogos["B"]), 2)
    pg.insert_text((80, 760), "Fração %dA — área útil: %s m²" % (piso, ("%.2f" % a_tot).replace(".", ",")), fontsize=9)
    pg.insert_text((640, 760), "Fração %dB — área útil: %s m²" % (piso, ("%.2f" % b_tot).replace(".", ",")), fontsize=9)
    # cota de 10 m desenhada à escala
    pg.draw_line((80, 800), (80 + 10 * pt, 800), width=0.6); pg.insert_text((80 + 5 * pt - 10, 795), "10,00", fontsize=7)
    ref_p[piso] = {"divisoes": lst, "totais": [["Fração %dA — área útil" % piso, a_tot], ["Fração %dB — área útil" % piso, b_tot]], "escala": 100}
pdf.save("predio_6ap.pdf"); REF["predio_6ap.pdf"] = ref_p
# versão digitalizada (só imagem): piso 2
from PIL import Image, ImageFilter
import io
pix = pdf[1].get_pixmap(dpi=150, colorspace=pymupdf.csGRAY); im = Image.open(io.BytesIO(pix.tobytes("png")))
im = im.rotate(0.6, expand=True, fillcolor=255).filter(ImageFilter.GaussianBlur(0.6))
rnd = random.Random(7); px = im.load()
for _ in range(int(im.size[0] * im.size[1] * 0.004)):
    x, y = rnd.randrange(im.size[0]), rnd.randrange(im.size[1]); px[x, y] = rnd.choice((0, 255))
im.save("predio_6ap_scan_piso2.png"); REF["predio_6ap_scan_piso2.png"] = {1: ref_p[2]}
json.dump(REF, open("referencias.json", "w"), ensure_ascii=False, indent=1)
print("ok", {k: (len(v) if isinstance(v, dict) else v) for k, v in REF.items()})
