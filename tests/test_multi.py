"""Diversos clients i trimestres: el motor (amb l'arrossegament entre trimestres) dona el mateix que les sumes directes
del generador, el xat només veu el client que pregunta, i esborrar un document esborra les seves factures."""
import json
from decimal import Decimal

import pytest

import chat
import db
import demo
import trimestre


def test_tots_els_trimestres_de_tots_els_clients(tot, carregada):
    con = db.connect()
    for c in tot["clients"]:
        client = db.get_client_per_usuari(con, c["usuari"])
        for periode in [p for p in tot["periodes_carregats"] if p in c["resultats"]]:
            a, t = map(int, periode.split("-"))
            r = trimestre.calcula(con, client["id"], a, t, desa=False)
            for model in ("303", "130"):
                for casella, valor in c["resultats"][periode][model].items():
                    assert r[model]["caselles"][casella]["import"] == valor, f"{c['usuari']} {periode} {model} [{casella}]"


def test_el_client_nou_no_te_cap_factura(tot, carregada):
    con = db.connect()
    jordi = db.get_client_per_usuari(con, "jordi")
    assert jordi and not db.list_documents(con, jordi["id"]) and not db.list_factures(con, jordi["id"])
    c = next(c for c in tot["clients"] if c["usuari"] == "jordi")
    assert c["factures"] and all(demo.fitxer_demo("jordi", f).exists() for f in c["factures"])


def test_hi_ha_303_negatius_que_es_compensen(tot):
    negatius = [(c["usuari"], p) for c in tot["clients"] for p, r in c["resultats"].items() if Decimal(r["303"]["71"]) < 0]
    assert negatius, "les dades de demo han d'ensenyar un 303 negatiu"
    for usuari, p in negatius:
        c = next(c for c in tot["clients"] if c["usuari"] == usuari)
        a, t = map(int, p.split("-"))
        seguent = f"{a}-{t + 1}" if t < 4 else f"{a + 1}-1"
        assert Decimal(c["resultats"][seguent]["303"]["110"]) > 0


def test_el_4t_no_es_carrega(tot, carregada):
    con = db.connect()
    assert con.execute("SELECT COUNT(*) FROM factures WHERE data >= '2026-10-01'").fetchone()[0] == 0
    per_pujar = [f for c in tot["clients"] for f in c["factures"] if not f["carregada"]]
    assert per_pujar and all(demo.fitxer_demo(c["usuari"], f).exists() for c in tot["clients"] for f in c["factures"])


def test_el_xat_nomes_veu_el_seu_client(carregada):
    con = db.connect()
    laia, marc = db.get_client_per_usuari(con, "laia"), db.get_client_per_usuari(con, "marc")
    r = json.loads(chat.consulta_sql("SELECT DISTINCT client_id FROM factures", laia["id"]))
    assert r["files"] == [[laia["id"]]]
    r = json.loads(chat.consulta_sql(f"SELECT COUNT(*) FROM factures WHERE client_id = {marc['id']}", laia["id"]))
    assert r["files"] == [[0]]
    r = json.loads(chat.consulta_sql("SELECT nom FROM clients", laia["id"]))
    assert r["files"] == [[laia["nom"]]]


@pytest.mark.parametrize("sql", ["DELETE FROM factures", "SELECT 1; DROP TABLE factures", "PRAGMA table_info(factures)"])
def test_el_xat_no_escriu(sql, carregada):
    with pytest.raises(ValueError):
        chat.consulta_sql(sql, 1)


def test_esborrar_document_esborra_les_factures(tmp_path, monkeypatch):
    demo.carrega_sense_ia()
    con = db.connect()
    laia, marc = db.get_client_per_usuari(con, "laia"), db.get_client_per_usuari(con, "marc")
    doc = db.list_documents(con, laia["id"])[0]["id"]
    assert list(demo.UPLOADS.glob(f"{doc}_*"))
    n_abans = len(db.list_factures(con, laia["id"]))
    assert demo.esborra_document(con, laia["id"], doc) == 1
    assert len(db.list_factures(con, laia["id"])) == n_abans - 1
    assert not list(demo.UPLOADS.glob(f"{doc}_*"))
    with pytest.raises(ValueError):   # un document d'un altre client no es pot esborrar des d'aquest
        demo.esborra_document(con, marc["id"], db.list_documents(con, laia["id"])[0]["id"])
    demo.carrega_sense_ia()   # deixa la base de dades com estava per als altres tests
