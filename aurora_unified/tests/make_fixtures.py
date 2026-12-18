"""Runs in the vision environment (Pillow available). Writes deterministic fixtures. Usage: make_fixtures.py <outdir>"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)


def pdf(lines, *more_pages):
    """Minimal native-text PDF. Each positional argument is the list of lines of one page."""
    pages = [lines, *more_pages]
    n = len(pages)
    kids = " ".join("%d 0 R" % (3 + 2 * i) for i in range(n))
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, n)]
    font = 3 + 2 * n
    for pl in pages:
        stream = "BT /F1 12 Tf 72 740 Td " + " T* ".join("(%s) Tj" % l.replace("(", "[").replace(")", "]") for l in pl) + " ET"
        objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>" % (len(objs) + 2, font))
        objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    b = b"%PDF-1.4\n"; offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(b)); b += ("%d 0 obj\n%s\nendobj\n" % (i, o)).encode()
    x = len(b); b += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode()
    for o in offs: b += ("%010d 00000 n \n" % o).encode()
    return b + ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)).encode()


# native.pdf has two pages: worker_test_container searches "steel grade" and expects the citation on page 2.
(out / "native.pdf").write_bytes(pdf(["Concrete slab thickness is 18 cm and area is 240 square metres."],
                                     ["Structural steel grade S275 for all beams."]))
(out / "slab.pdf").write_bytes(pdf(["Slab area 240 m2 thickness 18 cm waste 7%"]))
font = None
for f in ("arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"):
    try: font = ImageFont.truetype(f, 44); break
    except OSError: pass
font = font or ImageFont.load_default(size=44)
im = Image.new("RGB", (900, 200), "white"); ImageDraw.Draw(im).text((20, 60), "TOTAL VOLUME 46.224 M3", fill="black", font=font)
im.save(out / "ocr.png"); im.save(out / "scan.pdf")
(out / "t.csv").write_text("element,volume\nslab,43.2\nbeam,5.5\nslab,10\n")
print("fixtures ok")
