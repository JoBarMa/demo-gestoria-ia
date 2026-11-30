"""Fitxers oficials d'importació dels models 303 i 130 (format «diseño de registro» de l'AEAT).

NOMÉS GENERA EL FITXER. No es connecta a l'AEAT ni presenta res: el fitxer es pot importar al formulari de la Seu
electrònica (botó «Importar»), revisar-lo allà i, si un professional ho decideix, presentar-lo des d'allà.

Format: text d'amplada fixa, ISO-8859-1, sense salts de línia.
- Sobre: <T{model}0{exercici}{període}0000><AUX>…</AUX>{pàgines}</T{model}0{exercici}{període}0000>
- Num: xifres alineades a la dreta amb zeros; imports = 15 enters + 2 decimals sense separador (17 posicions).
- N: com Num, però un import negatiu porta una «N» a la primera posició.
- An / A: alineats a l'esquerra amb blancs; només lletres, xifres i blancs.
Les posicions de cada camp surten de aeat/dissenys.py, generat dels fulls oficials.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from tax import money

from . import dissenys as D

ENCODING = "iso-8859-1"
VERSIO_PROGRAMA = "0100"   # 4 posicions; camp per a les entitats desenvolupadores de programari


# ---------- formats de camp ----------
def text(valor: str, longitud: int) -> str:
    """Camp An: majúscules, sense accents (excepte Ñ i Ç), només lletres, xifres i blancs."""
    s = (valor or "").upper().replace("Ñ", "\0").replace("Ç", "\1")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = s.replace("\0", "Ñ").replace("\1", "Ç")
    s = re.sub(r"[^A-Z0-9ÑÇ ]", " ", s)
    s = re.sub(r" +", " ", s).strip()
    return s[:longitud].ljust(longitud)


def numero(valor, longitud: int, amb_signe: bool) -> str:
    """Camp Num / N amb 2 decimals implícits: 17 posicions = 15 enters + 2 decimals ("00000000000123456" = 1.234,56);
    el % de la casella 65 té 5 posicions = 3 + 2 ("10000" = 100 %)."""
    unitats = int(money(valor) * 100)
    if unitats < 0:
        if not amb_signe:
            raise ValueError(f"Import negatiu {valor} en un camp sense signe")
        s = "N" + str(-unitats).zfill(longitud - 1)
    else:
        s = str(unitats).zfill(longitud)
    if len(s) != longitud:
        raise ValueError(f"L'import {valor} no cap en {longitud} posicions")
    return s


def pagina(disseny: list[tuple], longitud_total: int, caselles: dict[str, object], camps: dict[int, str]) -> str:
    """Omple una pàgina. `caselles`: número de casella → import. `camps`: posició → valor ja en text (per als camps sense
    casella: NIF, nom, període, marques…). Els camps buits queden a zeros (Num/N) o blancs (An/A)."""
    out = []
    for pos, lon, tipus, casella, constant, _desc in disseny:
        if constant is not None:
            v = constant
        elif pos in camps:
            v = camps[pos]
            v = v.ljust(lon) if tipus in ("An", "A") else v.rjust(lon, "0")
        elif casella is not None and casella in caselles:
            v = numero(caselles[casella], lon, amb_signe=(tipus == "N"))
        else:
            v = "0" * lon if tipus in ("Num", "N") else " " * lon
        if len(v) != lon:
            raise ValueError(f"Camp a la posició {pos}: «{v}» no fa {lon} posicions")
        out.append(v)
    s = "".join(out)
    assert len(s) == longitud_total, (len(s), longitud_total)
    return s


def sobre(model: str, exercici: int, periode: str, pagines: list[str]) -> str:
    """Capçalera <T…><AUX>…</AUX> + pàgines + tancament (fulls DP30300 i «DR 13000»)."""
    tag = f"{model}0{exercici}{periode}0000"
    aux = "<AUX>" + " " * 70 + VERSIO_PROGRAMA + " " * 4 + " " * 9 + " " * 213 + "</AUX>"
    s = f"<T{tag}>" + aux
    assert len(s) == 328, len(s)       # el contingut comença a la posició 329
    return s + "".join(pagines) + f"</T{tag}>"


def cognoms_i_nom(nom_complet: str) -> tuple[str, str]:
    """«Laia Ferrer Inventada» → ("FERRER INVENTADA", "LAIA"). Suposa nom d'una paraula seguit dels cognoms."""
    parts = (nom_complet or "").split()
    return (" ".join(parts[1:]), parts[0]) if len(parts) > 1 else (nom_complet, "")


def _caselles(resultat: dict) -> dict[str, str]:
    return {num: c["import"] for num, c in resultat["caselles"].items()}


# ---------- model 303 ----------
def tipus_declaracio_303(resultat_71: Decimal, trimestre: int, iban: str | None) -> str:
    """Nota 1 del full DP30301. I ingrés · U domiciliació · C a compensar · D devolució (només 4T) · N resultat zero."""
    if resultat_71 > 0:
        return "U" if iban else "I"
    if resultat_71 < 0:
        return "D" if trimestre == 4 and iban else "C"
    return "N"


