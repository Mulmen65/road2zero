"""Ytor per scenario (Karta & områden): planerade markytor ur en CRB-fil som scenarierna väljer bland."""
import json

import pytest

from road2zero import omraden
from road2zero.engine import berakna
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.factlib import ladda
from road2zero.scenario import exempel, fran_json, till_json

from gemensamt import kolkarta


def ruta(lon, lat, d=0.003):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d / 2], [lon, lat + d / 2], [lon, lat]]]}


def crb_fil(klass="Mark"):
    """Tre planerade markytor i Gävle (som översiktsplanens utbyggnadsområden) och en befintlig yta som inte ska med."""
    feats = []
    for i, (namn, lon) in enumerate([("B.B.1", 17.270), ("B.B.2", 17.280), ("B.B.2", 17.290), ("X", 17.300)]):
        feats.append({"geojson": {"type": "Feature", "id": f"yta{i}", "geometry": ruta(lon, 60.660),
                                  "properties": {"BETECKNING": namn, "BETECKNI_1": "Norr" if i == 0 else None,
                                                 "featureCategory": klass, "status": "planned" if i < 3 else "existing",
                                                 "area_m2": 10_000.0 * (i + 1)}},
                      "db_fields": {"feature_category": klass, "status": "planned" if i < 3 else "existing",
                                    "area_m2": 10_000.0 * (i + 1)}})
    return {"format": "klimatanalys-project", "format_version": "1.0.0", "app_version": "3.0.4",
            "project": {"name": "Översiktsplan"}, "data_files": [{"name": "Ytor", "features": feats}]}


def test_kandidater_ur_markytor():
    d = crb_fil()
    y = omraden.kandidater(d)
    assert [x["id"] for x in y] == ["yta0", "yta1", "yta2"]            # befintlig yta utesluten
    assert [x["namn"] for x in y] == ["B.B.1 Norr", "B.B.2 (1)", "B.B.2 (2)"]  # samma namn skiljs åt
    assert y[1]["area_m2"] == 20_000
    with pytest.raises(ValueError):
        omraden.las(json.dumps({**d, "data_files": [{"name": "x", "features": []}]}).encode())


def test_valda_ytor_ersatter_crb_ytan_i_berakningen():
    fb = ladda()
    s = exempel(fb)
    s["mark"]["karta"] = {"ytor": [{"id": "0", "grupp": "CRB", "klass": "byggnad", "start": 2030, "slut": 2031,
                                    "soc_t": 100.0, "dom_t": 10.0, "bio_t": 0.0, "ha": 1.0}], "bio": "nej"}
    ytor = [dict(y, ha=2.0, soc_t=300.0, dom_t=30.0, bio_t=50.0) for y in omraden.kandidater(crb_fil())]
    omraden.satt_ytor(s, ytor, "op.crb")
    assert omraden.kartytor(s)[0]["grupp"] == "CRB"                     # inga valda: CRB-ytan gäller
    mark0 = berakna(s).totalt_per_kategori()["Förändrad markanvändning"]
    omraden.valj(s, ["yta0", "yta2"], 2032, 2035)
    k = omraden.kartytor(s)
    assert [y["grupp"] for y in k] == ["B.B.1 Norr", "B.B.2 (2)"] and {(y["start"], y["slut"]) for y in k} == {(2032, 2035)}
    c2 = fb.param("allm.c_till_co2")
    mark1 = berakna(s).totalt_per_kategori()["Förändrad markanvändning"]
    assert mark1 - mark0 == pytest.approx((2 * 330 - 110) * c2, rel=1e-6)   # SOC och DOM, biomassan räknas inte (bio = nej)
    assert len(omraden.geojson(s)["features"]) == 2
    omraden.valj(s, [])
    assert omraden.kartytor(s)[0]["grupp"] == "CRB" and omraden.geojson(s) is None


def test_standardar_ur_byggnaderna():
    fb = ladda()
    s = exempel(fb)
    a = min(int(b["forsta_ar"]) for b in s["byggnader"])
    assert omraden.standard_ar(s)[0] <= a
    omraden.satt_ytor(s, omraden.kandidater(crb_fil()))
    omraden.valj(s, ["yta1"])
    y = omraden.kartytor(s)[0]
    assert (y["start"], y["slut"]) == omraden.standard_ar(s)


def test_valet_sparas_som_json_och_excel():
    fb = ladda()
    s = exempel(fb)
    ytor = [dict(y, ha=1.5, soc_t=200.0, dom_t=20.0, bio_t=40.0) for y in omraden.kandidater(crb_fil())]
    omraden.satt_ytor(s, ytor, "op.crb")
    omraden.valj(s, ["yta1"], 2030, 2034)
    s2 = fran_json(till_json(s), fb)
    assert omraden.kartytor(s2) == omraden.kartytor(s)
    s3 = fran_excel(till_excel({"A": s}), fb)["A"]
    assert omraden.kartytor(s3) == omraden.kartytor(s)
    assert berakna(s3).totalt_per_kategori()["Förändrad markanvändning"] == pytest.approx(
        berakna(s).totalt_per_kategori()["Förändrad markanvändning"])


def test_ny_ytfil_behaller_valda_som_finns_kvar():
    s = exempel(ladda())
    omraden.satt_ytor(s, omraden.kandidater(crb_fil()))
    omraden.valj(s, ["yta0", "yta1"])
    omraden.satt_ytor(s, [y for y in omraden.kandidater(crb_fil()) if y["id"] != "yta1"])
    assert omraden.omr(s)["valda"] == ["yta0"]


@pytest.mark.skipif(not kolkarta.nagot_utdrag(), reason="kartunderlaget saknas")
def test_gavleytor_far_kol_ur_kolkartan():
    from gemensamt import ui_omraden
    ytor = ui_omraden._las.__wrapped__(json.dumps(crb_fil()).encode())
    assert all(y["kol"] and y["ha"] > 0 and y["soc_t"] > 0 for y in ytor)
