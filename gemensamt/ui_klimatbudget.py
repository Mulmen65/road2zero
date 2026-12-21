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
from .common import (BTA_KATEGORIER, ENHET_KORT, TRE_ENHETER, _berakna, fb, fmt, giltigt, i_enhet, index_for, k, kalla_text,
                     minns, senare, ss, vald)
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
        v["andelar"] = egna_andelar(ny, v["andelar"], akt)
        summa = sum(omradesbudget.andel_per_kategori(fb(), v).values())
        st.caption(f"Valda kategorier får tillsammans {fmt(summa * 100, 1)} % av de nya invånarnas budget. Byggnad och Förändrad "
                   "markanvändning delar nybyggnationens post och får halva var när båda väljs. Anger du en egen andel för "
                   "den ena dras den av från posten, och den andra får det som blir kvar.")
        with st.expander("Hur andelarna räknas: Post i fotavtrycket"):
            st.markdown(_fotavtryck_text(omr))
    else:
        st.warning("Välj minst en klimatkategori.")
    for scen in _scenarier().values():
        scen.setdefault("budget", {})["yta"] = dict(v)


def egna_andelar(ny: pd.DataFrame, fore: dict, visat: dict) -> dict:
    """Egna andelar i procent efter tabellen: en rad som användaren ändrat (skiljer sig från det som visades) blir en egen
    andel, en tidigare egen andel ligger kvar, och en egen andel som är lika med standard tas bort. En kategori som bara
    följer med när en delad post ändras (Förändrad markanvändning får resten när Byggnad ändras) blir inte egen."""
    ut = {}
    for _, r in ny.iterrows():
        x, a = r["Klimatkategori"], r["Andel (%)"]
        if pd.isna(a):
            continue
        a = float(a)
        if abs(a - round(visat[x] * 100, 2)) > 0.005:
            ut[x] = a
        elif fore.get(x) not in (None, ""):
            ut[x] = float(fore[x])
        else:
            continue
        if abs(ut[x] - r["Standard (%)"]) <= 0.005:
            del ut[x]
    return ut


def _fotavtryck_text(omr: str) -> str:
    """Förklaring av kolumnen Post i fotavtrycket med siffrorna för det valda området."""
    d = pd.read_csv(omradesbudget.DATA / "budgetandelar.csv", sep=";").set_index("omrade").loc[omr]
    tot = d["hushall_kg"] + d["offentlig_kg"] + d["investeringar_kg"]
    n = omradesbudget.nybyggnadsandel(fb())
    ny = d["investeringar_kg"] * n / tot
    return (
        f"Varje invånare får lika stor del av den globala budgeten. Den delen fördelas på klimatkategorierna i samma proportion som "
        f"kategoriernas del av en invånares konsumtionsbaserade klimatavtryck ({omr}, {int(d['ar'])}). Avtrycket har tre delar:\n\n"
        f"- **Hushållens konsumtion** {fmt(d['hushall_kg'])} kg per person och år: boende (= Energi) {fmt(d['boende_kg'])}, transport "
        f"{fmt(d['transport_kg'])} varav flyg {fmt(d['flyg_kg'])}, livsmedel {fmt(d['livsmedel_kg'])} och övrigt.\n"
        f"- **Offentlig konsumtion** {fmt(d['offentlig_kg'])} kg (skola, vård, förvaltning).\n"
        f"- **Investeringar** {fmt(d['investeringar_kg'])} kg: fasta bruttoinvesteringar i nationalräkenskaperna, det vill säga nya "
        f"byggnader, anläggningar, maskiner och fordon, fördelade per invånare.\n\n"
        f"Summan är {fmt(tot)} kg per person och år. Nya byggnader köps inte av hushållen som konsumtion utan räknas som "
        f"investeringar, oavsett vem som bygger. Därför får **Byggnad** och **Förändrad markanvändning** sin budget ur "
        f"investeringarna, men bara den del som är nybyggnation av bostäder och lokaler: {fmt(n * 100, 1)} % av investeringarnas utsläpp "
        f"(byggprodukternas del av investeringarna, {kalla_kort_text('SCB2026MI')}, × bostäder och lokaler av bygginvesteringarna, "
        f"{kalla_kort_text('BYGGF2025')}, × nybyggnad av ny- och ombyggnad, {kalla_kort_text('NVBOV2019')}). "
        f"Andelen blir {fmt(d['investeringar_kg'])} × {fmt(n * 100, 1)} % / {fmt(tot)} = {fmt(ny * 100, 2)} %, och när båda kategorierna "
        f"väljs får de hälften var ({fmt(ny * 50, 2)} %). Anges en egen andel för den ena dras den av, och den andra får resten av posten. **Anläggning** får på samma sätt anläggningarnas del av nybyggnationen. "
        f"Mobilitet och transport får transport utan flyg: ({fmt(d['transport_kg'])} − {fmt(d['flyg_kg'])}) / {fmt(tot)} = "
        f"{fmt((d['transport_kg'] - d['flyg_kg']) / tot * 100, 2)} %."
    )


