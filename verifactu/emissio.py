"""Emetre una factura des de l'app: número correlatiu, registre VeriFactu encadenat, PDF amb el QR, i les línies a la
taula de factures (així compta per al 303 i el 130 com qualsevol altra factura emesa)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import db
import demo
import validate
from tax import money
from tax.rules_2026 import deductibilitat

from . import registre
from .pdf import factura_pdf

TIPUS_IVA = (21, 10, 4)
CATEGORIA = "serveis_professionals"


def serie(any_: int) -> str:
    """Sèrie pròpia de les factures emeses amb l'app (separada de la numeració que el client feia servir abans)."""
    return f"V{any_}-"


def seguent_numero(con, nif: str, any_: int) -> str:
    n = con.execute("SELECT COUNT(*) FROM registres_verifactu WHERE nif_emisor = ? AND num_serie LIKE ?",
                    (nif, serie(any_) + "%")).fetchone()[0]
    return f"{serie(any_)}{n + 1:03d}"


def calcula_imports(linies: list[dict], tipus_retencio) -> dict:
    """Desglossament per tipus d'IVA, quota per tipus (arrodonida a cèntims), retenció i total a pagar."""
    per_tipus: dict[Decimal, Decimal] = {}
    for l in linies:
        t = Decimal(str(l["tipus_iva"]))
        per_tipus[t] = per_tipus.get(t, Decimal(0)) + money(l["base"])
    desglose = [{"tipus_iva": t, "base": b, "quota": money(b * t / 100)} for t, b in sorted(per_tipus.items(), reverse=True)]
    base_total = sum((x["base"] for x in desglose), Decimal(0))
    quota_total = sum((x["quota"] for x in desglose), Decimal(0))
    ret = Decimal(str(tipus_retencio))
    retencio = money(base_total * ret / 100)
    return {"desglose": desglose, "base_total": base_total, "quota_total": quota_total,
            "import_total": base_total + quota_total,          # ImporteTotal de VeriFactu: base + IVA, sense restar la retenció
            "tipus_retencio": ret, "retencio": retencio, "total": base_total + quota_total - retencio}


def comprova(con, client, destinatari: dict, data: str, linies: list[dict], tipus_retencio) -> list[str]:
    errors = []
    if not (destinatari.get("nom") or "").strip():
        errors.append("Falta el nom del client a qui factures.")
    nif = validate.normalitza_nif(destinatari.get("nif"))
    if not validate.valida_nif(nif):
        errors.append(f"El NIF del client no és vàlid ({destinatari.get('nif') or 'buit'}).")
    elif nif == validate.normalitza_nif(client["nif"]):
        errors.append("No et pots fer una factura a tu mateix.")
    if not linies:
        errors.append("Afegeix com a mínim una línia.")
    for i, l in enumerate(linies, 1):
        if not (l.get("concepte") or "").strip():
            errors.append(f"Línia {i}: falta el concepte.")
        if not l.get("base") or money(l["base"]) <= 0:
            errors.append(f"Línia {i}: la base ha de ser més gran que zero.")
        if int(l.get("tipus_iva") or 0) not in TIPUS_IVA:
            errors.append(f"Línia {i}: l'IVA ha de ser 21, 10 o 4 %.")
    d = date.fromisoformat(data)
    if d > date.today():
        errors.append("La data no pot ser futura: una factura s'expedeix el dia que es fa.")
    darrer = con.execute("SELECT data_expedicio, num_serie FROM registres_verifactu WHERE nif_emisor = ? AND num_serie LIKE ? "
                         "ORDER BY id DESC LIMIT 1", (client["nif"], serie(d.year) + "%")).fetchone()
    if darrer and data < darrer["data_expedicio"]:
        errors.append(f"La data no pot ser anterior a la de l'última factura de la sèrie ({darrer['num_serie']}, "
                      f"{registre.data_aeat(darrer['data_expedicio'])}): la numeració ha de seguir l'ordre de les dates.")
    if Decimal(str(tipus_retencio)) < 0:
        errors.append("La retenció no pot ser negativa.")
    return errors


