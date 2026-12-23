"""Tre scenarier i samma session för Road2Zero-CityScenario.

Indataflikarna från Road2Zero arbetar på ss.scen och widgetnycklar med ss.v. Här pekar ss.scen på det scenario som ändras,
och varje scenario har ett eget nummerområde för ss.v, så att fälten alltid läser om värdena när man byter scenario.
"""
from __future__ import annotations

import json
import zlib

import streamlit as st

from road2zero import __version__
from road2zero import omraden
from road2zero.excel_indata import fran_excel, installningar_fran_excel, till_excel
from road2zero.excel_mall import ar_mall, lasa_mall, ovanpa, till_mall
from road2zero.scenario import SCENARIOSET, fran_json, till_json, tomt

from gemensamt import exempel, kolkarta
from gemensamt.common import fb, giltigt, ss

from . import filer

NAMN = ["A", "B", "C"]
FARG = {"A": "#335578", "B": "#c89b69", "C": "#518a7b"}   # dämpade: skifferblått, sandockra, gråturkos; validerade för alla par
STEG = 1_000_000                                          # nummerområde per scenario för widgetnycklarna
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _nytt(n: str) -> dict:
    s = tomt(fb())
    s["projekt"]["namn"] = f"Scenario {n}"
    return s


def init():
    ss["_senare"] = []
    if "scenarier" not in ss:
        ss.scenarier = {n: _nytt(n) for n in NAMN}
        ss.versioner = {n: (i + 1) * STEG for i, n in enumerate(NAMN)}
        ss.aktiv = "A"
    for i, n in enumerate(NAMN):
        ss.scenarier.setdefault(n, _nytt(n))
        ss.versioner.setdefault(n, (i + 1) * STEG)
    if ss.get("aktiv") not in NAMN:
        ss.aktiv = "A"
    ss.scen = ss.scenarier[ss.aktiv]
    ss.v = ss.versioner[ss.aktiv]


def spara_aktiv():
    """Efter indataflikarna: behåll det ändrade scenariot och dess nyckelversion."""
    ss.scenarier[ss.aktiv] = ss.scen
    ss.versioner[ss.aktiv] = ss.v


def _ny_version(n: str):
    ss.versioner[n] = ss.versioner.get(n, (NAMN.index(n) + 1) * STEG) + 1
    for nyckel in [x for x in ss.keys() if str(x).startswith("bas_")]:
        del ss[nyckel]


def installningar() -> dict:
    """Visningsvalen (enhet, nivå, perspektiv, kryssrutor …) och vilket scenario som ändras, för att sparas med scenarierna."""
    return {**dict(ss.get("installningar") or {}), "aktiv": ss.get("aktiv", "A")}


def paket() -> dict:
    """Hela projektet: alla tre scenarierna med alla indata (även importerade CRB-värden och egna ändringar) och visningsvalen."""
    return {"typ": SCENARIOSET, "modellversion": __version__, "aktiv": ss.get("aktiv", "A"), "scenarier": ss.scenarier,
            "installningar": installningar(), "filer": filer.till_paket()}


def _excel_alla() -> bytes:
    return till_excel({n: ss.scenarier[n] for n in NAMN}, installningar())


def _senare_excel(scenarier: dict, inst: dict | None = None):
    """Excel som byggs först när knappen trycks. Streamlit kör funktionen utan sessionen (ingen st.session_state), så den får
    bara de värden som fångas här när sidan ritas."""
    scenarier, inst = dict(scenarier), (dict(inst) if inst is not None else None)
    return lambda: till_excel(scenarier, inst)


def _senare_mall(scenarier: dict | None):
    """Excel-mallen, byggd först när knappen trycks (som _senare_excel)."""
    scenarier = dict(scenarier) if scenarier else None
    return lambda: till_mall(scenarier)


def _las_installningar(d: dict | None):
    """Återställer sparade visningsval. Widgetarna läser om dem eftersom scenarierna får nya nyckelversioner."""
    if not d:
        return
    d = dict(d)
    aktiv = d.pop("aktiv", None)
    ss.installningar = d
    if aktiv in NAMN:
        aktivera(aktiv)


def kort(n: str) -> str:
    """Fast etikett: ändras aldrig, så att valet alltid kan läsas tillbaka."""
    return f"Scenario {n}"


