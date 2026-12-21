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
    # biomassan och trädens förlorade tillväxt under 50 år dras från budgeten; utsläppen räknar ingen av dem
    from road2zero.modules.mark import TILLVAXT, tillvaxt_per_t_bio
    assert o["avdrag_t"] == pytest.approx(4.0 * (fb.param("allm.c_till_co2") + tillvaxt_per_t_bio(fb, s)))
    assert berakna(s).lang.query("delpost == @TILLVAXT").empty


def test_alla_kategorier_med_egna_andelar():
    """Alla klimatkategorier kan tas med; standardandelar per post, nybyggnaden delas lika, egna andelar i procent."""
    fb = ladda()
    a = ob.andelar(fb, "Malmö")["kategori"]
    assert a["Energi"] == pytest.approx(1066.46 / 8674.14, rel=1e-3)
    assert a["Matkonsumtion"] == pytest.approx(1080 / 8674.14, rel=1e-3)
    s = exempel(fb)
    s["budget"]["yta"] = {"kategorier": ["Byggnad", "Förändrad markanvändning", "Energi"], "andelar": {"Energi": 20}}
    v = ob.val(s)
    ak = ob.andel_per_kategori(fb, v)
    assert ak["Byggnad"] == pytest.approx(a["Byggnad"] / 2) and ak["Förändrad markanvändning"] == pytest.approx(a["Byggnad"] / 2)
    assert ak["Energi"] == pytest.approx(0.20)
    res = berakna(s)
    o = ob.berakna(res, fb)
    utsl = res.lang[res.lang["kategori"].isin(["Byggnad", "Förändrad markanvändning", "Energi"]) & (res.lang["ar"] <= 2050)]["t"].sum()
    assert o["utslapp_t"] == pytest.approx(utsl)
    assert o["budget_t"] == pytest.approx(sum(x["budget_t"] for x in o["kategorier"].values()))
    assert o["trafik_t"] == 0


def test_aldre_egna_andelar_galler_fortfarande():
    fb = ladda()
    s = exempel(fb)
    s["budget"]["yta"] = {"andel_trafik": 20.0, "andel_mark": 10.0}
    ak = ob.andel_per_kategori(fb, ob.val(s))
    assert ak == {"Förändrad markanvändning": pytest.approx(0.10), "Mobilitet och transport": pytest.approx(0.20)}


def test_egen_andel_dras_av_fran_delad_post():
    """Byggnad och Förändrad markanvändning delar nybyggnadsposten: en egen andel för den ena dras av och den andra får
    resten, så att summan aldrig överstiger posten (och resten aldrig blir negativ)."""
    fb = ladda()
    post = ob.andelar(fb, "Malmö")["kategori"]["Byggnad"]
    v = {"omrade": "Malmö", "kategorier": ["Byggnad", "Förändrad markanvändning"], "andelar": {"Byggnad": 4.0}}
    ak = ob.andel_per_kategori(fb, v)
    assert ak["Byggnad"] == pytest.approx(0.04)
    assert ak["Förändrad markanvändning"] == pytest.approx(post - 0.04)
    assert ak["Byggnad"] + ak["Förändrad markanvändning"] == pytest.approx(post)
    v["andelar"] = {"Förändrad markanvändning": 1.0}
    ak = ob.andel_per_kategori(fb, v)
    assert ak["Byggnad"] == pytest.approx(post - 0.01) and ak["Förändrad markanvändning"] == pytest.approx(0.01)
    v["andelar"] = {"Byggnad": 9.0}                  # mer än hela posten: den andra får noll
    ak = ob.andel_per_kategori(fb, v)
    assert ak["Byggnad"] == pytest.approx(0.09) and ak["Förändrad markanvändning"] == 0
    v["andelar"] = {"Byggnad": 3.0, "Förändrad markanvändning": 1.0}   # båda egna: som angivet
    ak = ob.andel_per_kategori(fb, v)
    assert ak == {"Byggnad": pytest.approx(0.03), "Förändrad markanvändning": pytest.approx(0.01)}
    v = {"omrade": "Malmö", "kategorier": ["Förändrad markanvändning", "Energi"], "andelar": {"Energi": 20}}
    assert ob.andel_per_kategori(fb, v)["Förändrad markanvändning"] == pytest.approx(post)   # ensam: hela posten


def test_tabellen_sparar_inte_resten_som_egen_andel():
    """När Byggnad ändras i tabellen visas resten för Förändrad markanvändning, men den ska inte sparas som egen andel
    (annars fryser den när Byggnad ändras igen)."""
    import pandas as pd
    from gemensamt.ui_klimatbudget import egna_andelar
    fb = ladda()
    std = ob.andelar(fb, "Malmö")["kategori"]["Byggnad"] * 100
    v = {"omrade": "Malmö", "kategorier": ["Byggnad", "Förändrad markanvändning"], "andelar": {}}
    visat = ob.andel_per_kategori(fb, v)
    df = pd.DataFrame([{"Klimatkategori": k, "Standard (%)": round(std / 2, 2), "Andel (%)": round(visat[k] * 100, 2)} for k in visat])
    df.loc[0, "Andel (%)"] = 4.0                       # användaren ändrar Byggnad
    v["andelar"] = egna_andelar(df, {}, visat)
    assert v["andelar"] == {"Byggnad": 4.0}
    visat = ob.andel_per_kategori(fb, v)               # nästa körning: Förändrad markanvändning visar resten
    df.loc[1, "Andel (%)"] = round(visat["Förändrad markanvändning"] * 100, 2)
    assert egna_andelar(df, v["andelar"], visat) == {"Byggnad": 4.0}
    df.loc[0, "Andel (%)"] = round(std / 2, 2)         # tillbaka till standard: ingen egen andel
    assert egna_andelar(df, v["andelar"], visat) == {}
