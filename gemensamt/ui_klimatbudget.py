"""Klimatbudget: den exploaterade ytans mark och trafik mot de nya invånarnas budget (som Malmö kolkarta), projektets
budget och Malmö kolkartas originalvy."""
import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from road2zero import omradesbudget
from road2zero.konstanter import KATEGORI_NAMN
from road2zero.scenario import till_json

from . import diagram, malmo_budget
from .common import BTA_KATEGORIER, _berakna, fb, fmt, giltigt, i_enhet, k, kalla_text, senare, ss
from .varumarke import kpi, kpi_rad

VYER = {"yta": "Exploaterad yta: valda kategorier", "projekt": "Hela projektet", "kolkarta": "Malmö kolkarta (originalvy)"}
KALLOR = {"weber": "Weber m.fl. (2026)", "forster": "Forster m.fl. (2026)"}
TEMP = ["1,5", "1,6", "1,7", "1,8", "1,9", "2,0"]
OMRADEN = {"Malmö": "Malmö", "Skåne": "Skåne", "Sverige": "Sverige", "egna": "Egna andelar"}
OMRADEN_STD = ["Malmö", "Skåne", "Sverige"]
POST = {"Byggnad": "Investeringar × nybyggnad", "Energi": "Boende", "Anläggning": "Investeringar × anläggningar, nybyggnad",
        "Förändrad markanvändning": "Investeringar × nybyggnad", "Mobilitet och transport": "Transport utan flyg",
        "Flygresor": "Flyg", "Matkonsumtion": "Livsmedel", "Övrig konsumtion": "Hushållens övriga konsumtion",
        "Offentliga investeringar": "Offentlig konsumtion", "Negativa utsläpp": "Ingen budget (räknas av)"}


def _scenarier() -> dict[str, dict]:
    """Namn → indata: alla tre i CityScenario, annars det aktiva projektet."""
    if "scenarier" in ss:
        return dict(ss.scenarier)
    return {"": ss.scen}


def _farg(namn: str) -> str | None:
    try:
        from cityscenario.scenarier import FARG
        return FARG.get(namn)
    except ImportError:
        return None


