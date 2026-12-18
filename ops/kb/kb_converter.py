"""Converte textos oficiais de outros países para o formato comum da base (unidades «@@UNIDADE id | título»).

Uso: python kb_converter.py PASTA_ENTRADA PASTA_SAIDA
Entrada: AURORA_KB_<PAÍS>_<SIGLA>.txt (página guardada: BOE, Légifrance) ou .pdf (documentos oficiais, p. ex. DB do CTE).
Saída: AURORA_KB_<PAÍS>_<SIGLA>.txt no formato comum, com o cabeçalho FONTE/OBTIDO original.
Nada é reescrito: só se marcam os limites das unidades e se retiram linhas de navegação do site.
"""
import re
import subprocess
import sys
from pathlib import Path

NAV = re.compile(r"^(?:EN VIGUEUR DEPUIS|Modifié par|Création |Version (?:en vigueur|à venir)|Liens relatifs|Afficher les|Masquer|Imprimer|"
                 r"Copier le texte|Partager|Ir a contenido|Ver texto|Seleccionar|Haga clic)", re.I)
ES_ART = re.compile(r"^(Artículo\s+(?:\d+(?:\s*bis)?|único)|Disposición\s+(?:adicional|transitoria|derogatoria|final)\s+\w+)\.\s*(.*)$")
FR_ART = re.compile(r"^(Article\s+(?:\d+|[LRD]\.?\*?\s?\d[\d\-]*|premier|1er))\s*$|^(Annexe\s+\w+)\s*$")
PDF_SEC = re.compile(r"^Sección\s+([A-Z]{2,3})\s*(\d+)(?:\s+[A-ZÁÉÍÓÚ].*)?$")
PDF_NUM = re.compile(r"^(\d+(?:\.\d+){0,3})\s{1,12}([A-ZÁÉÍÓÚÑ][^.,:;]{2,70})$")
PDF_CAB = re.compile(r"^(SUA|SI|HS|HE|HR|SE)\s?(\d+)\.\s+\S")   # cabeçalho de página: «SUA 1. Seguridad frente al riesgo de caídas»


def cabecalho(txt):
    return "\n".join(l for l in txt.splitlines()[:2] if l.startswith(("FONTE:", "OBTIDO:")))


def boe(txt):
    out = []
    for raw in txt.splitlines():
        ln = raw.strip()
        if not ln or NAV.match(ln): continue
        m = ES_ART.match(ln)
        if m:
            out.append("@@UNIDADE %s | %s" % (m.group(1).replace("Artículo ", "art. "), m.group(2))); continue
        if out: out.append(ln)
    return out


def legifrance(txt):
    out = []
    for raw in txt.splitlines():
        ln = raw.strip()
        if not ln or NAV.match(ln) or re.match(r"^(?:Abrogé|Modifié) par", ln): continue
        m = FR_ART.match(ln)
        if m:
            uid = (m.group(1) or m.group(2)).replace("Article ", "article ")
            out.append("@@UNIDADE %s | " % uid); continue
        if out: out.append(ln)
    return out


def pdf_cte(pdf):
    """DB do CTE: «Sección SUA 1 …» e títulos numerados «4.2.1 Peldaños». O índice inicial é ignorado (a 2.ª ocorrência vale)."""
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    out, sec, vistos = [], "", {}
    for raw in txt.splitlines():
        ln = re.sub(r"\s+", " ", raw.strip())
        if not ln or re.match(r"^(?:Documento Básico|DB-\w+ \d|\d+$)", ln): continue   # cabeçalhos/rodapés de página
        m = PDF_SEC.match(ln) or PDF_CAB.match(ln)
        if m:
            sec = "%s %s" % (m.group(1), m.group(2)); continue
        m = re.match(r"^Anejo\s+([A-Z]{1,3}(?:\s+[A-Z])?)(?:\s+[A-ZÁÉÍÓÚ].*)?$", ln)
        if m:   # anejos: não pertencem à última secção
            sec = "Anejo %s" % m.group(1); out.append("@@UNIDADE %s | %s" % (sec, ln)); continue
        m = PDF_NUM.match(ln)
        if m and sec and not m.group(2).rstrip().endswith("-"):
            uid = "%s, apartado %s" % (sec, m.group(1))
            vistos[uid] = vistos.get(uid, 0) + 1
            out.append("@@UNIDADE %s | %s" % (uid, m.group(2))); continue
        if out: out.append(ln)
    return out


def converter(src, dst_dir):
    nome = src.stem
    if src.suffix.lower() == ".pdf":
        corpo = pdf_cte(src)
        head = "FONTE: %s\nOBTIDO: (PDF oficial)" % {"SUA": "https://www.codigotecnico.org/pdf/Documentos/SUA/DBSUA.pdf",
                                                     "SI": "https://www.codigotecnico.org/pdf/Documentos/SI/DBSI.pdf",
                                                     "HS": "https://www.codigotecnico.org/pdf/Documentos/HS/DBHS.pdf",
                                                     "HE": "https://www.codigotecnico.org/pdf/Documentos/HE/DBHE.pdf"}.get(nome.split("-")[-1], src.name)
    else:
        txt = src.read_text(encoding="utf-8", errors="replace")
        head = cabecalho(txt)
        corpo = boe(txt) if "boe.es" in head else legifrance(txt) if "legifrance" in head else None
        if corpo is None: raise SystemExit("fonte desconhecida: %s" % src)
    out = Path(dst_dir) / (nome + ".txt")
    out.write_text(head + "\n" + "\n".join(corpo) + "\n", encoding="utf-8")
    return out, sum(1 for l in corpo if l.startswith("@@UNIDADE"))


if __name__ == "__main__":
    ent, sai = Path(sys.argv[1]), Path(sys.argv[2]); sai.mkdir(parents=True, exist_ok=True)
    for f in sorted(list(ent.glob("AURORA_KB_??_*.txt")) + list(ent.glob("AURORA_KB_??_*.pdf"))):
        o, n = converter(f, sai); print("%-40s %4d unidades" % (o.name, n))
