"""Capa 1: lectura de factures amb Claude (PDF o imatge) -> dades estructurades -> SQLite.

La IA només LLEGEIX. Qui decideix si és emesa o rebuda (comparant NIF), què és deduïble (per categoria) i si
cal revisar-la (validacions + confiança) és el codi.
"""
from __future__ import annotations

import base64
import mimetypes
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field

import db
import validate
from config import CONFIANCA_MINIMA, FALLBACK_BETA, MODEL
from tax import money
from tax.rules_2026 import CATEGORIES, deductibilitat

Categoria = Literal[tuple(CATEGORIES)]  # type: ignore[valid-type]


class Linia(BaseModel):
    base_imposable: float = Field(description="Base imposable d'aquest tipus d'IVA, en euros")
    tipus_iva: float = Field(description="Tipus d'IVA en percentatge: 21, 10, 4 o 0")
    quota_iva: float = Field(description="Quota d'IVA en euros, tal com surt a la factura")
    tipus_retencio: float = Field(description="Retenció d'IRPF en percentatge (15, 7, 19...) o 0 si no n'hi ha")
    import_retencio: float = Field(description="Import de la retenció d'IRPF en euros, positiu, o 0")


class FacturaLlegida(BaseModel):
    nif_emissor: Optional[str] = Field(description="NIF/CIF de qui emet la factura, sense espais ni guions")
    nom_emissor: Optional[str]
    nif_receptor: Optional[str] = Field(description="NIF/CIF del destinatari; null si no hi surt (tiquets)")
    nom_receptor: Optional[str]
    numero: Optional[str] = Field(description="Número de factura o de tiquet")
    data: Optional[str] = Field(description="Data d'expedició en format AAAA-MM-DD")
    concepte: str = Field(description="Resum curt del concepte facturat")
    categoria: Categoria = Field(description="Categoria de la despesa o de l'ingrés")
    es_simplificada: bool = Field(description="true si és un tiquet o factura simplificada sense dades del destinatari")
    linies: list[Linia] = Field(description="Una línia per cada tipus d'IVA diferent")
    total: float = Field(description="Total de la factura (el que es paga), en euros")
    confianca: float = Field(description="La teva confiança en la lectura, de 0 a 1. Baixa-la si el document és borrós o hi ha imports dubtosos")
    observacions: str = Field(description="Només problemes que impedeixin llegir bé una dada (il·legible, borrós, imports que no quadren, "
                                          "dades que falten o contradictòries). Buit si tot és llegible: no comentis arrodoniments normals ni dades correctes")


SYSTEM = """Ets un extractor de dades de factures espanyoles per a una gestoria.
Llegeix el document i omple els camps exactament com hi surten: no calculis ni corregeixis res.
Si un camp no hi és, posa null. Els imports, en euros amb punt decimal (1.234,56 € -> 1234.56).
La retenció d'IRPF va en positiu encara que a la factura surti restant.
Una quota que difereix menys d'un cèntim de base × tipus és un arrodoniment normal, no un problema.
Categories: serveis_professionals (factures que emet la professional pels seus serveis), lloguer, programari,
material_oficina, telefonia_internet, assessoria, formacio_llibres, equips_informatics, publicitat, transport,
subministraments, atencions_clients (àpats o regals amb clients), dietes (àpats propis), altres."""


class ErrorLectura(Exception):
    pass


def _bloc_document(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode()
    mime = mimetypes.guess_type(path.name)[0] or ""
    if mime == "application/pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": data}}
    if mime in ("image/jpeg", "image/png", "image/gif", "image/webp"):
        return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}}
    raise ErrorLectura(f"Format no admès: {path.suffix}")


def llegeix(path: Path, client: anthropic.Anthropic | None = None) -> FacturaLlegida:
    """Una crida a Claude amb el document. Retorna les dades validades contra l'esquema."""
    client = client or anthropic.Anthropic()
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": [_bloc_document(path), {"type": "text", "text": "Extreu les dades d'aquesta factura."}]}],
        output_format=FacturaLlegida,
    )
    if resp.stop_reason == "refusal":
        raise ErrorLectura("El model ha declinat llegir aquest document")
    if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
        raise ErrorLectura(f"Resposta incompleta ({resp.stop_reason})")
    return resp.parsed_output


