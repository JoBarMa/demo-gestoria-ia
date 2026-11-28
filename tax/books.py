"""Llibres registre de l'IRPF (estimació directa): llibre d'ingressos i llibre de despeses."""
from __future__ import annotations

from decimal import Decimal

from . import money
from .model_130 import despesa_irpf
from .rules_2026 import CATEGORIES


def _num(x) -> float:
    return float(money(x))


def llibre_ingressos(factures: list[dict]) -> list[dict]:
    rows = []
    for f in sorted((f for f in factures if f["tipus"] == "emesa"), key=lambda f: (f["data"] or "", f["numero"] or "")):
        rows.append({
            "Data": f["data"], "Núm. factura": f["numero"], "Client": f["nom_contrapart"], "NIF client": f["nif_contrapart"],
            "Concepte": f["concepte"], "Base imposable": _num(f["base_imposable"]), "Tipus IVA %": _num(f["tipus_iva"]),
            "Quota IVA": _num(f["quota_iva"]), "Retenció %": _num(f["tipus_retencio"]),
            "Retenció": _num(f["import_retencio"]), "Total": _num(f["total"]),
            "Ingrés computable": _num(f["base_imposable"]),
        })
    return rows


def llibre_despeses(factures: list[dict]) -> list[dict]:
    rows = []
    for f in sorted((f for f in factures if f["tipus"] == "rebuda"), key=lambda f: (f["data"] or "", f["numero"] or "")):
        cat = CATEGORIES.get(f["categoria"] or "altres", CATEGORIES["altres"])["nom"]
        rows.append({
            "Data": f["data"], "Núm. factura": f["numero"], "Proveïdor": f["nom_contrapart"], "NIF proveïdor": f["nif_contrapart"],
            "Concepte": f["concepte"], "Categoria": cat, "Base imposable": _num(f["base_imposable"]),
            "Tipus IVA %": _num(f["tipus_iva"]), "Quota IVA": _num(f["quota_iva"]),
            "IVA deduïble": "Sí" if f["deduible_iva"] else "No", "Retenció": _num(f["import_retencio"]),
            "Total": _num(f["total"]), "Deduïble IRPF": "Sí" if f["deduible"] else "No",
            # sense el límit de l'1 % de les atencions a clients, que s'aplica al total del trimestre (model 130)
            "Despesa computable": _num(despesa_irpf(f)) if f["deduible"] else 0.0,
        })
    return rows


def totals(rows: list[dict], cols: list[str]) -> dict:
    return {c: float(sum((Decimal(str(r[c])) for r in rows), Decimal("0"))) for c in cols}
