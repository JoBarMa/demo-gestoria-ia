"""Genera 4 autònoms inventats i les seves factures de 2025 i 2026 (PDF i fotos simulades), i `expected.json` amb les
dades exactes de cada factura i el resultat esperat del 303 i el 130 de cada trimestre.

- 2025 1T … 2026 3T: es carreguen a l'app ja llegides (dades exactes).
- 2026 4T (octubre i novembre): queden només en PDF/foto, per pujar-les a la demo i que la IA les llegeixi en directe.
  Inclouen trampes: una factura duplicada i un tiquet fotografiat.
- La Laia, 1r trimestre de 2026: la llista feta a mà de sempre (la fan servir els tests).

Tot és fictici: noms inventats i NIF/CIF vàlids de format (dígit de control correcte) però inexistents.

    python fake_data/generate.py   -> data/demo_invoices/<usuari>/<període>/*.pdf|*.jpg + fake_data/expected.json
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

PERIODES_CARREGATS = [(2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1), (2026, 2), (2026, 3)]
PERIODE_PUJAR = (2026, 4)          # es genera fins al 30 de novembre
FI_PUJAR = "2026-11-30"


def m(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eur(x) -> str:
    s = f"{m(x):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def data_es(iso: str) -> str:
    y, mo, dd = iso.split("-")
    return f"{dd}/{mo}/{y}"


# ---------- NIF i CIF inventats amb el dígit de control correcte ----------
def dni(n: int) -> str:
    return f"{n:08d}{'TRWAGMYFPDXBNJZSQVHLCKE'[n % 23]}"


def cif(lletra: str, num7: str) -> str:
    d = [int(c) for c in num7]
    a = sum(d[1::2]); b = sum(sum(divmod(x * 2, 10)) for x in d[0::2])
    return f"{lletra}{num7}{(10 - (a + b) % 10) % 10}"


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



# Més contraparts per als altres autònoms (i per a la Laia la resta de trimestres)
CLIENTS.update({
    "agencia": ("Agència Digital Imaginària SL", cif("B", "9000006"), "Carrer dels Píxels, 18 · 08013 Barcelona"),
    "clinica": ("Clínica Fictícia SL", cif("B", "9000007"), "Avinguda de la Salut, 50 · 08036 Barcelona"),
    "hotel": ("Hotel Imaginari SL", cif("B", "9000008"), "Passeig Marítim Inventat, 1 · 08860 Castelldefels"),
    "traduccions": ("Traduccions Inventades SL", cif("B", "9000009"), "Carrer de les Llengües, 9 · 08010 Barcelona"),
    "museu": ("Fundació Museu de Prova", cif("G", "9000010"), "Plaça de l'Art Fictici, 2 · 08001 Barcelona"),
    "boda1": ("Anna Casals Exemple", dni(22334455), "Carrer del Sí, 4 · 08025 Barcelona"),
    "boda2": ("Jordi Mas Prova", dni(33445566), "Carrer de les Aliances, 11 · 17002 Girona"),
    "boda3": ("Clara Roig Inventada", dni(44556677), "Carrer del Ram, 7 · 08720 Vilafranca"),
    "particular2": ("Elena Font Demo", dni(55667788), "Carrer de la Prova, 3 · 08029 Barcelona"),
})
PROV.update({
    "coworking": ("Coworking Imaginari SL", cif("B", "9100013"), "Carrer del Treball, 40 · 08005 Barcelona"),
    "hosting": ("Servidors Ficticis SL", cif("B", "9100014"), "Carrer del Núvol, 21 · 46001 València"),
    "formacio": ("Acadèmia Inventada SL", cif("B", "9100015"), "Carrer de l'Aprenentatge, 6 · 08006 Barcelona"),
    "tren": ("Ferrocarrils de Mentida SA", cif("A", "9100016"), "Estació Imaginària, s/n · 08014 Barcelona"),
    "laboratori": ("Laboratori Fotogràfic Fictici SL", cif("B", "9100017"), "Carrer de la Llum, 15 · 08012 Barcelona"),
    "estudi": ("Estudi de Lloguer Inventat SL", cif("B", "9100018"), "Carrer del Flaix, 3 · 08018 Barcelona"),
    "tradsoft": ("Eines de Traducció Demo SL", cif("B", "9100019"), "Carrer dels Glossaris, 12 · 28010 Madrid"),
    "publicitat": ("Anuncis Ficticis SL", cif("B", "9100020"), "Carrer del Clic, 8 · 08011 Barcelona"),
})

# ---------- els 5 autònoms (4 amb historial i un de nou) ----------
# ret: retenció d'IRPF que els seus clients empresa els practiquen (0 = activitat empresarial, sense retenció)
AUTONOMS = [
    {"usuari": "laia", "nom": "Laia Ferrer Inventada", "nif": "12345678Z", "color": "#1d3557",
     "activitat": "Disseny gràfic (epígraf IAE 399, professionals)", "ret": 15,
     "adreca": "Carrer de la Imaginació, 12, 3r 2a · 08012 Barcelona", "email": "hola@laiaferrer.example",
     "iban": "ES00 0000 0000 0000 0000 0000",
     "clients": ["cafes", "editorial", "festival", "botiga", "startup", "particular"], "ingres": (600, 3200), "n_ingressos": (4, 7),
     "concepte": ["Identitat visual", "Disseny de cartells", "Maquetació de catàleg", "Disseny de packaging", "Il·lustracions per a xarxes",
                  "Disseny de cobertes", "Manual de marca", "Disseny de fulletons"],
     "fixes": [("lloguer", "lloguer", "600.00", 21, 19, "Lloguer del despatx", "classica", "mensual"),
               ("pixelsoft", "programari", "62.00", 21, 0, "Subscripció Pixelsoft Studio", "moderna", "mensual"),
               ("telecom", "telefonia_internet", "41.32", 21, 0, "Fibra i mòbil", "moderna", "mensual"),
               ("nuvol", "programari", "36.00", 21, 0, "Núvol Ofimàtic Pro (trimestral)", "minimal", "trimestral"),
               ("assessors", "assessoria", "270.00", 21, 0, "Assessorament fiscal i comptable", "minimal", "trimestral")],
     "variables": [("papereria", "material_oficina", (40, 120), 21, "Material d'oficina", "classica"),
                   ("tinta", "material_oficina", (80, 200), 21, "Paper i proves d'impressió", "doscol"),
                   ("llibreria", "formacio_llibres", (20, 45), 4, "Llibre de disseny", "doscol"),
                   ("restaurant", "atencions_clients", (45, 90), 10, "Dinar de treball amb client", "classica")]},
    {"usuari": "marc", "nom": "Marc Soler Fictici", "nif": dni(23456789), "color": "#2a9d8f",
     "activitat": "Programació informàtica (epígraf IAE 763, professionals)", "ret": 15,
     "adreca": "Carrer del Codi, 8, 1r · 08018 Barcelona", "email": "marc@solerdev.example", "iban": "ES00 0000 0000 0000 0000 0001",
     "clients": ["startup", "botiga", "agencia", "clinica"], "ingres": (1800, 6000), "n_ingressos": (2, 4),
     "concepte": ["Desenvolupament de botiga en línia", "Manteniment de l'aplicació", "Integració de pagaments", "Panell d'administració",
                  "Migració de servidors", "Aplicació mòbil (fase)", "Auditoria de rendiment"],
     "fixes": [("coworking", "lloguer", "180.00", 21, 0, "Quota de coworking", "moderna", "mensual"),
               ("hosting", "programari", "24.90", 21, 0, "Servidor virtual i dominis", "minimal", "mensual"),
               ("telecom", "telefonia_internet", "35.54", 21, 0, "Mòbil i dades", "moderna", "mensual"),
               ("assessors", "assessoria", "240.00", 21, 0, "Assessorament fiscal i comptable", "minimal", "trimestral")],
     "variables": [("tecno", "equips_informatics", (60, 290), 21, "Material informàtic", "minimal"),
                   ("formacio", "formacio_llibres", (90, 250), 21, "Curs en línia", "classica"),
                   ("tren", "transport", (25, 80), 10, "Bitllet de tren (reunió amb client)", "moderna"),
                   ("restaurant", "atencions_clients", (40, 80), 10, "Dinar de treball amb client", "classica")]},
    {"usuari": "nuria", "nom": "Núria Puig Imaginària", "nif": dni(34567890), "color": "#9b2226",
     "activitat": "Fotografia (epígraf IAE 973.1, activitat empresarial: sense retenció)", "ret": 0,
     "adreca": "Carrer del Diafragma, 21, baixos · 08012 Barcelona", "email": "estudi@nuriapuig.example", "iban": "ES00 0000 0000 0000 0000 0002",
     "clients": ["editorial", "festival", "hotel", "museu", "boda1", "boda2", "boda3"], "ingres": (450, 2400), "n_ingressos": (3, 6),
     "concepte": ["Reportatge fotogràfic", "Fotografia de producte", "Reportatge de casament", "Sessió de retrat", "Fotografia d'interiors",
                  "Cobertura d'esdeveniment"],
     "fixes": [("pixelsoft", "programari", "24.19", 21, 0, "Subscripció Pixelsoft Foto", "moderna", "mensual"),
               ("telecom", "telefonia_internet", "41.32", 21, 0, "Fibra i mòbil", "moderna", "mensual"),
               ("assessors", "assessoria", "210.00", 21, 0, "Assessorament fiscal i comptable", "minimal", "trimestral")],
     "variables": [("laboratori", "material_oficina", (60, 260), 21, "Còpies i ampliacions", "doscol"),
                   ("estudi", "lloguer", (120, 300), 21, "Lloguer d'estudi per a una sessió", "classica"),
                   ("tren", "transport", (20, 70), 10, "Bitllet de tren (sessió fora)", "moderna"),
                   ("publicitat", "publicitat", (50, 150), 21, "Anuncis a xarxes socials", "minimal")]},
    {"usuari": "pau", "nom": "Pau Vidal Exemple", "nif": dni(45678901), "color": "#e76f51",
     "activitat": "Traducció (epígraf IAE 774, professionals; alta el gener de 2025, retenció del 7 %)", "ret": 7,
     "adreca": "Carrer dels Diccionaris, 5, 2n 1a · 17001 Girona", "email": "pau@vidaltraduccions.example", "iban": "ES00 0000 0000 0000 0000 0003",
     "clients": ["editorial", "traduccions", "startup", "museu", "particular2"], "ingres": (300, 1900), "n_ingressos": (3, 6),
     "concepte": ["Traducció de novel·la (lliurament)", "Traducció de web", "Traducció jurada", "Revisió de traducció", "Subtitulació",
                  "Traducció de catàleg"],
     "fixes": [("tradsoft", "programari", "29.00", 21, 0, "Llicència d'eina de traducció", "moderna", "mensual"),
               ("telecom", "telefonia_internet", "29.75", 21, 0, "Fibra", "moderna", "mensual"),
               ("assessors", "assessoria", "180.00", 21, 0, "Assessorament fiscal i comptable", "minimal", "trimestral")],
     "variables": [("llibreria", "formacio_llibres", (25, 90), 4, "Diccionari especialitzat", "doscol"),
                   ("formacio", "formacio_llibres", (60, 180), 21, "Curs de traducció", "classica"),
                   ("tren", "transport", (15, 50), 10, "Bitllet de tren", "moderna")]},
    # client nou: alta l'octubre de 2026, encara sense cap factura carregada (per pujar-les totes en directe a la demo)
    {"usuari": "jordi", "nom": "Jordi Roca Demostració", "nif": dni(56789012), "color": "#6a4c93", "alta": (2026, 4),
     "activitat": "Consultoria de màrqueting (epígraf IAE 751, professionals; alta l'octubre de 2026)", "ret": 15,
     "adreca": "Carrer de les Campanyes, 30, 4t 1a · 08007 Barcelona", "email": "jordi@rocamarqueting.example",
     "iban": "ES00 0000 0000 0000 0000 0004",
     "clients": ["startup", "botiga", "hotel", "clinica"], "ingres": (900, 3500), "n_ingressos": (3, 5),
     "concepte": ["Pla de màrqueting digital", "Gestió de xarxes socials", "Campanya de llançament", "Auditoria de marca",
                  "Estratègia de continguts"],
     "fixes": [("coworking", "lloguer", "180.00", 21, 0, "Quota de coworking", "moderna", "mensual"),
               ("telecom", "telefonia_internet", "35.54", 21, 0, "Mòbil i dades", "moderna", "mensual"),
               ("assessors", "assessoria", "240.00", 21, 0, "Assessorament fiscal i comptable", "minimal", "trimestral")],
     "variables": [("publicitat", "publicitat", (80, 300), 21, "Anuncis a xarxes socials", "minimal"),
                   ("tren", "transport", (25, 80), 10, "Bitllet de tren (reunió amb client)", "moderna"),
                   ("restaurant", "atencions_clients", (40, 80), 10, "Dinar de treball amb client", "classica"),
                   ("formacio", "formacio_llibres", (90, 250), 21, "Curs en línia", "classica")]},
]

# Primers trimestres amb una despesa grossa que deixa el 303 negatiu: el que sobra es compensa al trimestre següent.
EXTRES = {
    ("nuria", 2025, 1): [("formacio", "formacio_llibres", "1450.00", 21, 0, "Curs intensiu de fotografia professional", "classica")],
    ("pau", 2025, 1): [("formacio", "formacio_llibres", "980.00", 21, 0, "Màster en traducció editorial (matrícula)", "classica"),
                       ("tradsoft", "programari", "480.00", 21, 0, "Llicència anual d'eina de memòries de traducció", "moderna")],
}


def mesos(trimestre: int) -> list[int]:
    return [3 * trimestre - 2, 3 * trimestre - 1, 3 * trimestre]


def genera_periode(a: dict, any_: int, trim: int, rnd: random.Random, seq: dict) -> list[dict]:
    """Factures (diccionaris) d'un autònom en un trimestre. Les dates de 2026 4T no passen del 30 de novembre."""
    out = []
    pujar = (any_, trim) == PERIODE_PUJAR
    ms = [mm_ for mm_ in mesos(trim) if not (pujar and mm_ == 12)]
    if a["usuari"] == "pau" and any_ == 2025 and trim == 1:
        ms = [2, 3]   # alta al febrer

    def dia(mes, lo=1, hi=28):
        return f"{any_}-{mes:02d}-{rnd.randint(lo, hi):02d}"

    # ingressos
    n = rnd.randint(*a["n_ingressos"]) - (1 if pujar else 0)
    inici_fluix = (a["usuari"], any_, trim) in EXTRES     # primer trimestre: pocs encàrrecs i una despesa grossa
    if inici_fluix:
        n = 1
    dates = sorted(dia(rnd.choice(ms)) for _ in range(max(n, 1)))
    for d in dates:
        who = rnd.choice(a["clients"])
        particular = CLIENTS[who][1][0].isdigit()
        base = Decimal(rnd.randrange(a["ingres"][0], a["ingres"][1], 25))
        if particular:
            base = min(base, Decimal("1600"))
        if inici_fluix:
            base = Decimal(a["ingres"][0])
        seq[any_] = seq.get(any_, 0) + 1
        out.append(dict(tipus="emesa", who=who, numero=f"F{any_}-{seq[any_]:03d}", data=d, concepte=rnd.choice(a["concepte"]),
                        categoria="serveis_professionals", base=str(base), iva=21, ret=0 if particular else a["ret"],
                        tpl="laia", simpl=False, fmt="pdf"))
    # despeses fixes
    for who, cat, base, iva, ret, concepte, tpl, freq in a["fixes"]:
        for k, mes in enumerate(ms):
            if freq == "trimestral" and k != len(ms) - 1:
                continue
            nom_mes = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"][mes - 1]
            pref = PROV[who][0].split()[0][:2].upper()
            out.append(dict(tipus="rebuda", who=who, numero=f"{pref}-{any_ % 100}{mes:02d}-{rnd.randint(100, 999)}",
                            data=f"{any_}-{mes:02d}-{(2 if freq == 'mensual' else 25):02d}",
                            concepte=f"{concepte} · {nom_mes} {any_}" if freq == "mensual" else f"{concepte} · {trim}r trimestre {any_}",
                            categoria=cat, base=base, iva=iva, ret=ret, tpl=tpl, simpl=False, fmt="pdf"))
    # despeses variables
    for who, cat, (lo, hi), iva, concepte, tpl in a["variables"]:
        if rnd.random() < 0.55:
            base = Decimal(rnd.randrange(lo * 100, hi * 100)) / 100
            pref = PROV[who][0].split()[0][:3].upper()
            out.append(dict(tipus="rebuda", who=who, numero=f"{pref}/{any_}/{rnd.randint(1000, 9999)}", data=dia(rnd.choice(ms)),
                            concepte=concepte, categoria=cat, base=str(base), iva=iva, ret=0, tpl=tpl, simpl=False, fmt="pdf"))
    for who, cat, base, iva, ret, concepte, tpl in EXTRES.get((a["usuari"], any_, trim), []):
        out.append(dict(tipus="rebuda", who=who, numero=f"EX-{any_}-{rnd.randint(100, 999)}", data=dia(ms[0], 10, 20),
                        concepte=concepte, categoria=cat, base=base, iva=iva, ret=ret, tpl=tpl, simpl=False, fmt="pdf"))
    # un tiquet d'esmorzar fotografiat (no deduïble) un trimestre de cada dos, i sempre al trimestre per pujar
    if pujar or rnd.random() < 0.5:
        out.append(dict(tipus="rebuda", who="cafeteria", numero=f"T-{rnd.randint(1000, 9999)}", data=dia(rnd.choice(ms)),
                        concepte="Esmorzar", categoria="dietes", base=str(Decimal(rnd.randrange(800, 1400)) / 100), iva=10, ret=0,
                        tpl="tiquet", simpl=True, fmt="foto"))
    # una factura de telefonia fotografiada amb el mòbil, de tant en tant
    tel = [f for f in out if f["who"] == "telecom"]
    if tel and rnd.random() < 0.4:
        tel[-1]["fmt"] = "foto"
    return out


