"""Kolförrådet i marken per 10 m-ruta och DeSO-uppgifter för hushållens bilar (Malmö), utan Streamlit.

Underlaget är ett eller flera utdrag. Malmös ligger i data/kolkarta/ (byggt av verktyg/hamta_kolkarta.py) och fler
områden i undermappar, data/kolkarta/<område>/ (byggda av verktyg/kolkarta_omrade.py ur öppna källor). Ett utdrag är
antingen ett enda rutnät eller delat i plattor (undermappar med samma filer), så att bara de plattor som en yta
berör läses. En ruta räknas till en yta när rutans mittpunkt ligger i ytan, och varje ruta räknas en gång även när
ytor överlappar. Varje yta räknas i de utdrag den ligger i; utdragen överlappar inte.
"""
from __future__ import annotations

import gzip
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

MAPP = Path(__file__).parent / "data" / "kolkarta"


# ---------- SWEREF 99 TM (Gauss–Krüger, GRS 80), samma formler som kolkartan ----------
_a, _f, _k0, _l0, _FE = 6378137.0, 1 / 298.257222101, 0.9996, math.radians(15), 500000.0
_e2 = _f * (2 - _f)
_n = _f / (2 - _f)
_ar = _a / (1 + _n) * (1 + _n ** 2 / 4 + _n ** 4 / 64)
_A, _B = _e2, (5 * _e2 ** 2 - _e2 ** 3) / 6
_C, _D = (104 * _e2 ** 3 - 45 * _e2 ** 4) / 120, 1237 * _e2 ** 4 / 1260
_b = [_n / 2 - 2 * _n ** 2 / 3 + 5 * _n ** 3 / 16 + 41 * _n ** 4 / 180, 13 * _n ** 2 / 48 - 3 * _n ** 3 / 5 + 557 * _n ** 4 / 1440,
      61 * _n ** 3 / 240 - 103 * _n ** 4 / 140, 49561 * _n ** 4 / 161280]
_d = [_n / 2 - 2 * _n ** 2 / 3 + 37 * _n ** 3 / 96 - _n ** 4 / 360, _n ** 2 / 48 + _n ** 3 / 15 - 437 * _n ** 4 / 1440,
      17 * _n ** 3 / 480 - 37 * _n ** 4 / 840, 4397 * _n ** 4 / 161280]
_As = _e2 + _e2 ** 2 + _e2 ** 3 + _e2 ** 4
_Bs = -(7 * _e2 ** 2 + 17 * _e2 ** 3 + 30 * _e2 ** 4) / 6
_Cs, _Ds = (224 * _e2 ** 3 + 889 * _e2 ** 4) / 120, -4279 * _e2 ** 4 / 1260


def fram(lat, lon):
    """WGS 84 (grader) → SWEREF 99 TM. Returnerar (N, E); fungerar på tal och numpy-vektorer."""
    p, l = np.radians(lat), np.radians(lon)
    s = np.sin(p) ** 2
    ps = p - np.sin(p) * np.cos(p) * (_A + _B * s + _C * s * s + _D * s ** 3)
    dl = l - _l0
    xi = np.arctan(np.tan(ps) / np.cos(dl))
    eta = np.arctanh(np.cos(ps) * np.sin(dl))
    x, y = xi, eta
    for k in range(1, 5):
        x = x + _b[k - 1] * np.sin(2 * k * xi) * np.cosh(2 * k * eta)
        y = y + _b[k - 1] * np.cos(2 * k * xi) * np.sinh(2 * k * eta)
    return _k0 * _ar * x, _k0 * _ar * y + _FE


def bak(N, E):
    """SWEREF 99 TM → WGS 84. Returnerar (lat, lon)."""
    xi, eta = N / (_k0 * _ar), (E - _FE) / (_k0 * _ar)
    x, y = xi, eta
    for k in range(1, 5):
        x = x - _d[k - 1] * np.sin(2 * k * xi) * np.cosh(2 * k * eta)
        y = y - _d[k - 1] * np.cos(2 * k * xi) * np.sinh(2 * k * eta)
    ps = np.arcsin(np.sin(x) / np.cosh(y))
    dl = np.arctan(np.sinh(y) / np.cos(x))
    s = np.sin(ps) ** 2
    p = ps + np.sin(ps) * np.cos(ps) * (_As + _Bs * s + _Cs * s * s + _Ds * s ** 3)
    return np.degrees(p), np.degrees(_l0 + dl)


