"""Budgeten i det aktiva projektet och den geografiska analysen av Malmös ÖP."""
import os

import streamlit as st

from . import malmo_budget
from .common import fmt, senare, ss


def visa(fore=None):
    st.header("Klimatbudget")
    vy = st.radio("Underlag", ["Malmö kolkarta", "Aktivt projekt"], horizontal=True)
    if vy == "Aktivt projekt":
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
