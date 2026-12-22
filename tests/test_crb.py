"""Regressionsfall för CRB-import, projektbudget och den privata budgetvyn."""
import io
import json
from pathlib import Path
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


def _hus(id_, bta, **p):
    return {"geojson": {"id": id_, "properties": {"id": id_, **p}},
            "db_fields": {"feature_category": "Byggnad", "status": "planned", "building_type": "flerbostadshus", "bta": bta}}


def test_filens_nyckeltal_for_bygg_och_energi():
    """Byggpåverkan och energi per m² BTA följer med ur objektens egenskaper eller ur filens sparade beräkning."""
    rader_ber = [{"year": 2050, "calc_dimension": "energy", "activity_id": "energy.district_heating", "quantity": 6363.0},
                 {"year": 2050, "calc_dimension": "energy", "activity_id": "energy.electricity", "quantity": 900.0},
                 {"year": 2040, "calc_dimension": "energy", "activity_id": "energy.electricity", "quantity": 450.0}]
    d = {"format": "klimatanalys-project", "format_version": "1.0.0", "project": {"name": "Nyckeltal"},
         "data_files": [{"name": "Plan", "features": [
             _hus("a", 100), _hus("b", 300, bygg_kg_co2e_m2=300, fjv_kwh_m2_bta=60, el_kwh_m2_bta=10),
             {**_hus("c", 50), "db_fields": {**_hus("c", 50)["db_fields"], "building_type": "skola"}}]}],
         "calculation_results": [{"object_results": [
             {"feature_id": "a", "feature_category": "Byggnad", "parameters": {"bta": 100, "material_factor_kg_co2_per_m2": 280},
              "rows": rader_ber}]}]}
    d = crb.las(json.dumps(d).encode())
    rader, _ = crb.grupper(d, [0], 2030, 2034)
    hus = next(r for r in rader if r["grupp"] == "flerbostadshus")
    assert hus["bygg_kg_m2"] == pytest.approx((280 * 100 + 300 * 300) / 400)
    assert hus["fjv_kwh_m2"] == pytest.approx((63.63 * 100 + 60 * 300) / 400)
    assert hus["el_kwh_m2"] == pytest.approx((9 * 100 + 10 * 300) / 400)
    skola = next(r for r in rader if r["grupp"] == "skola")
    assert "bygg_kg_m2" not in skola
    fb = ladda()
    s = crb.skapa(d, rader, {}, "Malmö", [0], fb)
    b = next(x for x in s["byggnader"] if x["typ"] == "flerbostadshus")
    assert (b["manuellt_kg_m2"], b["egen_fjv_kwh"], b["egen_el_kwh"]) == (
        hus["bygg_kg_m2"], hus["fjv_kwh_m2"], hus["el_kwh_m2"])
    utan = crb.skapa(d, rader, {}, "Malmö", [0], fb, nyckeltal=False)
    assert all(x["manuellt_kg_m2"] is None and x["egen_fjv_kwh"] is None for x in utan["byggnader"])


def test_nyckeltal_kravs_for_hela_gruppen():
    d = {"format": "klimatanalys-project", "format_version": "1.0.0", "project": {"name": "Delvis"},
         "data_files": [{"name": "Plan", "features": [_hus("a", 100), _hus("b", 100, bygg_kg_co2e_m2=300)]}]}
    rader, _ = crb.grupper(crb.las(json.dumps(d).encode()), [0], 2030, 2030)
    assert "bygg_kg_m2" not in rader[0]


def test_per_invanare_med_byggnad_och_energi():
    """Per invånare ingår alla kategorier, även Byggnad och Energi (0.34.0); de visas också per m² BTA."""
    from gemensamt.common import netto_i_enhet, per_m2_bta
    s = crb.skapa(projekt(), *crb.grupper(projekt(), [0], 2030, 2034), "Malmö", [0], ladda())
    r = berakna(s)
    tot = r.totalt_per_kategori()
    inv = max(r.invanare.values())
    assert netto_i_enhet(r, 3, "inv") == pytest.approx(r.netto(3) / inv)
    assert netto_i_enhet(r, 3, "m2") == pytest.approx(r.netto(3) * 1000 / r.bta_totalt())
    assert per_m2_bta(r)["Byggnad"] == pytest.approx(tot["Byggnad"] * 1000 / r.bta_totalt())


def test_klimatbudget_i_vald_enhet():
    """Klimatbudget i samma enheter som Jämförelse; alla kategorier, även Byggnad och Energi, i vald enhet (0.27.1)."""
    from road2zero import omradesbudget
    from gemensamt.ui_klimatbudget import i_vald_enhet
    s = crb.skapa(projekt(), *crb.grupper(projekt(), [0], 2030, 2034), "Malmö", [0], ladda())
    s.setdefault("budget", {})["yta"] = dict(omradesbudget.val(s), kategorier=["Byggnad", "Mobilitet och transport"])
    r = berakna(s)
    o = omradesbudget.berakna(r, ladda()) | {"_res": r}
    bygg = o["kategorier"]["Byggnad"]
    t = i_vald_enhet(o, "t")
    assert t["utslapp"] == pytest.approx(o["utslapp_t"]) and t["serie"][1].iloc[-1] == pytest.approx(o["utslapp_t"])
    inv = i_vald_enhet(o, "inv")
    n = max(r.invanare.values())
    assert inv["kategorier"] == ["Byggnad", "Mobilitet och transport"]
    assert inv["utslapp"] == pytest.approx(o["utslapp_t"] / n)
    u, b, e_ = inv["per_kategori"]["Byggnad"]
    assert e_ == "inv" and u == pytest.approx(bygg["utslapp_t"] / n) and b == pytest.approx(bygg["budget_t"] / n)
    assert inv["alla"]["Byggnad"][2] == "inv" and inv["alla"]["Energi"][1] == pytest.approx(inv["alla"]["Energi"][0] / n)
    assert inv["kvar"][1].iloc[-1] == pytest.approx((o["budget_t"] - o["utslapp_t"]) / n)
    ar = i_vald_enhet(o, "inv_ar")
    assert ar["budget"] == pytest.approx(o["budget_t"] / o["tabell"]["invanare"].sum())
    m2 = i_vald_enhet(o, "m2")
    assert m2["utslapp"] == pytest.approx(o["utslapp_t"] * 1000 / r.bta_totalt())


