"""Ytor att välja per scenario (Karta & områden): planerade markytor ur en CRB-fil, till exempel översiktsplanens
utbyggnadsområden, som scenarierna väljer bland för Förändrad markanvändning.

Ytorna sparas i scenariot under `mark.karta.omraden`: {"fil", "ytor": [{id, namn, area_m2, ha, soc_t, dom_t, bio_t, geometry}],
"valda": [id, ...], "start", "slut"}. Har scenariot valda ytor ersätter de CRB-importens exploaterade yta (`mark.karta.ytor`)
i beräkningen och på kartan; utan valda ytor gäller CRB-importen som förut. Byggnader och övriga indata påverkas inte.
"""
from __future__ import annotations

from . import crb

PLANERAD = ("planned", "planerad", "planerat", "nybyggnad")
KLASS = "mark"


def _namn(p: dict, nr: int) -> str:
    beteckning = p.get("BETECKNING") or p.get("beteckning")
    namn = p.get("BETECKNI_1") or p.get("namn") or p.get("name")
    delar = [str(x) for x in (beteckning, namn) if x not in (None, "")]
    return " ".join(delar) if delar else f"{p.get('groupName') or p.get('grupp') or 'Yta'} {nr}"


def kandidater(d: dict) -> list[dict]:
    """Planerade ytor (polygoner) i alla datalager. Objektklassen Mark används när filen har sådana, annars alla planerade ytor."""
    ut = []
    for skikt in d.get("data_files") or []:
        for f in skikt.get("features") or []:
            db = f.get("db_fields") or {}
            g = f.get("geojson") or {}
            p = g.get("properties") or {}
            geo = g.get("geometry") or {}
            status = str(db.get("status") or p.get("status") or "").casefold()
            if status not in PLANERAD or geo.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            klass = str(db.get("feature_category") or p.get("featureCategory") or p.get("objklass") or "").casefold()
            area = db.get("area_m2") or p.get("area_m2") or p.get("yta_m2")
            ut.append({"id": str(g.get("id") or p.get("id") or len(ut)), "klass": klass,
                       "namn": _namn(p, len(ut) + 1), "area_m2": float(area) if area not in (None, "") else None,
                       "geometry": {"type": geo["type"], "coordinates": crb._avrunda(geo["coordinates"])}})
    mark = [y for y in ut if y["klass"] == KLASS]
    valda = mark or ut
    for y in valda:
        y.pop("klass")
    sedda: dict[str, int] = {}
    for y in valda:                                  # namnen ska gå att skilja åt i tabellen
        sedda[y["namn"]] = sedda.get(y["namn"], 0) + 1
    rakna: dict[str, int] = {}
    for y in valda:
        if sedda[y["namn"]] > 1:
            rakna[y["namn"]] = rakna.get(y["namn"], 0) + 1
            y["namn"] = f"{y['namn']} ({rakna[y['namn']]})"
    return valda


def las(data: bytes) -> list[dict]:
    ytor = kandidater(crb.las(data))
    if not ytor:
        raise ValueError("Filen har inga planerade ytor att välja bland.")
    return ytor


def standard_ar(scen: dict) -> tuple[int, int]:
    """Byggår för de valda ytorna: byggnadernas och anläggningarnas första och sista år, annars projektets."""
    rader = list(scen.get("byggnader") or []) + list((scen.get("anlaggning") or {}).get("ytor") or [])
    a = [int(r["forsta_ar"]) for r in rader if r.get("forsta_ar")]
    b = [int(r["sista_ar"]) for r in rader if r.get("sista_ar")]
    p = scen.get("projekt") or {}
    start = min(a) if a else int(p.get("startar") or 2027)
    return start, max(start, max(b) if b else int(p.get("slutar") or start))


def omr(scen: dict) -> dict:
    return ((scen.get("mark") or {}).get("karta") or {}).get("omraden") or {}


def valda(scen: dict) -> list[dict]:
    o = omr(scen)
    v = set(o.get("valda") or [])
    return [y for y in o.get("ytor") or [] if y["id"] in v]


def kartytor(scen: dict) -> list[dict]:
    """Den exploaterade ytan i beräkningen: valda ytor om scenariot har sådana, annars CRB-importens."""
    v = valda(scen)
    if not v:
        return list(((scen.get("mark") or {}).get("karta") or {}).get("ytor") or [])
    o = omr(scen)
    start, slut = int(o.get("start") or standard_ar(scen)[0]), int(o.get("slut") or standard_ar(scen)[1])
    return [{"id": "omr:" + y["id"], "grupp": y["namn"], "klass": KLASS, "start": start, "slut": max(start, slut),
             **{f: float(y.get(f) or 0) for f in ("soc_t", "dom_t", "bio_t", "ha")}} for y in v]


def geojson(scen: dict) -> dict | None:
    """Kartlagret för de valda ytorna, eller None."""
    v = valda(scen)
    if not v:
        return None
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": y["geometry"], "properties": {"id": y["id"], "klass": KLASS, "grupp": y["namn"]}}
        for y in v]}


def satt_ytor(scen: dict, ytor: list[dict], fil: str = "") -> None:
    """Lägger in ytorna att välja bland; valda ytor som finns kvar behålls."""
    km = scen.setdefault("mark", {}).setdefault("karta", {"ytor": [], "bio": "nej"})
    gammal = km.get("omraden") or {}
    ids = {y["id"] for y in ytor}
    km["omraden"] = {"fil": fil, "ytor": ytor, "valda": [i for i in gammal.get("valda") or [] if i in ids],
                     "start": gammal.get("start"), "slut": gammal.get("slut")}


def valj(scen: dict, ids: list[str], start: int | None = None, slut: int | None = None) -> None:
    """Väljer ytorna med id i ids för scenariot (tom lista = CRB-importens yta gäller igen)."""
    o = scen["mark"]["karta"]["omraden"]
    finns = [y["id"] for y in o.get("ytor") or []]
    o["valda"] = [i for i in finns if i in set(ids)]
    if start is not None:
        o["start"] = int(start)
    if slut is not None:
        o["slut"] = int(slut)
