"""0.41.0: den gemensamma personbilsbanan, ytor som bygger scenariot, bilar per yta och bladet Ytor i Excelmallen."""
import copy
import io

import pytest
from openpyxl import load_workbook

from road2zero import excel_mall as em
from road2zero import omraden
from road2zero import personbilsbana as pb
from road2zero.engine import berakna
from road2zero.factlib import ladda
from road2zero.scenario import fran_json, till_json, tomt


def test_bransledelen_foljer_naturvardsverket():
    """Elbilarnas takt är kalibrerad så att bränslet per fordonskm följer KR2026 vart femte år till 2050."""
    fb = ladda()
    nv = pb.nv_index(fb)
    t = pb.las_tabell()
    ref = t[t["variant"] == "referens"].set_index("ar")
    for y in (2030, 2035, 2040, 2045, 2050):
        assert ref.loc[y, "bransle_g"] / ref.loc[2026, "bransle_g"] == pytest.approx(nv[y], abs=2e-3), y
    # summan av delposterna, alla år, och senare elektrifiering ger högre utsläpp
    assert (ref[["bransle_g", "el_g", "fordon_g", "underhall_g"]].sum(axis=1) - ref["total_g"]).abs().max() < 1e-4
    sen = t[t["variant"] == "senare"].set_index("ar")
    assert sen.loc[2026, "total_g"] == pytest.approx(ref.loc[2026, "total_g"])
    assert all(sen.loc[y, "total_g"] > ref.loc[y, "total_g"] for y in (2030, 2040, 2050))


def test_tabellen_ar_aktuell():
    """data/personbil_bana.csv ska vara byggd med dagens faktabibliotek (kör verktyg/bygg_personbilsbana.py)."""
    fb = ladda()
    ny = pb.tabell(fb)
    gammal = pb.las_tabell()
    assert len(ny) == len(gammal)
    assert (ny["total_g"].values - gammal["total_g"].values).__abs__().max() < 1e-3


def test_motorn_raknar_som_tabellen():
    """Road2Zeros mobilitetsmodul ger samma g per fordonskm som tabellen som OP och kolkartan läser."""
    fb = ladda()
    s = pb.standardscenario(fb)
    ref = pb.bana(fb, s).set_index("ar")
    t = pb.las_tabell()
    t = t[t["variant"] == "referens"].set_index("ar")
    for y in (2026, 2035, 2050):
        assert ref.loc[y, "total_g"] == pytest.approx(t.loc[y, "total_g"], rel=1e-6)


def _ytor():
    def ruta(x):
        return {"type": "Polygon", "coordinates": [[[x, 55.57], [x + .002, 55.57], [x + .002, 55.572], [x, 55.572], [x, 55.57]]]}
    return [{"id": "a", "namn": "Yta A", "geometry": ruta(13.0), "bostader": 400, "arbetsplatser": 100, "start": 2030,
             "slut": 2034, "ha": 2.0, "soc_t": 200.0, "dom_t": 20.0, "bio_t": 10.0, "skog": {"114": 0.5},
             "ha_yta": 2.5, "tathet": 160.0, "dist_km": 2.0, "km": 9000.0, "bph": 0.30},
            {"id": "b", "namn": "Yta B", "geometry": ruta(13.01), "bostader": 100, "arbetsplatser": 0, "start": 2040,
             "slut": 2041, "ha": 1.0, "soc_t": 90.0, "dom_t": 9.0, "bio_t": 0.0, "skog": {},
             "ha_yta": 1.0, "tathet": 100.0, "dist_km": 6.0, "km": 12000.0, "bph": 0.55}]


def _scen():
    fb = ladda()
    s = tomt(fb)
    s["projekt"]["kommun"] = "Malmö"
    omraden.satt_ytor(s, _ytor(), "prov")
    omraden.valj(s, ["a", "b"])
    return fb, s


