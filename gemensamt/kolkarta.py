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
    # NMD:s skogsklasser på fastmark (0.41.0, förlorad skogstillväxt); utdrag utan skikt räknar som förut
    m["skog"] = las("skog", "u1") if (mapp / "skog.bin.gz").is_file() else None
    return m


def _ringar(geom: dict) -> list[list[list]]:
    """Polygonernas ringar (ytterring och hål) ur en GeoJSON-geometri."""
    t = geom.get("type")
    if t == "Polygon":
        return [list(r) for r in geom["coordinates"]]
    if t == "MultiPolygon":
        return [list(r) for p in geom["coordinates"] for r in p]
    return []


def rutor(geom: dict, m: dict, bara_land: bool = True) -> np.ndarray:
    """Platta index (rad·bredd + kolumn) för landrutor vars mittpunkt ligger i ytan (jämn–udda-regeln, hål räknas bort).
    Med bara_land=False alla rutor i ytan, också vatten (ytans area som i kolkartans utbyggnadsområden)."""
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
    return idx[m["land"].ravel()[idx]] if bara_land else idx


def pooler(idx: np.ndarray, m: dict) -> dict:
    """Kolförråd i t C för rutorna: SOC, DOM och biomassa (urvalet Vegetation), samt landareal i ha."""
    soc = int(m["soc"].ravel()[idx].astype(np.int64).sum())
    dom = int(m["dom"].ravel()[idx].astype(np.int64).sum())
    bio = int((m["bio"].ravel()[idx].astype(np.int64) * (100 - m["tak"].ravel()[idx].astype(np.int64))).sum())
    # pixel = 0,01 ha; värden i 0,1 t C/ha → t C = värde / 1000; biomassan också × takandel / 100
    ut = {"soc_t": soc / 1000, "dom_t": dom / 1000, "bio_t": bio / 1e5, "ha": len(idx) / 100}
    if m.get("skog") is not None:
        k, n = np.unique(m["skog"].ravel()[idx], return_counts=True)
        ut["skog"] = {str(int(a)): int(b) / 100 for a, b in zip(k, n) if a}
    return ut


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
            for k_, v in per.items():
                if v["ha"]:
                    per_tot[k_] = _summa(per_tot.get(k_), v)
                elif "skog" in v and k_ not in per_tot:
                    per_tot[k_] = dict(v)      # ytan ligger i ett utdrag med skogsskikt men saknar land: ingen skog
            if not len(alla):
                continue
            tot = _summa(tot, pooler(alla, mm))
    for r in rader:
        r.update(per_tot.get(r["id"], noll))
    return tot or dict(noll)


def _summa(a: dict | None, b: dict) -> dict:
    """Summan av två kolförråd; med bara ett blir det oförändrat (samma tal som med ett enda utdrag). Skogen (ha per
    NMD-klass) summeras per klass; finns den bara i det ena utdraget följer den med."""
    if a is None:
        return dict(b)
    ut = {k_: a[k_] + b[k_] for k_ in b if k_ != "skog"}
    if "skog" in a or "skog" in b:
        s = dict(a.get("skog") or {})
        for k_, v in (b.get("skog") or {}).items():
            s[k_] = s.get(k_, 0.0) + v
        ut["skog"] = s
    return ut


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
    """Räknar om bilar per hushåll och körsträcka per bil för metoderna som kräver kartunderlaget (Täthet och läge, DeSO och
    Skattad per DeSO) efter att indata ändrats, till exempel när Excel-mallen läses in: tätheten följer scenariots BTA och inte
    importens. Kommunens värde, P-tal och egna värden lämnas orörda (de sätts när mallen läses)."""
    mob = s.get("mobilitet") or {}
    bil, km = mob.get("bilmetod"), mob.get("kmmetod")
    if bil not in ("modell", "deso") and km != "deso":
        return
    fc = (s.get("crb_import") or {}).get("geojson")
    lg = lage(fc) if fc and finns() else None
    if not lg or not lg.get("i_malmo"):
        return                                          # utanför Malmö: värdena i indata gäller
    dv = deso_varden(lg["deso"])
    if bil == "modell":
        ny = mobilitet_fran_lage(s)
        if ny:
            mob["bilar_per_hushall"] = ny["bilar_per_hushall"]
    elif bil == "deso" and dv:
        mob["bilar_per_hushall"] = dv["bph"]
    if km == "deso" and dv:
        mob["km_per_bil"] = dv["km_deso"]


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


