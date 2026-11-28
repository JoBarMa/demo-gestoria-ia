from decimal import Decimal

from tax import model_130


def test_130_coincideix_amb_expected(factures, expected):
    r = model_130.calcula(factures)
    for casella, valor in expected["resultats"]["130"].items():
        assert r["caselles"][casella]["import"] == valor, f"casella {casella}"


def test_130_es_determinista(factures):
    assert model_130.calcula(factures) == model_130.calcula(list(reversed(factures)))


def test_130_iva_no_deduible_es_despesa():
    dinar = {"id": 1, "tipus": "rebuda", "categoria": "material_oficina", "base_imposable": "100", "quota_iva": "10.00",
             "deduible": True, "deduible_iva": False}
    assert model_130.despesa_irpf(dinar) == Decimal("110.00")


def test_130_limit_atencions_clients():
    emesa = {"id": 1, "tipus": "emesa", "base_imposable": "1000", "import_retencio": "0", "categoria": "serveis_professionals",
             "quota_iva": "210", "deduible": True, "deduible_iva": True}
    dinar = {"id": 2, "tipus": "rebuda", "categoria": "atencions_clients", "base_imposable": "100", "quota_iva": "10",
             "deduible": True, "deduible_iva": False, "import_retencio": "0"}
    r = model_130.calcula([emesa, dinar])
    assert r["caselles"]["02"]["import"] == "10.00"     # límit: 1 % de 1.000 €


def test_130_rendiment_negatiu_no_dona_quota():
    rebuda = {"id": 1, "tipus": "rebuda", "categoria": "lloguer", "base_imposable": "500", "quota_iva": "105",
              "deduible": True, "deduible_iva": True, "import_retencio": "95"}
    r = model_130.calcula([rebuda])
    assert r["caselles"]["04"]["import"] == "0.00" and r["a_ingressar"] == "0.00"


def test_130_resta_retencions_i_pagaments_anteriors():
    emesa = {"id": 1, "tipus": "emesa", "base_imposable": "10000", "import_retencio": "1500", "categoria": "serveis_professionals",
             "quota_iva": "2100", "deduible": True, "deduible_iva": True}
    r = model_130.calcula([emesa], pagaments_anteriors=Decimal("200"))
    assert r["caselles"]["07"]["import"] == "300.00"    # 2.000 − 200 − 1.500
