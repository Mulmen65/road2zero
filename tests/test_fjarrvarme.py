"""Reduktionsbanor för köpt fjärrvärme i Plan och CityScenario."""
import json
import unittest
from pathlib import Path

from road2zero import crb
from road2zero.engine import berakna
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.factlib import ladda
from road2zero.jamforelse import lika_forutsattningar
from road2zero.kontext import Kontext
from road2zero.scenario import fran_json, standardprojekt, till_json, tomt

ROT = Path(__file__).resolve().parents[1]


class FjarrvarmeTest(unittest.TestCase):
    def test_sju_banor_fran_bryggar_till_slutar(self):
        fb = ladda()
        s = standardprojekt(fb)
        self.assertEqual(s["fjarrvarme"]["bana"], "malmo_1")
        for bana, bas, forsta, slut in [
            ("malmo_1", 107.7, 106.623, 84.617535765), ("malmo_0", 107.7, 107.7, 107.7),
            ("malmo_ccs2030", 107.7, 106.623, 30.245129162), ("malmo_ccs2035", 107.7, 106.623, 30.245129162),
            ("sverige_0", 55.4, 55.4, 55.4), ("sverige_2", 55.4, 54.292, 34.114230643),
            ("sverige_4", 55.4, 53.184, 20.797893869),
        ]:
            with self.subTest(bana=bana):
                s["fjarrvarme"]["bana"] = bana
                k = Kontext(fb, s)
                for ar, v in [(2020, bas), (2026, bas), (2027, forsta), (2050, slut), (2076, slut)]:
                    self.assertAlmostEqual(k.fjv(ar), v)
                    self.assertAlmostEqual(k.index("fjv", ar), v / bas)
                fryst = Kontext(fb, lika_forutsattningar(s, fb))
                self.assertAlmostEqual(fryst.fjv(2050), bas)

    def test_malmofallen_har_samma_fjarrvarmebana(self):
        """De tre fallen ligger i samma nät och ska ha samma klimatfaktor, annars är den rättvisa jämförelsen inte rättvis."""
        fb = ladda()
        paket = json.loads((ROT / "fall/malmofallen.json").read_text(encoding="utf-8"))["scenarier"]
        fall = [fran_json((ROT / "fall" / f).read_text(encoding="utf-8"), fb) for f in ("vastra_hamnen.json", "varvsstaden.json", "jagersro_smt.json")]
        for s in fall + [fran_json(json.dumps(paket[k]), fb) for k in "ABC"]:
            with self.subTest(fall=s["projekt"]["namn"]):
                k = Kontext(fb, s)
                self.assertEqual(s["fjarrvarme"]["bana"], "malmo_1")
                for ar, v in [(2026, 107.7), (2027, 106.623), (2050, 84.617535765)]:
                    self.assertAlmostEqual(k.fjv(ar), v)
                self.assertAlmostEqual(Kontext(fb, lika_forutsattningar(s, fb)).fjv(2050), 107.7)

    def test_ccs_i_arsresultat_och_sparade_scenarier(self):
        fb = ladda()
        s = standardprojekt(fb)
        self.assertEqual(fran_json((ROT / "fall/jagersro_smt.json").read_text())["fjarrvarme"]["bana"], "malmo_1")
        s["byggnader"][0].update(forsta_ar=2026, sista_ar=2026, egen_fjv_kwh=100)
        ursprung = berakna(s, fb).per_ar_och_kategori()
        for start in [2030, 2035]:
            s["fjarrvarme"]["bana"] = f"malmo_ccs{start}"
            tillbaka = fran_excel(till_excel({"A": s}), fb)["A"]
            self.assertEqual(fran_json(till_json(s))["fjarrvarme"], tillbaka["fjarrvarme"])
            k = Kontext(fb, tillbaka)
            resultat = berakna(tillbaka, fb).per_ar_och_kategori()
            self.assertAlmostEqual(ursprung.loc[start-1, "Energi"], resultat.loc[start-1, "Energi"])
            self.assertLess(resultat.loc[start, "Energi"], ursprung.loc[start, "Energi"])
            self.assertGreater(k.fjv(start-1), k.fjv(start))
            self.assertGreater(k.fjv(start), k.fjv(start+1))
            self.assertEqual(round(k.fjv(start), 1), {2030: 70.0, 2035: 66.6}[start])
            self.assertEqual(round(k.fjv(start+1), 1), {2030: 36.2, 2035: 34.5}[start])

    def test_crb_och_bakatreferens_for_aldre_egna_varden(self):
        fb = ladda()
        # Kommun kan vara ospecificerad vid CRB-import. Namnet räcker för standardprojektet.
        d = {"project": {"name": "Jägersro SMT"}, "format_version": "1.0", "data_files": []}
        rad = {"typ": "flerbostadshus", "klass": "byggnad", "stomme": "generisk", "mangd": 100,
               "start": 2027, "slut": 2027, "id": "1", "grupp": "Bostäder"}
        s = crb.skapa(d, [rad], {}, "Annan kommun", [], fb)
        self.assertEqual(Kontext(fb, s).utv.fjv_val, "malmo_1")
        s = tomt(fb)
        s["projekt"]["kommun"] = "Malmö"
        s["fjarrvarme"]["startvarde"] = 91
        s["utveckling"]["takt"]["fjv"] = [-3.0] * 8
        self.assertAlmostEqual(Kontext(fb, s).fjv(2030), 91 * .97**4)
        k = Kontext(fb, fran_json(json.dumps(s)))
        self.assertEqual(k.utv.fjv_val, "egen")
        self.assertAlmostEqual(k.fjv(2030), 91 * .97**4)