# ---------- läge per yta, exakt som kolkartans utbyggnadsområden (0.41.0) ----------
@lru_cache(maxsize=1)
def _hektar() -> dict:
    """Kolkartans hektarrutor: rutor (100 m) med minst 50 landrutor (10 m), deras mittpunkt (SWEREF 99 TM och lat/lon),
    DeSO (mittpunkten i kolkartans landklippta DeSO, annars närmaste ruta inom sex rutor) och avstånd till Malmö C."""
    m = ladda()
    H, W = m["hojd"], m["bredd"]
    HB, HH = W // 10, H // 10
    n = m["land"][:HH * 10, :HB * 10].reshape(HH, 10, HB, 10).sum(axis=(1, 3))
    rr, cc = np.nonzero(n >= 50)
    E = m["x0"] + cc * 100 + 50.0
    N = m["y0"] - rr * 100 - 50.0
    la, lo = bak(N, E)
    mcN, mcE = fram(*m["malmo_c"])
    dist = np.hypot(E - mcE, N - mcN) / 1000
    fil = MAPP / "hektar_deso.json"
    if fil.is_file():                       # förberäknat med full precision (verktyg/hamta_kolkarta.py)
        hd = json.loads(fil.read_text(encoding="utf-8"))
        koder = sorted({k_ for k_ in hd["deso"] if k_})
        pos = {int(q): (koder.index(k_) if k_ else -1) for q, k_ in zip(hd["h"], hd["deso"])}
        deso = np.array([pos.get(int(r_) * HB + int(c_), -1) for r_, c_ in zip(rr, cc)], dtype=np.int32)
        return {"la": la, "lo": lo, "dist": dist, "deso": deso, "koder": koder}
    ringar = json.loads((MAPP / "deso_land.json").read_text(encoding="utf-8"))
    koder = list(ringar)
    deso = np.full(len(E), -1, dtype=np.int32)
    for j, kod in enumerate(koder):
        inne = np.zeros(len(E), dtype=bool)
        for r in ringar[kod]:
            a = np.asarray(r, dtype=float)
            if len(a) < 3:
                continue
            x0, x1, y0, y1 = a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max()
            kand = (lo >= x0) & (lo <= x1) & (la >= y0) & (la <= y1)
            if not kand.any():
                continue
            px, py = lo[kand], la[kand]
            k_ = np.zeros(len(px), dtype=bool)
            jj = len(a) - 1
            for i in range(len(a)):
                xi, yi, xj, yj = a[i, 0], a[i, 1], a[jj, 0], a[jj, 1]
                if yi != yj:
                    k_ ^= ((yi > py) != (yj > py)) & (px < (xj - xi) * (py - yi) / (yj - yi) + xi)
                jj = i
            inne[np.flatnonzero(kand)[k_]] ^= True
        deso[(deso < 0) & inne] = j
    # rutor vid kusten utan DeSO får närmaste rutas DeSO (sex rutor åt varje håll), som kolkartan
    pos = {(int(r), int(c)): i for i, (r, c) in enumerate(zip(rr, cc))}
    for i in np.flatnonzero(deso < 0):
        r0, c0 = int(rr[i]), int(cc[i])
        hittad = -1
        for d in range(1, 7):
            for dr in range(-d, d + 1):
                for dc in range(-d, d + 1):
                    q = pos.get((r0 + dr, c0 + dc))
                    if q is not None and deso[q] >= 0:
                        hittad = deso[q]
                        break
                if hittad >= 0:
                    break
            if hittad >= 0:
                break
        deso[i] = hittad
    return {"la": la, "lo": lo, "dist": dist, "deso": deso, "koder": koder}


def _i_ytan(lo: np.ndarray, la: np.ndarray, geom: dict) -> np.ndarray:
    """Punkter (lon, lat) i ytan, jämn–udda-regeln över ytans ringar (som kolkartans iPolygon)."""
    inne = np.zeros(len(lo), dtype=bool)
    polys = [geom["coordinates"]] if geom.get("type") == "Polygon" else geom.get("coordinates", []) if geom.get("type") == "MultiPolygon" else []
    for p in polys:
        ip = np.zeros(len(lo), dtype=bool)
        for k_, r in enumerate(p):
            a = np.asarray(r, dtype=float)
            if len(a) < 3:
                continue
            x = np.zeros(len(lo), dtype=bool)
            jj = len(a) - 1
            for i in range(len(a)):
                xi, yi, xj, yj = a[i, 0], a[i, 1], a[jj, 0], a[jj, 1]
                if yi != yj:
                    x ^= ((yi > la) != (yj > la)) & (lo < (xj - xi) * (la - yi) / (yj - yi) + xi)
                jj = i
            ip = x if k_ == 0 else ip & ~x
        inne |= ip
    return inne