def fitxer_303(r303: dict, nif: str, nom_complet: str, exercici: int, trimestre: int, iban: str | None = None) -> bytes:
    """r303: el resultat de tax.model_303.calcula. Retorna el contingut del fitxer (bytes ISO-8859-1)."""
    periode = f"{trimestre}T"
    ultim = trimestre == 4
    cas = _caselles(r303)
    r71 = money(cas["71"])
    cognoms, nom = cognoms_i_nom(nom_complet)
    camps_01 = {
        13: tipus_declaracio_303(r71, trimestre, iban),
        14: text(nif, 9),
        23: text(f"{cognoms} {nom}", 80),
        103: str(exercici),
        107: periode,
        # Identificació: territori comú, règim general, sense opcions especials.
        109: "2",   # tributa exclusivament a una Administració foral amb IVA d'importació pendent: NO
        110: "2",   # registre de devolució mensual (REDEME): NO
        111: "3",   # tributa exclusivament en règim simplificat: NO (només règim general)
        112: "2",   # autoliquidació conjunta: NO
        113: "2",   # criteri de caixa: NO
        114: "2",   # destinatari d'operacions amb criteri de caixa: NO
        115: "2" if ultim else " ",   # opció prorrata especial (Nota 6)
        116: "2" if ultim else " ",   # revocació prorrata especial (Nota 6)
        117: "2",   # concurs de creditors: NO
        126: " ",   # tipus d'autoliquidació si hi ha concurs: blanc = NO
        127: "2",   # SII voluntari: NO
        128: "2" if ultim else "0",   # exonerat del 390 (Nota 4)
        129: "1" if ultim else "0",   # volum anual d'operacions diferent de zero (Nota 3)
        130: "0",   # pagament a compte de carburants (Nota 8: "0" als períodes 1T-4T)
    }
    p01 = pagina(D.P303_01, D.P303_01_LEN, cas, camps_01)
    cas_03 = dict(cas)
    cas_03.setdefault("70", "0")
    p03 = pagina(D.P303_03, D.P303_03_LEN, cas_03, {})
    pagines = [p01, p03]
    if iban:
        pagines.append(pagina_did(iban))
    return sobre("303", exercici, periode, pagines).encode(ENCODING)


# Full DP303DID (domiciliació / devolució). Cap camp té casella, per això està escrit a mà.
P303_DID = [
    (1, 2, "An", None, "<T", "Inici"), (3, 3, "Num", None, "303", "Model"), (6, 5, "An", None, "DID00", "Pàgina"),
    (11, 1, "An", None, ">", "Fi identificador"), (12, 11, "An", None, None, "SWIFT-BIC"), (23, 34, "An", None, None, "IBAN"),
    (57, 70, "An", None, None, "Banc"), (127, 35, "An", None, None, "Adreça banc"), (162, 30, "An", None, None, "Ciutat"),
    (192, 2, "An", None, None, "País"), (194, 1, "Num", None, None, "Marca SEPA"), (195, 617, "An", None, None, "Reservat"),
    (812, 12, "An", None, "</T303DID00>", "Fi de registre"),
]
P303_DID_LEN = 823


def pagina_did(iban: str) -> str:
    iban = re.sub(r"\s", "", iban).upper()
    if not iban.startswith("ES"):
        raise ValueError("La demo només accepta IBAN espanyols (Nota 6: comencen per ES, 24 posicions)")
    return pagina(P303_DID, P303_DID_LEN, {}, {23: iban[:24], 194: "1"})   # marca SEPA 1 = compte a Espanya


# ---------- model 130 ----------
def fitxer_130(r130: dict, nif: str, nom_complet: str, exercici: int, trimestre: int, iban: str | None = None) -> bytes:
    """r130: el resultat de tax.model_130.calcula. Tipus de declaració (Nota 1): I ingrés · U domiciliació · N negativa."""
    periode = f"{trimestre}T"
    cas = _caselles(r130)
    r19 = money(cas["19"])
    cognoms, nom = cognoms_i_nom(nom_complet)
    tipus = ("U" if iban else "I") if r19 > 0 else "N"
    camps = {13: tipus, 14: text(nif, 9), 23: text(cognoms, 60), 83: text(nom, 20), 103: str(exercici), 107: periode}
    if iban and r19 > 0:
        camps[446] = text(re.sub(r"\s", "", iban), 34)
    return sobre("130", exercici, periode, [pagina(D.P130_01, D.P130_01_LEN, cas, camps)]).encode(ENCODING)


# ---------- lectura (per comprovar el que s'ha generat) ----------
def llegeix_caselles(contingut: bytes, model: str) -> dict[str, Decimal]:
    """Torna a llegir els imports de cada casella d'un fitxer generat. Serveix als tests i a la pantalla."""
    s = contingut.decode(ENCODING)
    pagines = {"303": [("<T30301000>", D.P303_01), ("<T30303000>", D.P303_03)], "130": [("<T13001000>", D.P130_01)]}[model]
    out: dict[str, Decimal] = {}
    for inici, disseny in pagines:
        base = s.index(inici)
        for pos, lon, tipus, casella, constant, _ in disseny:
            if casella is None or constant is not None or tipus not in ("Num", "N"):
                continue
            camp = s[base + pos - 1: base + pos - 1 + lon]
            neg = camp.startswith("N")
            v = Decimal(int(camp[1:] if neg else camp)) / 100
            out[casella] = -v if neg else v
    return out