# ---------- underlaget ----------
def finns(mapp: Path = MAPP) -> bool:
    """Malmöutdraget (eller ett angivet utdrag) finns."""
    return (mapp / "kolkarta.json").exists()


def utdrag() -> list[Path]:
    """Alla utdrag: Malmö först, sedan undermapparna i bokstavsordning."""
    ut = [MAPP] if finns(MAPP) else []
    if MAPP.is_dir():
        ut += sorted(p for p in MAPP.iterdir() if p.is_dir() and finns(p))
    return ut


def nagot_utdrag() -> bool:
    return bool(utdrag())


@lru_cache(maxsize=None)
def meta(mapp: Path) -> dict:
    """Utdragets kolkarta.json utan pixlar."""
    return json.loads((mapp / "kolkarta.json").read_text(encoding="utf-8"))


def omrade(mapp: Path) -> str:
    return meta(mapp).get("omrade", "Malmö")


def plattor(mapp: Path) -> list[tuple[Path, tuple[float, float, float, float]]]:
    """Utdragets rutnät som (mapp, (E0, N0, E1, N1)) i SWEREF 99 TM; ett odelat utdrag är en enda platta."""
    m = meta(mapp)
    c = m["cell"]
    lista = m.get("plattor") or [{"mapp": "", "x0": m["x0"], "y0": m["y0"], "bredd": m["bredd"], "hojd": m["hojd"]}]
    return [(mapp / p["mapp"] if p["mapp"] else mapp, (p["x0"], p["y0"] - p["hojd"] * c, p["x0"] + p["bredd"] * c, p["y0"]))
            for p in lista]


def _omfang(geom: dict) -> tuple[float, float, float, float] | None:
    """Geometrins utbredning (E0, N0, E1, N1) i SWEREF 99 TM."""
    pts = [p for r in _ringar(geom) for p in r]
    if not pts:
        return None
    a = np.asarray(pts, dtype=float)
    N, E = fram(a[:, 1], a[:, 0])
    return float(E.min()), float(N.min()), float(E.max()), float(N.max())


def _overlappar(a, b, marginal: float = 10.0) -> bool:
    return a is not None and not (a[2] < b[0] - marginal or a[0] > b[2] + marginal or a[3] < b[1] - marginal or a[1] > b[3] + marginal)


@lru_cache(maxsize=12)
def ladda(mapp: Path = MAPP) -> dict:
    m = json.loads((mapp / "kolkarta.json").read_text(encoding="utf-8"))
    H, W = m["hojd"], m["bredd"]

    def las(namn, typ):
        return np.frombuffer(gzip.decompress((mapp / f"{namn}.bin.gz").read_bytes()), dtype=typ).reshape(H, W)
    m["soc"], m["dom"], m["bio"] = las("soc", "<u2"), las("dom", "<u2"), las("bio", "<u2")
    m["tak"] = las("tak", "u1")
    m["land"] = np.unpackbits(np.frombuffer(gzip.decompress((mapp / "land.bin.gz").read_bytes()), "u1"))[:H * W] \
        .reshape(H, W).astype(bool)
    return m


def _ringar(geom: dict) -> list[list[list]]:
    """Polygonernas ringar (ytterring och hål) ur en GeoJSON-geometri."""
    t = geom.get("type")
    if t == "Polygon":
        return [list(r) for r in geom["coordinates"]]
    if t == "MultiPolygon":
        return [list(r) for p in geom["coordinates"] for r in p]
    return []


