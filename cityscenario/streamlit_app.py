"""Road2Zero-CityScenario – tre scenarier (samma eller olika stadsdelar) med alla indata, beräknade med Road2Zero och jämförda
med varandra, rättvist och med karta.

Starta lokalt från repots rot:   python -m streamlit run cityscenario/streamlit_app.py
Streamlit Community Cloud:       repo Mulmen65/road2zero, huvudfil cityscenario/streamlit_app.py
"""
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
if str(ROT) not in sys.path:
    sys.path.insert(0, str(ROT))

import streamlit as st  # noqa: E402

from gemensamt import varumarke  # noqa: E402

varumarke.sidinstallning("cityscenario")

from cityscenario import filer, scenarier, ui_jamforelse, ui_osakerhet  # noqa: E402
from gemensamt import forklaring, geodata, karta, ui_indata, ui_klimatbudget, ui_omraden, ui_resultat  # noqa: E402
from gemensamt.common import _berakna, fmt, i_enhet, kor_senare, netto_i_enhet, ny_version, per_m2_bta, senare, ss  # noqa: E402
from road2zero.scenario import till_json  # noqa: E402

MODELL = "cityscenario"
SIDOR = {
    "oversikt": "Översikt",
    "indata": "Indata",
    "jamforelse": "Jämförelse",
    "rattvis": "Rättvis jämförelse",
    "resultat": "Resultat per scenario",
    "budget": "Klimatbudget",
    "osakerhet": "Osäkerhet",
    "karta": "Karta & områden",
    "rakna": "Så räknas resultatet",
    "antaganden": "Antaganden & scenario",
    "trafik": "Trafik & geodata",
    "metod": "Metod & källor",
}


def _ga(sida: str):
    varumarke.ga_till(sida, ny_version)


def _valjare():
    scenarier.valjare()


def _lager(utom: str | None = None) -> list[dict]:
    return [{"namn": f"Scenario {n} · {ss.scenarier[n]['projekt']['namn']}", "farg": scenarier.FARG[n],
             "koder": ss.scenarier[n].get("geografi", {}).get("deso", [])} for n in scenarier.NAMN if n != utom]


# ---------- sidor som läser indata (före beräkningen) ----------
def indata():
    varumarke.sidrubrik(forklaring.stig(), "Indata", "Ett scenario i taget.", "Alla indata i Road2Zero.",
                        "Välj vilket scenario du ändrar. Jämförelsesidorna visar alla tre. Emissionsfaktorernas utveckling över tid "
                        "anges under Antaganden & scenario.")
    _valjare()
    rubrik = st.empty()                       # fylls när indata är lästa, så att ett nytt namn syns direkt
    ui_indata.visa()
    senare(lambda res: rubrik.markdown(scenarier.markering(ss.aktiv, " · här ändrar du det valda scenariot"), unsafe_allow_html=True))


def resultatsida():
    varumarke.sidrubrik(forklaring.stig(), "Resultat per scenario", "Ett scenario i detalj.", "Samma resultat som i Road2Zero-Plan.",
                        "Välj redovisningsnivå och klimatkategorier. Urvalet styr alla diagram och tabeller på sidan.")
    _valjare()
    senare(lambda res: (st.markdown(scenarier.markering(ss.aktiv), unsafe_allow_html=True), ui_resultat.visa(res)))


def kartsida():
    def ytor():
        ordning = [ss.aktiv] + [n for n in scenarier.NAMN if n != ss.aktiv]
        return [forklaring.exploaterad_yta(ss.scenarier[n], f"Scenario {n}", scenarier.FARG[n]) for n in ordning]
    forklaring.karta_sida(_lager(utom=ss.aktiv), f"Scenario {ss.aktiv}", scenarier.FARG[ss.aktiv], fore=_valjare, ytor=ytor,
                          efter=lambda: ui_omraden.visa(ss.scenarier, ss.aktiv, scenarier.FARG, las_scenario=lambda t: scenarier.oppna(t, ss.aktiv),
                                          pa_fil=lambda namn, data: filer.minns("ytor", namn, data)),
                          val=lambda: ui_omraden.kartlager(ss.scenarier, ss.aktiv),
                          pa_yta=lambda yid: ui_omraden.vaxla(ss.scenarier[ss.aktiv], yid))


