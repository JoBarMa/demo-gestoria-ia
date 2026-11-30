"""Model 303 (IVA, autoliquidació trimestral), versió simplificada per a un autònom en règim general.

Només operacions interiors: IVA meritat per tipus (factures emeses) i IVA suportat deduïble en operacions
interiors corrents (factures rebudes deduïbles). Fora d'abast: intracomunitàries, importacions, inversió del
subjecte passiu, béns d'inversió, prorrata, recàrrec d'equivalència, compensacions de trimestres anteriors.

Números de casella comprovats amb el disseny de registre oficial de 2026 (DR303e26v101): les files 01/04/07 són les
del 4 / 10 / 21 % (la casella de tipus porta la constant 00400 / 01000 / 02100), i les files 150-155 i 165-167 són
files addicionals que aquí queden a zero. Les quotes a compensar de períodes anteriors van a 110 / 78 / 87.
"""
from __future__ import annotations

from decimal import Decimal

from . import money
from .rules_2026 import TIPUS_IVA

# tipus d'IVA -> (casella base, casella tipus, casella quota)
FILES_MERITAT = {
    Decimal("4"): ("01", "02", "03"),
    Decimal("10"): ("04", "05", "06"),
    Decimal("21"): ("07", "08", "09"),
}

DESCRIPCIONS = {
    "01": "IVA meritat · règim general · base imposable al 4 %",
    "02": "IVA meritat · tipus 4 %",
    "03": "IVA meritat · quota al 4 %",
    "04": "IVA meritat · règim general · base imposable al 10 %",
    "05": "IVA meritat · tipus 10 %",
    "06": "IVA meritat · quota al 10 %",
    "07": "IVA meritat · règim general · base imposable al 21 %",
    "08": "IVA meritat · tipus 21 %",
    "09": "IVA meritat · quota al 21 %",
    "27": "Total quota meritada",
    "28": "IVA deduïble · operacions interiors corrents · base",
    "29": "IVA deduïble · operacions interiors corrents · quota",
    "45": "Total a deduir",
    "46": "Resultat règim general (27 − 45)",
    "64": "Suma de resultats",
    "65": "% atribuïble a l'Administració de l'Estat",
    "66": "Atribuïble a l'Administració de l'Estat",
    "110": "Quotes a compensar pendents de períodes anteriors",
    "78": "Quotes a compensar de períodes anteriors aplicades en aquest període",
    "87": "Quotes a compensar pendents per a períodes posteriors (110 − 78)",
    "69": "Resultat de l'autoliquidació (66 − 78)",
    "71": "Resultat de la liquidació",
}
A_VALIDAR: set[str] = set()


def _c(caselles, num, value, factures=()):
    caselles[num] = {"descripcio": DESCRIPCIONS[num], "import": str(money(value)) if num not in ("02", "05", "08", "65") else str(value),
                     "factures": sorted(set(factures)), "a_validar": num in A_VALIDAR}


def calcula(factures: list[dict], quotes_a_compensar: Decimal = Decimal("0")) -> dict:
    """factures: files de la taula `factures` del trimestre. Retorna {"caselles": {...}, "resultat": str, "a_ingressar": str}."""
    caselles: dict = {}
    total_meritat = Decimal("0")

    emeses = [f for f in factures if f["tipus"] == "emesa"]
    for tipus in sorted(TIPUS_IVA):
        files = [f for f in emeses if money(f["tipus_iva"]) == money(tipus)]
        base = sum((money(f["base_imposable"]) for f in files), Decimal("0"))
        quota = sum((money(f["quota_iva"]) for f in files), Decimal("0"))
        cb, ct, cq = FILES_MERITAT[tipus]
        ids = [f["id"] for f in files]
        _c(caselles, cb, base, ids)
        _c(caselles, ct, tipus)
        _c(caselles, cq, quota, ids)
        total_meritat += quota
    altres = [f for f in emeses if money(f["tipus_iva"]) not in {money(t) for t in TIPUS_IVA}]
    if altres:  # p. ex. 0 % o tipus no previstos: el motor no els sap posar en cap casella
        raise ValueError(f"Factures emeses amb un tipus d'IVA no previst: {[f['id'] for f in altres]}")
    _c(caselles, "27", total_meritat, [f["id"] for f in emeses])

    deduibles = [f for f in factures if f["tipus"] == "rebuda" and f["deduible_iva"] and money(f["quota_iva"]) != 0]
    base_d = sum((money(f["base_imposable"]) for f in deduibles), Decimal("0"))
    quota_d = sum((money(f["quota_iva"]) for f in deduibles), Decimal("0"))
    ids_d = [f["id"] for f in deduibles]
    _c(caselles, "28", base_d, ids_d)
    _c(caselles, "29", quota_d, ids_d)
    _c(caselles, "45", quota_d, ids_d)

    resultat = total_meritat - quota_d
    _c(caselles, "46", resultat)
    _c(caselles, "64", resultat)
    _c(caselles, "65", Decimal("100"))            # territori comú: 100 %
    atribuible = money(resultat * Decimal("100") / Decimal("100"))
    _c(caselles, "66", atribuible)
    # Només es pot aplicar compensació fins a deixar el resultat a zero; la resta passa a períodes posteriors.
    aplicades = min(money(quotes_a_compensar), max(atribuible, Decimal("0")))
    _c(caselles, "110", quotes_a_compensar)
    _c(caselles, "78", aplicades)
    _c(caselles, "87", money(quotes_a_compensar) - aplicades)
    r69 = atribuible - aplicades
    _c(caselles, "69", r69)
    _c(caselles, "71", r69)                      # sense declaració complementària (casella 70 = 0)

    return {"caselles": caselles, "resultat": str(money(r69)),
            "a_ingressar": str(money(max(r69, Decimal("0")))),
            "a_compensar": str(money(max(-r69, Decimal("0"))))}