def rutor(geom: dict, m: dict) -> np.ndarray:
    """Platta index (rad·bredd + kolumn) för landrutor vars mittpunkt ligger i ytan (jämn–udda-regeln, hål räknas bort)."""
    ringar = []
    for r in _ringar(geom):
        a = np.asarray(r, dtype=float)
        if len(a) < 3:
            continue
        N, E = fram(a[:, 1], a[:, 0])
        ringar.append((E, N))
    if not ringar:
        return np.empty(0, dtype=np.int64)
    c = m["cell"]
    allE = np.concatenate([r[0] for r in ringar]); allN = np.concatenate([r[1] for r in ringar])
    k0 = max(0, int(math.floor((allE.min() - m["x0"]) / c)))
    k1 = min(m["bredd"] - 1, int(math.floor((allE.max() - m["x0"]) / c)))
    r0 = max(0, int(math.floor((m["y0"] - allN.max()) / c)))
    r1 = min(m["hojd"] - 1, int(math.floor((m["y0"] - allN.min()) / c)))
    if k1 < k0 or r1 < r0:
        return np.empty(0, dtype=np.int64)
    kk, rr = np.meshgrid(np.arange(k0, k1 + 1), np.arange(r0, r1 + 1))
    px = m["x0"] + kk * c + c / 2
    py = m["y0"] - rr * c - c / 2
    inne = np.zeros(px.shape, dtype=bool)
    for E, N in ringar:
        j = len(E) - 1
        for i in range(len(E)):
            xi, yi, xj, yj = E[i], N[i], E[j], N[j]
            if yi != yj:
                kors = ((yi > py) != (yj > py)) & (px < (xj - xi) * (py - yi) / (yj - yi) + xi)
                inne ^= kors
            j = i
    idx = (rr * m["bredd"] + kk)[inne]
    return idx[m["land"].ravel()[idx]]


def pooler(idx: np.ndarray, m: dict) -> dict:
    """Kolförråd i t C för rutorna: SOC, DOM och biomassa (urvalet Vegetation), samt landareal i ha."""
    soc = int(m["soc"].ravel()[idx].astype(np.int64).sum())
    dom = int(m["dom"].ravel()[idx].astype(np.int64).sum())
    bio = int((m["bio"].ravel()[idx].astype(np.int64) * (100 - m["tak"].ravel()[idx].astype(np.int64))).sum())
    # pixel = 0,01 ha; värden i 0,1 t C/ha → t C = värde / 1000; biomassan också × takandel / 100
    return {"soc_t": soc / 1000, "dom_t": dom / 1000, "bio_t": bio / 1e5, "ha": len(idx) / 100}


def ytor(objekt: list[tuple[str, dict]], m: dict) -> tuple[dict[str, dict], np.ndarray]:
    """Kolförråd per nyckel för en lista (nyckel, geometri). En ruta räknas till den första yta som täcker den."""
    tagna = np.zeros(m["bredd"] * m["hojd"], dtype=bool)
    ut: dict[str, list] = {}
    for nyckel, g in objekt:
        i = rutor(g, m)
        i = i[~tagna[i]]
        tagna[i] = True
        ut.setdefault(nyckel, []).append(i)
    alla = np.flatnonzero(tagna)
    return {k: pooler(np.concatenate(v), m) for k, v in ut.items()}, alla


def deso_tabell(m: dict | None = None) -> list[dict]:
    return (m or ladda())["deso"]


def berika(rader: list[dict], geometrier: list[tuple[str, str, dict]], m: dict | None = None) -> dict | None:
    """Lägger kolförrådet ur kartan (soc_t, dom_t, bio_t, ha) på CRB-raderna. Returnerar summan, eller None när
    underlaget saknas. Ytor utanför kartans utsnitt får 0 ha och räknas med de vanliga markövergångarna."""
    noll = {"soc_t": 0.0, "dom_t": 0.0, "bio_t": 0.0, "ha": 0.0}
    if m is not None:
        per, alla = ytor([(i, g) for i, _, g in geometrier], m)
        for r in rader:
            r.update(per.get(r["id"], noll))
        return pooler(alla, m)
    if not utdrag():
        return None
    objekt = [(i, g) for i, _, g in geometrier]
    omf = [_omfang(g) for _, g in objekt]
    per_tot: dict = {}
    tot = None
    for mapp in utdrag():
        for pm, ram in plattor(mapp):
            del_ = [o for o, b in zip(objekt, omf) if _overlappar(b, ram)]
            if not del_:
                continue
            mm = ladda(pm)
            per, alla = ytor(del_, mm)
            if not len(alla):
                continue
            for k_, v in per.items():
                if v["ha"]:
                    per_tot[k_] = _summa(per_tot.get(k_), v)
            tot = _summa(tot, pooler(alla, mm))
    for r in rader:
        r.update(per_tot.get(r["id"], noll))
    return tot or dict(noll)


def _summa(a: dict | None, b: dict) -> dict:
    """Summan av två kolförråd; med bara ett blir det oförändrat (samma tal som med ett enda utdrag)."""
    return dict(b) if a is None else {k_: a[k_] + b[k_] for k_ in b}