def emet_factura(con, client, destinatari: dict, data: str, linies: list[dict], tipus_retencio) -> dict:
    """Emet la factura (tot o res). Retorna num_serie, document_id, huella, xml, pdf (bytes) i url_qr."""
    errors = comprova(con, client, destinatari, data, linies, tipus_retencio)
    if errors:
        raise ValueError(" ".join(errors))
    nif_client = client["nif"]
    dest = {"nom": destinatari["nom"].strip(), "nif": validate.normalitza_nif(destinatari["nif"]),
            "adreca": (destinatari.get("adreca") or "").strip()}
    linies = [{"concepte": l["concepte"].strip(), "base": money(l["base"]), "tipus_iva": Decimal(str(int(l["tipus_iva"])))}
              for l in linies]
    imp = calcula_imports(linies, tipus_retencio)
    num = seguent_numero(con, nif_client, date.fromisoformat(data).year)
    regs = db.list_registres(con, nif_client)
    anterior = regs[-1] if regs else None
    generat = registre.ara()
    huella = registre.huella_alta(nif_client, num, data, "F1", imp["quota_total"], imp["import_total"],
                                  anterior["huella"] if anterior else "", generat)
    reg = {"nif_emisor": nif_client, "nom_emisor": client["nom"], "num_serie": num, "data_expedicio": data,
           "tipus_factura": "F1", "descripcio": " · ".join(l["concepte"] for l in linies), "destinatari": dest,
           "desglose": imp["desglose"], "quota_total": imp["quota_total"], "import_total": imp["import_total"],
           "anterior": ({"num_serie": anterior["num_serie"], "data_expedicio": anterior["data_expedicio"],
                         "huella": anterior["huella"]} if anterior else None),
           "data_hora_generacio": generat, "huella": huella}
    xml = registre.xml_alta(reg)
    url = registre.url_qr(nif_client, num, data, imp["import_total"])
    pdf = factura_pdf({"emisor": {"nom": client["nom"], "nif": nif_client, "adreca": client["adreca"] if "adreca" in client.keys() else None},
                       "destinatari": dest, "num_serie": num, "data": data, "linies": linies, **imp, "url_qr": url})
    try:
        doc = db.add_document(con, client["id"], f"{num}.pdf", commit=False)
        db.set_document_state(con, doc, "revisat", commit=False)
        iva, irpf = deductibilitat("emesa", CATEGORIA, False)
        for dsg in imp["desglose"]:
            db.add_factura(con, {
                "client_id": client["id"], "document_id": doc, "tipus": "emesa", "numero": num, "data": data,
                "nif_contrapart": dest["nif"], "nom_contrapart": dest["nom"],
                "concepte": " · ".join(l["concepte"] for l in linies if l["tipus_iva"] == dsg["tipus_iva"]),
                "categoria": CATEGORIA, "base_imposable": float(dsg["base"]), "tipus_iva": float(dsg["tipus_iva"]),
                "quota_iva": float(dsg["quota"]), "tipus_retencio": float(imp["tipus_retencio"]),
                "import_retencio": float(money(dsg["base"] * imp["tipus_retencio"] / 100)), "total": float(imp["total"]),
                "es_simplificada": 0, "deduible": int(irpf), "deduible_iva": int(iva), "confianca_ia": 1.0, "revisada": 1,
            }, commit=False)
        db.add_registre(con, {"client_id": client["id"], "document_id": doc, "nif_emisor": nif_client, "num_serie": num,
                              "data_expedicio": data, "tipus_factura": "F1", "quota_total": registre.importe(imp["quota_total"]),
                              "import_total": registre.importe(imp["import_total"]),
                              "huella_anterior": anterior["huella"] if anterior else None, "huella": huella,
                              "data_hora_generacio": generat, "xml": xml}, commit=False)
        demo.UPLOADS.mkdir(parents=True, exist_ok=True)
        (demo.UPLOADS / f"{doc}_{num}.pdf").write_bytes(pdf)
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {"num_serie": num, "document_id": doc, "huella": huella, "xml": xml, "pdf": pdf, "url_qr": url, **imp}


def verifica(con, nif: str) -> list[str]:
    return registre.verifica_cadena([dict(r) for r in db.list_registres(con, nif)])
