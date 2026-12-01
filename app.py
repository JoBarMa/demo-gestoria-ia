"""Demo «gestoria amb IA». Executa:  streamlit run app.py

Dues cares amb un sol inici de sessió:
- client (laia, marc, nuria, pau, jordi): només veu la seva empresa;
- gestor: tria qualsevol client a la barra lateral i el veu com el veu ell, amb permisos de més (editar i esborrar
  factures, descarregar els fitxers oficials, reiniciar les dades de demo).
"""
from __future__ import annotations

import hmac
import os
from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

import chat
import db
import demo
import trimestre
from aeat import fitxers as aeat_fitxers
from config import MODEL, te_clau
from tax import money
from tax.books import llibre_despeses, llibre_ingressos
from tax.rules_2026 import CATEGORIES, deductibilitat
from verifactu import emissio

st.set_page_config(page_title="Gestoria amb IA · demo", page_icon="🧾", layout="wide")

GESTOR = "gestor"
TERMINI = {1: "20 d'abril", 2: "20 de juliol", 3: "20 d'octubre", 4: "30 de gener"}


def euros(x) -> str:
    return chat.euros(x)


def con():
    c = db.connect()
    db.init(c)
    return c


def dades_a_punt() -> None:
    """Si la base de dades és buida, és d'una versió anterior sense usuaris o li falta algun client de la demo,
    hi carrega les dades de demo."""
    c = con()
    cols = {r["name"] for r in c.execute("PRAGMA table_info(clients)")}
    tenim = {r[0] for r in c.execute("SELECT usuari FROM clients WHERE usuari IS NOT NULL")} if "usuari" in cols else set()
    c.close()
    buida = not {cl["usuari"] for cl in demo.expected()["clients"]} <= tenim
    if buida:
        with st.spinner("Preparant les dades de demo…"):
            demo.carrega_sense_ia()