def factura_dict(f: dict, owner: dict, fid: str, periode: str) -> dict:
    nom, nif, adr = (CLIENTS if f["tipus"] == "emesa" else PROV)[f["who"]]
    base = m(f["base"])
    quota = m(base * f["iva"] / 100)
    retencio = m(base * f["ret"] / 100)
    no_iva = f["categoria"] in ("atencions_clients", "dietes") or f["simpl"]
    no_irpf = f["categoria"] == "dietes" or f["simpl"]
    return {
        "fitxer": f"{periode}_{fid}.{'jpg' if f['fmt'] == 'foto' else 'pdf'}", "tipus": f["tipus"], "numero": f["numero"], "data": f["data"],
        "nif_contrapart": nif, "nom_contrapart": nom, "adreca_contrapart": adr, "concepte": f["concepte"], "categoria": f["categoria"],
        "base_imposable": str(base), "tipus_iva": str(m(f["iva"])), "quota_iva": str(quota),
        "tipus_retencio": str(m(f["ret"])), "import_retencio": str(retencio), "total": str(base + quota - retencio),
        "es_simplificada": f["simpl"],
        "deduible_iva": f["tipus"] == "emesa" or not no_iva, "deduible": f["tipus"] == "emesa" or not no_irpf,
        "_owner": owner, "_tpl": f["tpl"], "_fmt": f["fmt"],
    }


