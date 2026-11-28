"""Genera l'empresa inventada i les factures inventades del 1r trimestre de 2026 (PDF i fotos simulades),
i `expected.json` amb les dades exactes de cada factura i el resultat esperat del 303 i el 130.

Tot és fictici: noms inventats i NIF/CIF vàlids de format (dígit de control correcte) però inexistents.

    python fake_data/generate.py         -> data/demo_invoices/*.pdf|*.jpg + fake_data/expected.json
"""
from __future__ import annotations

import json
import random
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "demo_invoices"
EXPECTED = Path(__file__).resolve().parent / "expected.json"

ANY, TRIMESTRE = 2026, 1


def m(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eur(x) -> str:
    s = f"{m(x):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def data_es(iso: str) -> str:
    y, mo, dd = iso.split("-")
    return f"{dd}/{mo}/{y}"


# ---------- l'autònoma inventada ----------
CLIENT = {
    "nom": "Laia Ferrer Inventada",
    "nif": "12345678Z",
    "activitat": "Disseny gràfic (epígraf IAE 399, professionals)",
    "adreca": "Carrer de la Imaginació, 12, 3r 2a · 08012 Barcelona",
    "email": "hola@laiaferrer.example",
    "iban": "ES00 0000 0000 0000 0000 0000",
}

# ---------- clients de la Laia (factures emeses) ----------
CLIENTS = {
    "cafes": ("Cafès Imaginaris SL", "B90000019", "Passeig de Mentida, 45 · 08008 Barcelona"),
    "editorial": ("Editorial Fictícia SA", "A90000035", "Carrer del Llibre Inventat, 7 · 08001 Barcelona"),
    "festival": ("Festival de Mentida SL", "B90000027", "Plaça de la Prova, 3 · 17001 Girona"),
    "botiga": ("Botiga Inventada SL", "B90000043", "Avinguda Fictícia, 210 · 08940 Cornellà"),
    "startup": ("Startup de Prova SL", "B90000050", "Carrer del Demo, 99 · 08018 Barcelona"),
    "particular": ("Marc Exemple Prova", "11111111H", "Carrer Inexistent, 5 · 08024 Barcelona"),
}

# ---------- proveïdors (factures rebudes) ----------
PROV = {
    "lloguer": ("Lloguers Imaginaris SL", "B91000018", "Carrer de la Imaginació, 12 · 08012 Barcelona"),
    "pixelsoft": ("Pixelsoft Demo SL", "B91000026", "Carrer del Programari, 1 · 28001 Madrid"),
    "nuvol": ("Núvol Ofimàtic Demo SL", "B91000034", "Carrer del Núvol, 8 · 08005 Barcelona"),
    "papereria": ("Papereria Inventada SL", "B91000042", "Carrer de Paper, 14 · 08012 Barcelona"),
    "tinta": ("Tinta i Paper Ficticis SL", "B91000059", "Polígon Imaginari, nau 4 · 08820 El Prat"),
    "telecom": ("Telecom Fictícia SA", "A91000067", "Avinguda de les Ones, 300 · 28050 Madrid"),
    "assessors": ("Assessors de Mentida SLP", "B91000075", "Rambla de la Prova, 22 · 08002 Barcelona"),
    "restaurant": ("Restaurant La Fantasia SL", "B91000083", "Carrer del Menú, 6 · 08003 Barcelona"),
    "cafeteria": ("Cafeteria Imaginària SL", "B91000091", "Carrer del Cafè, 2 · 08012 Barcelona"),
    "llibreria": ("Llibreria Fictícia SL", "B91000109", "Carrer dels Llibres, 30 · 08007 Barcelona"),
    "tecno": ("Tecno Inventada SL", "B91000117", "Carrer dels Cables, 77 · 08025 Barcelona"),
}

# Factures. Una línia d'IVA per factura (simplificació acceptada).
# (fitxer, tipus, contrapart, numero, data, concepte, categoria, base, iva%, ret%, plantilla, simplificada, format)
F = [
    # emeses: plantilla pròpia de la Laia
    ("E01", "emesa", "cafes", "F2026-001", "2026-01-12", "Identitat visual i logotip", "serveis_professionals", "1800.00", 21, 15, "laia", False, "pdf"),
    ("E02", "emesa", "editorial", "F2026-002", "2026-01-28", "Disseny de cobertes (3 títols)", "serveis_professionals", "2400.00", 21, 15, "laia", False, "pdf"),
    ("E03", "emesa", "festival", "F2026-003", "2026-02-10", "Cartelleria i peces per a xarxes socials", "serveis_professionals", "950.00", 21, 15, "laia", False, "pdf"),
    ("E04", "emesa", "botiga", "F2026-004", "2026-02-26", "Disseny de packaging", "serveis_professionals", "3200.00", 21, 15, "laia", False, "pdf"),
    ("E05", "emesa", "particular", "F2026-005", "2026-03-04", "Disseny d'invitacions de casament", "serveis_professionals", "600.00", 21, 0, "laia", False, "pdf"),
    ("E06", "emesa", "startup", "F2026-006", "2026-03-09", "Disseny d'interfície web", "serveis_professionals", "1250.00", 21, 15, "laia", False, "pdf"),
    ("E07", "emesa", "cafes", "F2026-007", "2026-03-27", "Carta i material de punt de venda", "serveis_professionals", "2000.00", 21, 15, "laia", False, "pdf"),
    # rebudes
    ("R01", "rebuda", "lloguer", "LI-2026-01", "2026-01-02", "Lloguer del despatx · gener 2026", "lloguer", "600.00", 21, 19, "classica", False, "pdf"),
    ("R02", "rebuda", "lloguer", "LI-2026-02", "2026-02-02", "Lloguer del despatx · febrer 2026", "lloguer", "600.00", 21, 19, "classica", False, "pdf"),
    ("R03", "rebuda", "lloguer", "LI-2026-03", "2026-03-02", "Lloguer del despatx · març 2026", "lloguer", "600.00", 21, 19, "classica", False, "pdf"),
    ("R04", "rebuda", "pixelsoft", "PX-1001", "2026-01-05", "Subscripció Pixelsoft Studio · gener", "programari", "62.00", 21, 0, "moderna", False, "pdf"),
    ("R05", "rebuda", "pixelsoft", "PX-1187", "2026-02-05", "Subscripció Pixelsoft Studio · febrer", "programari", "62.00", 21, 0, "moderna", False, "pdf"),
    ("R06", "rebuda", "pixelsoft", "PX-1342", "2026-03-05", "Subscripció Pixelsoft Studio · març", "programari", "62.00", 21, 0, "moderna", False, "pdf"),
    ("R07", "rebuda", "nuvol", "NO-26-0001", "2026-01-15", "Núvol Ofimàtic Pro · 1r trimestre (1 usuari)", "programari", "36.00", 21, 0, "minimal", False, "pdf"),
    ("R08", "rebuda", "papereria", "PI-2026-0042", "2026-01-20", "Material d'oficina (llibretes, retoladors, carpetes)", "material_oficina", "84.30", 21, 0, "classica", False, "pdf"),
    ("R09", "rebuda", "tinta", "TPF/0117", "2026-02-18", "Paper de mostres i proves d'impressió", "material_oficina", "145.00", 21, 0, "doscol", False, "pdf"),
    ("R10", "rebuda", "telecom", "TF-260100231", "2026-01-31", "Fibra i mòbil · gener 2026", "telefonia_internet", "41.32", 21, 0, "moderna", False, "pdf"),
    ("R11", "rebuda", "telecom", "TF-260200231", "2026-02-28", "Fibra i mòbil · febrer 2026", "telefonia_internet", "41.32", 21, 0, "moderna", False, "foto"),
    ("R12", "rebuda", "telecom", "TF-260300231", "2026-03-31", "Fibra i mòbil · març 2026", "telefonia_internet", "41.32", 21, 0, "moderna", False, "pdf"),
    ("R13", "rebuda", "assessors", "AM-2026-015", "2026-03-15", "Assessorament fiscal i comptable · 1r trimestre", "assessoria", "270.00", 21, 0, "minimal", False, "pdf"),
    ("R14", "rebuda", "restaurant", "RF-000231", "2026-02-12", "Dinar de treball amb client (2 coberts)", "atencions_clients", "68.18", 10, 0, "classica", False, "pdf"),
    ("R15", "rebuda", "cafeteria", "T-5532", "2026-03-03", "Esmorzar", "dietes", "11.00", 10, 0, "tiquet", True, "foto"),
    ("R16", "rebuda", "llibreria", "LF-2026-0088", "2026-01-22", "Llibre «Manual de tipografia»", "formacio_llibres", "28.85", 4, 0, "doscol", False, "pdf"),
    ("R17", "rebuda", "tecno", "TI-26-0310", "2026-03-20", "Tauleta gràfica amb llapis", "equips_informatics", "249.00", 21, 0, "minimal", False, "pdf"),
]

# Deduïbilitat esperada (la decideix el codi a partir de la categoria; aquí escrita a mà com a referència independent)
NO_DEDUIBLE_IVA = {"R14", "R15"}        # àpat amb client (art. 96 LIVA) i tiquet sense NIF del destinatari
NO_DEDUIBLE_IRPF = {"R15"}              # tiquet d'un esmorzar propi


def factura_dict(row) -> dict:
    fid, tipus, who, num, data, concepte, cat, base, iva, ret, _tpl, simpl, fmt = row
    nom, nif, adr = (CLIENTS if tipus == "emesa" else PROV)[who]
    base = m(base)
    quota = m(base * iva / 100)
    retencio = m(base * ret / 100)
    return {
        "fitxer": f"{fid}.{'jpg' if fmt == 'foto' else 'pdf'}", "tipus": tipus, "numero": num, "data": data,
        "nif_contrapart": nif, "nom_contrapart": nom, "adreca_contrapart": adr, "concepte": concepte, "categoria": cat,
        "base_imposable": str(base), "tipus_iva": str(m(iva)), "quota_iva": str(quota),
        "tipus_retencio": str(m(ret)), "import_retencio": str(retencio), "total": str(base + quota - retencio),
        "es_simplificada": simpl,
        "deduible_iva": fid not in NO_DEDUIBLE_IVA, "deduible": fid not in NO_DEDUIBLE_IRPF,
    }


# ---------- dibuix de les factures en PDF ----------
def emissor_receptor(f):
    if f["tipus"] == "emesa":
        return (CLIENT["nom"], CLIENT["nif"], CLIENT["adreca"]), (f["nom_contrapart"], f["nif_contrapart"], f["adreca_contrapart"])
    return (f["nom_contrapart"], f["nif_contrapart"], f["adreca_contrapart"]), (CLIENT["nom"], CLIENT["nif"], CLIENT["adreca"])


def imports(f):
    rows = [("Base imposable", eur(f["base_imposable"])), (f"IVA {int(Decimal(f['tipus_iva']))} %", eur(f["quota_iva"]))]
    if Decimal(f["import_retencio"]):
        rows.append((f"Retenció IRPF {int(Decimal(f['tipus_retencio']))} %", "−" + eur(f["import_retencio"])))
    rows.append(("TOTAL", eur(f["total"])))
    return rows


def pdf_laia(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFillColor(colors.HexColor("#1d3557")); c.rect(0, H - 38 * mm, W, 38 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 22); c.drawString(20 * mm, H - 20 * mm, en.upper())
    c.setFont("Helvetica", 9); c.drawString(20 * mm, H - 27 * mm, f"NIF {enif} · {eadr}"); c.drawString(20 * mm, H - 32 * mm, CLIENT["email"])
    c.setFillColor(colors.black); c.setFont("Helvetica-Bold", 16); c.drawString(20 * mm, H - 55 * mm, "FACTURA")
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, H - 63 * mm, f"Número: {f['numero']}"); c.drawString(20 * mm, H - 69 * mm, f"Data: {data_es(f['data'])}")
    c.setFont("Helvetica-Bold", 10); c.drawString(110 * mm, H - 55 * mm, "Facturar a:")
    c.setFont("Helvetica", 10); c.drawString(110 * mm, H - 61 * mm, rn); c.drawString(110 * mm, H - 67 * mm, f"NIF: {rnif}"); c.drawString(110 * mm, H - 73 * mm, radr)
    y = H - 95 * mm
    c.setFillColor(colors.HexColor("#e9eef5")); c.rect(20 * mm, y - 2 * mm, W - 40 * mm, 9 * mm, fill=1, stroke=0); c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 10); c.drawString(23 * mm, y + 1 * mm, "Concepte"); c.drawRightString(W - 23 * mm, y + 1 * mm, "Import")
    c.setFont("Helvetica", 10); c.drawString(23 * mm, y - 9 * mm, f["concepte"]); c.drawRightString(W - 23 * mm, y - 9 * mm, eur(f["base_imposable"]))
    y -= 35 * mm
    for k, v in imports(f):
        c.setFont("Helvetica-Bold" if k == "TOTAL" else "Helvetica", 11 if k == "TOTAL" else 10)
        c.drawString(115 * mm, y, k); c.drawRightString(W - 23 * mm, y, v); y -= 7 * mm
    c.setFont("Helvetica", 8); c.setFillColor(colors.grey)
    c.drawString(20 * mm, 30 * mm, f"Pagament per transferència a {CLIENT['iban']} · venciment 30 dies")
    if not Decimal(f["import_retencio"]):
        c.drawString(20 * mm, 25 * mm, "Client particular: sense retenció d'IRPF.")


