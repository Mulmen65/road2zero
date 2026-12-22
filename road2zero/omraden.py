"""Ytor att välja per scenario (Karta & områden): planerade markytor ur en CRB-fil, till exempel översiktsplanens
utbyggnadsområden, som scenarierna väljer bland för Förändrad markanvändning.

Ytorna sparas i scenariot under `mark.karta.omraden`: {"fil", "ytor": [{id, namn, area_m2, ha, soc_t, dom_t, bio_t, skog,
geometry, bostader, arbetsplatser, start, slut, kategori, fokus, ha_yta, tathet, dist_km, bph, km, egen_bph, egen_km,
skog_bort}],
"valda": [id, ...], "start", "slut", "bygger"}. Har scenariot valda ytor ersätter de CRB-importens exploaterade yta
(`mark.karta.ytor`) i beräkningen och på kartan; utan valda ytor gäller CRB-importen som förut.

Ytor med bostäder eller arbetsplatser bygger hela scenariot (0.41.0, användarens val; `bygger` = False stänger av): varje
vald yta ger ett flerbostadshus (bostäder × BTA per hushåll) och ett kontor (arbetsplatser × BTA per arbetsplats) med
ytans egna byggår, och de nya hushållens bilar räknas per yta med ytans bilar per hushåll och körsträcka (läget, som i
Malmö kolkarta). Scenariots egna byggnader används då inte.

Skog som tas bort per yta (0.42.0, användarens val): `skog_bort` i procent ersätter scenariots andel av träden som tas bort
(`mark.karta_forlust_bio`) för ytans förlorade skogstillväxt, så att en yta kan spara en park utan att andra ytor påverkas.
Tomt = scenariots andel. Biomassan och markkolet följer scenariots andelar.
"""
from __future__ import annotations

from . import crb
from .scenario import ny_andel

PLANERAD = ("planned", "planerad", "planerat", "nybyggnad")
KLASS = "mark"
# Uppgifter om ytan som CRB-filen kan ha (egenskaper eller db_fields), namn i ytan ← namn i filen
YTFALT = {"bostader": ("bostader", "dwellings"), "arbetsplatser": ("arbetsplatser", "workplaces"),
          "start": ("construction_start_year",), "slut": ("construction_end_year",), "kategori": ("kategori",), "fokus": ("fokus",),
          "skog_bort": ("skog_bort", "forest_removed_pct")}


def _ytfalt(db: dict, p: dict) -> dict:
    ut = {}
    for falt, namn in YTFALT.items():
        for n in namn:
            v = db.get(n) if db.get(n) not in (None, "") else p.get(n)
            if v not in (None, ""):
                ut[falt] = v if falt == "kategori" else float(v) if falt == "skog_bort" else int(float(v))
                break
    return ut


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
                       "geometry": {"type": geo["type"], "coordinates": crb._avrunda(geo["coordinates"])}, **_ytfalt(db, p)})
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


def bygger(scen: dict) -> bool:
    """Bygger de valda ytorna scenariot (bostäder, verksamheter och bilar per yta)?"""
    o = omr(scen)
    return o.get("bygger", True) is not False and any(
        (y.get("bostader") or y.get("arbetsplatser")) for y in valda(scen))


def byggbestand(scen: dict, fb) -> list[dict]:
    """Byggnaderna som räknas: per vald yta ett flerbostadshus och ett kontor när ytorna bygger scenariot, annars
    scenariots egna. Varje andel ur en yta har nyckeln yta."""
    if not bygger(scen):
        return list(scen.get("byggnader") or [])
    bta_hh = float((scen.get("hushall") or {}).get("bta_per_hushall") or fb.param("allm.bta_per_hushall"))
    egna = scen.get("parametrar") or {}
    m2_arb = float(egna.get("jmf.m2_per_arbetsplats") or fb.param("jmf.m2_per_arbetsplats"))
    o = omr(scen)
    s0, s1 = standard_ar(scen)
    ut = []
    for y in valda(scen):
        a = int(y.get("start") or o.get("start") or s0)
        b = max(a, int(y.get("slut") or o.get("slut") or s1))
        for typ, mangd in (("flerbostadshus", float(y.get("bostader") or 0) * bta_hh),
                           ("kontor", float(y.get("arbetsplatser") or 0) * m2_arb)):
            if mangd > 0:
                andel = ny_andel(typ, "generisk", mangd, a, sista_ar=b, namn=f"{y['namn']}: {typ}")
                andel["yta"] = y["id"]
                ut.append(andel)
    return ut


def materialisera(scen: dict, fb) -> dict:
    """En kopia där ytornas byggnader står i scenariots byggbestånd (med nyckeln yta) och ytorna inte längre bygger det;
    för beräkningar som ändrar byggbeståndet (Rättvis jämförelse). Ytornas egna byggår gäller fortfarande."""
    import copy
    d = copy.deepcopy(scen)
    if bygger(scen):
        d["byggnader"] = byggbestand(scen, fb)
        o = omr(d)
        o["bygger"] = False
        o["egna_ar"] = True
    return d


