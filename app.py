"""Demo «gestoria amb IA». Executa:  streamlit run app.py"""
from __future__ import annotations

import hmac
import os
from decimal import Decimal

import pandas as pd
import streamlit as st

import chat
import db
import demo
import trimestre
import validate
from aeat import fitxers as aeat_fitxers
from config import MODEL, te_clau
from tax.books import llibre_despeses, llibre_ingressos
from tax.rules_2026 import CATEGORIES, deductibilitat

st.set_page_config(page_title="Gestoria amb IA · demo", page_icon="🧾", layout="wide")


def porta_amb_contrasenya() -> None:
    """Demana la contrasenya (APP_PASSWORD al .env o als secrets del servidor) abans de mostrar res."""
    esperada = os.environ.get("APP_PASSWORD", "")
    if st.session_state.get("autenticat"):
        return
    st.title("🧾 Gestoria amb IA")
    if not esperada:   # sense contrasenya configurada, l'app no s'obre (mai queda oberta per oblit)
        st.error("Falta APP_PASSWORD (al fitxer .env o als Secrets del servidor).")
        st.stop()
    with st.form("login"):
        intent = st.text_input("Contrasenya", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if hmac.compare_digest(intent.encode(), esperada.encode()):
                st.session_state["autenticat"] = True
                st.rerun()
            st.error("Contrasenya incorrecta")
    st.stop()


porta_amb_contrasenya()


def euros(x) -> str:
    return chat.euros(x)


def con():
    c = db.connect()
    db.init(c)
    return c


# ---------- barra lateral ----------
with st.sidebar:
    st.title("🧾 Gestoria amb IA")
    st.caption("Demo local · empresa i factures inventades")
    c = con()
    client = db.get_client(c)
    if client:
        st.markdown(f"**{client['nom']}**  \nNIF {client['nif']}  \n{client['activitat']}  \nIVA: règim general · IRPF: estimació directa simplificada")
    else:
        st.info("Encara no hi ha cap client. Carrega les dades de demo.")
    any_ = st.number_input("Any", value=2026, step=1)
    trim = st.selectbox("Trimestre", [1, 2, 3, 4], index=0, format_func=lambda t: f"{t}r trimestre")
    st.divider()
    st.subheader("Dades de demo")
    mode = st.radio("Com es carreguen les factures", ["Llegides amb IA (Claude)", "Dades exactes, sense IA"],
                    help="Sense IA, es copien les dades correctes de fake_data/expected.json: per assajar sense clau ni connexió.")
    if st.button("Carregar dades de demo", type="primary", width="stretch"):
        st.session_state.pop("chat_api", None); st.session_state.pop("chat_ui", None)
        if mode.startswith("Llegides"):
            if not te_clau():
                st.error("Falta ANTHROPIC_API_KEY al fitxer .env")
            else:
                n = len(demo.expected()["factures"])
                bar = st.progress(0.0, text="Llegint factures amb Claude…")
                done = []
                def tick(_):
                    done.append(1); bar.progress(len(done) / n, text=f"Llegides {len(done)} de {n}")
                demo.carrega_amb_ia(on_done=tick)
                st.success(f"{n} factures llegides")
        else:
            st.success(f"{demo.carrega_sense_ia()} factures carregades")
        st.rerun()
    st.divider()
    st.caption(f"Model: `{MODEL}` · Clau de l'API: {'✅' if te_clau() else '❌ falta al .env'}")

if not client:
    st.stop()

tab_pujar, tab_factures, tab_trim, tab_xat = st.tabs(["📤 Pujar factures", "🧾 Factures", "📊 Trimestre", "💬 Xat"])

# ---------- 1. pujar ----------
with tab_pujar:
    st.subheader("Puja factures (PDF o fotos)")
    fitxers = st.file_uploader("Arrossega-les aquí", type=["pdf", "jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
    if fitxers and st.button(f"Llegir {len(fitxers)} factures amb IA", type="primary", disabled=not te_clau()):
        c = con()
        docs = [demo.registra(c, client, f.name, f.getvalue()) for f in fitxers]
        bar = st.progress(0.0, text="Llegint…")
        done = []
        def tick(_):
            done.append(1); bar.progress(len(done) / len(docs), text=f"Llegides {len(done)} de {len(docs)}")
        demo.llegeix_pendents(db.connect, client, docs, on_done=tick)
        st.success("Fet. Revisa-les a la pestanya Factures.")
    if not te_clau():
        st.warning("Per llegir factures cal la clau de l'API al fitxer .env (vegeu el README).")
    docs = db.list_documents(con(), client["id"])
    if docs:
        icon = {"pendent": "⏳ pendent", "llegit": "✅ llegit", "revisat": "👌 revisat", "error": "❌ error"}
        n_rev = {r["document_id"]: (r["motiu_revisio"] is not None and not r["revisada"]) for r in db.list_factures(con(), client["id"])}
        st.dataframe(pd.DataFrame([{"Document": d["id"], "Fitxer": d["fitxer_original"], "Pujat": d["data_pujada"],
                                    "Estat": icon[d["estat"]] + (" · cal revisar" if n_rev.get(d["id"]) else ""),
                                    "Error": d["error"] or ""} for d in docs]), hide_index=True, width="stretch")

# ---------- 2. factures ----------
with tab_factures:
    rows = [dict(r) for r in db.list_factures(con(), client["id"])]
    pend = [r for r in rows if r["motiu_revisio"] and not r["revisada"]]
    a, b, cc = st.columns(3)
    a.metric("Línies de factura", len(rows)); b.metric("Per revisar", len(pend)); cc.metric("Documents", len({r["document_id"] for r in rows}))
    if pend:
        st.warning("Les files marcades amb ⚠️ necessiten una revisió humana. Corregeix-les i marca «Revisada».")
    nomes = st.toggle("Mostra només les que cal revisar", value=False)
    vis = pend if nomes else rows
    if vis:
        df = pd.DataFrame(vis)
        df.insert(0, "⚠️", df.apply(lambda r: "⚠️" if r["motiu_revisio"] and not r["revisada"] else "", axis=1))
        cols = ["⚠️", "id", "document_id", "tipus", "data", "numero", "nom_contrapart", "nif_contrapart", "concepte", "categoria",
                "base_imposable", "tipus_iva", "quota_iva", "tipus_retencio", "import_retencio", "total", "es_simplificada",
                "deduible_iva", "deduible", "confianca_ia", "revisada", "motiu_revisio"]
        df = df[cols]
        for k in ("es_simplificada", "deduible_iva", "deduible", "revisada"):
            df[k] = df[k].astype(bool)
        edited = st.data_editor(
            df, hide_index=True, width="stretch", key=f"editor_{nomes}",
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
        if st.button("Desar canvis", type="primary"):
            c = con()
            orig = {r["id"]: r for r in vis}
            n = 0
            for _, r in edited.iterrows():
                o = orig[int(r["id"])]
                changes = {k: (int(r[k]) if isinstance(r[k], (bool,)) or k in ("es_simplificada", "deduible", "deduible_iva", "revisada") else r[k])
                           for k in db.EDITABLE if k in r and str(r[k]) != str(o[k] if not isinstance(r[k], bool) else bool(o[k]))}
                if not changes:
                    continue
                # Si canvia la categoria o si és tiquet, el CODI torna a decidir la deduïbilitat (llevat que s'hagi tocat a mà)
                if ("categoria" in changes or "es_simplificada" in changes or "tipus" in changes) and not ({"deduible", "deduible_iva"} & changes.keys()):
                    iva, irpf = deductibilitat(r["tipus"], r["categoria"], bool(r["es_simplificada"]))
                    changes.update(deduible_iva=int(iva), deduible=int(irpf))
                db.update_factura(c, int(r["id"]), changes); n += 1
            st.success(f"{n} files actualitzades"); st.rerun()
    else:
        st.info("No hi ha factures per mostrar.")

# ---------- 3. trimestre ----------
def taula_caselles(model: str, res: dict, fact_by_id: dict):
    for num, cas in res["caselles"].items():
        badge = " · 🟠 A VALIDAR" if cas["a_validar"] else ""
        es_percentatge = model == "303" and num in ("02", "05", "08", "65")
        imp = f"{cas['import']} %" if es_percentatge else euros(cas["import"])
        label = f"**[{num}]** {cas['descripcio']} — **{imp}**{badge}"
        if cas["factures"]:
            with st.expander(label):
                st.dataframe(pd.DataFrame([{k: fact_by_id[i][k] for k in ("id", "data", "numero", "nom_contrapart", "concepte", "base_imposable", "quota_iva", "import_retencio")}
                                           for i in cas["factures"] if i in fact_by_id]), hide_index=True, width="stretch")
        else:
            st.markdown(label)


with tab_trim:
    st.subheader(f"{trim}r trimestre de {any_}")
    if st.button("Calcular", type="primary") or "trim_res" in st.session_state:
        c = con()
        try:
            r = trimestre.calcula(c, client["id"], int(any_), int(trim))
            st.session_state["trim_res"] = True
        except ValueError as e:
            st.error(str(e)); st.stop()
        if r["pendents_revisio"]:
            st.warning(f"Hi ha {len(r['pendents_revisio'])} línies de factura pendents de revisar: el resultat pot canviar.")
        m1, m2 = st.columns(2)
        m1.metric("Model 303 · IVA a ingressar", euros(r["303"]["a_ingressar"]),
                  help="IVA que has cobrat als clients menys l'IVA de les despeses deduïbles")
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
        st.caption("🟠 A VALIDAR: número de casella o regla pendent de revisió per un expert (vegeu el README).")
        st.divider()
        st.markdown("### Fitxers oficials per importar a la Seu de l'AEAT")
        st.info("L'app **no presenta res a Hisenda**. Genera el fitxer en el format oficial de l'AEAT (diseño de registro). "
                "Un professional el pot importar al formulari del model a la Seu electrònica (botó «Importar»), revisar-lo "
                "i decidir allà si el presenta.")
        iban = st.text_input("IBAN per domiciliar el pagament (opcional)", placeholder="ES00 0000 0000 0000 0000 0000",
                             help="Si l'omples, el tipus de declaració passa a «U» (domiciliació). Si no, «I» (ingrés).").strip() or None
        try:
            f303 = aeat_fitxers.fitxer_303(r["303"], client["nif"], client["nom"], int(any_), int(trim), iban)
            f130 = aeat_fitxers.fitxer_130(r["130"], client["nif"], client["nom"], int(any_), int(trim), iban)
        except ValueError as e:
            st.error(f"No s'ha pogut generar el fitxer: {e}")
        else:
            b1, b2 = st.columns(2)
            b1.download_button("Descarregar fitxer oficial del 303 (no es presenta)", f303,
                               file_name=f"303_{any_}_{trim}T.txt", mime="text/plain")
            b2.download_button("Descarregar fitxer oficial del 130 (no es presenta)", f130,
                               file_name=f"130_{any_}_{trim}T.txt", mime="text/plain")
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
                               file_name=f"{nom}_{any_}T{trim}.csv", mime="text/csv")

# ---------- 4. xat ----------
with tab_xat:
    st.subheader("Pregunta sobre les teves factures i impostos")
    st.caption("Exemples: «Quant IVA hauré de pagar aquest trimestre?» · «Quina és la meva despesa més gran?» · "
               "«Quant he gastat en programari?» · «Quines factures estan pendents de revisar?» · «Quant he facturat a cada client?»")
    st.session_state.setdefault("chat_api", [])   # historial per a l'API (amb els blocs d'eines)
    st.session_state.setdefault("chat_ui", [])    # el que es mostra
    for role, text in st.session_state["chat_ui"]:
        with st.chat_message(role):
            st.markdown(text)
    if pregunta := st.chat_input("Escriu la teva pregunta…", disabled=not te_clau()):
        st.session_state["chat_ui"].append(("user", pregunta))
        with st.chat_message("user"):
            st.markdown(pregunta)
        with st.chat_message("assistant"):
            with st.status("Consultant les dades…", expanded=False) as status:
                def on_tool(nom, entrada):
                    status.write(f"`{nom}` {entrada.get('sql') or entrada}")
                st.session_state["chat_api"].append({"role": "user", "content": pregunta})
                try:
                    resposta = chat.respon(st.session_state["chat_api"], client, int(any_), int(trim), on_tool=on_tool)
                except Exception as e:
                    resposta = f"Error en contactar amb Claude: {e}"
                status.update(label="Fet", state="complete")
            st.markdown(resposta)
        st.session_state["chat_ui"].append(("assistant", resposta))
    if not te_clau():
        st.warning("El xat necessita la clau de l'API al fitxer .env.")
