"""Regenera aeat/dissenys.py a partir dels dissenys de registre oficials de l'AEAT exportats a CSV (un full per fitxer).

Ús: python aeat/genera_dissenys.py <carpeta_amb_els_csv> aeat/dissenys.py
Fonts: sede.agenciatributaria.gob.es → Diseños de registro → DR303e26v101.xlsx (303, 2026) i DR130e15v12.xls (130).
"""
import csv, re, sys, pprint
D = sys.argv[1]
def spec(fname, ccol=6, first=False):
    rows = []
    for r in csv.reader(open(f"{D}/{fname}", encoding="utf-8")):
        if len(r) < 5 or not r[0].strip().isdigit() or not r[1].strip().isdigit(): continue
        if "Comp" in fname: pass
        if r[3].strip() not in ("An","A","Num","N") or not r[2].strip().isdigit(): continue
        num, pos, ln, typ = int(r[0]), int(r[1]), int(r[2]), r[3].strip()
        desc = r[4].replace("\n", " ").strip()
        cont = (r[ccol] if len(r) > ccol else "").replace("\n", " ").strip()
        m = re.findall(r"\[\s*(\d+)\s*\]", desc)
        box = (m[0] if first else m[-1]).zfill(2) if m else None
        k = re.search(r'Constante\s+"+([^"]+)"', cont)
        const = k.group(1) if k else None
        if const is None:  # p. ex. casella 169: '"00050". Nota 7.' (constant sense la paraula «Constante»)
            k = re.fullmatch(r'"+(\d+)"+\.?\s*(Nota\s*\d+\.?)?', cont)
            const = k.group(1) if k and len(k.group(1)) == ln else None
        rows.append((pos, ln, typ, box, const, re.sub(r"\s+", " ", desc)[:90]))
    # contiguity check
    p = 1
    for pos, ln, *_ in rows:
        assert pos == p, (fname, pos, p); p += ln
    return rows, p - 1
out = ["# Generat amb scripts a partir dels dissenys de registre oficials de l'AEAT (no editar a mà).",
       "# 303: DR303e26v101.xlsx (exercici 2026). 130: DR130e15v12.xls (versió 1.2, vigent).",
       "# Cada camp: (posició, longitud, tipus, casella o None, constant o None, descripció)", ""]
for name, f, sh in [("P303_01", "DR303e26v101.xlsx.DP30301.csv", (6, False)), ("P303_03", "DR303e26v101.xlsx.DP30303.csv", (6, False)),
                    ("P130_01", "DR130e15v12.xls.DR 13001.csv", (5, True))]:
    rows, total = spec(f, *sh)
    out.append(f"{name}_LEN = {total}")
    out.append(f"{name} = " + pprint.pformat(rows, width=140))
    out.append("")
open(sys.argv[2], "w").write("\n".join(out))
