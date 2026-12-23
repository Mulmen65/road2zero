"""Fliken Osäkerhet (0.44.0): Monte Carlo-analys och väsentlighetsanalys för ett valt scenario.

Beräkningen ligger i road2zero/osakerhet.py. Analysen körs när användaren trycker på knappen och sparas i sessionen; period,
nivå, kategorier och enhet kan sedan ändras utan nya körningar. Ändrade standardavvikelser sparas med projektets inställningar."""
from __future__ import annotations

import hashlib
import io
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cityscenario import scenarier
from gemensamt import diagram, varumarke
from gemensamt.common import editor, fb, fmt, giltigt, index_for, k, kalla_kort, minns, ss, vald
from road2zero import osakerhet as osak
from road2zero.engine import berakna
from road2zero.konstanter import FARG, KATEGORI_NAMN, NIVA_INNEHALL, NIVA_NAMN
from road2zero.scenario import till_json

ANTAL = [500, 1000, 1500, 2000, 3000, 5000]
STD_PERIOD = (2027, 2050)
NETTOFARG = diagram.INK
FAKTORFARG, BANFARG = diagram.BLA, diagram.OCKRA          # scenariofärgerna A och B, kontrollerade för färgblindhet
LAGFARG, HOGFARG = diagram.BLA, diagram.OCKRA


# ---------- val ----------
def _scenario() -> str | None:
    namn = scenarier.medtagna()
    if not namn:
        return None
    v = st.radio("Scenario som analyseras", namn, index=namn.index(vald("osak_scen", namn[0])) if vald("osak_scen", namn[0]) in namn else 0,
                 horizontal=True, key=k("osak_scen"), format_func=scenarier.kort,
                 captions=[ss.scenarier[n]["projekt"]["namn"] for n in namn],
                 help="Analysen gäller ett scenario i taget. Välj ett annat och kör analysen igen.")
    return minns("osak_scen", giltigt(v, namn, namn[0], scenarier.kort))


def _urval(scen: dict) -> tuple[int, list[str], tuple[int, int]]:
    c1, c2 = st.columns([1, 3], vertical_alignment="top")
    niva = minns("osak_niva", c1.radio("Utgå från redovisningsnivå", [1, 2, 3], index=index_for("osak_niva", [1, 2, 3], 3),
                                       format_func=NIVA_NAMN.get, key=k("osak_niva"),
                                       help="Nivån förväljer kategorierna. Lägg till eller ta bort kategorier till höger."))
    std = osak.kategorier_for(niva)
    sparad = [c for c in (vald(f"osak_kat_{niva}", None) or std) if c in KATEGORI_NAMN]
    kat = c2.pills("Klimatkategorier i analysen", KATEGORI_NAMN, selection_mode="multi", default=sparad, key=k(f"osak_kat_{niva}")) or []
    kat = minns(f"osak_kat_{niva}", [c for c in KATEGORI_NAMN if c in kat])
    c2.caption(NIVA_INNEHALL[niva] + "." if kat == std else f"Eget urval: {len(kat)} av {len(KATEGORI_NAMN)} kategorier.")
    a0, a1 = int(scen["projekt"]["startar"]), int(scen["projekt"]["slutar"])
    sp = vald("osak_period", list(STD_PERIOD))
    std_p = (min(max(int(sp[0]), a0), a1), max(min(int(sp[1]), a1), a0))
    period = c1.slider("Period", a0, a1, std_p, 1, key=k(f"osak_period_{a0}_{a1}"),
                       help="Utsläppen summeras över de här åren. Per invånare och år delas summan med periodens personår, per "
                            "invånare med antalet invånare vid full utbyggnad.") if a1 > a0 else (a0, a1)
    minns("osak_period", [int(period[0]), int(period[1])])
    return niva, kat, (int(period[0]), int(period[1]))


