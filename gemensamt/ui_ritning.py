"""Import av en CAD-ritning (DWG eller DXF): välj koordinatsystem och vilka lager som är planerade byggnader och ytor.
Därefter samma granskning som för en CRB-fil (`ui_crb.forhandsgranska`)."""
import hashlib

import pandas as pd
import streamlit as st

from road2zero import ritning

from .common import fb, fmt, k
from .ui_crb import forhandsgranska as granska_crb


@st.cache_resource(max_entries=4, show_spinner="Läser ritningen …")
def _las(sha: str, data: bytes, namn: str) -> dict:  # noqa: ARG001 – sha är cachenyckeln
    return ritning.las(data, namn)


def forhandsgranska(fil, mal, underlag=False):
    data = fil.getvalue()
    sha = hashlib.sha256(data).hexdigest()[:16]
    prefix = k("ritning_" + mal + "_" + sha)
    sb = st.sidebar
    try:
        r = _las(sha, data, fil.name)
    except ritning.Saknas as e:
        sb.error(str(e))
        return None
    sb.markdown("#### Import från ritning")
    sb.caption("Slutna ytor (polylinjer och skrafferingar) per lager i ritningens modellrymd. Välj de lager som visar "
               "planerade byggnader och anläggningsytor. Ritningar som nybyggnadskartor visar ofta befintliga byggnader och "
               "gränser; de ska utelämnas. BTA = ytan × antal våningar.")
    if not r["lager"]:
        sb.warning("Ritningen har inga slutna ytor i modellrymden.")
        return None
    koder = [None, *ritning.KOORDINATSYSTEM]
    epsg = sb.selectbox("Ritningens koordinatsystem", koder, index=koder.index(r["koordinatsystem"]),
                        format_func=lambda x: "Okänt (ytorna visas inte på kartan)" if x is None else ritning.KOORDINATSYSTEM[x],
                        key=prefix + "epsg",
                        help="Läst ur " + r["kalla"] + "." if r["kalla"] else "Kunde inte läsas ur ritningen; välj det som står i ritningshuvudet.")
    lista = ritning.lagerlista(r)
    with sb.expander(f"Lager med ytor i ritningen · {len(lista)}"):
        st.dataframe(pd.DataFrame([{"Lager": x["lager"], "Ytor": x["antal"], "Area (m²)": fmt(x["yta_m2"])} for x in lista]),
                     hide_index=True)
    namn = [x["lager"] for x in lista]
    hus = sb.multiselect("Lager med planerade byggnader", namn, key=prefix + "hus")
    ytor = sb.multiselect("Lager med planerade anläggningsytor", [n for n in namn if n not in hus], key=prefix + "ytor")
    standard = fb().param("ritning.vaningar")
    val = {n: {"klass": "anläggning"} for n in ytor}
    for n in hus:
        area = sum(p.area for p in r["lager"][n])
        v = sb.number_input(f"Våningar · {n} ({fmt(area)} m²)", min_value=0.0, value=standard, step=0.5,
                            key=prefix + "van_" + n, help="BTA = ritad yta × våningar")
        val[n] = {"klass": "byggnad", "vaningar": v}
    valda = {n: v for n, v in val.items() if v["klass"]}
    if not valda:
        sb.info("Välj minst ett lager som planerad byggnad eller anläggningsyta.")
        return None
    bta = sum(p.area * (v["vaningar"] or 0) for n, v in valda.items() if v["klass"] == "byggnad" for p in r["lager"][n])
    sb.caption(f"Valt: {fmt(bta)} m² BTA och {fmt(sum(p.area for n, v in valda.items() if v['klass'] == 'anläggning' for p in r['lager'][n]))} m² anläggningsyta.")
    try:
        d = ritning.till_crb(r, valda, epsg)
    except ValueError as e:
        sb.warning(str(e))
        return None
    return granska_crb(fil, mal, d, underlag=underlag)