# ---------- inici de sessió ----------
def inici_de_sessio() -> str:
    """Usuari i contrasenya. A la demo tots els usuaris comparteixen la contrasenya (APP_PASSWORD al .env o als Secrets)."""
    if st.session_state.get("usuari"):
        return st.session_state["usuari"]
    st.title("🧾 Gestoria amb IA")
    esperada = os.environ.get("APP_PASSWORD", "")
    if not esperada:   # sense contrasenya configurada, l'app no s'obre (mai queda oberta per oblit)
        st.error("Falta APP_PASSWORD (al fitxer .env o als Secrets del servidor).")
        st.stop()
    dades_a_punt()
    usuaris = [GESTOR] + [r["usuari"] for r in db.list_clients(con())]
    with st.form("login"):
        usuari = st.text_input("Usuari").strip().lower()
        intent = st.text_input("Contrasenya", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if usuari in usuaris and hmac.compare_digest(intent.encode(), esperada.encode()):
                st.session_state["usuari"] = usuari
                st.rerun()
            st.error("Usuari o contrasenya incorrectes")
    st.caption("Usuaris de prova: **gestor** (veu tots els clients) · **laia**, **marc**, **nuria**, **pau** (cada client "
               "només veu la seva empresa) · **jordi** (client nou, encara sense factures). Tots amb la contrasenya de la demo.")
    st.stop()


usuari = inici_de_sessio()
dades_a_punt()
es_gestor = usuari == GESTOR


def fitxa(client) -> None:
    st.markdown(f"**{client['nom']}**  \nNIF {client['nif']}  \n{client['activitat']}  \n"
                "IVA: règim general · IRPF: estimació directa simplificada")


# ---------- barra lateral ----------
with st.sidebar:
    st.title("🧾 Gestoria amb IA")
    st.caption(f"Sessió: **{usuari}** · {'gestor' if es_gestor else 'client'}")
    if es_gestor:
        clients = {r["id"]: r for r in db.list_clients(con())}
        cid = st.selectbox("Clients", list(clients), index=None, placeholder="Tria un client",
                           format_func=lambda i: clients[i]["nom"])
        client = clients.get(cid)
        if client:
            fitxa(client)
    else:
        client = db.get_client_per_usuari(con(), usuari)
        fitxa(client)
    st.divider()
    if st.button("Tancar sessió", width="stretch"):
        st.session_state.clear()
        st.rerun()
    if es_gestor:
        with st.popover("Reiniciar dades de demo", width="stretch"):
            st.write("Torna a deixar els 5 clients com al principi: 4 amb les factures de 2025 1T a 2026 3T i un de nou sense cap factura. **S'esborra tot el que s'hagi pujat "
                     "o canviat**, de tots els clients.")
            if st.button("Sí, reinicia-ho", type="primary"):
                demo.carrega_sense_ia()
                for k in [k for k in st.session_state if k != "usuari"]:
                    del st.session_state[k]
                st.rerun()
    st.caption(f"Model: `{MODEL}` · Clau de l'API: {'✅' if te_clau() else '❌ falta al .env'}")


def trimestre_actual() -> tuple[int, int]:
    avui = date.today()
    return avui.year, (avui.month - 1) // 3 + 1


def periodes_amb_factures(c, client_id: int) -> list[tuple[int, int]]:
    rows = c.execute("SELECT DISTINCT substr(data, 1, 4) AS a, (CAST(substr(data, 6, 2) AS INTEGER) + 2) / 3 AS t "
                     "FROM factures WHERE client_id = ? AND data IS NOT NULL ORDER BY a, t", (client_id,)).fetchall()
    return [(int(r["a"]), int(r["t"])) for r in rows]


# ---------- panell del gestor (cap client triat) ----------
def panell_gestor() -> None:
    st.title("Clients")
    st.caption("Tria un client a la barra lateral per veure'l tal com el veu ell.")
    c = con()
    a_act, t_act = trimestre_actual()
    tancat = (a_act, t_act - 1) if t_act > 1 else (a_act - 1, 4)
    files = []
    for r in db.list_clients(c):
        fs = db.list_factures(c, r["id"])
        docs = db.list_documents(c, r["id"])
        res = trimestre.calcula_fins(c, r["id"], *tancat)[tancat]
        files.append({
            "Client": r["nom"], "Activitat": r["activitat"].split(" (")[0],
            "Factures": len(fs),
            "Per revisar": sum(1 for f in fs if f["motiu_revisio"] and not f["revisada"]),
            "Documents amb error": sum(1 for d in docs if d["estat"] == "error"),
            f"303 {tancat[1]}T {tancat[0]}": euros(res["303"]["resultat"]),
            f"130 {tancat[1]}T {tancat[0]}": euros(res["130"]["resultat"]),
        })
    st.dataframe(pd.DataFrame(files), hide_index=True, width="stretch")
    st.caption(f"Els imports són el resultat del {tancat[1]}r trimestre de {tancat[0]} (negatiu = a compensar o sense pagament).")


# ---------- vista d'un client (la veuen el client i el gestor) ----------
def vista_client(client, es_gestor: bool) -> None:
    cid = client["id"]
    k = lambda nom: f"{nom}_{cid}"   # claus de widgets diferents per a cada client
    tab_inici, tab_factures, tab_emetre, tab_calc, tab_xat = st.tabs(["🏠 Inici", "🧾 Factures", "✍️ Emetre factura", "📊 Càlculs", "💬 Xat"])
    with tab_inici:
        inici(client)
    with tab_factures:
        factures(client, es_gestor, k)
    with tab_emetre:
        emetre(client, k)
    with tab_calc:
        any_, trim = calculs(client, es_gestor, k)
    with tab_xat:
        xat(client, any_, trim, k)


def inici(client) -> None:
    c = con()
    a_act, t_act = trimestre_actual()
    st.subheader(f"Hola, {client['nom'].split()[0]}")
    res = trimestre.calcula_fins(c, client["id"], a_act, t_act)
    actual = res[(a_act, t_act)]
    acum = actual["factures_acumulades"]
    ingressos = sum((money(f["base_imposable"]) for f in acum if f["tipus"] == "emesa"), Decimal(0))
    despeses = money(actual["130"]["caselles"]["02"]["import"])
    m1, m2, m3 = st.columns(3)
    m1.metric(f"Ingressos {a_act}", euros(ingressos), help="Base de les factures emeses, sense IVA")
    m2.metric(f"Despeses deduïbles {a_act}", euros(despeses))
    m3.metric(f"Benefici {a_act}", euros(ingressos - despeses))
    termini = f"{TERMINI[t_act]} de {a_act + 1 if t_act == 4 else a_act}"
    st.info(f"**Proper pagament · {t_act}r trimestre de {a_act}** (es presenta fins al {termini}): "
            f"IVA **{euros(actual['303']['a_ingressar'])}** · IRPF **{euros(actual['130']['a_ingressar'])}**.  \n"
            "Estimació amb les factures que hi ha fins avui: canviarà amb les que encara has d'enviar.")
    anterior = (a_act, t_act - 1) if t_act > 1 else (a_act - 1, 4)
    if anterior in res:
        ra = res[anterior]
        a_comp = money(ra["303"]["a_compensar"])
        st.caption(f"Últim trimestre tancat ({anterior[1]}T {anterior[0]}, termini {TERMINI[anterior[1]]}): IVA "
                   f"{euros(ra['303']['a_ingressar'])}{f' ({euros(a_comp)} a compensar)' if a_comp else ''} · "
                   f"IRPF {euros(ra['130']['a_ingressar'])}.")
    st.markdown("#### Trimestre a trimestre")
    files, grafic = [], []
    for (a, t), r in sorted(res.items(), reverse=True):
        em = [f for f in r["factures_trimestre"] if f["tipus"] == "emesa"]
        reb = [f for f in r["factures_trimestre"] if f["tipus"] == "rebuda"]
        r303 = money(r["303"]["resultat"])
        files.append({"Trimestre": f"{t}T {a}", "Ingressos": euros(sum((money(f["base_imposable"]) for f in em), Decimal(0))),
                      "Despeses": euros(sum((money(f["base_imposable"]) for f in reb), Decimal(0))),
                      "IVA (303)": euros(r303) if r303 >= 0 else f"{euros(-r303)} a compensar",
                      "IRPF (130)": euros(r["130"]["a_ingressar"]),
                      "Termini": f"{TERMINI[t]} de {a + 1 if t == 4 else a}" + (" · en curs" if (a, t) == (a_act, t_act) else "")})
        grafic.append({"Trimestre": f"{a} {t}T", "Ingressos": float(sum((money(f["base_imposable"]) for f in em), Decimal(0))),
                       "Despeses": float(sum((money(f["base_imposable"]) for f in reb), Decimal(0)))})
    st.bar_chart(pd.DataFrame(grafic[::-1]).set_index("Trimestre"), stack=False, height=260)
    st.dataframe(pd.DataFrame(files), hide_index=True, width="stretch")


@st.dialog("Esborrar documents")
def confirma_esborrar(client, ids: list[int]) -> None:
    c = con()
    emeses = [d for d in ids if db.registre_del_document(c, d)]
    if emeses:
        st.warning(f"{len(emeses)} dels documents marcats són factures emeses amb registre VeriFactu (documents "
                   f"{', '.join(map(str, emeses))}): **no es poden esborrar**, perquè la cadena de registres quedaria trencada. "
                   "Una factura emesa per error s'anul·la amb un registre d'anul·lació o es rectifica (encara no ho fa la demo).")
        ids = [d for d in ids if d not in emeses]
    if not ids:
        return
    st.write(f"S'esborraran **{len(ids)} documents** i les factures que se n'han llegit. El client tampoc no les veurà. "
             "No es pot desfer.")
    if st.button("Sí, esborra'ls", type="primary"):
        n = sum(demo.esborra_document(c, client["id"], d) for d in ids)
        st.session_state["avis"] = f"{len(ids)} documents i {n} factures esborrats."
        st.rerun()


def factures(client, es_gestor: bool, k) -> None:
    c = con()
    if avis := st.session_state.pop("avis", None):
        st.success(avis)
    st.subheader("Pujar factures (PDF o fotos)")
    fitxers = st.file_uploader("Arrossega-les aquí", type=["pdf", "jpg", "jpeg", "png", "webp"], accept_multiple_files=True,
                               key=k("pujar"))
    if fitxers and st.button(f"Llegir {len(fitxers)} factures amb IA", type="primary", disabled=not te_clau(), key=k("llegir")):
        docs = [demo.registra(c, client, f.name, f.getvalue()) for f in fitxers]
        bar = st.progress(0.0, text="Llegint…")
        done = []
        def tick(_):
            done.append(1); bar.progress(len(done) / len(docs), text=f"Llegides {len(done)} de {len(docs)}")
        demo.llegeix_pendents(db.connect, client, docs, on_done=tick)
        st.success("Fet. Les factures ja surten a la taula de sota." + ("" if es_gestor else " Les dubtoses les revisarà la gestoria."))
    if not te_clau():
        st.warning("Per llegir factures cal la clau de l'API al fitxer .env (vegeu el README).")

    st.subheader("Documents pujats")
    docs = db.list_documents(c, client["id"])
    with st.expander(f"Veure els {len(docs)} documents pujats", expanded=False):
        if docs:
            icon = {"pendent": "⏳ pendent", "llegit": "✅ llegit", "revisat": "👌 revisat", "error": "❌ error"}
            n_rev = {r["document_id"]: (r["motiu_revisio"] is not None and not r["revisada"]) for r in db.list_factures(c, client["id"])}
            dfd = pd.DataFrame([{"Document": d["id"], "Fitxer": d["fitxer_original"], "Pujat": d["data_pujada"].replace("T", " ")[:16],
                                 "Estat": icon[d["estat"]] + (" · cal revisar" if n_rev.get(d["id"]) else ""),
                                 "Error": d["error"] or ""} for d in reversed(docs)])
            if es_gestor:
                dfd.insert(0, "Esborrar", False)
                ed = st.data_editor(dfd, hide_index=True, width="stretch", key=k("docs"),
                                    disabled=[col for col in dfd.columns if col != "Esborrar"])
                marcats = [int(x) for x in ed.loc[ed["Esborrar"], "Document"]]
                if st.button(f"Esborrar els {len(marcats)} documents marcats" if marcats else "Esborrar els documents marcats",
                             disabled=not marcats, key=k("esborrar")):
                    confirma_esborrar(client, marcats)
            else:
                st.dataframe(dfd, hide_index=True, width="stretch")
        else:
            st.caption("Encara no s'ha pujat cap document.")

    st.subheader("Factures")
    periodes = periodes_amb_factures(c, client["id"])
    opcions = ["Totes"] + [f"{t}T {a}" for a, t in reversed(periodes)]
    triat = st.selectbox("Període", opcions, index=1 if len(opcions) > 1 else 0, key=k("periode"))
    rows = [dict(r) for r in db.list_factures(c, client["id"])]
    if triat != "Totes":
        t, a = int(triat[0]), int(triat[-4:])
        rows = [r for r in rows if r["data"] and int(r["data"][:4]) == a and (int(r["data"][5:7]) - 1) // 3 + 1 == t]
    pend = [r for r in rows if r["motiu_revisio"] and not r["revisada"]]
    m1, m2, m3 = st.columns(3)
    m1.metric("Línies de factura", len(rows)); m2.metric("Per revisar", len(pend)); m3.metric("Documents", len({r["document_id"] for r in rows}))
    if not rows:
        st.info("No hi ha factures en aquest període.")
        return
    if es_gestor:
        taula_gestor(rows, pend, k)
    else:
        taula_client(rows)


def emetre(client, k) -> None:
    """Emetre factures amb registre VeriFactu (generat en local: no s'envia res a l'AEAT)."""
    c = con()
    st.subheader("Emetre una factura")
    st.info("Cada factura que emets aquí genera el seu **registre VeriFactu**: número correlatiu, empremta encadenada "
            "amb l'anterior (no es poden esborrar ni modificar factures sense que es noti) i el **QR tributari** al PDF. "
            "**No s'envia res a l'AEAT**: el registre queda generat i a punt per enviar-lo quan es connecti un intermediari.")
    n_form = st.session_state.setdefault(k("emetre_n"), 0)   # canvia després d'emetre, per buidar el formulari
    kf = lambda nom: k(f"{nom}_{n_form}")

    anteriors = c.execute("SELECT nom_contrapart AS nom, nif_contrapart AS nif FROM factures WHERE client_id = ? AND tipus = 'emesa' "
                          "AND nif_contrapart IS NOT NULL GROUP BY nif_contrapart ORDER BY MAX(data) DESC", (client["id"],)).fetchall()
    NOU = "➕ Client nou"
    opcions = [NOU] + [f"{r['nom']} · {r['nif']}" for r in anteriors]
    tria = st.selectbox("A qui factures?", opcions, index=1 if anteriors else 0, key=kf("dest"))
    c1, c2, c3 = st.columns([2, 1, 2])
    if tria == NOU:
        dest = {"nom": c1.text_input("Nom o raó social", key=kf("nom")), "nif": c2.text_input("NIF", key=kf("nif")),
                "adreca": c3.text_input("Adreça (opcional)", key=kf("adreca"))}
    else:
        r = anteriors[opcions.index(tria) - 1]
        dest = {"nom": r["nom"], "nif": r["nif"], "adreca": c3.text_input("Adreça (opcional)", key=kf("adreca"))}
        c1.text_input("Nom o raó social", value=r["nom"], disabled=True, key=kf("nom_fix"))
        c2.text_input("NIF", value=r["nif"], disabled=True, key=kf("nif_fix"))

    d1, d2, _ = st.columns([1, 1, 2])
    data = d1.date_input("Data d'expedició", value=date.today(), max_value=date.today(), format="DD/MM/YYYY", key=kf("data"))
    professional = "professionals" in (client["activitat"] or "")
    ret = d2.selectbox("Retenció d'IRPF", [15, 7, 0], index=0 if professional else 2, format_func=lambda x: f"{x} %", key=kf("ret"),
                       help="15 % si factures a una empresa o a un altre autònom en una activitat professional; 7 % els tres "
                            "primers anys d'activitat; 0 % si factures a un particular o fas una activitat empresarial.")
    st.markdown("**Línies**")
    ed = st.data_editor(pd.DataFrame([{"Concepte": "", "Base (€)": None, "IVA %": 21}]), num_rows="dynamic", hide_index=True,
                        width="stretch", key=kf("linies"), column_config={
                            "Concepte": st.column_config.TextColumn(width="large"),
                            "Base (€)": st.column_config.NumberColumn(min_value=0.0, step=0.01, format="%.2f"),
                            "IVA %": st.column_config.SelectboxColumn(options=list(emissio.TIPUS_IVA), required=True)})
    linies = [{"concepte": str(r["Concepte"] or ""), "base": float(r["Base (€)"] or 0), "tipus_iva": int(r["IVA %"] or 21)}
              for _, r in ed.iterrows() if str(r["Concepte"] or "").strip() or (r["Base (€)"] or 0)]
    if linies and all(l["base"] > 0 for l in linies):
        imp = emissio.calcula_imports(linies, ret)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Base", euros(imp["base_total"])); m2.metric("IVA", euros(imp["quota_total"]))
        m3.metric("Retenció", euros(-imp["retencio"])); m4.metric("Total a cobrar", euros(imp["total"]))
    if st.button("Emetre factura", type="primary", key=kf("emet")):
        try:
            r = emissio.emet_factura(c, client, dest, data.isoformat(), linies, ret)
        except ValueError as e:
            st.error(str(e))
        else:
            st.session_state[k("emesa")] = r["num_serie"]
            st.session_state[k("emetre_n")] = n_form + 1
            st.rerun()
    if num := st.session_state.get(k("emesa")):
        st.success(f"Factura **{num}** emesa i registrada. Ja surt a «Factures» i compta per al 303 i el 130.")

    st.divider()
    st.subheader("Registre VeriFactu")
    regs = db.list_registres(c, client["nif"])
    if not regs:
        st.caption("Encara no s'ha emès cap factura des de l'app.")
        return
    st.dataframe(pd.DataFrame([{
        "Núm.": r["num_serie"], "Data": r["data_expedicio"], "Import total": float(r["import_total"]),
        "Generat": r["data_hora_generacio"].replace("T", " ")[:19], "Empremta": r["huella"][:16] + "…",
        "Encadenat amb": (r["huella_anterior"][:16] + "…") if r["huella_anterior"] else "— (primer registre)",
        "Enviat a l'AEAT": "No (demo)"} for r in reversed(regs)]), hide_index=True, width="stretch",
        column_config={"Import total": st.column_config.NumberColumn(format="%.2f €", help="Base + IVA, sense restar la retenció")})
    b1, b2, b3 = st.columns([1, 1, 1])
    if b1.button("Comprovar la cadena", key=k("verifica")):
        problemes = emissio.verifica(c, client["nif"])
        if problemes:
            st.error("La cadena no és íntegra:  \n" + "  \n".join(problemes))
        else:
            st.success(f"Cadena íntegra: s'han recalculat les {len(regs)} empremtes i cada registre apunta a l'anterior.")
    triat = b2.selectbox("Factura", [r["num_serie"] for r in reversed(regs)], label_visibility="collapsed", key=k("reg_triat"))
    reg = next(r for r in regs if r["num_serie"] == triat)
    pdf = next(iter(demo.UPLOADS.glob(f"{reg['document_id']}_*.pdf")), None)
    with b3:
        if pdf:
            st.download_button(f"PDF de la {triat}", pdf.read_bytes(), file_name=f"{triat}.pdf", mime="application/pdf",
                               key=k("dpdf"), width="stretch")
        st.download_button(f"Registre XML de la {triat}", reg["xml"].encode("utf-8"), file_name=f"verifactu_{triat}.xml",
                           mime="application/xml", key=k("dxml"), width="stretch")


def taula_client(rows: list[dict]) -> None:
    """El client veu les seves factures en net, sense poder-les editar: les correccions les fa la gestoria."""
    df = pd.DataFrame([{
        "": "⚠️" if r["motiu_revisio"] and not r["revisada"] else "",
        "Data": r["data"], "Tipus": "Ingrés" if r["tipus"] == "emesa" else "Despesa", "Número": r["numero"],
        "Client o proveïdor": r["nom_contrapart"], "Concepte": r["concepte"], "Base": r["base_imposable"],
        "IVA": r["quota_iva"], "Total": r["total"],
        "Estat": "La gestoria la revisarà" if r["motiu_revisio"] and not r["revisada"] else "Correcta",
    } for r in sorted(rows, key=lambda r: r["data"] or "", reverse=True)])
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "Base": st.column_config.NumberColumn(format="%.2f €"), "IVA": st.column_config.NumberColumn(format="%.2f €"),
        "Total": st.column_config.NumberColumn(format="%.2f €")})


