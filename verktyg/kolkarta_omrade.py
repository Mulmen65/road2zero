"""Bygger ett utdrag av kolkartan för ett nytt område (t.ex. Gävle kommun) ur öppna källor, vid sidan av Malmö.

Malmöutdraget i gemensamt/data/kolkarta/ rörs aldrig. Det nya utdraget skrivs till gemensamt/data/kolkarta/<område>/
i samma format som Malmös (soc, dom, bio, tak, land per 10 m-ruta, SWEREF 99 TM), delat i plattor om 1 000 × 1 000
rutor (10 × 10 km) så att appen bara läser de plattor som en yta berör. Plattor utan land skrivs inte.

Steg:
  python verktyg/kolkarta_omrade.py ndvi --bbox E0 N0 E1 N1 --ut KÄLLMAPP
      NDVI ur Sentinel-2 L2A (öppna arkivet sentinel-cogs hos AWS): median av molnfria sommarscener 2024–2025,
      moln, skuggor och snö bortmaskade med scenklassningen (SCL). Skriver KÄLLMAPP/ndvi_s2.tif.
  python verktyg/kolkarta_omrade.py bygg --id gavle --namn Gävle --kommun 2180 --bbox E0 N0 E1 N1 --kalla KÄLLMAPP

KÄLLMAPP ska innehålla (filnamnen får ha ett suffix, t.ex. slu2023_soc_gavle.tif):
  slu2023_soc*.tif, slu2023_dom*.tif  SLU:s markkolskartor 2023, kg C/ha (länsfiler, gis.slu.se/data/carbon/2023/)
  sgd2_bio*.tif                       Skogliga grunddata SGD2_BIO, t torrsubstans/ha (SLU/Skogsstyrelsen)
  nmd2023*.tif                        Naturvårdsverkets NMD 2023 basskikt (koder; 51 byggnad, 61 sjö och vattendrag, 62 hav)
  ndvi_s2*.tif                        från steget ndvi (uint8, NDVI = värde/100 − 1)
  osm_byggnader/*.json                Overpass-svar (out geom) med building=*, för takandelen

Samma regler som Malmöutdraget (kolkartan 4.20): markkol och DOM i 0,1 t C/ha; biomassa = SGD2_BIO × 0,47 t C/t ts, bara i
urvalet Vegetation (NDVI ≥ 0,5, inte NMD byggnad eller vatten), lagrad i 0,1 t C/ha; takandel i hela procent ur byggnadsytor
lagda på 1 m-rutnät (aldrig all_touched); land = inom kommunens DeSO (SCB DeSO 2025) och inte hav (NMD 62).
Biomassan kalibreras INTE: kolkartans kalibrering bygger på Malmös stadsträd och gäller inte andra områden.
Percentilgränserna för kartlagret räknas här bland utdragets landrutor och sparas i kolkarta.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import gzip
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gemensamt.kolkarta import PCT, POOLER, fram  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "gemensamt" / "data"
PLATTA = 1000                     # rutor per platta och led
BIO_KOLHALT = 0.47                # t C per t torrsubstans, som kolkartan
NDVI_MIN = 0.5                    # urvalet Vegetation, som kolkartan
S2 = "https://sentinel-cogs.s3.us-west-2.amazonaws.com"
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")


def rutnat(bbox):
    from rasterio.transform import from_origin
    E0, N0, E1, N1 = bbox
    return from_origin(E0, N1, 10, 10), int(round((N1 - N0) / 10)), int(round((E1 - E0) / 10))


# ---------- NDVI ur Sentinel-2 ----------
def _lista(prefix: str) -> list[str]:
    import re
    url = f"{S2}/?list-type=2&delimiter=/&prefix={prefix}"
    txt = urllib.request.urlopen(url, timeout=60).read().decode()
    return re.findall(r"<Prefix>([^<]*L2A/)</Prefix>", txt)


def _mgrs_rutor(bbox) -> list[str]:
    """Sentinel-2-rutor (zon 33, band V) som täcker utsnittet. SWEREF 99 TM har samma projektion som UTM zon 33."""
    E0, N0, E1, N1 = bbox
    kol = "STUVWXYZ"   # 100 km-kolumner i zon 33: S = 100–200 km … (östlig koordinat // 100 km)
    rad = "ABCDEFGHJKLMNPQRSTUV"
    ut = []
    for e in range(int(E0 // 100000), int(E1 // 100000) + 1):
        for n in range(int((N0 - 9800) // 100000), int(N1 // 100000) + 1):
            # zon 33 är udda: radbokstaven börjar på A vid 0 m (udda zoner har ingen förskjutning)
            ut.append(kol[e - 1] + rad[n % 20])
    return ut


def ndvi(bbox, ut: Path, ar=(2024, 2025), manader=(6, 7, 8), per_ruta=4, max_moln=20.0):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    tr, H, W = rutnat(bbox)
    scener = []
    for ruta in _mgrs_rutor(bbox):
        kand = []
        for a in ar:
            for mn in manader:
                for p in _lista(f"sentinel-s2-l2a-cogs/33/V/{ruta}/{a}/{mn}/"):
                    namn = p.rstrip("/").split("/")[-1]
                    try:
                        item = json.load(urllib.request.urlopen(f"{S2}/{p}{namn}.json", timeout=60))
                    except Exception:
                        continue
                    pr = item["properties"]
                    moln = pr.get("eo:cloud_cover", 100)
                    if moln <= max_moln and pr.get("s2:nodata_pixel_percentage", 0) < 50:
                        kand.append((moln, p, pr.get("earthsearch:boa_offset_applied", False)))
        kand.sort()
        scener += kand[:per_ruta]
        print(ruta, len(kand), "kandidater, valda", [k[1].split("/")[-2] for k in kand[:per_ruta]], file=sys.stderr)
    if not scener:
        raise SystemExit("Inga molnfria sommarscener hittades.")
    resultat = np.zeros((H, W), dtype=np.uint8)
    for r0 in range(0, H, PLATTA):
        h = min(PLATTA, H - r0)
        from rasterio.transform import from_origin
        t = from_origin(bbox[0], bbox[3] - r0 * 10, 10, 10)
        stack = []
        for _, p, offset_gjord in scener:
            band = {}
            for b, res in (("B04", Resampling.bilinear), ("B08", Resampling.bilinear), ("SCL", Resampling.nearest)):
                with rasterio.open(f"/vsicurl/{S2}/{p}{b}.tif") as s, WarpedVRT(
                        s, crs="EPSG:3006", transform=t, width=W, height=h, resampling=res, nodata=0) as v:
                    band[b] = v.read(1).astype(np.float32)
            rod, nir = band["B04"], band["B08"]
            if not offset_gjord:          # rådata från 2022 och senare har +1000 i reflektansen
                rod, nir = rod - 1000, nir - 1000
            nd = (nir - rod) / np.maximum(nir + rod, 1)
            ok = (band["B04"] > 0) & ~np.isin(band["SCL"], [0, 1, 3, 8, 9, 10, 11])
            stack.append(np.where(ok, nd, np.nan))
        with np.errstate(all="ignore"):
            import warnings
            warnings.simplefilter("ignore")
            med = np.nanmedian(np.stack(stack), axis=0)
        resultat[r0:r0 + h] = np.where(np.isfinite(med), np.clip(np.floor((med + 1) * 100 + 1e-6), 0, 200), 0).astype(np.uint8)
        print(f"NDVI rad {r0 + h}/{H}", file=sys.stderr)
    ut.mkdir(parents=True, exist_ok=True)
    with rasterio.open(ut / "ndvi_s2.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="uint8", crs="EPSG:3006",
                       transform=tr, compress="deflate", predictor=2, tiled=True, nodata=0) as d:
        d.write(resultat, 1)
        d.scales, d.offsets = (0.01,), (-1.0,)
        d.update_tags(KALLA="Contains modified Copernicus Sentinel data " + "–".join(map(str, ar)),
                      SCENER=",".join(p.split("/")[-2] for _, p, _ in scener))
    return [p.split("/")[-2] for _, p, _ in scener]


# ---------- byggnader (OpenStreetMap) ----------
def byggnader(mapp: Path) -> list:
    """Byggnadspolygoner i SWEREF 99 TM ur sparade Overpass-svar (way och multipolygon-relationer), varje id en gång."""
    from shapely.geometry import Polygon
    sedda, ut = set(), []

    def ring(geom):
        a = np.array([[p["lat"], p["lon"]] for p in geom if p], dtype=float)
        if len(a) < 4:
            return None
        N, E = fram(a[:, 0], a[:, 1])
        return list(zip(E, N))

    for f in sorted(glob.glob(str(mapp / "*.json"))):
        for el in json.load(open(f, encoding="utf-8")).get("elements", []):
            nyckel = (el["type"], el["id"])
            if nyckel in sedda:
                continue
            sedda.add(nyckel)
            if el["type"] == "way" and el.get("geometry"):
                r = ring(el["geometry"])
                if r:
                    ut.append(Polygon(r).buffer(0))
            elif el["type"] == "relation":
                yttre = [ring(m["geometry"]) for m in el.get("members", []) if m.get("role") == "outer" and m.get("geometry")]
                inre = [ring(m["geometry"]) for m in el.get("members", []) if m.get("role") == "inner" and m.get("geometry")]
                for y in filter(None, yttre):
                    p = Polygon(y)
                    for i in filter(None, inre):
                        q = Polygon(i)
                        if p.contains(q.representative_point()):
                            p = p.difference(q)
                    ut.append(p.buffer(0))
    return [p for p in ut if not p.is_empty]


def takandel(polys, tree, t0E: float, t0N: float, h: int, w: int) -> np.ndarray:
    """Andel tak per 10 m-ruta i hela procent: byggnadsytorna på 1 m-rutnät (mittpunkt i ytan), räknat per ruta."""
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from shapely.geometry import box
    ram = box(t0E, t0N - h * 10, t0E + w * 10, t0N)
    urval = [polys[i] for i in tree.query(ram)] if len(polys) else []
    if not urval:
        return np.zeros((h, w), dtype=np.uint8)
    m = rasterize([(p, 1) for p in urval], out_shape=(h * 10, w * 10), transform=from_origin(t0E, t0N, 1, 1),
                  fill=0, dtype="uint8")
    return m.reshape(h, 10, w, 10).sum(axis=(1, 3)).astype(np.uint8)   # 100 delrutor à 1 m² = procent


# ---------- utdraget ----------
def _fil(kalla: Path, monster: str) -> str | None:
    f = sorted(glob.glob(str(kalla / monster)))
    return f[0] if f else None


def las(fil, bbox, r0, k0, h, w, typ="float64"):
    """Fönster ur en källfil i utsnittets rutnät (källan ska ha 10 m-rutor i SWEREF 99 TM, men inte samma utsträckning)."""
    import rasterio
    from rasterio.windows import from_bounds
    E0 = bbox[0] + k0 * 10
    N1 = bbox[3] - r0 * 10
    with rasterio.open(fil) as s:
        assert abs(s.res[0] - 10) < 1e-6 and s.crs.to_epsg() in (3006, None), f"{fil}: väntade 10 m SWEREF 99 TM"
        win = from_bounds(E0, N1 - h * 10, E0 + w * 10, N1, transform=s.transform).round_offsets().round_lengths()
        a = s.read(1, window=win, boundless=True, fill_value=s.nodata if s.nodata is not None else 0).astype(typ)
        if s.nodata is not None and not (isinstance(s.nodata, float) and math.isnan(s.nodata)):
            a[a == s.nodata] = 0
    return np.nan_to_num(a)


def kommunytor(kommun: str) -> list:
    from shapely.geometry import Polygon
    d = json.loads((DATA / "vagvis_deso.json").read_text(encoding="utf-8"))
    ut = []
    for x in d["deso"]:
        if x["kommun"] != kommun:
            continue
        for r in x["ringar"]:
            a = np.asarray(r, dtype=float)
            N, E = fram(a[:, 1], a[:, 0])
            ut.append(Polygon(list(zip(E, N))).buffer(0))
    return ut


def skriv(mapp: Path, namn: str, a: np.ndarray):
    (mapp / f"{namn}.bin.gz").write_bytes(gzip.compress(a.tobytes(), compresslevel=9, mtime=0))


def bygg(id_: str, namn: str, kommun: str, bbox, kalla: Path, ut_rot: Path = DATA / "kolkarta") -> dict:
    import shutil

    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from shapely.strtree import STRtree
    filer = {k: _fil(kalla, m) for k, m in (("soc", "slu2023_soc*.tif"), ("dom", "slu2023_dom*.tif"),
                                             ("bio", "sgd2_bio*.tif"), ("nmd", "nmd2023*.tif"), ("ndvi", "ndvi_s2*.tif"))}
    saknas = [k for k in ("soc", "dom", "bio", "ndvi") if not filer[k]]
    if saknas:
        raise SystemExit(f"Saknar källfiler i {kalla}: {saknas}")
    _, H, W = rutnat(bbox)
    ut = ut_rot / id_
    if ut.exists():
        shutil.rmtree(ut)
    ut.mkdir(parents=True)
    kommun_polys = kommunytor(kommun)
    polys = byggnader(kalla / "osm_byggnader") if (kalla / "osm_byggnader").is_dir() else []
    tree = STRtree(polys) if polys else None
    print(f"{len(polys)} byggnader, {len(kommun_polys)} DeSO-ytor", file=sys.stderr)
    plattor, samp = [], {p: [] for p in POOLER}
    summa = {"soc": 0, "dom": 0, "bio": 0, "land": 0, "tak_m2": 0}
    for r0 in range(0, H, PLATTA):
        for k0 in range(0, W, PLATTA):
            h, w = min(PLATTA, H - r0), min(PLATTA, W - k0)
            x0, y0 = bbox[0] + k0 * 10, bbox[3] - r0 * 10
            t = from_origin(x0, y0, 10, 10)
            inom = rasterize([(p, 1) for p in kommun_polys], out_shape=(h, w), transform=t, fill=0, dtype="uint8").astype(bool)
            nmd = las(filer["nmd"], bbox, r0, k0, h, w, "int32") if filer["nmd"] else np.zeros((h, w), np.int32)
            land = inom & (nmd != 62)
            if not land.any():
                continue
            soc = np.where(land, np.clip(np.round(las(filer["soc"], bbox, r0, k0, h, w) / 100), 0, 65535), 0).astype("<u2")
            dom = np.where(land, np.clip(np.round(las(filer["dom"], bbox, r0, k0, h, w) / 100), 0, 65535), 0).astype("<u2")
            ndvi_ = las(filer["ndvi"], bbox, r0, k0, h, w) / 100 - 1
            veg = land & (ndvi_ >= NDVI_MIN - 1e-9) & (nmd != 51) & ~np.isin(nmd, [61, 62])
            sgd = np.maximum(las(filer["bio"], bbox, r0, k0, h, w), 0)
            bio = np.where(veg, np.clip(np.round(sgd * BIO_KOLHALT * 10), 0, 65535), 0).astype("<u2")
            tak = np.where(land, takandel(polys, tree, x0, y0, h, w), 0).astype("u1") if tree else np.zeros((h, w), "u1")
            pm = f"p{r0 // PLATTA:02d}_{k0 // PLATTA:02d}"
            (ut / pm).mkdir()
            for nm, a in (("soc", soc), ("dom", dom), ("bio", bio), ("tak", tak)):
                skriv(ut / pm, nm, a)
            (ut / pm / "land.bin.gz").write_bytes(gzip.compress(np.packbits(land).tobytes(), compresslevel=9, mtime=0))
            (ut / pm / "kolkarta.json").write_text(json.dumps(
                {"crs": "EPSG:3006", "x0": x0, "y0": y0, "cell": 10, "bredd": w, "hojd": h, "omrade": namn, "deso": []},
                ensure_ascii=False), encoding="utf-8")
            plattor.append({"mapp": pm, "x0": x0, "y0": y0, "bredd": w, "hojd": h})
            # värden per landruta till percentilerna, samma regler som kolkarta._varden
            v = {"soc": soc / 10, "dom": dom / 10, "bio": bio.astype(np.float32) * (100 - tak.astype(np.float32)) / 1000,
                 "kol": (soc.astype(np.float32) + dom) / 10}
            for p in POOLER:
                x = v[p][land].astype(np.float32)
                samp[p].append(x[x > 0])
            summa["soc"] += int(soc.astype(np.int64).sum()); summa["dom"] += int(dom.astype(np.int64).sum())
            summa["bio"] += int((bio.astype(np.int64) * (100 - tak.astype(np.int64))).sum())
            summa["land"] += int(land.sum()); summa["tak_m2"] += int(tak.astype(np.int64)[land].sum())
            print(pm, int(land.sum()), "landrutor", file=sys.stderr)
    granser = {}
    for p in POOLER:
        v = np.concatenate(samp[p])
        q = np.quantile(v, PCT, method="closest_observation")
        if len(np.unique(q)) < len(q):
            q = np.linspace(q[0], q[-1], len(PCT))
        granser[p] = [round(float(x), 1) for x in q]
    meta = {
        "crs": "EPSG:3006", "x0": bbox[0], "y0": bbox[3], "cell": 10, "bredd": W, "hojd": H, "omrade": namn, "kommunkod": kommun,
        "enheter": {"soc": "0,1 t C/ha", "dom": "0,1 t C/ha", "bio": "0,1 t C/ha (okalibrerad, urvalet Vegetation)",
                    "tak": "procent", "land": "1 bit per ruta"},
        "kalibrering": None, "plattor": plattor, "klassgranser": granser, "deso": [],
        "byggd": dt.date.today().isoformat(),
        "summa": {"soc_t": summa["soc"] / 1000, "dom_t": summa["dom"] / 1000, "bio_t": summa["bio"] / 1e5,
                  "land_ha": summa["land"] / 100, "tak_ha": summa["tak_m2"] / 1e4},
        "kallor": ["SLU markkolskartor 2023 (SOC 0–0,5 m och DOM)", "SLU/Skogsstyrelsen Skogliga grunddata SGD2_BIO",
                   "Contains modified Copernicus Sentinel data 2024–2025 (Sentinel-2 L2A, NDVI)",
                   "© OpenStreetMap-bidragsgivare, ODbL (byggnader)" if polys else "takandel saknas",
                   "Naturvårdsverket NMD 2023 (CC0)" if filer["nmd"] else "NMD saknas", "SCB DeSO 2025 (kommungräns)"],
        "kallfiler": {k: os.path.basename(v) if v else None for k, v in filer.items()},
    }
    (ut / "kolkarta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="steg", required=True)
    a = sub.add_parser("ndvi"); a.add_argument("--bbox", nargs=4, type=float, required=True); a.add_argument("--ut", type=Path, required=True)
    b = sub.add_parser("bygg")
    for x in ("--id", "--namn", "--kommun"):
        b.add_argument(x, required=True)
    b.add_argument("--bbox", nargs=4, type=float, required=True); b.add_argument("--kalla", type=Path, required=True)
    b.add_argument("--ut", type=Path, default=DATA / "kolkarta")
    args = p.parse_args()
    if args.steg == "ndvi":
        print(ndvi(tuple(args.bbox), args.ut))
    else:
        m = bygg(args.id, args.namn, args.kommun, tuple(args.bbox), args.kalla, args.ut)
        print(json.dumps({k: m[k] for k in ("summa", "klassgranser")}, ensure_ascii=False, indent=1))
        print(len(m["plattor"]), "plattor")


if __name__ == "__main__":
    main()
