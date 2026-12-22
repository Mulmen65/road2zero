"""Kolet i marken per 10 m-ruta (Malmöutdraget av kolkartan) och förlusten i den exploaterade ytan."""
import json

import pytest

from gemensamt import kolkarta
from road2zero import crb
from road2zero.engine import berakna
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.factlib import ladda
from road2zero.modules import mark as mark_modul
from road2zero.scenario import fran_json, till_json

pytestmark = pytest.mark.skipif(not kolkarta.finns(), reason="kartunderlaget saknas")


def ruta(lon, lat, d=0.0009):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


def test_projektion_fram_och_tillbaka():
    N, E = kolkarta.fram(55.6095, 13.0007)
    lat, lon = kolkarta.bak(N, E)
    assert (lat, lon) == pytest.approx((55.6095, 13.0007), abs=1e-9)
    assert 370000 < E < 380000 and 6160000 < N < 6170000


def test_overlapp_raknas_en_gang_och_hal():
    m = kolkarta.ladda()
    a, b = ruta(13.065, 55.5715), ruta(13.0654, 55.5718)
    per, alla = kolkarta.ytor([("a", a), ("b", b)], m)
    ena = kolkarta.pooler(kolkarta.rutor(a, m), m)
    assert per["a"] == ena
    assert len(alla) == round((per["a"]["ha"] + per["b"]["ha"]) * 100)
    inre = ruta(13.0653, 55.5718, 0.0003)
    hal = {"type": "Polygon", "coordinates": [a["coordinates"][0], inre["coordinates"][0]]}
    assert kolkarta.pooler(kolkarta.rutor(hal, m), m)["ha"] == pytest.approx(ena["ha"] - kolkarta.pooler(kolkarta.rutor(inre, m), m)["ha"])
    utanfor = ruta(18.0, 59.3)
    assert len(kolkarta.rutor(utanfor, m)) == 0


def test_crb_ger_markkol_i_markkategorin():
    hus = {"feature_category": "Byggnad", "status": "planned", "building_type": "flerbostadshus", "bta": 5000,
           "construction_start_year": 2030, "construction_end_year": 2031}
    park = {"feature_category": "Anläggning", "status": "planned", "area_m2": 8000,
            "construction_start_year": 2030, "construction_end_year": 2031}
    d = {"format": "klimatanalys-project", "format_version": "1.0.0", "project": {"name": "Prov"}, "data_files": [
        {"name": "Plan", "features": [
            {"geojson": {"geometry": ruta(13.065, 55.5715), "properties": {}}, "db_fields": hus},
            {"geojson": {"geometry": ruta(13.0654, 55.5718), "properties": {"grupp": "Park och grönytor"}}, "db_fields": park}]}]}
    d = crb.las(json.dumps(d).encode())
    g = []
    rader, bort = crb.grupper(d, [0], 2030, 2031, g)
    assert [x[1] for x in g] == ["byggnad", "anläggning"]
    tot = kolkarta.berika(rader, g)
    assert tot["ha"] > 0 and tot["soc_t"] > 0
    fb = ladda()
    s = crb.skapa(d, rader, bort, "Malmö", [0], fb, g)
    assert len(s["crb_import"]["geojson"]["features"]) == 2
    res = berakna(s)
    mark = res.lang[res.lang["kategori"] == "Förändrad markanvändning"]
    c2 = fb.param("allm.c_till_co2")
    from road2zero.modules.mark import TILLVAXT, tillvaxt_yta
    momentan = mark[mark["delpost"] != TILLVAXT]["t"].sum()
    assert momentan == pytest.approx((tot["soc_t"] + tot["dom_t"]) * c2)
    # skog enligt NMD ger förlorad tillväxt även när biomassan inte räknas (0.41.0)
    assert tot["skog"] and mark[mark["delpost"] == TILLVAXT]["t"].sum() == pytest.approx(
        tillvaxt_yta(fb, s, {"skog": tot["skog"]})[0], rel=1e-9)
    assert set(mark["ar"]) == {2030, 2031}
    # biomassan som utsläpp och lägre andel markkol
    s["mark"]["karta"]["bio"] = "utslapp"
    s["parametrar"]["mark.karta_forlust_soc"] = 50.0
    mark = berakna(s).lang.query("kategori == 'Förändrad markanvändning'")
    tillvaxt = tillvaxt_yta(fb, s, {"skog": tot["skog"]})[0]       # NMD:s skog, inte biomassan per ton
    assert tillvaxt > 0
    assert mark["t"].sum() == pytest.approx((tot["soc_t"] * 0.5 + tot["dom_t"] + tot["bio_t"]) * c2 + tillvaxt)
    assert mark[mark["delpost"] == mark_modul.TILLVAXT]["t"].sum() == pytest.approx(tillvaxt)
    # sparas och öppnas som JSON och Excel
    assert berakna(fran_json(till_json(s), fb)).lang["t"].sum() == pytest.approx(berakna(s).lang["t"].sum())
    assert fran_excel(till_excel({"A": s}), fb)["A"]["mark"]["karta"] == s["mark"]["karta"]


def test_aldre_fil_far_tom_karta():
    s = json.loads(till_json(crb.tomt(ladda())))
    del s["mark"]["karta"]
    assert fran_json(json.dumps(s))["mark"]["karta"] == {"ytor": [], "bio": "nej"}


def test_bilmodell_som_kolkartan():
    m = kolkarta.bilmodell()
    assert m["n"] == 209 and m["r2"] > 0.6 and m["beta"][1] < 0 and m["beta"][2] > 0
    assert m["malmo_bph"] == pytest.approx(0.5813, abs=1e-4) and m["malmo_km"] == pytest.approx(11892)
    for t in (1, 10, 100, 1000):
        for d in (0, 5, 20):
            assert m["min"] <= kolkarta.bilar_per_hushall(t, d) <= m["max"]
    assert kolkarta.bilar_per_hushall(100, 2) < kolkarta.bilar_per_hushall(10, 8)


