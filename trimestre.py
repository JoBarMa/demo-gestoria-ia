"""Calcula els trimestres amb el motor fiscal i en desa el resultat. El fan servir la pantalla i el xat:
així els imports del xat i de la pantalla surten sempre del mateix càlcul.

Els trimestres no són independents:
- 303: el que surt negatiu queda «a compensar» i es descompta als trimestres següents (caselles 110 / 78 / 87).
  Simplificació de la demo: també al 4T es compensa (no es demana la devolució).
- 130: és acumulat des de l'1 de gener, i la casella 05 resta els pagaments (07 positius) dels trimestres anteriors
  del mateix any.
Per això es calcula sempre en ordre, des del primer trimestre amb factures del client.
"""
from __future__ import annotations

from decimal import Decimal

import db
from tax import money, model_130, model_303
from tax.rules_2026 import trimestre_dates


def _trimestre_de(data: str) -> tuple[int, int]:
    return int(data[:4]), (int(data[5:7]) - 1) // 3 + 1


def _seguent(any_: int, t: int) -> tuple[int, int]:
    return (any_, t + 1) if t < 4 else (any_ + 1, 1)


def calcula_fins(con, client_id: int, any_: int, trimestre: int) -> dict[tuple[int, int], dict]:
    """Resultats {(any, trimestre): {"303": …, "130": …, "factures_trimestre": …, "factures_acumulades": …}} de tots els
    trimestres des del primer amb factures fins a (any_, trimestre), inclòs."""
    primera = con.execute("SELECT MIN(data) FROM factures WHERE client_id = ?", (client_id,)).fetchone()[0]
    inici = _trimestre_de(primera) if primera else (any_, trimestre)
    if inici > (any_, trimestre):
        inici = (any_, trimestre)
    out: dict = {}
    pendent_303 = Decimal("0")
    pagaments_any: dict[int, Decimal] = {}
    p = inici
    while p <= (any_, trimestre):
        a, t = p
        ini, fi = trimestre_dates(a, t)
        del_trimestre = db.factures_between(con, client_id, ini, fi)
        acumulades = db.factures_between(con, client_id, f"{a}-01-01", fi)
        r303 = model_303.calcula(del_trimestre, quotes_a_compensar=pendent_303)
        c05 = pagaments_any.get(a, Decimal("0"))
        r130 = model_130.calcula(acumulades, pagaments_anteriors=c05)
        pendent_303 = money(r303["caselles"]["87"]["import"]) + money(r303["a_compensar"])
        pagaments_any[a] = c05 + max(money(r130["caselles"]["07"]["import"]), Decimal("0"))
        out[p] = {"303": r303, "130": r130, "factures_trimestre": del_trimestre, "factures_acumulades": acumulades}
        p = _seguent(a, t)
    return out


def calcula(con, client_id: int, any_: int, trimestre: int, desa: bool = True) -> dict:
    r = calcula_fins(con, client_id, any_, trimestre)[(any_, trimestre)]
    if desa:
        periode = db.get_or_create_periode(con, client_id, any_, trimestre)
        db.save_resultat(con, periode, "303", r["303"])
        db.save_resultat(con, periode, "130", r["130"])
    pendents = [f["id"] for f in r["factures_trimestre"] if f["motiu_revisio"] and not f["revisada"]]
    return {"any": any_, "trimestre": trimestre, **r, "pendents_revisio": pendents}
