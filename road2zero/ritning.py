"""Läs ytor ur en CAD-ritning (DWG eller DXF) och gör om dem till samma importformat som CRB-filerna.

DWG översätts först till DXF med ett externt program (LibreDWG:s dwg2dxf eller ODA File Converter). DXF läses med ezdxf.
Slutna polylinjer och skrafferingar i modellrymden blir ytor per lager. Användaren väljer vilka lager som är planerade
byggnader (BTA = yta × våningar) och anläggningsytor; resten görs av den vanliga CRB-importen (`crb.grupper`, `crb.skapa`).
"""
from __future__ import annotations

import glob
import hashlib
import lzma
import os
import platform
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

BIN = Path(__file__).parent / "bin"
INBYGGD = BIN / "dwg2dxf-linux-x86_64.xz"
INBYGGD_SHA256 = "a1c126cc35e590b262ae09dae65fd7ab295730a5b7f727cee4d3dcf8f889b3f9"
TIDSGRANS_S = 180

# Svenska koordinatsystem (plan): SWEREF 99 TM, de tolv lokala SWEREF 99-zonerna och RT 90 2,5 gon V.
KOORDINATSYSTEM = {
    3006: "SWEREF 99 TM", 3007: "SWEREF 99 12 00", 3008: "SWEREF 99 13 30", 3012: "SWEREF 99 14 15",
    3009: "SWEREF 99 15 00", 3013: "SWEREF 99 15 45", 3010: "SWEREF 99 16 30", 3014: "SWEREF 99 17 15",
    3011: "SWEREF 99 18 00", 3015: "SWEREF 99 18 45", 3016: "SWEREF 99 20 15", 3017: "SWEREF 99 21 45",
    3018: "SWEREF 99 23 15", 3021: "RT 90 2,5 gon V",
}
_ZON = {v.replace("SWEREF 99 ", ""): k for k, v in KOORDINATSYSTEM.items() if v.startswith("SWEREF 99 ")}
# Ritningsenhet ($INSUNITS) till meter. 0 = utan enhet, tolkas som meter (lantmäteriets kartor).
ENHET_M = {0: 1.0, 1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 14: 0.1}



class Saknas(RuntimeError):
    """Inget program för att översätta DWG till DXF finns på datorn."""


# ---------- DWG till DXF ----------

def _inbyggd() -> str | None:
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64") or not INBYGGD.exists():
        return None
    mal = Path(tempfile.gettempdir()) / f"road2zero_dwg2dxf_{INBYGGD_SHA256[:12]}"
    if not mal.exists():
        data = lzma.decompress(INBYGGD.read_bytes())
        tmp = mal.with_suffix(f".{uuid.uuid4().hex}")
        tmp.write_bytes(data)
        tmp.chmod(0o755)
        os.replace(tmp, mal)
    return str(mal)


def _oda() -> str | None:
    kandidater = [shutil.which("ODAFileConverter"),
                  "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
                  *sorted(glob.glob(r"C:\Program Files\ODA\ODAFileConverter*\ODAFileConverter.exe"), reverse=True)]
    return next((k for k in kandidater if k and Path(k).exists()), None)


def konverterare() -> tuple[str, str] | None:
    """(typ, sökväg) för det program som översätter DWG: R2Z_DWG2DXF, dwg2dxf i PATH, det inbyggda (Linux) eller ODA."""
    egen = os.environ.get("R2Z_DWG2DXF")
    if egen and Path(egen).exists():
        return ("oda" if "odafileconverter" in Path(egen).name.casefold() else "libredwg"), egen
    if shutil.which("dwg2dxf"):
        return "libredwg", shutil.which("dwg2dxf")
    try:
        inb = _inbyggd()
    except OSError:
        inb = None
    if inb:
        return "libredwg", inb
    oda = _oda()
    return ("oda", oda) if oda else None


