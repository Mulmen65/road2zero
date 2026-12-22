"""Excel-mall: alla indata för ett eller flera scenarier i en ren arbetsbok med samma flikar som Indata i verktyget.

Arbetsboken är byggd för att fyllas i för hand:
  - ett blad per flik i Indata (0 Projekt, 1 Byggnader, 2 Anläggning … 8 Negativa utsläpp), plus Emissionsfaktorer och Egna faktorer,
  - blad med enskilda värden har en kolumn per scenario (Scenario A, B, C) bredvid enhet och standardvärde,
  - blad med listor (byggbestånd, anläggningsytor, markövergångar …) har en rad per post och kolumnen Scenario först,
    så att man lägger till rader för fler byggnadstyper, stommar, energiklasser och liknande,
  - val (byggnadstyp, stomme, energiklass, kommun, bana …) görs med rullistor; tal skrivs in,
  - tomma celler betyder modellens standardvärde med källa.

fran_mall() bygger indata per scenario och kör dem genom scenario.fran_json(), som för JSON-filer. excel_indata.fran_excel()
känner igen mallen (det dolda bladet _listor) och läser den hit, så att alla filrutor i Plan och CityScenario tar emot mallen.
Modulen använder inte Streamlit och innehåller inga faktorer: standardvärdena kommer ur faktabiblioteket.
"""
from __future__ import annotations

import copy
import io
import json

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .factlib import Faktabibliotek, ladda
from .konstanter import (ANLAGGNINGSTYPER, BILMETOD, BYGGNADSTYPER, DRIVLINOR, FORADLINGSVINST, KATEGORI_NAMN, KMMETOD, MARKTYPER,
                         NIVA_NAMN, SCHABLON_PRODUKT, SKOTSEL, STOMMAR, TILL_MARK, TRADSLAG, VIRKESPRODUKTER)
from .omradesbudget import KALLOR, OMRADEN_STD, SANNOLIKHET, STANDARD as BUDGET_YTA, TEMP
from .scenario import fran_json, ny_andel, tomt
from .utveckling import EL_ETIKETT, FJV_FORMER, PERIODNAMN, fjv_kurva

MARKOR = "_listor"                  # dolt blad med rullistornas alternativ; visar att arbetsboken är en mall
FORMAT = "road2zero-indatamall 1"
RADER = 300                         # rader med rullistor i listbladen
MORK = PatternFill("solid", fgColor="103C38")
FYLL = PatternFill("solid", fgColor="FFF8E1")      # celler att fylla i
STD = PatternFill("solid", fgColor="F1F3F2")        # standardvärden och förklaringar
AVSNITT = PatternFill("solid", fgColor="DCE7E2")
VIT = Font(bold=True, color="FFFFFF")
FET = Font(bold=True)
GRA = Font(color="5B6660", italic=True)
LINJE = Border(bottom=Side(style="thin", color="D5DBD8"))
JA, NEJ = "Ja", "Nej"
FORDELNINGAR = ["jämn", "framtung", "baktung", "egen"]
ALLA_KLASSER = ["A", "B", "C", "D", "E", "F", "G", "Uppvärmt", "Ouppvärmt"]
FASER = ["Inför planuppdrag", "Planprogram", "Detaljplan, samråd", "Detaljplan, granskning", "Genomförande"]


# ---------- alternativ i rullistorna ----------

def _fjv_etiketter(fb: Faktabibliotek) -> dict:
    return {**{k: r["namn"] for k, r in fb.fjarrvarmebanor["banor"].items()},
            "egen": "Eget startvärde och egna periodtakter", "kurva": "Egen kurva: startvärde, minskning, form och årtal"}


def _listor(fb: Faktabibliotek, scenarier: list[str]) -> dict[str, dict]:
    """Rullistor: namn -> {intern nyckel: etikett i Excel}."""
    return {
        "scenario": {s: s for s in scenarier},
        "janej": {True: JA, False: NEJ},
        "kommun": {k: k for k in fb.kommuner["kommun"]},
        "fas": {f: f for f in FASER},
        "elval": dict(EL_ETIKETT),
        "fjvbana": _fjv_etiketter(fb),
        "fjvform": dict(FJV_FORMER),
        "temperatur": {t: f"{t} °C" for t in fb.budget["temperatur"].unique()},
        "sannolikhet": {int(p): f"{int(p)} %" for p in sorted(fb.budget["sannolikhet"].unique())},
        "niva": dict(NIVA_NAMN),
        "byggnadstyp": {k: v[0] for k, v in BYGGNADSTYPER.items()},
        "stomme": dict(STOMMAR),
        "fordelning": {f: f for f in FORDELNINGAR},
        "energiklass": {k: k for k in ALLA_KLASSER},
        "traprodukt": {p: p for p in [SCHABLON_PRODUKT, *VIRKESPRODUKTER]},
        "anlaggningstyp": dict(ANLAGGNINGSTYPER),
        "utforande": {"standard": "standard", "klimatförbättrad": "klimatförbättrad"},
        "massa": {"Schakt": "Schakt", "Sanering": "Sanering"},
        "fran_mark": {m: m for m in MARKTYPER},
        "till_mark": {m: m for m in TILL_MARK},
        "tradslag": {t: t for t in TRADSLAG},
        "skotsel": {t: t for t in SKOTSEL},
        "foradlingsvinst": {v: f"{v} %" for v in FORADLINGSVINST},
        "faktor": {r["faktor"]: r["namn"] for _, r in fb.utveckling.iterrows()},
        "bilmetod": dict(BILMETOD),
        "kmmetod": dict(KMMETOD),
        "budgetkalla": dict(KALLOR),
        "budgettemp": {t: f"{t} °C" for t in TEMP},
        "budgetsannolikhet": {p: f"{p} %" for p in SANNOLIKHET},
        "budgetomrade": {o: o for o in OMRADEN_STD},
    }


# ---------- bladen ----------
# Blad med enskilda värden: (sökväg i indata, etikett, enhet, typ, rullista eller None, förklaring). Typ: tal, heltal, text,
# procent (andel 0–1 i indata, procent i Excel), val (rullista). En rad med sökvägen None är en avsnittsrubrik.

