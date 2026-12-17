from streamlit.testing.v1 import AppTest


def _app():
    import sys
    sys.path.insert(0, __import__('os').getcwd())
    import streamlit as st
    from cityscenario import scenarier
    scenarier.init()
    scenarier.valjare()
    if st.button("las_b"):                     # som när en fil läses in till B efter att valet ritats
        scenarier.aktivera("B")
        st.rerun()


def test_fil_till_annat_scenario_efter_valjaren():
    """En fil som läses till ett annat scenario får inte krocka med radioknappen Scenario som ändras."""
    at = AppTest.from_function(_app, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.session_state["aktiv"] == "B" and at.radio(key="scenario_val").value == "B"


def _app_namn():
    import sys
    sys.path.insert(0, __import__('os').getcwd())
    from cityscenario import scenarier
    scenarier.init()
    scenarier.valjare()
    scenarier.sidopanel({})
    scenarier.spara_aktiv()


def test_eget_namn_pa_scenario():
    """Namnet på ett scenario kan skrivas in i sidopanelen och slår igenom i scenariot och etiketten."""
    at = AppTest.from_function(_app_namn, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    falt = [t for t in at.sidebar.text_input if str(t.key).startswith("namn_B_")][0]
    falt.input("Hyllie tät").run()
    assert not at.exception, at.exception
    assert at.session_state["scenarier"]["B"]["projekt"]["namn"] == "Hyllie tät"
    assert any(t.value == "Hyllie tät" for t in at.sidebar.text_input if str(t.key).startswith("namn_B_"))
    falt = [t for t in at.sidebar.text_input if str(t.key).startswith("namn_A_")][0]
    falt.input("Jägersro").run()                                   # det aktiva scenariot
    assert at.session_state["scen"]["projekt"]["namn"] == "Jägersro"
