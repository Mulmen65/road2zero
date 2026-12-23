"""Exemplen i exempel/, underlaget för förändrad markanvändning per yta och de inlästa filerna (0.45.0)."""
import io
import json
import zipfile

import pytest

from cityscenario import filer
from gemensamt import exempel, kolkarta
from road2zero import omraden
from road2zero.engine import berakna
from road2zero.factlib import ladda

FB = ladda()


def ruta(lon, lat, dlon, dlat):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + dlon, lat], [lon + dlon, lat + dlat], [lon, lat + dlat],
                                                [lon, lat]]]}


def test_tre_exempel_med_filer():
    ex = exempel.lista()
    assert [e["id"] for e in ex] == ["jagersro", "malmo_op2023", "gavle_bomhus"]
    for e in ex:
        (cn, cd), (xn, xd) = exempel.filer(e["id"])
        assert cn.endswith(".crb") and xn.endswith(".xlsx")
        assert json.loads(cd)["format"] == "klimatanalys-project"
        assert set(e["scenarier"]) == {"A", "B", "C"}


@pytest.fixture(scope="module")
def op():
    return exempel.scenarier("malmo_op2023", FB, kommunkod="1280")


def test_op_exemplet_valjer_ytor_och_ger_samma_resultat(op):
    sc, varningar = op
    assert not varningar
    v = {sid: omraden.omr(s)["valda"] for sid, s in sc.items()}
    assert len(v["A"]) == 36 and len(v["B"]) == 18 and len(v["C"]) == 18 and set(v["B"]) | set(v["C"]) == set(v["A"])
    assert all(omraden.bygger(s) for s in sc.values())
    # samma som ÖP-filerna från 22 december lästa med CRB-filen under Karta & områden och mallen under Hela projektet
    assert berakna(sc["A"], FB).netto(3) / 1000 == pytest.approx(8407.6, abs=0.1)


def test_jagersro_far_markkol_och_skog_ur_kolkartan():
    sc, varningar = exempel.scenarier("jagersro", FB, kommunkod="1280")
    assert not varningar
    y = omraden.valda(sc["A"])[0]
    assert y["tackning"]["omdome"] == "Ja" and y["tackning"]["utdrag"] == "Malmö"
    assert y["soc_t"] + y["dom_t"] == pytest.approx(4175, abs=1)
    assert sum(y["skog"].values()) == pytest.approx(14.5, abs=0.1)
    assert not omraden.bygger(sc["A"]) and not omraden.bygger(sc["B"]) and omraden.bygger(sc["C"])
    assert not sc["A"]["mark"]["overgangar"] and not sc["B"]["mark"]["overgangar"]
    r = {sid: berakna(s, FB).totalt_per_kategori() for sid, s in sc.items()}
    assert r["A"]["Förändrad markanvändning"] > 0
    assert r["A"]["Förändrad markanvändning"] == pytest.approx(r["B"]["Förändrad markanvändning"])


def test_gavle_bomhus_i_gavles_kolkarta():
    sc, varningar = exempel.scenarier("gavle_bomhus", FB, kommunkod="2180")
    assert not varningar
    ytor = omraden.omr(sc["A"])["ytor"]
    assert len(ytor) == 9 and len(omraden.omr(sc["B"])["valda"]) == 7 and len(omraden.omr(sc["C"])["valda"]) == 2
    for y in ytor:
        t = y["tackning"]
        assert t["omdome"] == "Ja" and t["utdrag"] == "Gävle" and y["ha"] > 2
        assert "okalibrerad" in t["anmarkning"] and "skog enligt NMD saknas" in t["anmarkning"]
    assert sc["A"]["mobilitet"]["bilar_per_hushall"] == pytest.approx(0.849)
    assert berakna(sc["A"], FB).totalt_per_kategori()["Förändrad markanvändning"] > 0


def test_tackning_ja_nej_och_delvis():
    tk = kolkarta.tackning([("malmo", ruta(13.03, 55.59, 0.005, 0.003)),        # Malmö, land
                            ("gavle", ruta(17.255, 60.66, 0.005, 0.003)),       # Gävle, skogsmark öster om centrum
                            ("ute", ruta(18.05, 59.33, 0.005, 0.003)),          # Stockholm: utanför kolkartan
                            ("tom", None)])
    assert tk["malmo"]["omdome"] == "Ja" and tk["malmo"]["utdrag"] == "Malmö" and tk["malmo"]["kalibrerad"]
    assert tk["malmo"]["skog"] and tk["malmo"]["takandel"] and tk["malmo"]["lage"]
    assert tk["gavle"]["omdome"] == "Ja" and not tk["gavle"]["kalibrerad"] and not tk["gavle"]["skog"]
    assert tk["ute"]["omdome"] == "Nej" and tk["ute"]["utdrag"] is None and "markövergångar" in tk["ute"]["anmarkning"]
    assert tk["tom"]["omdome"] == "Nej"
    halv = {"a": {**tk["malmo"], "ha_yta": 10.0, "ha_inom": 5.0, "ha_land": 5.0},
            "b": {**tk["ute"], "ha_yta": 0.0}}
    s = kolkarta.tackning_summa(halv)
    assert s["omdome"] == "Delvis" and "50 % av ytan" in s["anmarkning"]


def test_inlasta_filer_sparas_hamtas_och_foljer_med_projektfilen(monkeypatch):
    monkeypatch.setattr(filer, "ss", {})
    filer.minns("A", "plan.crb", b"crb 1")
    filer.minns("A", "plan_v2.crb", b"crb 2")              # samma sort ersätter den äldre
    filer.minns("A", "mall.xlsx", b"xlsx")
    filer.minns("ytor", "ytor.crb", b"ytor")
    assert [f["namn"] for f in filer.lista("A")] == ["plan_v2.crb", "mall.xlsx"]
    z = zipfile.ZipFile(io.BytesIO(filer.zip_alla()))
    assert sorted(z.namelist()) == ["Scenario A/mall.xlsx", "Scenario A/plan_v2.crb", "Ytor (Karta & områden)/ytor.crb"]
    paket = json.loads(json.dumps(filer.till_paket()))      # som i projektfilen (JSON)
    filer.glom("A")
    assert not filer.lista("A")
    filer.fran_paket(paket)
    assert {f["namn"]: f["data"] for f in filer.lista("A")} == {"plan_v2.crb": b"crb 2", "mall.xlsx": b"xlsx"}
    assert filer.lista("ytor")[0]["data"] == b"ytor"
    filer.fran_paket(None)
    assert not filer.finns()