def _vardeblad(fb: Faktabibliotek) -> dict[str, list[tuple]]:
    kp = fb.kostprofiler.set_index("profil")
    ov = fb.ovrig.set_index("kategori")
    # Parametrar som redan är egna rader i mallen (eller bara bygger faktabibliotekets personbilsbana) står inte under Egna faktorer.
    hoppa = ("mob.mix.", "mob.phev_eldrift", "mob.bensin.fossil", "mob.diesel.fossil", "mob.trafikokning", "mob.km_riket", "off.",
             "flyg.per_inv", "allm.personer_per_hushall", "allm.bta_per_hushall", "fjv.startvarde", "ovr.hushall_total",
             "el.startvarde_egen")
    mp = fb.markpooler.set_index("marktyp")
    bv = fb.bevarande.set_index("till_markanvandning")
    poolnamn = {"soc": "markkol (SOC)", "dom": "förna och död ved (DOM)", "bio": "biomassa"}
    return {
        "0 Projekt": [
            (None, "Projekt"),
            ("projekt/namn", "Namn på scenariot", "", "text", None, "Visas i verktyget och i resultaten."),
            ("projekt/kommun", "Kommun", "", "val", "kommun", "Styr förvalt bilinnehav och körsträcka. Annan kommun: riksmedel."),
            ("projekt/fas", "Planeringsfas", "", "val", "fas", ""),
            ("projekt/crb_fil", "CRB-fil som hör till scenariot", "filnamn", "text", None,
             "Valfritt. Läs in CRB-filen först (karta, ytor, markkol) och sedan mallen; appen varnar om scenariot har en annan CRB-fil."),
            ("projekt/startar", "Startår", "år", "heltal", None, "Första året i analysen."),
            ("projekt/slutar", "Slutår", "år", "heltal", None, "Sista året i analysen (standard 50 år)."),
            ("geografi/kommunkod", "Kommunkod (SCB)", "", "text", None, "Fyra siffror, till exempel 1280. Styr kartan."),
            ("geografi/deso", "DeSO-områden", "", "lista", None, "SCB:s DeSO-koder åtskilda med kommatecken. Styr kartan."),
            ("geografi/kommentar", "Kommentar om geografin", "", "text", None, ""),
            (None, "Hushåll"),
            ("hushall/personer_per_hushall", "Personer per hushåll", "personer", "tal", None, ""),
            ("hushall/bta_per_hushall", "BTA per hushåll", "m² BTA", "tal", None, "Ger antalet hushåll ur bostädernas BTA."),
            (None, "Energi: el och fjärrvärme"),
            ("utveckling/el_val", "Elens klimatfaktor", "", "val", "elval", "Gäller byggnader, elbilar och solel."),
            ("parametrar/el.startvarde_egen", "Eget startvärde för el", "g CO2e/kWh", "tal", None,
             "Används bara med valet Eget startvärde."),
            ("fjarrvarme/bana", "Reduktionsbana för fjärrvärme", "", "val", "fjvbana", "Tomt: nätets förval."),
            ("fjarrvarme/startvarde", "Fjärrvärmens startvärde (egen bana)", "g CO2e/kWh", "tal", None,
             "Med Eget startvärde och egna periodtakter. Periodtakterna står på bladet Emissionsfaktorer (raden Fjärrvärme)."),
            ("fjarrvarme/egen_kurva/startvarde", "Egen kurva: startvärde 2026", "g CO2e/kWh", "tal", None, "Bara med Egen kurva."),
            ("fjarrvarme/egen_kurva/minskning", "Egen kurva: minskning till slutåret", "% av startvärdet", "tal", None, ""),
            ("fjarrvarme/egen_kurva/form", "Egen kurva: form", "", "val", "fjvform", ""),
            ("fjarrvarme/egen_kurva/start_ar", "Egen kurva: första år", "år", "heltal", None, ""),
            ("fjarrvarme/egen_kurva/slut_ar", "Egen kurva: slutår", "år", "heltal", None, ""),
            (None, "Emissionsfaktorer över tid"),
            ("utveckling/anl_foljer_betong", "Anläggning följer Betong BAU:s kurva", "", "val", "janej", ""),
            ("utveckling/ovrig_foljer_bilprod", "Övrig konsumtion följer bilproduktionens kurva", "", "val", "janej", ""),
            (None, "Klimatbudget"),
            ("budget/temperatur", "Temperaturgräns", "", "val", "temperatur", ""),
            ("budget/sannolikhet", "Sannolikhet att hålla gränsen", "", "val", "sannolikhet", ""),
            ("budget/niva", "Redovisningsnivå att jämföra med", "", "val", "niva", ""),
            (None, "Klimatbudget för den exploaterade ytan (sidan Klimatbudget → Exploaterad yta)"),
            ("budget/yta/kalla", "Budgetkälla", "", "val", "budgetkalla", "Weber: budgeten beror på metanminskningen. Forster: valbar "
             "sannolikhet. I CityScenario: ange samma val för alla scenarier, så att de jämförs mot samma budget."),
            ("budget/yta/temperatur", "Temperaturgräns för ytans budget", "", "val", "budgettemp", ""),
            ("budget/yta/metan", "Metan 2050 jämfört med 2020 (bara Weber)", "% minskning", "tal", None, "Tomt: faktabibliotekets värde."),
            ("budget/yta/sannolikhet", "Sannolikhet (bara Forster)", "", "val", "budgetsannolikhet", ""),
            ("budget/yta/slutar", "Budgeten till och med år", "år", "heltal", None, ""),
            ("budget/yta/omrade", "Standardandelar för", "", "val", "budgetomrade", "Kategoriernas andel av konsumtionsutsläppen "
             "(Konsumtionskompassen)."),
            ("budget/yta/kategorier", "Klimatkategorier i budgeten", "", "lista", None,
             "Namnen åtskilda med kommatecken: " + ", ".join(KATEGORI_NAMN) + "."),
            *[(f"budget/yta/andelar/{x}", f"Egen andel: {x}", "% av invånarnas budget", "tal", None,
               "Tomt: standardandelen. Gäller bara när kategorin ingår i budgeten.") for x in KATEGORI_NAMN],
            (None, "Ytor ur CRB-filen (bladet 3b Ytor)"),
            ("mark/karta/omraden/bygger", "Ytorna bygger scenariot", "", "val", "janej",
             "Ja: varje vald yta ger bostäder och arbetsplatser med ytans egna byggår. Nej: ytorna ger bara markkolet."),
            ("mark/karta/omraden/start", "Ytornas byggstart när de inte bygger scenariot", "år", "heltal", None,
             "Tomt: scenariots byggår för byggnader och anläggningar."),
            ("mark/karta/omraden/slut", "Ytornas sista byggår när de inte bygger scenariot", "år", "heltal", None, ""),
        ],
        MARKBLAD: [
            (None, "Kolförråd per marktyp, för markövergångarna på bladet 3 Markanvändning (tomt = faktabibliotekets värde)"),
            *[(f"mark/pooler/{mt}/{p}", f"{mt}: {n}", "t C/ha", "tal", None, "") for mt in mp.index for p, n in poolnamn.items()],
            (None, "Bevarad andel per markanvändning efter övergången (tomt = faktabibliotekets värde)"),
            *[(f"mark/bevarande/{t}/{p}", f"{t}: {n}", "% bevaras", "tal", None, "") for t in bv.index for p, n in poolnamn.items()],
        ],
        "4 Mobilitet": [
            (None, "De boendes bilar"),
            ("mobilitet/bilmetod", "Bilar per hushåll: metod", "", "val", "bilmetod",
             "Täthet och läge och DeSO kräver CRB-ytor i Malmö. Tomt: eget värde om raden Bilar per hushåll är ifylld, annars kommunens."),
            ("mobilitet/bilar_per_hushall", "Bilar per hushåll", "bilar/hushåll", "tal", None, "Med metoden Eget värde. Tomt: kommunens värde."),
            ("mobilitet/ptal", "P-tal, bilplatser per bostad", "bilplatser/bostad", "tal", None,
             "Med metoden P-tal blir bilar per hushåll lika med P-talet."),
            ("mobilitet/kmmetod", "Körsträcka per bil: metod", "", "val", "kmmetod",
             "Skattad per DeSO kräver CRB-ytor i Malmö. Tomt: eget värde om raden Körsträcka per bil är ifylld, annars kommunens."),
            ("mobilitet/km_per_bil", "Körsträcka per bil", "km/år", "tal", None, "Med metoden Eget värde. Tomt: kommunens värde."),
            ("mobilitet/phev_eldrift", "Laddhybridens eldriftsandel", "%", "procent", None, ""),
            ("mobilitet/bensin_fossil", "Fossil andel i bensin", "%", "procent", None, ""),
            ("mobilitet/diesel_fossil", "Fossil andel i diesel", "%", "procent", None, ""),
            (None, "Drivlinemix i startåret (andel av körsträckan, summa 100 %)"),
            *[(f"mobilitet/mix/{d}", n, "%", "procent", None, "") for d, n in DRIVLINOR.items()],
        ],
        "5 Mat": [
            (None, "Kostprofiler: andel av invånarna (summa 100 %)"),
            *[(f"mat/andelar/{p}", kp.loc[p, "namn"], "%", "procent", None, "") for p in kp.index],
            (None, "Klimatavtryck per kostprofil"),
            *[(f"mat/avtryck/{p}", kp.loc[p, "namn"], "kg CO2e/dag", "tal", None, "") for p in kp.index],
            (None, "Kalibrering och omställning"),
            ("mat/kalibrering", "Kalibrera till svensk nivå", "", "val", "janej", ""),
            ("mat/omstallning", "Omställning av kosten", "", "val", "janej", "Ja: andelarna går mot målandelarna till målåret."),
            ("mat/malar", "Målår för omställningen", "år", "heltal", None, ""),
            *[(f"mat/mal_andelar/{p}", f"Målandel: {kp.loc[p, 'namn']}", "%", "procent", None, "") for p in kp.index],
        ],
        "6 Konsumtion och flyg": [
            (None, "Övrig konsumtion per invånare"),
            *[(f"ovrig/varden/{k}", ov.loc[k, "namn"], "t CO2e/inv. och år", "tal", None, "") for k in ov.index],
            (None, "Flygresor"),
            ("flyg/per_inv", "Flygresor per invånare", "t CO2e/inv. och år", "tal", None, ""),
        ],
        "7 Offentlig sektor": [
            (None, "Offentlig sektor per invånare"),
            ("offentlig/konsumtion", "Offentlig konsumtion", "t CO2e/inv. och år", "tal", None, ""),
            ("offentlig/investeringar", "Investeringar", "t CO2e/inv. och år", "tal", None, ""),
            ("offentlig/andel", "Offentlig andel av investeringarna", "%", "procent", None, ""),
        ],
        "Egna faktorer": [
            (None, "Faktorer och parametrar (tomt = faktabibliotekets värde)"),
            *[(f"parametrar/{r['id']}", f"{r['modul']}: {r['namn']}", str(r["enhet"]), "tal", None, str(r["kommentar"] or ""))
              for _, r in fb.parametrar.iterrows() if not str(r["id"]).startswith(hoppa)],
        ],
    }


