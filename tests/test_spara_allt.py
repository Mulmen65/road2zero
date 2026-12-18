"""Spara allt och läs in allt i Road2Zero-CityScenario: alla tre scenarierna med egna ändringar och visningsvalen."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROT = Path(__file__).resolve().parents[1]


def _app():
    import json
    import sys
    sys.path.insert(0, __import__("os").getcwd())
    import streamlit as st
    from cityscenario import scenarier
    scenarier.init()
    scenarier.valjare()
    scenarier.spara_aktiv()
    st.session_state["_paket_json"] = json.dumps(scenarier.paket(), ensure_ascii=False)
    st.session_state["_paket_xlsx"] = scenarier._excel_alla()
    if st.button("las_json"):
        scenarier.oppna(st.session_state["_spar_json"], "A")
        st.rerun()
    if st.button("las_xlsx"):
        scenarier.oppna_excel(st.session_state["_spar_xlsx"], "A")
        st.rerun()


def _andra(at):
    from road2zero.scenario import exempel
    s = exempel()
    s["projekt"]["namn"] = "Eget B"
    s["fjarrvarme"]["bana"] = "kurva"
    s["fjarrvarme"]["egen_kurva"] = {"startvarde": 70.0, "minskning": 60.0, "form": "linjar", "start_ar": 2030, "slut_ar": 2045}
    s["mobilitet"]["bilmetod"] = "egen"
    s["mobilitet"]["bilar_per_hushall"] = 0.42
    s["utveckling"]["takt"]["bilar_hh"] = [-1.0] * 8
    at.session_state["scenarier"]["B"] = s
    at.session_state["installningar"] = {"jmf_enhet": "m2", "jmf_niva": 1, "rv_persp": "Faktisk tidpunkt", "kb_visa_C": False,
                                         "res_kat_2": ["Byggnad", "Energi"]}
    at.session_state["aktiv"] = "B"


def test_spara_och_las_allt_json_och_excel():
    for format_, knapp in (("json", "las_json"), ("xlsx", "las_xlsx")):
        at = AppTest.from_function(_app, default_timeout=60)
        at.run()
        _andra(at)
        at.run()
        assert not at.exception, at.exception
        sparad = at.session_state[f"_paket_{format_}"]
        if format_ == "json":
            assert json.loads(sparad)["installningar"]["jmf_enhet"] == "m2"
        # ny session: allt tomt, sedan läses filen in
        at2 = AppTest.from_function(_app, default_timeout=60)
        at2.run()
        at2.session_state[f"_spar_{format_}"] = sparad
        next(b for b in at2.button if b.label == knapp).click().run()
        assert not at2.exception, at2.exception
        b = at2.session_state["scenarier"]["B"]
        assert b["projekt"]["namn"] == "Eget B"
        assert b["fjarrvarme"]["bana"] == "kurva" and b["fjarrvarme"]["egen_kurva"]["startvarde"] == 70.0
        assert b["mobilitet"]["bilar_per_hushall"] == 0.42 and b["utveckling"]["takt"]["bilar_hh"] == [-1.0] * 8
        inst = at2.session_state["installningar"]
        assert inst["jmf_enhet"] == "m2" and inst["jmf_niva"] == 1 and inst["rv_persp"] == "Faktisk tidpunkt"
        assert inst["kb_visa_C"] is False and inst["res_kat_2"] == ["Byggnad", "Energi"]
        assert at2.session_state["aktiv"] == "B", format_


def test_visningsval_finns_kvar_mellan_flikarna():
    """Valet av enhet i Jämförelse ligger kvar när man byter flik och kommer tillbaka."""
    from road2zero.scenario import exempel
    at = AppTest.from_file(str(ROT / "cityscenario/streamlit_app.py"), default_timeout=300)
    at.run()
    at.session_state["scenarier"]["A"] = exempel()
    at.session_state["scenarier"]["B"] = exempel()
    at.radio(key="r2z_meny").set_value("jamforelse").run()
    assert not at.exception, at.exception
    enhet = next(r for r in at.radio if r.label == "Enhet i diagram och tabell")
    enhet.set_value("m2").run()
    at.radio(key="r2z_meny").set_value("oversikt").run()
    at.radio(key="r2z_meny").set_value("jamforelse").run()
    assert not at.exception, at.exception
    assert next(r for r in at.radio if r.label == "Enhet i diagram och tabell").value == "m2"
    assert at.session_state["installningar"]["jmf_enhet"] == "m2"


def test_rattvis_varnar_nar_bara_utvecklingen_skiljer():
    """Fjärrvärme med och utan koldioxidavskiljning blir lika med lika förutsättningar; sidan säger det."""
    from road2zero.scenario import exempel
    at = AppTest.from_file(str(ROT / "cityscenario/streamlit_app.py"), default_timeout=300)
    at.run()
    a, b = exempel(), exempel()
    a["fjarrvarme"]["bana"] = "malmo_1"
    b["fjarrvarme"]["bana"] = "malmo_ccs2030"
    at.session_state["scenarier"]["A"] = a
    at.session_state["scenarier"]["B"] = b
    at.radio(key="r2z_meny").set_value("rattvis").run()
    assert not at.exception, at.exception
    assert any("A och B blir lika här" in w.value for w in at.warning)


def test_excel_byggs_utan_session():
    """Streamlit kör nedladdningens funktion i en tråd utan session; den får inte läsa st.session_state."""
    from cityscenario import scenarier
    from road2zero.excel_indata import fran_excel, installningar_fran_excel
    from road2zero.scenario import exempel
    data = scenarier._senare_excel({"A": exempel()}, {"jmf_enhet": "m2"})()
    assert "A" in fran_excel(data) and installningar_fran_excel(data)["jmf_enhet"] == "m2"
