"""Càrrega de les dades de demo: esborra la base de dades, crea l'autònoma inventada i hi posa les factures.

- amb IA: registra cada fitxer de data/demo_invoices i el fa llegir a Claude (el flux real de la demo);
- sense IA: copia les dades exactes de fake_data/expected.json (per assajar sense clau o sense connexió).
"""
from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

import db
import extract

ROOT = Path(__file__).parent
DEMO_DIR = ROOT / "data" / "demo_invoices"
UPLOADS = ROOT / "data" / "uploads"
EXPECTED = ROOT / "fake_data" / "expected.json"


def expected() -> dict:
    return json.loads(EXPECTED.read_text(encoding="utf-8"))


def reset_amb_client():
    exp = expected()
    if UPLOADS.exists():
        shutil.rmtree(UPLOADS)
    UPLOADS.mkdir(parents=True)
    con = db.reset()
    c = exp["client"]
    client_id = db.add_client(con, c["nom"], c["nif"], c["activitat"])
    return con, db.get_client(con, client_id), exp


def carrega_sense_ia() -> int:
    con, client, exp = reset_amb_client()
    for f in exp["factures"]:
        doc = db.add_document(con, client["id"], f["fitxer"])
        shutil.copy(DEMO_DIR / f["fitxer"], UPLOADS / f"{doc}_{f['fitxer']}")
        row = {k: v for k, v in f.items() if k != "fitxer"}
        for k in ("base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total"):
            row[k] = float(row[k])
        row.update(client_id=client["id"], document_id=doc, confianca_ia=1.0, revisada=0,
                   es_simplificada=int(f["es_simplificada"]), deduible=int(f["deduible"]), deduible_iva=int(f["deduible_iva"]))
        db.add_factura(con, row)
        db.set_document_state(con, doc, "llegit")
    return len(exp["factures"])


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


def carrega_amb_ia(on_done=None) -> int:
    con, client, exp = reset_amb_client()
    docs = [registra(con, client, f["fitxer"], (DEMO_DIR / f["fitxer"]).read_bytes()) for f in exp["factures"]]
    con.close()
    llegeix_pendents(db.connect, client, docs, on_done)
    return len(docs)
