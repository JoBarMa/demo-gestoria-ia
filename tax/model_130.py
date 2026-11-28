"""Model 130 (IRPF, pagament fraccionat), estimació directa. Imports ACUMULATS des de l'1 de gener.

Secció I (activitats econòmiques en estimació directa) i secció III (total liquidació).
Caselles 01-07 segons el disseny vigent de l'AEAT; 12-19 marcades «A VALIDAR».

Ingressos computables: base imposable de les factures emeses (sense IVA).
Despeses deduïbles: base de les factures rebudes deduïbles a l'IRPF, més l'IVA que NO es pot deduir al 303
(l'IVA no deduïble és més despesa). Les atencions a clients tenen el límit de l'1 % dels ingressos.
Retencions: les que els clients han practicat a les factures emeses.
"""
from __future__ import annotations

from decimal import Decimal

from . import money
from .rules_2026 import LIMIT_ATENCIONS_CLIENTS, MINORACIO_110_3_C, PERCENTATGE_130, RENDIMENT_NET_ANY_ANTERIOR

DESCRIPCIONS = {
    "01": "Ingressos computables (acumulat des de l'1 de gener)",
    "02": "Despeses fiscalment deduïbles (acumulat)",
    "03": "Rendiment net (01 − 02)",
    "04": "20 % de la casella 03 (si és positiva)",
    "05": "A deduir: pagaments fraccionats dels trimestres anteriors",
    "06": "A deduir: retencions i ingressos a compte suportats (acumulat)",
    "07": "Pagament fraccionat previ del trimestre (04 − 05 − 06)",
    "12": "Suma de pagaments fraccionats previs (07 + 11)",
    "13": "Minoració art. 110.3.c del Reglament",
    "14": "Diferència (12 − 13)",
    "15": "Resultats negatius de trimestres anteriors",
    "16": "Deducció per préstecs per a l'habitatge habitual",
    "17": "Total (14 − 15 − 16)",
    "18": "A deduir: resultat d'autoliquidacions anteriors del mateix trimestre (complementària)",
    "19": "Resultat de l'autoliquidació (17 − 18)",
}
A_VALIDAR = {"12", "13", "14", "15", "16", "17", "18", "19"}


def despesa_irpf(f: dict) -> Decimal:
    """Import que compta com a despesa a l'IRPF d'una factura rebuda deduïble."""
    base = money(f["base_imposable"])
    iva_no_deduible = money(f["quota_iva"]) if not f["deduible_iva"] else Decimal("0")
    return base + iva_no_deduible


def minoracio(rendiment_any_anterior: Decimal = RENDIMENT_NET_ANY_ANTERIOR) -> Decimal:
    for limit, import_ in MINORACIO_110_3_C:
        if rendiment_any_anterior <= limit:
            return import_
    return Decimal("0")


def _c(caselles, num, value, factures=()):
    caselles[num] = {"descripcio": DESCRIPCIONS[num], "import": str(money(value)), "factures": sorted(set(factures)),
                     "a_validar": num in A_VALIDAR}


def calcula(factures_acumulades: list[dict], pagaments_anteriors: Decimal = Decimal("0"),
            resultats_negatius_anteriors: Decimal = Decimal("0")) -> dict:
    """factures_acumulades: totes les factures de l'1 de gener fins al final del trimestre."""
    caselles: dict = {}
    emeses = [f for f in factures_acumulades if f["tipus"] == "emesa"]
    ingressos = sum((money(f["base_imposable"]) for f in emeses), Decimal("0"))
    _c(caselles, "01", ingressos, [f["id"] for f in emeses])

    rebudes = [f for f in factures_acumulades if f["tipus"] == "rebuda" and f["deduible"]]
    atencions = [f for f in rebudes if f["categoria"] == "atencions_clients"]
    altres = [f for f in rebudes if f["categoria"] != "atencions_clients"]
    despeses = sum((despesa_irpf(f) for f in altres), Decimal("0"))
    limit = money(ingressos * LIMIT_ATENCIONS_CLIENTS / Decimal("100"))
    atencions_total = sum((despesa_irpf(f) for f in atencions), Decimal("0"))
    despeses += min(atencions_total, limit)
    _c(caselles, "02", despeses, [f["id"] for f in rebudes])

    rendiment = ingressos - despeses
    _c(caselles, "03", rendiment)
    c04 = money(max(rendiment, Decimal("0")) * PERCENTATGE_130 / Decimal("100"))
    _c(caselles, "04", c04)
    _c(caselles, "05", pagaments_anteriors)
    retencions = sum((money(f["import_retencio"]) for f in emeses), Decimal("0"))
    _c(caselles, "06", retencions, [f["id"] for f in emeses if money(f["import_retencio"]) != 0])
    c07 = c04 - pagaments_anteriors - retencions
    _c(caselles, "07", c07)
    c12 = c07                      # secció II (agricultura) = 0
    _c(caselles, "12", c12)
    c13 = minoracio() if c12 > 0 else Decimal("0")
    _c(caselles, "13", c13)
    c14 = c12 - c13
    _c(caselles, "14", c14)
    _c(caselles, "15", resultats_negatius_anteriors)
    _c(caselles, "16", Decimal("0"))
    c17 = c14 - resultats_negatius_anteriors
    _c(caselles, "17", c17)
    _c(caselles, "18", Decimal("0"))
    c19 = c17
    _c(caselles, "19", c19)
    return {"caselles": caselles, "resultat": str(money(c19)), "a_ingressar": str(money(max(c19, Decimal("0")))),
            "atencions_clients": {"total": str(money(atencions_total)), "limit": str(limit)}}
