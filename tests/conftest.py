import json
import os
import sys
import tempfile
from pathlib import Path

# Base de dades i carpeta de fitxers temporals: els tests no toquen mai data/gestoria.db ni data/uploads
_TMP = Path(tempfile.mkdtemp(prefix="gestoria-tests-"))
os.environ["DB_PATH"] = str(_TMP / "test.db")
os.environ["UPLOADS_DIR"] = str(_TMP / "uploads")

import pytest  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def tot():
    """fake_data/expected.json sencer: 5 clients (un sense historial), totes les factures i els resultats esperats de cada trimestre."""
    return json.loads((ROOT / "fake_data" / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def expected(tot):
    """La Laia, 1r trimestre de 2026 (la llista feta a mà): {"client", "factures", "resultats": {"303", "130"}}."""
    laia = next(c for c in tot["clients"] if c["usuari"] == "laia")
    return {"client": {k: laia[k] for k in ("nom", "nif", "activitat")},
            "factures": [f for f in laia["factures"] if f["periode"] == "2026-1"],
            "resultats": laia["resultats"]["2026-1"]}


@pytest.fixture(scope="session")
def factures(expected):
    """Les factures de la Laia 1T 2026 com si fossin files de la taula `factures` (amb id)."""
    rows = []
    for i, f in enumerate(expected["factures"], start=1):
        r = dict(f)
        r["id"] = i
        rows.append(r)
    return rows


@pytest.fixture(scope="session")
def carregada():
    """Base de dades de prova amb les dades exactes dels 5 clients."""
    import demo
    demo.carrega_sense_ia()
    return True