# ---------- kartlager ----------
POOLER = {"soc": "Markkol (SOC)", "dom": "Förna och död ved (DOM)", "bio": "Biogent kol (biomassa)", "kol": "Markkol och DOM",
          "tot": "Totalt (markkol, DOM och biomassa)"}
PCT = (0.05, 0.25, 0.5, 0.75, 0.95)
KLASSFARG = ("#f1eedc", "#cfdca5", "#a3c98a", "#7fb77e", "#2f8a6a", "#1b4f5c")   # kolkartans gröna skala, låg → hög


def _varden(pool: str, m: dict) -> np.ndarray:
    """t C/ha per 10 m-ruta för poolen (biomassan efter takandel). kol = markkol och DOM, tot = kol och biomassan."""
    if pool == "tot":
        return _varden("kol", m) + _varden("bio", m)
    if pool == "kol":
        return (m["soc"].astype(np.float32) + m["dom"]) / 10
    if pool == "bio":
        return m["bio"].astype(np.float32) * (100 - m["tak"].astype(np.float32)) / 1000
    return m[pool].astype(np.float32) / 10


@lru_cache(maxsize=32)
def klassgranser(pool: str, mapp: Path = MAPP) -> tuple[float, ...]:
    """Percentilgränser (5, 25, 50, 75 och 95 %) bland utdragets landrutor med värde > 0, som kolkartans percentilkarta.
    Ett utdrag i plattor har gränserna räknade när det byggdes (klassgranser i kolkarta.json)."""
    sparade = meta(mapp).get("klassgranser") or {}
    if pool in sparade:
        return tuple(sparade[pool])
    if "plattor" in meta(mapp):            # pool som saknas i de sparade gränserna: räknas ur alla plattor
        delar = []
        for pm, _ in plattor(mapp):
            mm = ladda(pm)
            x = _varden(pool, mm)[mm["land"]]
            delar.append(x[x > 0])
        v = np.concatenate(delar)
    else:
        m = ladda(mapp)
        v = _varden(pool, m)[m["land"]]
        v = v[v > 0]
    q = np.quantile(v, PCT, method="closest_observation")
    if len(np.unique(q)) < len(q):        # SLU:s markkol är klassad, så percentilerna sammanfaller: lika steg mellan 5 och 95 %
        q = np.linspace(q[0], q[-1], len(PCT))
    return tuple(round(float(x), 1) for x in q)


def _valj_utdrag(ram: tuple[float, float, float, float]) -> Path | None:
    """Utdraget som täcker mest av ramen (E0, N0, E1, N1); None om inget överlappar."""
    bast, yta_ = None, 0.0
    for mapp in utdrag():
        s = 0.0
        for _, b in plattor(mapp):
            dx = min(ram[2], b[2]) - max(ram[0], b[0])
            dy = min(ram[3], b[3]) - max(ram[1], b[1])
            if dx > 0 and dy > 0:
                s += dx * dy
        if s > yta_:
            bast, yta_ = mapp, s
    return bast