def mobilitet_per_yta(scen: dict) -> dict[str, tuple[float, float]]:
    """Bilar per hushåll (startvärde 2026) och körsträcka per bil per vald yta: egna värden före ytans läge (som Malmö
    kolkarta). Används för byggnader med nyckeln yta; ytor utan värden räknas med scenariots mobilitet."""
    ut = {}
    for y in valda(scen):
        bph = y.get("egen_bph") if y.get("egen_bph") not in (None, "") else y.get("bph")
        km = y.get("egen_km") if y.get("egen_km") not in (None, "") else y.get("km")
        if bph not in (None, "") and km not in (None, ""):
            ut[y["id"]] = (float(bph), float(km))
    return ut


REDIGERBARA = ("namn", "bostader", "arbetsplatser", "start", "slut", "egen_bph", "egen_km", "skog_bort")
EGNA = ("egen_bph", "egen_km", "skog_bort")                 # tomt = beräknat värde eller scenariots andel


def uppdatera_ytor(scen: dict, rader: list[dict], valda_ids: list[str]) -> None:
    """Ytorna ur Excelmallens blad Ytor: befintliga ytor (samma id) får radens värden, nya ytor läggs till utan geometri,
    och scenariots urval blir valda_ids. Beräknade värden (läget, kolet) behålls."""
    km = scen.setdefault("mark", {}).setdefault("karta", {"ytor": [], "bio": "nej"})
    o = km.setdefault("omraden", {"fil": "Excel-mallen", "ytor": [], "valda": [], "start": None, "slut": None, "bygger": True})
    per = {y["id"]: y for y in o.setdefault("ytor", [])}
    for r in rader:
        y = per.get(r["id"])
        if y is None:
            y = {"id": r["id"], "namn": r.get("namn") or r["id"], "area_m2": None, "ha": 0.0, "soc_t": 0.0, "dom_t": 0.0,
                 "bio_t": 0.0, "geometry": None}
            o["ytor"].append(y)
            per[r["id"]] = y
        for f in REDIGERBARA:
            if f in r:
                y[f] = r[f]
            elif f in EGNA:
                y.pop(f, None)                       # tom cell: läget eller scenariots andel gäller
    o["valda"] = [y["id"] for y in o["ytor"] if y["id"] in set(valda_ids)]


def satt_skog_bort(scenarier: dict, yta_id: str, andel: float | None) -> None:
    """Egen andel skog som tas bort (procent) för ytan i alla scenarier som har den; None = scenariots andel."""
    for s in scenarier.values():
        for y in omr(s).get("ytor") or []:
            if y["id"] == yta_id:
                if andel is None:
                    y.pop("skog_bort", None)
                else:
                    y["skog_bort"] = float(andel)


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
    ut = []
    for y in v:
        egna = bygger(scen) or omr(scen).get("egna_ar")
        a, b = (int(y["start"]), int(y["slut"])) if y.get("start") and y.get("slut") and egna else (start, slut)
        r = {"id": "omr:" + y["id"], "yta": y["id"], "grupp": y["namn"], "klass": KLASS, "start": a, "slut": max(a, b),
             **{f: float(y.get(f) or 0) for f in ("soc_t", "dom_t", "bio_t", "ha")}}
        if y.get("skog") is not None:
            r["skog"] = {str(kk): float(x) for kk, x in y["skog"].items()}
        if y.get("skog_bort") not in (None, ""):
            r["skog_bort"] = max(0.0, min(100.0, float(y["skog_bort"])))
        ut.append(r)
    return ut


def geojson(scen: dict) -> dict | None:
    """Kartlagret för de valda ytorna, eller None."""
    v = [y for y in valda(scen) if y.get("geometry")]
    if not v:
        return None
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": y["geometry"], "properties": {"id": y["id"], "klass": KLASS, "grupp": y["namn"]}}
        for y in v]}


def satt_ytor(scen: dict, ytor: list[dict], fil: str = "") -> None:
    """Lägger in ytorna att välja bland; valda ytor som finns kvar behålls. Kom de tidigare ytorna ur Excel-mallen (utan
    geometri) behåller ytorna med samma id mallens värden för bostäder, arbetsplatser, byggår och egna bilar."""
    km = scen.setdefault("mark", {}).setdefault("karta", {"ytor": [], "bio": "nej"})
    gammal = km.get("omraden") or {}
    if gammal.get("fil") == "Excel-mallen":
        fore = {y["id"]: y for y in gammal.get("ytor") or []}
        for y in ytor:
            for f in REDIGERBARA:
                if f != "namn" and f in fore.get(y["id"], {}):
                    y[f] = fore[y["id"]][f]
    ids = {y["id"] for y in ytor}
    km["omraden"] = {"fil": fil, "ytor": ytor, "valda": [i for i in gammal.get("valda") or [] if i in ids],
                     "start": gammal.get("start"), "slut": gammal.get("slut"), "bygger": gammal.get("bygger", True)}


def valj(scen: dict, ids: list[str], start: int | None = None, slut: int | None = None) -> None:
    """Väljer ytorna med id i ids för scenariot (tom lista = CRB-importens yta gäller igen)."""
    o = scen["mark"]["karta"]["omraden"]
    finns = [y["id"] for y in o.get("ytor") or []]
    o["valda"] = [i for i in finns if i in set(ids)]
    if start is not None:
        o["start"] = int(start)
    if slut is not None:
        o["slut"] = int(slut)
