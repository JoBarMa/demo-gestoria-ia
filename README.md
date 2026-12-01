# Demo · Gestoria amb IA

Demo d'una gestoria en línia per a autònoms, inspirada en Melso. Tot és inventat: **4 autònoms** amb factures de
**2025 1T a 2026 3T** ja carregades, i les del **4t trimestre de 2026** (octubre i novembre) en PDF per pujar-les en
directe.

| Usuari | Autònom | Activitat | Particularitat |
| --- | --- | --- | --- |
| `laia` | Laia Ferrer Inventada | Disseny gràfic | Lloguer de despatx amb retenció del 19 %; 1T 2026 = la llista feta a mà |
| `marc` | Marc Soler Fictici | Programació | Pocs encàrrecs i grans; coworking |
| `nuria` | Núria Puig Imaginària | Fotografia | Activitat empresarial: sense retencions; 1T 2025 amb el 303 negatiu |
| `pau` | Pau Vidal Exemple | Traducció | Alta el febrer de 2025, retenció del 7 %; 1T 2025 amb el 303 negatiu |
| `jordi` | Jordi Roca Demostració | Consultoria de màrqueting | Alta l'octubre de 2026: **cap factura carregada**, per pujar-les totes en directe |

Flux: **pujar factures → Claude les llegeix → el codi calcula el 303 i el 130 → pantalla casella per casella i llibres
registre → xat que respon preguntes consultant les dades del client.**

## Dues cares: client i gestor

Un sol inici de sessió (usuari + contrasenya; a la demo tots comparteixen `APP_PASSWORD`).

- **Client** (`laia`, `marc`, `nuria`, `pau`, `jordi`): només veu la seva empresa. Pestanyes:
  - **Inici**: ingressos, despeses i benefici de l'any, el proper pagament i el resultat de cada trimestre;
  - **Factures**: pujar-ne i veure-les (només lectura: les correccions les fa la gestoria);
  - **Emetre factura**: fer factures amb registre VeriFactu (vegeu més avall);
  - **Càlculs**: el 303 i el 130 casella per casella i els llibres registre;
  - **Xat**: només sobre les seves dades.
- **Gestor** (`gestor`): a la barra lateral tria un client (per defecte cap: es veu el panell de tots els clients) i
  el veu igual que el client, amb permisos de més:
  - editar i revisar factures;
  - **esborrar documents** (s'esborren també les factures que se n'han llegit: el client tampoc no les veu més);
  - descarregar els fitxers oficials del 303 i el 130;
  - reiniciar les dades de demo.

El xat d'un client fa les consultes sobre una còpia en memòria que **només conté les files d'aquell client**: encara
que la consulta demani un altre client, no hi és (`chat.base_del_client`, provat a `tests/test_multi.py`).

## Principi d'arquitectura

**La IA llegeix i conversa; el codi calcula.**

| Capa | Fitxer | IA? |
| --- | --- | --- |
| Lectura de factures (PDF o foto) | `extract.py` | Sí: Claude omple un esquema JSON fix (sortida estructurada) |
| Emesa o rebuda, deduïbilitat, validacions | `extract.py`, `validate.py`, `tax/rules_2026.py` | No: el NIF de l'emissor es compara amb el del client; la deduïbilitat surt de la categoria |
| Models 303 i 130, llibres registre | `tax/` | No: codi determinista amb proves (`tests/`) |
| Xat | `chat.py` | Sí, però els imports dels models els dona l'eina `resultats_trimestre`, que crida el motor fiscal |

Claude només fa servir dues eines al xat: `consulta_sql`, que fa `SELECT` amb SQLite obert en mode només lectura i
rebutja qualsevol altra sentència, i `resultats_trimestre`. Els imports del xat i de la pantalla surten del mateix
càlcul.

## Instal·lació

Cal Python 3.11 o superior.

```bash
cd demo-gestoria-ia
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # i hi poses la teva ANTHROPIC_API_KEY
```