def _val_yta():
    """Budgetvalen för ytan. I CityScenario gäller de alla tre scenarierna, så att de jämförs på samma budget."""
    v = omradesbudget.val(ss.scen)
    c1, c2, c3, c4 = st.columns([1.1, 0.9, 1.2, 1.2])
    kalla = c1.radio("Budgetkälla", list(KALLOR), format_func=KALLOR.get, key=k("yta/kalla"),
                     index=list(KALLOR).index(v["kalla"]), help="Weber m.fl.: budgeten beror på hur mycket metanutsläppen minskar. "
                     "Forster m.fl.: IPCC-liknande metanminskning, valbar sannolikhet.")
    v["kalla"] = giltigt(kalla, list(KALLOR), "weber", KALLOR.get)
    v["temperatur"] = giltigt(c2.selectbox("Temperaturgräns (°C)", TEMP, index=TEMP.index(v["temperatur"]), key=k("yta/T")), TEMP, "1,7")
    if v["kalla"] == "weber":
        m0 = v["metan"] if v["metan"] is not None else fb().param("budget.weber_metan")
        v["metan"] = float(c3.slider("Metan 2050 jämfört med 2020 (−%)", 0, 50, int(m0), 1, key=k("yta/metan")))
    else:
        v["sannolikhet"] = int(c3.select_slider("Sannolikhet (%)", [10, 17, 33, 50, 67, 83, 90], value=int(v["sannolikhet"]),
                                                key=k("yta/p")))
    v["slutar"] = int(c4.slider("Till och med år", 2030, 2100, int(v["slutar"]), 1, key=k("yta/slut")))
    c1, c2 = st.columns([1, 2.2])
    omr = giltigt(c1.radio("Standardandelar för", list(OMRADEN_STD), horizontal=True, index=list(OMRADEN_STD).index(v["omrade"])
                           if v["omrade"] in OMRADEN_STD else 0, key=k("yta/omr"),
                           help="Kategoriernas andel av konsumtionsutsläppen i Konsumtionskompassen för Malmö, Skåne eller Sverige."),
                  list(OMRADEN_STD), "Malmö")
    v["omrade"] = omr
    alla = [x for x in KATEGORI_NAMN]
    valda = c2.multiselect("Klimatkategorier i budgeten", alla, default=[x for x in v["kategorier"] if x in alla], key=k("yta/kat"),
                           help="Utsläppen i de valda kategorierna jämförs med summan av deras andelar av budgeten. Standard som "
                                "Malmö kolkarta: Förändrad markanvändning och Mobilitet och transport.")
    v["kategorier"] = [x for x in alla if x in valda]
    for gammal, kat in (("andel_trafik", "Mobilitet och transport"), ("andel_mark", "Förändrad markanvändning")):
        if v.get(gammal) is not None:              # äldre sparade egna andelar
            v["andelar"].setdefault(kat, v[gammal])
        v[gammal] = None
    if v["kategorier"]:
        std = omradesbudget.andelar(fb(), omr)["kategori"]
        ber = omradesbudget.andel_per_kategori(fb(), {**v, "andelar": {}})
        akt = omradesbudget.andel_per_kategori(fb(), v)
        df = pd.DataFrame([{"Klimatkategori": x, "Standard (%)": round(ber[x] * 100, 2), "Andel (%)": round(akt[x] * 100, 2),
                            "Post i fotavtrycket": POST.get(x, "")} for x in v["kategorier"]])
        ny = st.data_editor(df, hide_index=True, width="stretch", key=k("yta/andelar/" + omr + "/" + "|".join(v["kategorier"])),
                            disabled=["Klimatkategori", "Standard (%)", "Post i fotavtrycket"], column_config={
                                "Andel (%)": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, step=0.01, format="%.2f",
                                                                           help="Kategorins andel av de nya invånarnas budget. "
                                                                                "Ändra för att ange en egen andel."),
                                "Standard (%)": st.column_config.NumberColumn(format="%.2f")})
        v["andelar"] = {r["Klimatkategori"]: float(r["Andel (%)"]) for _, r in ny.iterrows()
                        if pd.notna(r["Andel (%)"]) and abs(float(r["Andel (%)"]) - r["Standard (%)"]) > 0.005}
        summa = sum(omradesbudget.andel_per_kategori(fb(), v).values())
        st.caption(f"Valda kategorier får tillsammans {fmt(summa * 100, 1)} % av de nya invånarnas budget. Byggnad och Förändrad "
                   "markanvändning delar nybyggnationens post och får halva var när båda väljs.")
    else:
        st.warning("Välj minst en klimatkategori.")
    for scen in _scenarier().values():
        scen.setdefault("budget", {})["yta"] = dict(v)


def _ggr(x: float) -> str:
    return "∞" if x == float("inf") else fmt(x, 1)


def _per(o: dict, t: float, kat: str | None = None) -> str:
    """Summan per invånare vid full utbyggnad och per m² BTA. Byggnad och Energi redovisas bara per m² BTA och ingår inte i
    summan per invånare."""
    r = o["_res"]
    pm = i_enhet(r, t, "m2")
    m2 = f"{fmt(pm) if pm is not None else '–'} kg per m² BTA"
    if kat in BTA_KATEGORIER:
        return m2
    if kat is None:
        t = t - sum(x["utslapp_t"] for c, x in o.get("kategorier", {}).items() if c in BTA_KATEGORIER)
    pi = i_enhet(r, t, "inv")
    return f"{fmt(pi, 2) if pi is not None else '–'} t per invånare" + (" utan byggnad och energi" if kat is None else "") + " · " + m2


