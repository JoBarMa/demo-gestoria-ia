"""Registres de facturació VeriFactu (RD 1007/2023 i Ordre HAC/1177/2024), generats en local.

- `huella`: l'empremta SHA-256 de cada registre, encadenada amb l'anterior, tal com la defineix l'AEAT a «Detalle de las
  especificaciones técnicas para generación de la huella o hash de los registros de facturación» (comprovada amb els
  exemples oficials a tests/test_verifactu.py).
- `xml_alta`: el registre d'alta en el format de l'esquema SuministroLR.xsd / SuministroInformacion.xsd.
- `url_qr`: la URL que porta el codi QR de la factura.

Res d'això s'envia enlloc: l'app només genera els registres. Enviar-los a l'AEAT (o a un intermediari) és un pas a part.
"""
from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

NS_LR = "https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/tike/cont/ws/SuministroLR.xsd"
NS_SF = "https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/tike/cont/ws/SuministroInformacion.xsd"
ET.register_namespace("sum", NS_LR)
ET.register_namespace("sum1", NS_SF)

# Entorn de proves de l'AEAT: els registres no s'hi envien, així que una URL de producció donaria «no trobada».
URL_QR_PROVES = "https://prewww2.aeat.es/wlpl/TIKE-CONT/ValidarQR"
URL_QR_PRODUCCIO = "https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR"

# Qui fa el programa (el «productor del sistema informàtic»). Per a la demo, dades inventades: en producció hi aniria
# l'empresa que signa la declaració responsable.
SISTEMA = {
    "NombreRazon": "Gestoria amb IA (demo)",
    "NIF": "B00000000",
    "NombreSistemaInformatico": "Gestoria amb IA",
    "IdSistemaInformatico": "GI",
    "Version": "0.1-demo",
    "NumeroInstalacion": "demo-1",
    "TipoUsoPosibleSoloVerifactu": "S",
    "TipoUsoPosibleMultiOT": "S",      # una gestoria emet factures de molts clients amb la mateixa instal·lació
    "IndicadorMultiplesOT": "S",
}

MADRID = ZoneInfo("Europe/Madrid")


def ara() -> str:
    """Data, hora i fus horari de generació del registre: 2026-12-01T16:20:30+01:00."""
    return datetime.now(MADRID).replace(microsecond=0).isoformat()


def data_aeat(iso: str | date) -> str:
    """AAAA-MM-DD → DD-MM-AAAA (format de les dates als registres i al QR)."""
    d = iso if isinstance(iso, date) else date.fromisoformat(iso)
    return d.strftime("%d-%m-%Y")


def importe(x) -> str:
    """Import amb punt decimal i dos decimals, tal com va a l'XML i a l'empremta."""
    return f"{Decimal(str(x)).quantize(Decimal('0.01'))}"


def huella_alta(nif_emisor: str, num_serie: str, data_expedicio: str, tipus_factura: str, quota_total, import_total,
                huella_anterior: str, data_hora_generacio: str) -> str:
    camps = [
        ("IDEmisorFactura", nif_emisor), ("NumSerieFactura", num_serie), ("FechaExpedicionFactura", data_aeat(data_expedicio)),
        ("TipoFactura", tipus_factura), ("CuotaTotal", importe(quota_total)), ("ImporteTotal", importe(import_total)),
        ("Huella", huella_anterior or ""), ("FechaHoraHusoGenRegistro", data_hora_generacio),
    ]
    text = "&".join(f"{k}={str(v).strip()}" for k, v in camps)
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def _sub(parent, ns: str, tag: str, text=None):
    el = ET.SubElement(parent, f"{{{ns}}}{tag}")
    if text is not None:
        el.text = str(text)
    return el


