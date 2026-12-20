"""Regressionstester för sådant som läsaren ser: nyckeltal, varningar, länkar och diagramförklaringar."""
import json
import re
from pathlib import Path

import plotly.graph_objects as go
from streamlit.testing.v1 import AppTest

from road2zero import jamforelse as jm
from road2zero.factlib import ladda
from road2zero.scenario import exempel, fran_json

ROT = Path(__file__).resolve().parents[1]


def _fall(namn):
    return fran_json((ROT / "fall" / f"{namn}.json").read_text(encoding="utf-8"), ladda())


def _city(**scenarier):
    at = AppTest.from_file(str(ROT / "cityscenario/streamlit_app.py"), default_timeout=300)
    at.run()
    for n, s in scenarier.items():
        at.session_state["scenarier"][n] = s
    return at


def test_jamforelse_har_vardet_i_kortet_och_inte_i_rubriken():
    """0.36.2: ett saknat kommatecken satte ihop rubrik och värde ("Nivå 3, per invånare198,36 t") och visade skillnaden som värde."""
    at = _city(A=exempel(), B=_fall("varvsstaden"))
    at.radio(key="r2z_meny").set_value("jamforelse").run()
    assert not at.exception, at.exception
    for rubrik, enhet in (("Nivå 3, per invånare", "t"), ("Nivå 3, per invånare och år", "t"), ("Nivå 3, per m² BTA", "kg")):
        kort = [m for m in at.metric if m.label == rubrik]
        assert len(kort) == 2, (rubrik, [m.label for m in at.metric])
        assert all(re.fullmatch(rf"[\d ]+(,\d+)? {enhet}", m.value) for m in kort), [m.value for m in kort]
        assert not kort[0].delta and kort[1].delta.endswith(enhet)         # skillnaden visas bara mot det valda scenariot


def test_rattvis_varnar_inte_for_olika_planer():
    """0.36.2: Varvsstaden och Jägersro har nästan samma kg per m² och år men är olika planer; ingen text om att de är lika."""
    b, c = _fall("varvsstaden"), _fall("jagersro_smt")
    at = _city(B=b, C=c)
    at.radio(key="r2z_meny").set_value("rattvis").run()
    assert not at.exception, at.exception
    assert not any("blir lika här" in w.value for w in at.warning), [w.value for w in at.warning]
    an_b, an_c = jm.analys(b), jm.analys(c)
    assert jm.nara(an_b["lc_kg_m2_ar_boende"], an_c["lc_kg_m2_ar_boende"], 0.005)          # nyckeltalet sammanfaller
    assert not jm.samma_utformning(an_b, an_c)
    annan_bana = json.loads(json.dumps(c))
    annan_bana["fjarrvarme"]["bana"] = "malmo_ccs2030"
    assert jm.samma_utformning(an_c, jm.analys(annan_bana))


def test_html_block_har_inga_markdownlankar():
    """Markdown tolkas inte inne i ett html-block: en länk skriven som [text](adress) syns då som råtext."""
    gemensamma = ["oversikt", "indata", "resultat", "budget", "karta", "rakna", "antaganden", "trafik", "metod"]
    for app, sidor in (("plan", gemensamma), ("cityscenario", gemensamma + ["jamforelse", "rattvis"])):
        for sida in sidor:
            at = AppTest.from_file(str(ROT / app / "streamlit_app.py"), default_timeout=300)
            at.session_state["r2z_meny"] = sida
            at.run()
            assert not at.exception, (app, sida, at.exception)
            assert at.radio(key="r2z_meny").value == sida
            block = [m.value for m in at.markdown if m.value.lstrip().startswith("<div")]
            assert not [b for b in block if re.search(r"\]\(https?://|\*\*\w", b)], (app, sida)


def test_diagramforklaringen_ligger_under_axelns_tal():
    """Förklaringen placeras mot figurens nederkant, så att Plotly reserverar plats för den. Ett negativt y-värde mot ritytan
    gjorde att den täckte årtalen på breda skärmar."""
    from gemensamt.diagram import layout
    f = layout(go.Figure(), "Titel").layout.legend
    assert (f.yref, f.yanchor) == ("container", "bottom") and f.y >= 0
    for mapp in ("gemensamt", "cityscenario", "plan"):
        for fil in (ROT / mapp).rglob("*.py"):
            assert not re.search(r"legend=dict\([^\n]*\by=-", fil.read_text(encoding="utf-8")), fil


def test_texten_om_enheter_foljer_0_34_0():
    """Byggnad och energi ingår i alla enheter sedan 0.34.0; CityScenarios översikt ska inte säga något annat."""
    text = (ROT / "cityscenario/streamlit_app.py").read_text(encoding="utf-8")
    assert "i stället per m² BTA" not in text and "ingår i alla enheter" in text


def test_per_person_och_ar_visas_forst_i_resultat():
    """0.37.0 (användarens val): utsläppen per person över tid med snittet syns direkt under Resultat per scenario, även i Plan."""
    for app in ("cityscenario", "plan"):
        at = AppTest.from_file(str(ROT / app / "streamlit_app.py"), default_timeout=300)
        at.run()
        if app == "cityscenario":
            at.session_state["scenarier"]["A"] = _fall("varvsstaden")
        at.radio(key="r2z_meny").set_value("resultat").run()
        assert not at.exception, (app, at.exception)
        titlar = [json.loads(d.proto.spec)["layout"]["title"]["text"] for d in at.get("plotly_chart")]
        assert titlar[0].startswith("<b>Per person och år</b>"), (app, titlar)
        assert sum(t.startswith("<b>Per person och år</b>") for t in titlar) == 2, (app, titlar)
        texter = [a["text"] for a in json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]["annotations"]]
        assert any(t.startswith("Snitt ") for t in texter), (app, texter)


def test_resultat_utan_invanare():
    """Ett område med bara kontor har inget per person att visa; sidan öppnas ändå utan fel."""
    s = exempel()
    s["byggnader"] = [b for b in s["byggnader"] if b["typ"] == "kontor"]
    at = _city(A=s)
    at.radio(key="r2z_meny").set_value("resultat").run()
    assert not at.exception, at.exception
