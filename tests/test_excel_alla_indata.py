"""Alla indata som går att ange i verktyget går också att ange i Excel-mallen (0.43.0), utom kartans markkol per 10 m-ruta
och kolkartans val (de kommer ur CRB-filen och kolkartan).

Ett scenario där varje indata har ändrats skrivs till mallen och läses tillbaka; alla värden och resultatet ska vara desamma."""
import copy

import pytest

from road2zero import excel_mall as em
from road2zero.engine import berakna
from road2zero.factlib import ladda
from road2zero.konstanter import SKOTSEL, TRADSLAG
from road2zero.scenario import fran_json, standardprojekt, till_json

FB = ladda()

# Parametrar som också är egna fält i scenariot (motorn läser fältet) eller bara bygger faktabibliotekets personbilsbana:
# de står inte under Egna faktorer, eftersom ett eget värde där inte påverkar resultatet.
DUBBLETTER = ("mob.mix.", "mob.phev_eldrift", "mob.bensin.fossil", "mob.diesel.fossil", "mob.trafikokning", "mob.km_riket", "off.",
              "flyg.per_inv", "allm.personer_per_hushall", "allm.bta_per_hushall", "fjv.startvarde", "ovr.hushall_total",
              "el.startvarde_egen")


def _allt_andrat() -> dict:
    s = standardprojekt(FB)
    s["projekt"]["namn"] = "Rundtur"
    for f, v in s["utveckling"]["takt"].items():
        s["utveckling"]["takt"][f] = [round(x - 0.37, 4) for x in v]
    s["utveckling"].update({"el_val": "egen", "anl_foljer_betong": False, "ovrig_foljer_bilprod": False})
    s["hushall"].update({"personer_per_hushall": 2.33, "bta_per_hushall": 97.0})
    s["fjarrvarme"] = {"bana": "kurva", "startvarde": 91.0, "egen_kurva": {"startvarde": 101.0, "minskning": 42.0,
                                                                           "form": "exponentiell", "start_ar": 2028, "slut_ar": 2046}}
    m = s["mobilitet"]
    m.update({"bilmetod": "ptal", "ptal": 0.7, "bilar_per_hushall": 0.7, "kmmetod": "egen", "km_per_bil": 11111.0,
              "kommunvarden": False, "phev_eldrift": 0.41, "bensin_fossil": 0.8, "diesel_fossil": 0.81})
    m["mix"] = {k: v for k, v in zip(m["mix"], [0.3, 0.3, 0.1, 0.15, 0.14, 0.01])}
    s["mat"].update({"kalibrering": False, "omstallning": True, "malar": 2040})
    for p in s["mat"]["avtryck"]:
        s["mat"]["avtryck"][p] = round(s["mat"]["avtryck"][p] * 1.1, 3)
    for p in s["ovrig"]["varden"]:
        s["ovrig"]["varden"][p] = round(s["ovrig"]["varden"][p] * 0.9, 4)
    s["flyg"]["per_inv"] = 0.55
    s["offentlig"].update({"konsumtion": 0.8, "investeringar": 2.0, "andel": 0.2})
    s["budget"].update({"temperatur": "1,7", "sannolikhet": 67, "niva": 2})
    s["budget"]["yta"] = {"kalla": "forster", "temperatur": "1,6", "metan": 20.0, "sannolikhet": 67, "slutar": 2045,
                          "omrade": "Skåne", "kategorier": ["Förändrad markanvändning", "Mobilitet och transport", "Energi"],
                          "andelar": {"Energi": 7.5, "Förändrad markanvändning": 4.0}}
    s["mark"]["overgangar"] = [{"fran": "Åkermark", "till": "Bebyggd kvartersmark", "ha": 2.0, "ar": 2031,
                                "tradslag": list(TRADSLAG)[0], "skotsel": list(SKOTSEL)[0], "skogsalder": 40, "foradlingsvinst": 0,
                                "bevarat_soc": 30.0, "bevarat_dom": 10.0, "bevarat_bio": 5.0}]
    s["mark"]["pooler"] = {"Åkermark": {"soc": 55.0, "dom": 2.0, "bio": 1.0}}
    s["mark"]["bevarande"] = {"Park": {"soc": 80.0, "dom": 70.0, "bio": 10.0}}
    s["negativa"]["biokol"] = [{"gropar": 120.0, "ar": 2032, "certifierat": False}]
    s["negativa"]["trad"] = [{"antal": 300.0, "planteringsar": 2033}]
    s["parametrar"] = {}
    for _, r in FB.parametrar.iterrows():
        try:
            v = float(r["varde"])
        except (TypeError, ValueError):
            continue
        if not r["id"].startswith(DUBBLETTER):
            s["parametrar"][r["id"]] = round(v * 1.07 + 0.001, 6)
    s["geografi"]["kommentar"] = "anteckning"
    return fran_json(till_json(s), FB)


def _lov(d, p=""):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _lov(v, f"{p}/{k}" if p else k)
    elif isinstance(d, list) and d and isinstance(d[0], dict):
        for i, v in enumerate(d):
            yield from _lov(v, f"{p}[{i}]")
    else:
        yield p, d


def _lika(a, b) -> bool:
    if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return abs(float(a) - float(b)) < 1e-6
    return a == b


