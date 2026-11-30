"""Fitxers oficials 303 i 130: posicions i longituds del disseny de registre, i imports iguals als del motor."""
from decimal import Decimal

import pytest

from aeat import dissenys as D
from aeat import fitxers
from tax import model_130, model_303

NIF, NOM = "12345678Z", "Laia Ferrer Inventada"


@pytest.fixture
def f303(factures):
    return fitxers.fitxer_303(model_303.calcula(factures), NIF, NOM, 2026, 1)


@pytest.fixture
def f130(factures):
    return fitxers.fitxer_130(model_130.calcula(factures), NIF, NOM, 2026, 1)


def test_dissenys_contigus():
    for disseny, total in [(D.P303_01, D.P303_01_LEN), (D.P303_03, D.P303_03_LEN), (D.P130_01, D.P130_01_LEN),
                           (fitxers.P303_DID, fitxers.P303_DID_LEN)]:
        pos = 1
        for p, lon, *_ in disseny:
            assert p == pos
            pos += lon
        assert pos - 1 == total


def test_303_sobre_i_pagines(f303):
    s = f303.decode(fitxers.ENCODING)
    assert s.startswith("<T303020261T0000><AUX>") and s.endswith("</T303020261T0000>")
    assert s[322:328] == "</AUX>"
    p01 = s[328:328 + D.P303_01_LEN]
    assert p01.startswith("<T30301000> I12345678ZFERRER INVENTADA LAIA") and p01.endswith("</T30301000>")
    assert p01[102:108] == "20261T"
    assert p01[225:230] == "00400" and p01[303:308] == "01000" and p01[342:347] == "02100"   # tipus 4/10/21 %
    p03 = s[328 + D.P303_01_LEN:328 + D.P303_01_LEN + D.P303_03_LEN]
    assert p03.startswith("<T30303000>") and p03.endswith("</T30303000>")
    assert p03[215:220] == "10000"   # casella 65 = 100 %
    assert len(s) == 328 + D.P303_01_LEN + D.P303_03_LEN + 18


def test_303_imports_iguals_al_motor(f303, expected):
    llegit = fitxers.llegeix_caselles(f303, "303")
    for casella, valor in expected["resultats"]["303"].items():
        if casella in ("02", "05", "08", "65"):
            continue
        assert llegit[casella] == Decimal(valor), f"casella {casella}"
    assert llegit["71"] == Decimal("1953.05")


def test_303_casella_07_en_brut(f303):
    p01 = f303.decode(fitxers.ENCODING)[328:]
    assert p01[325:342] == "00000000001220000"   # [07] base al 21 % = 12.200,00 €


def test_130_pagina(f130, expected):
    s = f130.decode(fitxers.ENCODING)
    assert s.startswith("<T130020261T0000><AUX>") and s.endswith("</T130020261T0000>")
    p = s[328:328 + D.P130_01_LEN]
    assert p.startswith("<T13001000> I12345678ZFERRER INVENTADA") and p.endswith("</T13001000>")
    assert p[82:102].rstrip() == "LAIA"
    llegit = fitxers.llegeix_caselles(f130, "130")
    for casella, valor in expected["resultats"]["130"].items():
        assert llegit[casella] == Decimal(valor), f"casella {casella}"


def test_negatiu_porta_n():
    assert fitxers.numero("-210", 17, amb_signe=True) == "N0000000000021000"
    with pytest.raises(ValueError):
        fitxers.numero("-1", 17, amb_signe=False)


def test_303_negatiu_es_a_compensar():
    rebuda = {"id": 1, "tipus": "rebuda", "base_imposable": "1000", "tipus_iva": "21", "quota_iva": "210.00", "deduible_iva": True}
    f = fitxers.fitxer_303(model_303.calcula([rebuda]), NIF, NOM, 2026, 2)
    s = f.decode(fitxers.ENCODING)
    assert s[328 + 12] == "C"
    assert fitxers.llegeix_caselles(f, "303")["71"] == Decimal("-210.00")


def test_quotes_a_compensar_nomes_fins_a_zero(factures):
    r = model_303.calcula(factures, quotes_a_compensar=Decimal("5000"))
    assert r["caselles"]["78"]["import"] == "1953.05" and r["caselles"]["87"]["import"] == "3046.95"
    assert r["resultat"] == "0.00"
    assert fitxers.fitxer_303(r, NIF, NOM, 2026, 1).decode(fitxers.ENCODING)[328 + 12] == "N"


def test_text_sense_accents():
    assert fitxers.text("Núria Peña-Çà", 15) == "NURIA PEÑA ÇA  "


def test_domiciliacio_afegeix_pagina_did(factures):
    f = fitxers.fitxer_303(model_303.calcula(factures), NIF, NOM, 2026, 1, iban="ES91 2100 0418 4502 0005 1332")
    s = f.decode(fitxers.ENCODING)
    assert s[328 + 12] == "U" and "<T303DID00>" + " " * 11 + "ES9121000418450200051332" in s and "</T303DID00>" in s