def laia_1t_2026(owner: dict) -> list[dict]:
    """La llista feta a mà (F) amb el mateix format que genera_periode."""
    out = []
    for fid, tipus, who, num, data, concepte, cat, base, iva, ret, tpl, simpl, fmt in F:
        f = factura_dict(dict(tipus=tipus, who=who, numero=num, data=data, concepte=concepte, categoria=cat, base=base, iva=iva,
                              ret=ret, tpl=tpl, simpl=simpl, fmt=fmt), owner, fid, "2026-1T")
        f["deduible_iva"], f["deduible"] = fid not in NO_DEDUIBLE_IVA, fid not in NO_DEDUIBLE_IRPF
        out.append(f)
    return out


# ---------- dibuix de les factures en PDF ----------
def emissor_receptor(f):
    o = f["_owner"]
    if f["tipus"] == "emesa":
        return (o["nom"], o["nif"], o["adreca"]), (f["nom_contrapart"], f["nif_contrapart"], f["adreca_contrapart"])
    return (f["nom_contrapart"], f["nif_contrapart"], f["adreca_contrapart"]), (o["nom"], o["nif"], o["adreca"])


def imports(f):
    rows = [("Base imposable", eur(f["base_imposable"])), (f"IVA {int(Decimal(f['tipus_iva']))} %", eur(f["quota_iva"]))]
    if Decimal(f["import_retencio"]):
        rows.append((f"Retenció IRPF {int(Decimal(f['tipus_retencio']))} %", "−" + eur(f["import_retencio"])))
    rows.append(("TOTAL", eur(f["total"])))
    return rows