La clau només va al `.env`, que és a `.gitignore`. El model és `claude-sonnet-5-5` i es pot canviar al `.env`
(`MODEL=...`). Si el model declina una petició, l'API la torna a fer amb el model de reserva per defecte
(`fallbacks: "default"`).

## Execució

```bash
streamlit run app.py
```

1. Si la base de dades és buida, l'app hi carrega sola els 5 clients amb les dades exactes (sense IA ni cost).
2. Entra com a client o com a gestor (vegeu més amunt).
3. Per ensenyar la lectura amb IA, puja les factures del 4T 2026 d'un client: són a
   `data/demo_invoices/<usuari>/2026-4T/`. Cada carpeta té una trampa: una factura reenviada (surt com a
   «possible duplicat») i un tiquet fotografiat (l'IVA no es pot deduir).
4. El gestor pot tornar a deixar-ho tot com al principi amb **Reiniciar dades de demo**.

Altres ordres:

```bash
python fake_data/generate.py     # torna a generar les factures (PDF i fotos simulades) i expected.json
pytest                           # proves del motor fiscal i de la lògica de lectura (sense API)
python check_demo.py lectura marc 2026-4   # Claude llegeix un període d'un client i es compara camp a camp (uns cèntims)
python check_demo.py xat laia               # fa les preguntes de prova
```

## Resultat esperat (Laia, 1T 2026)

| Model | Resultat |
| --- | --- |
| 303 · IVA | meritat 2.562,00 € − deduïble 608,95 € = **1.953,05 € a ingressar** |
| 130 · IRPF | ingressos 12.200,00 € − despeses 2.998,11 € = rendiment 9.201,89 €; 20 % = 1.840,38 € − retencions 1.740,00 € = **100,38 € a ingressar** |

`expected.json` es calcula amb sumes directes a `generate.py`, sense fer servir el motor de `tax/`, per a **tots els
trimestres dels 4 clients**, i les proves comproven que el motor dona el mateix resultat. Entre trimestres:
- 303: el que surt negatiu es compensa als trimestres següents (caselles 110 / 78 / 87). Simplificació: al 4T també es
  compensa (no es demana devolució).
- 130: acumulat des de l'1 de gener; la casella 05 resta els 07 positius dels trimestres anteriors del mateix any.

## Decisions respecte del brief

- **Deduïbilitat en dues columnes.** `deduible_iva` serveix per al 303 i `deduible` per al 130, perquè un dinar amb un
  client és deduïble a l'IRPF però no a l'IVA. També s'hi han afegit `es_simplificada` (tiquets) i `motiu_revisio`.
- **La IA no decideix res fiscal.** Només proposa la categoria, i la deduïbilitat la fixa la taula `CATEGORIES` de
  `tax/rules_2026.py`.
- **Proveïdors espanyols inventats en lloc d'Adobe o Google.** Les factures reals d'aquestes empreses venen
  d'Irlanda: són operacions intracomunitàries amb inversió del subjecte passiu, que queden fora d'abast (vegeu el
  punt 12 de la llista de sota).
- **Un client particular sense retenció** (F2026-005). Fa que el 130 surti positiu i ensenya com hi entren les
  retencions.

## Fitxers oficials del 303 i del 130 (no es presenten)

A la pestanya **Càlculs** (només el gestor) hi ha dos botons que descarreguen el 303 i el 130 en el format oficial d'importació de
l'AEAT (*diseño de registro*: text d'amplada fixa, ISO-8859-1). **L'app no es connecta a Hisenda ni presenta res.**
El fitxer es pot importar al formulari del model a la Seu electrònica (botó «Importar»), revisar-lo allà i, si un
professional ho decideix, presentar-lo des d'allà.

- Codi: `aeat/fitxers.py`. Les posicions de cada camp són a `aeat/dissenys.py`, generat amb
  `aeat/genera_dissenys.py` a partir dels fulls oficials (sede.agenciatributaria.gob.es → Diseños de registro):
  303 de 2026 (`DR303e26v101.xlsx`, pàgines 01 i 03, i DID si hi ha IBAN) i 130 (`DR130e15v12.xls`).
