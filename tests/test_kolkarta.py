"""Kolet i marken per 10 m-ruta (Malmöutdraget av kolkartan) och förlusten i den exploaterade ytan."""
import json

import pytest

from gemensamt import kolkarta
from road2zero import crb
from road2zero.engine import berakna
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.factlib import ladda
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
    assert mark["t"].sum() == pytest.approx((tot["soc_t"] + tot["dom_t"]) * c2)
    assert set(mark["ar"]) == {2030, 2031}
    # biomassan som utsläpp och lägre andel markkol
    s["mark"]["karta"]["bio"] = "utslapp"
    s["parametrar"]["mark.karta_forlust_soc"] = 50.0
    mark = berakna(s).lang.query("kategori == 'Förändrad markanvändning'")
    assert mark["t"].sum() == pytest.approx((tot["soc_t"] * 0.5 + tot["dom_t"] + tot["bio_t"]) * c2)
    # sparas och öppnas som JSON och Excel
    assert berakna(fran_json(till_json(s), fb)).lang["t"].sum() == pytest.approx(berakna(s).lang["t"].sum())
    assert fran_excel(till_excel({"A": s}), fb)["A"]["mark"]["karta"] == s["mark"]["karta"]


def test_aldre_fil_far_tom_karta():
    s = json.loads(till_json(crb.tomt(ladda())))
    del s["mark"]["karta"]
    assert fran_json(json.dumps(s))["mark"]["karta"] == {"ytor": [], "bio": "nej"}