def _byt():
    ss.aktiv = giltigt(ss.get("scenario_val"), NAMN, ss.get("aktiv", "A"), kort)
    _ny_version(ss.aktiv)


def _namnnyckel(n: str) -> str:
    """Nyckeln byts när namnet eller scenariot byts, så att fältet alltid visar det aktuella namnet."""
    return f"namn_{n}_{ss.versioner[n]}_{zlib.crc32(ss.scenarier[n]['projekt']['namn'].encode())}"


def byt_namn(n: str, nyckel: str):
    """Sätter ett eget namn på scenario n, oavsett om det kommer från en fil eller skapats här."""
    namn = str(ss.get(nyckel) or "").strip()
    if not namn:
        return
    ss.scenarier[n]["projekt"]["namn"] = namn
    _ny_version(n)                     # fältet Projektnamn under Indata läser om det nya namnet
    if n == ss.aktiv:
        ss.scen = ss.scenarier[n]
        ss.v = ss.versioner[n]


def satt(n: str, s: dict):
    """Ersätt ett scenario (öppnad fil, kopia eller tomt) och läs om alla fält."""
    ss.scenarier[n] = s
    _ny_version(n)
    if n == ss.aktiv:
        ss.scen = s
        ss.v = ss.versioner[n]


def aktivera(n: str):
    """Gör scenario n till det som ändras, t.ex. efter att en fil lästs in dit."""
    ss.aktiv = n
    ss.scen = ss.scenarier[n]
    ss.v = ss.versioner[n]
    ss["_scenario_val_ny"] = n         # radioknappen kan redan vara ritad i körningen; valet sätts innan den ritas nästa gång


def oppna_excel(data: bytes, mal: str) -> str:
    """Läser en Excel-arbetsbok från Road2Zero. Scenarier som heter A, B eller C läses dit; annars läses de i tur och ordning
    till A, B och C, och en arbetsbok med ett scenario läses till mal."""
    if ar_mall(data):
        return _oppna_mall(data, mal)
    delar = fran_excel(data, fb())
    if len(delar) == 1:
        s = next(iter(delar.values()))
        satt(mal, s)
        return f"Läste in {s['projekt']['namn']} till scenario {mal}."
    mal_for = {sid: sid for sid in delar if sid in NAMN} if all(sid in NAMN for sid in delar) else dict(zip(delar, NAMN))
    for sid, n in mal_for.items():
        satt(n, delar[sid])
    _las_installningar(installningar_fran_excel(data))
    return "Läste in " + "; ".join(f"{n}: {ss.scenarier[n]['projekt']['namn']}" for n in mal_for.values()) + "."


def _oppna_mall(data: bytes, mal: str) -> str:
    """Excel-mallen. Scenarier som redan har en CRB-fil får mallen ovanpå (ifyllda celler går före, kartan och markkolet ligger
    kvar); övriga ersätts av mallen."""
    fran = fran_excel(data, fb())
    ra = lasa_mall(data, fb())
    mal_for = ({sid: mal for sid in fran} if len(fran) == 1 else
               {sid: sid for sid in fran} if all(sid in NAMN for sid in fran) else dict(zip(fran, NAMN)))
    delar, varningar = [], []
    for sid, n in mal_for.items():
        if ss.scenarier[n].get("crb_import") or omraden.omr(ss.scenarier[n]).get("ytor"):
            s, v = ovanpa(ss.scenarier[n], ra[sid], fb())
            kolkarta.uppdatera_bilmodell(s)
            kolkarta.uppdatera_lage(s)
            delar.append(f"{n}: mallen ovanpå CRB-filen")
            varningar += [f"Scenario {n}: {x}" for x in v]
        else:
            s = fran[sid]
            delar.append(f"{n}: {s['projekt']['namn']}")
            if s["projekt"].get("crb_fil"):
                varningar.append(f"Scenario {n}: mallen anger CRB-filen {s['projekt']['crb_fil']}, men scenariot hade ingen CRB-fil. "
                                 "Läs in CRB-filen och sedan mallen igen för att få kartan och markkolet.")
            elif omraden.omr(s).get("ytor") and not any(y.get("geometry") for y in omraden.omr(s)["ytor"]):
                varningar.append(f"Scenario {n}: mallens ytor saknar karta och kol. Läs in CRB-filen med ytorna under Karta & "
                                 "områden; mallens bostäder, år, egna bilar och urval behålls.")
        satt(n, s)
    if len(mal_for) == 1:
        aktivera(next(iter(mal_for.values())))
    if varningar:
        ss["_varning"] = varningar
    return "Läste in Excel-mallen (" + "; ".join(delar) + ")."


