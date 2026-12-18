"""Flikarna Jämförelse och Rättvis jämförelse i road2zero-scenario."""
from __future__ import annotations

import io
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from road2zero import jamforelse as jm
from road2zero.konstanter import FARG as KATFARG
from road2zero.konstanter import KATEGORI_NAMN, NIVA, NIVA_INNEHALL, NIVA_NAMN
from road2zero.scenario import till_json

from gemensamt.common import (BTA_KATEGORIER, ENHET_KORT, TRE_ENHETER, UTAN_BTA_TEXT, delare, delare_ar, fb, fmt, giltigt, i_enhet,
                              index_for, k, kategorier_i_enhet, minns, vald, netto_i_enhet, niva_forklaring, per_m2_bta, ss, utan_bta)
from cityscenario.scenarier import FARG, etikett, kort, markering, medtagna
from gemensamt.diagram import CONF, INK, INK2, SKIFFER, SURF
from gemensamt.diagram import layout as _layout


@st.cache_data(max_entries=60, show_spinner=False)
def _analys(scen_json: str, lika: bool, livslangd: float, m2: float) -> dict:
    return jm.analys(json.loads(scen_json), fb(), livslangd, m2, lika=lika)


def _fmt_delta(v: float, d: int = 0, enhet: str = "") -> str:
    """Skillnad med tecken. Ett vanligt minustecken först, så att st.metric visar nedåtpil."""
    v = round(v, d)
    s = fmt(abs(v), d)
    return ("+" if v > 0 else "-" if v < 0 else "") + s + enhet


def _tecken(v: float, d: int = 2) -> str:
    """Skillnad med tecken för löptext (typografiskt minustecken)."""
    return ("+" if v > 0 else "") + fmt(v, d)


def _rel(x: float, bas: float) -> str:
    return "–" if not bas else _fmt_delta((x / bas - 1) * 100, 0, " %")


def _saknas(n_med: list[str], krav="byggnader eller anläggningsytor") -> bool:
    if len(n_med) < 2:
        st.info(f"Jämförelsen visas när minst två scenarier har {krav}. Välj scenario överst och lägg in indata, "
                "läs in en fil i scenariots ruta i sidopanelen.")
        return True
    return False