def test_alla_indata_genom_mallen():
    original = _allt_andrat()
    tillbaka = em.fran_mall(em.till_mall({"A": original}, FB), FB)["A"]
    a, b = dict(_lov(original)), dict(_lov(tillbaka))
    fel = [(p, v, b.get(p, "<saknas>")) for p, v in a.items()
           if not p.startswith(("crb_import", "mark/karta", "modellversion")) and not _lika(v, b.get(p, "<saknas>"))]
    assert not fel, "Följer inte med genom Excel-mallen: " + "; ".join(f"{p}: {v!r} -> {w!r}" for p, v, w in fel[:10])
    ra, rb = berakna(original, FB), berakna(tillbaka, FB)
    assert ra.netto(3) == pytest.approx(rb.netto(3), rel=1e-9)
    assert ra.lang["t"].sum() == pytest.approx(rb.lang["t"].sum(), rel=1e-9)


def test_mobilitetens_egna_faktorer_finns_i_mallen():
    rader = {r[0] for r in em._vardeblad(FB)["Egna faktorer"] if r[0]}
    for pid in ("mob.livslangd", "mob.kaross", "mob.batteri_kwh", "mob.batteri_ef", "mob.underhall", "mob.mj_per_km",
                "mob.kwh_per_km", "mob.laddverkningsgrad", "mob.ovrigt", "mob.bensin.ttw", "mob.biogas.bio"):
        assert f"parametrar/{pid}" in rader
    assert not any(r.startswith(("parametrar/mob.mix.", "parametrar/off.")) for r in rader)


def test_bilmetod_kommun_och_tom_cell():
    """Metoden Kommunens värde ger kommunens värde även om cellen för värdet är ifylld; en tom metod med ifyllt värde ger eget."""
    s = _allt_andrat()
    s["mobilitet"].update({"bilmetod": "kommun", "kmmetod": "egen", "km_per_bil": 9000.0})
    t = em.fran_mall(em.till_mall({"A": s}, FB), FB)["A"]["mobilitet"]
    k = FB.kommuner[FB.kommuner["kommun"] == s["projekt"]["kommun"]].iloc[0]
    assert t["bilmetod"] == "kommun" and t["bilar_per_hushall"] == pytest.approx(float(k["bilar_per_hushall"]))
    assert t["kmmetod"] == "egen" and t["km_per_bil"] == pytest.approx(9000.0)
    assert t["kommunvarden"] is False


def test_ptal_ovanpa_crb():
    """Mallen ovanpå ett scenario (till exempel en inläst CRB-fil): metoden P-tal sätter bilar per hushåll."""
    bas = _allt_andrat()
    bas["mobilitet"].update({"bilmetod": "egen", "bilar_per_hushall": 1.1})
    ra = em.lasa_mall(em.till_mall({"A": bas}, FB), FB)["A"]
    ra["mobilitet"] = {"bilmetod": "ptal", "ptal": 0.4}
    s, _ = em.ovanpa(bas, ra, FB)
    assert s["mobilitet"]["bilmetod"] == "ptal" and s["mobilitet"]["bilar_per_hushall"] == pytest.approx(0.4)


def test_kolforrad_kompletteras():
    s = _allt_andrat()
    data = em.till_mall({"A": s}, FB)
    from openpyxl import load_workbook
    import io
    wb = load_workbook(io.BytesIO(data))
    ws = wb[em.MARKBLAD]
    for rad in ws.iter_rows(min_row=2):
        if rad[0].value == "mark/pooler/Betes- och gräsmark/soc":
            rad[4].value = 80
    buf = io.BytesIO()
    wb.save(buf)
    t = em.fran_mall(buf.getvalue(), FB)["A"]["mark"]["pooler"]
    std = FB.markpooler.set_index("marktyp").loc["Betes- och gräsmark"]
    assert t["Betes- och gräsmark"] == {"soc": 80.0, "dom": float(std["dom_tc_ha"]), "bio": float(std["bio_tc_ha"])}


def test_ytornas_installningar_och_ytor():
    """Ytornas inställningar i 0 Projekt slås ihop med bladet 3b Ytor (bladet ersätter dem inte)."""
    s = _allt_andrat()
    s["mark"]["karta"]["omraden"] = {"fil": "x.crb", "ytor": [{"id": "1", "namn": "Yta 1", "bostader": 100, "start": 2030,
                                                                 "slut": 2035, "ha": 2.0}],
                                     "valda": ["1"], "start": 2031, "slut": 2040, "bygger": False}
    ra = em.lasa_mall(em.till_mall({"A": s}, FB), FB)["A"]
    o = ra["mark"]["karta"]["omraden"]
    assert o["bygger"] is False and o["start"] == 2031 and o["slut"] == 2040
    assert [y["id"] for y in o["ytor"]] == ["1"] and o["valda"] == ["1"]
    bas = copy.deepcopy(s)
    bas["mark"]["karta"]["omraden"]["bygger"] = True
    ut, _ = em.ovanpa(bas, ra, FB)
    assert ut["mark"]["karta"]["omraden"]["bygger"] is False and ut["mark"]["karta"]["omraden"]["slut"] == 2040
