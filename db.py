"""SQLite: esquema i accés. Un sol fitxer (data/gestoria.db)."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("DB_PATH", ROOT / "data" / "gestoria.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    nom TEXT NOT NULL,
    nif TEXT NOT NULL UNIQUE,
    usuari TEXT UNIQUE,             -- nom d'usuari amb què el client entra a l'app
    tipus TEXT NOT NULL,            -- 'autonom'
    activitat TEXT,
    adreca TEXT,                    -- domicili fiscal (surt a les factures que emet)
    regim_iva TEXT,                 -- 'general'
    regim_irpf TEXT                 -- 'estimacio directa simplificada'
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    fitxer_original TEXT NOT NULL,
    data_pujada TEXT NOT NULL,
    estat TEXT NOT NULL CHECK (estat IN ('pendent','llegit','revisat','error')),
    error TEXT
);
-- Una fila = una línia d'IVA d'una factura (una factura amb dos tipus d'IVA = dues files amb el mateix document).
CREATE TABLE IF NOT EXISTS factures (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    document_id INTEGER REFERENCES documents(id),
    tipus TEXT NOT NULL CHECK (tipus IN ('emesa','rebuda')),
    numero TEXT,
    data TEXT,                      -- AAAA-MM-DD
    nif_contrapart TEXT,
    nom_contrapart TEXT,
    concepte TEXT,
    categoria TEXT,
    base_imposable REAL NOT NULL DEFAULT 0,
    tipus_iva REAL NOT NULL DEFAULT 0,      -- percentatge: 21, 10, 4, 0
    quota_iva REAL NOT NULL DEFAULT 0,
    tipus_retencio REAL NOT NULL DEFAULT 0, -- percentatge: 15, 7, 19, 0
    import_retencio REAL NOT NULL DEFAULT 0,
    total REAL NOT NULL DEFAULT 0,          -- total de la factura (base + IVA - retenció de TOTES les seves línies)
    es_simplificada INTEGER NOT NULL DEFAULT 0,  -- tiquet / factura simplificada sense NIF del destinatari
    deduible INTEGER NOT NULL DEFAULT 1,         -- despesa deduïble a l'IRPF (model 130)
    deduible_iva INTEGER NOT NULL DEFAULT 1,     -- quota d'IVA deduïble (model 303)
    confianca_ia REAL,
    revisada INTEGER NOT NULL DEFAULT 0,
    motiu_revisio TEXT                           -- per què cal revisar-la (validacions o confiança baixa)
);
CREATE TABLE IF NOT EXISTS periodes (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    "any" INTEGER NOT NULL,
    trimestre INTEGER NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    UNIQUE (client_id, "any", trimestre)
);
CREATE TABLE IF NOT EXISTS resultats_models (
    id INTEGER PRIMARY KEY,
    periode_id INTEGER NOT NULL REFERENCES periodes(id),
    model TEXT NOT NULL CHECK (model IN ('303','130')),
    caselles TEXT NOT NULL,         -- JSON
    data_calcul TEXT NOT NULL
);
-- VeriFactu: un registre per factura emesa des de l'app, encadenat amb l'anterior del mateix emissor (empremta SHA-256).
-- Els imports es guarden com a text, exactament com entren a l'empremta.
CREATE TABLE IF NOT EXISTS registres_verifactu (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    document_id INTEGER REFERENCES documents(id),
    nif_emisor TEXT NOT NULL,
    num_serie TEXT NOT NULL,
    data_expedicio TEXT NOT NULL,   -- AAAA-MM-DD
    tipus_factura TEXT NOT NULL,    -- F1 = factura completa
    quota_total TEXT NOT NULL,
    import_total TEXT NOT NULL,
    huella_anterior TEXT,           -- NULL = primer registre de la cadena
    huella TEXT NOT NULL,
    data_hora_generacio TEXT NOT NULL,
    xml TEXT NOT NULL,
    UNIQUE (nif_emisor, num_serie)
);
"""

# Per a la descripció de l'eina del xat
SCHEMA_FOR_CHAT = SCHEMA