# ---------------------------------------------------------------- Jämförelse
def jamforelse(res: dict):
    med = medtagna()
    if _saknas(med):
        return
    c1, c2, c3 = st.columns([2, 1.4, 1])
    niva = minns("jmf_niva", c1.radio("Redovisningsnivå", [1, 2, 3], index=index_for("jmf_niva", [1, 2, 3], 3), horizontal=True,
                                      format_func=NIVA_NAMN.get, key=k("jmf_niva")))
    enhet = minns("jmf_enhet", giltigt(c2.radio("Enhet i diagram och tabell", list(TRE_ENHETER), format_func=TRE_ENHETER.get,
                                                index=index_for("jmf_enhet", list(TRE_ENHETER), "t"), key=k("jmf_enhet"),
                             help="Hela den exploaterade ytan, per invånare vid full utbyggnad (summa över perioden), per invånare och år (summan delad med personår) eller per m² BTA."),
                    list(TRE_ENHETER), "t"))
    bas = minns("jmf_bas", giltigt(c3.selectbox("Jämför mot", med, index=index_for("jmf_bas", med, med[0]), format_func=kort,
                                                key=k("jmf_bas")), med, med[0], kort))
    st.caption(niva_forklaring() + " Skillnaderna anges mot det valda scenariot; lägre är bättre. " + UTAN_BTA_TEXT)

    nk = {n: res[n].nyckeltal() for n in med}
    kol = st.columns(len(med))
    for c, n in zip(kol, med):
        r = res[n]; x = nk[n]; b = nk[bas]
        with c:
            st.markdown(markering(n), unsafe_allow_html=True)
            st.caption(f"{r.ar()[0]}–{r.ar()[-1]} · {fmt(x['bta'])} m² BTA · {fmt(x['invanare_full'])} invånare")
            st.metric(f"Nettoutsläpp nivå {niva}", f"{fmt(x['netto'][niva])} t",
                      None if n == bas else _rel(x["netto"][niva], b["netto"][niva]), delta_color="inverse")
            for e, d_ in (("inv", 2), ("inv_ar", 2), ("m2", 0)):
                v = netto_i_enhet(r, niva, e); vb = netto_i_enhet(res[bas], niva, e)
                st.metric(f"Nivå {niva}, {TRE_ENHETER[e].replace('t CO₂e ', '').replace('kg CO₂e ', '')}" +
                          (" (utan byggnad och energi)" if utan_bta(e) else ""),
                          f"{fmt(v, d_)} {'kg' if e == 'm2' else 't'}" if v is not None else "–",
                          None if n == bas or v is None or vb is None else _fmt_delta(v - vb, d_, " kg" if e == "m2" else " t"),
                          delta_color="inverse", help=f"{TRE_ENHETER[e]}, summa över perioden" +
                          (". " + UTAN_BTA_TEXT if utan_bta(e) else ""))
            m2 = per_m2_bta(r); m2b = per_m2_bta(res[bas])
            st.metric("Byggnad och energi, per m² BTA", f"{fmt(sum(v or 0 for v in m2.values()))} kg",
                      None if n == bas else _fmt_delta(sum(v or 0 for v in m2.values()) - sum(v or 0 for v in m2b.values()), 0, " kg"),
                      delta_color="inverse", help="Byggnad " + fmt(m2["Byggnad"]) + " och Energi " + fmt(m2["Energi"]) +
                      " kg CO₂e per m² BTA, summa över perioden. Ingår inte i värdena per invånare.")
            slut = r.budget["slutar"][niva]
            st.metric("Budgeten förbrukad", str(slut) if slut else "Inte före slutåret")
    if len({res[n].ar()[0] for n in med}) > 1 or len({res[n].ar()[-1] for n in med}) > 1:
        st.warning("Scenarierna har olika tidsperioder. Summor över perioden går då inte att jämföra direkt; använd per invånare, "
                   "per m² BTA eller sidan Rättvis jämförelse.")

    st.plotly_chart(_per_kategori(res, med, niva, enhet), width="stretch", config=CONF)
    st.plotly_chart(_per_ar(res, med, niva, enhet), width="stretch", config=CONF)
    alla_ar = sorted({a for n in med for a in res[n].ar()})
    ar = minns("jmf_ar", st.slider("Visa ett år", alla_ar[0], alla_ar[-1], min(max(int(vald("jmf_ar", 2040)), alla_ar[0]), alla_ar[-1]),
                                   key=k("jmf_ar"),
                   help="Staplarna nedan visar utsläppen det valda året i den valda enheten. Per invånare räknas med årets invånare."))
    st.plotly_chart(_ett_ar(res, med, niva, enhet, ar), width="stretch", config=CONF)
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(_mot_budget(res, med, niva), width="stretch", config=CONF)
    with c2:
        st.plotly_chart(_per_invanare(res, med, niva), width="stretch", config=CONF)

    st.markdown(f"##### Summa per klimatkategori, {TRE_ENHETER[enhet]}")
    dec = 2 if enhet in ("inv", "inv_ar") else 0
    t = pd.DataFrame({etikett(n): res[n].totalt_per_kategori() / (delare(res[n], enhet) or float("nan")) for n in med})
    t = t.loc[kategorier_i_enhet([k for k in KATEGORI_NAMN if NIVA[k] <= niva], enhet)]
    t.loc[f"Netto nivå {niva}" + (" utan byggnad och energi" if utan_bta(enhet) else "")] = t.sum()
    vis = t.map(lambda v: fmt(v, dec) if v == v else "–")
    for n in med:
        if n != bas:
            vis[f"{n} mot {bas}"] = [_fmt_delta(a - b_, dec) if a == a and b_ == b_ else "–" for a, b_ in zip(t[etikett(n)], t[etikett(bas)])]
    st.dataframe(vis, width="stretch")
    if utan_bta(enhet):
        st.markdown("##### Byggnad och Energi, kg CO₂e per m² BTA")
        m2 = pd.DataFrame({etikett(n): per_m2_bta(res[n]) for n in med})
        m2.loc["Summa"] = m2.sum()
        st.dataframe(m2.map(lambda v: fmt(v) if v == v and v is not None else "–"), width="stretch")
    st.download_button("Ladda ned jämförelsen (Excel)", data=_excel(res, med), file_name="road2zero_scenariojamforelse.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _per_kategori(res, med, niva, enhet="t"):
    kat = kategorier_i_enhet([k for k in KATEGORI_NAMN if NIVA[k] <= niva], enhet)
    fig = go.Figure()
    dec = 2 if enhet in ("inv", "inv_ar") else 0
    for n in med:
        tot = res[n].totalt_per_kategori()
        d = delare(res[n], enhet)
        fig.add_bar(y=kat, x=[float(tot[k]) / d if d else None for k in kat], orientation="h", name=etikett(n),
                    marker=dict(color=FARG[n], line=dict(color=SURF, width=2)),
                    hovertemplate=f"{etikett(n)}<br>%{{y}}: %{{x:,.{dec}f}} {ENHET_KORT[enhet]}<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.05)
    fig.update_yaxes(autorange="reversed", title=None, gridcolor="rgba(0,0,0,0)")
    fig.update_xaxes(title=TRE_ENHETER[enhet], showgrid=True, gridcolor="#e6e5e1")
    _layout(fig, "Summa per klimatkategori", f"{NIVA_NAMN[niva]} · hela perioden för varje scenario · {TRE_ENHETER[enhet]}" +
            (" · Byggnad och Energi redovisas per m² BTA" if utan_bta(enhet) else ""),
            120 + 70 * len(kat), yt=None)
    fig.update_xaxes(tickformat=f",.{dec}f")
    return fig


def _per_ar(res, med, niva, enhet="t"):
    fig = go.Figure()
    dec = 3 if enhet in ("inv", "inv_ar") else 1 if enhet == "m2" else 0
    for n in med:
        r = res[n]; d = r.netto_per_niva()
        if utan_bta(enhet):
            d = _utan_bta_per_ar(r, d)
        if enhet == "inv_ar":              # per invånare och år: varje år delat med årets invånare (från 10 % av full utbyggnad)
            grans = 0.1 * max(r.invanare.values()) if r.invanare else 0.0
            y = [v / r.invanare[a] if r.invanare.get(a, 0) > 0 and r.invanare[a] >= grans else None
                 for a, v in zip(d["ar"], d[f"niva{niva}"])]
        else:
            dl = delare(r, enhet)
            y = d[f"niva{niva}"] / dl if dl else None
        fig.add_scatter(x=d["ar"], y=y, name=etikett(n), mode="lines", connectgaps=False,
                        line=dict(color=FARG[n], width=2), hovertemplate=f"{n} %{{x}}: %{{y:,.{dec}f}} {ENHET_KORT[enhet]}<extra></extra>")
    fig.update_layout(hovermode="x unified")
    namn = {"t": "t CO₂e per år", "inv": "t CO₂e per invånare vid full utbyggnad, per år", "inv_ar": "t CO₂e per invånare och år",
            "m2": "kg CO₂e per m² BTA och år"}[enhet]
    fig = _layout(fig, "Nettoutsläpp per år", f"{NIVA_NAMN[niva]} · {namn}", 420, yt=namn)
    fig.update_yaxes(tickformat=",.2f" if enhet in ("inv", "inv_ar") else ",.0f")
    return fig


def _utan_bta_per_ar(r, d):
    """Nettot per nivå och år minus Byggnad och Energi (för enheterna per invånare)."""
    p = r.per_ar_och_kategori()
    bort = p[[c for c in BTA_KATEGORIER if c in p.columns]].sum(axis=1).reindex(d["ar"]).fillna(0.0).values
    d = d.copy()
    for L in (1, 2, 3):
        d[f"niva{L}"] = d[f"niva{L}"] - bort
    return d


def _ett_ar(res, med, niva, enhet, ar):
    """Staplar per klimatkategori för ett år, i vald enhet, ett scenario per färg."""
    kat = kategorier_i_enhet([k for k in KATEGORI_NAMN if NIVA[k] <= niva], enhet)
    e = "inv" if enhet == "inv_ar" else enhet
    namn = {"t": "t CO₂e", "inv": "t CO₂e per invånare", "m2": "kg CO₂e per m² BTA"}[e]
    dec = 2 if e == "inv" else 0
    fig = go.Figure()
    summor = []
    for n in med:
        p = res[n].per_ar_och_kategori()
        rad = p.loc[ar] if ar in p.index else pd.Series(dtype=float)
        d = delare_ar(res[n], e, ar)
        y = [float(rad.get(k, 0.0)) / d if d else None for k in kat]
        fig.add_bar(x=kat, y=y, name=etikett(n), marker=dict(color=FARG[n], line=dict(color=SURF, width=2)),
                    hovertemplate=f"{etikett(n)}<br>%{{x}}: %{{y:,.{dec}f}} {ENHET_KORT[e]}<extra></extra>")
        s = sum(v for v in y if v is not None) if d else None
        summor.append(f"{n}: {fmt(s, dec) if s is not None else '–'}")
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.05)
    fig = _layout(fig, f"Utsläpp år {ar} per klimatkategori", f"{NIVA_NAMN[niva]} · {namn} år {ar} · netto " + ", ".join(summor),
                  500, yt=namn)
    fig.update_yaxes(tickformat=f",.{dec}f")
    fig.update_xaxes(gridcolor="rgba(0,0,0,0)", tickangle=-25, automargin=True)
    fig.update_layout(legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom"), margin=dict(t=100))
    return fig


def _mot_budget(res, med, niva):
    fig = go.Figure()
    for n in med:
        t = res[n].budget["tabell"]
        fig.add_scatter(x=t["ar"], y=t[f"netto_kum_niva{niva}"], name=f"{n}: kumulativa nettoutsläpp", mode="lines",
                        line=dict(color=FARG[n], width=2), hovertemplate=f"{n} netto t.o.m. %{{x}}: %{{y:,.0f}} t<extra></extra>")
        fig.add_scatter(x=t["ar"], y=t["budget_kum_t"], name=f"{n}: kumulativ budget", mode="lines",
                        line=dict(color=FARG[n], width=2, dash="dash"), hovertemplate=f"{n} budget t.o.m. %{{x}}: %{{y:,.0f}} t<extra></extra>")
    fig.update_layout(hovermode="x unified")
    return _layout(fig, "Kumulativa nettoutsläpp och klimatbudget", "Heldragen linje: utsläpp · streckad: budget (börjar 2026)", 440)


def _per_invanare(res, med, niva):
    fig = go.Figure()
    for n in med:
        r = res[n]; d = _utan_bta_per_ar(r, r.netto_per_niva())
        grans = 0.1 * max(r.invanare.values())          # tidiga år med få invånare ger mycket höga värden per person
        y = [v / r.invanare[a] if r.invanare.get(a, 0) > 0 and r.invanare[a] >= grans else None for a, v in zip(d["ar"], d[f"niva{niva}"])]
        fig.add_scatter(x=d["ar"], y=y, name=etikett(n), mode="lines", line=dict(color=FARG[n], width=2), connectgaps=False,
                        hovertemplate=f"{n} %{{x}}: %{{y:.2f}} t per invånare<extra></extra>")
    fig.update_layout(hovermode="x unified")
    fig = _layout(fig, "Nettoutsläpp per invånare och år", "Utan Byggnad och Energi · från året då minst 10 % av invånarna bor där",
                  440, yt="t CO2e per invånare")
    fig.update_yaxes(tickformat=",.1f")
    return fig


def _excel(res, med) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame({etikett(n): res[n].totalt_per_kategori() for n in med}).to_excel(w, sheet_name="Per kategori")
        rader = []
        for n in med:
            d = res[n].netto_per_niva().assign(scenario=etikett(n))
            d["invanare"] = [res[n].invanare.get(a, 0.0) for a in d["ar"]]
            rader.append(d)
        pd.concat(rader).to_excel(w, sheet_name="Per år", index=False)
        nk = {etikett(n): {"BTA (m²)": res[n].nyckeltal()["bta"], "Invånare vid full utbyggnad": res[n].nyckeltal()["invanare_full"],
                           **{f"Netto nivå {L} (t)": res[n].netto(L) for L in (1, 2, 3)},
                           **{f"Netto nivå {L} utan byggnad och energi (t per invånare)": netto_i_enhet(res[n], L, "inv")
                              for L in (1, 2, 3)},
                           **{f"{c} (kg per m² BTA)": v for c, v in per_m2_bta(res[n]).items()},
                           **{f"Netto nivå {L} (kg per m² BTA)": i_enhet(res[n], res[n].netto(L), "m2") for L in (1, 2, 3)}} for n in med}
        pd.DataFrame(nk).to_excel(w, sheet_name="Nyckeltal")
    return buf.getvalue()


# ---------------------------------------------------------------- Rättvis jämförelse
KOMPFARG = {"byggskede": KATFARG["Byggnad"], "parkering": SKIFFER, "anlaggning_mark": KATFARG["Anläggning"],
            "drift": KATFARG["Energi"]}


def _lika(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-9)


def _lika_varning(an: dict, med: list[str], livslangd: float, m2: float):
    """Lika förutsättningar håller alla emissionsfaktorer på 2026 års nivå. Scenarier som bara skiljer sig i faktorernas
    utveckling över tid (till exempel fjärrvärme med och utan koldioxidavskiljning från 2030) blir då lika här, men inte i
    Jämförelse, Resultat och Klimatbudget. Säg det, så att det inte ser ut som ett fel."""
    faktisk = {n: _analys(till_json(ss.scenarier[n]), False, livslangd, m2) for n in med}
    par = []
    for i, x in enumerate(med):
        for y in med[i + 1:]:
            if (_lika(an[x]["lc_kg_m2_ar_boende"], an[y]["lc_kg_m2_ar_boende"], 0.005)
                    and not _lika(faktisk[x]["lc_kg_m2_ar_boende"], faktisk[y]["lc_kg_m2_ar_boende"], 0.01)):
                par.append(f"{x} och {y}")
    text = ("Perspektivet Lika förutsättningar håller alla emissionsfaktorer på 2026 års nivå. Det som ändras över tid, till exempel "
            "fjärrvärmens bana och koldioxidavskiljning, elens kurva och elbilarnas andel, påverkar därför inte den här sidan. "
            "Jämförelse, Resultat per scenario och Klimatbudget räknar med utvecklingen över tid och scenariernas utbyggnadsår.")
    if par:
        st.warning(f"Scenario {' samt '.join(par)} blir lika här men skiljer sig i de andra flikarna, eftersom de bara skiljer sig i hur "
                   "emissionsfaktorerna utvecklas efter 2026. " + text + " Välj Faktisk tidpunkt för att se skillnaden.")
    else:
        st.caption(text)


def rattvis():
    med = medtagna(krav_byggnader=True)
    st.markdown("Jämförelsen tar hänsyn till olika andelar bostäder och verksamheter och till att scenarierna byggs olika år. "
                "Bostäder och närservice (skolor) redovisas **per invånare**, verksamheter **per arbetsplats**; parkering, anläggning, "
                "mark och stadsträd fördelas efter BTA. Engångsutsläppen fördelas på referensstudieperioden och läggs till ett års drift "
                "vid full utbyggnad.")
    with st.expander("Metod"):
        st.markdown(jm.__doc__.replace("\n   ", " "))
    if _saknas(med, "byggnader"):
        return
    c1, c2, c3, c4 = st.columns([1.6, 1, 1, 1.3])
    persp = ["Lika förutsättningar", "Faktisk tidpunkt"]
    perspektiv = c1.radio("Perspektiv", persp, index=index_for("rv_persp", persp, persp[0]), horizontal=True, key=k("rv_persp"),
                          help="Lika förutsättningar: alla emissionsfaktorer på 2026 års nivå, så att bara utformningen skiljer. "
                               "Faktisk tidpunkt: emissionsfaktorerna över tid och scenariernas utbyggnadsår.")
    perspektiv = minns("rv_persp", giltigt(perspektiv, persp, persp[0]))
    livslangd = c2.number_input("Referensstudieperiod (år)", 10.0, 120.0, float(vald("rv_livslangd", fb().param("jmf.livslangd"))), 5.0,
                                format="%.0f", key=k("rv_livslangd"),
                                help=fb().param_rad("jmf.livslangd")["kommentar"])
    minns("rv_livslangd", float(livslangd))
    m2 = c3.number_input("BTA per arbetsplats (m²)", 5.0, 100.0, float(vald("rv_m2", fb().param("jmf.m2_per_arbetsplats"))), 1.0,
                         format="%.0f", key=k("rv_m2"),
                         help=fb().param_rad("jmf.m2_per_arbetsplats")["kommentar"])
    minns("rv_m2", float(m2))
    bas = minns("rv_bas", giltigt(c4.selectbox("Jämför mot", med, index=index_for("rv_bas", med, med[0]), format_func=kort,
                                               key=k("rv_bas")), med, med[0], kort))
    lika = perspektiv == "Lika förutsättningar"
    with st.spinner("Räknar …"):
        an = {n: _analys(till_json(ss.scenarier[n]), lika, float(livslangd), float(m2)) for n in med}
    mixval = minns("rv_mix", giltigt(st.radio("Standardiserad blandning enligt", med + ["Medel"], horizontal=True, key=k("rv_mix"),
                                              index=index_for("rv_mix", med + ["Medel"], med[0]), format_func=_mixtext,
                                              help="Fördelningen mellan boende och verksamheter som alla scenarier vägs med."),
                                     med + ["Medel"], med[0], _mixtext))
    if lika:
        _lika_varning(an, med, float(livslangd), float(m2))
    w = (sum(a["andel_boende"] for a in an.values()) / len(an)) if mixval == "Medel" else an[mixval]["andel_boende"]
    an = {n: dict(a) for n, a in an.items()}
    jm.standardisera(list(an.values()), w)

    kol = st.columns(len(med))
    for c, n in zip(kol, med):
        a = an[n]; b = an[bas]
        with c:
            st.markdown(markering(n), unsafe_allow_html=True)
            st.caption(f"{fmt(a['andel_boende']*100)} % boende av BTA · {fmt(a['bta_boende_per_inv'], 1)} m² per invånare · "
                       f"{fmt(a['personer_per_hushall'], 2)} personer per hushåll")
            for rubrik, nyckel, d, enhet in (("Livscykel per år, boende", "lc_kg_m2_ar_boende", 2, " kg/m²"),
                                             (f"Standardiserad blandning ({fmt(w*100)} % boende)", "standardiserad_kg_m2_ar", 2, " kg/m²"),
                                             ("Nivå 1 boende per invånare", "niva1_boende_t_per_inv", 2, " t"),
                                             ("Nivå 2 per invånare", "niva2_t_per_inv", 2, " t")):
                st.metric(rubrik, f"{fmt(a[nyckel], d)}{enhet}", None if n == bas else _fmt_delta(a[nyckel] - b[nyckel], d, enhet),
                          delta_color="inverse")

    st.markdown("##### Varför skiljer sig scenarierna?")
    for n in med:
        if n != bas:
            st.markdown(_forklaring_text(an[bas], an[n], bas, n))

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(_komponenter(an, med, perspektiv), width="stretch", config=CONF)
    with c2:
        st.plotly_chart(_per_person(an, med), width="stretch", config=CONF)

    st.markdown("##### Alla mått")
    t = jm.tabell({etikett(n): an[n] for n in med})
    vis = t.copy()
    for col in [etikett(n) for n in med]:
        vis[col] = [fmt(v, 2 if abs(v) < 100 else 0) for v in t[col]]
    st.dataframe(vis, width="stretch", hide_index=True, height=min(1300, 36 * (len(vis) + 1)),
                 column_config={"Mått": st.column_config.TextColumn(width="large"), "Grupp": st.column_config.TextColumn(width="small")})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as wr:
        t.to_excel(wr, sheet_name=perspektiv[:30], index=False)
        pd.DataFrame({"Metod": [r for r in jm.__doc__.splitlines() if r.strip()]}).to_excel(wr, sheet_name="Metod", index=False)
    st.download_button("Ladda ned måtten (Excel)", data=buf.getvalue(), file_name="road2zero_rattvis_jamforelse.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _mixtext(n: str) -> str:
    return n if n == "Medel" else f"scenario {n}"


def _forklaring_text(b: dict, x: dict, nb: str, nx: str) -> str:
    f = jm.forklaring(b, x)
    riktning = "mer" if f["totalt"] > 0 else "mindre"
    (a0, a1), (p0, p1) = f["yta_per_inv"], f["personer_per_hushall"]
    komp = ", ".join(f"{jm.KOMPONENTER[k].lower()} {_tecken(v)}" for k, v in f["komponenter"].items() if abs(v) >= 0.005)
    text = (f"**Scenario {nx}** ger {fmt(abs(f['totalt']), 2)} t {riktning} per invånare och år än scenario {nb} på nivå 1 (boende). "
            f"{_tecken(f['yta'])} t beror på yta per invånare ({fmt(a1, 1)} mot {fmt(a0, 1)} m²")
    if abs(p1 - p0) > 1e-9:
        text += f"; {fmt(p1, 2)} mot {fmt(p0, 2)} personer per hushåll"
    text += f") och {_tecken(f['intensitet'])} t på utsläpp per m²"
    text += f" ({komp})." if komp else "."
    if abs(f["mobilitet"]) >= 0.005:
        text += f" Mobiliteten skiljer {_tecken(f['mobilitet'])} t per invånare och år."
    return text


def _komponenter(an, med, perspektiv):
    fig = go.Figure()
    x = [f"Scenario {n}" for n in med]
    for k, namn in jm.KOMPONENTER.items():
        fig.add_bar(x=x, y=[an[n]["lc_delar_boende"][k] for n in med], name=namn, marker=dict(color=KOMPFARG[k], line=dict(color=SURF, width=2)),
                    hovertemplate=f"{namn}<br>%{{x}}: %{{y:.2f}} kg/m² och år<extra></extra>")
    fig.update_layout(barmode="relative", bargap=0.45)
    fig = _layout(fig, "Livscykel per år, boende", f"{perspektiv} · kg CO2e per m² BTA och år", 440, yt="kg CO2e per m² och år")
    fig.update_yaxes(tickformat=",.0f")
    return fig


def _per_person(an, med):
    fig = go.Figure()
    x = [f"Scenario {n}" for n in med]
    fig.add_bar(x=x, y=[an[n]["naiv_t_per_inv"] for n in med], name="Hela området per invånare (utan uppdelning)",
                marker=dict(color="#c3c2b7", line=dict(color=SURF, width=2)), hovertemplate="%{x}: %{y:.2f} t<extra></extra>")
    fig.add_bar(x=x, y=[an[n]["niva1_boende_t_per_inv"] for n in med], name="Boende per invånare",
                marker=dict(color=INK2, line=dict(color=SURF, width=2)), hovertemplate="%{x}: %{y:.2f} t<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.35)
    fig = _layout(fig, "Nivå 1 per invånare och år", "Uppdelningen tar bort effekten av olika andelar verksamheter", 440, yt="t CO2e per invånare och år")
    fig.update_yaxes(tickformat=",.2f")
    return fig