def taula_gestor(rows: list[dict], pend: list[dict], k) -> None:
    if pend:
        st.warning("Les files marcades amb ⚠️ necessiten una revisió humana. Corregeix-les i marca «Revisada».")
    nomes = st.toggle("Mostra només les que cal revisar", value=False, key=k("nomes"))
    vis = pend if nomes else rows
    if not vis:
        st.info("No n'hi ha cap per revisar.")
        return
    df = pd.DataFrame(vis)
    df.insert(0, "⚠️", df.apply(lambda r: "⚠️" if r["motiu_revisio"] and not r["revisada"] else "", axis=1))
    cols = ["⚠️", "id", "document_id", "tipus", "data", "numero", "nom_contrapart", "nif_contrapart", "concepte", "categoria",
            "base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total", "es_simplificada",
            "deduible_iva", "deduible", "confianca_ia", "revisada", "motiu_revisio"]
    df = df[cols]
    for col in ("es_simplificada", "deduible_iva", "deduible", "revisada"):
        df[col] = df[col].astype(bool)
    edited = st.data_editor(
        df, hide_index=True, width="stretch", key=k(f"editor_{nomes}_{len(vis)}"),
        disabled=["⚠️", "id", "document_id", "confianca_ia"],
        column_config={
            "document_id": st.column_config.NumberColumn("Doc"),
            "tipus": st.column_config.SelectboxColumn("Tipus", options=["emesa", "rebuda"]),
            "categoria": st.column_config.SelectboxColumn("Categoria", options=list(CATEGORIES)),
            "base_imposable": st.column_config.NumberColumn("Base", format="%.2f €"),
            "tipus_iva": st.column_config.NumberColumn("IVA %"),
            "quota_iva": st.column_config.NumberColumn("Quota IVA", format="%.2f €"),
            "tipus_retencio": st.column_config.NumberColumn("Ret. %"),
            "import_retencio": st.column_config.NumberColumn("Retenció", format="%.2f €"),
            "total": st.column_config.NumberColumn("Total", format="%.2f €"),
            "es_simplificada": st.column_config.CheckboxColumn("Tiquet"),
            "deduible_iva": st.column_config.CheckboxColumn("Ded. IVA"),
            "deduible": st.column_config.CheckboxColumn("Ded. IRPF"),
            "confianca_ia": st.column_config.ProgressColumn("Confiança IA", min_value=0.0, max_value=1.0, format="%.2f"),
            "revisada": st.column_config.CheckboxColumn("Revisada"),
            "motiu_revisio": st.column_config.TextColumn("Motiu de revisió", width="large"),
        })
    if st.button("Desar canvis", type="primary", key=k("desar")):
        c = con()
        orig = {r["id"]: r for r in vis}
        n = 0
        for _, r in edited.iterrows():
            o = orig[int(r["id"])]
            changes = {col: (int(r[col]) if isinstance(r[col], (bool,)) or col in ("es_simplificada", "deduible", "deduible_iva", "revisada") else r[col])
                       for col in db.EDITABLE if col in r and str(r[col]) != str(o[col] if not isinstance(r[col], bool) else bool(o[col]))}
            if not changes:
                continue
            # Si canvia la categoria o si és tiquet, el CODI torna a decidir la deduïbilitat (llevat que s'hagi tocat a mà)
            if ("categoria" in changes or "es_simplificada" in changes or "tipus" in changes) and not ({"deduible", "deduible_iva"} & changes.keys()):
                iva, irpf = deductibilitat(r["tipus"], r["categoria"], bool(r["es_simplificada"]))
                changes.update(deduible_iva=int(iva), deduible=int(irpf))
            db.update_factura(c, int(r["id"]), changes); n += 1
        st.session_state["avis"] = f"{n} files actualitzades"
        st.rerun()