def _deso_vid(lo: float, la: float) -> str | None:
    ringar = json.loads((MAPP / "deso_land.json").read_text(encoding="utf-8"))
    for kod, rr in ringar.items():
        inne = False
        for r in rr:
            a = np.asarray(r, dtype=float)
            jj = len(a) - 1
            for i in range(len(a)):
                xi, yi, xj, yj = a[i, 0], a[i, 1], a[jj, 0], a[jj, 1]
                if yi != yj and ((yi > la) != (yj > la)) and lo < (xj - xi) * (la - yi) / (yj - yi) + xi:
                    inne = not inne
                jj = i
        if inne:
            return kod
    return None


def lage_yta(geom: dict, bostader: float = 0.0) -> dict | None:
    """Läget för en yta i Malmö som kolkartan räknar ett utbyggnadsområde: ytans area (alla 10 m-rutor med mittpunkten i
    ytan, också vatten), täthet = bostäder per hektar av den arean, avstånd till Malmö C och DeSO-värden som medel över
    ytans hektarrutor, bilar per hushåll ur bilmodellen och körsträcka per bil ur Vägvis B_gtfs. None utanför Malmö."""
    m = ladda()
    ha_yta = len(rutor(geom, m, bara_land=False)) / 100
    h = _hektar()
    inne = _i_ytan(h["lo"], h["la"], geom)
    per = {d["kod"]: d for d in m["deso"]}
    rad = []
    if inne.any():
        for i in np.flatnonzero(inne):
            d = per.get(h["koder"][h["deso"][i]]) if h["deso"][i] >= 0 else None
            if d is not None:
                rad.append((float(h["dist"][i]), d))
    if not rad:
        # inga hektarrutor: mitten av ytans utbredning i lat/lon och DeSO där, annars Malmös värden (som kolkartan)
        pts = np.asarray([p for r in _ringar(geom) for p in r], dtype=float)
        if not len(pts):
            return None
        lo, la = (pts[:, 0].min() + pts[:, 0].max()) / 2, (pts[:, 1].min() + pts[:, 1].max()) / 2
        N, E = fram(la, lo)
        mcN, mcE = fram(*m["malmo_c"])
        d = per.get(_deso_vid(float(lo), float(la)))
        bm = bilmodell()
        d = d or {"km_per_bil_deso": bm["malmo_km"], "bilar": bm["malmo_bph"], "hushall": 1.0}
        rad = [(float(math.hypot(E - mcE, N - mcN)) / 1000, d)]
    dist = sum(x for x, _ in rad) / len(rad)
    km = sum(d["km_per_bil_deso"] for _, d in rad) / len(rad)
    bph_deso = sum(d["bilar"] / d["hushall"] for _, d in rad if d["hushall"] > 0) / max(1, sum(1 for _, d in rad if d["hushall"] > 0))
    tathet = bostader / ha_yta if ha_yta and bostader else 0.0
    return {"ha_yta": ha_yta, "tathet": tathet, "dist_km": dist, "km": km, "bph_deso": bph_deso,
            "bph": bilar_per_hushall(tathet, dist) if bostader else None, "hektarrutor": int(inne.sum())}


def uppdatera_lage(scen: dict) -> None:
    """Räknar om täthet och bilar per hushåll för ytorna i Karta & områden efter att bostäderna ändrats (till exempel i
    Excelmallens blad Ytor). Ytans area och läge ändras inte."""
    o = ((scen.get("mark") or {}).get("karta") or {}).get("omraden") or {}
    for y in o.get("ytor") or []:
        if not y.get("ha_yta") or y.get("dist_km") is None:
            continue
        b = float(y.get("bostader") or 0)
        y["tathet"] = b / float(y["ha_yta"]) if b else 0.0
        y["bph"] = bilar_per_hushall(y["tathet"], float(y["dist_km"])) if b else None


