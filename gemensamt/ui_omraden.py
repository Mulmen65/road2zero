"""Karta & områden: välj vilka planerade ytor (till exempel översiktsplanens utbyggnadsområden) som hör till scenario A, B och C.

Ytfilen läses in en gång och läggs i alla scenarier (`road2zero.omraden`). Valet görs i en tabell eller med klick på kartan;
de valda ytorna blir scenariots exploaterade yta för Förändrad markanvändning (kolet per 10 m-ruta ur kolkartan). Ytor med
bostäder eller arbetsplatser bygger hela scenariot (0.41.0): byggnader, hushåll, bilar efter ytans läge, markkol och skog per yta.
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd
import streamlit as st

from road2zero import omraden
from road2zero.scenario import SCENARIOSET

from . import geodata, kolkarta
from .common import fmt, k, ny_version


@st.cache_data(max_entries=8, show_spinner="Läser ytorna och kolet i marken …")
def _las(data: bytes) -> list[dict]:
    return kolkarta.las_ytfil(data)


def resultat_per_yta(scenarier: dict[str, dict], res: dict) -> None:
    """Tabell med varje vald ytas resultat i scenariot, t CO2e till och med budgetens slutår (standard 2050)."""
    from road2zero.konstanter import KATEGORI_NAMN
    rader = []
    for n, s in scenarier.items():
        r = res.get(n)
        if r is None or r.per_yta is None or r.per_yta.empty:
            continue
        slut = int(((s.get("budget") or {}).get("yta") or {}).get("slutar") or 2050)
        d = r.per_yta[r.per_yta["ar"] <= slut]
        namn = {y["id"]: y["namn"] for y in omraden.valda(s)}
        p = d.pivot_table(index="yta", columns="kategori", values="t", aggfunc="sum").fillna(0.0)
        tv = d[d["delpost"].str.contains("förlorad skogstillväxt", regex=False)].groupby("yta")["t"].sum()
        for yid, rad in p.iterrows():
            rader.append({"Scenario": n, "Yta": namn.get(yid, yid),
                          **{kat: rad.get(kat, 0.0) for kat in KATEGORI_NAMN if kat in p.columns},
                          "varav förlorad skogstillväxt": float(tv.get(yid, 0.0)), "Summa": float(rad.sum())})
    if not rader:
        return
    st.markdown("#### Resultat per yta")
    df = pd.DataFrame(rader)
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={c_: st.column_config.NumberColumn(format="%.0f") for c_ in df.columns if c_ not in ("Scenario", "Yta")})
    st.caption("t CO₂e till och med budgetens slutår (Klimatbudget), per vald yta: byggnader, energi, hushållens bilar, markkol och "
               "förlorad skogstillväxt. Konsumtion och flyg räknas för hela scenariot och ingår inte.")


def lage_yta(y: dict) -> None:
    """Ytans läge i Malmö (se kolkarta.lage_for_yta)."""
    kolkarta.lage_for_yta(y)


def kommun(ytor_: list[dict]) -> str | None:
    """Kommunen där ytorna ligger (DeSO under första ytans mittpunkt), för kartan."""
    for y in ytor_:
        g = y.get("geometry")
        if not g:
            continue
        ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
        lon = sum(p[0] for p in ring) / len(ring)
        lat = sum(p[1] for p in ring) / len(ring)
        kod = geodata.hitta(lat, lon)
        if kod:
            return geodata.per_kod()[kod]["kommun"]
    return None


def ytor(scenarier: dict[str, dict]) -> list[dict]:
    """Ytorna att välja bland: ur det första scenariot som har dem."""
    for s in scenarier.values():
        o = omraden.omr(s)
        if o.get("ytor"):
            return o["ytor"]
    return []


def vaxla(scen: dict, yid: str) -> None:
    """Klick på kartan: lägger till eller tar bort ytan för scenariot."""
    o = omraden.omr(scen)
    if not o.get("ytor"):
        return
    v = list(o.get("valda") or [])
    v = [x for x in v if x != yid] if yid in v else v + [yid]
    if not o.get("start") and v:
        o["start"], o["slut"] = omraden.standard_ar(scen)
    omraden.valj(scen, v)
    ny_version()


def kartlager(scenarier: dict[str, dict], aktiv: str) -> dict | None:
    """Ytorna att välja bland som klickbart lager på kartan."""
    alla = ytor(scenarier)
    if not alla:
        return None
    valda = {n: set(omraden.omr(s).get("valda") or []) for n, s in scenarier.items()}
    feats = []
    for y in alla:
        if not y.get("geometry"):
            continue
        i = [n for n in scenarier if y["id"] in valda[n]]
        feats.append({"type": "Feature", "geometry": y["geometry"],
                      "properties": {"id": y["id"], "namn": y["namn"], "vald": y["id"] in valda.get(aktiv, set()),
                                     "tips": f"<b>{y['namn']}</b><br>{fmt(y['ha'], 1)} ha"
                                             + (f"<br>Vald i scenario {', '.join(i)}" if i else "")
                                             + f"<br>Klicka för att {'ta bort ytan från' if y['id'] in valda.get(aktiv, set()) else 'välja ytan för'} scenario {aktiv}."}})
    return {"geojson": {"type": "FeatureCollection", "features": feats}}


def _ar_scenariofil(data: bytes) -> bool:
    """En sparad scenariofil (ett scenario eller hela projektet) i stället för en CRB-fil med ytor."""
    try:
        d = json.loads(data.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return False
    return isinstance(d, dict) and (d.get("typ") == SCENARIOSET or ("projekt" in d and "byggnader" in d))


def tackning_tabell(ytor_: list[dict]) -> pd.DataFrame:
    """Underlaget för förändrad markanvändning per yta (kolkarta.tackning), som tabell."""
    rader = []
    for y in ytor_:
        t = y.get("tackning")
        if t is None and not y.get("geometry"):
            t = {"omdome": "Nej", "utdrag": None, "andel": 0.0, "ha_land": 0.0,
                 "anmarkning": "Ytan har ingen geometri (till exempel bara ur Excel-mallen). Läs in CRB-filen med ytorna."}
        if t is None:
            continue
        rader.append({"Yta": y["namn"], "Underlag": t["omdome"], "Kolkarta": t.get("utdrag") or "–",
                      "Inom kolkartan (%)": round(100 * float(t.get("andel") or 0)), "Land med data (ha)": t.get("ha_land"),
                      "Vad det betyder": t.get("anmarkning", "")})
    return pd.DataFrame(rader)


def visa_tackning(ytor_: list[dict]) -> None:
    """Omdöme för ytorna: kan förändrad markanvändning räknas ur kolkartan (Ja, Delvis, Nej) och vad saknas."""
    df = tackning_tabell(ytor_)
    if df.empty:
        return
    antal = {o: int((df["Underlag"] == o).sum()) for o in kolkarta.OMDOME}
    text = (f"**Underlag för förändrad markanvändning:** {antal['Ja']} ytor ja, {antal['Delvis']} delvis och {antal['Nej']} nej. "
            "Ja: kolet i marken och biomassan räknas per 10 m-ruta ur kolkartan. Delvis: bara den del av ytan som ligger inom "
            "kolkartan. Nej: inget kol ur kartan; ange markövergångar under Indata → Förändrad markanvändning.")
    (st.warning if antal["Nej"] or antal["Delvis"] else st.info)(text)
    anm = sorted(set(df.loc[df["Underlag"] != "Nej", "Vad det betyder"]) - {"Markkol, förna och död ved och biomassa räknas per 10 m-ruta."})
    for a in anm:
        st.caption(a)
    with st.expander("Underlaget per yta"):
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"Land med data (ha)": st.column_config.NumberColumn(format="%.1f"),
                                    "Vad det betyder": st.column_config.TextColumn(width="large")})


def visa(scenarier: dict[str, dict], aktiv: str, farger: dict[str, str], las_scenario=None, pa_fil=None) -> None:
    """Filrutan för ytfilen, tabellen med ett kryss per yta och scenario och byggåren. las_scenario(text) läser in en
    scenariofil som hamnat i ytornas filruta i det valda scenariot (CityScenario) och returnerar vad som lästes in.
    pa_fil(namn, data) anropas när en ytfil har lästs in (CityScenario sparar originalet för att kunna hämtas igen)."""
    st.markdown("#### Ytor per scenario")
    if st.session_state.get("omr_meddelande"):
        st.success(st.session_state.pop("omr_meddelande"))
    st.caption("Läs in en CRB-fil med planerade ytor (till exempel översiktsplanens utbyggnadsområden, objektklass Mark). "
               "Kryssa i vilka ytor som hör till varje scenario, här eller genom att klicka på ytan i kartan för det valda scenariot. "
               "De valda ytorna blir scenariots exploaterade yta: kolet i marken per 10 m-ruta räknas under Förändrad markanvändning "
               "och ersätter CRB-importens yta. Har ytorna bostäder och arbetsplatser (som ÖP:s utbyggnadsområden) bygger de hela "
               "scenariot: byggnader, hushåll och bilar efter läget per yta. Utan bostäder kommer byggnaderna från scenariots egen fil. "
               "Excelmallens blad 3b Ytor väljer ytorna och ändrar bostäder och bilar per yta.")
    fil = st.file_uploader("Ytor att välja bland (CRB)", type=["crb", "json"],
                           key=f"omr_fil_{st.session_state.get('omr_filversion', 0)}")
    if fil is not None:
        data = fil.getvalue()
        sig = hashlib.sha256(data).hexdigest()[:16]
        if st.session_state.get("omr_sig") != sig:
            try:
                nya = _las(data)
            except ValueError as e:
                nya = None
                if _ar_scenariofil(data):
                    st.info(f"{fil.name} är en sparad scenariofil, inte en CRB-fil med ytor. Scenariofiler läses in i scenariots ruta "
                            "i sidopanelen (A, B eller C)" + (", eller med knappen här." if las_scenario else "."))
                    if las_scenario and st.button(f"Läs in {fil.name} i scenario {aktiv}", key=f"omr_som_scenario_{sig}"):
                        st.session_state["omr_meddelande"] = las_scenario(data.decode("utf-8-sig"))
                        st.session_state["omr_sig"] = sig
                        st.rerun()
                else:
                    st.error(str(e))
            if nya:
                km = kommun(nya)
                for s in scenarier.values():
                    omraden.satt_ytor(s, [dict(y) for y in nya], fil.name)
                    g = s.setdefault("geografi", {})
                    if km and not g.get("deso"):
                        g["kommunkod"] = km
                st.session_state["omr_sig"] = sig
                if pa_fil:
                    pa_fil(fil.name, data)
                ny_version()
    alla = ytor(scenarier)
    if not alla:
        return
    for s in scenarier.values():
        kolkarta.uppdatera_lage(s)
    if any(y.get("tackning") for y in alla):
        visa_tackning(alla)
    elif not all(y.get("kol") or not y.get("geometry") for y in alla):
        st.warning("Några ytor ligger utanför kartunderlaget för kolet i marken och får inget kol; ange markövergångar under Indata.")
    valda = {n: set(omraden.omr(s).get("valda") or []) for n, s in scenarier.items()}
    har_bost = any(y.get("bostader") or y.get("arbetsplatser") for y in alla)
    info = ["Yta", "Underlag", "Land (ha)", "Markkol och DOM (t C)", "Biomassa (t C)", "Skog (ha)"]
    if har_bost:
        info += ["Bostäder", "Arbetsplatser", "Byggår", "Bostäder per ha", "Km till Malmö C", "Bilar per hushåll", "Km per bil"]
    df = pd.DataFrame([{"Yta": y["namn"], "Underlag": (y.get("tackning") or {}).get("omdome", ""), "Land (ha)": round(y["ha"], 2),
                        "Markkol och DOM (t C)": round(y["soc_t"] + y["dom_t"]), "Biomassa (t C)": round(y["bio_t"]),
                        "Skog (ha)": round(sum((y.get("skog") or {}).values()), 2),
                        "Skog som tas bort (%)": float(y["skog_bort"]) if y.get("skog_bort") not in (None, "") else None,
                        **({"Bostäder": int(y.get("bostader") or 0), "Arbetsplatser": int(y.get("arbetsplatser") or 0),
                            "Byggår": f"{y['start']}–{y['slut']}" if y.get("start") and y.get("slut") else "",
                            "Bostäder per ha": round(y["tathet"], 1) if y.get("tathet") is not None else None,
                            "Km till Malmö C": round(y["dist_km"], 2) if y.get("dist_km") is not None else None,
                            "Bilar per hushåll": round(float(y.get("egen_bph") or y["bph"]), 3) if (y.get("egen_bph") or y.get("bph")) else None,
                            "Km per bil": round(float(y.get("egen_km") or y["km"])) if (y.get("egen_km") or y.get("km")) else None}
                           if har_bost else {}),
                        **{n: y["id"] in valda[n] for n in scenarier}} for y in alla])
    ny = st.data_editor(df, hide_index=True, width="stretch", key=k("omr_tabell"), disabled=info,
                        column_config={**{n: st.column_config.CheckboxColumn(f"Scenario {n}") for n in scenarier},
                                       "Skog som tas bort (%)": st.column_config.NumberColumn(
                                           min_value=0, max_value=100, step=5, format="%.0f",
                                           help="Andel av ytans skog som tas bort, för förlorad skogstillväxt. Tomt = "
                                                "scenariots andel (Förändrad markanvändning, 100 % som standard); 0 = skogen sparas.")})
    for y, v in zip(alla, ny["Skog som tas bort (%)"]):          # egen andel skog per yta, samma i alla scenarier
        v = None if v is None or pd.isna(v) else max(0.0, min(100.0, float(v)))
        if v != (float(y["skog_bort"]) if y.get("skog_bort") not in (None, "") else None):
            omraden.satt_skog_bort(scenarier, y["id"], v)
    if har_bost:
        st.caption("Bilar per hushåll ur täthet och läge (statistisk modell över Malmös DeSO) och körsträcka per bil skattad per DeSO "
                   "(Vägvis), som Malmö kolkarta räknar ett utbyggnadsområde: täthet = bostäder per hektar av ytan, avstånd och "
                   "DeSO som medel över ytans hektarrutor. Egna värden per yta läggs in i Excelmallens blad Ytor. Skog = NMD:s "
                   "skogsklasser på fastmark; den ger förlorad skogstillväxt under Förändrad markanvändning.")
    st.caption("Skog som tas bort (%): skriv en egen andel för en yta där skogen helt eller delvis sparas, till exempel en park "
               "(0 = all skog sparas). Tom cell (None) = scenariots andel av träden som tas bort. Andelen gäller den förlorade "
               "skogstillväxten; biomassan och markkolet följer scenariots andelar.")
    for n, s in scenarier.items():
        ids = [y["id"] for y, r in zip(alla, ny[n]) if bool(r)]
        if set(ids) != valda[n]:
            o = omraden.omr(s)
            if not o.get("start") and ids:
                o["start"], o["slut"] = omraden.standard_ar(s)
            omraden.valj(s, ids)
    kol = st.columns(len(scenarier))
    for c, (n, s) in zip(kol, scenarier.items()):
        o = omraden.omr(s)
        v = omraden.valda(s)
        if not v:
            c.caption(f"Scenario {n}: inga ytor valda, CRB-importens yta gäller.")
            continue
        a0, b0 = omraden.standard_ar(s)
        start = int(o.get("start") or a0)
        slut = int(o.get("slut") or b0)
        c.markdown(f"<span style='color:{farger[n]};font-weight:600'>Scenario {n}</span> · {len(v)} ytor, "
                   f"{fmt(sum(y['ha'] for y in v), 1)} ha", unsafe_allow_html=True)
        if any(y.get("bostader") or y.get("arbetsplatser") for y in v):
            byg = c.toggle("Ytorna bygger scenariot", value=o.get("bygger", True) is not False, key=k(f"omr_bygger_{n}"),
                           help="Varje vald yta ger ett flerbostadshus (bostäder × BTA per hushåll) och ett kontor (arbetsplatser × "
                                "BTA per arbetsplats) med ytans egna byggår, och hushållens bilar räknas per yta efter läget. "
                                "Scenariots egna byggnader används då inte. Av: ytorna ger bara markkolet.")
            if bool(byg) != (o.get("bygger", True) is not False):
                o["bygger"] = bool(byg)
                ny_version()
        if omraden.bygger(s):
            c.caption(f"{fmt(sum(float(y.get('bostader') or 0) for y in v))} bostäder och "
                      f"{fmt(sum(float(y.get('arbetsplatser') or 0) for y in v))} arbetsplatser; varje yta byggs under sina egna år.")
        else:
            c1, c2 = c.columns(2)
            start = int(c1.number_input("Byggs från", 1990, 2150, start, key=k(f"omr_start_{n}")))
            slut = int(c2.number_input("till", 1990, 2150, max(start, slut), key=k(f"omr_slut_{n}")))
            omraden.valj(s, [y["id"] for y in v], start, max(start, slut))
        if (s.get("mark") or {}).get("overgangar"):
            c.warning(f"Scenario {n} har också markövergångar under Indata → Förändrad markanvändning. Beskriver de samma mark "
                      "räknas den två gånger: ta bort övergångarna.")
    st.caption("Kolet förloras i jämn takt under byggåren. Förvalet är scenariots byggår för byggnader och anläggningar, eller "
               "ytans egna byggår när ytorna bygger scenariot.")
