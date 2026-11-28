"""Calcula el trimestre amb el motor fiscal i en desa el resultat. El fan servir la pantalla i el xat:
així els imports del xat i de la pantalla surten sempre del mateix càlcul."""
from __future__ import annotations

import db
from tax import model_130, model_303
from tax.rules_2026 import trimestre_dates


def calcula(con, client_id: int, any_: int, trimestre: int, desa: bool = True) -> dict:
    inici, fi = trimestre_dates(any_, trimestre)
    del_trimestre = db.factures_between(con, client_id, inici, fi)
    acumulades = db.factures_between(con, client_id, f"{any_}-01-01", fi)
    r303 = model_303.calcula(del_trimestre)
    r130 = model_130.calcula(acumulades)
    if desa:
        periode = db.get_or_create_periode(con, client_id, any_, trimestre)
        db.save_resultat(con, periode, "303", r303)
        db.save_resultat(con, periode, "130", r130)
    pendents = [f["id"] for f in del_trimestre if f["motiu_revisio"] and not f["revisada"]]
    return {"any": any_, "trimestre": trimestre, "303": r303, "130": r130, "factures_trimestre": del_trimestre,
            "factures_acumulades": acumulades, "pendents_revisio": pendents}