def test_kolinlagring_for_importerad_trastomme():
    """Importerade andelar med trästomme får kolinlagring även när filens byggpåverkan används."""
    rader, bort = crb.grupper(projekt(), [0], 2030, 2034)
    for r in rader:
        if r["klass"] == "byggnad":
            r["stomme"] = "tra_bast"
    s = crb.skapa(projekt(), rader, bort, "Malmö", [0], ladda())
    tra = [b for b in s["byggnader"] if b["stomme"] == "tra_bast"]
    assert tra
    r = berakna(s)
    kol = r.lang[(r.lang["kategori"] == "Negativa utsläpp")]["t"].sum()
    fb = ladda()
    vantat = sum(float(b["bta"]) for b in tra) * fb.param("bygg.virke_m3_m2") * fb.param("bygg.virke.limtra") / 1000
    assert kol == pytest.approx(-vantat, rel=1e-6)


def test_byte_av_stomme_och_klass_tar_bort_filens_egna_varden():
    """Ändrad stomme eller energiklass ska märkas: oförändrade egna värden (t.ex. från CRB-filen) tas bort."""
    from road2zero.scenario import ny_andel
    from gemensamt.ui_indata import _byt_bort_egna
    g = ny_andel("flerbostadshus", "generisk", 1000, 2030, energiklass="C", egen_el_kwh=9.0, egen_fjv_kwh=63.0,
                 manuellt_kg_m2=287.6)
    b = dict(g, stomme="tra_bast", energiklass="A")
    assert len(_byt_bort_egna(b, g)) == 2
    assert b["manuellt_kg_m2"] is None and b["egen_el_kwh"] is None and b["egen_fjv_kwh"] is None
    b = dict(g, energiklass="A", egen_el_kwh=5.0)            # nytt eget värde i samma ändring behålls
    _byt_bort_egna(b, g)
    assert b["egen_el_kwh"] == 5.0 and b["egen_fjv_kwh"] is None and b["manuellt_kg_m2"] == 287.6
    assert _byt_bort_egna(dict(g), g) == []


def test_andel_fjarrvarme_i_indata_slar_igenom_over_filens_varden():
    """Ändras andelen fjärrvärme i Indata ska det synas i Energi, även när filen gav egna kWh per m² BTA (0.28.1)."""
    from road2zero.scenario import exempel, ny_andel
    from gemensamt.ui_indata import _byt_bort_egna

    def energi(b):
        s = exempel()
        s["byggnader"] = [b]
        return berakna(s).totalt_per_kategori()["Energi"]

    g = ny_andel("flerbostadshus", "generisk", 10000, 2030, energiklass="C", egen_el_kwh=9.0, egen_fjv_kwh=63.0)
    b = dict(g, fjv_andel=0.0)                                  # all värme med värmepump i stället för fjärrvärme
    assert len(_byt_bort_egna(b, g)) == 1
    assert b["egen_el_kwh"] is None and b["egen_fjv_kwh"] is None
    from road2zero.modules.byggnader import energi_kwh_m2
    e = energi_kwh_m2(ladda(), b)
    assert e["fjv"] == 0 and e["el"] > 9.0
    assert energi(b) != pytest.approx(energi(dict(g, fjv_andel=0.0)))   # utan rättelsen hade Energi varit oförändrad
    assert energi(dict(g, fjv_andel=0.0)) == pytest.approx(energi(g))
    b2 = dict(g, fjv_andel=0.0, egen_fjv_kwh=0.0)              # eget värde ändrat i samma redigering behålls
    _byt_bort_egna(b2, g)
    assert b2["egen_fjv_kwh"] == 0.0 and b2["egen_el_kwh"] is None


def test_budgetvyn_ur_kolkartan_50():
    """Malmö kolkarta 5.0 eller 5.1 (om repot finns bredvid): budgetsidan byggs med alla modellskript och NMD inbäddade."""
    rot = Path(__file__).resolve().parents[2] / "malmo_kolkarta"
    if not (rot / "budget.html").exists():
        pytest.skip("Malmö kolkarta finns inte bredvid")
    try:
        html = malmo_budget.fran_mapp(rot)
    except ValueError:
        pytest.skip("kolkartan har en annan version än den granskade")
    assert '<script src="modell/' not in html and "PERSONBILSBANA" in html and "SKOGSTILLVAXT" in html and '"data/nmd.bin.gz"' in html
