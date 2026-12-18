"""Build the synthetic mixed-source document used by the PDF benchmark."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def raster(lines):
    image = Image.new("RGB", (850, 330), "#f6f5f2")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        draw.text((64, 56 + 94 * index), line, fill="#192433",
                  font=ImageFont.load_default(size=48))
    return ImageReader(image)


def build(path):
    if path.exists():
        raise FileExistsError(path)
    canvas = Canvas(str(path), pagesize=(612, 420), invariant=1)
    canvas.setTitle("Aurora archival validation fixture")
    canvas.setFont("Helvetica-Bold", 26)
    canvas.drawString(46, 343, "Receiving inspection")
    canvas.setFont("Helvetica", 17)
    canvas.drawString(46, 280, "Record RX-581 is ready for review.")
    canvas.drawString(46, 235, "Checked cartons: 12")
    canvas.showPage()
    canvas.drawImage(raster(["SCANNED DELIVERY", "Ticket ZN-246", "Confirmed cartons: 31"]),
                     43, 106, width=526, height=204)
    canvas.showPage()
    canvas.setFont("Helvetica-Bold", 25)
    canvas.drawString(43, 344, "Mixed evidence record")
    canvas.drawImage(raster(["Panel tag HJ-904", "Visual tally: 16"]),
                     43, 74, width=526, height=204)
    canvas.showPage()
    canvas.showPage()
    canvas.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