def ytbudget(_res=None):
    """Kort, diagram och tabell för ytans mark och trafik mot budgeten, per scenario."""
    utfall = {}
    for namn, scen in _scenarier().items():
        if not (scen.get("mark", {}).get("karta", {}).get("ytor") or scen.get("byggnader")):
            continue
        r_ = _berakna(till_json(scen))
        utfall[namn] = (scen, omradesbudget.berakna(r_, fb()) | {"_res": r_})
    if not utfall:
        st.info("Inget scenario har byggnader eller exploaterade ytor ännu. Läs in en CRB-fil i scenariots ruta i sidopanelen.")
        return
    o0 = next(iter(utfall.values()))[1]
    for namn, (scen, o) in utfall.items():
        rubrik = (f"Scenario {namn} · " if namn else "") + scen["projekt"]["namn"]
        st.markdown(f"##### {rubrik}")
        kvar = o["budget_t"] - o["utslapp_t"]
        kort = [kpi(f"Valda kategorier mot budgeten t.o.m. {o['slutar']}", _ggr(o["kvot"]), "gånger",
                    f"{fmt(o['utslapp_t'])} t CO₂e mot {fmt(o['budget_t'])} t ({_per(o, o['utslapp_t'])}). " +
                    ("Ryms i budgeten." if o["kvot"] <= 1 else f"Utsläppen måste bli {fmt((1 - 1 / o['kvot']) * 100)} % lägre för att rymmas."),
                    farg=_farg(namn) or ("#1f6a50" if o["kvot"] <= 1 else "#a4442c")),
                kpi("Budgeten förbrukad", str(o["forbrukad"] or "—"), "",
                    "Året då ackumulerade utsläpp passerar hela periodens budget." if o["forbrukad"] else
                    f"Inte till och med {o['slutar']}." + (f" {fmt(kvar / 1000, 1)} kt kvar." if kvar > 0 else ""))]
        for kat, x in o["kategorier"].items():
            g = x["utslapp_t"] / x["budget_t"] if x["budget_t"] > 0 else None
            kort.append(kpi(kat, fmt(x["utslapp_t"]), "t CO₂e",
                            f"<b>{_per(o, x['utslapp_t'], kat)}</b><br>Budget {fmt(x['budget_t'])} t ({fmt(x['andel'] * 100, 1)} %)"
                            + (f", {fmt(g, 1)} gånger" if g is not None else "")
                            + (f", efter avdrag för biomassa {fmt(o['avdrag_t'])} t" if kat == "Förändrad markanvändning" and o["avdrag_t"] else "")))
        for i in range(0, len(kort), 4):
            kpi_rad(kort[i:i + 4], 4)
    fig = go.Figure()
    for namn, (scen, o) in utfall.items():
        t = o["tabell"]
        f = _farg(namn) or diagram.INK
        etikett = f"Scenario {namn}" if namn else scen["projekt"]["namn"]
        fig.add_scatter(x=t["ar"], y=t["utslapp_kum"], name=f"{etikett}: utsläpp", line=dict(color=f, width=2.6),
                        hovertemplate="%{x}: %{y:,.0f} t CO₂e<extra></extra>")
        fig.add_scatter(x=t["ar"], y=t["budget_kum"], name=f"{etikett}: budget", line=dict(color=f, width=1.6, dash="dot"),
                        hovertemplate="%{x}: %{y:,.0f} t CO₂e<extra></extra>")
    diagram.layout(fig, "Ackumulerat: valda kategorier mot budgeten",
                   f"{o0['kalla']}. Budget = nya invånare × budget per person × summan av kategoriernas andelar.", hojd=430)
    st.plotly_chart(fig, width="stretch", config=diagram.CONF)
    with st.expander("År för år"):
        for namn, (scen, o) in utfall.items():
            tab = o["tabell"]
            kol = ["ar", "invanare", "per_person_t"] + [c for c in tab.columns if c.startswith(("utslapp|", "budget|"))] + ["utslapp_kum", "budget_kum"]
            namn_kol = {"ar": "År", "invanare": "Invånare", "per_person_t": "Budget per person (t)",
                        "utslapp_kum": "Utsläpp ackumulerat (t)", "budget_kum": "Budget ackumulerad (t)"}
            namn_kol |= {c: f"{c.split('|')[1]} (t)" for c in kol if c.startswith("utslapp|")}
            namn_kol |= {c: f"Budget {c.split('|')[1].lower()} (t)" for c in kol if c.startswith("budget|")}
            t = tab[kol].rename(columns=namn_kol)
            if namn:
                st.markdown(f"**Scenario {namn}**")
            st.dataframe(t, hide_index=True, width="stretch",
                         column_config={c: st.column_config.NumberColumn(format="localized") for c in t.columns if c != "År"})
    st.caption(f"Global budget {fmt(o0['global_gt'])} Gt CO₂ från 2026 ({o0['kalla']}; {o0['bana'].lower()}). Budget per person och år "
               f"som i resten av Road2Zero ({kalla_text('FORSTER2026')}, {kalla_text('UNWPP2024')}), med påslag för andra växthusgaser. "
               f"Andelarna är kategoriernas del av konsumtionsutsläppen ({kalla_text('KK2022')}, {kalla_text('SEI2026')}): Energi = boende, "
               "Mobilitet och transport = hushållens transport utan flyg, Flygresor = flyg, Matkonsumtion = livsmedel, Övrig konsumtion = "
               "hushållens övriga konsumtion, Offentliga investeringar = offentlig konsumtion, Byggnad och Förändrad markanvändning = "
               "nybyggnationens del av investeringarna (delas lika när båda väljs), Anläggning = anläggningarnas del. De nya invånarna får budget först när de flyttar in; utsläpp före 2026 "
               "räknas men ger ingen budget. Weber m.fl. står bara i en figur; tolkningen (linjärt i metanminskningen och temperaturen) "
               f"är densamma som i Malmö kolkarta ({kalla_text('WEBER2026')}).")