FORE = {
    "indata": indata,
    "resultat": resultatsida,
    "budget": lambda: ui_klimatbudget.visa(fore=_valjare),
    "karta": kartsida,
    "rakna": lambda: forklaring.sa_raknas(fore=_valjare),
    "antaganden": lambda: forklaring.antaganden(fore=_valjare),
    "trafik": lambda: forklaring.trafik_geodata([(f"{n} · {ss.scenarier[n]['projekt']['namn']}", ss.scenarier[n]) for n in scenarier.NAMN],
                                                fore=_valjare),
    "metod": lambda: forklaring.metod_kallor("Road2Zero-CityScenario"),
}

ARBETSGANG = [
    ("1 · Välj underlag", "Läs in ett av de tre exemplen eller egna filer i sidopanelen: "
     "en CRB-fil eller ritning per scenario, en ytfil under Karta & områden, eller en sparad JSON- eller Excelfil.",
     "karta", "Till Karta & områden"),
    ("2 · Kontrollera kartan och underlaget", "Under Karta & områden: välj ytor per scenario och se om underlaget räcker för "
     "förändrad markanvändning (Ja, Delvis eller Nej per yta). Vid Nej anger du markövergångar under Indata.",
     "karta", "Kontrollera ytorna"),
    ("3 · Justera indata", "Ändra under Indata eller i Excel-mallen och läs in den igen: byggnader, energi, mark, bilar och "
     "konsumtion. Mallen läggs ovanpå CRB-filen: ifyllda celler går före, kartan och markkolet ligger kvar.",
     "indata", "Öppna Indata"),
    ("4 · Resultat per scenario", "Utsläppen år för år per kategori och nivå, per person och år, per yta och delpost.",
     "resultat", "Visa resultaten"),
    ("5 · Jämför", "Scenarierna sida vid sida och varför de skiljer sig. Rättvis jämförelse visar samma sak på lika villkor, "
     "så att olika storlek, blandning och byggtakt inte avgör.", "jamforelse", "Visa jämförelsen"),
    ("6 · Mot budgeten", "Hur stor del av de nya invånarnas del av koldioxidbudgeten området använder, för hela området och "
     "för den exploaterade ytan.", "budget", "Öppna Klimatbudget"),
    ("7 · Osäkerhet", "Hur säkert resultatet är för ett scenario: spridningen över emissionsfaktorer och banor och vilka "
     "faktorer och indata som väger mest.", "osakerhet", "Öppna Osäkerhet"),
    ("8 · Spara och hämta filer", "Spara JSON under Hela projektet ger en fil med alla tre scenarierna, dina val och de "
     "inlästa filerna. De inlästa CRB- och Excelfilerna går också att hämta en och en eller som zip.", None, None),
]

FLIKAR_RAKNA = [
    ("Indata", "Allt som styr beräkningen för ett scenario i taget, i en flik per modul: projekt, byggnader, anläggning, mark, mobilitet, mat, "
     "övrig konsumtion och flyg, offentlig sektor, negativa utsläpp och budget. Allt är förifyllt med källa och går att ändra.",
     "indata", "Öppna"),
    ("Jämförelse", "De tre scenarierna sida vid sida: nettoutsläpp per nivå och klimatkategori i vald enhet (hela området, per "
     "invånare eller per m² BTA), staplar för ett valt år och en uppdelning i byggd yta och utsläpp per m².",
     "jamforelse", "Öppna"),
    ("Rättvis jämförelse", "Samma jämförelse på lika villkor: boende per invånare, verksamheter per arbetsplats, emissionsfaktorer "
     "på 2026 års nivå och livscykel per år. Svarar på om skillnaden beror på planen eller på förutsättningarna.",
     "rattvis", "Öppna"),
    ("Resultat per scenario", "Ett scenario i detalj: utsläppen år för år, per klimatkategori och delpost, per person, mot "
     "klimatbudgeten, tabeller att exportera och kontroller av indata.", "resultat", "Öppna"),
    ("Klimatbudget", "Hur mycket av de nya invånarnas klimatbudget området använder, kategori för kategori. Staplarna Kvar av "
     "budgeten går under noll när budgeten är slut. Välj källa, temperaturmål och kategorier.", "budget", "Öppna"),
    ("Osäkerhet", "Ett scenario med osäkra emissionsfaktorer och banor: 1 500 körningar som punkter med median och kvartiler, "
     "per invånare och år och per invånare, och vilka faktorer och indata som betyder mest.", "osakerhet", "Öppna"),
]