def test_ytor_bygger_scenariot():
    fb, s = _scen()
    assert omraden.bygger(s)
    b = omraden.byggbestand(s, fb)
    assert {x["yta"] for x in b} == {"a", "b"} and len(b) == 3          # b har inga arbetsplatser
    res = berakna(s)
    py = res.per_yta
    assert set(py["yta"]) == {"a", "b"}
    # varje yta byggs under sina egna år
    a = py[(py["yta"] == "a") & (py["kategori"] == "Byggnad")]
    assert set(a["ar"]) == set(range(2030, 2035))
    # markkol per yta och summan
    c2 = fb.param("allm.c_till_co2")
    mk = py[(py["kategori"] == "Förändrad markanvändning") & py["delpost"].str.startswith("Momentan")]
    assert mk.groupby("yta")["t"].sum()["b"] == pytest.approx(99.0 * c2)
    # förlorad skogstillväxt bara för ytan med skog, även när biomassan inte räknas
    from road2zero.modules.mark import TILLVAXT
    tv = py[py["delpost"] == TILLVAXT].groupby("yta")["t"].sum()
    assert set(tv.index) == {"a"} and tv["a"] > 0
    # summan per yta = resultatet för ytorna
    assert py["t"].sum() == pytest.approx(res.lang[res.lang["kategori"].isin(set(py["kategori"]))]["t"].sum(), rel=1e-9)


def test_bilar_per_yta():
    """Varje ytas hushåll får ytans bilar per hushåll och km per bil; ett eget värde ersätter läget."""
    fb, s = _scen()
    m = omraden.mobilitet_per_yta(s)
    assert m == {"a": (0.30, 9000.0), "b": (0.55, 12000.0)}
    mob0 = berakna(s).lang.query("kategori == 'Mobilitet och transport'")["t"].sum()
    s["mark"]["karta"]["omraden"]["ytor"][1]["egen_bph"] = 1.10
    assert omraden.mobilitet_per_yta(s)["b"] == (1.10, 12000.0)
    mob1 = berakna(s).lang.query("kategori == 'Mobilitet och transport'")["t"].sum()
    assert mob1 > mob0
    # bara yta a: inga bilar från yta b
    omraden.valj(s, ["a"])
    assert omraden.mobilitet_per_yta(s).keys() == {"a"}


def test_bladet_ytor_fram_och_tillbaka():
    fb, s = _scen()
    s2 = copy.deepcopy(s)
    omraden.valj(s2, ["b"])
    x = em.till_mall({"A": s, "B": s2}, fb)
    wb = load_workbook(io.BytesIO(x))
    ws = wb[em.YTOR_BLAD]
    hdr = [c.value for c in ws[2]]
    assert hdr[:2] == ["Id", "Yta"] and hdr[-2:] == ["Scenario A", "Scenario B"]
    assert [ws.cell(r, hdr.index("Scenario B") + 1).value for r in (3, 4)] == [None, "x"]
    # ändra i Excel: fler bostäder och egna bilar för yta a, ta bort b ur A
    ws.cell(3, hdr.index("Bostäder") + 1).value = 800
    ws.cell(3, hdr.index("Egna bilar per hushåll") + 1).value = 0.2
    ws.cell(4, hdr.index("Scenario A") + 1).value = None
    b = io.BytesIO()
    wb.save(b)
    ra = em.lasa_mall(b.getvalue(), fb)
    ut, _ = em.ovanpa(s, ra["A"], fb)
    o = omraden.omr(ut)
    assert o["valda"] == ["a"]
    a = next(y for y in o["ytor"] if y["id"] == "a")
    assert a["bostader"] == 800 and a["egen_bph"] == 0.2 and a["geometry"] and a["soc_t"] == 200.0
    assert omraden.mobilitet_per_yta(ut)["a"] == (0.2, 9000.0)
    # sparas och öppnas som JSON
    assert omraden.omr(fran_json(till_json(ut), fb))["ytor"] == o["ytor"]
    # utan bas: ytorna kommer bara ur bladet, utan geometri
    fm = em.fran_mall(b.getvalue(), fb)
    assert omraden.bygger(fm["A"]) and omraden.geojson(fm["A"]) is None
    berakna(fm["A"])


def test_aldre_fil_utan_bostader_bygger_inte():
    fb, s = _scen()
    for y in s["mark"]["karta"]["omraden"]["ytor"]:
        y.pop("bostader"); y.pop("arbetsplatser")
    s = fran_json(till_json(s), fb)
    assert not omraden.bygger(s) and omraden.byggbestand(s, fb) == s["byggnader"]


def test_foradlingsvinst_ar_tillval():
    """Nyplanterad skog räknas utan förädlingsvinst som standard; ett tillval höjer upptaget."""
    fb = ladda()
    from road2zero.modules.mark import foradlingsvinst, nyskog_kurva
    assert foradlingsvinst({}) == 0
    def tot(fv):
        d = fb.skogskurva(nyskog_kurva("cropland", "spruce", "natural", fv))
        return d[d["ar"] <= 50]["netto_arligt_tCO2_ha"].sum()
    assert nyskog_kurva("cropland", "spruce", "natural", 0).endswith("|")
    assert tot(20) > tot(10) > tot(0) > 0


