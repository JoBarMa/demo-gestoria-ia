# Demo · Gestoria amb IA

Demo local d'una gestoria en línia per a autònoms, inspirada en Melso. Tot és inventat: una dissenyadora gràfica de
Barcelona (Laia Ferrer Inventada, NIF 12345678Z) i 24 factures del **1r trimestre de 2026** (7 emeses, 17 rebudes).

Flux: **pujar factures → Claude les llegeix → el codi calcula el 303 i el 130 → pantalla casella per casella i llibres
registre → xat que respon preguntes consultant la base de dades.**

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

1. A la barra lateral, **Carregar dades de demo** esborra la base de dades i carrega les factures inventades. Hi ha
   dues opcions:
   - **Llegides amb IA**: és el flux real. Cal la clau i triga uns segons per factura, en paral·lel.
   - **Dades exactes, sense IA**: copia `fake_data/expected.json`, per assajar sense clau ni connexió.
2. **Pujar factures**: arrossega PDF o fotos. Els originals de la demo són a `data/demo_invoices/`.
3. **Factures**: taula editable. Les línies marcades amb ⚠️ tenen el motiu de revisió al costat. En canviar la
   categoria, el codi torna a decidir si és deduïble.
4. **Trimestre**: amb el botó **Calcular** es mostren el 303 i el 130 casella per casella, amb un desplegable de les
   factures que hi contribueixen, i els llibres d'ingressos i de despeses (descarregables en CSV).
5. **Xat**: preguntes en català o en castellà.

Altres ordres:

```bash
python fake_data/generate.py     # torna a generar les factures (PDF i fotos simulades) i expected.json
pytest                           # proves del motor fiscal i de la lògica de lectura (sense API)
python check_demo.py lectura     # llegeix les 24 factures amb Claude i compara camp a camp (uns cèntims)
python check_demo.py xat         # fa les 5 preguntes de prova
```

## Resultat esperat (1T 2026)

| Model | Resultat |
| --- | --- |
| 303 · IVA | meritat 2.562,00 € − deduïble 608,95 € = **1.953,05 € a ingressar** |
| 130 · IRPF | ingressos 12.200,00 € − despeses 2.998,11 € = rendiment 9.201,89 €; 20 % = 1.840,38 € − retencions 1.740,00 € = **100,38 € a ingressar** |

`expected.json` es calcula amb sumes directes a `generate.py`, sense fer servir el motor de `tax/`, i les proves
comproven que el motor dona el mateix resultat.

## Decisions respecte del brief

- **Trimestre: el 1r de 2026**, no el 3r. El 130 acumula des de l'1 de gener i la demo només té un trimestre de
  dades. Amb el 1r trimestre, l'acumulat és correcte sense haver d'inventar els trimestres anteriors.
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

A la pestanya **Trimestre** hi ha dos botons que descarreguen el 303 i el 130 en el format oficial d'importació de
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
trimestre.py      crida el motor fiscal i en desa el resultat (el fan servir la pantalla i el xat)
chat.py           xat amb eines (consulta_sql, resultats_trimestre)
demo.py           càrrega de les dades de demo
check_demo.py     comprovacions amb l'API (lectura i xat)
tax/              motor fiscal: rules_2026.py, model_303.py, model_130.py, books.py
aeat/             fitxers oficials 303/130 (fitxers.py) i posicions del disseny de registre (dissenys.py)
fake_data/        generate.py (factures inventades) i expected.json
tests/            pytest
```

No hi ha cap repositori remot: el projecte només viu en local.