def taula_caselles(model: str, res: dict, fact_by_id: dict):
    for num, cas in res["caselles"].items():
        badge = " · 🟠 A VALIDAR" if cas["a_validar"] else ""
        es_percentatge = model == "303" and num in ("02", "05", "08", "65")
        imp = f"{cas['import']} %" if es_percentatge else euros(cas["import"])
        label = f"**[{num}]** {cas['descripcio']} — **{imp}**{badge}"
        if cas["factures"]:
            with st.expander(label):
                st.dataframe(pd.DataFrame([{x: fact_by_id[i][x] for x in ("id", "data", "numero", "nom_contrapart", "concepte", "base_imposable", "quota_iva", "import_retencio")}
                                           for i in cas["factures"] if i in fact_by_id]), hide_index=True, width="stretch")
        else:
            st.markdown(label)


def calculs(client, es_gestor: bool, k) -> tuple[int, int]:
    # per defecte, l'últim trimestre que té factures
    a_act, t_act = (periodes_amb_factures(con(), client["id"]) or [trimestre_actual()])[-1]
    ca, ct, _ = st.columns([1, 1, 3])
    any_ = int(ca.number_input("Any", value=a_act, step=1, key=k("any")))
    trim = int(ct.selectbox("Trimestre", [1, 2, 3, 4], index=t_act - 1, format_func=lambda t: f"{t}r trimestre", key=k("trim")))
    st.subheader(f"{trim}r trimestre de {any_}")
    if not (st.button("Calcular", type="primary", key=k("calcular")) or st.session_state.get(k("calculat"))):
        return any_, trim
    st.session_state[k("calculat")] = True
    c = con()
    try:
        r = trimestre.calcula(c, client["id"], any_, trim)
    except ValueError as e:
        st.error(str(e))
        return any_, trim
    if r["pendents_revisio"]:
        st.warning(f"Hi ha {len(r['pendents_revisio'])} línies de factura pendents de revisar: el resultat pot canviar.")
    m1, m2 = st.columns(2)
    a_comp = money(r["303"]["a_compensar"])
    m1.metric("Model 303 · IVA a ingressar", euros(r["303"]["a_ingressar"]),
              delta=f"{euros(a_comp)} a compensar al trimestre següent" if a_comp else None, delta_color="off",
              help="IVA que has cobrat als clients menys l'IVA de les despeses deduïbles i el que quedava a compensar")
    m2.metric("Model 130 · IRPF a ingressar", euros(r["130"]["a_ingressar"]),
              help="20 % del benefici acumulat de l'any, menys les retencions que t'han fet i els pagaments anteriors")
    fact_by_id = {f["id"]: f for f in r["factures_acumulades"]}
    c303, c130 = st.columns(2)
    with c303:
        st.markdown("### Model 303 · IVA")
        taula_caselles("303", r["303"], fact_by_id)
    with c130:
        st.markdown("### Model 130 · IRPF (acumulat des de l'1 de gener)")
        taula_caselles("130", r["130"], fact_by_id)
        at = r["130"]["atencions_clients"]
        if Decimal(at["total"]):
            st.caption(f"Atencions a clients: {euros(at['total'])} (límit de l'1 % dels ingressos: {euros(at['limit'])}).")
    if es_gestor:
        st.divider()
        st.markdown("### Fitxers oficials per importar a la Seu de l'AEAT")
        st.info("L'app **no presenta res a Hisenda**. Genera el fitxer en el format oficial de l'AEAT (diseño de registro). "
                "Un professional el pot importar al formulari del model a la Seu electrònica (botó «Importar»), revisar-lo "
                "i decidir allà si el presenta.")
        iban = st.text_input("IBAN per domiciliar el pagament (opcional)", placeholder="ES00 0000 0000 0000 0000 0000", key=k("iban"),
                             help="Si l'omples, el tipus de declaració passa a «U» (domiciliació). Si no, «I» (ingrés).").strip() or None
        try:
            f303 = aeat_fitxers.fitxer_303(r["303"], client["nif"], client["nom"], any_, trim, iban)
            f130 = aeat_fitxers.fitxer_130(r["130"], client["nif"], client["nom"], any_, trim, iban)
        except ValueError as e:
            st.error(f"No s'ha pogut generar el fitxer: {e}")
        else:
            b1, b2 = st.columns(2)
            b1.download_button("Descarregar fitxer oficial del 303 (no es presenta)", f303, key=k("d303"),
                               file_name=f"303_{client['usuari']}_{any_}_{trim}T.txt", mime="text/plain")
            b2.download_button("Descarregar fitxer oficial del 130 (no es presenta)", f130, key=k("d130"),
                               file_name=f"130_{client['usuari']}_{any_}_{trim}T.txt", mime="text/plain")
            st.caption("Dissenys de registre usats: 303 de 2026 (DR303e26v101) i 130 versió 1.2 (DR130e15v12). "
                       "Abans d'importar-lo, comprova que el NIF i el nom són els del titular.")
    st.divider()
    st.markdown("### Llibres registre del trimestre")
    li, ld = llibre_ingressos(r["factures_trimestre"]), llibre_despeses(r["factures_trimestre"])
    for titol, rows_, nom in [("Llibre d'ingressos", li, "llibre_ingressos"), ("Llibre de despeses", ld, "llibre_despeses")]:
        st.markdown(f"**{titol}**")
        dfl = pd.DataFrame(rows_)
        st.dataframe(dfl, hide_index=True, width="stretch")
        st.download_button(f"Descarregar {titol.lower()} (CSV)", dfl.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                           file_name=f"{nom}_{client['usuari']}_{any_}T{trim}.csv", mime="text/csv", key=k(nom))
    return any_, trim