def _sigma_tabell() -> pd.DataFrame:
    """Tabellen med σ att ändra. Ändringar sparas som avvikelser från faktabiblioteket i inställningarna (osak_egna)."""
    tab = osak.tabell()
    egna = vald("osak_egna", {}) or {}

    def bygg():
        rader = []
        for r in tab.itertuples():
            e = egna.get(r.id) or {}
            rader.append({"id": r.id, "Med": bool(e.get("med", True)), "Grupp": r.grupp,
                          "Typ": "Bana" if r.typ == "bana" else "Faktor", "Namn": r.namn,
                          "Fördelning": e.get("fordelning", r.fordelning), "σ": float(e.get("sigma", r.sigma)),
                          "Enhet för σ": r.enhet, "Status": r.status, "Källa": kalla_kort(r.kalla), "Motivering": r.kommentar})
        return pd.DataFrame(rader)

    df = editor("osak_sigma", bygg, hide_index=True, disabled=["id", "Grupp", "Typ", "Namn", "Enhet för σ", "Status", "Källa", "Motivering"],
                column_config={"id": None,
                               "Med": st.column_config.CheckboxColumn("Med", help="Ta bort bocken för att hålla faktorn fast."),
                               "Fördelning": st.column_config.SelectboxColumn("Fördelning", options=["normal", "lognormal"],
                                                                              help="Normal: 1 + σz med nedre gräns 0. Lognormal passar "
                                                                                   "skeva faktorer och osäkerhet över cirka 30 % (IPCC 2006)."),
                               "σ": st.column_config.NumberColumn("σ", min_value=0.0, max_value=2.0, step=0.01, format="%.2f"),
                               "Motivering": st.column_config.TextColumn("Motivering", width="large")})
    ny = {}
    std = {r.id: r for r in tab.itertuples()}
    for r in df.itertuples():
        e = {}
        if not r.Med:
            e["med"] = False
        if r.Fördelning != std[r.id].fordelning:
            e["fordelning"] = r.Fördelning
        if r.σ is not None and abs(float(r.σ) - float(std[r.id].sigma)) > 1e-12:
            e["sigma"] = float(r.σ)
        if e:
            ny[r.id] = e
    minns("osak_egna", ny)
    return osak.med_egna(tab, ny)


# ---------- körning ----------
def _nyckel(scen_json: str, n: int, fro: int, tab: pd.DataFrame) -> str:
    t = tab[["id", "sigma", "fordelning"]].to_json()
    return hashlib.sha256(f"{scen_json}|{n}|{fro}|{t}".encode()).hexdigest()


def _kor(scen: dict, n: int, fro: int, tab: pd.DataFrame, nyckel: str, namn: str):
    f = fb()
    rad = st.progress(0.0, text="Förbereder …")
    analys = osak.kor(scen, f, n=n, fro=fro, tab=tab,
                      framsteg=lambda i, tot: rad.progress(0.85 * i / tot, text=f"Monte Carlo: körning {i} av {tot}") if i % 25 == 0 or i == tot else None)
    rad.progress(0.88, text="Väsentlighet: emissionsfaktorerna en i taget …")
    torn = osak.tornado(scen, f, tab)
    rad.progress(0.95, text="Väsentlighet: indata ±10 % en i taget …")
    ind = osak.indata(scen, f)
    res = berakna(json.loads(till_json(scen)), f)
    rad.empty()
    ss["osak_res"] = {"nyckel": nyckel, "namn": namn, "analys": analys, "tornado": torn, "indata": ind, "lang": res.lang,
                      "n": n, "fro": fro}


# ---------- diagram ----------
def _radbryt(text: str, bredd: int = 11) -> str:
    """Kategorinamn på flera rader, så att x-axelns etiketter står vågrätt."""
    rader, rad = [], ""
    for ord_ in text.split():
        if rad and len(rad) + 1 + len(ord_) > bredd:
            rader.append(rad); rad = ord_
        else:
            rad = f"{rad} {ord_}".strip()
    return "<br>".join(rader + [rad])


def _jitter(n: int, fro: int) -> np.ndarray:
    return np.random.default_rng(fro + 7).uniform(-0.32, 0.32, n)