def pdf_laia(c, f):
    (en, enif, eadr), (rn, rnif, radr) = emissor_receptor(f)
    W, H = A4
    c.setFillColor(colors.HexColor(f["_owner"]["color"])); c.rect(0, H - 38 * mm, W, 38 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 22); c.drawString(20 * mm, H - 20 * mm, en.upper())
    c.setFont("Helvetica", 9); c.drawString(20 * mm, H - 27 * mm, f"NIF {enif} · {eadr}"); c.drawString(20 * mm, H - 32 * mm, f["_owner"]["email"])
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
    c.drawString(20 * mm, 30 * mm, f"Pagament per transferència a {f['_owner']['iban']} · venciment 30 dies")
    if not Decimal(f["import_retencio"]):
        c.drawString(20 * mm, 25 * mm, "Factura sense retenció d'IRPF." if f["_owner"]["ret"] == 0 else "Client particular: sense retenció d'IRPF.")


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
    cafe = Decimal("2.60")
    linies = [("1 x Cafè amb llet", eur(cafe)[:-2]), ("1 x Entrepà i suc", eur(total - cafe)[:-2])]   # sumen el total
    for left, right in linies:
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


def resultats_trimestre(fq: list[dict], acumulades: list[dict], quotes_a_compensar: Decimal, pagaments_anteriors: Decimal) -> dict:
    """Resultat esperat d'un trimestre, calculat a part amb sumes directes (no fa servir el motor de tax/)."""
    em = [f for f in fq if f["tipus"] == "emesa"]
    re_ = [f for f in fq if f["tipus"] == "rebuda"]
    meritat = {t: {"base": sum((Decimal(f["base_imposable"]) for f in em if Decimal(f["tipus_iva"]) == t), Decimal(0)),
                   "quota": sum((Decimal(f["quota_iva"]) for f in em if Decimal(f["tipus_iva"]) == t), Decimal(0))}
               for t in (Decimal("4.00"), Decimal("10.00"), Decimal("21.00"))}
    total_meritat = sum(v["quota"] for v in meritat.values())
    ded = [f for f in re_ if f["deduible_iva"] and Decimal(f["quota_iva"]) != 0]
    base_ded = sum((Decimal(f["base_imposable"]) for f in ded), Decimal(0))
    quota_ded = sum((Decimal(f["quota_iva"]) for f in ded), Decimal(0))
    r46 = total_meritat - quota_ded
    aplicades = min(quotes_a_compensar, max(r46, Decimal(0)))
    r69 = r46 - aplicades
    # 130: acumulat des de l'1 de gener
    ema = [f for f in acumulades if f["tipus"] == "emesa"]
    ingressos = sum((Decimal(f["base_imposable"]) for f in ema), Decimal(0))
    despeses, atencions = Decimal(0), Decimal(0)
    for f in acumulades:
        if f["tipus"] != "rebuda" or not f["deduible"]:
            continue
        imp = Decimal(f["base_imposable"]) + (Decimal(0) if f["deduible_iva"] else Decimal(f["quota_iva"]))
        if f["categoria"] == "atencions_clients":
            atencions += imp
        else:
            despeses += imp
    despeses += min(atencions, m(ingressos / 100))
    rendiment = ingressos - despeses
    c04 = m(max(rendiment, Decimal(0)) * Decimal("0.20"))
    retencions = sum((Decimal(f["import_retencio"]) for f in ema), Decimal(0))
    c07 = c04 - pagaments_anteriors - retencions
    return {
        "303": {"01": str(m(meritat[Decimal("4.00")]["base"])), "03": str(m(meritat[Decimal("4.00")]["quota"])),
                "04": str(m(meritat[Decimal("10.00")]["base"])), "06": str(m(meritat[Decimal("10.00")]["quota"])),
                "07": str(m(meritat[Decimal("21.00")]["base"])), "09": str(m(meritat[Decimal("21.00")]["quota"])),
                "27": str(m(total_meritat)), "28": str(m(base_ded)), "29": str(m(quota_ded)), "45": str(m(quota_ded)),
                "46": str(m(r46)), "64": str(m(r46)), "66": str(m(r46)), "110": str(m(quotes_a_compensar)), "78": str(m(aplicades)),
                "87": str(m(quotes_a_compensar - aplicades)), "69": str(m(r69)), "71": str(m(r69))},
        "130": {"01": str(m(ingressos)), "02": str(m(despeses)), "03": str(m(rendiment)), "04": str(c04), "05": str(m(pagaments_anteriors)),
                "06": str(m(retencions)), "07": str(m(c07)), "19": str(m(c07))},
    }