def pdf_classica(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFont("Times-Bold", 20); c.drawString(20 * mm, H - 25 * mm, en)
    c.setFont("Times-Roman", 10); c.drawString(20 * mm, H - 31 * mm, eadr); c.drawString(20 * mm, H - 36 * mm, f"C.I.F.: {enif}")
    c.line(20 * mm, H - 40 * mm, W - 20 * mm, H - 40 * mm)
    c.setFont("Times-Bold", 12); c.drawRightString(W - 20 * mm, H - 50 * mm, f"Factura núm. {f['numero']}")
    c.setFont("Times-Roman", 10); c.drawRightString(W - 20 * mm, H - 56 * mm, f"Data d'expedició: {data_es(f['data'])}")
    c.rect(20 * mm, H - 81 * mm, 85 * mm, 29 * mm)
    c.setFont("Times-Bold", 10); c.drawString(23 * mm, H - 57 * mm, "CLIENT")
    c.setFont("Times-Roman", 10); c.drawString(23 * mm, H - 63 * mm, rn); c.drawString(23 * mm, H - 68 * mm, f"NIF: {rnif}"); c.drawString(23 * mm, H - 73 * mm, radr.split(" · ")[0]); c.drawString(23 * mm, H - 77 * mm, radr.split(" · ")[-1])
    y = H - 95 * mm
    c.setFont("Times-Bold", 10)
    for x, t in [(22, "Descripció"), (130, "Quant."), (150, "Preu"), (175, "Import")]:
        c.drawString(x * mm, y, t)
    c.line(20 * mm, y - 2 * mm, W - 20 * mm, y - 2 * mm)
    c.setFont("Times-Roman", 10); y -= 8 * mm
    c.drawString(22 * mm, y, f["concepte"][:60]); c.drawString(132 * mm, y, "1"); c.drawString(150 * mm, y, eur(f["base_imposable"])); c.drawString(175 * mm, y, eur(f["base_imposable"]))
    y -= 30 * mm
    for k, v in imports(f):
        c.setFont("Times-Bold" if k == "TOTAL" else "Times-Roman", 11)
        c.drawString(120 * mm, y, k); c.drawRightString(W - 20 * mm, y, v); y -= 6.5 * mm
    if Decimal(f["import_retencio"]):
        c.setFont("Times-Italic", 9); c.drawString(20 * mm, 40 * mm, "Retenció practicada pel llogater d'acord amb la normativa de l'IRPF (arrendament d'immoble urbà).")


def pdf_moderna(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFillColor(colors.HexColor("#6c2bd9")); c.rect(0, 0, 12 * mm, H, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#6c2bd9")); c.setFont("Helvetica-Bold", 26); c.drawString(22 * mm, H - 28 * mm, en.split(" ")[0])
    c.setFillColor(colors.black); c.setFont("Helvetica", 9); c.drawString(22 * mm, H - 34 * mm, f"{en} · {enif}"); c.drawString(22 * mm, H - 39 * mm, eadr)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(W - 18 * mm, H - 28 * mm, "INVOICE / FACTURA")
    c.setFont("Helvetica", 9)
    c.drawRightString(W - 18 * mm, H - 34 * mm, f"Nº {f['numero']}"); c.drawRightString(W - 18 * mm, H - 39 * mm, f"Fecha: {data_es(f['data'])}")
    c.setFont("Helvetica-Bold", 9); c.drawString(22 * mm, H - 55 * mm, "CLIENTE / CLIENT")
    c.setFont("Helvetica", 9); c.drawString(22 * mm, H - 60 * mm, f"{rn} — NIF {rnif}"); c.drawString(22 * mm, H - 65 * mm, radr)
    y = H - 85 * mm
    c.setStrokeColor(colors.HexColor("#6c2bd9")); c.setLineWidth(1.5); c.line(22 * mm, y, W - 18 * mm, y)
    c.setFont("Helvetica", 10); c.drawString(24 * mm, y - 8 * mm, f["concepte"]); c.drawRightString(W - 20 * mm, y - 8 * mm, eur(f["base_imposable"]))
    c.line(22 * mm, y - 13 * mm, W - 18 * mm, y - 13 * mm)
    y -= 25 * mm
    labels = {"Base imposable": "Base imponible", "TOTAL": "Total a pagar"}
    for k, v in imports(f):
        k2 = labels.get(k, k.replace("IVA", "IVA"))
        c.setFont("Helvetica-Bold" if k == "TOTAL" else "Helvetica", 10)
        c.drawString(120 * mm, y, k2); c.drawRightString(W - 20 * mm, y, v); y -= 6 * mm
    c.setFont("Helvetica", 7); c.setFillColor(colors.grey); c.drawString(22 * mm, 15 * mm, "Cobro por domiciliación bancaria. Gracias por confiar en nosotros.")


def pdf_minimal(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFont("Courier-Bold", 14); c.drawString(25 * mm, H - 30 * mm, en)
    c.setFont("Courier", 9); c.drawString(25 * mm, H - 35 * mm, f"NIF {enif}"); c.drawString(25 * mm, H - 40 * mm, eadr)
    c.setFont("Courier", 10)
    lines = [f"FACTURA {f['numero']}", f"DATA    {data_es(f['data'])}", "", f"A: {rn}", f"   NIF {rnif}", f"   {radr}", "",
             "-" * 62, f"{f['concepte']:<48}"[:62], f"{'':<44}{eur(f['base_imposable']):>18}", "-" * 62]
    for k, v in imports(f):
        lines.append(f"{k:>44}{v:>18}")
    y = H - 60 * mm
    for ln in lines:
        c.drawString(25 * mm, y, ln); y -= 5.5 * mm


def pdf_doscol(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFillColor(colors.HexColor("#f4a261")); c.rect(20 * mm, H - 45 * mm, W - 40 * mm, 25 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black); c.setFont("Helvetica-Bold", 16); c.drawString(25 * mm, H - 32 * mm, en)
    c.setFont("Helvetica", 9); c.drawString(25 * mm, H - 39 * mm, f"CIF {enif}  |  {eadr}")
    c.setFont("Helvetica-Bold", 9)
    c.drawString(25 * mm, H - 58 * mm, "DADES DE LA FACTURA"); c.drawString(110 * mm, H - 58 * mm, "DESTINATARI")
    c.setFont("Helvetica", 9)
    for i, t in enumerate([f"Número: {f['numero']}", f"Data: {data_es(f['data'])}", "Forma de pagament: targeta"]):
        c.drawString(25 * mm, H - (64 + 5 * i) * mm, t)
    for i, t in enumerate([rn, f"NIF: {rnif}", radr]):
        c.drawString(110 * mm, H - (64 + 5 * i) * mm, t)
    y = H - 95 * mm
    data = [("Concepte", "Base", f"IVA {int(Decimal(f['tipus_iva']))}%", "Total")]
    data.append((f["concepte"][:40], eur(f["base_imposable"]), eur(f["quota_iva"]), eur(f["total"])))
    xs = [25, 120, 150, 180]
    for r, row in enumerate(data):
        c.setFont("Helvetica-Bold" if r == 0 else "Helvetica", 9)
        for j, t in enumerate(row):
            (c.drawString if j == 0 else c.drawRightString)((xs[j] + (0 if j == 0 else 8)) * mm, y, t)
        y -= 7 * mm
    c.setFont("Helvetica-Bold", 12); c.drawRightString(188 * mm, y - 10 * mm, f"TOTAL FACTURA: {eur(f['total'])}")


PDF_TEMPLATES = {"laia": pdf_laia, "classica": pdf_classica, "moderna": pdf_moderna, "minimal": pdf_minimal, "doscol": pdf_doscol}


def font(size, bold=False):
    for p in ["/System/Library/Fonts/Supplemental/Courier New Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Courier New.ttf",
              "/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def tiquet(f) -> Image.Image:
    """Tiquet de caixa (factura simplificada): sense dades del destinatari."""
    (en, enif, eadr), _ = emissor_receptor(f)
    W, H = 520, 900
    im = Image.new("RGB", (W, H), (250, 248, 240)); dr = ImageDraw.Draw(im)
    y = 30
    for t, sz, b in [(en.upper(), 26, True), (eadr.split("·")[0].strip(), 18, False), (f"NIF {enif}", 18, False), ("", 10, False),
                     ("FACTURA SIMPLIFICADA", 22, True), (f"Núm. {f['numero']}", 18, False), (f"{data_es(f['data'])}  09:14", 18, False)]:
        w = dr.textlength(t, font=font(sz, b)); dr.text(((W - w) / 2, y), t, fill=(30, 30, 30), font=font(sz, b)); y += sz + 10
    y += 10; dr.text((30, y), "-" * 38, fill=(60, 60, 60), font=font(18)); y += 30
    total = Decimal(f["total"])
    for left, right in [("1 x Cafè amb llet", "2,60"), ("1 x Entrepà truita", "6,90"), ("1 x Suc taronja", "2,60")]:
        dr.text((30, y), left, fill=(30, 30, 30), font=font(20)); dr.text((W - 30 - dr.textlength(right, font=font(20)), y), right, fill=(30, 30, 30), font=font(20)); y += 34
    dr.text((30, y), "-" * 38, fill=(60, 60, 60), font=font(18)); y += 34
    for left, right in [("Base imposable", eur(f["base_imposable"])), (f"IVA {int(Decimal(f['tipus_iva']))} %", eur(f["quota_iva"])), ("TOTAL", eur(total))]:
        fb = font(24, True) if left == "TOTAL" else font(20)
        dr.text((30, y), left, fill=(30, 30, 30), font=fb); dr.text((W - 30 - dr.textlength(right, font=fb), y), right, fill=(30, 30, 30), font=fb); y += 38
    y += 20
    for t in ["Pagat amb targeta", "IVA inclòs", "Gràcies per la seva visita!"]:
        w = dr.textlength(t, font=font(18)); dr.text(((W - w) / 2, y), t, fill=(60, 60, 60), font=font(18)); y += 28
    return im


def fotografia(im: Image.Image, seed: int, angle: float) -> Image.Image:
    """Simula una foto feta amb el mòbil: fons de taula, una mica girada, ombra, soroll i desenfocament lleu."""
    rnd = random.Random(seed)
    W, H = int(im.width * 1.35), int(im.height * 1.25)
    bg = Image.new("RGB", (W, H), (120, 98, 78))
    noise = Image.effect_noise((W, H), 18).convert("RGB")
    bg = Image.blend(bg, noise, 0.15)
    rot = im.rotate(angle, expand=True, fillcolor=(120, 98, 78))
    shadow = Image.new("RGBA", rot.size, (0, 0, 0, 90))
    x, y = (W - rot.width) // 2, (H - rot.height) // 2
    bg.paste((40, 30, 20), (x + 12, y + 14, x + rot.width + 12, y + rot.height + 14), mask=shadow.split()[3])
    bg.paste(rot, (x, y))
    # llum irregular
    grad = Image.linear_gradient("L").resize((W, H)).rotate(rnd.choice([30, 120, 210]))
    bg = Image.composite(bg, Image.blend(bg, Image.new("RGB", (W, H), (255, 250, 235)), 0.25), grad)
    return bg.filter(ImageFilter.GaussianBlur(0.8))


def render_pdf_to_image(pdf: Path) -> Image.Image:
    import pypdfium2 as pdfium
    page = pdfium.PdfDocument(str(pdf))[0]
    return page.render(scale=1.6).to_pil().convert("RGB")


def expected_results(factures: list[dict]) -> dict:
    """Resultat esperat calculat a part, amb sumes directes (no fa servir el motor de tax/)."""
    em = [f for f in factures if f["tipus"] == "emesa"]
    re_ = [f for f in factures if f["tipus"] == "rebuda"]
    meritat = {t: {"base": sum(Decimal(f["base_imposable"]) for f in em if Decimal(f["tipus_iva"]) == t),
                   "quota": sum(Decimal(f["quota_iva"]) for f in em if Decimal(f["tipus_iva"]) == t)} for t in (Decimal("4.00"), Decimal("10.00"), Decimal("21.00"))}
    total_meritat = sum(v["quota"] for v in meritat.values())
    ded = [f for f in re_ if f["deduible_iva"]]
    base_ded = sum(Decimal(f["base_imposable"]) for f in ded)
    quota_ded = sum(Decimal(f["quota_iva"]) for f in ded)
    r303 = total_meritat - quota_ded
    ingressos = sum(Decimal(f["base_imposable"]) for f in em)
    despeses = Decimal("0")
    atencions = Decimal("0")
    for f in re_:
        if not f["deduible"]:
            continue
        imp = Decimal(f["base_imposable"]) + (Decimal("0") if f["deduible_iva"] else Decimal(f["quota_iva"]))
        if f["categoria"] == "atencions_clients":
            atencions += imp
        else:
            despeses += imp
    despeses += min(atencions, m(ingressos / 100))
    rendiment = ingressos - despeses
    c04 = m(max(rendiment, Decimal("0")) * Decimal("0.20"))
    retencions = sum(Decimal(f["import_retencio"]) for f in em)
    c07 = c04 - retencions
    return {
        "303": {"01": str(m(meritat[Decimal("4.00")]["base"])), "03": str(m(meritat[Decimal("4.00")]["quota"])),
                "04": str(m(meritat[Decimal("10.00")]["base"])), "06": str(m(meritat[Decimal("10.00")]["quota"])),
                "07": str(m(meritat[Decimal("21.00")]["base"])), "09": str(m(meritat[Decimal("21.00")]["quota"])),
                "27": str(m(total_meritat)), "28": str(m(base_ded)), "29": str(m(quota_ded)), "45": str(m(quota_ded)),
                "46": str(m(r303)), "64": str(m(r303)), "66": str(m(r303)), "69": str(m(r303)), "71": str(m(r303))},
        "130": {"01": str(m(ingressos)), "02": str(m(despeses)), "03": str(m(rendiment)), "04": str(c04), "05": "0.00",
                "06": str(m(retencions)), "07": str(m(c07)), "19": str(m(c07))},
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for p in OUT.iterdir():
        p.unlink()
    factures = []
    for i, row in enumerate(F):
        f = factura_dict(row)
        tpl, fmt = row[10], row[12]
        pdf_path = OUT / f"{row[0]}.pdf"
        if tpl == "tiquet":
            im = fotografia(tiquet(f), seed=i, angle=-4.0)
            im.save(OUT / f["fitxer"], quality=82)
        else:
            c = canvas.Canvas(str(pdf_path), pagesize=A4)
            c.setTitle(f"Factura {f['numero']}")
            PDF_TEMPLATES[tpl](c, f)
            c.showPage(); c.save()
            if fmt == "foto":
                im = fotografia(render_pdf_to_image(pdf_path), seed=i, angle=2.5)
                im.save(OUT / f["fitxer"], quality=80)
                pdf_path.unlink()
        f.pop("adreca_contrapart")
        factures.append(f)
    expected = {
        "client": {k: CLIENT[k] for k in ("nom", "nif", "activitat")},
        "any": ANY, "trimestre": TRIMESTRE,
        "factures": factures,
        "resultats": expected_results(factures),
        "nota": "Resultats calculats amb sumes directes a fake_data/generate.py, independents del motor de tax/.",
    }
    EXPECTED.write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(factures)} factures a {OUT}")
    print(json.dumps(expected["resultats"], indent=1))


if __name__ == "__main__":
    sys.exit(main())
