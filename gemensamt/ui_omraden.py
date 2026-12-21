"""Karta & områden: välj vilka planerade ytor (till exempel översiktsplanens utbyggnadsområden) som hör till scenario A, B och C.

Ytfilen läses in en gång och läggs i alla scenarier (`road2zero.omraden`). Valet görs i en tabell eller med klick på kartan;
de valda ytorna blir scenariots exploaterade yta för Förändrad markanvändning (kolet per 10 m-ruta ur kolkartan).
"""
from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from road2zero import omraden

from . import geodata, kolkarta
from .common import fmt, k, ny_version


@st.cache_data(max_entries=8, show_spinner="Läser ytorna och kolet i marken …")
def _las(data: bytes) -> list[dict]:
    ytor = omraden.las(data)
    for y in ytor:
        rad = {"id": y["id"], "klass": "mark"}
        kol = kolkarta.berika([rad], [(y["id"], "mark", y["geometry"])]) if kolkarta.nagot_utdrag() else None
        for f in ("ha", "soc_t", "dom_t", "bio_t"):
            y[f] = float(rad.get(f) or 0)
        if not kol and y.get("area_m2"):
            y["ha"] = y["area_m2"] / 10_000
        y["kol"] = bool(kol and kol.get("ha"))
    return ytor


def kommun(ytor_: list[dict]) -> str | None:
    """Kommunen där ytorna ligger (DeSO under första ytans mittpunkt), för kartan."""
    for y in ytor_:
        g = y["geometry"]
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
        i = [n for n in scenarier if y["id"] in valda[n]]
        feats.append({"type": "Feature", "geometry": y["geometry"],
                      "properties": {"id": y["id"], "namn": y["namn"], "vald": y["id"] in valda.get(aktiv, set()),
                                     "tips": f"<b>{y['namn']}</b><br>{fmt(y['ha'], 1)} ha"
                                             + (f"<br>Vald i scenario {', '.join(i)}" if i else "")
                                             + f"<br>Klicka för att {'ta bort ytan från' if y['id'] in valda.get(aktiv, set()) else 'välja ytan för'} scenario {aktiv}."}})
    return {"geojson": {"type": "FeatureCollection", "features": feats}}


def visa(scenarier: dict[str, dict], aktiv: str, farger: dict[str, str]) -> None:
    """Filrutan för ytfilen, tabellen med ett kryss per yta och scenario och byggåren."""
    st.markdown("#### Ytor per scenario")
    st.caption("Läs in en CRB-fil med planerade ytor (till exempel översiktsplanens utbyggnadsområden, objektklass Mark). "
               "Kryssa i vilka ytor som hör till varje scenario, här eller genom att klicka på ytan i kartan för det valda scenariot. "
               "De valda ytorna blir scenariots exploaterade yta: kolet i marken per 10 m-ruta räknas under Förändrad markanvändning "
               "och ersätter CRB-importens yta. Byggnader och övriga indata påverkas inte; de kommer från scenariots egen fil.")
    fil = st.file_uploader("Ytor att välja bland (CRB)", type=["crb", "json"], key="omr_fil")
    if fil is not None:
        data = fil.getvalue()
        sig = hashlib.sha256(data).hexdigest()[:16]
        if st.session_state.get("omr_sig") != sig:
            try:
                nya = _las(data)
            except ValueError as e:
                st.error(str(e))
                nya = None
            if nya:
                km = kommun(nya)
                for s in scenarier.values():
                    omraden.satt_ytor(s, [dict(y) for y in nya], fil.name)
                    g = s.setdefault("geografi", {})
                    if km and not g.get("deso"):
                        g["kommunkod"] = km
                st.session_state["omr_sig"] = sig
                ny_version()
    alla = ytor(scenarier)
    if not alla:
        return
    if not all(y.get("kol") for y in alla):
        st.warning("Några ytor ligger utanför kartunderlaget för kolet i marken och får inget kol; ange markövergångar under Indata.")
    valda = {n: set(omraden.omr(s).get("valda") or []) for n, s in scenarier.items()}
    df = pd.DataFrame([{"Yta": y["namn"], "Land (ha)": round(y["ha"], 2),
                        "Markkol och DOM (t C)": round(y["soc_t"] + y["dom_t"]), "Biomassa (t C)": round(y["bio_t"]),
                        **{n: y["id"] in valda[n] for n in scenarier}} for y in alla])
    ny = st.data_editor(df, hide_index=True, width="stretch", key=k("omr_tabell"),
                        disabled=["Yta", "Land (ha)", "Markkol och DOM (t C)", "Biomassa (t C)"],
                        column_config={n: st.column_config.CheckboxColumn(f"Scenario {n}") for n in scenarier})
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
        c1, c2 = c.columns(2)
        start = int(c1.number_input("Byggs från", 1990, 2150, start, key=k(f"omr_start_{n}")))
        slut = int(c2.number_input("till", 1990, 2150, max(start, slut), key=k(f"omr_slut_{n}")))
        omraden.valj(s, [y["id"] for y in v], start, max(start, slut))
        if (s.get("mark") or {}).get("overgangar"):
            c.warning(f"Scenario {n} har också markövergångar under Indata → Förändrad markanvändning. Beskriver de samma mark "
                      "räknas den två gånger: ta bort övergångarna.")
    st.caption("Kolet förloras i jämn takt under byggåren. Förvalet är scenariots byggår för byggnader och anläggningar.")