def dibuixa(f: dict, dest: Path, seed: int) -> None:
    tpl, fmt = f["_tpl"], f["_fmt"]
    if tpl == "tiquet":
        fotografia(tiquet(f), seed=seed, angle=-4.0).save(dest, quality=70)
        return
    pdf_path = dest.with_suffix(".pdf")
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    c.setTitle(f"Factura {f['numero']}")
    PDF_TEMPLATES[tpl](c, f)
    c.showPage(); c.save()
    if fmt == "foto":
        fotografia(render_pdf_to_image(pdf_path), seed=seed, angle=2.5).save(dest, quality=70)
        pdf_path.unlink()


def main():
    import shutil
    if OUT.exists():
        shutil.rmtree(OUT)
    totes = {"clients": [], "periodes_carregats": [f"{a}-{t}" for a, t in PERIODES_CARREGATS],
             "periode_per_pujar": f"{PERIODE_PUJAR[0]}-{PERIODE_PUJAR[1]}",
             "nota": "Resultats calculats amb sumes directes a fake_data/generate.py, independents del motor de tax/. "
                     "Les quotes a compensar del 303 s'arrosseguen d'un trimestre al següent (també d'un any a l'altre); "
                     "la casella 05 del 130 és la suma dels 07 positius dels trimestres anteriors del mateix any."}
    n_fitxers = 0
    for a in AUTONOMS:
        rnd = random.Random(f"demo-{a['usuari']}")
        seq: dict = {}
        factures, resultats = [], {}
        pendent_303 = Decimal(0)
        for any_, trim in [p for p in PERIODES_CARREGATS + [PERIODE_PUJAR] if p >= a.get("alta", (0, 0))]:
            periode = f"{any_}-{trim}T"
            if (a["usuari"], any_, trim) == ("laia", 2026, 1):
                fq = laia_1t_2026(a)
                seq[2026] = 7
            else:
                fq = [factura_dict(f, a, f"{'E' if f['tipus'] == 'emesa' else 'R'}{i + 1:02d}", periode)
                      for i, f in enumerate(genera_periode(a, any_, trim, rnd, seq))]
            carregada = (any_, trim) != PERIODE_PUJAR
            dir_ = OUT / a["usuari"] / periode
            dir_.mkdir(parents=True, exist_ok=True)
            for i, f in enumerate(fq):
                dibuixa(f, dir_ / f["fitxer"], seed=n_fitxers)
                n_fitxers += 1
            if not carregada:
                # trampa: el client reenvia una factura que ja havia enviat (amb un altre nom de fitxer)
                dup = next(f for f in fq if f["tipus"] == "rebuda" and f["_fmt"] == "pdf")
                shutil.copy(dir_ / dup["fitxer"], dir_ / f"{periode}_reenviada_{dup['fitxer'].split('_', 1)[1]}")
                n_fitxers += 1
            # resultat esperat
            acumulades = [f for f in factures if f["data"][:4] == str(any_)] + fq
            c05 = sum((max(Decimal(resultats[f"{any_}-{t}"]["130"]["07"]), Decimal(0)) for t in range(1, trim)
                       if f"{any_}-{t}" in resultats), Decimal(0))
            r = resultats_trimestre(fq, acumulades, pendent_303, c05)
            resultats[f"{any_}-{trim}"] = r
            pendent_303 = Decimal(r["303"]["87"]) + max(-Decimal(r["303"]["71"]), Decimal(0))
            for f in fq:
                f["periode"] = f"{any_}-{trim}"
                f["carregada"] = carregada
            factures += fq
        for f in factures:
            for k in ("_owner", "_tpl", "_fmt", "adreca_contrapart"):
                f.pop(k, None)
        totes["clients"].append({**{k: a[k] for k in ("usuari", "nom", "nif", "activitat", "adreca")}, "factures": factures, "resultats": resultats})
    EXPECTED.write_text(json.dumps(totes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{n_fitxers} fitxers a {OUT}")
    for c in totes["clients"]:
        print(c["usuari"], len(c["factures"]), "factures ·",
              " ".join(f"{k}: 303 {v['303']['71']} / 130 {v['130']['19']}" for k, v in c["resultats"].items()))


if __name__ == "__main__":
    sys.exit(main())