def dwg_till_dxf(data: bytes) -> bytes:
    prog = konverterare()
    if prog is None:
        raise Saknas("DWG kan inte översättas på den här datorn. Spara ritningen som DXF i CAD-programmet, eller installera "
                     "ODA File Converter eller LibreDWG (dwg2dxf).")
    typ, sokvag = prog
    with tempfile.TemporaryDirectory() as tmp:
        inn, ut = Path(tmp) / "in", Path(tmp) / "ut"
        inn.mkdir(); ut.mkdir()
        (inn / "ritning.dwg").write_bytes(data)
        if typ == "oda":
            cmd = [sokvag, str(inn), str(ut), "ACAD2018", "DXF", "0", "1", "*.DWG"]
        else:
            cmd = [sokvag, "-y", "-o", str(ut / "ritning.dxf"), str(inn / "ritning.dwg")]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=TIDSGRANS_S, check=False)
        except subprocess.TimeoutExpired:
            raise ValueError("Översättningen av DWG-filen tog för lång tid.") from None
        filer = list(ut.glob("*.dxf")) + list(ut.glob("*.DXF"))
        if not filer or filer[0].stat().st_size == 0:
            fel = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:]
            raise ValueError("DWG-filen kunde inte översättas till DXF" + (f": {fel[0]}" if fel else "."))
        return filer[0].read_bytes()


# ---------- DXF till ytor ----------

def _ringar_hatch(h, flat):
    from ezdxf import path as ezpath
    return [[(v.x, v.y) for v in p.flattening(flat)] for p in ezpath.from_hatch(h)]


def _ring_linje(e, flat):
    from ezdxf import path as ezpath
    if e.dxftype() == "POLYLINE" and not (e.is_2d_polyline or e.is_3d_polyline):
        return None
    pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(flat)]
    if len(pts) < 3:
        return None
    sluten = e.is_closed or (abs(pts[0][0] - pts[-1][0]) < 0.01 and abs(pts[0][1] - pts[-1][1]) < 0.01)
    return pts if sluten else None


def _polygon(ringar, skala):
    """Shapely-yta av en eller flera ringar; öar och hål tolkas jämnt–udda som i skrafferingar."""
    from shapely.geometry import Polygon
    yta = None
    for r in ringar:
        if len(r) < 3:
            continue
        p = Polygon([(x * skala, y * skala) for x, y in r]).buffer(0)
        if p.is_empty:
            continue
        yta = p if yta is None else yta.symmetric_difference(p)
    return yta if yta is not None and not yta.is_empty and yta.area > 0 else None


def _koordinatsystem_i_text(doc) -> int | None:
    monster = re.compile(r"SWEREF\s*99\s*(TM|\d{2}\s*\d{2})|RT\s*90\s*2[,.]5\s*gon\s*V", re.IGNORECASE)
    for layout in doc.layouts:
        for e in layout.query("TEXT MTEXT"):
            text = e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text
            m = monster.search(text or "")
            if not m:
                continue
            if m.group(1) is None:
                return 3021
            zon = m.group(1).upper()
            if zon == "TM":
                return 3006
            zon = re.sub(r"\s+", "", zon)
            return _ZON.get(f"{zon[:2]} {zon[2:]}")
    return None


def _gissa_system(x: float, y: float) -> int | None:
    if 6_100_000 < y < 7_700_000 and 250_000 < x < 950_000:
        return 3006
    return None