def oppna(text: str, mal: str) -> str:
    """Läser en fil. Tre scenarier läses till A, B och C; ett scenario till mal. Returnerar vad som lästes in."""
    d = json.loads(text)
    if isinstance(d, dict) and d.get("typ") == SCENARIOSET:
        delar = d.get("scenarier") or {}
        lasta = [n for n in NAMN if n in delar]
        if not lasta:
            raise ValueError("filen innehåller inga scenarier")
        for n in lasta:
            satt(n, fran_json(json.dumps(delar[n]), fb()))
        _las_installningar(d.get("installningar") or ({"aktiv": d["aktiv"]} if d.get("aktiv") else None))
        filer.fran_paket(d.get("filer"))
        return "Läste in " + "; ".join(f"{n}: {ss.scenarier[n]['projekt']['namn']}" for n in lasta) + "."
    s = fran_json(text, fb())
    satt(mal, s)
    return f"Läste in {s['projekt']['namn']} till scenario {mal}."


def las_exempel(eid: str) -> str:
    """Läser in ett färdigt exempel i alla tre scenarierna: CRB-filens ytor (som rutan under Karta & områden) och sedan
    Excel-mallen (som rutan för hela projektet). Returnerar vad som lästes in, med underlaget för förändrad markanvändning."""
    from gemensamt import ui_omraden
    e = exempel.hamta(eid)
    (cnamn, cdata), (xnamn, xdata) = exempel.filer(eid)
    ytor = ui_omraden._las(cdata)
    nya, varningar = exempel.scenarier(eid, fb(), ytor=ytor, kommunkod=e.get("kommunkod"))
    for n in NAMN:
        satt(n, nya[n])
    aktivera("A")
    ss["omr_filversion"] = ss.get("omr_filversion", 0) + 1     # ytornas filruta töms, så att en äldre fil inte läses om
    ss["filer"] = {}
    filer.minns("ytor", cnamn, cdata)
    filer.minns("projekt", xnamn, xdata)
    if varningar:
        ss["_varning"] = varningar
    om = [(y.get("tackning") or {}).get("omdome") for y in ytor]
    tk = ", ".join(f"{om.count(o)} {o.lower()}" for o in kolkarta.OMDOME if om.count(o))
    return (f"Läste in exemplet {e['namn']}: " + "; ".join(f"{n}: {nya[n]['projekt']['namn']}" for n in NAMN)
            + f". Underlag för förändrad markanvändning per yta: {tk}; se Karta & områden.")


def etikett(n: str) -> str:
    return f"{n} · {ss.scenarier[n]['projekt']['namn']}"


def medtagna(krav_byggnader=False) -> list[str]:
    """Ordinarie jämförelse omfattar också planer med enbart anläggningsytor."""
    from road2zero import omraden
    return [n for n in NAMN if ss.scenarier[n]["byggnader"] or omraden.bygger(ss.scenarier[n]) or
            (not krav_byggnader and ss.scenarier[n]["anlaggning"]["ytor"])]


def valjare():
    """Väljer vilket scenario som ändras i indataflikarna."""
    if "_scenario_val_ny" in ss:
        ss["scenario_val"] = ss.pop("_scenario_val_ny")
    st.radio("Scenario som ändras", NAMN, index=NAMN.index(ss.aktiv), horizontal=True, key="scenario_val", on_change=_byt,
             format_func=kort, captions=[ss.scenarier[n]["projekt"]["namn"] for n in NAMN],
             help="Indata, emissionsfaktorer och parametrar gäller det valda scenariot. Jämförelseflikarna visar alla tre.")


def markering(n: str, text: str = "") -> str:
    return (f"<span style='display:inline-block;width:12px;height:12px;border-radius:3px;background:{FARG[n]};"
            f"margin-right:8px;vertical-align:-1px'></span><b>{etikett(n)}</b>{text}")


