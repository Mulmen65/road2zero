"""Import av ritningar: DXF-ytor per lager, koordinatsystem, BTA = yta × våningar och vidare genom CRB-importen."""
import io
import platform

import ezdxf
import pytest

from road2zero import crb, ritning
from road2zero.engine import berakna
from road2zero.factlib import ladda


def dxf(text="KOORDINATSYSTEM I PLAN: SWEREF99 18 00") -> bytes:
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    x0, y0 = 124800, 6648400
    # Planerad byggnad 20 × 30 m som både kantlinje och skraffering (räknas en gång)
    hus = [(x0, y0), (x0 + 20, y0), (x0 + 20, y0 + 30), (x0, y0 + 30)]
    msp.add_lwpolyline(hus, close=True, dxfattribs={"layer": "Ny byggnad"})
    msp.add_hatch(dxfattribs={"layer": "Ny byggnad"}).paths.add_polyline_path(hus, is_closed=True)
    # Skolgård 100 × 50 m med ett hål på 10 × 10 m
    h = msp.add_hatch(dxfattribs={"layer": "Skolgård"})
    h.paths.add_polyline_path([(x0, y0 - 60), (x0 + 100, y0 - 60), (x0 + 100, y0 - 10), (x0, y0 - 10)], is_closed=True)
    h.paths.add_polyline_path([(x0 + 10, y0 - 50), (x0 + 20, y0 - 50), (x0 + 20, y0 - 40), (x0 + 10, y0 - 40)], is_closed=True)
    msp.add_line((x0, y0), (x0 + 5, y0 + 5), dxfattribs={"layer": "Linjer"})  # inte en yta
    doc.layouts.get("Layout1").add_mtext(text)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def test_ytor_per_lager_och_koordinatsystem():
    r = ritning.las(dxf(), "skola.dxf")
    assert r["koordinatsystem"] == 3011 and r["kalla"] == "ritningens text"
    rader = {x["lager"]: x for x in ritning.lagerlista(r)}
    assert set(rader) == {"Ny byggnad", "Skolgård"}
    assert (rader["Ny byggnad"]["antal"], rader["Ny byggnad"]["yta_m2"]) == (1, 600)
    assert rader["Skolgård"]["yta_m2"] == 4900
    assert ritning.las(dxf("SWEREF 99 TM"), "a.dxf")["koordinatsystem"] == 3006
    assert ritning.las(dxf("utan system"), "a.dxf")["koordinatsystem"] is None   # lokal zon kan inte gissas


def test_vidare_genom_crb_importen():
    r = ritning.las(dxf(), "skola.dxf")
    d = ritning.till_crb(r, {"Ny byggnad": {"klass": "byggnad", "vaningar": 3},
                             "Skolgård": {"klass": "anläggning"}}, r["koordinatsystem"])
    lon, lat = d["data_files"][0]["features"][0]["geojson"]["geometry"]["coordinates"][0][0]
    assert 17.4 < lon < 17.7 and 59.9 < lat < 60.0
    rader, bort = crb.grupper(d, [0], 2027, 2028)
    assert not bort
    hus = next(x for x in rader if x["klass"] == "byggnad")
    assert (hus["mangd"], hus["antal"]) == (1800, 1)
    hus["typ"] = "skola"
    gard = next(x for x in rader if x["klass"] == "anläggning")
    gard["typ"] = "skolgard"
    s = crb.skapa(d, rader, bort, "Annan kommun", [0], ladda(), [])
    assert berakna(s).bta_totalt() == 1800
    with pytest.raises(ValueError, match="våningar"):
        ritning.till_crb(r, {"Ny byggnad": {"klass": "byggnad", "vaningar": 0}}, None)
    with pytest.raises(ValueError, match="minst ett lager"):
        ritning.till_crb(r, {}, None)


@pytest.mark.skipif(platform.system() != "Linux" or platform.machine() != "x86_64", reason="inbyggd dwg2dxf bara för Linux")
def test_inbyggd_dwg2dxf_gar_att_kora():
    import hashlib
    import subprocess
    assert hashlib.sha256(ritning.INBYGGD.read_bytes()).hexdigest() == ritning.INBYGGD_SHA256
    prog = ritning._inbyggd()
    ut = subprocess.run([prog, "--version"], capture_output=True, timeout=30)
    assert b"0.13" in ut.stdout + ut.stderr
