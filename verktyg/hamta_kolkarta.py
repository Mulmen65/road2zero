"""Bygger Malmöutdraget av kolkartan till gemensamt/data/kolkarta/.

Användning: python verktyg/hamta_kolkarta.py sökväg/Malmo_kolkarta

Läser kolkartans byggda data (data/rutnat.json, pixelfilerna, deso.geojson och vagtrafik.json) och skriver bara lager
från öppna källor: markkol (SOC, DOM) ur SLU:s markkolskartor, biomassa ur SLU:s Skogliga grunddata SGD2_BIO med urvalet
Vegetation (NDVI ur Sentinel-2, takandel ur OpenStreetMap), landmask ur OpenStreetMap och DeSO-uppgifter ur Vägvis
modell B (SCB). Trädatlasen tas aldrig med; bara kalibreringskonstanterna som redan står i kolkartans rutnat.json.

Biomassan skrivs med kolkartans kalibrering redan tillämpad och nollad utanför urvalet Vegetation, så att summor över
pixlar blir exakt kolkartans: biomassa (0,1 t C/ha) × (100 − takandel i %) / 100.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Point, shape
from shapely.prepared import prep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gemensamt.kolkarta import bak, fram  # noqa: E402

UT = Path(__file__).resolve().parents[1] / "gemensamt" / "data" / "kolkarta"
MALMO_C = (55.6095, 13.0007)  # lat, lon för Malmö C, samma som kolkartan
LAGER = ("soc", "dom", "bio", "tak")


def las_pixlar(rot: Path, r: dict, namn: str) -> np.ndarray:
    f = r["filer"][namn]
    data = gzip.decompress((rot / f["fil"]).read_bytes())
    return np.frombuffer(data, dtype=np.dtype(f["typ"]).newbyteorder("<")).reshape(r["hojd"], r["bredd"])


def kal(bio: np.ndarray, fl: np.ndarray, r: dict) -> np.ndarray:
    """Kolkartans kalibrering i rutor med sluten krona, i heltal som i index.html."""
    k = r.get("kalibrering")
    if not k:
        return bio.astype(np.int64)
    b = bio.astype(np.int64)
    ut = np.maximum(0, np.floor_divide(k["k_promille"] * b + k["m"] * 1000 + 500, 1000))
    return np.where(fl & r["flaggor"]["krona"], ut, b)


def bygg(rot: Path, ut: Path = UT) -> dict:
    r = json.loads((rot / "data" / "rutnat.json").read_text(encoding="utf-8"))
    fl = las_pixlar(rot, r, "flaggor")
    F = r["flaggor"]
    land = (fl & F["land"]) > 0
    soc = np.where(land, las_pixlar(rot, r, "soc"), 0).astype("<u2")
    dom = np.where(land, las_pixlar(rot, r, "dom"), 0).astype("<u2")
    tak = np.where(land, las_pixlar(rot, r, "tak"), 0).astype("u1")
    # urvalet Vegetation: grönt (64) och varken byggnad (16) eller vatten (32), som bioMed i kolkartan
    veg = land & ((fl & F["gron"]) > 0) & ((fl & (F["bygg"] | F["vatten"])) == 0)
    bio = np.where(veg, kal(las_pixlar(rot, r, "bio"), fl, r), 0)
    if bio.max() > 65535:
        raise ValueError("Biomassan ryms inte i uint16.")
    bio = bio.astype("<u2")
    ut.mkdir(parents=True, exist_ok=True)
    for namn, a in (("soc", soc), ("dom", dom), ("bio", bio), ("tak", tak)):
        (ut / f"{namn}.bin.gz").write_bytes(gzip.compress(a.tobytes(), compresslevel=9, mtime=0))
    (ut / "land.bin.gz").write_bytes(gzip.compress(np.packbits(land).tobytes(), compresslevel=9, mtime=0))
    skog_lager(rot, ut, r)
    hektar_deso(rot, ut, r)

    # DeSO: hushåll, invånare, bilar och körsträcka ur Vägvis modell B, hushållsviktad mittpunkt ur hektarrutorna
    v = json.loads((rot / "data" / "vagtrafik.json").read_text(encoding="utf-8"))
    deso = json.loads((rot / "data" / "deso.geojson").read_text(encoding="utf-8"))
    geo = [(f["properties"]["id"], prep(shape(f["geometry"]))) for f in deso["features"]]
    h = v["hektar"]
    acc = {k: [0.0, 0.0, 0.0] for k, _ in geo}
    for q, w in zip(h["B"]["ix"], h["B"]["hh"]):
        if not w or w <= 0:
            continue
        E = h["x0"] + (q % h["HB"]) * 100 + 50
        N = h["y0"] - (q // h["HB"]) * 100 - 50
        lat, lon = bak(N, E)
        p = Point(lon, lat)
        for k, g in geo:
            if g.contains(p):
                a = acc[k]
                a[0] += w; a[1] += w * E; a[2] += w * N
                break
    gtfs, kom = v["modeller"]["B_gtfs"]["deso_data"], v["modeller"]["B"]["deso_data"]
    mc = fram(*MALMO_C)
    rader = []
    for f in deso["features"]:
        p = f["properties"]
        x, y = gtfs.get(p["id"]), kom.get(p["id"])
        if not x:
            continue
        a = acc[p["id"]]
        if a[0] > 0:
            E, N = a[1] / a[0], a[2] / a[0]
        else:
            c = shape(f["geometry"]).centroid
            N, E = fram(c.y, c.x)
        rader.append(dict(kod=p["id"], namn=p.get("regsoName", ""), ha=p["ha"], land_ha=p["land_ha"], hushall=x[0],
                          invanare=x[1], bilar=x[2], km_per_bil_deso=x[3], km_per_bil_kommun=y[3] if y else None,
                          E=round(E, 1), N=round(N, 1), km_till_centrum=round(float(np.hypot(E - mc[1], N - mc[0])) / 1000, 3)))
    meta = dict(
        crs=r["crs"], x0=r["x0"], y0=r["y0"], cell=r["cell"], bredd=r["bredd"], hojd=r["hojd"],
        enheter={"soc": "0,1 t C/ha", "dom": "0,1 t C/ha", "bio": "0,1 t C/ha (kalibrerad, urvalet Vegetation)",
                 "tak": "procent", "land": "1 bit per ruta"},
        kolkarta_version=r["modell"]["version"], vagvis_version=v.get("vagvisVersion"), dataar=v.get("ar"),
        malmo_c=MALMO_C, kalibrering=r.get("kalibrering"),
        kallor=["SLU markkolskartor 2023 (SOC 0–0,5 m och DOM)", "SLU Skogliga grunddata SGD2_BIO och SGD2_Vegkvot",
                "Copernicus Sentinel-2 L2A, NDVI", "OpenStreetMap-bidragsgivare (landpolygoner, byggnader)",
                "Naturvårdsverket NMD 2023", "SCB DeSO 2025, hushåll, invånare och personbilar 2024",
                f"Vägvis {v.get('vagvisVersion')} modell B (github.com/Mulmen65/vagvisa)"],
        deso=rader)
    (ut / "kolkarta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ut / "deso_land.json").write_text(json.dumps(deso_land(rot), separators=(",", ":")), encoding="utf-8")
    return meta


SKOG_KODER = range(111, 118)   # NMD 2023: skog på fastmark utom temporärt ej skog (118); skog på våtmark (121–128) tas inte med


def skog_lager(rot: Path, ut: Path = UT, r: dict | None = None) -> None:
    """NMD 2023:s skogsklasser på fastmark per 10 m-ruta (uint8 = NMD-koden 111–117, annars 0) till skog.bin.gz.
    Används för förlorad skogstillväxt; trädslaget per klass står i road2zero/data/nmd_skog.csv."""
    r = r or json.loads((rot / "data" / "rutnat.json").read_text(encoding="utf-8"))
    nmd = las_pixlar(rot, r, "nmd")
    skog = np.where(np.isin(nmd, list(SKOG_KODER)), nmd, 0).astype("u1")
    (ut / "skog.bin.gz").write_bytes(gzip.compress(skog.tobytes(), compresslevel=9, mtime=0))


def hektar_deso(rot: Path, ut: Path = UT, r: dict | None = None) -> None:
    """DeSO för kolkartans hektarrutor (minst 50 landrutor): mittpunkten i kolkartans DeSO (full precision, som desoVid i
    samlad.html), annars närmaste ruta inom sex rutor (byggLage). Till hektar_deso.json: {"HB", "h": [rutindex], "deso": [kod]}.
    Används för läget per yta (bilar per hushåll och körsträcka), så att Road2Zero och kolkartan får samma värden."""
    r = r or json.loads((rot / "data" / "rutnat.json").read_text(encoding="utf-8"))
    fl = las_pixlar(rot, r, "flaggor")
    land = (fl & r["flaggor"]["land"]) > 0
    H, W = r["hojd"], r["bredd"]
    HB, HH = W // 10, H // 10
    n = land[:HH * 10, :HB * 10].reshape(HH, 10, HB, 10).sum(axis=(1, 3))
    rr, cc = np.nonzero(n >= 50)
    deso = json.loads((rot / "data" / "deso.geojson").read_text(encoding="utf-8"))
    geo = [(f["properties"]["id"], prep(shape(f["geometry"]))) for f in deso["features"]]
    kod = {}
    for r0, c0 in zip(rr, cc):
        E = r["x0"] + c0 * 100 + 50
        N = r["y0"] - r0 * 100 - 50
        lat, lon = bak(N, E)
        p = Point(lon, lat)
        kod[(int(r0), int(c0))] = next((k for k, g in geo if g.contains(p)), None)
    for (r0, c0), k in list(kod.items()):
        if k is not None:
            continue
        hittad = None
        for d in range(1, 7):
            for dr in range(-d, d + 1):
                for dc in range(-d, d + 1):
                    x = kod.get((r0 + dr, c0 + dc))
                    if x is not None:
                        hittad = x
                        break
                if hittad:
                    break
            if hittad:
                break
        kod[(r0, c0)] = hittad
    h = [int(r0 * HB + c0) for r0, c0 in zip(rr, cc)]
    (ut / "hektar_deso.json").write_text(json.dumps({"HB": HB, "h": h, "deso": [kod[(int(a), int(b))] for a, b in zip(rr, cc)]},
                                                    separators=(",", ":")), encoding="utf-8")


def deso_land(rot: Path) -> dict:
    """DeSO-polygonerna klippta mot land (SCB DeSO 2025 och OpenStreetMaps landpolygoner, som kolkartan visar dem),
    så att gränserna inte går ut i havet. Kod → ringar (ytterringar och hål, lon/lat med 5 decimaler)."""
    g = json.loads((rot / "data" / "deso.geojson").read_text(encoding="utf-8"))
    ut = {}
    for f in g["features"]:
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        ut[f["properties"]["id"]] = [[[round(x, 5), round(y, 5)] for x, y, *_ in ring] for poly in polys for ring in poly]
    return ut


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    m = bygg(Path(sys.argv[1]))
    print(f"Skrev {UT} (kolkartan {m['kolkarta_version']}, {len(m['deso'])} DeSO)")