def connect(path: Path | str = DB_PATH) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def connect_readonly(path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Connexió en mode només lectura (per al xat)."""
    con = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def init(con: sqlite3.Connection) -> None:
    _migra(con)
    con.executescript(SCHEMA)
    con.commit()


def _migra(con: sqlite3.Connection) -> None:
    """Bases de dades d'una versió anterior: hi afegeix les columnes noves."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(clients)")}
    if cols and "adreca" not in cols:
        con.execute("ALTER TABLE clients ADD COLUMN adreca TEXT")
        con.commit()


def reset(path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Esborra la base de dades i la torna a crear buida."""
    p = Path(path)
    if p.exists():
        p.unlink()
    con = connect(p)
    init(con)
    return con


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------- clients ----------
def add_client(con, nom, nif, activitat, usuari=None, tipus="autonom", regim_iva="general",
               regim_irpf="estimacio directa simplificada", adreca=None, commit=True) -> int:
    cur = con.execute(
        "INSERT INTO clients (nom, nif, usuari, tipus, activitat, adreca, regim_iva, regim_irpf) VALUES (?,?,?,?,?,?,?,?)",
        (nom, nif, usuari, tipus, activitat, adreca, regim_iva, regim_irpf))
    if commit:
        con.commit()
    return cur.lastrowid


def get_client(con, client_id: int | None = None) -> sqlite3.Row | None:
    if client_id is None:
        return con.execute("SELECT * FROM clients ORDER BY id LIMIT 1").fetchone()
    return con.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()


def list_clients(con) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM clients ORDER BY nom").fetchall()


def get_client_per_usuari(con, usuari: str) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM clients WHERE usuari = ?", (usuari,)).fetchone()


# ---------- documents ----------
def add_document(con, client_id: int, fitxer: str, data_pujada: str | None = None, commit: bool = True) -> int:
    cur = con.execute("INSERT INTO documents (client_id, fitxer_original, data_pujada, estat) VALUES (?,?,?, 'pendent')",
                      (client_id, fitxer, data_pujada or now()))
    if commit:
        con.commit()
    return cur.lastrowid


def delete_document(con, client_id: int, doc_id: int) -> int:
    """Esborra un document i les factures que se n'han llegit (només si és d'aquest client). Retorna les factures esborrades."""
    if not con.execute("SELECT 1 FROM documents WHERE id = ? AND client_id = ?", (doc_id, client_id)).fetchone():
        raise ValueError(f"El document {doc_id} no és d'aquest client")
    n = con.execute("DELETE FROM factures WHERE document_id = ? AND client_id = ?", (doc_id, client_id)).rowcount
    con.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    con.commit()
    return n


def set_document_state(con, doc_id: int, estat: str, error: str | None = None, commit: bool = True) -> None:
    con.execute("UPDATE documents SET estat = ?, error = ? WHERE id = ?", (estat, error, doc_id))
    if commit:
        con.commit()


def list_documents(con, client_id: int) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM documents WHERE client_id = ? ORDER BY id", (client_id,)).fetchall()


# ---------- factures ----------
FACTURA_COLS = ["client_id", "document_id", "tipus", "numero", "data", "nif_contrapart", "nom_contrapart", "concepte",
                "categoria", "base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total",
                "es_simplificada", "deduible", "deduible_iva", "confianca_ia", "revisada", "motiu_revisio"]


def add_factura(con, row: dict, commit: bool = True) -> int:
    cols = [c for c in FACTURA_COLS if c in row]
    cur = con.execute(f"INSERT INTO factures ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                      [row[c] for c in cols])
    if commit:
        con.commit()
    return cur.lastrowid


EDITABLE = ["tipus", "numero", "data", "nif_contrapart", "nom_contrapart", "concepte", "categoria", "base_imposable",
            "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total", "es_simplificada", "deduible",
            "deduible_iva", "revisada", "motiu_revisio"]


def update_factura(con, factura_id: int, changes: dict) -> None:
    cols = [c for c in changes if c in EDITABLE]
    if not cols:
        return
    con.execute(f"UPDATE factures SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
                [changes[c] for c in cols] + [factura_id])
    con.commit()


def list_factures(con, client_id: int) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM factures WHERE client_id = ? ORDER BY tipus, data, id", (client_id,)).fetchall()


def factures_between(con, client_id: int, start: str, end: str) -> list[dict]:
    rows = con.execute("SELECT * FROM factures WHERE client_id = ? AND data >= ? AND data <= ? ORDER BY data, id",
                       (client_id, start, end)).fetchall()
    return [dict(r) for r in rows]


def exists_duplicate(con, client_id: int, tipus: str, nif: str, numero: str, exclude_document: int | None = None) -> bool:
    q = "SELECT 1 FROM factures WHERE client_id = ? AND tipus = ? AND nif_contrapart = ? AND numero = ?"
    args: list = [client_id, tipus, nif, numero]
    if exclude_document is not None:
        q += " AND (document_id IS NULL OR document_id != ?)"
        args.append(exclude_document)
    return con.execute(q, args).fetchone() is not None


# ---------- períodes i resultats ----------
def get_or_create_periode(con, client_id: int, any_: int, trimestre: int) -> int:
    row = con.execute('SELECT id FROM periodes WHERE client_id = ? AND "any" = ? AND trimestre = ?',
                      (client_id, any_, trimestre)).fetchone()
    if row:
        return row["id"]
    cur = con.execute('INSERT INTO periodes (client_id, "any", trimestre) VALUES (?,?,?)', (client_id, any_, trimestre))
    con.commit()
    return cur.lastrowid


def save_resultat(con, periode_id: int, model: str, caselles: dict) -> None:
    con.execute("DELETE FROM resultats_models WHERE periode_id = ? AND model = ?", (periode_id, model))
    con.execute("INSERT INTO resultats_models (periode_id, model, caselles, data_calcul) VALUES (?,?,?,?)",
                (periode_id, model, json.dumps(caselles, ensure_ascii=False), now()))
    con.commit()


def get_resultat(con, periode_id: int, model: str) -> dict | None:
    row = con.execute("SELECT caselles, data_calcul FROM resultats_models WHERE periode_id = ? AND model = ?",
                      (periode_id, model)).fetchone()
    if not row:
        return None
    return {"caselles": json.loads(row["caselles"]), "data_calcul": row["data_calcul"]}


# ---------- VeriFactu ----------
REGISTRE_COLS = ["client_id", "document_id", "nif_emisor", "num_serie", "data_expedicio", "tipus_factura", "quota_total",
                 "import_total", "huella_anterior", "huella", "data_hora_generacio", "xml"]


def add_registre(con, row: dict, commit: bool = True) -> int:
    cur = con.execute(f"INSERT INTO registres_verifactu ({', '.join(REGISTRE_COLS)}) VALUES ({', '.join('?' * len(REGISTRE_COLS))})",
                      [row.get(c) for c in REGISTRE_COLS])
    if commit:
        con.commit()
    return cur.lastrowid


def list_registres(con, nif_emisor: str) -> list[sqlite3.Row]:
    """Tots els registres d'un emissor, en l'ordre en què es van generar (l'ordre de la cadena)."""
    return con.execute("SELECT * FROM registres_verifactu WHERE nif_emisor = ? ORDER BY id", (nif_emisor,)).fetchall()


def registre_del_document(con, doc_id: int) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM registres_verifactu WHERE document_id = ?", (doc_id,)).fetchone()