def kalla_kort_text(kid: str) -> str:
    from .common import kalla_kort
    return kalla_kort(kid)


def _ggr(x: float) -> str:
    return "∞" if x == float("inf") else fmt(x, 1)


DEC = {"t": 0, "inv": 2, "inv_ar": 2, "m2": 0}


def _per(o: dict, t: float, kat: str | None = None) -> str:
    """Summan per invånare vid full utbyggnad och per m² BTA. I Klimatbudget ingår alla kategorier per invånare (0.27.1)."""
    r = o["_res"]
    pm = i_enhet(r, t, "m2")
    m2 = f"{fmt(pm) if pm is not None else '–'} kg per m² BTA"
    pi = i_enhet(r, t, "inv")
    return f"{fmt(pi, 2) if pi is not None else '–'} t per invånare · " + m2


def _delare(o: dict, enhet: str) -> float | None:
    """Delare från t CO₂e till enheten för budgetperioden. Per invånare och år: personår till och med budgetens slutår."""
    if enhet == "inv_ar":
        n = float(o["tabell"]["invanare"].sum()) if len(o["tabell"]) else 0.0
        return n or None
    if enhet == "t":
        return 1.0
    from .common import delare
    return delare(o["_res"], enhet)


def _med(o: dict, enhet: str) -> list[str]:
    """Kategorierna som räknas i summan i enheten: alla valda, i alla enheter (0.27.1)."""
    return list(o["kategorier"])


def i_vald_enhet(o: dict, enhet: str) -> dict:
    """Ytans utsläpp och budget i vald enhet: summor över budgetperioden, per kategori och serier för diagrammet.
    t, per invånare och per m² BTA ackumulerat; per invånare och år år för år (årets utsläpp och budget delat med årets invånare).
    Alla valda kategorier ingår i alla enheter, även Byggnad och Energi per invånare."""
    tab = o["tabell"]
    med = _med(o, enhet)
    d = _delare(o, enhet)
    dm2 = _delare(o, "m2")
    ut = {"enhet": enhet, "kategorier": med, "saknas": d is None}
    if d is None:
        return ut
    ut["utslapp"] = sum(o["kategorier"][c]["utslapp_t"] for c in med) / d
    ut["budget"] = sum(o["kategorier"][c]["budget_t"] for c in med) / d
    ut["per_kategori"] = {}
    for c, x in o["kategorier"].items():
        if c in med:
            ut["per_kategori"][c] = (x["utslapp_t"] / d, x["budget_t"] / d, enhet)
        elif dm2:
            ut["per_kategori"][c] = (x["utslapp_t"] / dm2, x["budget_t"] / dm2, "m2")
    u = sum((tab[f"utslapp|{c}"] for c in med), 0 * tab["ar"])
    b = sum((tab[f"budget|{c}"] for c in med), 0 * tab["ar"])
    if enhet == "inv_ar":
        inv = tab["invanare"].where(tab["invanare"] > 0)
        ut["serie"] = (tab["ar"], u / inv, b / inv)
    else:
        ut["serie"] = (tab["ar"], u.cumsum() / d, b.cumsum() / d)
    ut["kvar"] = (tab["ar"], (float(b.sum()) - u.cumsum()) / d)     # hela periodens budget minus ackumulerade utsläpp
    ut["alla"] = {}
    r = o["_res"]
    slut = o["slutar"] or max(r.ar())
    per = r.lang[r.lang["ar"] <= slut].groupby("kategori")["t"].sum()
    for c in KATEGORI_NAMN:
        t = float(per.get(c, 0.0))
        ut["alla"][c] = (t, t / d, enhet)
    return ut


def _scenarier_som_visas(utfall: dict) -> list[str]:
    """Kryssrutor för vilka scenarier som visas (CityScenario). Etiketten får ändras: valet sparas som sant eller falskt."""
    if list(utfall) == [""]:
        return [""]
    st.markdown("**Scenarier som visas**")
    kol = st.columns(len(utfall))
    valda = [n for c, (n, (scen, _)) in zip(kol, utfall.items())
             if minns(f"kb_visa_{n}", c.checkbox(f"Scenario {n} · {scen['projekt']['namn']}", value=bool(vald(f"kb_visa_{n}", True)),
                                                key=k(f"kb_visa_{n}")))]
    return valda