# ---------- underlaget för förändrad markanvändning (0.45.0) ----------
TACKNING_JA, TACKNING_NEJ = 0.95, 0.05      # andel av ytans area inom kolkartan: Ja minst 95 %, Nej under 5 % (modellval)
OMDOME = ("Ja", "Delvis", "Nej")


def _area_ha(geom: dict | None) -> float:
    """Ytans area i ha i SWEREF 99 TM, hål borträknade."""
    if not geom:
        return 0.0
    polys = ([geom["coordinates"]] if geom.get("type") == "Polygon" else
             geom["coordinates"] if geom.get("type") == "MultiPolygon" else [])

    def ring(r):
        a = np.asarray(r, dtype=float)
        if len(a) < 3:
            return 0.0
        N, E = fram(a[:, 1], a[:, 0])
        return abs(0.5 * float(np.dot(E, np.roll(N, -1)) - np.dot(N, np.roll(E, -1))))
    return max(0.0, sum(ring(p[0]) - sum(ring(h) for h in p[1:]) for p in polys if p)) / 10_000


@lru_cache(maxsize=None)
def utdrag_info(mapp: Path) -> dict:
    """Vad utdraget har: kalibrerad biomassa, takandel, skog enligt NMD och bilar efter läget (bara Malmö)."""
    m = meta(mapp)
    tak = (m.get("summa") or {}).get("tak_ha")
    return {"namn": omrade(mapp), "kalibrerad": bool(m.get("kalibrering")), "takandel": tak is None or tak > 0,
            "skog": any((p / "skog.bin.gz").is_file() for p, _ in plattor(mapp)), "lage": mapp == MAPP}


def tackning(objekt: list[tuple[str, dict | None]]) -> dict[str, dict]:
    """Underlaget för förändrad markanvändning per yta (id, geometri i lon/lat): vilket utdrag av kolkartan ytan ligger i,
    hur stor del av ytans area som ligger inom kolkartan (rutor med mittpunkten i ytan, också vatten), landareal med kol,
    vad utdraget har och ett omdöme Ja, Delvis eller Nej."""
    ut = {i: {"ha_yta": _area_ha(g), "ha_inom": 0.0, "ha_land": 0.0, "utdrag": None} for i, g in objekt}
    per_utdrag: dict = {i: {} for i, _ in objekt}
    omf = {i: _omfang(g) for i, g in objekt if g}
    for mapp in utdrag():
        for pm, ram in plattor(mapp):
            del_ = [(i, g) for i, g in objekt if g and _overlappar(omf.get(i), ram)]
            if not del_:
                continue
            mm = ladda(pm)
            for i, g in del_:
                alla = rutor(g, mm, bara_land=False)
                if not len(alla):
                    continue
                ut[i]["ha_inom"] += len(alla) / 100
                ut[i]["ha_land"] += int(mm["land"].ravel()[alla].sum()) / 100
                per_utdrag[i][mapp] = per_utdrag[i].get(mapp, 0) + len(alla)
    for i, t in ut.items():
        t["andel"] = min(1.0, t["ha_inom"] / t["ha_yta"]) if t["ha_yta"] else (1.0 if t["ha_inom"] else 0.0)
        mapp = max(per_utdrag[i], key=per_utdrag[i].get) if per_utdrag[i] else None
        info = utdrag_info(mapp) if mapp else {"namn": None, "kalibrerad": False, "takandel": False, "skog": False, "lage": False}
        t.update(info, utdrag=info["namn"])
        t["omdome"] = ("Nej" if t["andel"] < TACKNING_NEJ or not t["ha_land"] else
                       "Ja" if t["andel"] >= TACKNING_JA else "Delvis")
        t["anmarkning"] = tackning_text(t)
    return ut