# Listblad: (kolumnrubrik, nyckel, typ, rullista eller None, bredd). Typ som ovan; "takt" är BTA per år som text.
LISTBLAD = {
    "1 Byggnader": ("byggnader", [
        ("Byggnadstyp", "typ", "val", "byggnadstyp", 22), ("Stomme", "stomme", "val", "stomme", 22),
        ("BTA (m²)", "bta", "tal", None, 12), ("Första år klar", "forsta_ar", "heltal", None, 11),
        ("Sista år klar", "sista_ar", "heltal", None, 11), ("Fördelning", "fordelning", "val", "fordelning", 11),
        ("Energiklass", "energiklass", "val", "energiklass", 11), ("Fjärrvärme (%)", "fjv_andel", "tal", None, 11),
        ("Köpt el (kWh/m² BTA)", "egen_el_kwh", "tal", None, 13), ("Köpt fjärrvärme (kWh/m² BTA)", "egen_fjv_kwh", "tal", None, 14),
        ("Solceller (m²)", "sol_m2", "tal", None, 11), ("Pålning", "palning", "val", "janej", 9),
        ("Pålad andel (%)", "paln_andel", "tal", None, 10), ("Spontyta (m²)", "spont_m2", "tal", None, 10),
        ("Trä-produkt", "virkesprodukt", "val", "traprodukt", 16), ("Virke (m³/m² BTA)", "virke_m3_m2", "tal", None, 11),
        ("Eget byggvärde (kg CO2e/m²)", "manuellt_kg_m2", "tal", None, 14),
        ("BTA per år vid egen fördelning", "takt", "takt", None, 26), ("Namn (valfritt)", "namn", "text", None, 26),
    ]),
    "2a Anläggningsytor": ("anlaggning/ytor", [
        ("Typ", "typ", "val", "anlaggningstyp", 18), ("Utförande", "utforande", "val", "utforande", 16),
        ("Yta (m²)", "yta_m2", "tal", None, 12), ("Första år", "forsta_ar", "heltal", None, 10),
        ("Sista år", "sista_ar", "heltal", None, 10), ("Namn (valfritt)", "namn", "text", None, 36),
    ]),
    "2b Masshantering": ("anlaggning/massor", [
        ("Typ", "typ", "val", "massa", 12), ("Volym (m³)", "volym_m3", "tal", None, 12),
        ("Transport (km)", "transport_km", "tal", None, 12), ("Första år", "forsta_ar", "heltal", None, 10),
        ("Sista år", "sista_ar", "heltal", None, 10),
    ]),
    "2c Betong i anläggning": ("anlaggning/betong", [
        ("Utförande", "utforande", "val", "utforande", 16), ("Volym (m³)", "volym_m3", "tal", None, 12),
        ("Första år", "forsta_ar", "heltal", None, 10), ("Sista år", "sista_ar", "heltal", None, 10),
    ]),
    "2d Ledningar": ("anlaggning/ledningar", [
        ("Meter", "meter", "tal", None, 12), ("Första år", "forsta_ar", "heltal", None, 10), ("Sista år", "sista_ar", "heltal", None, 10),
    ]),
    "2e Engångsvärden": ("anlaggning/engangsvarden", [
        ("Namn", "namn", "text", None, 30), ("t CO2e", "t_co2e", "tal", None, 12), ("År", "ar", "heltal", None, 10),
    ]),
    "3 Markanvändning": ("mark/overgangar", [
        ("Från", "fran", "val", "fran_mark", 20), ("Till", "till", "val", "till_mark", 22), ("Hektar", "ha", "tal", None, 10),
        ("År", "ar", "heltal", None, 9), ("Trädslag (ny skog)", "tradslag", "val", "tradslag", 20),
        ("Skötsel (skog)", "skotsel", "val", "skotsel", 20), ("Skogsålder (år)", "skogsalder", "heltal", None, 12),
        ("Förädlingsvinst ny skog (%)", "foradlingsvinst", "val", "foradlingsvinst", 14),
        ("Bevarat SOC (%)", "bevarat_soc", "tal", None, 11), ("Bevarat DOM (%)", "bevarat_dom", "tal", None, 11),
        ("Bevarat biomassa (%)", "bevarat_bio", "tal", None, 12),
    ]),
    "8a Biokol": ("negativa/biokol", [
        ("Gropar", "gropar", "tal", None, 10), ("År", "ar", "heltal", None, 9),
        ("EBC C-sink-certifierat", "certifierat", "val", "janej", 20),
    ]),
    "8b Stadsträd": ("negativa/trad", [
        ("Antal träd", "antal", "tal", None, 12), ("Planteringsår", "planteringsar", "heltal", None, 13),
    ]),
}
LISTBLAD_TEXT = {
    "1 Byggnader": "En rad per andel av byggbeståndet: byggnadstyp, stomme, BTA och egna energival. Lägg till rader för fler typer, "
                   "stommar och energiklasser. Fjärrvärme (%) är andelen av fastighetsvärmen; resten är värmepump. Köpt el och "
                   "köpt fjärrvärme per m² BTA ersätter energiklassens värden (valfritt). Egen fördelning: skriv BTA per år som "
                   "2030: 5000; 2031: 8000.",
    "2a Anläggningsytor": "En rad per yta. Kaj och bro saknar ytschablon och anges som engångsvärden.",
    "3 Markanvändning": "En rad per övergång. Trädslag, skötsel och skogsålder gäller skog (befintlig eller nyplanterad). "
                        "Förädlingsvinst (0 % som standard) gäller bara ny planterad skog. Bevarad andel per rad (SOC, DOM och "
                        "biomassa) går före bladet 3c när alla tre är ifyllda, som i verktyget.",
}
UTV_BLAD = "9 Emissionsfaktorer"
YTOR_BLAD = "3b Ytor"
MARKBLAD = "3c Markens kolförråd"
# Kolumnerna i bladet Ytor: (rubrik, nyckel i ytan, typ, går att ändra, bredd). Beräknade kolumner är bara information.
YTKOL = [("Id", "id", "text", True, 8), ("Yta", "namn", "text", True, 30), ("Bostäder", "bostader", "heltal", True, 10),
         ("Arbetsplatser", "arbetsplatser", "heltal", True, 12), ("Byggstart", "start", "heltal", True, 10),
         ("Klart", "slut", "heltal", True, 9), ("Ytans area (ha)", "ha_yta", "tal", False, 11),
         ("Bostäder per ha", "tathet", "tal", False, 11), ("Km till Malmö C", "dist_km", "tal", False, 11),
         ("Bilar per hushåll, läget", "bph", "tal", False, 13), ("Km per bil, läget", "km", "tal", False, 12),
         ("Egna bilar per hushåll", "egen_bph", "tal", True, 13), ("Egen km per bil", "egen_km", "tal", True, 12),
         ("Markkol och DOM (t C)", "markkol", "tal", False, 12), ("Skog (ha)", "skog_ha", "tal", False, 10),
         ("Skog som tas bort (%)", "skog_bort", "tal", True, 12)]