def a_files(llegida: FacturaLlegida, client_row, document_id: int) -> list[dict]:
    """Converteix la lectura en files de `factures`, amb les decisions que pren el CODI."""
    nif_client = validate.normalitza_nif(client_row["nif"])
    emissor, receptor = validate.normalitza_nif(llegida.nif_emissor), validate.normalitza_nif(llegida.nif_receptor)
    motius = []
    if emissor == nif_client:
        tipus, nif, nom = "emesa", llegida.nif_receptor, llegida.nom_receptor
    else:
        tipus, nif, nom = "rebuda", llegida.nif_emissor, llegida.nom_emissor
        if receptor and receptor != nif_client:
            motius.append(f"el destinatari ({receptor}) no és el client")
        if not receptor and not llegida.es_simplificada:
            motius.append("no surt el NIF del destinatari")
    categoria = llegida.categoria if llegida.categoria in CATEGORIES else "altres"
    if tipus == "emesa":
        categoria = "serveis_professionals"
    elif categoria == "serveis_professionals":
        motius.append("factura rebuda classificada com a ingrés")
        categoria = "altres"
    ded_iva, ded_irpf = deductibilitat(tipus, categoria, llegida.es_simplificada)

    files = []
    for l in llegida.linies or []:
        base, quota, ret = money(l.base_imposable), money(l.quota_iva), money(l.import_retencio)
        files.append({
            "client_id": client_row["id"], "document_id": document_id, "tipus": tipus, "numero": llegida.numero,
            "data": llegida.data, "nif_contrapart": validate.normalitza_nif(nif) or None, "nom_contrapart": nom,
            "concepte": llegida.concepte, "categoria": categoria,
            "base_imposable": float(base), "tipus_iva": float(money(l.tipus_iva)), "quota_iva": float(quota),
            "tipus_retencio": float(money(l.tipus_retencio)), "import_retencio": float(ret),
            "total": float(base + quota - ret), "es_simplificada": int(llegida.es_simplificada),
            "deduible": int(ded_irpf), "deduible_iva": int(ded_iva), "confianca_ia": llegida.confianca, "revisada": 0,
        })
    if not files:
        motius.append("no s'ha llegit cap línia d'imports")
    for f in files:
        motius += validate.problemes_linia(f)
    if files:
        p = validate.problema_total(files, Decimal(str(llegida.total)))
        if p:
            motius.append(p)
    if llegida.confianca < CONFIANCA_MINIMA:
        motius.append(f"confiança baixa de la lectura ({llegida.confianca:.2f})")
    if llegida.observacions.strip():
        motius.append(f"nota de la IA: {llegida.observacions.strip()}")
    motiu = "; ".join(dict.fromkeys(motius)) or None
    for f in files:
        f["motiu_revisio"] = motiu
    return files


def processa(con, client_row, document_id: int, path: Path, client: anthropic.Anthropic | None = None) -> list[int]:
    """Llegeix un document ja registrat, desa les seves files i actualitza l'estat del document."""
    try:
        llegida = llegeix(path, client)
        files = a_files(llegida, client_row, document_id)
    except (ErrorLectura, anthropic.APIError) as e:
        db.set_document_state(con, document_id, "error", str(e)[:500])
        return []
    ids = []
    for f in files:
        if f["nif_contrapart"] and f["numero"] and db.exists_duplicate(con, f["client_id"], f["tipus"], f["nif_contrapart"], f["numero"], document_id):
            f["motiu_revisio"] = "; ".join(filter(None, [f["motiu_revisio"], "possible duplicat (mateix NIF i número)"]))
        ids.append(db.add_factura(con, f))
    db.set_document_state(con, document_id, "llegit")
    return ids
