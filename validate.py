"""Validacions de les dades llegides: NIF/NIE/CIF, quadratura d'imports i duplicats."""
from __future__ import annotations

import re
from decimal import Decimal

from tax import d, money

LLETRES_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"
TOL = Decimal("0.01")


def normalitza_nif(nif: str | None) -> str:
    return re.sub(r"[\s\-.]", "", (nif or "")).upper().removeprefix("ES")


def valida_nif(nif: str | None) -> bool:
    """DNI (8 xifres + lletra), NIE (X/Y/Z + 7 xifres + lletra) o CIF (lletra + 7 xifres + control)."""
    n = normalitza_nif(nif)
    if re.fullmatch(r"\d{8}[A-Z]", n):
        return LLETRES_DNI[int(n[:8]) % 23] == n[8]
    if re.fullmatch(r"[XYZ]\d{7}[A-Z]", n):
        num = "XYZ".index(n[0]) * 10**7 + int(n[1:8])
        return LLETRES_DNI[num % 23] == n[8]
    if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", n):
        digits = n[1:8]
        a = sum(int(digits[i]) for i in (1, 3, 5))
        b = 0
        for i in (0, 2, 4, 6):
            x = int(digits[i]) * 2
            b += x // 10 + x % 10
        control = (10 - (a + b) % 10) % 10
        if n[0] in "PQRSNW":          # entitats: control amb lletra
            return n[8] == "JABCDEFGHI"[control]
        if n[0] in "ABEH":            # societats: control amb xifra
            return n[8] == str(control)
        return n[8] in (str(control), "JABCDEFGHI"[control])
    return False


def lletra_dni(num: int) -> str:
    return LLETRES_DNI[num % 23]


def control_cif(lletra: str, set_xifres: str) -> str:
    a = sum(int(set_xifres[i]) for i in (1, 3, 5))
    b = sum((int(set_xifres[i]) * 2) // 10 + (int(set_xifres[i]) * 2) % 10 for i in (0, 2, 4, 6))
    control = (10 - (a + b) % 10) % 10
    return "JABCDEFGHI"[control] if lletra in "PQRSNW" else str(control)


def problemes_linia(f: dict) -> list[str]:
    """Comprovacions d'una línia (una fila de `factures`)."""
    out = []
    if not valida_nif(f.get("nif_contrapart")) and not (f.get("es_simplificada") and not f.get("nif_contrapart")):
        out.append(f"NIF de la contrapart no vàlid ({f.get('nif_contrapart') or 'buit'})")
    base, tipus, quota = d(f.get("base_imposable")), d(f.get("tipus_iva")), d(f.get("quota_iva"))
    if abs(money(base * tipus / 100) - quota) > TOL:
        out.append(f"base × tipus ({money(base * tipus / 100)}) no quadra amb la quota ({quota})")
    tr, ret = d(f.get("tipus_retencio")), d(f.get("import_retencio"))
    if abs(money(base * tr / 100) - ret) > TOL:
        out.append(f"base × retenció ({money(base * tr / 100)}) no quadra amb la retenció ({ret})")
    if not f.get("data"):
        out.append("falta la data")
    if not f.get("numero") and not f.get("es_simplificada"):
        out.append("falta el número de factura")
    return out


def problema_total(linies: list[dict], total: Decimal) -> str | None:
    """base + quota − retenció de totes les línies ≈ total de la factura."""
    s = sum((d(f["base_imposable"]) + d(f["quota_iva"]) - d(f["import_retencio"]) for f in linies), Decimal("0"))
    if abs(money(s) - money(total)) > TOL:
        return f"base + IVA − retenció ({money(s)}) no quadra amb el total ({money(total)})"
    return None