def sidopanel(resultat: dict):
    sb = st.sidebar
    sb.divider()
    sb.markdown("##### Nettoutsläpp, nivå 1 / 2 / 3")
    for n in NAMN:
        r = resultat.get(n)
        txt = (" · " + " / ".join(f"{r.netto(L)/1000:,.0f}".replace(",", " ") for L in (1, 2, 3)) + " kt") if r else " · inga byggnader"
        sb.markdown(f"<div style='font-size:13px;margin-bottom:4px;color:#d9e9df'>{markering(n, txt)}</div>", unsafe_allow_html=True)

    a = ss.aktiv
    sb.divider()
    sb.markdown("##### Öppna och spara")
    if ss.get("_meddelande"):
        sb.success(ss.pop("_meddelande"))
    for v in ss.pop("_varning", []):
        sb.warning(v)
    ex = exempel.lista()
    if ex:
        sb.markdown("<div style='font-size:13.5px;margin:4px 0 2px;color:#ffffff'><b>Exempel</b></div>", unsafe_allow_html=True)
        sb.caption("Färdiga par av CRB-fil med ytor och Excel-mall. Läs in ersätter alla tre scenarierna: ytorna läses in under "
                   "Karta & områden och mallen väljer ytor och indata för A, B och C. Filerna går också att hämta och ändra.")
        ids = [e["id"] for e in ex]
        per = {e["id"]: e for e in ex}
        eid = giltigt(sb.selectbox("Exempel", ids, key="exempel_val", format_func=lambda i: per[i]["namn"],
                                   label_visibility="collapsed"), ids, ids[0], lambda i: per[i]["namn"])
        e = per[eid]
        sb.caption(e["beskrivning"] + " Scenarier: " + "; ".join(f"{n} {t}" for n, t in e["scenarier"].items()) + ".")
        (cnamn, cdata), (xnamn, xdata) = exempel.filer(eid)
        c1, c2 = sb.columns(2)
        c1.download_button("Hämta CRB", data=cdata, file_name=cnamn, mime="application/octet-stream", width="stretch",
                           key=f"ex_crb_{eid}", help=f"{cnamn}: läses in under Karta & områden (ytor) eller i ett scenarios ruta")
        c2.download_button("Hämta Excel", data=xdata, file_name=xnamn, mime=XLSX, width="stretch", key=f"ex_xlsx_{eid}",
                           help=f"{xnamn}: Excel-mallen med A–C; läses in under Hela projektet efter CRB-filen")
        if sb.button("Läs in exemplet", key=f"ex_las_{eid}", width="stretch", type="primary",
                     help="Ersätter scenario A, B och C med exemplet"):
            try:
                ss["_meddelande"] = las_exempel(eid)
                st.rerun()
            except Exception as fel:  # noqa: BLE001
                sb.error(f"Exemplet kunde inte läsas in: {fel}")
    sb.markdown("<div style='font-size:13.5px;margin:10px 0 2px;color:#ffffff'><b>Hela projektet</b></div>", unsafe_allow_html=True)
    sb.caption("Sparar alla tre scenarierna med alla värden: importerade CRB-värden, allt du ändrat under Indata och Antaganden, "
               "namnen och visningsvalen (enhet, nivå, perspektiv och vilka scenarier som visas). Läs in filen här för att fortsätta där du slutade.")
    c1, c2 = sb.columns(2)
    c1.download_button("Spara JSON", data=json.dumps(paket(), ensure_ascii=False, indent=2).encode("utf-8"),
                       file_name="road2zero_projekt.json", mime="application/json", width="stretch", key="spara_allt_json",
                       help="Alla tre scenarierna och visningsvalen i en fil")
    c2.download_button("Spara Excel", data=_senare_excel({n: ss.scenarier[n] for n in NAMN}, installningar()), file_name="road2zero_projekt.xlsx", mime=XLSX, width="stretch",
                       key="spara_allt_xlsx", help="Alla tre scenarierna och visningsvalen i en arbetsbok")
    alla = sb.file_uploader("Läs in sparat projekt", type=["json", "xlsx"], key=f"upp_alla_{sum(ss.versioner.values())}",
                            label_visibility="collapsed",
                            help="En fil sparad med Spara allt. Ersätter alla tre scenarierna och visningsvalen.")
    if alla is not None:
        try:
            data = alla.getvalue()
            if alla.name.lower().endswith(".xlsx"):
                ss["_meddelande"] = oppna_excel(data, ss.aktiv)
                fack = "projekt" if len(fran_excel(data, fb())) > 1 else ss.aktiv
                filer.minns(fack, alla.name, data)
            else:
                text = data.decode("utf-8-sig")
                projektfil = (json.loads(text) or {}).get("typ") == SCENARIOSET
                ss["_meddelande"] = oppna(text, ss.aktiv)
                if not projektfil:                      # en projektfil har med sina egna filer (se oppna)
                    filer.minns(ss.aktiv, alla.name, data)
            st.rerun()
        except Exception as e:  # noqa: BLE001
            sb.error(f"Filen kunde inte läsas: {e}")
    if filer.lista("projekt") or filer.lista("ytor"):
        sb.caption("Inlästa filer för hela projektet och ytorna under Karta & områden:")
        filer.knappar(sb, "projekt", "alla")
        filer.knappar(sb, "ytor", "alla")
    if filer.finns():
        sb.download_button("Hämta alla inlästa filer (zip)", data=filer.zip_alla(), file_name="road2zero_inlasta_filer.zip",
                           mime="application/zip", width="stretch", key="hamta_alla_filer",
                           help="Originalen till de filer som är inlästa: CRB, ritningar, JSON och Excel, en mapp per scenario. "
                                "De följer också med i Spara JSON ovan, men sparas aldrig på servern.")
    sb.markdown("<div style='font-size:13.5px;margin:10px 0 2px;color:#ffffff'><b>Excel-mall för indata</b></div>", unsafe_allow_html=True)
    sb.caption("En ren arbetsbok med samma flikar som Indata, en kolumn per scenario, rullistor för val och en rad per byggnadstyp, "
               "stomme och energiklass. Fyll i och läs in den i rutan ovan eller i ett scenarios ruta.")
    with sb.expander("Karta från CRB eller ritning, indata från Excel"):
        st.markdown(
            "1. **Läs in CRB-filen eller ritningen** i scenariots ruta. Den ger kartan, ytorna och markkolet. "
            "En ritning (DWG eller DXF) läses in här, i samma steg som en CRB-fil: välj koordinatsystem och vilka lager som är "
            "planerade byggnader (med våningar) och anläggningsytor, sedan typ, stomme och byggår, och tryck Importera.\n"
            "2. **Hämta Mall med A–C**: mallen förifylls med det CRB-filen gav, och CRB-filens namn står på raden "
            "*CRB-fil som hör till scenariot* under 0 Projekt.\n"
            "3. **Fyll i mallen** med de indata som ska styra: stommar, energiklasser, mobilitet, kost och så vidare.\n"
            "4. **Läs in mallen** i scenariots ruta eller under Hela projektet. Har scenariot en CRB-fil läggs mallen ovanpå: "
            "ifyllda celler går före, tomma celler behåller CRB-filens värden, och kartan och markkolet ligger kvar. "
            "Ett listblad med rader (till exempel 1 Byggnader) ersätter hela listan.\n"
            "5. **Ändra i mallen och läs in den igen** så ofta du vill. Läser du in CRB-filen eller ritningen på nytt ersätter den allt; "
            "läs då in mallen efteråt.\n\n"
            "Appen varnar om mallen pekar ut en annan CRB-fil än den scenariot har. Spara allt sparar resultatet av båda.")
    c1, c2 = sb.columns(2)
    c1.download_button("Tom mall", data=_senare_mall(None), file_name="road2zero_indatamall.xlsx", mime=XLSX, width="stretch",
                       key="mall_tom", help="Mall för scenario A, B och C med standardvärden som stöd")
    c2.download_button("Mall med A–C", data=_senare_mall({n: ss.scenarier[n] for n in NAMN}),
                       file_name="road2zero_indatamall_ifylld.xlsx", mime=XLSX, width="stretch", key="mall_ifylld",
                       help="Mallen ifylld med scenarierna som de ser ut nu (utan kartans ytor och markkol per ruta)")
    sb.caption("Varje scenario har en egen rad: namn, spara som JSON eller Excel, töm, och en ruta där en CRB-, JSON- eller Excelfil eller en ritning (DWG/DXF) läses till just det scenariot. "
               "En fil med alla tre scenarier läses till A, B och C oavsett ruta.")
    for n in NAMN:
        sb.markdown(f"<div style='font-size:13.5px;margin:10px 0 2px;color:#ffffff'>{markering(n)}</div>", unsafe_allow_html=True)
        p = ss.scenarier[n]["projekt"]
        nyckel = _namnnyckel(n)
        sb.text_input(f"Namn på scenario {n}", value=p["namn"], key=nyckel, on_change=byt_namn, args=(n, nyckel),
                      placeholder=f"Scenario {n}", label_visibility="collapsed", help="Skriv ett eget namn och tryck Enter. Namnet syns i alla flikar, diagram och "
                      "sparade filer. Det går att ändra även för importerade filer.")
        fnamn = f"road2zero_{n}_{p['namn']}".replace(" ", "_")
        c1, c2, c3 = sb.columns(3)
        c1.download_button("JSON", data=till_json(ss.scenarier[n]).encode("utf-8"), file_name=fnamn + ".json",
                           mime="application/json", width="stretch", key=f"spara_json_{n}", help=f"Spara scenario {n} som JSON")
        c2.download_button("Excel", data=_senare_excel({n: ss.scenarier[n]}), file_name=fnamn + ".xlsx", mime=XLSX,
                           width="stretch", key=f"spara_xlsx_{n}", help=f"Spara scenario {n} som Excel")
        c3.button("Töm", key=f"tom_{n}", width="stretch", help=f"Töm scenario {n}",
                  on_click=lambda n=n: (satt(n, _nytt(n)), filer.glom(n)))
        filer.knappar(sb, n, n)
        fil = sb.file_uploader(f"Fil till scenario {n}", type=["crb", "json", "xlsx", "dwg", "dxf"],
                               key=f"upp_{n}_{ss.versioner[n]}", label_visibility="collapsed",
                               help=f"Läses till scenario {n}. Excel: Road2Zero-arbetsbok eller Excel-mallen för indata. "
                                    "Ritningar (DWG eller DXF): välj vilka lager som är planerade byggnader och ytor.")
        if fil is None:
            continue
        try:
            if fil.name.lower().endswith((".crb", ".dwg", ".dxf")):
                ritn = not fil.name.lower().endswith(".crb")
                if ritn:
                    from gemensamt.ui_ritning import forhandsgranska
                else:
                    from gemensamt.ui_crb import forhandsgranska
                nytt = forhandsgranska(fil, f"scenario {n}", underlag=True)
                if nytt is not None:
                    satt(n, nytt)
                    filer.minns(n, fil.name, fil.getvalue())
                    aktivera(n)
                    ss["_meddelande"] = (("Ritningen" if ritn else "CRB-filen") + f" har lästs in till scenario {n}. "
                                         "Importunderlaget finns under Indata.")
                    st.rerun()
            else:
                data = fil.getvalue()
                if fil.name.lower().endswith(".xlsx"):
                    ss["_meddelande"] = oppna_excel(data, n)
                    filer.minns("projekt" if len(fran_excel(data, fb())) > 1 else n, fil.name, data)
                else:
                    text = data.decode("utf-8-sig")
                    projektfil = (json.loads(text) or {}).get("typ") == SCENARIOSET
                    ss["_meddelande"] = oppna(text, n)
                    if not projektfil:
                        filer.minns(n, fil.name, data)
                aktivera(n)
                st.rerun()
        except Exception as e:  # noqa: BLE001
            sb.error(f"Filen kunde inte läsas till scenario {n}: {e}")

    sb.divider()
    sb.markdown(f"##### Kopiera till scenario {a}")
    andra = [n for n in NAMN if n != a]
    fran = giltigt(sb.selectbox("Kopiera från", andra, key="kopiera_fran", format_func=kort), andra, andra[0], kort)
    if sb.button(f"Kopiera till scenario {a}", width="stretch", help=f"Ersätter scenario {a} med en kopia av det valda scenariot"):
        kopia = fran_json(till_json(ss.scenarier[fran]), fb())
        kopia["projekt"]["namn"] = f"{kopia['projekt']['namn']} (kopia)"
        satt(a, kopia); st.rerun()