def rasterbild(pool: str, ytor_geojson: list[dict], marginal_m: float = 250, m: dict | None = None) -> dict | None:
    """PNG (data-URI) i WGS 84 över ytornas utbredning plus marginal, färgad i percentilklasser för det utdrag som
    ytorna ligger i. None utanför alla utdrag."""
    import base64
    import io

    from PIL import Image
    lon, lat = [], []
    for g in ytor_geojson:
        for r in _ringar(g):
            for p in r:
                lon.append(p[0]); lat.append(p[1])
    if not lon:
        return None
    dlat = marginal_m / 111320
    dlon = marginal_m / (111320 * math.cos(math.radians((min(lat) + max(lat)) / 2)))
    la0, la1, lo0, lo1 = min(lat) - dlat, max(lat) + dlat, min(lon) - dlon, max(lon) + dlon
    # cirka 4 m per bildpunkt, så att 10 m-rutorna syns skarpt
    h = int(min(1400, max(50, (la1 - la0) * 111320 / 4)))
    w = int(min(1400, max(50, (lo1 - lo0) * 111320 * math.cos(math.radians(la0)) / 4)))
    LA, LO = np.meshgrid(np.linspace(la1, la0, h), np.linspace(lo0, lo1, w), indexing="ij")
    N, E = fram(LA, LO)
    mapp, namn = MAPP, "Malmö"
    if m is None:
        mapp = _valj_utdrag((float(E.min()), float(N.min()), float(E.max()), float(N.max())))
        if mapp is None:
            return None
        namn = omrade(mapp)
        delar = [pm for pm, b in plattor(mapp) if _overlappar((float(E.min()), float(N.min()), float(E.max()), float(N.max())), b, 0)]
        if len(plattor(mapp)) == 1:
            m = ladda(plattor(mapp)[0][0])
    if m is not None:
        c = ((E - m["x0"]) // m["cell"]).astype(np.int64)
        r = ((m["y0"] - N) // m["cell"]).astype(np.int64)
        inne = (c >= 0) & (c < m["bredd"]) & (r >= 0) & (r < m["hojd"])
        if not inne.any():
            return None
        rc, cc = np.clip(r, 0, m["hojd"] - 1), np.clip(c, 0, m["bredd"] - 1)
        v = _varden(pool, m)[rc, cc]
        land = m["land"][rc, cc] & inne
    else:                                    # utdrag i plattor: varje bildpunkt hämtas ur plattan den ligger i
        v = np.zeros((h, w), dtype=np.float32)
        land = np.zeros((h, w), dtype=bool)
        for pm in delar:
            mm = ladda(pm)
            c = ((E - mm["x0"]) // mm["cell"]).astype(np.int64)
            r = ((mm["y0"] - N) // mm["cell"]).astype(np.int64)
            inne = (c >= 0) & (c < mm["bredd"]) & (r >= 0) & (r < mm["hojd"])
            if inne.any():
                v[inne] = _varden(pool, mm)[r[inne], c[inne]]
                land[inne] = mm["land"][r[inne], c[inne]]
        if not land.any():
            return None
    gr = klassgranser(pool, mapp)
    klass = np.searchsorted(np.asarray(gr), v, side="left")
    farg = np.array([[int(f[i:i + 2], 16) for i in (1, 3, 5)] for f in KLASSFARG], dtype=np.uint8)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = farg[klass]
    rgba[..., 3] = np.where(land & (v > 0), 215, 0)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG")
    return {"url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
            "granser": [[la0, lo0], [la1, lo1]], "klasser": gr, "farger": KLASSFARG, "namn": POOLER[pool], "omrade": namn}


# ---------- läge och hushållens bilar (Malmö), som kolkartans flik Kol och vägtrafik ----------
def _wls(X: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    W = np.sqrt(w)[:, None]
    return np.linalg.lstsq(X * W, y * W[:, 0], rcond=None)[0]


@lru_cache(maxsize=1)
def bilmodell() -> dict:
    """Bilar per hushåll = b0 + b1 · ln(hushåll per ha) + b2 · km till Malmö C, viktad med hushållen, anpassad på Malmös DeSO.
    Skattningen hålls inom Malmös lägsta och högsta värde i dag."""
    ds = [d for d in ladda()["deso"] if d["hushall"] > 0 and d["ha"] > 0]
    X = np.array([[1.0, math.log(max(d["hushall"] / d["ha"], 1.0)), d["km_till_centrum"]] for d in ds])
    y = np.array([d["bilar"] / d["hushall"] for d in ds])
    w = np.array([float(d["hushall"]) for d in ds])
    b = _wls(X, y, w)
    pred = X @ b
    my = float((w * y).sum() / w.sum())
    r2 = 1 - float((w * (y - pred) ** 2).sum()) / float((w * (y - my) ** 2).sum())
    hh, bil = w.sum(), sum(d["bilar"] for d in ds)
    km = sum(d["bilar"] * (d["km_per_bil_kommun"] or 0) for d in ds) / bil
    return {"beta": [float(x) for x in b], "r2": r2, "n": len(ds), "min": float(y.min()), "max": float(y.max()),
            "malmo_bph": float(bil / hh), "malmo_km": float(km)}


def bilar_per_hushall(tathet: float, dist_km: float) -> float:
    m = bilmodell()
    v = m["beta"][0] + m["beta"][1] * math.log(max(tathet, 1.0)) + m["beta"][2] * dist_km
    return min(m["max"], max(m["min"], v))


def lage(fc: dict) -> dict | None:
    """Ytornas läge: area (ha, överlapp räknas en gång), avstånd från ytornas tyngdpunkt till Malmö C och DeSO med andel av arean."""
    from shapely.geometry import Point, shape
    from shapely.ops import unary_union
    m = ladda()
    delar = []
    for f in (fc or {}).get("features", []):
        g = f.get("geometry") or {}
        polys = [g["coordinates"]] if g.get("type") == "Polygon" else g.get("coordinates", []) if g.get("type") == "MultiPolygon" else []
        for p in polys:
            ringar = []
            for r in p:
                a = np.asarray(r, dtype=float)
                N, E = fram(a[:, 1], a[:, 0])
                ringar.append(list(zip(E, N)))
            if len(ringar[0]) >= 3:
                delar.append(shape({"type": "Polygon", "coordinates": ringar}).buffer(0))
    if not delar:
        return None
    u = unary_union(delar)
    if u.is_empty:
        return None
    c = u.centroid
    mcN, mcE = fram(*m["malmo_c"])
    # DeSO: hushållsviktad mittpunkt i varje DeSO är känd; ytornas andel per DeSO tas efter närmaste DeSO-mittpunkt i SCB-gränserna
    from . import geodata
    per = {}
    for d in geodata.deso("1280"):
        ring = []
        for rr in d["ringar"]:
            a = np.asarray(rr, dtype=float)
            N, E = fram(a[:, 1], a[:, 0])
            ring.append(shape({"type": "Polygon", "coordinates": [list(zip(E, N))]}).buffer(0))
        dp = unary_union(ring)
        if dp.intersects(u):
            a = dp.intersection(u).area
            if a > 0:
                per[d["kod"]] = a
    tot = sum(per.values())
    deso = sorted(({"kod": k_, "andel": v / tot} for k_, v in per.items()), key=lambda x: -x["andel"]) if tot else []
    return {"ha": u.area / 10000, "dist_km": float(math.hypot(c.x - mcE, c.y - mcN)) / 1000, "deso": deso,
            "i_malmo": bool(deso)}


def deso_varden(deso: list[dict]) -> dict | None:
    """Areaviktade värden för ytornas DeSO: bilar per hushåll i dag och Vägvis körsträcka per bil (skattad per DeSO och kommunvärdet)."""
    per = {d["kod"]: d for d in ladda()["deso"]}
    rad = [(per[x["kod"]], x["andel"]) for x in deso if x["kod"] in per and per[x["kod"]]["hushall"] > 0]
    if not rad:
        return None
    s = sum(a for _, a in rad)
    return {"bph": sum(d["bilar"] / d["hushall"] * a for d, a in rad) / s,
            "km_deso": sum(d["km_per_bil_deso"] * a for d, a in rad) / s,
            "km_kommun": sum((d["km_per_bil_kommun"] or 0) * a for d, a in rad) / s}


def uppdatera_bilmodell(s: dict) -> None:
    """Räknar om bilar per hushåll med metoden Täthet och läge efter att byggnaderna ändrats (till exempel när Excel-mallen läggs
    ovanpå en CRB-fil), så att tätheten följer scenariots BTA och inte importens. Övriga metoder lämnas orörda."""
    mob = s.get("mobilitet") or {}
    if mob.get("bilmetod") != "modell":
        return
    ny = mobilitet_fran_lage(s)
    if ny:
        mob["bilar_per_hushall"] = ny["bilar_per_hushall"]


def mobilitet_fran_lage(s: dict) -> dict | None:
    """Bilar per hushåll ur täthet och läge (bilmodell) och körsträcka per bil skattad per DeSO, för ett scenario med CRB-ytor
    i Malmö. Samma värden som metoderna Täthet och läge och Skattad per DeSO under Mobilitet. None utanför Malmö."""
    from road2zero.konstanter import BYGGNADSTYPER
    from road2zero.scenario import takt
    fc = (s.get("crb_import") or {}).get("geojson")
    if not fc or not finns():
        return None
    lg = lage(fc)
    if not lg or not lg.get("i_malmo") or not lg["ha"]:
        return None
    dv = deso_varden(lg["deso"])
    bta = sum(sum(takt(b).values()) for b in s["byggnader"] if BYGGNADSTYPER.get(b.get("typ"), ("", False))[1])
    hh = bta / float(s["hushall"]["bta_per_hushall"] or 1)
    ut = {"bilmetod": "modell", "bilar_per_hushall": bilar_per_hushall(hh / lg["ha"], lg["dist_km"]), "kommunvarden": False,
          "tathet": hh / lg["ha"], "dist_km": lg["dist_km"]}
    if dv:
        ut.update(kmmetod="deso", km_per_bil=dv["km_deso"])
    return ut
