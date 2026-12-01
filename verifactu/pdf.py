"""PDF de la factura emesa, amb el codi QR tributari i la llegenda VERI*FACTU."""
from __future__ import annotations

import io

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .registre import data_aeat

TINTA = colors.HexColor("#1f2933")
ACCENT = colors.HexColor("#3f6e8c")


def eur(x) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _qr(c, url: str, x: float, y: float, mida: float) -> None:
    w = QrCodeWidget(url, barLevel="M")          # correcció d'errors M, com demana l'Ordre HAC/1177/2024
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(mida, mida, transform=[mida / (x1 - x0), 0, 0, mida / (y1 - y0), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


def factura_pdf(f: dict) -> bytes:
    """`f`: emisor {nom, nif, adreca}, destinatari {nom, nif, adreca}, num_serie, data (AAAA-MM-DD), linies
    [{concepte, base, tipus_iva}], desglose [{tipus_iva, base, quota}], base_total, quota_total, tipus_retencio,
    retencio, total, url_qr."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Factura {f['num_serie']}")
    W, H = A4
    L, R = 20 * mm, W - 20 * mm

    # capçalera: emissor i número
    c.setFillColor(ACCENT); c.rect(0, H - 8 * mm, W, 8 * mm, fill=1, stroke=0)
    c.setFillColor(TINTA); c.setFont("Helvetica-Bold", 15); c.drawString(L, H - 24 * mm, f["emisor"]["nom"])
    c.setFont("Helvetica", 9)
    c.drawString(L, H - 30 * mm, f"NIF {f['emisor']['nif']}")
    if f["emisor"].get("adreca"):
        c.drawString(L, H - 35 * mm, f["emisor"]["adreca"])
    c.setFont("Helvetica-Bold", 20); c.setFillColor(ACCENT); c.drawRightString(R, H - 24 * mm, "FACTURA")
    c.setFillColor(TINTA); c.setFont("Helvetica", 10)
    c.drawRightString(R, H - 31 * mm, f"Núm. {f['num_serie']}")
    c.drawRightString(R, H - 36 * mm, f"Data d'expedició: {data_aeat(f['data']).replace('-', '/')}")

    # destinatari
    y = H - 52 * mm
    c.setFont("Helvetica-Bold", 9); c.setFillColor(ACCENT); c.drawString(L, y, "CLIENT")
    c.setFillColor(TINTA); c.setFont("Helvetica", 10)
    c.drawString(L, y - 6 * mm, f["destinatari"]["nom"])
    c.drawString(L, y - 11 * mm, f"NIF {f['destinatari']['nif']}")
    if f["destinatari"].get("adreca"):
        c.drawString(L, y - 16 * mm, f["destinatari"]["adreca"])

    # línies
    y = H - 80 * mm
    c.setFillColor(colors.HexColor("#eef2f5")); c.rect(L, y - 2 * mm, R - L, 8 * mm, fill=1, stroke=0)
    c.setFillColor(TINTA); c.setFont("Helvetica-Bold", 9)
    c.drawString(L + 2 * mm, y + 1 * mm, "Concepte")
    c.drawRightString(R - 45 * mm, y + 1 * mm, "IVA")
    c.drawRightString(R - 2 * mm, y + 1 * mm, "Base imposable")
    c.setFont("Helvetica", 10)
    for l in f["linies"]:
        y -= 9 * mm
        c.drawString(L + 2 * mm, y + 1 * mm, l["concepte"][:70])
        c.drawRightString(R - 45 * mm, y + 1 * mm, f"{l['tipus_iva']:g} %")
        c.drawRightString(R - 2 * mm, y + 1 * mm, eur(l["base"]))
    y -= 5 * mm
    c.setStrokeColor(colors.HexColor("#c9d2da")); c.line(L, y, R, y)

    # totals
    files = [("Base imposable", f["base_total"])]
    for dsg in f["desglose"]:
        files.append((f"IVA {dsg['tipus_iva']:g} % sobre {eur(dsg['base'])}", dsg["quota"]))
    if f["retencio"]:
        files.append((f"Retenció IRPF {f['tipus_retencio']:g} %", -f["retencio"]))
    y -= 9 * mm
    for etiqueta, imp in files:
        c.setFont("Helvetica", 10); c.drawString(R - 95 * mm, y, etiqueta); c.drawRightString(R - 2 * mm, y, eur(imp)); y -= 6.5 * mm
    y -= 2 * mm
    c.setFillColor(ACCENT); c.rect(R - 97 * mm, y - 3 * mm, 97 * mm, 10 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 12)
    c.drawString(R - 95 * mm, y, "TOTAL A PAGAR"); c.drawRightString(R - 2 * mm, y, eur(f["total"]))

    # QR tributari (entre 30 i 40 mm) i llegenda
    mida = 32 * mm
    qx, qy = L, 28 * mm
    c.setFillColor(TINTA); c.setFont("Helvetica", 8); c.drawString(qx, qy + mida + 3 * mm, "QR tributario:")
    _qr(c, f["url_qr"], qx, qy, mida)
    c.setFont("Helvetica-Bold", 10); c.drawString(qx + mida + 5 * mm, qy + mida - 6 * mm, "VERI*FACTU")
    c.setFont("Helvetica", 8)
    c.drawString(qx + mida + 5 * mm, qy + mida - 11 * mm, "Factura verificable en la sede electrónica de la AEAT")
    c.setFillColor(colors.HexColor("#b42318"))
    c.drawString(qx + mida + 5 * mm, qy + mida - 18 * mm, "DEMO: registre generat però NO enviat a l'AEAT.")
    c.drawString(qx + mida + 5 * mm, qy + mida - 22 * mm, "El QR apunta a l'entorn de proves de l'AEAT.")
    c.showPage()
    c.save()
    return buf.getvalue()