KOMMUNVARDEN = {"mobilitet/bilar_per_hushall": "bilmetod", "mobilitet/km_per_bil": "kmmetod"}
ORDNING = ["0 Projekt", "1 Byggnader", "2a Anläggningsytor", "2b Masshantering", "2c Betong i anläggning", "2d Ledningar",
           "2e Engångsvärden", "3 Markanvändning", YTOR_BLAD, MARKBLAD, "4 Mobilitet", "5 Mat", "6 Konsumtion och flyg", "7 Offentlig sektor",
           "8a Biokol", "8b Stadsträd", UTV_BLAD, "Egna faktorer"]


# ---------- hjälpare ----------

def _hamta(d: dict, sok: str):
    for nyckel in sok.split("/"):
        if not isinstance(d, dict) or nyckel not in d:
            return None
        d = d[nyckel]
    return d


def _satt(d: dict, sok: str, v):
    delar = sok.split("/")
    for nyckel in delar[:-1]:
        d = d.setdefault(nyckel, {})
    d[delar[-1]] = v


def _ut(v, typ: str, lista: dict | None):
    """Värde i indata -> cell."""
    if v is None or v == "" or (isinstance(v, float) and v != v):
        return None
    if typ == "procent":
        return round(float(v) * 100, 4)
    if typ == "val" and lista is not None:
        return lista.get(v, lista.get(str(v), v))
    if typ == "lista":
        return ", ".join(str(x) for x in v) if v else None
    if typ == "takt":
        return "; ".join(f"{a}: {round(float(x), 1)}" for a, x in sorted(v.items(), key=lambda t: int(t[0]))) if v else None
    return v