def las(data: bytes, filnamn: str = "ritning.dxf") -> dict:
    """Ytor per lager ur en DWG- eller DXF-fil, i meter i ritningens koordinater.

    Returnerar {"namn", "lager": {lager: [shapely-ytor]}, "koordinatsystem": EPSG eller None, "kalla": text}."""
    import ezdxf
    from ezdxf import recover

    if filnamn.lower().endswith(".dwg"):
        data = dwg_till_dxf(data)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ritning.dxf"
        p.write_bytes(data)
        try:
            doc, _ = recover.readfile(str(p))
        except (OSError, ezdxf.DXFStructureError) as e:
            raise ValueError(f"DXF-filen kunde inte läsas: {e}") from None
    skala = ENHET_M.get(int(doc.header.get("$INSUNITS", 0) or 0), 1.0)
    flat = 0.05 / skala
    lager: dict[str, list] = {}
    for e in doc.modelspace().query("LWPOLYLINE POLYLINE HATCH"):
        try:
            ringar = _ringar_hatch(e, flat) if e.dxftype() == "HATCH" else [_ring_linje(e, flat)]
        except Exception:  # noqa: BLE001 – en trasig figur ska inte stoppa hela ritningen
            continue
        ringar = [r for r in ringar if r]
        yta = _polygon(ringar, skala) if ringar else None
        if yta is None:
            continue
        lista = lager.setdefault(e.dxf.layer, [])
        # En skraffering och dess kantlinje på samma lager är samma yta: räkna den en gång.
        if any(abs(a.area - yta.area) <= 0.005 * yta.area and a.centroid.distance(yta.centroid) < 0.5 for a in lista):
            continue
        lista.append(yta)
    system = _koordinatsystem_i_text(doc)
    kalla = "ritningens text" if system else ""
    if system is None and lager:
        c = next(iter(lager.values()))[0].centroid
        system = _gissa_system(c.x, c.y)
        kalla = "koordinaternas storlek" if system else ""
    return {"namn": Path(filnamn).stem, "lager": lager, "koordinatsystem": system, "kalla": kalla,
            "sha": hashlib.sha256(data).hexdigest()[:16]}


def lagerlista(r: dict) -> list[dict]:
    """En rad per lager med slutna ytor: antal och sammanlagd area (m²)."""
    return sorted(({"lager": n, "antal": len(y), "yta_m2": round(sum(p.area for p in y), 1)} for n, y in r["lager"].items()),
                  key=lambda x: x["lager"].casefold())


def till_wgs84(yta, epsg: int):
    import numpy as np
    import shapely
    from pyproj import Transformer
    t = Transformer.from_crs(epsg, 4326, always_xy=True)
    return shapely.transform(yta, lambda xy: np.column_stack(t.transform(xy[:, 0], xy[:, 1])))


def till_crb(r: dict, val: dict[str, dict], epsg: int | None) -> dict:
    """Importformatet som `crb.grupper` läser. val[lager] = {"klass": "byggnad" | "anläggning", "vaningar": tal}.
    Byggnader får BTA = yta × våningar och BYA = yta; anläggningsytor sin area. Med epsg följer ytorna med till kartan."""
    from shapely.geometry import mapping
    features = []
    for namn, v in val.items():
        klass = v.get("klass")
        if klass not in ("byggnad", "anläggning") or namn not in r["lager"]:
            continue
        vaningar = float(v.get("vaningar") or 0)
        if klass == "byggnad" and not vaningar > 0:
            raise ValueError(f"Ange antal våningar för lagret {namn}.")
        for yta in r["lager"][namn]:
            props = {"grupp": namn, "featureCategory": "Byggnad" if klass == "byggnad" else "Anläggning",
                     "status": "planned", "area_m2": round(yta.area, 2)}
            if klass == "byggnad":
                props.update(bta_m2=round(yta.area * vaningar, 2), bya_m2=round(yta.area, 2), byggnadstyp=namn)
            geo = mapping(till_wgs84(yta, epsg)) if epsg else None
            features.append({"geojson": {"type": "Feature", "id": str(uuid.uuid4()), "properties": props,
                                         "geometry": geo and {"type": geo["type"], "coordinates": _listor(geo["coordinates"])}},
                             "db_fields": {}})
    if not features:
        raise ValueError("Välj minst ett lager som planerad byggnad eller anläggningsyta.")
    return {"format": "klimatanalys-project", "format_version": "1.0.0", "app_version": "ritning",
            "project": {"name": r["namn"]},
            "data_files": [{"name": f"Ritning {r['namn']}", "is_active": True, "features": features}]}


def _listor(c):
    return [_listor(x) for x in c] if isinstance(c, (list, tuple)) and c and isinstance(c[0], (list, tuple)) else list(c)