FLIKAR_FORKLARA = [
    ("Karta & områden", "Scenariernas exploaterade ytor på OpenStreetMap, DeSO-gränserna och kolet i marken per 10 m-ruta, med "
     "hur mycket kol som går förlorat när marken bebyggs. Läs in planerade ytor och välj vilka som hör till varje scenario.",
     "karta", "Öppna"),
    ("Så räknas resultatet", "Vägen från indata till resultat steg för steg, med det valda scenariots egna siffror och formlerna "
     "för varje modul.", "rakna", "Öppna"),
    ("Antaganden & scenario", "Hur emissionsfaktorerna för el, fjärrvärme, byggande, bilar och konsumtion förändras år för år, "
     "och alla faktorer och parametrar med källa och status.", "antaganden", "Öppna"),
    ("Trafik & geodata", "Bilinnehav och körsträcka per DeSO ur Vägvis, jämfört med det beräkningen använder. Värdena kan föras "
     "över till Mobilitet.", "trafik", "Öppna"),
    ("Metod & källor", "Hur modellen är uppbyggd, vad som ingår och inte, och hela källförteckningen.", "metod", "Öppna"),
]

BRA_ATT_VETA = [
    ("Tre redovisningsnivåer", "Nivå 1 är det planen bygger: byggnader, energi, anläggning och markanvändning. Nivå 2 lägger "
     "till de boendes bilar, flyg, mat och övrig konsumtion. Nivå 3 lägger till offentliga investeringar. Negativa utsläpp, "
     "som stadsträd och biokol, dras av på alla nivåer."),
    ("Fyra enheter", "Hela området (t CO₂e), per invånare, per invånare och år, eller per m² BTA (kg CO₂e). Alla klimatkategorier "
     "ingår i alla enheter; byggnad och energi visas dessutom för sig per m² BTA. Resultaten är summan över hela perioden, "
     "standard 2026–2076. Per invånare och år är summan delad med personåren."),
    ("Sidopanelen", "Överst: Spara allt och Läs in sparat projekt för alla tre scenarierna på en gång. Därunder en rad per "
     "scenario med namn, spara som JSON eller Excel, töm och en filruta, och en tom Excel-mall för indata att fylla i. "
     "Korten högst upp på varje flik visar resultatet i korthet."),
]


def _kortrad(rader: list[tuple], prefix: str):
    """En rad lika höga kort (CSS-rutnät) och under varje kort en knapp som byter flik."""
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat({len(rader)},minmax(0,1fr));gap:1rem">'
                + "".join(varumarke.kort(r, t) for r, t, _, _ in rader) + "</div>", unsafe_allow_html=True)
    for col, (rubrik, _, sida, knapp) in zip(st.columns(len(rader)), rader):
        if sida:                                  # ett kort utan flik (till exempel sidopanelen) får ingen knapp
            col.button(knapp, key=f"{prefix}_{rubrik}", on_click=_ga, args=(sida,), width="stretch")


