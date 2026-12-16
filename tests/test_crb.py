"""Regressionsfall för CRB-import, projektbudget och den privata budgetvyn."""
import io
import json
from zipfile import ZipFile

import pytest

from gemensamt import malmo_budget
from road2zero import crb
from road2zero.engine import berakna
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.factlib import ladda


def objekt(klass="Byggnad", status="planned", grupp=None, **db):
    return {"geojson": {"properties": {"grupp": grupp}},
            "db_fields": {"feature_category": klass, "status": status, **db}}


def projekt():
    hus = {"building_type": "flerbostadshus", "material_type": "trä"}
    lager = [{"name": "Plan", "is_active": True, "features": [
        objekt(**hus, bta=120), objekt(**hus, bta=80.5), objekt(building_type="skola", bya=400),
        objekt("Anläggning", grupp="Park och grönytor", area_m2=800),
        objekt("Anläggning", grupp="Okänd yta", area_m2=50),
        objekt(**hus, bta=80, status="existing"), objekt(**hus, bta=200, scenario_id="alternativ")]},
        {"name": "Alternativ", "is_active": False, "features": [objekt(**hus, bta=9999)]}]
    d = {"format": "klimatanalys-project", "format_version": "1.0.0", "app_version": "3.0.4",
         "project": {"name": "Testplan"}, "data_files": lager, "calculation_results": [{"total": 999999}]}
    return crb.las(json.dumps(d).encode("utf-8-sig"))


def test_import_mangder_och_budget():
    d = projekt()
    rader, bort = crb.grupper(d, [0, 0], 2030, 2034)
    assert sum(bort.values()) == 2
    skola = next(r for r in rader if r["grupp"] == "skola")
    assert (skola["saknas"], skola["mangd"], skola["bya_utan_bta"]) == (1, 0, 400)
    skola["tillagg"] = 750
    fb = ladda()
    s = crb.skapa(d, rader, bort, "Malmö", [0], fb)
    assert len(s["byggnader"]) == 2
    hus = s["byggnader"][0]
    assert (hus["bta"], hus["stomme"], hus["forsta_ar"], hus["sista_ar"]) == (200.5, "tra_bau", 2030, 2034)
    assert [r["yta_m2"] for r in s["anlaggning"]["ytor"]] == [800]
    res = berakna(s)
    assert res.bta_totalt() == 950.5 and res.budget["stadsdel_t"] > 0
    sparat = fran_excel(till_excel({"B": s}), fb)["B"]
    assert berakna(sparat).netto(3) == pytest.approx(res.netto(3))
    assert sparat["crb_import"]["undantagna"] == bort


def test_filens_byggperiod_och_ogiltiga_ar():
    d = projekt()
    rad = d["data_files"][0]["features"][0]["db_fields"]
    rad.update(construction_start_year=2029, construction_end_year=2031)
    rader, _ = crb.grupper(d, [0], 2027, 2027)
    assert (rader[0]["start"], rader[0]["slut"]) == (2029, 2031)
    rad["construction_end_year"] = 2028
    with pytest.raises(ValueError, match="Slutår"):
        crb.grupper(d, [0], 2027, 2027)
    with pytest.raises(ValueError, match="CRB-formatversion"):
        crb.las(b'{"format":"klimatanalys-project","format_version":"2.0"}')


def test_budgetarkiv_kraver_originalsidan():
    with pytest.raises(ValueError, match="ZIP"):
        malmo_budget.fran_zip(b"")
    fil = io.BytesIO()
    with ZipFile(fil, "w") as z:
        z.writestr("kolkarta/budget.html", "<html></html>")
    with pytest.raises(ValueError, match="kodversion"):
        malmo_budget.fran_zip(fil.getvalue())


def test_generell_anlaggningstyp_doljer_inte_kand_grupp():
    d = projekt()
    d["data_files"][0]["features"] = [
        {"geojson": {"properties": {"grupp": "Gator och stråk", "anlaggningstyp": "Övrig anläggning"}},
         "db_fields": {"feature_category": "Anläggning", "status": "planned", "area_m2": 300}},
        {"geojson": {"properties": {"grupp": "Vattenytor", "anlaggningstyp": "Övrig anläggning"}},
         "db_fields": {"feature_category": "Anläggning", "status": "planned", "area_m2": 40}}]
    rader, _ = crb.grupper(d, [0], 2030, 2034)
    typer = {r["grupp"]: (r["typ"], r["mangd"]) for r in rader}
    assert typer == {"Gator och stråk": ("lokalgata", 300), "Övrig anläggning": ("", 40)}