def punktdiagram(df: pd.DataFrame, bas: pd.Series, enhet: str, titel: str, fro: int) -> go.Figure:
    """En punkt per körning och kolumn (kategorier och netto), med median, 25:e–75:e percentilen och basvärdet."""
    fig = go.Figure()
    kol = list(df.columns)
    jit = _jitter(len(df), fro)
    for i, c in enumerate(kol):
        farg = NETTOFARG if c == osak.NETTO else FARG.get(c, diagram.SKIFFER)
        fig.add_trace(go.Scattergl(x=i + jit, y=df[c], mode="markers", name="Körning", legendgroup="k", showlegend=i == 0,
                                   marker=dict(size=4, color=diagram.rgba(farg, 0.35), line=dict(width=0)),
                                   hovertemplate=f"{c}<br>%{{y:,.3f}} {enhet}<extra></extra>"))
        q1, med, q3 = df[c].quantile([0.25, 0.5, 0.75])
        # rutan och medianen som former, så att de ligger ovanpå punkterna (WebGL ritas över vanliga spår)
        fig.add_shape(type="rect", x0=i - 0.4, x1=i + 0.4, y0=q1, y1=q3, line=dict(color=diagram.INK, width=1.5),
                      fillcolor="rgba(0,0,0,0)", layer="above")
        fig.add_shape(type="line", x0=i - 0.4, x1=i + 0.4, y0=med, y1=med, line=dict(color=diagram.INK, width=3), layer="above")
    # basvärdet efter alla punkter och i samma lager, så att det syns ovanpå
    fig.add_trace(go.Scattergl(x=list(range(len(kol))), y=[bas[c] for c in kol], mode="markers", name="Basvärde (utan osäkerhet)",
                               marker=dict(symbol="diamond", size=11, color="white", line=dict(color=diagram.VARNING, width=2)),
                               customdata=kol, hovertemplate="%{customdata}: basvärde %{y:,.3f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name="Median", line=dict(color=diagram.INK, width=3)))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name="25:e–75:e percentilen (ruta)",
                             line=dict(color=diagram.INK, width=1.5)))
    diagram.layout(fig, titel, "Varje punkt är en körning. Rutan visar 25:e–75:e percentilen och strecket medianen.", hojd=520, yt=enhet)
    fig.update_xaxes(tickmode="array", tickvals=list(range(len(kol))), ticktext=[_radbryt(c) for c in kol], tickangle=0)
    fig.update_yaxes(tickformat=",.1f")
    return fig


def staplar_andel(v: pd.DataFrame, r2: float, topp: int = 15) -> go.Figure:
    d = v.head(topp).iloc[::-1]
    rest = v.iloc[topp:]["andel"].sum() if len(v) > topp else 0.0
    fig = go.Figure(go.Bar(x=d["andel"], y=d["namn"], orientation="h", marker_color=[BANFARG if t == "bana" else FAKTORFARG for t in d["typ"]],
                           hovertemplate="%{y}<br>%{x:,.1f} % av variansen<extra></extra>", showlegend=False))
    for namn, farg in (("Startvärde (faktor)", FAKTORFARG), ("Förändring över tid (bana)", BANFARG)):
        fig.add_trace(go.Bar(x=[None], y=[None], marker_color=farg, name=namn))
    under = f"Standardiserade regressionskoefficienter i kvadrat, normerade till 100 %. R² = {fmt(r2, 2)}" + \
            (f". Övriga {len(v) - topp} rader: {fmt(rest, 1)} %." if rest else ".")
    diagram.layout(fig, "Emissionsfaktorernas andel av osäkerheten", under, hojd=max(380, 28 * len(d) + 140), yt=None)
    fig.update_xaxes(title="% av variansen i nettot", ticksuffix=" %", showgrid=True, gridcolor=diagram.GRID)
    fig.update_layout(barmode="overlay")
    return fig


def tornado_fig(rader: pd.DataFrame, enhet: str, titel: str, under: str, lag: str, hog: str) -> go.Figure:
    d = rader.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=d["namn"], x=d["lag"], orientation="h", name=lag, marker_color=LAGFARG,
                         hovertemplate="%{y}<br>%{x:+,.3f} " + enhet + "<extra></extra>"))
    fig.add_trace(go.Bar(y=d["namn"], x=d["hog"], orientation="h", name=hog, marker_color=HOGFARG,
                         hovertemplate="%{y}<br>%{x:+,.3f} " + enhet + "<extra></extra>"))
    diagram.layout(fig, titel, under, hojd=max(380, 30 * len(d) + 150), yt=None)
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(title=f"Ändring av nettot, {enhet}", showgrid=True, gridcolor=diagram.GRID, zeroline=True,
                     zerolinecolor=diagram.INK2, tickformat="+,.2f")
    return fig