def xat(client, any_: int, trim: int, k) -> None:
    st.subheader("Pregunta sobre les teves factures i impostos")
    st.caption("Exemples: «Quant IVA hauré de pagar aquest trimestre?» · «Quina és la meva despesa més gran?» · "
               "«Quant he gastat en programari aquest any?» · «Quant he facturat a cada client?»")
    api_k, ui_k = k("chat_api"), k("chat_ui")
    st.session_state.setdefault(api_k, [])   # historial per a l'API (amb els blocs d'eines)
    st.session_state.setdefault(ui_k, [])    # el que es mostra
    for role, text in st.session_state[ui_k]:
        with st.chat_message(role):
            st.markdown(text)
    if pregunta := st.chat_input("Escriu la teva pregunta…", disabled=not te_clau(), key=k("chat_in")):
        st.session_state[ui_k].append(("user", pregunta))
        with st.chat_message("user"):
            st.markdown(pregunta)
        with st.chat_message("assistant"):
            with st.status("Consultant les dades…", expanded=False) as status:
                def on_tool(nom, entrada):
                    status.write(f"`{nom}` {entrada.get('sql') or entrada}")
                st.session_state[api_k].append({"role": "user", "content": pregunta})
                try:
                    resposta = chat.respon(st.session_state[api_k], client, any_, trim, on_tool=on_tool)
                except Exception as e:
                    resposta = f"Error en contactar amb Claude: {e}"
                status.update(label="Fet", state="complete")
            st.markdown(resposta)
        st.session_state[ui_k].append(("assistant", resposta))
    if not te_clau():
        st.warning("El xat necessita la clau de l'API al fitxer .env.")


if client is None:
    panell_gestor()
else:
    vista_client(client, es_gestor)