def _in(v, typ: str, lista: dict | None, var: str):
    """Cell -> värde i indata. None när cellen är tom."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        if typ == "val" and lista is not None:
            s = str(v).strip()
            omvand = {str(et).casefold(): k for k, et in lista.items()}
            omvand.update({str(k).casefold(): k for k in lista})
            if s.casefold() not in omvand:
                raise ValueError(f"{s!r} finns inte i rullistan")
            return omvand[s.casefold()]
        if typ in ("tal", "procent"):
            x = float(str(v).replace(" ", "").replace(",", ".")) if isinstance(v, str) else float(v)
            return x / 100 if typ == "procent" else x
        if typ == "heltal":
            return int(round(float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)))
        if typ == "lista":
            return [x.strip() for x in str(v).replace(";", ",").split(",") if x.strip()]
        if typ == "takt":
            ut = {}
            for del_ in str(v).replace("\n", ";").split(";"):
                if del_.strip():
                    ar, x = del_.split(":")
                    ut[str(int(ar.strip()))] = float(x.strip().replace(" ", "").replace(",", "."))
            return ut
        return str(v).strip()
    except (ValueError, TypeError) as e:
        raise ValueError(f"{var}: kan inte läsa {v!r} ({e}).") from e


def _rubrikrad(ws, rad: int, rubriker: list[str], bredder: list[int]):
    for i, (r, b) in enumerate(zip(rubriker, bredder), 1):
        c = ws.cell(rad, i, r)
        c.font, c.fill = VIT, MORK
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = b
    ws.row_dimensions[rad].height = 32


def _rullista(ws, intervall: str, lista: str, ref: dict[str, str]):
    dv = DataValidation(type="list", formula1=ref[lista], allow_blank=True, showErrorMessage=True,
                        errorTitle="Välj i listan", error="Välj ett av alternativen i rullistan.")
    dv.add(intervall)
    ws.add_data_validation(dv)


# ---------- skriv ----------

def till_mall(scenarier: dict[str, dict] | None = None, fb: Faktabibliotek | None = None) -> bytes:
    """Mallen ifylld med scenarierna ({"A": indata, …}). Utan scenarier: en tom mall för A, B och C med standardvärden."""
    fb = fb or ladda()
    std = tomt(fb)
    scenarier = scenarier or {sid: None for sid in "ABC"}
    ids = list(scenarier)
    listor = _listor(fb, ids)
    wb = Workbook()

    # dolt blad med rullistorna
    lb = wb.active
    lb.title = MARKOR
    lb["A1"] = FORMAT
    ref = {}
    for i, (namn, alt) in enumerate(listor.items(), 2):
        kol = get_column_letter(i)
        lb.cell(1, i, namn)
        for j, et in enumerate(alt.values(), 2):
            lb.cell(j, i, et)
        ref[namn] = f"'{MARKOR}'!${kol}$2:${kol}${len(alt) + 1}"
    lb.sheet_state = "hidden"

    las = wb.create_sheet("Läs mig", 0)
    namn = {sid: (_hamta(s, "projekt/namn") if s else "") or "" for sid, s in scenarier.items()}
    text = [
        ("Road2Zero – Excel-mall för indata", Font(bold=True, size=14)),
        ("", None),
        ("Arbetsboken har samma flikar som Indata i verktyget. Fyll i, spara och läs in filen i Road2Zero-CityScenario "
         "(Hela projektet → Läs in sparat projekt, eller ett scenarios filruta) eller i Road2Zero-Plan.", None),
        ("Scenarier: " + "; ".join(f"{sid}" + (f" = {n}" if n else "") for sid, n in namn.items()) + ".", None),
        ("", None),
        ("Så fyller du i", FET),
        ("• Gula celler fylls i. Grå kolumner (enhet, standard, förklaring) är bara information.", None),
        ("• Tom cell = modellens standardvärde med källa (kolumnen Standard visar det).", None),
        ("• Val görs med rullistor (byggnadstyp, stomme, energiklass, kommun, fjärrvärmebana …). Tal skrivs in.", None),
        ("• Blad med en rad per post (1 Byggnader, 2a–2e Anläggning, 3 Markanvändning, 8a–8b): välj scenario i första kolumnen "
         "och lägg till så många rader som behövs, till exempel en rad per byggnadstyp, stomme och energiklass.", None),
        ("• Blad med enskilda värden (0 Projekt, 3c Markens kolförråd, 4 Mobilitet, 5 Mat, 6, 7, Egna faktorer): en kolumn per "
         "scenario. 0 Projekt har också klimatbudgeten för den exploaterade ytan och ytornas inställningar.", None),
        ("• Alla indata i verktyget kan anges här, utom det som kommer från CRB-filen och Malmö kolkarta: ytornas geometri, "
         "markkolet per 10 m-ruta och kolkartans val för biomassan och skogen.", None),
        ("• 9 Emissionsfaktorer: årlig förändring i procent per period för varje faktor och scenario "
         "(elbilar och laddhybrider i procentenheter). Ta bort en rad för att använda standardkurvan.", None),
        ("• Procent skrivs som procent (35 = 35 %).", None),
        ("", None),
        ("", None),
        ("Karta från CRB-fil eller ritning, indata från Excel", FET),
        ("Mallen innehåller inte kartans ytor eller markkolet per 10 m-ruta; de kommer från CRB-filen eller ritningen. "
         "Arbeta så här:", None),
        ("1. Läs in CRB-filen i scenariots filruta (A, B eller C). Den ger kartan, ytorna, markkolet och förslag på byggnader "
         "och anläggning.", None),
        ("   En ritning (DWG eller DXF) läses in i samma steg och i samma ruta i stället för en CRB-fil. Välj ritningens "
         "koordinatsystem, vilka lager som är planerade byggnader (med antal våningar; BTA = ytan × våningar) och vilka som är "
         "anläggningsytor, sedan typ, stomme och byggår, och tryck Importera. Ritningens filnamn räknas då som CRB-filens namn.", None),
        ("2. Fyll i mallen. Skriv gärna CRB-filens namn på raden CRB-fil som hör till scenariot (0 Projekt). Med knappen "
         "Mall med A–C får du mallen förifylld med det som CRB-filen gav.", None),
        ("3. Läs in mallen, i scenariots filruta eller under Läs in sparat projekt. När scenariot redan har en CRB-fil läggs "
         "mallen ovanpå: ifyllda celler går före CRB-filens värden, tomma celler behåller dem, och kartan och markkolet ligger kvar.", None),
        ("   Har ett listblad (till exempel 1 Byggnader) rader för scenariot ersätter de hela den listan från CRB-filen; "
         "utan rader behålls CRB-filens lista.", None),
        ("4. Läser du in CRB-filen igen efteråt ersätter den allt i scenariot. Läs då in mallen en gång till.", None),
        ("Appen varnar om mallen pekar ut en annan CRB-fil än den scenariot har, eller om scenariot saknar CRB-fil.", None),
        ("Utan CRB-fil ersätter mallen hela scenariot. Spara allt sparar alltid allt, även kartan.", GRA),
    ]
    for i, (t, f) in enumerate(text, 1):
        c = las.cell(i, 1, t)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if f:
            c.font = f
    las.column_dimensions["A"].width = 130

    def skriv_vardeblad(titel: str, rader: list[tuple]):
        ws = wb.create_sheet(titel)
        rubriker = ["Nyckel", "Uppgift", "Enhet", "Standard", *[f"Scenario {sid}" for sid in ids], "Förklaring"]
        _rubrikrad(ws, 1, rubriker, [4, 44, 18, 20, *[22] * len(ids), 60])
        ws.column_dimensions["A"].hidden = True
        ws.freeze_panes = "E2"
        r = 2
        for rad in rader:
            if rad[0] is None:
                for c in range(1, len(rubriker) + 1):
                    ws.cell(r, c).fill = AVSNITT
                ws.cell(r, 2, rad[1]).font = FET
                r += 1
                continue
            sok, et, enhet, typ, lista, forkl = rad
            alt = listor.get(lista) if lista else None
            ws.cell(r, 1, sok)
            ws.cell(r, 2, et).border = LINJE
            for c, v in ((3, enhet), (4, _ut(_standard(std, sok, fb), typ, alt)), (5 + len(ids), forkl)):
                cell = ws.cell(r, c, v)
                cell.fill, cell.font, cell.border = STD, GRA, LINJE
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            for j, sid in enumerate(ids):
                s = scenarier[sid]
                v = _hamta(s, sok) if s else None
                if sok == "projekt/crb_fil" and s and not v:
                    v = (s.get("crb_import") or {}).get("fil")
                if sok == "mobilitet/bilmetod" and s and not v and "kommunvarden" in (s.get("mobilitet") or {}):
                    v = "kommun" if s["mobilitet"]["kommunvarden"] else "egen"
                if sok == "mobilitet/kmmetod" and s and not v and "kommunvarden" in (s.get("mobilitet") or {}):
                    v = "kommun" if s["mobilitet"]["kommunvarden"] else "egen"
                if sok == "mark/karta/omraden/bygger" and s and v is None and (_hamta(s, "mark/karta/omraden/ytor") or []):
                    v = True
                if sok.startswith("budget/yta/andelar/") and s and v is None:      # äldre sparade egna andelar
                    gammal = {"Mobilitet och transport": "andel_trafik", "Förändrad markanvändning": "andel_mark"}.get(sok.split("/")[3])
                    v = _hamta(s, f"budget/yta/{gammal}") if gammal else None
                if sok in KOMMUNVARDEN and s and (s["mobilitet"].get(KOMMUNVARDEN[sok]) == "kommun" or
                                                   (KOMMUNVARDEN[sok] not in s["mobilitet"] and s["mobilitet"].get("kommunvarden"))):
                    v = None                            # kommunens värde: lämnas tomt, så att det följer kommunen
                cell = ws.cell(r, 5 + j, _ut(v, typ, alt))
                cell.fill, cell.border = FYLL, LINJE
            if lista:
                _rullista(ws, f"E{r}:{get_column_letter(4 + len(ids))}{r}", lista, ref)
            r += 1

    def skriv_listblad(titel: str):
        sok, kol = LISTBLAD[titel]
        ws = wb.create_sheet(titel)
        start = 1
        if titel in LISTBLAD_TEXT:
            ws.cell(1, 1, LISTBLAD_TEXT[titel]).font = GRA
            ws.cell(1, 1).alignment = Alignment(wrap_text=True, vertical="top")
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=min(len(kol) + 1, 12))
            ws.row_dimensions[1].height = 48
            start = 2
        _rubrikrad(ws, start, ["Scenario", *[k[0] for k in kol]], [10, *[k[4] for k in kol]])
        ws.freeze_panes = ws.cell(start + 1, 2)
        r = start + 1
        for sid in ids:
            s = scenarier[sid]
            for post in (_hamta(s, sok) or []) if s else []:
                ws.cell(r, 1, sid)
                for j, (_, nyckel, typ, lista, _b) in enumerate(kol, 2):
                    ws.cell(r, j, _ut(post.get(nyckel), typ, listor.get(lista) if lista else None))
                r += 1
        sista = max(r, start + 1) + RADER
        for c in range(1, len(kol) + 2):
            for rr in range(start + 1, sista):
                ws.cell(rr, c).fill = FYLL
        _rullista(ws, f"A{start + 1}:A{sista}", "scenario", ref)
        for j, (_, _n, _t, lista, _b) in enumerate(kol, 2):
            if lista:
                bokstav = get_column_letter(j)
                _rullista(ws, f"{bokstav}{start + 1}:{bokstav}{sista}", lista, ref)

    def skriv_utveckling():
        ws = wb.create_sheet(UTV_BLAD)
        ws.cell(1, 1, "Årlig förändring i procent per period (negativt = minskning). Elbilar och laddhybrider i procentenheter "
                      "per år. Startvärdet gäller 2026. Ta bort en rad för att använda standardkurvan.").font = GRA
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=2 + len(PERIODNAMN))
        _rubrikrad(ws, 2, ["Scenario", "Faktor", *PERIODNAMN], [10, 52, *[11] * len(PERIODNAMN)])
        ws.freeze_panes = "C3"
        r = 3
        faktorer = listor["faktor"]
        for sid in ids:
            s = scenarier[sid] or std
            takt = (_hamta(s, "utveckling/takt") or {})
            for f, et in faktorer.items():
                rad = takt.get(f, std["utveckling"]["takt"].get(f))
                if rad is None:
                    continue
                ws.cell(r, 1, sid)
                ws.cell(r, 2, et)
                for j, x in enumerate(rad[:len(PERIODNAMN)], 3):
                    ws.cell(r, j, float(x)).fill = FYLL
                r += 1
        _rullista(ws, f"A3:A{r + RADER}", "scenario", ref)
        _rullista(ws, f"B3:B{r + RADER}", "faktor", ref)

    def skriv_ytor():
        ws = wb.create_sheet(YTOR_BLAD)
        ws.cell(1, 1, "En rad per yta (till exempel översiktsplanens utbyggnadsområden). Kryssa med x i kolumnerna Scenario A–C "
                      "vilka ytor som ingår. Ytorna bygger då scenariot: bostäder och arbetsplatser ger byggnaderna (BTA per hushåll "
                      "och per arbetsplats), varje yta byggs under sina egna år, och hushållens bilar räknas per yta. Bilar per "
                      "hushåll och km per bil efter läget är beräknade (täthet och avstånd till Malmö C, som Malmö kolkarta); skriv "
                      "egna värden i de gula kolumnerna för att ersätta dem. Skog som tas bort (%) gäller ytans förlorade "
                      "skogstillväxt; tom cell = scenariots andel (100 % som standard), till exempel 0 för en yta där skogen "
                      "sparas. Kartan och kolet i marken kommer från CRB-filen.").font = GRA
        ws.cell(1, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=12)
        ws.row_dimensions[1].height = 60
        _rubrikrad(ws, 2, [k[0] for k in YTKOL] + [f"Scenario {sid}" for sid in ids], [k[4] for k in YTKOL] + [11] * len(ids))
        ws.freeze_panes = "C3"
        alla = []
        for s in scenarier.values():
            o = (((s or {}).get("mark") or {}).get("karta") or {}).get("omraden") or {}
            if o.get("ytor"):
                alla = o["ytor"]
                break
        valda = {sid: set(((((s or {}).get("mark") or {}).get("karta") or {}).get("omraden") or {}).get("valda") or [])
                 for sid, s in scenarier.items()}
        r = 3
        for y in alla:
            v = dict(y, markkol=float(y.get("soc_t") or 0) + float(y.get("dom_t") or 0),
                     skog_ha=sum(float(x) for x in (y.get("skog") or {}).values()))
            for j, (_, nyckel, typ, andra, _b) in enumerate(YTKOL, 1):
                x = v.get(nyckel)
                c = ws.cell(r, j, round(float(x), 4) if typ == "tal" and x not in (None, "") else x)
                c.border = LINJE
                if andra:
                    c.fill = FYLL
                else:
                    c.fill, c.font = STD, GRA
            for j, sid in enumerate(ids, len(YTKOL) + 1):
                c = ws.cell(r, j, "x" if y["id"] in valda[sid] else None)
                c.fill, c.border = FYLL, LINJE
            r += 1
        for rr in range(r, r + RADER):
            for j in range(1, len(YTKOL) + len(ids) + 1):
                if j > len(YTKOL) or YTKOL[j - 1][3]:
                    ws.cell(rr, j).fill = FYLL

    vb = _vardeblad(fb)
    for titel in ORDNING:
        if titel in vb:
            skriv_vardeblad(titel, vb[titel])
        elif titel in LISTBLAD:
            skriv_listblad(titel)
        elif titel == YTOR_BLAD:
            skriv_ytor()
        else:
            skriv_utveckling()
    wb.move_sheet(MARKOR, offset=len(wb.sheetnames))
    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _standard(std: dict, sok: str, fb: Faktabibliotek):
    """Standardvärdet som visas i kolumnen Standard."""
    if sok.startswith("parametrar/"):
        return fb.param(sok.split("/", 1)[1])
    if sok == "fjarrvarme/bana":
        return None                                     # nätets förval beror på kommunen
    if sok.startswith("fjarrvarme/egen_kurva/"):
        return fjv_kurva(fb, std)[sok.rsplit("/", 1)[1]]
    if sok in ("mobilitet/bilar_per_hushall", "mobilitet/km_per_bil"):
        return None                                     # kommunens värde
    if sok == "mobilitet/bilmetod" or sok == "mobilitet/kmmetod":
        return "kommun"
    if sok == "mobilitet/ptal":
        return None
    if sok.startswith(("mark/pooler/", "mark/bevarande/")):
        _, tab, namn, pool = sok.split("/")
        if tab == "pooler":
            return float(fb.markpooler.set_index("marktyp").loc[namn, f"{pool}_tc_ha"])
        return float(fb.bevarande.set_index("till_markanvandning").loc[namn, pool])
    if sok.startswith("budget/yta/"):
        nyckel = sok.split("/")[2]
        if nyckel == "metan":
            return fb.param("budget.weber_metan")
        if nyckel == "andelar":
            return None
        return BUDGET_YTA.get(nyckel)
    if sok == "mark/karta/omraden/bygger":
        return True
    if sok.startswith("mark/karta/omraden/"):
        return None
    return _hamta(std, sok)


# ---------- läs ----------

def ar_mall(data: bytes) -> bool:
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True)
    except Exception:  # noqa: BLE001
        return False
    return MARKOR in wb.sheetnames


def lasa_mall(data: bytes, fb: Faktabibliotek | None = None) -> dict[str, dict]:
    """Läser mallen till indata per scenario, utan standardvärden (de fylls på av fran_json)."""
    fb = fb or ladda()
    wb = load_workbook(io.BytesIO(data), data_only=True)
    ut: dict[str, dict] = {}

    def scen(sid) -> dict:
        return ut.setdefault(str(sid).strip(), {})

    # scenarierna: kolumnerna i 0 Projekt, och de som förekommer i listbladen
    vb = _vardeblad(fb)
    listor = _listor(fb, [])
    for titel, rader in vb.items():
        if titel not in wb.sheetnames:
            continue
        ws = wb[titel]
        rubriker = [c.value for c in ws[1]]
        kolumner = {i: str(h)[len("Scenario "):].strip() for i, h in enumerate(rubriker)
                    if isinstance(h, str) and h.startswith("Scenario ")}
        spec = {r[0]: r for r in rader if r[0]}
        for rad in ws.iter_rows(min_row=2, values_only=True):
            sok = rad[0] if rad else None
            if sok not in spec:
                continue
            _, et, _e, typ, lista, _f = spec[sok]
            for i, sid in kolumner.items():
                v = _in(rad[i] if i < len(rad) else None, typ, listor.get(lista) if lista else None, f"{titel}, {et}, scenario {sid}")
                s = scen(sid)
                if v is not None:
                    _satt(s, sok, v)

    for titel, (sok, kol) in LISTBLAD.items():
        if titel not in wb.sheetnames:
            continue
        rader = list(wb[titel].iter_rows(values_only=True))
        start = next((i for i, r in enumerate(rader[:3]) if r and r[0] == "Scenario"), None)
        if start is None:
            continue
        rubriker = [str(c).strip() if c is not None else "" for c in rader[start]]
        spec = {k[0]: k for k in kol}
        per: dict[str, list] = {}
        for nr, r in enumerate(rader[start + 1:], start + 2):
            if not r or r[0] in (None, ""):
                continue
            post = {}
            for h, v in zip(rubriker[1:], r[1:]):
                if h in spec:
                    _, nyckel, typ, lista, _b = spec[h]
                    x = _in(v, typ, listor.get(lista) if lista else None, f"{titel}, rad {nr}, {h}")
                    if x is not None:
                        post[nyckel] = x
            if post:
                per.setdefault(str(r[0]).strip(), []).append(post)
                scen(r[0])
        for sid, poster in per.items():
            _satt(ut[sid], sok, [_komplettera(sok, p, ut[sid], fb) for p in poster])

    if YTOR_BLAD in wb.sheetnames:
        rader = list(wb[YTOR_BLAD].iter_rows(values_only=True))
        start = next((i for i, r in enumerate(rader[:4]) if r and r[0] == "Id"), None)
        if start is not None:
            rubriker = [str(c).strip() if c is not None else "" for c in rader[start]]
            spec = {k[0]: k for k in YTKOL}
            scen_kol = {i: h[len("Scenario "):].strip() for i, h in enumerate(rubriker) if h.startswith("Scenario ")}
            ytor, val = [], {}
            for nr, r in enumerate(rader[start + 1:], start + 2):
                if not r or r[0] in (None, ""):
                    continue
                y = {"id": str(r[0]).strip()}
                for i, h in enumerate(rubriker):
                    if h in spec and spec[h][3] and h != "Id" and i < len(r):
                        x = _in(r[i], spec[h][2], None, f"{YTOR_BLAD}, rad {nr}, {h}")
                        if x is not None:
                            y[spec[h][1]] = x
                ytor.append(y)
                for i, sid in scen_kol.items():
                    if i < len(r) and str(r[i] or "").strip().casefold() in ("x", "ja", "1", "true", "sant"):
                        val.setdefault(sid, []).append(y["id"])
            if ytor:
                for sid in set(scen_kol.values()):
                    o = _hamta(scen(sid), "mark/karta/omraden") or {}
                    _satt(scen(sid), "mark/karta/omraden", {**o, "ytor": ytor, "valda": val.get(sid, []), "fil": "Excel-mallen"})

    if UTV_BLAD in wb.sheetnames:
        faktorer = listor["faktor"]
        omvand = {et.casefold(): f for f, et in faktorer.items()} | {f.casefold(): f for f in faktorer}
        for nr, r in enumerate(wb[UTV_BLAD].iter_rows(min_row=3, values_only=True), 3):
            if not r or r[0] in (None, "") or r[1] in (None, ""):
                continue
            f = omvand.get(str(r[1]).strip().casefold())
            if f is None:
                raise ValueError(f"{UTV_BLAD}, rad {nr}: okänd faktor {r[1]!r}.")
            vals = [_in(x, "tal", None, f"{UTV_BLAD}, rad {nr}") for x in r[2:2 + len(PERIODNAMN)]]
            _satt(scen(r[0]), f"utveckling/takt/{f}", [0.0 if x is None else x for x in vals] + [0.0] * (len(PERIODNAMN) - len(vals)))

    mp = fb.markpooler.set_index("marktyp")
    bv = fb.bevarande.set_index("till_markanvandning")
    for s in ut.values():
        s.setdefault("projekt", {})
        s.setdefault("byggnader", [])
        mob = s.get("mobilitet", {})
        if mob.get("bilmetod") == "ptal" and mob.get("ptal") is not None:
            mob["bilar_per_hushall"] = float(mob["ptal"])            # P-tal: lika många bilar som bilplatser
        if {"bilar_per_hushall", "km_per_bil", "bilmetod", "kmmetod"} & set(mob):
            # utan angiven metod: ett ifyllt värde är ett eget värde, annars kommunens
            mob.setdefault("bilmetod", "egen" if "bilar_per_hushall" in mob else "kommun")
            mob.setdefault("kmmetod", "egen" if "km_per_bil" in mob else "kommun")
            mob["kommunvarden"] = mob["bilmetod"] == "kommun" and mob["kmmetod"] == "kommun"
        mark = s.get("mark") or {}
        for nyckel, tab, kol in (("pooler", mp, "{}_tc_ha"), ("bevarande", bv, "{}")):
            for namn, v in (mark.get(nyckel) or {}).items():     # en ifylld pool: övriga får faktabibliotekets värde
                if namn in tab.index:
                    for pool in ("soc", "dom", "bio"):
                        v.setdefault(pool, float(tab.loc[namn, kol.format(pool)]))
    return {sid: s for sid, s in ut.items() if s["projekt"] or s["byggnader"] or set(s) - {"projekt", "byggnader", "utveckling"}}


def _komplettera(sok: str, post: dict, s: dict, fb: Faktabibliotek) -> dict:
    """Fyller i det som saknas i en rad med samma standardvärden som tabellerna i verktyget."""
    p0 = int(_hamta(s, "projekt/startar") or tomt(fb)["projekt"]["startar"])
    if sok == "byggnader":
        typ = post.pop("typ", "flerbostadshus")
        st_ = post.pop("stomme", "generisk")
        bta = post.pop("bta", 0.0)
        ar = post.pop("forsta_ar", p0 + 2)
        post.setdefault("sista_ar", ar)
        post["sista_ar"] = max(int(post["sista_ar"]), int(ar))
        if post.get("takt") and "fordelning" not in post:
            post["fordelning"] = "egen"
        return ny_andel(typ, st_, bta, ar, **post)
    nycklar = {k[1] for sk, kol in LISTBLAD.values() if sk == sok for k in kol}
    if "forsta_ar" in nycklar:
        post.setdefault("forsta_ar", p0 + 1)
        post["sista_ar"] = max(int(post.get("sista_ar", post["forsta_ar"])), int(post["forsta_ar"]))
    if sok == "anlaggning/ytor":
        post.setdefault("typ", "lokalgata"); post.setdefault("utforande", "standard"); post.setdefault("namn", "")
    elif sok == "anlaggning/massor":
        post.setdefault("typ", "Schakt"); post.setdefault("transport_km", 0.0)
    elif sok == "anlaggning/betong":
        post.setdefault("utforande", "standard")
    elif sok == "anlaggning/engangsvarden":
        post.setdefault("namn", "Engångsvärde"); post.setdefault("ar", p0 + 1)
    elif sok == "mark/overgangar":
        post.setdefault("ar", p0 + 1); post.setdefault("tradslag", "Blandskog (gran/bok)")
        post.setdefault("skotsel", "Fri utveckling"); post.setdefault("skogsalder", 40)
    elif sok == "negativa/biokol":
        post.setdefault("ar", p0 + 2); post.setdefault("certifierat", True)
    elif sok == "negativa/trad":
        post.setdefault("planteringsar", p0 + 2)
    return post


def fran_mall(data: bytes, fb: Faktabibliotek | None = None) -> dict[str, dict]:
    """Indata per scenario ur mallen, med standardvärden och migrering som för JSON."""
    fb = fb or ladda()
    ra = lasa_mall(data, fb)
    if not ra:
        raise ValueError("Mallen innehåller inga ifyllda scenarier.")
    ut = {}
    for sid, s in ra.items():
        try:
            ut[sid] = fran_json(json.dumps(s, ensure_ascii=False), fb)
        except ValueError as e:
            raise ValueError(f"Scenario {sid}: {e}") from e
        bilmetoder(ut[sid], s.get("mobilitet") or {}, fb)
    return ut


def bilmetoder(scen: dict, ifyllt: dict, fb: Faktabibliotek) -> None:
    """Bilar per hushåll och körsträcka efter metoderna i mallen: kommunens värde (även när cellen för värdet är tom), P-tal
    eller eget värde. Täthet och läge och värden per DeSO kräver kartunderlaget och räknas av appen efter inläsningen
    (gemensamt.kolkarta.uppdatera_bilmodell)."""
    mob = scen["mobilitet"]
    k = fb.kommuner[fb.kommuner["kommun"] == scen["projekt"]["kommun"]]
    if mob.get("bilmetod") == "ptal" and mob.get("ptal") is not None:
        mob["bilar_per_hushall"] = float(mob["ptal"])
    if k.empty:
        return
    if mob.get("bilmetod") == "kommun" or ("bilar_per_hushall" not in ifyllt and mob.get("bilmetod") in (None, "egen")):
        mob["bilar_per_hushall"] = float(k.iloc[0]["bilar_per_hushall"])
    if mob.get("kmmetod") == "kommun" or ("km_per_bil" not in ifyllt and mob.get("kmmetod") in (None, "egen")):
        mob["km_per_bil"] = float(k.iloc[0]["km_per_bil"])


def _sla_ihop(bas: dict, ny: dict):
    """Lägger ifyllda värden ovanpå bas: ordböcker slås ihop, allt annat (även listor) ersätts."""
    for k, v in ny.items():
        if isinstance(v, dict) and isinstance(bas.get(k), dict):
            _sla_ihop(bas[k], v)
        else:
            bas[k] = copy.deepcopy(v)


def ovanpa(bas: dict, ra: dict, fb: Faktabibliotek | None = None) -> tuple[dict, list[str]]:
    """Mallens ifyllda värden för ett scenario (ra ur lasa_mall) ovanpå ett befintligt scenario, till exempel en inläst CRB-fil.
    Ifyllda celler går före, tomma behåller basens värden; listblad med rader ersätter basens lista. Returnerar scenariot
    och varningar om CRB-filen."""
    fb = fb or ladda()
    varningar = []
    crb_fil = (ra.get("projekt") or {}).get("crb_fil")
    har = (bas.get("crb_import") or {})
    if crb_fil and not har:
        varningar.append(f"Mallen anger CRB-filen {crb_fil}, men scenariot har ingen CRB-fil. Läs in CRB-filen först och "
                         "mallen sedan, så får scenariot kartan och markkolet.")
    elif crb_fil and har.get("fil") and har["fil"].casefold() != str(crb_fil).casefold():
        varningar.append(f"Mallen anger CRB-filen {crb_fil}, men scenariot har {har['fil']}. Kontrollera att rätt fil är inläst.")
    s = copy.deepcopy(bas)
    ra = copy.deepcopy(ra)
    ytor_excel = (((ra.get("mark") or {}).get("karta") or {}).pop("omraden", None))
    _sla_ihop(s, {k: v for k, v in ra.items() if not (k == "byggnader" and not v)})
    if ytor_excel:
        from .omraden import uppdatera_ytor
        if ytor_excel.get("ytor"):
            uppdatera_ytor(s, ytor_excel["ytor"], ytor_excel.get("valda") or [])
        o = ((s.get("mark") or {}).get("karta") or {}).get("omraden")
        if o is not None:                               # ytornas inställningar (0 Projekt)
            for f in ("bygger", "start", "slut"):
                if f in ytor_excel:
                    o[f] = ytor_excel[f]
    ut = fran_json(json.dumps(s, ensure_ascii=False), fb)
    if {"bilmetod", "kmmetod", "ptal"} & set(ra.get("mobilitet") or {}):
        bilmetoder(ut, ra["mobilitet"], fb)
    return ut, varningar