def ytbudget(_res=None):
    """Kort, diagram och tabell för ytans valda kategorier mot budgeten, per scenario, i vald enhet."""
    utfall = {}
    for namn, scen in _scenarier().items():
        if not (scen.get("mark", {}).get("karta", {}).get("ytor") or scen.get("byggnader")):
            continue
        r_ = _berakna(till_json(scen))
        utfall[namn] = (scen, omradesbudget.berakna(r_, fb()) | {"_res": r_})
    if not utfall:
        st.info("Inget scenario har byggnader eller exploaterade ytor ännu. Läs in en CRB-fil i scenariots ruta i sidopanelen.")
        return
    c1, c2 = st.columns([1.4, 2])
    with c1:
        enhet = giltigt(st.radio("Enhet för resultaten", list(TRE_ENHETER), format_func=TRE_ENHETER.get, key=k("kb_enhet"),
                                 index=index_for("kb_enhet", list(TRE_ENHETER), "t"),
                                 help="Hela den exploaterade ytan, per invånare vid full utbyggnad (summa till budgetens slutår), "
                                      "per invånare och år (summan delad med personår; diagrammet år för år) eller per m² BTA. "
                                      "Samma val som i Jämförelse."),
                        list(TRE_ENHETER), "t")
        minns("kb_enhet", enhet)
    with c2:
        valda = _scenarier_som_visas(utfall)
    if enhet != "t":
        st.caption("I Klimatbudget ingår alla klimatkategorier, även Byggnad och Energi, i den valda enheten. Byggnad och Energi "
                   "visar också kg per m² BTA. Antalet gånger budgeten beror inte på enheten.")
    utfall = {n: v for n, v in utfall.items() if n in valda}
    if not utfall:
        st.info("Välj minst ett scenario att visa.")
        return
    o0 = next(iter(utfall.values()))[1]
    kvoter = [o["kvot"] for _, o in utfall.values()]
    netto = [o["_res"].netto(3) for _, o in utfall.values()]
    if (len(utfall) > 1 and max(kvoter) - min(kvoter) <= 0.005 * max(abs(x) for x in kvoter)
            and max(netto) - min(netto) > 0.01 * max(abs(x) for x in netto)):
        st.info("Scenarierna får samma antal gånger budgeten, fast deras totala utsläpp skiljer sig. Kvoten gäller bara de valda "
                "klimatkategorierna (" + ", ".join(o0["kategorier"]) + "); skillnaden ligger i kategorier som inte är valda, till exempel "
                "Energi. Lägg till dem under Klimatkategorier i budgeten för att se skillnaden här. Korten nedan visar alla kategorier.")
    dec = DEC[enhet]
    ek = ENHET_KORT[enhet]
    vald = {n: i_vald_enhet(o, enhet) for n, (_, o) in utfall.items()}
    for namn, (scen, o) in utfall.items():
        e = vald[namn]
        rubrik = (f"Scenario {namn} · " if namn else "") + scen["projekt"]["namn"]
        st.markdown(f"##### {rubrik}")
        kvar = o["budget_t"] - o["utslapp_t"]
        if e["saknas"]:
            jmf = f"{fmt(o['utslapp_t'])} t CO₂e mot {fmt(o['budget_t'])} t (underlag för {TRE_ENHETER[enhet]} saknas)"
        elif enhet == "t":
            jmf = f"{fmt(o['utslapp_t'])} t CO₂e mot {fmt(o['budget_t'])} t ({_per(o, o['utslapp_t'])})"
        else:
            jmf = (f"{fmt(e['utslapp'], dec)} mot {fmt(e['budget'], dec)} {ek.rstrip('.')}" +
                   "")
        kort = [kpi(f"Valda kategorier mot budgeten t.o.m. {o['slutar']}", _ggr(o["kvot"]), "gånger",
                    jmf + ". " +
                    ("Ryms i budgeten." if o["kvot"] <= 1 else f"Utsläppen måste bli {fmt((1 - 1 / o['kvot']) * 100)} % lägre för att rymmas."),
                    farg=_farg(namn) or ("#365d3c" if o["kvot"] <= 1 else "#89493d")),
                kpi("Budgeten förbrukad", str(o["forbrukad"] or "—"), "",
                    "Året då ackumulerade utsläpp passerar hela periodens budget." if o["forbrukad"] else
                    f"Inte till och med {o['slutar']}." + (f" {fmt(kvar / 1000, 1)} kt kvar." if kvar > 0 else ""))]
        kpi_rad(kort, 4)
        st.caption(f"Alla klimatkategorier t.o.m. {o['slutar']}, {TRE_ENHETER[enhet]}" +
                   ". Kategorierna i budgeten visar sin budget.")
        kort = []
        for kat in KATEGORI_NAMN:
            if e["saknas"]:
                lg = o["_res"].lang
                t, v, ke = float(lg[(lg["kategori"] == kat) & (lg["ar"] <= (o["slutar"] or 9999))]["t"].sum()), None, "t"
            else:
                t, v, ke = e["alla"][kat]
            varde = fmt(v, DEC[ke]) if v is not None else fmt(t)
            enh = ENHET_KORT[ke] if v is not None else "t"
            text = f"<b>{fmt(t)} t CO₂e</b>" if ke != "t" or v is None else ""
            if kat in BTA_KATEGORIER and ke not in ("m2",):
                pm = i_enhet(o["_res"], t, "m2")
                if pm is not None:
                    text += ("<br>" if text else "") + f"{fmt(pm)} kg/m² BTA"
            x = o["kategorier"].get(kat)
            if x is not None:
                g = x["utslapp_t"] / x["budget_t"] if x["budget_t"] > 0 else None
                db = (x["budget_t"] / (t / v)) if v not in (None, 0) and t else None
                if ke == "t":
                    db = x["budget_t"]
                text += ("<br>" if text else "") + (f"Budget {fmt(db, DEC[ke])} {ENHET_KORT[ke]}" if db is not None else
                                                    f"Budget {fmt(x['budget_t'])} t") + f" ({fmt(x['andel'] * 100, 1)} %)" + \
                    (f", {fmt(g, 1)} gånger" if g is not None else "") + \
                    (f", efter avdrag för biomassa {fmt(o['avdrag_t'])} t" if kat == "Förändrad markanvändning" and o["avdrag_t"] else "")
            else:
                text += ("<br>" if text else "") + "Ingår inte i budgeten"
            kort.append(kpi(kat, varde, enh, text, farg=_farg(namn) if x is not None else None))
        for i in range(0, len(kort), 5):
            kpi_rad(kort[i:i + 5], 5)
    fig = go.Figure()
    for namn, (scen, o) in utfall.items():
        e = vald[namn]
        if e["saknas"] or not e["kategorier"]:
            continue
        x, kvar = e["kvar"]
        f = _farg(namn) or diagram.INK
        etikett = f"Scenario {namn}" if namn else scen["projekt"]["namn"]
        fig.add_bar(x=x, y=kvar, name=etikett, marker=dict(color=f, pattern=dict(shape=["/" if v < 0 else "" for v in kvar],
                                                                                    fgcolor="white", solidity=0.35, fillmode="overlay")),
                    hovertemplate=f"{etikett} %{{x}}: %{{y:,.{dec + 1 if dec else 0}f}} {ek} kvar<extra></extra>")
    if fig.data:
        under = (f"Hela periodens budget minus ackumulerade utsläpp, valda kategorier, {TRE_ENHETER[enhet]}" +
                 f".<br>Under noll (randiga staplar) är budgeten förbrukad. {o0['kalla']}.")
        diagram.layout(fig, "Kvar av budgeten år för år", under, hojd=430)
        fig.update_layout(barmode="group", bargap=0.15, margin=dict(t=100))
        fig.update_yaxes(title=TRE_ENHETER[enhet] + " kvar", tickformat=",.2f" if dec == 2 else ",.0f")
        st.plotly_chart(fig, width="stretch", config=diagram.CONF)
    with st.expander("År för år (t CO₂e)"):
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
               "nybyggnationens del av investeringarna (delas lika när båda väljs; en egen andel för den ena dras av och den andra får resten), Anläggning = anläggningarnas del. De nya invånarna får budget först när de flyttar in; utsläpp före 2026 "
               "räknas men ger ingen budget. Weber m.fl. står bara i en figur; tolkningen (linjärt i metanminskningen och temperaturen) "
               f"är densamma som i Malmö kolkarta ({kalla_text('WEBER2026')}).")


def visa(fore=None):
    if not st.session_state.get("_r2z_flikar"):     # med flikar överst står rubriken redan i bannern
        st.header("Klimatbudget")
    vy = st.radio("Underlag", list(VYER), format_func=VYER.get, horizontal=True, key=k("budget_vy"),
                  index=index_for("budget_vy", list(VYER), "yta"))
    vy = minns("budget_vy", giltigt(vy, list(VYER), "yta", VYER.get))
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
