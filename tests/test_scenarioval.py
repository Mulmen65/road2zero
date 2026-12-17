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
