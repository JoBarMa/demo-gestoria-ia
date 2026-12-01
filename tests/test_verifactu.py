"""VeriFactu: empremta igual que els exemples oficials de l'AEAT, XML vàlid segons l'esquema oficial, cadena encadenada,
numeració correlativa, i la factura emesa entra al 303 i al 130."""
from decimal import Decimal
from pathlib import Path

import pytest

import db
import demo
import trimestre
from verifactu import emissio, registre

XSD = Path(__file__).resolve().parent.parent / "verifactu" / "xsd" / "SuministroLR.xsd"


def test_empremta_igual_que_els_exemples_de_l_aeat():
    # «Detalle de las especificaciones técnicas para generación de la huella o hash de los registros de facturación»
    h1 = registre.huella_alta("89890001K", "12345678/G33", "2024-01-01", "F1", "12.35", "123.45", "", "2024-01-01T19:20:30+01:00")
    assert h1 == "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60"
    h2 = registre.huella_alta("89890001K", "12345679/G34", "2024-01-01", "F1", "12.35", "123.45", h1, "2024-01-01T19:20:35+01:00")
    assert h2 == "F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97"


@pytest.fixture
def jordi():
    demo.carrega_sense_ia()
    con = db.connect()
    yield con, db.get_client_per_usuari(con, "jordi")
    con.close()
    demo.carrega_sense_ia()     # deixa la base de dades com la troben els altres tests


DEST = {"nom": "Startup de Prova SL", "nif": "B90000050"}


def test_emet_encadena_i_compta_als_models(jordi):
    con, j = jordi
    r1 = emissio.emet_factura(con, j, DEST, "2026-11-20",
                              [{"concepte": "Pla de màrqueting", "base": 1500, "tipus_iva": 21},
                               {"concepte": "Llibre", "base": 30, "tipus_iva": 4}], 15)
    assert (r1["num_serie"], r1["quota_total"], r1["import_total"], r1["retencio"], r1["total"]) == \
        ("V2026-001", Decimal("316.20"), Decimal("1846.20"), Decimal("229.50"), Decimal("1616.70"))
    r2 = emissio.emet_factura(con, j, DEST, "2026-11-25", [{"concepte": "Auditoria", "base": 800, "tipus_iva": 21}], 15)
    assert r2["num_serie"] == "V2026-002"
    regs = db.list_registres(con, j["nif"])
    assert regs[0]["huella_anterior"] is None and regs[1]["huella_anterior"] == regs[0]["huella"]
    assert emissio.verifica(con, j["nif"]) == []
    # el 303 i el 130 del 4T inclouen les dues factures
    r = trimestre.calcula(con, j["id"], 2026, 4, desa=False)
    assert Decimal(r["303"]["caselles"]["01"]["import"]) + Decimal(r["303"]["caselles"]["07"]["import"]) >= Decimal("2300.00")
    fs = [f for f in db.list_factures(con, j["id"]) if f["numero"] and f["numero"].startswith("V2026-")]
    assert len(fs) == 3 and {f["tipus"] for f in fs} == {"emesa"}
    # el QR porta les dades de la factura
    assert "numserie=V2026-001" in r1["url_qr"] and "fecha=20-11-2026" in r1["url_qr"] and "importe=1846.20" in r1["url_qr"]


def test_si_es_modifica_un_registre_la_cadena_ho_detecta(jordi):
    con, j = jordi
    emissio.emet_factura(con, j, DEST, "2026-11-20", [{"concepte": "A", "base": 100, "tipus_iva": 21}], 15)
    emissio.emet_factura(con, j, DEST, "2026-11-21", [{"concepte": "B", "base": 200, "tipus_iva": 21}], 15)
    con.execute("UPDATE registres_verifactu SET import_total = '1.00' WHERE num_serie = 'V2026-001'")
    assert emissio.verifica(con, j["nif"])


def test_xml_valid_segons_l_esquema_oficial(jordi):
    etree = pytest.importorskip("lxml.etree")
    con, j = jordi
    esquema = etree.XMLSchema(etree.parse(str(XSD)))
    for data in ("2026-11-20", "2026-11-21"):     # el primer registre i un d'encadenat
        r = emissio.emet_factura(con, j, DEST, data, [{"concepte": "Servei", "base": 100, "tipus_iva": 21}], 15)
        assert esquema.validate(etree.fromstring(r["xml"].encode())), esquema.error_log


def test_comprovacions(jordi):
    con, j = jordi
    with pytest.raises(ValueError, match="NIF"):
        emissio.emet_factura(con, j, {"nom": "X", "nif": "123"}, "2026-11-20", [{"concepte": "A", "base": 1, "tipus_iva": 21}], 15)
    with pytest.raises(ValueError, match="tu mateix"):
        emissio.emet_factura(con, j, {"nom": "X", "nif": j["nif"]}, "2026-11-20", [{"concepte": "A", "base": 1, "tipus_iva": 21}], 15)
    with pytest.raises(ValueError, match="futura"):
        emissio.emet_factura(con, j, DEST, "2099-01-01", [{"concepte": "A", "base": 1, "tipus_iva": 21}], 15)
    emissio.emet_factura(con, j, DEST, "2026-11-20", [{"concepte": "A", "base": 1, "tipus_iva": 21}], 15)
    with pytest.raises(ValueError, match="anterior"):
        emissio.emet_factura(con, j, DEST, "2026-11-01", [{"concepte": "A", "base": 1, "tipus_iva": 21}], 15)


def test_una_factura_emesa_no_es_pot_esborrar(jordi):
    con, j = jordi
    r = emissio.emet_factura(con, j, DEST, "2026-11-20", [{"concepte": "A", "base": 100, "tipus_iva": 21}], 15)
    with pytest.raises(ValueError, match="VeriFactu"):
        demo.esborra_document(con, j["id"], r["document_id"])
