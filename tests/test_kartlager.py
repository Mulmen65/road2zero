"""Kartlagren för kolet i marken: markkol och DOM, biogent kol (biomassa) och totalt, var för sig i kartan."""
import numpy as np
import pytest

from gemensamt import kolkarta

pytestmark = pytest.mark.skipif(not kolkarta.finns(), reason="kartunderlaget saknas")

# Malmös klassgränser före totallagret: får inte ändras
MALMO_GRANSER = {"soc": (73.0, 82.7, 92.3, 101.9, 111.6), "dom": (0.1, 7.1, 14.1, 21.1, 28.1),
                 "bio": (12.7, 14.1, 17.4, 28.9, 74.2), "kol": (90.8, 96.0, 101.2, 106.4, 111.6)}


def ruta(lon, lat, d=0.0009):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


def test_valen_i_rullistan():
    from gemensamt.forklaring import KARTLAGER
    assert list(KARTLAGER)[:4] == ["", "kol", "bio", "tot"]
    assert KARTLAGER["kol"] == "Markkol och DOM" and KARTLAGER["bio"].startswith("Biogent kol")
    assert KARTLAGER["tot"].startswith("Totalt")
    assert set(KARTLAGER) - {""} == set(kolkarta.POOLER)


def test_totalt_ar_markkol_dom_och_biomassa():
    m = kolkarta.ladda()
    tot, kol, bio = (kolkarta._varden(p, m) for p in ("tot", "kol", "bio"))
    assert np.allclose(tot, kol + bio)
    assert np.allclose(kol, kolkarta._varden("soc", m) + kolkarta._varden("dom", m))


def test_malmos_klassgranser_oforandrade():
    for p, g in MALMO_GRANSER.items():
        assert kolkarta.klassgranser(p) == g
    t = kolkarta.klassgranser("tot")
    assert list(t) == sorted(t) and t[-1] > MALMO_GRANSER["kol"][-1]


@pytest.mark.parametrize("pool", ["soc", "dom", "bio", "kol", "tot"])
def test_rasterbild_for_varje_lager(pool):
    b = kolkarta.rasterbild(pool, [ruta(13.065, 55.5715)])
    assert b and b["url"].startswith("data:image/png;base64,")
    assert b["namn"] == kolkarta.POOLER[pool] and len(b["klasser"]) == 5


def test_rutan_pa_kartan_visar_alla_pooler_och_totalt():
    from gemensamt.forklaring import karta_info
    scen = {"mark": {"karta": {"bio": "nej", "ytor": [{"soc_t": 10.0, "dom_t": 2.0, "bio_t": 3.0, "ha": 1.0}]}}, "parametrar": {}}
    h = karta_info(scen, "Scenario A")
    assert "Biogent kol (biomassa)" in h and "Totalt" in h and "15 t C" in h
