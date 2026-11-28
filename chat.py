"""Capa 4: xat. Claude respon preguntes consultant la base de dades amb dues eines:
`consulta_sql` (SELECT en mode només lectura) i `resultats_trimestre` (caselles del motor fiscal)."""
from __future__ import annotations

import json
import re
from decimal import Decimal

import anthropic

import db
import trimestre
from config import FALLBACK_BETA, MODEL

MAX_FILES = 200

TOOLS = [
    {
        "name": "consulta_sql",
        "description": (
            "Executa una consulta SELECT de SQLite sobre la base de dades de la gestoria (només lectura) i retorna les files en JSON. "
            "Fes-la servir per buscar factures, sumar despeses o ingressos, agrupar per client o categoria, etc. "
            "Només s'admet una sola sentència SELECT. Els imports són en euros. "
            "La taula `factures` té una fila per línia d'IVA: per comptar factures, fes COUNT(DISTINCT document_id). "
            "tipus = 'emesa' (ingrés, contrapart = client) o 'rebuda' (despesa, contrapart = proveïdor). "
            "Categories: serveis_professionals, lloguer, programari, material_oficina, telefonia_internet, assessoria, "
            "formacio_llibres, equips_informatics, publicitat, transport, subministraments, atencions_clients, dietes, altres. "
            "Una factura està pendent de revisar si motiu_revisio IS NOT NULL AND revisada = 0. "
            "Esquema:\n" + db.SCHEMA_FOR_CHAT
        ),
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "Una sola sentència SELECT"}},
            "required": ["sql"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "resultats_trimestre",
        "description": (
            "Retorna les caselles dels models 303 (IVA) i 130 (IRPF) d'un trimestre, calculades pel motor fiscal de la gestoria, "
            "amb l'import a ingressar de cada model. Fes-la servir per a QUALSEVOL import d'un model o pregunta del tipus "
            "«quant hauré de pagar». No calculis mai impostos tu."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"any": {"type": "integer"}, "trimestre": {"type": "integer", "enum": [1, 2, 3, 4]}},
            "required": ["any", "trimestre"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

SYSTEM_TEMPLATE = """Ets l'assistent d'una gestoria en línia. Parles amb {nom}, una autònoma ({activitat}), sobre les seves factures i impostos.
Període de treball actual: {trimestre}r trimestre de {any}.

Normes:
- Respon en el mateix idioma que l'usuari (català o castellà).
- Mai no calculis impostos tu mateix. Per a qualsevol import dels models 303 o 130, fes servir l'eina resultats_trimestre i dona'n els imports tal com surten.
- Per a qualsevol altra dada (factures, clients, despeses), consulta la base de dades amb consulta_sql. No t'inventis res: si una dada no hi és, digues-ho.
- Respostes breus i clares, pensades per a algú sense coneixements fiscals. Imports en format 1.234,56 €. Explica en una frase què és cada model si cal.
- Si hi ha factures pendents de revisar, avisa que el resultat pot canviar quan es revisin."""


def system_prompt(client_row, any_: int, trimestre_: int) -> str:
    return SYSTEM_TEMPLATE.format(nom=client_row["nom"], activitat=client_row["activitat"], any=any_, trimestre=trimestre_)


_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex|analyze)\b", re.I)


def consulta_sql(sql: str) -> str:
    s = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S).strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("Només s'admet una sola sentència.")
    if not re.match(r"(?is)^select\b", s) or _FORBIDDEN.search(s):
        raise ValueError("Només s'admeten consultes SELECT.")
    con = db.connect_readonly()          # mode=ro: tot i el filtre, SQLite no deixa escriure
    try:
        cur = con.execute(s)
        cols = [c[0] for c in cur.description or []]
        rows = cur.fetchmany(MAX_FILES + 1)
    finally:
        con.close()
    out = {"columnes": cols, "files": [list(r) for r in rows[:MAX_FILES]]}
    if len(rows) > MAX_FILES:
        out["avis"] = f"Resultat retallat a {MAX_FILES} files"
    return json.dumps(out, ensure_ascii=False, default=str)


def resultats_trimestre(client_id: int, any_: int, trimestre_: int) -> str:
    con = db.connect()
    try:
        r = trimestre.calcula(con, client_id, any_, trimestre_, desa=False)
    finally:
        con.close()
    resum = {}
    for model in ("303", "130"):
        resum[f"model_{model}"] = {
            "resultat": r[model]["resultat"], "a_ingressar": r[model]["a_ingressar"],
            "caselles": {k: {"descripcio": v["descripcio"], "import": v["import"]} for k, v in r[model]["caselles"].items()},
        }
    resum["factures_pendents_de_revisar"] = len(r["pendents_revisio"])
    return json.dumps(resum, ensure_ascii=False)


def executa_eina(nom: str, entrada: dict, client_id: int) -> tuple[str, bool]:
    try:
        if nom == "consulta_sql":
            return consulta_sql(entrada["sql"]), False
        if nom == "resultats_trimestre":
            return resultats_trimestre(client_id, int(entrada["any"]), int(entrada["trimestre"])), False
        return f"Eina desconeguda: {nom}", True
    except Exception as e:  # l'error torna a Claude perquè corregeixi la consulta
        return f"Error: {e}", True


def respon(messages: list, client_row, any_: int, trimestre_: int, api: anthropic.Anthropic | None = None,
           on_tool=None, max_passos: int = 10) -> str:
    """Bucle d'eines. `messages` és l'historial (s'hi afegeixen els torns). Retorna el text final."""
    api = api or anthropic.Anthropic()
    system = system_prompt(client_row, any_, trimestre_)
    for _ in range(max_passos):
        resp = api.beta.messages.create(
            model=MODEL, max_tokens=16000, system=system, tools=TOOLS, messages=messages,
            betas=[FALLBACK_BETA], fallbacks="default",
        )
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "refusal":
            return "No puc respondre aquesta pregunta."
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        resultats = []
        for b in resp.content:
            if b.type == "tool_use":
                if on_tool:
                    on_tool(b.name, b.input)
                text, error = executa_eina(b.name, b.input, client_row["id"])
                resultats.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": error})
        messages.append({"role": "user", "content": resultats})
    return "He necessitat massa passos per respondre. Prova de fer la pregunta d'una altra manera."


def euros(x) -> str:
    s = f"{Decimal(str(x)):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"