def tackning_text(t: dict) -> str:
    """Vad omdömet betyder och vad som saknas, i klartext."""
    if t["omdome"] == "Nej":
        return ("Ytan ligger utanför kolkartan (Malmö och Gävle kommun) eller har inget land med data där (vatten eller mark "
                "utanför kommunen). Förändrad markanvändning räknas då bara med markövergångar: ange dem under Indata → "
                "Förändrad markanvändning eller i Excel-mallens blad 3 Markanvändning.")
    delar = []
    if t["omdome"] == "Delvis":
        delar.append(f"{round(100 * t['andel'])} % av ytan ligger inom kolkartan; resten får inget kol")
    if not t["kalibrerad"]:
        delar.append("biomassan är okalibrerad")
    if not t["takandel"]:
        delar.append("takandel saknas, så biomassan under tak räknas med")
    if not t["skog"]:
        delar.append("skog enligt NMD saknas, så förlorad skogstillväxt räknas bara när biomassan räknas som utsläpp")
    if not t["lage"]:
        delar.append("bilar efter läget finns bara i Malmö, så kommunens värden används")
    if t["ha_yta"] and t["ha_land"] < 0.5 * t["ha_yta"]:
        delar.append("mer än halva ytan saknar land med data (vatten eller utanför kommunen)")
    return ("Markkol, förna och död ved och biomassa räknas per 10 m-ruta" + (": " + "; ".join(delar) if delar else "")
            + ".")


def tackning_summa(per: dict[str, dict]) -> dict:
    """Ett omdöme för flera ytor tillsammans (till exempel alla planerade objekt i en CRB-fil)."""
    ha_yta = sum(t["ha_yta"] for t in per.values())
    ha_inom = sum(t["ha_inom"] for t in per.values())
    ha_land = sum(t["ha_land"] for t in per.values())
    utdr = [t for t in per.values() if t["utdrag"]]
    s = {"ha_yta": ha_yta, "ha_inom": ha_inom, "ha_land": ha_land,
         "andel": min(1.0, ha_inom / ha_yta) if ha_yta else (1.0 if ha_inom else 0.0),
         "utdrag": ", ".join(sorted({t["utdrag"] for t in utdr})) or None,
         **{f: all(t[f] for t in utdr) if utdr else False for f in ("kalibrerad", "takandel", "skog", "lage")}}
    s["omdome"] = "Nej" if s["andel"] < TACKNING_NEJ or not ha_land else "Ja" if s["andel"] >= TACKNING_JA else "Delvis"
    s["anmarkning"] = tackning_text(s)
    s["antal"] = {o: sum(1 for t in per.values() if t["omdome"] == o) for o in OMDOME}
    return s


def lage_for_yta(y: dict) -> None:
    """Ytans läge i Malmö (täthet, avstånd till Malmö C, bilar per hushåll och körsträcka per bil), som kolkartan räknar ett
    utbyggnadsområde. Lämnas tomt utanför Malmö eller utan kolkartans underlag."""
    if not finns():
        return
    try:
        l_ = lage_yta(y["geometry"], float(y.get("bostader") or 0))
    except Exception:  # noqa: BLE001  ytor utanför Malmöutdraget
        l_ = None
    if l_ and l_.get("hektarrutor") is not None and (l_["hektarrutor"] or l_["ha_yta"]):
        y.update({k_: l_[k_] for k_ in ("ha_yta", "tathet", "dist_km", "km", "bph_deso")})
        if l_.get("bph") is not None:
            y["bph"] = l_["bph"]


def las_ytfil(data: bytes) -> list[dict]:
    """Ytorna att välja bland ur en CRB-fil, med kolet och skogen per 10 m-ruta, läget (Malmö) och underlaget för
    förändrad markanvändning (tackning) per yta. Samma för filrutan under Karta & områden och exemplen."""
    from road2zero import omraden
    ytor_ = omraden.las(data)
    for y in ytor_:
        rad = {"id": y["id"], "klass": "mark"}
        kol = berika([rad], [(y["id"], "mark", y["geometry"])]) if nagot_utdrag() and y.get("geometry") else None
        for f in ("ha", "soc_t", "dom_t", "bio_t"):
            y[f] = float(rad.get(f) or 0)
        if rad.get("skog") is not None:
            y["skog"] = dict(rad["skog"])
        if not kol and y.get("area_m2"):
            y["ha"] = y["area_m2"] / 10_000
        y["kol"] = bool(kol and kol.get("ha"))
        lage_for_yta(y)
    if nagot_utdrag():
        tk = tackning([(y["id"], y.get("geometry")) for y in ytor_])
        for y in ytor_:
            t = tk[y["id"]]
            y["tackning"] = {"omdome": t["omdome"], "utdrag": t["utdrag"], "andel": round(t["andel"], 3),
                             "ha_land": round(t["ha_land"], 2), "anmarkning": t["anmarkning"]}
    return ytor_