def test_mallen_forst_sedan_crb_filen():
    """Läses mallen in före ytfilen behåller ytorna mallens bostäder, egna bilar och urval när CRB-filen läses in."""
    fb, s = _scen()
    x = em.till_mall({"A": s}, fb)
    wb = load_workbook(io.BytesIO(x))
    ws = wb[em.YTOR_BLAD]
    hdr = [c.value for c in ws[2]]
    ws.cell(3, hdr.index("Bostäder") + 1).value = 900
    ws.cell(3, hdr.index("Egen km per bil") + 1).value = 7000
    ws.cell(4, hdr.index("Scenario A") + 1).value = None
    b = io.BytesIO()
    wb.save(b)
    m = em.fran_mall(b.getvalue(), fb)["A"]
    assert omraden.geojson(m) is None
    omraden.satt_ytor(m, _ytor(), "ytor.crb")
    o = omraden.omr(m)
    a = next(y for y in o["ytor"] if y["id"] == "a")
    assert a["bostader"] == 900 and a["egen_km"] == 7000 and a["geometry"] and a["soc_t"] == 200.0 and o["valda"] == ["a"]
    assert omraden.geojson(m) is not None


def test_skog_som_tas_bort_per_yta():
    """0.42.0: en egen andel skog som tas bort per yta ersätter scenariots andel för ytans förlorade skogstillväxt."""
    from road2zero.modules.mark import TILLVAXT
    fb, s = _scen()

    def tillvaxt(sc):
        py = berakna(sc).per_yta
        return py[py["delpost"] == TILLVAXT].groupby("yta")["t"].sum().get("a", 0.0)

    hel = tillvaxt(s)
    assert hel > 0
    omraden.satt_skog_bort({"A": s}, "a", 50)
    assert tillvaxt(s) == pytest.approx(hel / 2, rel=1e-9)
    omraden.satt_skog_bort({"A": s}, "a", 0)
    assert tillvaxt(s) == 0.0
    # scenariots andel gäller inte en yta med egen andel, men övriga
    s.setdefault("parametrar", {})["mark.karta_forlust_bio"] = 40
    omraden.satt_skog_bort({"A": s}, "a", None)
    assert tillvaxt(s) == pytest.approx(hel * 0.4, rel=1e-9)
    omraden.satt_skog_bort({"A": s}, "a", 100)
    assert tillvaxt(s) == pytest.approx(hel, rel=1e-9)
    # bladet Ytor: kolumnen fram och tillbaka, tom cell = scenariots andel
    omraden.satt_skog_bort({"A": s}, "a", 25)
    x = em.till_mall({"A": s}, fb)
    wb = load_workbook(io.BytesIO(x))
    ws = wb[em.YTOR_BLAD]
    hdr = [c.value for c in ws[2]]
    k = hdr.index("Skog som tas bort (%)") + 1
    assert ws.cell(3, k).value == 25 and ws.cell(4, k).value is None
    ws.cell(3, k).value = None
    ws.cell(4, k).value = 0
    b = io.BytesIO()
    wb.save(b)
    ut, _ = em.ovanpa(s, em.lasa_mall(b.getvalue(), fb)["A"], fb)
    per = {y["id"]: y for y in omraden.omr(ut)["ytor"]}
    assert "skog_bort" not in per["a"] and per["b"]["skog_bort"] == 0
    assert omraden.omr(fran_json(till_json(ut), fb))["ytor"] == omraden.omr(ut)["ytor"]


def test_scenariofil_i_ytornas_filruta_kanns_igen():
    """En sparad scenariofil i Karta & områdens filruta ger en hänvisning till scenariots ruta, inte felet om CRB-formatet (0.44.1)."""
    import json
    from gemensamt.ui_omraden import _ar_scenariofil
    from road2zero.scenario import SCENARIOSET, standardprojekt, till_json
    s = standardprojekt(ladda())
    assert _ar_scenariofil(till_json(s).encode())
    assert _ar_scenariofil(json.dumps({"typ": SCENARIOSET, "scenarier": {}}).encode())
    assert not _ar_scenariofil(json.dumps({"format": "klimatanalys-project"}).encode())
    assert not _ar_scenariofil(b"inte json")