def pareto_fig(dp: pd.DataFrame, topp: int = 20) -> go.Figure:
    d = dp[dp["t"] > 0].head(topp).iloc[::-1]
    etikett = [f"{r.delpost} ({r.kategori})" for r in d.itertuples()]
    fig = go.Figure(go.Bar(x=d["andel"], y=etikett, orientation="h", showlegend=False,
                           marker_color=[FARG.get(c, diagram.SKIFFER) if v else diagram.rgba(FARG.get(c, diagram.SKIFFER), 0.35)
                                         for c, v in zip(d["kategori"], d["vasentlig"])],
                           customdata=d["kumulativ"],
                           hovertemplate="%{y}<br>%{x:,.1f} % av utsläppen, kumulativt %{customdata:,.1f} %<extra></extra>"))
    n = int(dp["vasentlig"].sum())
    diagram.layout(fig, "Delposternas andel av resultatet",
                   f"{n} delposter står tillsammans för 95 % av de positiva utsläppen (fyllda staplar). Diagrammet visar de {len(d)} största.",
                   hojd=max(400, 26 * len(d) + 140), yt=None)
    fig.update_xaxes(title="% av de positiva utsläppen under perioden", ticksuffix=" %", showgrid=True, gridcolor=diagram.GRID)
    return fig


# ---------- export ----------
def excel(r: dict, per: tuple[int, int], kat: list[str]) -> bytes:
    a = r["analys"]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for e, namn in osak.ENHETER.items():
            df, bas = osak.varden(a, per, kat, e)
            osak.sammanfattning(df, bas).to_excel(w, sheet_name=f"Sammanfattning {e}")
            df.to_excel(w, sheet_name=f"Körningar {e}", index_label="körning")
        z = pd.DataFrame(a.z, columns=a.tab["id"])
        z.to_excel(w, sheet_name="Dragningar (z)", index_label="körning")
        a.tab.drop(columns=["nyckellista"]).to_excel(w, sheet_name="Osäkerheter", index=False)
        osak.delposter(r["lang"], per, kat).to_excel(w, sheet_name="Delposter", index=False)
    return buf.getvalue()


