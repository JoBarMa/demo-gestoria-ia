import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def expected():
    return json.loads((ROOT / "fake_data" / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def factures(expected):
    """Les factures de expected.json com si fossin files de la taula `factures` (amb id)."""
    rows = []
    for i, f in enumerate(expected["factures"], start=1):
        r = dict(f)
        r["id"] = i
        rows.append(r)
    return rows
