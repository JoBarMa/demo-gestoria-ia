"""Dades de demo: 4 autònoms inventats amb les factures de 2025 i 2026 (vegeu fake_data/generate.py).

- carrega_sense_ia: esborra la base de dades i hi posa els 4 clients amb les factures ja llegides (dades exactes de
  fake_data/expected.json) de 2025 1T a 2026 3T. Les de 2026 4T es queden en PDF per pujar-les a la demo.
- carrega_amb_ia: el mateix, però un període d'un client el llegeix Claude (per comprovar la lectura: check_demo.py).
"""
from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

import db
import extract

ROOT = Path(__file__).parent
DEMO_DIR = ROOT / "data" / "demo_invoices"
UPLOADS = Path(os.environ.get("UPLOADS_DIR", ROOT / "data" / "uploads"))
EXPECTED = ROOT / "fake_data" / "expected.json"


def expected() -> dict:
    return json.loads(EXPECTED.read_text(encoding="utf-8"))


def fitxer_demo(usuari: str, f: dict) -> Path:
    """data/demo_invoices/<usuari>/<any>-<t>T/<fitxer>"""
    a, t = f["periode"].split("-")
    return DEMO_DIR / usuari / f"{a}-{t}T" / f["fitxer"]


def pujada(f: dict) -> str:
    """Data de pujada simulada: uns dies després de la data de la factura."""
    from datetime import date, timedelta
    d = date.fromisoformat(f["data"]) + timedelta(days=3)
    return f"{d.isoformat()}T10:00:00"


def reset_amb_clients() -> tuple:
    exp = expected()
    if UPLOADS.exists():
        shutil.rmtree(UPLOADS)
    UPLOADS.mkdir(parents=True)
    con = db.reset()
    ids = {}
    for c in exp["clients"]:
        ids[c["usuari"]] = db.add_client(con, c["nom"], c["nif"], c["activitat"], usuari=c["usuari"],
                                        adreca=c.get("adreca"), commit=False)
    con.commit()
    return con, ids, exp


def carrega_sense_ia() -> int:
    con, ids, exp = reset_amb_clients()
    n = 0
    for c in exp["clients"]:
        for f in c["factures"]:
            if not f["carregada"]:
                continue
            doc = db.add_document(con, ids[c["usuari"]], f["fitxer"], data_pujada=pujada(f), commit=False)
            shutil.copy(fitxer_demo(c["usuari"], f), UPLOADS / f"{doc}_{f['fitxer']}")
            row = {k: v for k, v in f.items() if k not in ("fitxer", "periode", "carregada")}
            for k in ("base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total"):
                row[k] = float(row[k])
            row.update(client_id=ids[c["usuari"]], document_id=doc, confianca_ia=1.0, revisada=1,
                       es_simplificada=int(f["es_simplificada"]), deduible=int(f["deduible"]), deduible_iva=int(f["deduible_iva"]))
            db.add_factura(con, row, commit=False)
            db.set_document_state(con, doc, "revisat", commit=False)
            n += 1
    con.commit()
    con.close()
    return n


def esborra_document(con, client_id: int, doc_id: int) -> int:
    """Esborra el document, les seves factures i el fitxer pujat. Una factura emesa amb registre VeriFactu no es pot
    esborrar: la cadena de registres quedaria trencada (s'hauria d'anul·lar amb un registre d'anul·lació)."""
    if db.registre_del_document(con, doc_id):
        raise ValueError(f"El document {doc_id} és una factura emesa amb registre VeriFactu: no es pot esborrar.")
    n = db.delete_document(con, client_id, doc_id)
    for p in UPLOADS.glob(f"{doc_id}_*"):
        p.unlink()
    return n


def registra(con, client, nom: str, contingut: bytes) -> tuple[int, Path]:
    doc = db.add_document(con, client["id"], nom)
    path = UPLOADS / f"{doc}_{Path(nom).name}"
    path.write_bytes(contingut)
    return doc, path


def llegeix_pendents(con_factory, client, docs: list[tuple[int, Path]], on_done=None, workers: int = 4) -> None:
    """Llegeix diversos documents en paral·lel (una connexió SQLite per fil)."""
    api = anthropic.Anthropic()

    def treball(item):
        doc, path = item
        con = con_factory()
        try:
            extract.processa(con, client, doc, path, api)
        finally:
            con.close()
        return doc

    with ThreadPoolExecutor(workers) as ex:
        for doc in ex.map(treball, docs):
            if on_done:
                on_done(doc)


def carrega_amb_ia(usuari: str = "laia", periode: str = "2026-1", on_done=None) -> int:
    """Carrega les dades exactes de tothom menys un període d'un client, que el llegeix Claude des dels PDF."""
    carrega_sense_ia()
    con = db.connect()
    client = db.get_client_per_usuari(con, usuari)
    c = next(c for c in expected()["clients"] if c["usuari"] == usuari)
    fs = [f for f in c["factures"] if f["periode"] == periode]
    numeros = {f["numero"] for f in fs}
    for r in con.execute("SELECT document_id FROM factures WHERE client_id = ? AND numero IN (%s)" % ",".join("?" * len(numeros)),
                         [client["id"], *numeros]).fetchall():
        esborra_document(con, client["id"], r["document_id"])
    docs = [registra(con, client, f["fitxer"], fitxer_demo(usuari, f).read_bytes()) for f in fs]
    con.close()
    llegeix_pendents(db.connect, client, docs, on_done)
    return len(docs)
