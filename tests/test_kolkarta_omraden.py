"""Kolkartan med flera utdrag: Malmö ska vara exakt oförändrat när fler områden (t.ex. Gävle) läggs till."""
import gzip
import hashlib
import json
import shutil

import numpy as np
import pytest

from gemensamt import kolkarta

pytestmark = pytest.mark.skipif(not kolkarta.finns(), reason="kartunderlaget saknas")

# Malmöutdraget får inte ändras när andra områden läggs till (sha256 för filerna i gemensamt/data/kolkarta/).
MALMO_SHA256 = {
    "bio.bin.gz": "bf2ebddfc848c5c24589e5f20ab5114dd6f89d4507e35de4c4fcccf54450406b",
    "deso_land.json": "5c232666d582763e87b90b593becdee997f276eed49aa23ccbf78641d6de7fd5",
    "dom.bin.gz": "18cdb2fd8aeeb94573e5c5580ee9f9b5cb2075235164d2117c924a18d0920a1e",
    "kolkarta.json": "ae28caab687b32c637cee65dd9fca9dc3e31546b9efe7ee6e6f4362f93202d8a",
    "land.bin.gz": "b0c36048489d42bd4f7843acfe5afa11bdcf06ab66cd876b3f8ca3242592f966",
    "soc.bin.gz": "8dbe2b3af013b93c917d5dab235154e9bf76da472b1de14decdd53398e307f72",
    "tak.bin.gz": "0a9f707f32c90639a4ca85991722e2113f2e3561aac1532971744b41ac0486ef",
}
# Kolförrådet i en fast ruta i Malmö (0.37.0, före flera utdrag)
MALMO_RUTA = {"soc_t": 3036.62, "dom_t": 274.971, "bio_t": 445.58145, "ha": 70.11}


def ruta(lon, lat, d=0.002, dlat=None):
    e = dlat or d
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + e], [lon, lat + e], [lon, lat]]]}


def test_malmos_filer_ar_oforandrade():
    for namn, sha in MALMO_SHA256.items():
        assert hashlib.sha256((kolkarta.MAPP / namn).read_bytes()).hexdigest() == sha, namn


def test_malmo_samma_kol_som_tidigare():
    g = ruta(13.06, 55.57, 0.01)
    rader = [{"id": "a"}]
    tot = kolkarta.berika(rader, [("a", "anläggning", g)])
    assert {k: tot[k] for k in MALMO_RUTA} == MALMO_RUTA and {k: rader[0][k] for k in MALMO_RUTA} == MALMO_RUTA
    # NMD:s skogsklasser (0.41.0): hektar per klass, aldrig mer än ytans land
    assert set(tot["skog"]) <= {"111", "112", "113", "114", "115", "116", "117"}
    assert 0 < sum(tot["skog"].values()) <= tot["ha"]
    # samma som den gamla vägen med bara Malmös rutnät
    m = kolkarta.ladda()
    assert kolkarta.berika([{"id": "a"}], [("a", "anläggning", g)], m=m) == tot
    assert kolkarta.utdrag()[0] == kolkarta.MAPP and kolkarta.omrade(kolkarta.MAPP) == "Malmö"


# ---------- ett konstruerat utdrag i plattor (nära Stockholm), bredvid en kopia av Malmö ----------
PROV = dict(x0=670000.0, y0=6580200.0, cell=10)   # två plattor à 20 × 20 rutor, sida vid sida


@pytest.fixture
def tva_utdrag(tmp_path, monkeypatch):
    rot = tmp_path / "kolkarta"
    shutil.copytree(kolkarta.MAPP, rot, ignore=shutil.ignore_patterns("*/"))
    for p in list(rot.iterdir()):
        if p.is_dir():
            shutil.rmtree(p)
    prov = rot / "prov"
    prov.mkdir()
    plattor = []
    for i in range(2):
        pm = prov / f"p00_{i:02d}"
        pm.mkdir()
        x0 = PROV["x0"] + i * 200
        H = W = 20
        soc = np.full((H, W), 500 + i * 100, "<u2")         # 50 resp. 60 t C/ha
        dom = np.full((H, W), 100, "<u2")
        bio = np.full((H, W), 200, "<u2")
        tak = np.zeros((H, W), "u1")
        land = np.ones((H, W), bool)
        for n, a in (("soc", soc), ("dom", dom), ("bio", bio), ("tak", tak)):
            (pm / f"{n}.bin.gz").write_bytes(gzip.compress(a.tobytes()))
        (pm / "land.bin.gz").write_bytes(gzip.compress(np.packbits(land).tobytes()))
        (pm / "kolkarta.json").write_text(json.dumps({"x0": x0, "y0": PROV["y0"], "cell": 10, "bredd": W, "hojd": H, "deso": []}))
        plattor.append({"mapp": pm.name, "x0": x0, "y0": PROV["y0"], "bredd": W, "hojd": H})
    (prov / "kolkarta.json").write_text(json.dumps({
        "x0": PROV["x0"], "y0": PROV["y0"], "cell": 10, "bredd": 40, "hojd": 20, "omrade": "Provort", "plattor": plattor,
        "klassgranser": {p: [1.0, 2.0, 3.0, 4.0, 5.0] for p in kolkarta.POOLER}, "deso": []}, ensure_ascii=False))
    monkeypatch.setattr(kolkarta, "MAPP", rot)
    kolkarta.meta.cache_clear()
    kolkarta.ladda.cache_clear()
    yield rot
    kolkarta.meta.cache_clear()
    kolkarta.ladda.cache_clear()


