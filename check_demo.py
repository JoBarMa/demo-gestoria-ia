"""Comprova els criteris d'acabat que necessiten l'API (gasta crèdit: uns cèntims).

    python check_demo.py lectura [usuari] [període]   # Claude llegeix un període d'un client (per defecte laia 2026-1)
                                                      # i es compara camp a camp amb expected.json
    python check_demo.py xat [usuari]                 # fa les preguntes de prova i les compara amb la pantalla

Atenció: tots dos reinicien la base de dades local amb les dades de demo.
"""
from __future__ import annotations

import sys
from decimal import Decimal

import db
import demo
import trimestre

CAMPS = ["tipus", "numero", "data", "nif_contrapart", "concepte", "categoria", "base_imposable", "tipus_iva", "quota_iva",
         "tipus_retencio", "import_retencio", "total", "es_simplificada", "deduible", "deduible_iva"]
NUMERICS = {"base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total"}


def lectura(usuari: str = "laia", periode: str = "2026-1"):
    print(f"Llegint amb Claude les factures de {usuari} {periode}…")
    demo.carrega_amb_ia(usuari, periode, on_done=lambda d: print(".", end="", flush=True))
    print()
    con = db.connect()
    c = next(c for c in demo.expected()["clients"] if c["usuari"] == usuari)
    per_fitxer = {f["fitxer"]: f for f in c["factures"] if f["periode"] == periode}
    client = db.get_client_per_usuari(con, usuari)
    docs = {d["id"]: d for d in con.execute("SELECT * FROM documents WHERE client_id = ? AND fitxer_original IN (%s)"
                                            % ",".join("?" * len(per_fitxer)), [client["id"], *per_fitxer])}
    files = [dict(r) for r in con.execute("SELECT * FROM factures WHERE client_id = ?", (client["id"],))]
    ok = total = 0
    errors = []
    marcades = 0
    for doc_id, doc in docs.items():
        e = per_fitxer[doc["fitxer_original"]]
        rows = [r for r in files if r["document_id"] == doc_id]
        if doc["estat"] == "error" or not rows:
            total += len(CAMPS); errors.append((doc["fitxer_original"], "no llegit", doc["error"])); continue
        r = rows[0]
        if r["motiu_revisio"]:
            marcades += 1
        for camp in CAMPS:
            if camp == "concepte":
                continue  # text lliure: no es compara
            total += 1
            a, b = r[camp], e[camp]
            if camp in NUMERICS:
                igual = Decimal(str(a)).quantize(Decimal("0.01")) == Decimal(str(b)).quantize(Decimal("0.01"))
            elif isinstance(b, bool):
                igual = bool(a) == b
            else:
                igual = str(a or "").upper() == str(b or "").upper()
            if igual:
                ok += 1
            else:
                errors.append((doc["fitxer_original"], camp, f"llegit {a!r} · esperat {b!r} · marcada per revisar: {bool(r['motiu_revisio'])}"))
    print(f"Camps encertats: {ok}/{total} = {ok / total:.1%}  ·  factures marcades per revisar: {marcades}")
    for e in errors:
        print("  ✗", *e)
    sense_marca = [e for e in errors if "marcada per revisar: False" in str(e[2])]
    print("Errors NO marcats per revisar:", len(sense_marca))


PREGUNTES = [
    "Quant IVA hauré de pagar aquest trimestre?",
    "Quina és la meva despesa més gran?",
    "Quant he gastat en programari?",
    "Quines factures estan pendents de revisar?",
    "Quant he facturat a cada client?",
]


def xat(usuari: str = "laia", periode: str = "2026-3"):
    import chat
    demo.carrega_sense_ia()
    con = db.connect()
    client = db.get_client_per_usuari(con, usuari)
    any_, trim = map(int, periode.split("-"))
    r = trimestre.calcula(con, client["id"], any_, trim, desa=False)
    print(f"Pantalla: 303 a ingressar {chat.euros(r['303']['a_ingressar'])} · 130 a ingressar {chat.euros(r['130']['a_ingressar'])}\n")
    for p in PREGUNTES:
        msgs = [{"role": "user", "content": p}]
        eines = []
        resp = chat.respon(msgs, client, any_, trim, on_tool=lambda n, i: eines.append(n))
        print(f"### {p}\n[eines: {', '.join(eines)}]\n{resp}\n")


if __name__ == "__main__":
    {"lectura": lectura, "xat": xat}[sys.argv[1] if len(sys.argv) > 1 else "lectura"](*sys.argv[2:])