# ---------- sidor som bara visar resultat (efter beräkningen) ----------
def oversikt(res: dict):
    varumarke.sidrubrik(["Road2Zero-CityScenario"], "Översikt", "Tre scenarier.", "Samma motor, rättvis jämförelse.",
                        "Testa olika planer mot varandra, i samma stadsdel eller i olika. Varje scenario har alla indata i Road2Zero "
                        "och kan läsas in från CRB, JSON eller Excel. Jämförelsen visar skillnaderna och förklarar dem.")
    c = st.columns(3)
    for col, n in zip(c, scenarier.NAMN):
        s = ss.scenarier[n]
        r = res.get(n)
        with col:
            if r:
                nk = r.nyckeltal()
                text = (f"{fmt(nk['bta'])} m² BTA · {fmt(nk['invanare_full'])} invånare<br>"
                        + "<br>".join(f"Nivå {L}: <b>{fmt(nk['netto'][L] / 1000, 1)} kt CO₂e</b>" for L in (1, 2, 3)))
            else:
                text = "Inga byggnader ännu. Läs in ett exempel eller en fil i sidopanelen."
            st.markdown(varumarke.kort(f"Scenario {n}", f"<span style='color:{scenarier.FARG[n]};font-weight:700'>■</span> "
                                                       f"<b>{s['projekt']['namn']}</b> · {s['projekt'].get('kommun', '')}<br>{text}"),
                        unsafe_allow_html=True)
    st.markdown("#### Arbetsgången")
    st.caption("I den ordning stegen görs. Knapparna tar dig till fliken; filerna läses in och sparas i sidopanelen.")
    _kortrad(ARBETSGANG[:4], "ga")
    _kortrad(ARBETSGANG[4:], "ga")
    st.markdown("#### Vad visar flikarna?")
    st.caption("Flikarna överst, i samma ordning. De sex första räknar och jämför, de fem sista förklarar och visar underlaget.")
    _kortrad(FLIKAR_RAKNA, "flik")
    _kortrad(FLIKAR_FORKLARA, "flik")
    st.markdown("#### Bra att veta")
    st.markdown('<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem">'
                + "".join(varumarke.kort(r, t) for r, t in BRA_ATT_VETA) + "</div>", unsafe_allow_html=True)
    lager = [x for x in _lager() if x["koder"]]
    if lager:
        st.markdown("#### Scenarierna på kartan")
        kommuner = [geodata.kommun_for(x["koder"]) for x in lager]
        karta.karta(kommuner, lager, nyckel="karta_oversikt", hojd=380, fokus="|".join(",".join(x["koder"]) for x in lager))


def jamforelse(res: dict):
    varumarke.sidrubrik(["Road2Zero-CityScenario"], "Jämförelse", "Scenarierna sida vid sida.", "Och varför de skiljer sig.",
                        "Nettoutsläpp per redovisningsnivå och kategori, per invånare och per m² BTA. Skillnaderna delas upp i "
                        "byggd yta och utsläpp per m².")
    ui_jamforelse.jamforelse(res)


def rattvis(res: dict):
    varumarke.sidrubrik(["Road2Zero-CityScenario"], "Rättvis jämförelse", "Lika villkor.", "Boende per invånare, verksamheter per arbetsplats.",
                        "Scenarier med olika blandning av bostäder och verksamheter, olika byggtakt och olika startår jämförs med samma "
                        "förutsättningar: faktorer på 2026 års nivå och livscykel per år.")
    ui_jamforelse.rattvis()


EFTER = {"oversikt": oversikt, "jamforelse": jamforelse, "rattvis": rattvis, "osakerhet": lambda res: ui_osakerhet.visa(),
         "karta": lambda res: ui_omraden.resultat_per_yta(ss.scenarier, res)}