def visa(fore=None):
    if not st.session_state.get("_r2z_flikar"):     # med flikar överst står rubriken redan i bannern
        st.header("Klimatbudget")
    vy = st.radio("Underlag", list(VYER), format_func=VYER.get, horizontal=True, key="budget_vy")
    vy = giltigt(vy, list(VYER), "yta", VYER.get)
    if vy == "yta":
        if fore:
            fore()
        st.caption("Som Malmö kolkarta: utsläppen i de valda klimatkategorierna jämförs med den del av de nya invånarnas "
                   "klimatbudget som kategorierna får. Standard är förändrad markanvändning och de nya hushållens bilar.")
        _val_yta()
        senare(ytbudget)
        return
    if vy == "projekt":
        if fore:
            fore()
        st.subheader(ss.scen["projekt"]["namn"])
        senare(projektbudget)
        return


    st.caption("Malmös geografiska budget för mark och vägtrafik bygger på ÖP 2023 och Vägvis. "
               "I Aktivt projekt visas budgeten för dina inlästa eller redigerade projektuppgifter.")
    if "malmo_budget_html" not in ss:
        mapp = os.getenv("R2Z_MALMO_KOLKARTA")
        try:
            if mapp:
                ss.malmo_budget_html = malmo_budget.fran_mapp(mapp)
            else:
                fil = st.file_uploader("Öppna Malmö kolkartas ZIP-fil", type=["zip"], key="malmo_budget_zip",
                                       help="Använd modellarkivet med Klimatbudget 4.20. Underlaget används i din session.")
                if fil is None:
                    return
                ss.malmo_budget_html = malmo_budget.fran_zip(fil.getvalue())
        except (OSError, ValueError, KeyError) as e:
            st.error(f"Malmös budgetunderlag kunde inte öppnas. {e}")
            return
    if hasattr(st, "iframe"):
        st.iframe(ss.malmo_budget_html, height=10600)
    else:
        import streamlit.components.v1 as components
        components.html(ss.malmo_budget_html, height=10600, scrolling=True)


def projektbudget(res):
    b = res.budget
    n = int(ss.scen["budget"]["niva"])
    st.caption(f"Nivå {n} · {ss.scen['budget']['temperatur']} °C · {ss.scen['budget']['sannolikhet']} % sannolikhet. "
               "Budgeten tilldelas efter antalet boende varje år. Budgetvalen ändras under Indata.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Projektets budget", f"{fmt(b['stadsdel_t'])} t CO₂e")
    c2.metric("Ackumulerade nettoutsläpp", f"{fmt(res.netto(n))} t CO₂e")
    c3.metric("Hela periodens budget förbrukad", str(b["slutar"][n] or "Inte under perioden"))
    tab = b["tabell"].set_index("ar")[["budget_kum_t", f"netto_kum_niva{n}"]].copy()
    tab.columns = ["Tilldelad budget", "Nettoutsläpp"]
    st.line_chart(tab, x_label="År", y_label="Ackumulerat (t CO₂e)")
    st.download_button("Hämta årsbudgeten (CSV)", b["tabell"].to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name="projektbudget.csv", mime="text/csv")