def xml_alta(reg: dict) -> str:
    """Registre d'alta complet (dins del sobre RegFactuSistemaFacturacion, com s'enviaria).

    `reg` té: nif_emisor, nom_emisor, num_serie, data_expedicio (AAAA-MM-DD), tipus_factura, descripcio,
    destinatari {nom, nif}, desglose [{tipus_iva, base, quota}], quota_total, import_total, anterior (None o
    {num_serie, data_expedicio, huella}), data_hora_generacio, huella.
    """
    root = ET.Element(f"{{{NS_LR}}}RegFactuSistemaFacturacion")
    cab = _sub(root, NS_LR, "Cabecera")
    ob = _sub(cab, NS_SF, "ObligadoEmision")
    _sub(ob, NS_SF, "NombreRazon", reg["nom_emisor"])
    _sub(ob, NS_SF, "NIF", reg["nif_emisor"])
    rf = _sub(root, NS_LR, "RegistroFactura")
    alta = _sub(rf, NS_SF, "RegistroAlta")
    _sub(alta, NS_SF, "IDVersion", "1.0")
    idf = _sub(alta, NS_SF, "IDFactura")
    _sub(idf, NS_SF, "IDEmisorFactura", reg["nif_emisor"])
    _sub(idf, NS_SF, "NumSerieFactura", reg["num_serie"])
    _sub(idf, NS_SF, "FechaExpedicionFactura", data_aeat(reg["data_expedicio"]))
    _sub(alta, NS_SF, "NombreRazonEmisor", reg["nom_emisor"])
    _sub(alta, NS_SF, "TipoFactura", reg["tipus_factura"])
    _sub(alta, NS_SF, "DescripcionOperacion", reg["descripcio"][:500])
    dests = _sub(alta, NS_SF, "Destinatarios")
    dd = _sub(dests, NS_SF, "IDDestinatario")
    _sub(dd, NS_SF, "NombreRazon", reg["destinatari"]["nom"][:120])
    _sub(dd, NS_SF, "NIF", reg["destinatari"]["nif"])
    des = _sub(alta, NS_SF, "Desglose")
    for linia in reg["desglose"]:
        det = _sub(des, NS_SF, "DetalleDesglose")
        _sub(det, NS_SF, "Impuesto", "01")                # IVA
        _sub(det, NS_SF, "ClaveRegimen", "01")            # règim general
        _sub(det, NS_SF, "CalificacionOperacion", "S1")   # subjecta i no exempta, sense inversió del subjecte passiu
        _sub(det, NS_SF, "TipoImpositivo", importe(linia["tipus_iva"]))
        _sub(det, NS_SF, "BaseImponibleOimporteNoSujeto", importe(linia["base"]))
        _sub(det, NS_SF, "CuotaRepercutida", importe(linia["quota"]))
    _sub(alta, NS_SF, "CuotaTotal", importe(reg["quota_total"]))
    _sub(alta, NS_SF, "ImporteTotal", importe(reg["import_total"]))
    enc = _sub(alta, NS_SF, "Encadenamiento")
    if reg["anterior"] is None:
        _sub(enc, NS_SF, "PrimerRegistro", "S")
    else:
        ant = _sub(enc, NS_SF, "RegistroAnterior")
        _sub(ant, NS_SF, "IDEmisorFactura", reg["nif_emisor"])
        _sub(ant, NS_SF, "NumSerieFactura", reg["anterior"]["num_serie"])
        _sub(ant, NS_SF, "FechaExpedicionFactura", data_aeat(reg["anterior"]["data_expedicio"]))
        _sub(ant, NS_SF, "Huella", reg["anterior"]["huella"])
    si = _sub(alta, NS_SF, "SistemaInformatico")
    for k, v in SISTEMA.items():
        _sub(si, NS_SF, k, v)
    _sub(alta, NS_SF, "FechaHoraHusoGenRegistro", reg["data_hora_generacio"])
    _sub(alta, NS_SF, "TipoHuella", "01")                 # SHA-256
    _sub(alta, NS_SF, "Huella", reg["huella"])
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def url_qr(nif_emisor: str, num_serie: str, data_expedicio: str, import_total, proves: bool = True) -> str:
    params = {"nif": nif_emisor, "numserie": num_serie, "fecha": data_aeat(data_expedicio), "importe": importe(import_total)}
    return f"{URL_QR_PROVES if proves else URL_QR_PRODUCCIO}?{urlencode(params)}"


def verifica_cadena(registres: list[dict]) -> list[str]:
    """Torna a calcular l'empremta de cada registre (en l'ordre en què es van generar) i comprova que cadascun apunta a
    l'anterior. Retorna la llista de problemes (buida = la cadena és íntegra)."""
    problemes, anterior = [], ""
    for r in registres:
        if (r["huella_anterior"] or "") != anterior:
            problemes.append(f"{r['num_serie']}: no apunta al registre anterior")
        calculada = huella_alta(r["nif_emisor"], r["num_serie"], r["data_expedicio"], r["tipus_factura"],
                                r["quota_total"], r["import_total"], r["huella_anterior"] or "", r["data_hora_generacio"])
        if calculada != r["huella"]:
            problemes.append(f"{r['num_serie']}: l'empremta no quadra (s'han modificat les dades)")
        anterior = r["huella"]
    return problemes
