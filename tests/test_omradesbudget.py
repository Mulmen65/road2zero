"""Klimatbudget för den exploaterade ytan (mark och trafik), som Malmö kolkarta."""
import pytest

from road2zero import omradesbudget as ob
from road2zero.engine import berakna
from road2zero.factlib import ladda
from road2zero.scenario import exempel


def test_andelar_och_weber_som_kolkartan():
    fb = ladda()
    a = ob.andelar(fb, "Malmö")
    assert a["trafik"] == pytest.approx(0.104, abs=5e-4) and a["mark"] == pytest.approx(0.051, abs=5e-4)
    assert ob.nybyggnadsandel(fb) == pytest.approx(0.211, abs=5e-4)
    s = exempel(fb)
    assert ob.weber_gt(fb, s, 1.7, 30) == pytest.approx(452)       # kolkartans standardresultat 4.18
    assert ob.weber_gt(fb, s, 2.0, 0) == pytest.approx(557)
    assert ob.weber_gt(fb, s, 1.5, 30) == 0


def test_budget_ar_for_ar():
    fb = ladda()
    s = exempel(fb)
    s["budget"]["yta"] = {"kalla": "forster", "temperatur": "1,7", "sannolikhet": 50, "slutar": 2040}
    res = berakna(s)
    o = ob.berakna(res, fb)
    t = o["tabell"]
    assert t["ar"].iloc[-1] == 2040
    mark = res.lang[(res.lang["kategori"] == "Förändrad markanvändning") & (res.lang["ar"] <= 2040)]["t"].sum()
    assert o["mark_t"] == pytest.approx(mark)
    rad = t[t["ar"] == 2035].iloc[0]
    assert rad["budget_trafik"] == pytest.approx(rad["invanare"] * rad["per_person_t"] * o["andel"]["trafik"])
    assert o["kvot"] == pytest.approx(o["utslapp_t"] / o["budget_t"])
    # egna andelar dubblar budgeten
    s["budget"]["yta"].update(andel_trafik=o["andel"]["trafik"] * 200, andel_mark=o["andel"]["mark"] * 200)
    assert ob.berakna(res, fb)["budget_t"] == pytest.approx(2 * o["budget_t"])


def test_biomassa_dras_fran_budgeten():
    fb = ladda()
    s = exempel(fb)
    s["mark"]["karta"] = {"bio": "budget", "ytor": [{"id": "0", "grupp": "g", "klass": "byggnad", "start": 2028, "slut": 2029,
                                                    "soc_t": 10.0, "dom_t": 1.0, "bio_t": 4.0, "ha": 1.0}]}
    o = ob.berakna(berakna(s), fb)
    assert o["avdrag_t"] == pytest.approx(4.0 * fb.param("allm.c_till_co2"))