def test_cityscenario_val_av_ccs_galler_aktivt_scenario():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROT / "cityscenario/streamlit_app.py"), default_timeout=120)
    at.run()
    at.session_state["scenarier"]["A"] = standardprojekt()
    at.radio(key="r2z_meny").set_value("antaganden").run()
    assert not at.exception

    def meny():
        return next(w for w in at.selectbox if w.label == "Reduktionsbana för fjärrvärme")

    assert meny().value == "malmo_1"
    for val in ("malmo_ccs2030", "malmo_ccs2035"):
        meny().set_value(val).run()
        assert not at.exception
        assert at.session_state["scenarier"]["A"]["fjarrvarme"]["bana"] == val
    at.radio(key="scenario_val").set_value("B").run()
    assert not at.exception and meny().value == "egen"
    at.radio(key="scenario_val").set_value("A").run()
    assert not at.exception and meny().value == "malmo_ccs2035"


def test_egen_kurva_for_fjarrvarmen():
    """Egen kurva: startvärde, minskning till slutåret, form och årtal; sparas i JSON och Excel."""
    import pytest
    from road2zero.engine import berakna
    from road2zero.excel_indata import fran_excel, till_excel
    from road2zero.factlib import ladda
    from road2zero.kontext import Kontext
    from road2zero.scenario import exempel, fran_json, till_json
    fb = ladda()
    s = exempel()
    s["fjarrvarme"]["bana"] = "kurva"
    s["fjarrvarme"]["egen_kurva"] = {"startvarde": 60.0, "minskning": 80.0, "form": "linjar", "start_ar": 2030, "slut_ar": 2045}
    kx = Kontext(fb, s)
    assert kx.fjv(2029) == pytest.approx(60.0) and kx.fjv(2045) == pytest.approx(12.0) and kx.fjv(2060) == pytest.approx(12.0)
    assert kx.fjv(2037) == pytest.approx(60.0 * (1 - 0.8 * 8 / 16))
    s["fjarrvarme"]["egen_kurva"]["form"] = "exponentiell"
    kx = Kontext(fb, s)
    assert kx.fjv(2045) == pytest.approx(12.0)
    assert kx.fjv(2031) / kx.fjv(2030) == pytest.approx(kx.fjv(2041) / kx.fjv(2040))     # samma procent varje år
    s["fjarrvarme"]["egen_kurva"]["form"] = "logaritmisk"
    kx = Kontext(fb, s)
    assert kx.fjv(2045) == pytest.approx(12.0) and kx.fjv(2037) < 60.0 * (1 - 0.8 * 8 / 16)         # mer tidigt än linjärt
    r1 = berakna(s).totalt_per_kategori()["Energi"]
    s2 = fran_json(till_json(s), fb)
    assert s2["fjarrvarme"]["bana"] == "kurva" and s2["fjarrvarme"]["egen_kurva"]["form"] == "logaritmisk"
    s3 = next(iter(fran_excel(till_excel({"A": s}), fb).values()))
    assert s3["fjarrvarme"]["egen_kurva"] == s["fjarrvarme"]["egen_kurva"]
    assert berakna(s3).totalt_per_kategori()["Energi"] == pytest.approx(r1)