INGRESS = {
    "oversikt": "Tre planer eller scenarier med samma motor: bygg, energi, mark, mobilitet och konsumtion år för år mot en klimatbudget.",
    "indata": "Alla indata för det valda scenariot, förifyllda med källa. CRB-filer läses in från sidopanelen.",
    "jamforelse": "Scenarierna sida vid sida, per nivå, kategori, invånare och m² BTA.",
    "rattvis": "Lika villkor: boende per invånare, verksamheter per arbetsplats och livscykel per år.",
    "resultat": "Ett scenario i detalj, med samma resultatvy som Road2Zero-Plan.",
    "budget": "Den exploaterade ytans klimatkategorier mot de nya invånarnas klimatbudget, som i Malmö kolkarta.",
    "osakerhet": "Monte Carlo-analys och väsentlighetsanalys för ett valt scenario.",
    "karta": "De exploaterade ytorna på OpenStreetMap och kolet i marken per 10 m-ruta.",
    "rakna": "Från indata till klimatbudget, steg för steg med dina värden.",
    "antaganden": "Emissionsfaktorer över tid och alla parametrar med källa och status.",
    "trafik": "Bilinnehav och körsträcka per DeSO ur Vägvis.",
    "metod": "Metod, avgränsningar och källförteckning.",
}


def _valda_text(o: dict) -> str:
    """Vilka kategorier budgetkvoten gäller, så att det syns varför den kan vara lika för scenarier som skiljer sig i annat."""
    kat = list(o.get("kategorier") or [])
    if not kat:
        return "Valda kategorier"
    namn = [c.replace("Mobilitet och transport", "mobilitet").replace("Förändrad markanvändning", "markanvändning").lower() for c in kat]
    namn[0] = namn[0][:1].upper() + namn[0][1:]
    return (", ".join(namn[:-1]) + " och " + namn[-1]) if len(namn) > 1 else namn[0]


def sammanfattning(res: dict):
    """Resultat i korthet överst på varje sida, ett kort per scenario, som kolkartans nyckeltal."""
    from road2zero import omradesbudget
    from gemensamt.common import fb
    kort = []
    for n in scenarier.NAMN:
        r = res.get(n)
        if not r:
            continue
        s = ss.scenarier[n]
        L = int(s["budget"]["niva"])
        nk = r.nyckeltal()
        o = omradesbudget.berakna(r, fb())
        ggr = "∞" if o["kvot"] == float("inf") else fmt(o["kvot"], 1)
        pi, pm = netto_i_enhet(r, L, "inv"), sum(v or 0 for v in per_m2_bta(r).values())
        kort.append(varumarke.kpi(
            f"Scenario {n} · {s['projekt']['namn']}", fmt(nk["netto"][L]), f"t CO₂e, nivå {L}",
            f"<b>{fmt(pi, 1) if pi is not None else '–'} t per invånare · "
            f"byggnad och energi {fmt(pm)} kg per m² BTA</b><br>"
            f"{fmt(nk['bta'])} m² BTA · {fmt(nk['invanare_full'])} invånare. {_valda_text(o)} {ggr} gånger "
            f"ytans budget t.o.m. {o['slutar']} (Klimatbudget).", farg=scenarier.FARG[n]))
    if kort:
        varumarke.kpi_rad(kort)
    else:
        st.caption("Inga scenarier har byggnader ännu. Läs in ett exempel under Exempel i sidopanelen, eller lägg en CRB-, JSON- eller "
                   "Excelfil eller en ritning (DWG/DXF) i rutan för scenario A, B eller C.")


varumarke.stil()
scenarier.init()
sida = varumarke.flikar(MODELL, SIDOR, vid_byte=ny_version, rubrik=SIDOR.get(st.session_state.get("r2z_meny"), "Översikt"),
                        ingress=INGRESS.get(st.session_state.get("r2z_meny"), INGRESS["oversikt"]))
topp = st.container()
if sida in FORE:
    FORE[sida]()              # indata för det valda scenariot läses först ...
scenarier.spara_aktiv()

res = {n: _berakna(till_json(ss.scenarier[n])) for n in scenarier.medtagna()}
res_aktiv = res.get(ss.aktiv) or _berakna(till_json(ss.scen))
with topp:
    sammanfattning(res)
kor_senare(res_aktiv)         # ... sedan fylls tabeller och diagram som väntar på resultatet
if sida in EFTER:
    EFTER[sida](res)
scenarier.sidopanel(res)
varumarke.sidfot(MODELL)