# ---------- fliken ----------
def visa():
    varumarke.sidrubrik(["Road2Zero-CityScenario"], "Osäkerhet", "Ett scenario under osäkerhet.", "Monte Carlo och väsentlighet.",
                        "Emissionsfaktorerna och de viktigaste banorna dras slumpmässigt många gånger. Resultatet visas som en punkt "
                        "per körning med median och kvartiler, och väsentlighetsanalysen visar vilka faktorer och indata som betyder mest.")
    n_scen = _scenario()
    if n_scen is None:
        st.info("Inget scenario har byggnader ännu. Läs in ett scenario i sidopanelen.")
        return
    scen = ss.scen if n_scen == ss.aktiv else ss.scenarier[n_scen]
    niva, kat, per = _urval(scen)
    if not kat:
        st.warning("Välj minst en klimatkategori.")
        return
    with st.expander("Emissionsfaktorer och banor som varieras", expanded=False):
        st.caption("En rad per emissionsfaktor (startvärde 2026) och per bana (förändring över tid). σ för en faktor är den relativa "
                   "standardavvikelsen; σ för en bana är en andel av banans genomsnittliga årliga förändring 2027–2050, så att ±2σ "
                   "spänner från oförändrad till dubbelt så snabb förändring. Kol i mark och biogent kol hålls fasta, liksom alla indata. "
                   "Ändrade värden sparas med projektet (Spara allt).")
        tab = _sigma_tabell()
    c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="bottom")
    n = minns("osak_n", c1.select_slider("Antal körningar", ANTAL, value=vald("osak_n", 1500) if vald("osak_n", 1500) in ANTAL else 1500,
                                         key=k("osak_n"), help="1 500 körningar räcker för att median och kvartiler ska ligga stilla inom "
                                                               "ett par procent. Fler körningar tar längre tid."))
    fro = minns("osak_fro", int(c2.number_input("Frö", 0, 999999, int(vald("osak_fro", 2026)), 1, key=k("osak_fro"),
                                                help="Samma frö ger samma dragningar och samma resultat.")))
    scen_json = till_json(scen)
    nyckel = _nyckel(scen_json, n, fro, tab)
    r = ss.get("osak_res")
    if c3.button("Kör analysen", type="primary", width="stretch", key="osak_kor"):
        _kor(json.loads(scen_json), n, fro, tab, nyckel, n_scen)
        r = ss.get("osak_res")
    if not r:
        st.caption("Tryck på Kör analysen. 1 500 körningar tar ungefär en halv minut.")
        return
    if r["nyckel"] != nyckel:
        st.warning("Resultatet nedan gäller andra indata, ett annat scenario eller andra osäkerheter. Kör analysen igen.")
    a = r["analys"]
    st.markdown(scenarier.markering(r["namn"], f" · {r['n']} körningar, frö {r['fro']}, {per[0]}–{per[1]}"), unsafe_allow_html=True)

    # ---------- resultat i två enheter ----------
    st.markdown("#### Resultat för perioden")
    for e, namn in osak.ENHETER.items():
        df, bas = osak.varden(a, per, kat, e)
        s = osak.sammanfattning(df, bas)
        st.plotly_chart(punktdiagram(df, bas, namn, f"{namn}, {per[0]}–{per[1]}", r["fro"]), config=diagram.CONF, key=f"osak_pd_{e}")
        nt = s.loc[osak.NETTO]
        st.caption(f"Netto: median {fmt(nt['Median'], 2)}, 25:e–75:e percentilen {fmt(nt['P25'], 2)}–{fmt(nt['P75'], 2)}, "
                   f"5:e–95:e {fmt(nt['P5'], 2)}–{fmt(nt['P95'], 2)} {namn}. Basvärde {fmt(nt['Basvärde'], 2)}.")
        visa_tab = s.copy()
        for c in visa_tab.columns:
            visa_tab[c] = [fmt(x, 1 if "koefficient" in c else 3) for x in visa_tab[c]]
        st.dataframe(visa_tab, width="stretch")
    df_ar, _ = osak.varden(a, per, kat, "inv_ar")
    with st.expander("Räcker antalet körningar?"):
        kv = osak.konvergens(df_ar[osak.NETTO])
        fig = go.Figure()
        for c, farg, streck in (("P25", diagram.BLA, "dot"), ("Median", diagram.INK, "solid"), ("P75", diagram.BLA, "dot")):
            fig.add_trace(go.Scatter(x=kv["n"], y=kv[c], name=c.replace("P", "") + (":e percentilen" if c != "Median" else ""),
                                     line=dict(color=farg, dash=streck, width=2)))
        diagram.layout(fig, "Netto efter antal körningar", "Linjerna ska plana ut när antalet körningar växer.", hojd=340,
                       yt=osak.ENHETER["inv_ar"])
        fig.update_yaxes(tickformat=",.2f")
        st.plotly_chart(fig, config=diagram.CONF, key="osak_konv")

    # ---------- väsentlighet ----------
    st.markdown("#### Väsentlighetsanalys")
    ev = minns("osak_venhet", st.radio("Enhet i väsentlighetsanalysen", list(osak.ENHETER), index=index_for("osak_venhet", list(osak.ENHETER), "inv_ar"),
                                       format_func=osak.ENHETER.get, horizontal=True, key=k("osak_venhet")))
    enh = osak.ENHETER[ev]
    df_v, bas_v = osak.varden(a, per, kat, ev)
    v, r2 = osak.varians_andel(a, df_v[osak.NETTO])
    v = v[v["andel"] > 0.05]
    if not v.empty:
        st.plotly_chart(staplar_andel(v, r2), config=diagram.CONF, key="osak_varians")
    b0 = bas_v[osak.NETTO]
    namn = dict(zip(a.tab["id"], a.tab["namn"]))
    rader = []
    for fid, (lag, hog) in r["tornado"].items():
        l = osak.i_enhet(lag, a.invanare, a.ar, per, kat, ev) - b0
        h = osak.i_enhet(hog, a.invanare, a.ar, per, kat, ev) - b0
        if abs(l) + abs(h) > 1e-9:
            rader.append({"namn": namn.get(fid, fid), "lag": l, "hog": h})
    if rader:
        t = pd.DataFrame(rader).assign(bredd=lambda d: (d["hog"] - d["lag"]).abs()).sort_values("bredd", ascending=False).head(15)
        st.plotly_chart(tornado_fig(t, enh, "Emissionsfaktorerna en i taget",
                                    "Varje faktor eller bana vid sin 5:e och 95:e percentil, övriga på basvärdet. För banor betyder hög "
                                    "en långsammare minskning (för elbilarna en snabbare ökning).",
                                    "Vid 5:e percentilen", "Vid 95:e percentilen"), config=diagram.CONF, key="osak_tornado")
    rader, noll = [], []
    for gid, (gnamn, (lag, il), (hog, ih)) in r["indata"].items():
        l = osak.i_enhet(lag, il, a.ar, per, kat, ev) - b0
        h = osak.i_enhet(hog, ih, a.ar, per, kat, ev) - b0
        (rader.append({"namn": gnamn, "lag": l, "hog": h}) if abs(l) + abs(h) > 1e-9 else noll.append(gnamn))
    if rader:
        t = pd.DataFrame(rader).assign(bredd=lambda d: (d["hog"] - d["lag"]).abs()).sort_values("bredd", ascending=False)
        st.plotly_chart(tornado_fig(t, enh, "Indata en i taget", "Varje indata minskat och ökat 10 %, övriga oförändrade. "
                                    "Per invånare ändrar BTA, personer per hushåll och BTA per bostad också antalet invånare.",
                                    "−10 %", "+10 %"), config=diagram.CONF, key="osak_indata")
        if noll:
            st.caption("Påverkar inte resultatet i det här scenariot: " + ", ".join(noll).lower() + ".")
    dp = osak.delposter(r["lang"], per, kat)
    if not dp.empty:
        st.plotly_chart(pareto_fig(dp), config=diagram.CONF, key="osak_pareto")
        with st.expander("Alla delposter"):
            vis = dp.rename(columns={"kategori": "Kategori", "delpost": "Delpost", "t": "t CO₂e", "andel": "Andel (%)",
                                     "kumulativ": "Kumulativt (%)", "vasentlig": "Väsentlig"})
            for c in ("t CO₂e",):
                vis[c] = [fmt(x) for x in vis[c]]
            for c in ("Andel (%)", "Kumulativt (%)"):
                vis[c] = [fmt(x, 1) for x in vis[c]]
            st.dataframe(vis, hide_index=True, width="stretch")
    st.download_button("Ladda ner analysen (Excel)", excel(r, per, kat), file_name=f"osakerhet_{r['namn']}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="osak_excel")
    with st.expander("Så görs analysen"):
        st.markdown(METOD)


METOD = """
**Monte Carlo.** Varje körning drar alla emissionsfaktorer och banor i tabellen ovan med latinsk hyperkub (McKay m.fl. 1979) och
räknar hela scenariot med Road2Zeros motor. Startvärdet för en faktor får en multiplikator med medelvärde 1 och vald relativ
standardavvikelse σ (normal: 1 + σz med nedre gräns 0; lognormal: samma medelvärde och spridning). En faktor som används på flera
ställen, till exempel elens klimatfaktor i byggnader och elbilar, dras en gång. En bana får en avvikelse i årlig takt,
z × σ × banans genomsnittliga förändring 2027–2050, som läggs på alla perioder till 2050 och sedan ligger fast. Faktorerna dras
oberoende av varandra; samvarierar de i verkligheten blir spridningen större.

**Vad hålls fast.** Alla indata (byggnader, invånare, bilar, mark) och allt kol i mark och biogent kol: markkol, biomassa,
förlorad skogstillväxt, stadsträd, biokol och trästommens kolinlagring. De ingår i resultatet med sitt basvärde.

**Enheter.** t CO₂e per invånare och år är periodens summa delad med periodens personår. t CO₂e per invånare är periodens summa
delad med antalet invånare vid full utbyggnad.

**Väsentlighet.** Andelen av variansen räknas med standardiserade regressionskoefficienter (Saltelli m.fl. 2008): nettot
regresseras linjärt på dragningarna, och varje koefficient i kvadrat delas med summan. R² visar hur väl den linjära modellen
förklarar körningarna. Tornadodiagrammen ändrar en sak i taget: en faktor eller bana till sin 5:e och 95:e percentil, eller ett
indata 10 % ned och upp. Delposterna som tillsammans står för 95 % av de positiva utsläppen markeras som väsentliga.

**Medelvärde och basvärde.** Banornas avvikelse växer år för år, så en långsammare minskning höjer resultatet mer än en snabbare
sänker det. Därför ligger medelvärdet och medianen något över basvärdet.
"""
