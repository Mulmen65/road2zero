"""Förlorad skogstillväxt (0.38.0): alltid 50 år, kolförlust per pool och tillväxt som egen delpost, utan dubbelräkning."""
import json

import pytest

from road2zero.engine import berakna
from road2zero.factlib import ladda
from road2zero.modules import mark as mark_modul
from road2zero.scenario import exempel, fran_json, till_json

fb = ladda()
C2 = fb.param("allm.c_till_co2")
POOLER = {"soc": "Markkol (SOC)", "dom": "Förna och död ved (DOM)", "bio": "Biomassa"}


def _skogsscenario(fran="Barrskog", alder=40, bevarat=None):
    s = exempel(fb)
    s["mark"]["karta"] = {"ytor": [], "bio": "nej"}
    o = {"fran": fran, "till": "Bebyggd kvartersmark", "ha": 2.0, "ar": 2030, "skogsalder": alder}
    if bevarat:
        o.update(bevarat_soc=bevarat[0], bevarat_dom=bevarat[1], bevarat_bio=bevarat[2])
    s["mark"]["overgangar"] = [o]
    return s


def _mark(s):
    lang = berakna(s).lang
    return lang[lang["kategori"] == "Förändrad markanvändning"].groupby("delpost")["t"].sum()


@pytest.mark.parametrize("fran,kurva", [("Barrskog", "spruce"), ("Tallskog", "pine"), ("Blandskog", "mixed")])
def test_skog_ger_pooler_och_tillvaxt_utan_overlapp(fran, kurva):
    m = _mark(_skogsscenario(fran))
    d = fb.skogskurva(f"befintlig_skog|forest|{kurva}|natural|40")
    c0 = float(d.loc[d["ar"] == 0, "projekt_ekosystem_tC_ha"].iloc[0])
    c50 = float(d.loc[d["ar"] == 50, "projekt_ekosystem_tC_ha"].iloc[0])
    for p, namn in POOLER.items():
        assert m[namn] == pytest.approx(2.0 * c0 * fb.param(f"mark.skog_andel_{p}") * C2)
    # förlusten är förrådet år 0, tillväxten ökningen år 0–50: tillsammans hela förrådet år 50
    assert m["Förlorad skogstillväxt"] == pytest.approx(2.0 * (c50 - c0) * C2, rel=1e-4)
    assert m.sum() == pytest.approx(2.0 * c50 * C2, rel=1e-4)


def test_tillvaxt_bara_for_traden_som_tas_bort():
    m = _mark(_skogsscenario(bevarat=(100, 100, 25)))
    hel = _mark(_skogsscenario())
    assert "Markkol (SOC)" not in m and "Förna och död ved (DOM)" not in m
    assert m["Biomassa"] == pytest.approx(hel["Biomassa"] * 0.75)
    assert m["Förlorad skogstillväxt"] == pytest.approx(hel["Förlorad skogstillväxt"] * 0.75)
    assert "Förlorad skogstillväxt" not in _mark(_skogsscenario(bevarat=(0, 0, 100)))


def test_horisonten_ar_last_till_50_ar():
    assert mark_modul.horisont(fb) == 50
    s = _skogsscenario()
    hel = _mark(s)
    s["parametrar"]["mark.horisont"] = 40
    assert _mark(s)["Förlorad skogstillväxt"] == pytest.approx(hel["Förlorad skogstillväxt"])
    assert "mark.horisont" not in fran_json(json.dumps(s), fb)["parametrar"]


def test_kartans_traed_far_tillvaxt_nar_biomassan_raknas():
    s = exempel(fb)
    s["mark"]["overgangar"] = []
    y = {"id": "0", "grupp": "g", "klass": "byggnad", "start": 2028, "slut": 2029,
         "soc_t": 10.0, "dom_t": 1.0, "bio_t": 4.0, "ha": 1.0}
    s["mark"]["karta"] = {"bio": "nej", "ytor": [y]}
    assert "Förlorad skogstillväxt" not in _mark(s)
    s["mark"]["karta"]["bio"] = "utslapp"
    s["parametrar"]["mark.karta_forlust_bio"] = 50.0
    m = _mark(s)
    f = mark_modul.tillvaxt_per_t_bio(fb, s)
    d = fb.skogskurva("befintlig_skog|forest|mixed|natural|40")
    c0 = float(d.loc[d["ar"] == 0, "projekt_ekosystem_tC_ha"].iloc[0])
    assert f == pytest.approx(mark_modul.tillvaxt_per_ha(fb, "Blandskog", 40) / (c0 * fb.param("mark.skog_andel_bio")))
    assert m["Biomassa"] == pytest.approx(4.0 * 0.5 * C2)
    assert m["Förlorad skogstillväxt"] == pytest.approx(4.0 * 0.5 * f)
    # under byggåren, som kolförlusten
    lang = berakna(s).lang
    assert set(lang[lang["delpost"] == "Förlorad skogstillväxt"]["ar"]) == {2028, 2029}
    # val av skogstyp och ålder sparas och ger tallens respektive äldre skogs kurva
    s["mark"]["karta"].update(skog="Tallskog", skogsalder=80)
    assert mark_modul.karta_skog(fb, fran_json(till_json(s), fb)) == ("Tallskog", 80)
    assert _mark(s)["Förlorad skogstillväxt"] != pytest.approx(m["Förlorad skogstillväxt"])
