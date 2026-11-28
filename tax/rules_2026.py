"""Paràmetres fiscals de 2026. Cada any té el seu fitxer (rules_2027.py, ...).

Tot el que és dubtós porta "A VALIDAR" i està llistat al README, secció «Supòsits fiscals a validar».
"""
from decimal import Decimal

ANY = 2026

# ---------- IVA ----------
TIPUS_IVA = (Decimal("21"), Decimal("10"), Decimal("4"))   # general, reduït, superreduït

# ---------- IRPF: model 130 (estimació directa) ----------
PERCENTATGE_130 = Decimal("20")          # art. 110.1.a RIRPF: 20 % del rendiment net acumulat
# Minoració art. 110.3.c RIRPF segons el rendiment net de l'any ANTERIOR. A VALIDAR (cal la dada real del client).
# Per a la demo suposem rendiment net de 2025 > 12.000 € -> 0 €.
RENDIMENT_NET_ANY_ANTERIOR = Decimal("30000")
MINORACIO_110_3_C = [  # (fins a rendiment net anterior, minoració per trimestre)
    (Decimal("9000"), Decimal("100")),
    (Decimal("10000"), Decimal("75")),
    (Decimal("11000"), Decimal("50")),
    (Decimal("12000"), Decimal("25")),
]

# ---------- retencions ----------
RETENCIO_PROFESSIONAL = Decimal("15")             # art. 101.5 LIRPF
RETENCIO_PROFESSIONAL_INICI = Decimal("7")        # els 3 primers anys d'activitat
RETENCIO_LLOGUER = Decimal("19")                  # lloguer de local (l'autònom l'ingressa amb el model 115: fora d'abast)

# ---------- categories de despesa: el CODI decideix què és deduïble, no la IA ----------
# iva: la quota d'IVA es pot deduir al 303; irpf: la despesa compta al 130.
CATEGORIES = {
    # ingressos
    "serveis_professionals": {"nom": "Serveis professionals (ingrés)", "iva": True, "irpf": True},
    # despeses
    "lloguer": {"nom": "Lloguer del despatx", "iva": True, "irpf": True},
    "programari": {"nom": "Programari i subscripcions", "iva": True, "irpf": True},
    "material_oficina": {"nom": "Material d'oficina", "iva": True, "irpf": True},
    "telefonia_internet": {"nom": "Telefonia i internet", "iva": True, "irpf": True},       # A VALIDAR: afectació 100 %
    "assessoria": {"nom": "Assessoria i gestoria", "iva": True, "irpf": True},
    "formacio_llibres": {"nom": "Formació i llibres", "iva": True, "irpf": True},
    "equips_informatics": {"nom": "Equips informàtics (< 300 €)", "iva": True, "irpf": True},  # A VALIDAR: amortització
    "publicitat": {"nom": "Publicitat i màrqueting", "iva": True, "irpf": True},
    "transport": {"nom": "Transport i desplaçaments", "iva": True, "irpf": True},          # A VALIDAR: vehicle
    "subministraments": {"nom": "Subministraments", "iva": True, "irpf": True},
    # Àpats amb clients: IVA NO deduïble (art. 96.Ú.5 LIVA). IRPF: «atencions a clients», amb el límit de l'1 % de la xifra de negocis.
    "atencions_clients": {"nom": "Àpats i atencions a clients", "iva": False, "irpf": True},  # A VALIDAR
    # Àpats propis (dietes de l'autònom): per a la demo, no deduïbles. A VALIDAR (26,67 €/dia amb pagament electrònic).
    "dietes": {"nom": "Àpats propis (dietes)", "iva": False, "irpf": False},
    "altres": {"nom": "Altres despeses", "iva": True, "irpf": True},                       # A VALIDAR cas per cas
}
CATEGORIES_DESPESA = [k for k in CATEGORIES if k != "serveis_professionals"]

# Límit de despeses d'atencions a clients: 1 % de l'import net de la xifra de negocis (art. 15.e LIS, aplicable via art. 28 LIRPF).
LIMIT_ATENCIONS_CLIENTS = Decimal("1")   # percentatge dels ingressos acumulats. A VALIDAR

# Una factura simplificada (tiquet) sense NIF del destinatari no permet deduir l'IVA (art. 97 LIVA, art. 7.2 RD 1619/2012).
SIMPLIFICADA_DEDUEIX_IVA = False
SIMPLIFICADA_DEDUEIX_IRPF = False   # A VALIDAR: un tiquet és un justificant feble per a l'IRPF


def deductibilitat(tipus: str, categoria: str, es_simplificada: bool) -> tuple[bool, bool]:
    """(deduïble IVA, deduïble IRPF) segons les regles. Les factures emeses sempre computen."""
    if tipus == "emesa":
        return True, True
    c = CATEGORIES.get(categoria, CATEGORIES["altres"])
    iva, irpf = c["iva"], c["irpf"]
    if es_simplificada:
        iva = iva and SIMPLIFICADA_DEDUEIX_IVA
        irpf = irpf and SIMPLIFICADA_DEDUEIX_IRPF
    return iva, irpf


def trimestre_dates(any_: int, trimestre: int) -> tuple[str, str]:
    inici = {1: "01-01", 2: "04-01", 3: "07-01", 4: "10-01"}[trimestre]
    fi = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}[trimestre]
    return f"{any_}-{inici}", f"{any_}-{fi}"
