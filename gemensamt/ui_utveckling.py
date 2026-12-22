"""Fliken Emissionsfaktorer över tid: årlig procentuell förändring per period 2027–2100 för modellens viktigaste faktorer."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from road2zero.algoritmer import TABELLKALLOR
from road2zero.kontext import Kontext
from road2zero.modules.mobilitet import mix_for_ar
from road2zero.utveckling import BASAR, EL_ETIKETT, EL_RAD, EL_START, EL_VAL, KOPPLINGAR, PERIODER, PERIODNAMN, PROCENTENHETER, SLUTAR, Utveckling, el_val, fjv_arsfaktor, fjv_val, FJV_FORMER, fjv_kurva
from road2zero.utveckling import standard as utveckling_standard

from .common import editor, eget_param, fb, fmt, giltigt, k, kalla_kort, kalla_text, ny_version, param_info, senare, ss
from .diagram import CONF, FORKLARING, GRID, INK, INK2, LINJE as AXEL, MELLANBLA, MOSSA, OCKRA, PETROL, SKIFFER, SURF, TERRAKOTTA

COL = st.column_config
# Betong blå, stål petrol, trä mossgrön; övriga linjer i samma dova skala
BLA, ORANGE, AQUA, NEUTRAL = PETROL, TERRAKOTTA, MOSSA, SKIFFER
GRUPPER = ["Byggpåverkan", "Energi", "Mobilitet", "Konsumtion och offentlig sektor"]
NYCKELAR = [2030, 2035, 2040, 2050, 2070, 2100]
# Stommarna: material ger kulör, BAU heldragen och BÄST streckad linje
STOMLINJE = {
    "bygg.betong_bau": (BLA, "solid"), "bygg.betong_bast": (BLA, "dash"),
    "bygg.stal_bau": (ORANGE, "solid"), "bygg.stal_bast": (ORANGE, "dash"),
    "bygg.tra_bau": (AQUA, "solid"), "bygg.tra_bast": (AQUA, "dash"),
    "anl": (NEUTRAL, "dot"),
}
LINJE = {"el": (BLA, "solid"), "el_iea": (BLA, "dash"), "el_wem": (BLA, "dot"), "fjv": (OCKRA, "solid"),
         "bilprod": (BLA, "solid"), "forbranning": (ORANGE, "solid"), "bilar_hh": (AQUA, "solid"), "km_bil": (NEUTRAL, "solid"),
         "mat": (AQUA, "solid"), "ovrig": (BLA, "solid"), "flyg": (ORANGE, "solid"), "offentlig": (NEUTRAL, "solid")}


def _meta() -> pd.DataFrame:
    return fb().utveckling.set_index("faktor")


def _u() -> dict:
    u = ss.scen.get("utveckling")
    if not u:
        u = ss.scen["utveckling"] = utveckling_standard(fb())
    std = utveckling_standard(fb())
    u.setdefault("takt", {})
    for f, v in std["takt"].items():
        u["takt"].setdefault(f, list(v))
    for flagga in ("anl_foljer_betong", "ovrig_foljer_bilprod", "el_val"):
        u.setdefault(flagga, std[flagga])
    return u


def _fjv_etiketter():
    return {**{k: r["namn"] for k, r in fb().fjarrvarmebanor["banor"].items()},
            "egen": "Eget startvärde och egna periodtakter",
            "kurva": "Egen kurva: startvärde, minskning, form och årtal"}


def _fjv_kurva_val(varme: dict):
    """Egen kurva för fjärrvärmen: startvärde, minskning i procent till slutåret, form och årtal."""
    kv = fjv_kurva(fb(), ss.scen)
    c1, c2 = st.columns(2)
    kv["startvarde"] = c1.number_input("Startvärde 2026 (g CO2e/kWh)", 0.0, 1000.0, float(kv["startvarde"]), 1.0, key=k("fjvk_start"),
                                       help=f"Ortens fjärrvärme 2026. Förifyllt: {param_info('fjv.startvarde')}.")
    former = list(FJV_FORMER)
    form = c2.selectbox("Form", former, index=former.index(kv["form"]), format_func=FJV_FORMER.get, key=k("fjvk_form"),
                        help="Linjär: lika många g per år. Exponentiell: samma procent varje år. Logaritmisk: det mesta av "
                             "minskningen tidigt, sedan långsammare.")
    kv["form"] = giltigt(form, former, "linjar", FJV_FORMER.get)
    hogst = 99.0 if kv["form"] == "exponentiell" else 100.0
    kv["minskning"] = st.slider("Minskning till slutåret (% av startvärdet)", 0.0, hogst, min(float(kv["minskning"]), hogst), 1.0,
                                key=k("fjvk_minsk"), help="Hur mycket lägre faktorn är slutåret än 2026. Exponentiell kan inte nå 100 %.")
    a, b = st.slider("Minskningen sker mellan", BASAR + 1, SLUTAR, (int(kv["start_ar"]), int(kv["slut_ar"])), 1, key=k("fjvk_ar"),
                     help="Startvärdet gäller till och med året före det första året. Efter slutåret ligger faktorn kvar på slutårets nivå.")
    kv["start_ar"], kv["slut_ar"] = int(a), int(max(a, b))
    varme["egen_kurva"] = kv
    varme["startvarde"] = kv["startvarde"]
    utv = Utveckling(fb(), ss.scen)
    ar_ = max(1, kv["slut_ar"] - kv["start_ar"] + 1)
    snitt = ((1 - kv["minskning"] / 100) ** (1 / ar_) - 1) * 100 if kv["minskning"] < 100 else -100.0
    st.caption("g CO₂e/kWh: " + " · ".join(f"{y}: {fmt(kv['startvarde'] * utv.index('fjv', y), 1)}"
                                           for y in sorted({BASAR, kv["start_ar"], 2030, 2040, 2050, kv["slut_ar"]}))
               + f". Motsvarar i snitt {fmt(snitt, 2)} % per år {kv['start_ar']}–{kv['slut_ar']}.")


def _fjv_kurva_tabell():
    """Fjärrvärmens egna kurva per period: årlig förändring i snitt och faktorn vid periodens slut (läses, ändras ovan)."""
    utv = Utveckling(fb(), ss.scen)
    s0 = utv.fjv_kurva["startvarde"]
    rad_takt = {"Fjärrvärme, egen kurva": "Förändring per år (%)"}
    rad_g = {"Fjärrvärme, egen kurva": "Vid periodens slut (g CO2e/kWh)"}
    for (a, b), n in zip(PERIODER, PERIODNAMN):
        i0, i1 = utv.index("fjv", a - 1), utv.index("fjv", b)
        rad_takt[n] = ((i1 / i0) ** (1 / (b - a + 1)) - 1) * 100 if i0 > 0 and i1 > 0 else (-100.0 if i0 > 0 else 0.0)
        rad_g[n] = s0 * i1
    df = pd.DataFrame([rad_takt, rad_g])
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={n: COL.NumberColumn(format="%.2f") for n in PERIODNAMN})
    st.caption("Fjärrvärmens egna kurva per period: genomsnittlig förändring per år och faktorn vid periodens slut. "
               "Ändras under Startvärden 2026.")


def _vilande(u: dict, f: str) -> bool:
    """El-kurvor som inte hör till det valda alternativet visas inte i tabellen."""
    if f == "fjv":
        return fjv_val(fb(), ss.scen) != "egen"
    return f in EL_RAD.values() and f != EL_RAD[el_val({"utveckling": u})]


def _lankad(u: dict, f: str) -> bool:
    return f in KOPPLINGAR and bool(u.get(KOPPLINGAR[f][0]))


def _tabell(grupp: str, u: dict):
    """Redigerbar tabell: en rad per faktor i gruppen, en kolumn per period."""
    meta = _meta()
    faktorer = [f for f in meta.index if meta.loc[f, "grupp"] == grupp and not _lankad(u, f) and not _vilande(u, f)]
    if not faktorer:
        return

    def bas():
        rader = []
        for f in faktorer:
            r = {"Faktor": meta.loc[f, "namn"], "Enhet": meta.loc[f, "enhet"]}
            r.update({n: float(u["takt"][f][i]) for i, n in enumerate(PERIODNAMN)})
            r["Källa"] = kalla_kort(meta.loc[f, "kalla"])
            rader.append(r)
        return pd.DataFrame(rader)
    namn = f"utv_{grupp}" + (f"_{el_val({'utveckling': u})}_{fjv_val(fb(), ss.scen)}" if grupp == "Energi" else "")
    df = editor(namn, bas, hide_index=True, disabled=["Faktor", "Enhet", "Källa"], column_config={
        "Faktor": COL.TextColumn(width="large", pinned=True),
        **{n: COL.NumberColumn(n, min_value=-100.0, max_value=100.0, step=0.01, format="%.2f",
                               help=f"Förändring per år {n}. Negativt värde = minskning.") for n in PERIODNAMN},
    })
    for f, r in zip(faktorer, df.to_dict("records")):
        u["takt"][f] = [float(r[n]) if r[n] is not None and r[n] == r[n] else 0.0 for n in PERIODNAMN]


def _kommentarer(grupp: str, u: dict):
    meta = _meta()
    with st.expander("Källor och motivering för standardvärdena"):
        if grupp == "Energi" and fjv_val(fb(), ss.scen) == "kurva":
            st.markdown("**Fjärrvärme, egen kurva.** Startvärde, minskning, form och årtal är dina val. Förvalen är modellval: "
                        "ortens värde " + param_info("fjv.startvarde") + ", minskning " + param_info("fjv.kurva_minskning") + ".")
        elif grupp == "Energi" and fjv_val(fb(), ss.scen) != "egen":
            st.markdown("**Fjärrvärme.** Uppmätta och beräknade miljövärden för 2025 är startvärden. "
                        "Minskningstakter och CCS-genomslag är scenarioantaganden. " + kalla_text(TABELLKALLOR["fjarrvarmebanor"][1]))
        for f in [f for f in meta.index if meta.loc[f, "grupp"] == grupp and not (f == "fjv" and _vilande(u, f))]:
            r = meta.loc[f]
            st.markdown(f"**{r['namn']}.** {r['kommentar']}  \n<span style='color:{INK2};font-size:13px'>{r['status']} · "
                        f"{kalla_text(r['kalla'])}</span>", unsafe_allow_html=True)


def _aterstall(grupp: str):
    if st.button(f"Återställ standard för {grupp.lower()}", key=k(f"utv_std_{grupp}")):
        std = utveckling_standard(fb())
        u = _u()
        for f in _meta().index:
            if _meta().loc[f, "grupp"] == grupp:
                u["takt"][f] = list(std["takt"][f])
        if grupp == "Byggpåverkan":
            u["anl_foljer_betong"] = True
        if grupp == "Konsumtion och offentlig sektor":
            u["ovrig_foljer_bilprod"] = True
        ny_version(); st.rerun()


def _figur(titel: str, undertitel: str, serier: list[tuple[str, list[int], list[float], str, str]], yt: str, procent: bool = False,
           legend_hoger: bool = False):
    fig = go.Figure()
    for namn, x, y, farg, streck in serier:
        fig.add_scatter(x=x, y=y, name=namn, mode="lines", line=dict(color=farg, width=2, dash=streck),
                        hovertemplate=f"{namn}<br>%{{x}}: %{{y:.{0 if procent else 1}f}}{' %' if procent else ''}<extra></extra>")
    fig.update_layout(
        title=dict(text=f"<b>{titel}</b><br><span style='font-size:12px;color:{INK2}'>{undertitel}</span>", x=0, xanchor="left", font=dict(size=15)),
        font=dict(family="Inter, system-ui, sans-serif", size=12, color=INK), height=380, plot_bgcolor=SURF, paper_bgcolor=SURF,
        margin=dict(l=10, r=10, t=64, b=10), hovermode="x unified", separators=", ",
        legend=FORKLARING | dict(font=dict(size=11)),
    )
    if legend_hoger:
        fig.update_layout(legend=dict(orientation="v", yref="paper", yanchor="top", y=1, x=1.02, xanchor="left"), margin=dict(l=10, r=10, t=64, b=10))
    fig.update_xaxes(showgrid=False, linecolor=AXEL, tickcolor=AXEL, range=[BASAR, SLUTAR])
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=INK2, title=yt, rangemode="tozero")
    return fig


def _diagram(u: dict):
    utv = Utveckling(fb(), ss.scen)
    meta = _meta()
    ar = list(range(BASAR, SLUTAR + 1))
    idx = lambda f: [utv.index(f, y) * 100 for y in ar]  # noqa: E731
    namn = lambda f: meta.loc[f, "namn"]  # noqa: E731

    c1, c2 = st.columns(2)
    with c1:
        serier = [(namn(f), ar, idx(f), *STOMLINJE[f]) for f in STOMLINJE if f != "anl"]
        if not u.get("anl_foljer_betong"):
            serier.append(("Anläggning", ar, idx("anl"), *STOMLINJE["anl"]))
        st.plotly_chart(_figur("Byggpåverkan per stomme", "Index 2026 = 100 · heldragen = BAU, streckad = BÄST · Generisk följer Betong BAU", serier, "Index"),
                        width="stretch", config=CONF)
    with c2:
        kx = Kontext(fb(), ss.scen)
        serier = []
        for v in EL_VAL:
            el_scen = {**ss.scen, "utveckling": {**u, "el_val": v}}
            el_kontext = Kontext(fb(), el_scen)
            etikett = EL_ETIKETT[v] + (" (vald)" if v == utv.el_val else "")
            serier.append(("El, " + etikett, ar, [el_kontext.el(y) for y in ar], *LINJE[EL_RAD[v]]))
        serier.append(("Fjärrvärme · " + _fjv_etiketter()[utv.fjv_val], ar, [kx.fjv(y) for y in ar], *LINJE["fjv"]))
        st.plotly_chart(_figur("Elens och fjärrvärmens klimatfaktor", "g CO2e per kWh", serier, "g CO2e/kWh"), width="stretch", config=CONF)
    c1, c2 = st.columns(2)
    with c1:
        serier = [(namn(f), ar, idx(f), *LINJE[f]) for f in ("bilprod", "forbranning", "bilar_hh", "km_bil")]
        st.plotly_chart(_figur("Mobilitet", "Index 2026 = 100", serier, "Index"), width="stretch", config=CONF)
    with c2:
        mixar = [mix_for_ar(kx, y) for y in ar]
        serier = [("Elbilar", ar, [m["bev"] * 100 for m in mixar], BLA, "solid"),
                  ("Laddhybrider", ar, [m["phev"] * 100 for m in mixar], ORANGE, "solid"),
                  ("Summa laddbara", ar, [(m["bev"] + m["phev"]) * 100 for m in mixar], NEUTRAL, "dash")]
        st.plotly_chart(_figur("Elbilar och laddhybrider", "Andel av personbilarnas körsträcka, %", serier, "%", procent=True),
                        width="stretch", config=CONF)
    serier = [(namn(f), ar, idx(f), *LINJE[f]) for f in ("mat", "ovrig", "flyg", "offentlig")]
    st.plotly_chart(_figur("Konsumtion och offentlig sektor", "Index 2026 = 100", serier, "Index", legend_hoger=True), width="stretch", config=CONF)

    rader = []
    for f in [f for f in meta.index if f == "fjv" or not _vilande(u, f)]:
        if f in PROCENTENHETER:
            m0 = ss.scen["mobilitet"]["mix"].get(f, 0.0)
            rad = {"Faktor": namn(f) + " (% av körsträckan)", "2026": round(m0 * 100, 1)}
            rad.update({str(y): round(mix_for_ar(kx, y)[f] * 100, 1) for y in NYCKELAR})
        else:
            rad = {"Faktor": _fjv_etiketter()[utv.fjv_val] if f == "fjv" else namn(f), "2026": 100.0}
            rad.update({str(y): round(utv.index(f, y) * 100, 1) for y in NYCKELAR})
        rader.append(rad)
    st.markdown("##### Index och andelar vid nyckelår")
    st.dataframe(pd.DataFrame(rader), hide_index=True, width="stretch",
                 column_config={str(y): COL.NumberColumn(format="%.1f") for y in [2026] + NYCKELAR})
    st.caption("Index 2026 = 100. Elbilar och laddhybrider visas som andel av körsträckan i procent.")


def visa():
    st.markdown("Här styr du hur modellens viktigaste emissionsfaktorer utvecklas över tid. Startvärdet gäller **2026**; från **2027** till "
                "**2100** anges en årlig förändring i procent per period, där negativt värde betyder minskning. Värdena är förifyllda med "
                "källa och gäller hela modellen.")
    u = _u()

    st.markdown("##### Startvärden 2026")
    c1, c2, c3 = st.columns(3)
    with c1:
        val = giltigt(u.get("el_val"), list(EL_VAL), "boverket", EL_ETIKETT.get)
        val = giltigt(st.radio("Elens klimatfaktor", list(EL_VAL), index=list(EL_VAL).index(val), format_func=EL_ETIKETT.get,
                               key=k("utv_elval"), help="Boverket: svensk elmix enligt Boverkets klimatdatabas, kurva enligt EU:s "
                               "referensscenario 2020. IEA handelskorrigerad: IEA:s timvärden för den el som används i Sverige, med "
                               "livscykel och nätförluster, kurva enligt IEA. Eget startvärde: ditt värde, kurva enligt Sveriges "
                               "prognos med befintliga styrmedel (WEM). Gäller byggnader, elbilar och solel."),
                      list(EL_VAL), "boverket", EL_ETIKETT.get)
        u["el_val"] = val
        pid = EL_START[val]
        if val == "egen":
            el0 = st.number_input("Eget startvärde (g CO2e/kWh)", 0.0, 1000.0, eget_param(pid), 1.0, key=k("utv_el_egen"),
                                  help=f"Förifyllt: {param_info(pid)}. Följer kurvan för Sveriges WEM-prognos.")
            if abs(el0 - fb().param(pid)) > 1e-9:
                ss.scen.setdefault("parametrar", {})[pid] = el0
            else:
                ss.scen.get("parametrar", {}).pop(pid, None)
        else:
            st.number_input("Startvärde (g CO2e/kWh)", value=float(eget_param(pid)), disabled=True, key=k(f"utv_el_{val}"),
                            help=f"{fb().param_rad(pid)['namn']}: {param_info(pid)}. Välj Eget startvärde för att ange ett annat värde.")
    with c2:
        etiketter = _fjv_etiketter()
        alternativ = list(etiketter)
        tidigare = fjv_val(fb(), ss.scen)
        bana = st.selectbox("Reduktionsbana för fjärrvärme", alternativ, index=alternativ.index(tidigare),
                            format_func=etiketter.get, key=k("utv_fjv_bana"))
        bana = giltigt(bana, alternativ, tidigare, etiketter.get)
        varme = ss.scen["fjarrvarme"]
        if bana != tidigare:
            varme["bana"] = bana
        if bana == "kurva":
            _fjv_kurva_val(varme)
        elif bana == "egen":
            varme["startvarde"] = st.number_input("Ortens fjärrvärme (g CO2e/kWh)", 0.0, 1000.0,
                                                 float(varme["startvarde"]), 1.0, key=k("utv_fjv0"),
                                                 help=f"Förifyllt: {param_info('fjv.startvarde')}. Periodtakterna anges under Energi.")
        else:
            data = fb().fjarrvarmebanor
            st.caption("g CO₂e/kWh levererad värme. " + " · ".join(
                f"{ar}: {fmt(fjv_arsfaktor(data, bana, ar), 1)}" for ar in (BASAR, 2030, 2035, 2050)))
            st.caption("2025 års värde gäller även 2026. Första minskningen sker 2027. Efter 2050 används 2050 års faktor.")
            if data["banor"][bana].get("ccs_ar"):
                st.caption("CCS har halvt genomslag under startåret och fullt genomslag från följande år.")
    c3.caption("Byggpåverkan per byggnadstyp och stomme (nivå 2026) väljs under Indata → Byggnader och visas under Antaganden & scenario → Faktorer och "
               "parametrar. Drivlinemixen 2025 anges under Indata → Mobilitet.")

    st.markdown("#### Byggpåverkan")
    st.caption("Byggskedets klimatpåverkan per stomme, A1–A5. Standard: Tabell A utökad, där BAU följer SBUF 14381 Insteg och BÄST följer "
               "SBUF 14381 Färdplan till 2035, med försiktig extrapolering till 2070. Generisk stomme är Betong BAU och följer dess kurva.")
    u["anl_foljer_betong"] = st.toggle("Anläggning följer betongstommens kurva", value=bool(u["anl_foljer_betong"]), key=k("utv_anl"),
                                       help="Gäller ytor, betong, massor, ledningar, pålning och spont. Engångsvärden räknas som angivna.")
    _tabell("Byggpåverkan", u)
    c1, c2 = st.columns([1, 3])
    with c1:
        _aterstall("Byggpåverkan")
    with c2:
        _kommentarer("Byggpåverkan", u)

    st.markdown("#### Energi")
    st.caption("Elens förändring gäller i hela modellen: byggnadernas el, elbilarnas laddning och solel. Tabellen visar kurvan för det val "
               "som gjorts under Startvärden 2026; källorna för alla tre kurvorna finns under tabellen.")
    _tabell("Energi", u)
    if fjv_val(fb(), ss.scen) == "kurva":
        _fjv_kurva_tabell()
    c1, c2 = st.columns([1, 3])
    with c1:
        _aterstall("Energi")
    with c2:
        _kommentarer("Energi", u)

    st.markdown("#### Mobilitet")
    st.caption("Bilproduktionens klimatavtryck följer den globala elens klimatfaktor. Elbilar och laddhybrider ökar i **procentenheter** "
               "av körsträckan per år, tillsammans högst 100 %; övriga drivlinor minskar i proportion. Standardtakterna är personbilarnas "
               "gemensamma bana (samma i alla Road2Zero-modeller och Malmö kolkarta): elbilarnas takt är satt så att bränslet per fordonskm "
               "följer Naturvårdsverkets scenario med beslutade styrmedel (" + kalla_text("NV_KR2026_T4") + ") till 2050, och laddhybriderna "
               "fasas ut till 2050 (" + kalla_text("MORFELDT2021") + ").")
    _tabell("Mobilitet", u)
    c1, c2 = st.columns([1, 3])
    with c1:
        _aterstall("Mobilitet")
    with c2:
        _kommentarer("Mobilitet", u)

    st.markdown("#### Konsumtion och offentlig sektor")
    u["ovrig_foljer_bilprod"] = st.toggle("Övrig konsumtion följer bilproduktionens kurva (globalt elsnitt)", value=bool(u["ovrig_foljer_bilprod"]),
                                          key=k("utv_ovr"))
    _tabell("Konsumtion och offentlig sektor", u)
    c1, c2 = st.columns([1, 3])
    with c1:
        _aterstall("Konsumtion och offentlig sektor")
    with c2:
        _kommentarer("Konsumtion och offentlig sektor", u)

    st.markdown("#### Resulterande utveckling")
    senare(lambda res: _diagram(_u()))