def _yta_sweref(E0, N0, E1, N1):
    """Rektangel i SWEREF 99 TM som GeoJSON (varje hörn räknas om för sig)."""
    hörn = [(E0, N0), (E1, N0), (E1, N1), (E0, N1), (E0, N0)]
    la, lo = kolkarta.bak(np.array([h[1] for h in hörn]), np.array([h[0] for h in hörn]))
    return {"type": "Polygon", "coordinates": [[[float(x), float(y)] for x, y in zip(lo, la)]]}


def test_flera_utdrag_ytor_i_rätt_utdrag(tva_utdrag):
    assert [p.name for p in kolkarta.utdrag()] == ["kolkarta", "prov"]
    # över skarven mellan plattorna: 10 rutor i varje platta på 10 rader (ytan 200 m × 100 m, centrerad på skarven)
    E, N = PROV["x0"] + 200, PROV["y0"] - 50
    over = _yta_sweref(E - 100, N - 100, E + 100, N)
    malmo = ruta(13.06, 55.57, 0.01)
    utanfor = ruta(18.5, 63.0)
    rader = [{"id": "o"}, {"id": "m"}, {"id": "u"}]
    tot = kolkarta.berika(rader, [("o", "anläggning", over), ("m", "anläggning", malmo), ("u", "anläggning", utanfor)])
    o, m, u = rader
    assert o["ha"] == pytest.approx(2.0, abs=0.11)                 # cirka 200 rutor, kanterna kan ge en rad mer eller mindre
    n = round(o["ha"] * 100)
    assert o["soc_t"] == pytest.approx(n / 2 * 0.5 + n / 2 * 0.6, rel=0.06)   # 50 och 60 t C/ha, 0,01 ha per ruta
    assert {k: m[k] for k in MALMO_RUTA} == MALMO_RUTA            # Malmö oförändrat också med fler utdrag
    assert u == {"id": "u", "soc_t": 0.0, "dom_t": 0.0, "bio_t": 0.0, "ha": 0.0}
    assert tot["ha"] == pytest.approx(o["ha"] + m["ha"])
    assert tot["soc_t"] == pytest.approx(o["soc_t"] + m["soc_t"])


def test_overlapp_räknas_en_gang_over_plattor(tva_utdrag):
    E, N = PROV["x0"] + 200, PROV["y0"] - 50
    a = _yta_sweref(E - 100, N - 100, E + 100, N)
    rader = [{"id": "a"}, {"id": "b"}]
    tot = kolkarta.berika(rader, [("a", "byggnad", a), ("b", "anläggning", a)])
    assert rader[1]["ha"] == 0.0 and tot["ha"] == rader[0]["ha"]


def test_bara_malmo_läser_inte_andra_plattor(tva_utdrag):
    kolkarta.berika([{"id": "m"}], [("m", "anläggning", ruta(13.06, 55.57, 0.01))])
    assert kolkarta.ladda.cache_info().currsize == 1


def test_rasterbild_väljer_utdrag(tva_utdrag):
    E, N = PROV["x0"] + 200, PROV["y0"] - 100
    b = kolkarta.rasterbild("soc", [_yta_sweref(E - 50, N - 50, E + 50, N + 50)], marginal_m=20)
    assert b and b["omrade"] == "Provort" and b["klasser"] == (1.0, 2.0, 3.0, 4.0, 5.0)
    bm = kolkarta.rasterbild("soc", [ruta(13.06, 55.57)])
    assert bm["omrade"] == "Malmö" and bm["klasser"] == kolkarta.klassgranser("soc")
    assert kolkarta.rasterbild("soc", [ruta(18.5, 63.0)]) is None


# ---------- verkliga utdrag utöver Malmö ----------
GAVLE = kolkarta.MAPP / "gavle"


@pytest.mark.skipif(not (GAVLE / "kolkarta.json").exists(), reason="Gävleutdraget saknas")
def test_gavle_bomhus_far_markkol_ur_gavle():
    bomhus = ruta(17.255, 60.66, 0.01, 0.005)      # skogsmark öster om Gävle centrum
    rader = [{"id": "b"}, {"id": "m"}]
    tot = kolkarta.berika(rader, [("b", "anläggning", bomhus), ("m", "anläggning", ruta(13.06, 55.57, 0.01))])
    assert rader[0]["ha"] > 10 and rader[0]["soc_t"] > 0 and rader[0]["dom_t"] > 0
    assert {k: rader[1][k] for k in MALMO_RUTA} == MALMO_RUTA
    assert tot["ha"] == pytest.approx(rader[0]["ha"] + rader[1]["ha"])
    b = kolkarta.rasterbild("kol", [bomhus])
    assert b["omrade"] == "Gävle"
    m = kolkarta.meta(GAVLE)
    assert m["kalibrering"] is None and m["kommunkod"] == "2180"
    assert all((GAVLE / p["mapp"] / "soc.bin.gz").exists() for p in m["plattor"])


def test_klassgranser_for_pool_som_saknas_i_sparade(tva_utdrag, monkeypatch):
    """Ett nytt kartlager (pool) som saknas i ett plattat utdrags sparade gränser räknas ur plattorna i stället för att fela."""
    prov = tva_utdrag / "prov"
    monkeypatch.setitem(kolkarta.POOLER, "provpool", "Prov")
    monkeypatch.setattr(kolkarta, "_varden", lambda pool, m, _v=kolkarta._varden: _v("soc" if pool == "provpool" else pool, m))
    kolkarta.klassgranser.cache_clear()
    gr = kolkarta.klassgranser("provpool", prov)
    assert len(gr) == 5 and gr[0] == 50.0 and gr[-1] == 60.0
    kolkarta.klassgranser.cache_clear()
