"""Proves de la part de la lectura que és CODI (sense cridar l'API): emesa/rebuda, deduïbilitat, validacions."""
import extract
import validate

CLIENT = {"id": 1, "nif": "12345678Z"}


def llegida(**kw):
    base = dict(nif_emissor="B91000026", nom_emissor="Pixelsoft Demo SL", nif_receptor="12345678Z", nom_receptor="Laia",
                numero="PX-1", data="2026-01-05", concepte="Subscripció", categoria="programari", es_simplificada=False,
                linies=[extract.Linia(base_imposable=62, tipus_iva=21, quota_iva=13.02, tipus_retencio=0, import_retencio=0)],
                total=75.02, confianca=0.97, observacions="")
    base.update(kw)
    return extract.FacturaLlegida(**base)


def test_rebuda_ok():
    [f] = extract.a_files(llegida(), CLIENT, 10)
    assert f["tipus"] == "rebuda" and f["nif_contrapart"] == "B91000026" and f["deduible_iva"] == 1 and f["motiu_revisio"] is None


def test_emesa_si_emissor_es_el_client():
    l = llegida(nif_emissor="12345678Z", nom_emissor="Laia", nif_receptor="B90000019", nom_receptor="Cafès", categoria="altres",
                linies=[extract.Linia(base_imposable=1000, tipus_iva=21, quota_iva=210, tipus_retencio=15, import_retencio=150)], total=1060)
    [f] = extract.a_files(l, CLIENT, 10)
    assert f["tipus"] == "emesa" and f["categoria"] == "serveis_professionals" and f["nif_contrapart"] == "B90000019"


def test_quota_que_no_quadra_queda_per_revisar():
    l = llegida(linies=[extract.Linia(base_imposable=62, tipus_iva=21, quota_iva=31.02, tipus_retencio=0, import_retencio=0)], total=93.02)
    [f] = extract.a_files(l, CLIENT, 10)
    assert "no quadra amb la quota" in f["motiu_revisio"]


def test_confianca_baixa_queda_per_revisar():
    [f] = extract.a_files(llegida(confianca=0.5), CLIENT, 10)
    assert "confiança baixa" in f["motiu_revisio"]


def test_apat_amb_client_iva_no_deduible():
    l = llegida(categoria="atencions_clients",
                linies=[extract.Linia(base_imposable=68.18, tipus_iva=10, quota_iva=6.82, tipus_retencio=0, import_retencio=0)], total=75)
    [f] = extract.a_files(l, CLIENT, 10)
    assert f["deduible_iva"] == 0 and f["deduible"] == 1


def test_tiquet_simplificat():
    l = llegida(nif_receptor=None, nom_receptor=None, es_simplificada=True, categoria="dietes",
                linies=[extract.Linia(base_imposable=11, tipus_iva=10, quota_iva=1.1, tipus_retencio=0, import_retencio=0)], total=12.1)
    [f] = extract.a_files(l, CLIENT, 10)
    assert f["deduible_iva"] == 0 and f["motiu_revisio"] is None


def test_nif():
    assert validate.valida_nif("12345678Z") and not validate.valida_nif("12345678A")
    assert validate.valida_nif("B91000026") and not validate.valida_nif("B91000027")
    assert validate.valida_nif("X1234567L") and validate.valida_nif("ES B91000026")