- Tipus de declaració. 303: I (ingrés), U (domiciliació, si s'indica IBAN), C (a compensar), D (devolució al 4T amb
  IBAN), N (resultat zero). 130: I, U o N.
- Marques d'identificació del 303 (posicions 109-130): territori comú, només règim general, sense REDEME, criteri de
  caixa, prorrata, concurs ni SII. Al 4T: no exonerat del 390 i volum d'operacions diferent de zero. **A VALIDAR**
  per a cada client real.
- El nom s'escriu com «COGNOMS NOM», suposant que la primera paraula del nom del client és el nom de pila.
- Els camps de l'entitat desenvolupadora (versió del programa i NIF) són per a programari homologat: aquí la versió és
  `0100` i el NIF queda en blanc.
- `tests/test_aeat.py` comprova les posicions i que, rellegint el fitxer, cada casella dona el mateix import que el
  motor fiscal.

## Emetre factures amb VeriFactu (generat en local, no s'envia)

La pestanya **Emetre factura** fa factures completes (F1) als clients de l'autònom:

- **Numeració correlativa** en una sèrie pròpia de l'app (`V2026-001`, `V2026-002`…). La data no pot ser futura ni
  anterior a la de l'última factura de la sèrie.
- **Registre d'alta VeriFactu** de cada factura (`verifactu/registre.py`), en el format de l'esquema oficial
  `SuministroLR.xsd` (còpia a `verifactu/xsd/`; `tests/test_verifactu.py` valida cada XML generat contra l'esquema).
- **Empremta SHA-256 encadenada** amb el registre anterior del mateix emissor, calculada com diu l'especificació de
  l'AEAT (el test reprodueix els dos exemples oficials). «Comprovar la cadena» recalcula totes les empremtes: si algú
  canvia un registre a la base de dades, es detecta.
- **PDF amb el QR tributari** (correcció M, 32 mm) i les llegendes «QR tributario:» i «VERI*FACTU». El QR apunta a
  l'entorn de **proves** de l'AEAT, perquè els registres no s'hi envien.
- La factura entra a la taula de factures com a **emesa**: compta per al 303 i el 130.
- Una factura emesa **no es pot esborrar** (la cadena quedaria trencada).

Encara no fa: enviar els registres (a l'AEAT o a un intermediari), registres d'anul·lació, factures rectificatives,
factures simplificades, operacions exemptes o amb inversió del subjecte passiu, ni signatura. El productor del
programa (`SISTEMA` a `verifactu/registre.py`) té dades inventades: en producció hi aniria l'empresa que signa la
declaració responsable.

## Supòsits fiscals a validar

Tots aquests punts són per a l'expert. Al codi, els números de casella dubtosos porten el comentari `# A VALIDAR` i a la
pantalla surten marcats amb 🟠.

1. **Caselles del 303.** Comprovades amb el disseny de registre oficial de 2026 (DR303e26v101): 4 % → 01/02/03,
   10 % → 04/05/06, 21 % → 07/08/09 (la casella de tipus porta la constant 00400 / 01000 / 02100). Les files 150-155
   i 165-167 són addicionals i queden a zero. Totals: 27, 28, 29, 45, 46, 64, 65, 66, 110 / 78 / 87, 69 i 71.
2. **Caselles del 130.** Comprovades amb el disseny de registre vigent (DR130e15v12, v1.2): secció I 01-07, secció
   III 12-19.
3. **Obligació de presentar el 130.** Un professional no ha de presentar-lo si almenys el 70 % dels ingressos de l'any
   anterior van tenir retenció (art. 109.1 RIRPF). Amb aquestes dades (95 % amb retenció), la clienta probablement
   n'estaria exempta. La demo el calcula igualment per ensenyar-ne el mecanisme.
4. **Despeses de difícil justificació (estimació directa simplificada).** No s'han aplicat: la deducció del 5 % del
   rendiment net, amb un màxim de 2.000 € l'any. El brief defineix el rendiment com a ingressos − despeses. Cal
   confirmar si s'han d'incloure al 130.
5. **Minoració de l'art. 110.3.c RIRPF** (casella 13). Se suposa un rendiment net de 2025 superior a 12.000 € i, per
   tant, 0 €. Al cas real cal la dada de l'any anterior.
6. **Àpats amb clients.** L'IVA no és deduïble (art. 96.Ú.5 LIVA). A l'IRPF són deduïbles com a «atencions a clients»
   amb el límit de l'1 % de la xifra de negocis. El límit s'aplica sobre els ingressos acumulats del període, però és
   anual: cal confirmar com aplicar-lo en un pagament fraccionat.
7. **Tiquets (factura simplificada sense NIF del destinatari).** L'IVA no és deduïble. A l'IRPF també s'ha tractat com
   a no deduïble (és un esmorzar propi). Les dietes de l'autònom són deduïbles amb límits (26,67 €/dia a Espanya,
   pagament electrònic, en un establiment de restauració).
8. **Telefonia i internet: afectació del 100 %.** Si l'ús és mixt, cal prorratejar l'IVA i la despesa.
9. **Equip de 249 € (tauleta gràfica): despesa sencera.** S'aplica la llibertat d'amortització per a elements de poc
   valor (fins a 300 €). Per sobre, s'hauria d'amortitzar.
10. **Lloguer del despatx amb retenció del 19 %.** És deduïble. L'autònoma ha d'ingressar la retenció amb el model 115
    i el resum anual 180, que són fora d'abast.
11. **Quota d'autònoms (RETA).** No hi és perquè no té factura. En un cas real és una despesa deduïble important i
    s'ha d'afegir al 130.
12. **Operacions amb l'estranger.** Proveïdors comunitaris (inversió del subjecte passiu, caselles 10-11 i 36-37 del
    303 i model 349), importacions i clients de fora d'Espanya: fora d'abast.
