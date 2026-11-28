from decimal import Decimal

import pytest

from tax import model_303


def test_303_coincideix_amb_expected(factures, expected):
    r = model_303.calcula(factures)
    for casella, valor in expected["resultats"]["303"].items():
        assert r["caselles"][casella]["import"] == valor, f"casella {casella}"
    assert r["a_ingressar"] == expected["resultats"]["303"]["71"]


def test_303_es_determinista(factures):
    assert model_303.calcula(factures) == model_303.calcula(list(reversed(factures)))


def test_303_iva_no_deduible_no_compta(factures):
    r = model_303.calcula(factures)
    ids_29 = set(r["caselles"]["29"]["factures"])
    no_deduibles = {f["id"] for f in factures if f["tipus"] == "rebuda" and not f["deduible_iva"]}
    assert no_deduibles and not (ids_29 & no_deduibles)


def test_303_resultat_negatiu_es_a_compensar():
    rebuda = {"id": 1, "tipus": "rebuda", "base_imposable": "1000", "tipus_iva": "21", "quota_iva": "210.00", "deduible_iva": True}
    r = model_303.calcula([rebuda])
    assert r["resultat"] == "-210.00" and r["a_ingressar"] == "0.00" and r["a_compensar"] == "210.00"


def test_303_tipus_no_previst_falla():
    emesa = {"id": 1, "tipus": "emesa", "base_imposable": "100", "tipus_iva": "7", "quota_iva": "7.00"}
    with pytest.raises(ValueError):
        model_303.calcula([emesa])


def test_303_arrodoniment_mig_amunt():
    emesa = {"id": 1, "tipus": "emesa", "base_imposable": "0.10", "tipus_iva": "21", "quota_iva": "0.025"}
    assert model_303.calcula([emesa])["caselles"]["09"]["import"] == "0.03"
    assert Decimal(model_303.calcula([emesa])["caselles"]["27"]["import"]) == Decimal("0.03")