def test_lage_och_deso_for_ytor():
    fc = {"features": [{"geometry": ruta(13.065, 55.5715)}, {"geometry": ruta(13.0654, 55.5718)}]}
    lg = kolkarta.lage(fc)
    assert lg["i_malmo"] and 0 < lg["ha"] < 2 and 4 < lg["dist_km"] < 8
    assert sum(x["andel"] for x in lg["deso"]) == pytest.approx(1)
    v = kolkarta.deso_varden(lg["deso"])
    assert v["bph"] > 0 and v["km_deso"] > 5000
    assert kolkarta.lage({"features": [{"geometry": ruta(18.0, 59.3)}]})["i_malmo"] is False


def test_deso_klippta_mot_land():
    """Malmös DeSO på kartan går inte ut i havet: Ribersborg är bara landdelen (cirka 0,13 kvadratminuter i grader)."""
    from gemensamt import geodata
    d = geodata.per_kod()["1280C2710"]
    yta = 0.0
    for r in d["ringar"]:
        yta += abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]))) / 2
    assert yta * 1e6 < 200


def test_mobilitet_fran_lage_foljer_tathet_och_avstand():
    """Samma BTA nära Malmö C ger färre bilar per hushåll än i utkanten; värdena överlever Excel."""
    from road2zero.scenario import ny_andel, tomt
    fb = ladda()

    def scen(lon, lat):
        s = tomt(fb)
        s["byggnader"] = [ny_andel("flerbostadshus", "generisk", 50000, 2030)]
        s["crb_import"] = {"geojson": {"type": "FeatureCollection", "features": [{"geometry": ruta(lon, lat, 0.002)}]}}
        return s
    nara, langt = scen(13.003, 55.612), scen(13.065, 55.5715)
    a, b = kolkarta.mobilitet_fran_lage(nara), kolkarta.mobilitet_fran_lage(langt)
    assert a["bilmetod"] == "modell" and a["kmmetod"] == "deso"
    assert a["bilar_per_hushall"] < b["bilar_per_hushall"] and a["dist_km"] < b["dist_km"]
    nara["mobilitet"].update({k: v for k, v in a.items() if k not in ("tathet", "dist_km")})
    igen = fran_excel(till_excel({"A": nara}), fb)["A"]["mobilitet"]
    assert igen["bilar_per_hushall"] == pytest.approx(a["bilar_per_hushall"]) and igen["bilmetod"] == "modell"
    utanfor = scen(18.0, 59.3)
    assert kolkarta.mobilitet_fran_lage(utanfor) is None


def test_bilmodellen_foljer_bta_efter_excelmallen():
    """Importen räknade bilar per hushåll på för stor BTA (flera datalager); när Excel-mallen läggs ovanpå räknas tätheten om."""
    from road2zero.scenario import ny_andel, tomt
    fb = ladda()
    s = tomt(fb)
    s["byggnader"] = [ny_andel("flerbostadshus", "generisk", 150000, 2030)]
    s["crb_import"] = {"geojson": {"type": "FeatureCollection", "features": [{"geometry": ruta(13.003, 55.612, 0.002)}]}}
    s["mobilitet"].update({k: v for k, v in kolkarta.mobilitet_fran_lage(s).items() if k not in ("tathet", "dist_km")})
    stor = s["mobilitet"]["bilar_per_hushall"]
    s["byggnader"] = [ny_andel("flerbostadshus", "generisk", 50000, 2030)]
    kolkarta.uppdatera_bilmodell(s)
    assert s["mobilitet"]["bilar_per_hushall"] > stor
    s["mobilitet"].update(bilmetod="egen", bilar_per_hushall=0.3)
    kolkarta.uppdatera_bilmodell(s)
    assert s["mobilitet"]["bilar_per_hushall"] == 0.3


def test_bilmetoder_ur_excelmallen_ovanpa_crb():
    """Metoderna i mallen (0.43.0): DeSO ger DeSO:ns bilinnehav och körsträcka, Täthet och läge bilmodellen, P-tal P-talet."""
    from road2zero import excel_mall as em
    from road2zero.scenario import ny_andel, tomt
    fb = ladda()
    s = tomt(fb)
    s["byggnader"] = [ny_andel("flerbostadshus", "generisk", 50000, 2030)]
    s["crb_import"] = {"fil": "test.crb",
                       "geojson": {"type": "FeatureCollection", "features": [{"geometry": ruta(13.003, 55.612, 0.002)}]}}
    lg = kolkarta.lage(s["crb_import"]["geojson"])
    dv = kolkarta.deso_varden(lg["deso"])
    for metod, km, vantat_bph in (("deso", "deso", dv["bph"]), ("modell", "kommun", kolkarta.mobilitet_fran_lage(s)["bilar_per_hushall"]),
                                  ("ptal", "deso", 0.6)):
        t, _ = em.ovanpa(s, {"projekt": {}, "byggnader": [], "mobilitet": {"bilmetod": metod, "kmmetod": km, "ptal": 0.6}}, fb)
        kolkarta.uppdatera_bilmodell(t)
        assert t["mobilitet"]["bilar_per_hushall"] == pytest.approx(vantat_bph)
        k = fb.kommuner[fb.kommuner["kommun"] == t["projekt"]["kommun"]].iloc[0]
        assert t["mobilitet"]["km_per_bil"] == pytest.approx(dv["km_deso"] if km == "deso" else float(k["km_per_bil"]))