13. **Retenció del 7 % per als professionals que comencen** (els tres primers anys). Les regles hi són, però la demo fa
    servir el 15 %.
14. **303 negatiu.** Es mostra com a «a compensar», sense devolució fins al 4t trimestre. Les quotes a compensar de
    períodes anteriors (caselles 110 / 78 / 87) són 0 a la demo; si n'hi ha, només se n'aplica fins a deixar el
    resultat a zero i la resta passa a la 87.
15. **Arrodoniment.** Cada quota es llegeix tal com surt a la factura i les caselles són sumes de quotes, no base
    total × tipus. Cal confirmar si interessa recalcular.
16. **Data de meritació = data de la factura.** No es tracten els cobraments anticipats ni el criteri de caixa.

## Estructura

```
app.py            interfície Streamlit
db.py             esquema i accés a SQLite (data/gestoria.db)
extract.py        lectura de factures amb Claude + decisions en codi
validate.py       NIF/NIE/CIF, quadratura d'imports, duplicats
trimestre.py      calcula els trimestres en ordre (compensacions del 303, pagaments anteriors del 130)
chat.py           xat amb eines (consulta_sql, resultats_trimestre)
demo.py           càrrega de les dades de demo i esborrat de documents
check_demo.py     comprovacions amb l'API (lectura i xat)
tax/              motor fiscal: rules_2026.py, model_303.py, model_130.py, books.py
aeat/             fitxers oficials 303/130 (fitxers.py) i posicions del disseny de registre (dissenys.py)
verifactu/        emissió de factures: registre i empremta (registre.py), PDF amb QR (pdf.py), emissio.py, xsd/
fake_data/        generate.py (5 autònoms, 2025-2026) i expected.json
tests/            pytest
```

Codi a GitHub (repositori públic, sense secrets) i desplegat a Streamlit Cloud. La base de dades del servidor no és permanent: quan l'app es reinicia, es torna a carregar sola amb les dades de demo.
