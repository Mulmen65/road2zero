"""Bygger exemplen i exempel/: en CRB-fil med ytor och en Excel-mall för indata per exempel, och exempel/exempel.json.

    python verktyg/bygg_exempel.py            (Gävle kräver pyshp: pip install pyshp)

Varje CRB-fil har två lager, som ÖP-filen sedan 0.41.0:
  1. Ytor (objektklass Mark, inte förvalt i scenarioimporten): det CityScenario visar i Karta & områden, där varje scenario
     väljer sina ytor. Ytorna har bostäder, arbetsplatser och byggår, så att de kan bygga scenariot.
  2. Bebyggelse (förvalt): byggnaderna om filen läses in i ett scenarios ruta i stället.
Mallen väljer ytor och indata för scenario A, B och C. Skriptet kontrollerar att exemplet läst som i appen (ytorna, sedan
mallen ovanpå, gemensamt/exempel.py) ger samma resultat som scenarierna det byggdes av.

  jagersro       ÖP 2023:s utbyggnadsområde Jägersro (område 28) som yta. A = standardprojektet (Svensk Travsports del),
                 B = Jägersro BaU (alla byggnader Betong BAU, klass C), C = som B men ytan bygger med ÖP:s schablon (3 500
                 bostäder, 1 000 arbetsplatser). I A och B kommer byggnaderna ur mallen och markövergångarna är tomma,
                 eftersom kolkartan ger markkolet för ytan.
  malmo_op2023   ÖP 2023:s 36 utbyggnadsområden (underlag: op/projekt/malmo_op/data/exploatering_op2023.json).
                 A = alla, B = fokus 1, C = fokus 2. Bilinnehavet −1 % per år och 2,11 personer per hushåll (kolkartans standard).
  gavle_bomhus   Bebyggelseytorna i Bomhus ur Översiktsplan Gävle stad 2025 (antagen 2009-04-27), shapefil i
                 underlag/gavle_bomhus_bebyggelseytor.zip (SWEREF 99 16 30). Filen anger inga bostäder: de sätts till
                 TATHET_GAVLE bostäder per ha av ytan (modellval, ändras per yta i mallens blad 3b Ytor). A = alla nio ytor,
                 B = bostadsområdena (B.B), C = de strategiska områdena (B.S). Kommunens bilar och körsträcka.
"""
from __future__ import annotations

import copy
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT))
from pyproj import Geod, Transformer  # noqa: E402

from road2zero import __version__, omraden, omradesbudget  # noqa: E402
from road2zero.engine import berakna  # noqa: E402
from road2zero.excel_mall import till_mall  # noqa: E402
from road2zero.factlib import ladda  # noqa: E402
from road2zero.scenario import fran_json, ny_andel, standard_mobilitet, standardprojekt, till_json, tomt  # noqa: E402
from gemensamt import exempel, kolkarta  # noqa: E402

UT = ROT / "exempel"
BTA_PER_BOSTAD, M2_PER_ARBETSPLATS = 110.0, 20.0        # Road2Zeros allm.bta_per_hushall och jmf.m2_per_arbetsplats
TATHET_GAVLE = 20.0                                      # bostäder per ha av ytan i Bomhus (modellval)
APP = f"Road2Zero {__version__} (verktyg/bygg_exempel.py)"
geod = Geod(ellps="GRS80")


def tal(x: float) -> str:
    """Heltal med mellanslag som tusentalsavgränsare."""
    return f"{round(x):,}".replace(",", " ")
fb = ladda()


def area_m2(g: dict) -> float:
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    tot = 0.0
    for p in polys:
        for i, ring in enumerate(p):
            lon, lat = zip(*ring)
            a = abs(geod.polygon_area_perimeter(lon, lat)[0])
            tot += a if i == 0 else -a
    return round(tot, 1)


def mark(fid: str, g: dict, attr: dict, a: int, b: int) -> dict:
    yta = area_m2(g)
    return {"geojson": {"type": "Feature", "id": fid, "geometry": g,
                        "properties": {**attr, "featureCategory": "Mark", "status": "planned", "area_m2": yta,
                                       "construction_start_year": a, "construction_end_year": b}},
            "db_fields": {"feature_category": "Mark", "status": "planned", "area_m2": yta,
                          "construction_start_year": a, "construction_end_year": b}}


def byggnad(fid: str, g: dict, attr: dict, typ: str, bta: float, a: int, b: int) -> dict:
    yta = area_m2(g)
    return {"geojson": {"type": "Feature", "id": fid, "geometry": g,
                        "properties": {**attr, "featureCategory": "Byggnad", "status": "planned", "byggnadstyp": typ,
                                       "bta_m2": round(bta, 1), "area_m2": yta, "construction_start_year": a,
                                       "construction_end_year": b}},
            "db_fields": {"feature_category": "Byggnad", "status": "planned", "building_type": typ, "bta": round(bta, 1),
                          "area_m2": yta, "construction_start_year": a, "construction_end_year": b}}


def crb(namn: str, beskrivning: str, ytor: list[dict], bebyggelse: list[dict], ytlager: str) -> bytes:
    d = {"format": "klimatanalys-project", "format_version": "1.0.0", "app_version": APP,
         "project": {"name": namn, "description": beskrivning},
         "data_files": [{"name": ytlager, "is_active": False, "features": ytor},
                        {"name": "Bebyggelse", "is_active": True, "features": bebyggelse}]}
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def bas(kommun: str, ytor: list[dict], fil: str, ids: list[str], namn: str, *, bygger: bool = True,
        scen: dict | None = None) -> dict:
    """Ett scenario med ytorna att välja bland och urvalet ids."""
    s = scen or tomt(fb)
    s["projekt"]["namn"] = namn
    s["projekt"]["kommun"] = kommun
    omraden.satt_ytor(s, copy.deepcopy(ytor), fil)
    omraden.valj(s, ids)
    omraden.omr(s)["bygger"] = bygger
    return s


def skriv(eid: str, crb_namn: str, crb_data: bytes, mall_namn: str, scen: dict[str, dict]) -> Path:
    """Skriver CRB-filen och mallen (kontrollen görs när exempel.json finns, se kontrollera)."""
    mapp = UT / eid
    mapp.mkdir(parents=True, exist_ok=True)
    (mapp / crb_namn).write_bytes(crb_data)
    (mapp / mall_namn).write_bytes(till_mall(scen, fb))
    return mapp


def kontrollera(eid: str, scen: dict[str, dict], kommunkod: str) -> None:
    """Exemplet läst som i appen (ytorna, sedan mallen ovanpå) ger samma resultat och urval som scenarierna det byggdes av."""
    lasta, varningar = exempel.scenarier(eid, fb, kommunkod=kommunkod)
    assert not varningar, varningar
    for sid, s in scen.items():
        r0, r1 = berakna(s, fb), berakna(lasta[sid], fb)
        a, b = r0.totalt_per_kategori(), r1.totalt_per_kategori()
        assert all(abs(a[k] - b.get(k, 0)) <= 1e-6 * max(1.0, abs(a[k])) for k in a.index), (eid, sid, a - b)
        assert omraden.omr(lasta[sid])["valda"] == omraden.omr(s)["valda"], (eid, sid)
        print(f"  {sid} {s['projekt']['namn']}: {len(omraden.omr(s)['valda'])} ytor, netto nivå 1/2/3 "
              + " / ".join(f"{r1.netto(L) / 1000:,.1f}".replace(",", " ") for L in (1, 2, 3)) + " kt (2026–2076)")


# ---------------------------------------------------------------- Malmö ÖP 2023
def malmo_op2023() -> dict:
    op = json.loads((ROT / "op/projekt/malmo_op/data/exploatering_op2023.json").read_text(encoding="utf-8"))
    ar = {1: (2027, 2050), 2: (2037, 2050)}
    ytor, bost, verk = [], [], []
    for o in op["omraden"]:
        oid = f"omr{o['id']}"
        a, b = ar[o["fokus"]]
        g = o["geometry"]
        attr = {"namn": o["namn"], "omrade_id": oid, "kategori": o["kategori"], "fokus": o["fokus"],
                "bostader": o["bostader"], "arbetsplatser": o["arbetsplatser"], "forskola": o["forskola"],
                "grundskola": o["grundskola"], "gymnasie": o["gymnasie"], "storstadspaket": o["storstadspaket"] or "",
                "kalla": "Översiktsplan för Malmö 2023, utbyggnadsområden"}
        ytor.append(mark(oid, g, attr, a, b))
        if o["bostader"]:
            bost.append(byggnad(f"{oid}-bostader", g, attr, "Flerbostadshus", o["bostader"] * BTA_PER_BOSTAD, a, b))
        if o["arbetsplatser"]:
            verk.append(byggnad(f"{oid}-verksamheter", g, attr, "Kontor", o["arbetsplatser"] * M2_PER_ARBETSPLATS, a, b))
    nb, na = sum(o["bostader"] for o in op["omraden"]), sum(o["arbetsplatser"] for o in op["omraden"])
    data = crb("Översiktsplan för Malmö 2023 – utbyggnadsområden",
               f"{len(ytor)} utbyggnadsområden, {tal(nb)} bostäder och {tal(na)} arbetsplatser enligt ÖP 2023. "
               "BTA: 110 m² per bostad och 20 m² per arbetsplats. Byggår: fokus 1 2027–2050, fokus 2 2037–2050. Läs in "
               "filen under Karta & områden och välj ytor per scenario; ytorna bygger då scenariot. Excel-mallen "
               "Malmo_OP2023_Road2Zero_indata.xlsx väljer ytorna och kan ändra bostäder och bilar per yta.",
               ytor, bost + verk, "Utbyggnadsområden (mark)")
    lasta = kolkarta.las_ytfil(data)
    namn = {"A": "ÖP 2023: alla 36 utbyggnadsområden", "B": "ÖP 2023: fokus 1 (detaljplanering före 2030)",
            "C": "ÖP 2023: fokus 2 (detaljplanering efter 2030)"}
    urval = {"A": [y["id"] for y in lasta], "B": [y["id"] for y in lasta if int(y.get("fokus") or 1) == 1],
             "C": [y["id"] for y in lasta if int(y.get("fokus") or 1) == 2]}
    scen = {}
    for sid in "ABC":
        s = bas("Malmö", lasta, "Malmo_OP2023_utbyggnadsomraden.crb", urval[sid], namn[sid])
        s["mobilitet"] = standard_mobilitet(fb, "Malmö")
        s["hushall"]["personer_per_hushall"] = 2.11
        s["utveckling"]["takt"]["bilar_hh"] = [-1.0] * 8
        s["budget"]["yta"] = dict(omradesbudget.STANDARD)
        scen[sid] = s
    skriv("malmo_op2023", "Malmo_OP2023_utbyggnadsomraden.crb", data, "Malmo_OP2023_Road2Zero_indata.xlsx", scen)
    return {"id": "malmo_op2023", "namn": "Malmö ÖP 2023: utbyggnadsområden", "kommun": "Malmö", "kommunkod": "1280",
            "crb": "malmo_op2023/Malmo_OP2023_utbyggnadsomraden.crb",
            "excel": "malmo_op2023/Malmo_OP2023_Road2Zero_indata.xlsx",
            "beskrivning": f"Översiktsplan för Malmö 2023: 36 utbyggnadsområden med {tal(nb)} bostäder och {tal(na)} "
                           "arbetsplatser. Ytorna bygger scenarierna: byggnader, hushåll, bilar efter läget, markkol "
                           "och skog per yta.",
            "scenarier": namn, "_scen": scen}


# ---------------------------------------------------------------- Jägersro
def jagersro() -> dict:
    op = json.loads((ROT / "op/projekt/malmo_op/data/exploatering_op2023.json").read_text(encoding="utf-8"))
    o = next(x for x in op["omraden"] if x["namn"] == "Jägersro")
    std = standardprojekt(fb)
    a, b = 2030, 2045                        # standardprojektets utbyggnad
    g = o["geometry"]
    attr = {"namn": "Jägersro", "omrade_id": "jagersro", "kategori": o["kategori"], "fokus": o["fokus"],
            "bostader": o["bostader"], "arbetsplatser": o["arbetsplatser"],
            "kalla": "Översiktsplan för Malmö 2023, utbyggnadsområde 28 (gräns, bostäder och arbetsplatser); byggår och "
                     "byggnader som standardprojektet"}
    ytor = [mark("jagersro", g, attr, a, b)]
    bta = defaultdict(float)
    for x in std["byggnader"]:
        bta[x["typ"]] += float(x["bta"])
    bebyggelse = [byggnad(f"jagersro-{t}", g, attr, t, v, a, b) for t, v in bta.items()]
    data = crb("Jägersro (Malmö)",
               f"Utbyggnadsområdet Jägersro i ÖP 2023 ({tal(o['bostader'])} bostäder, {tal(o['arbetsplatser'])} arbetsplatser) "
               f"som yta, med standardprojektets byggnader (Svensk Travsports del, {tal(sum(bta.values()))} m² BTA, {a}–{b}). "
               "Läs in filen under Karta & områden; Excel-mallen Jagersro_Road2Zero_indata.xlsx väljer ytan och indata för A–C.",
               ytor, bebyggelse, "Utbyggnadsområde (mark)")
    lasta = kolkarta.las_ytfil(data)
    fil = "Jagersro.crb"
    # A: standardprojektet; B: BaU; C: BaU där ytan bygger med ÖP:s schablon. Kartan ger markkolet: inga markövergångar.
    sa = copy.deepcopy(std)
    sa["mark"]["overgangar"] = []
    sa = bas("Malmö", lasta, fil, ["jagersro"], "Jägersro: standardprojektet (Svensk Travsports del)", bygger=False, scen=sa)
    sb = copy.deepcopy(std)
    sb["byggnader"] = [ny_andel(t, "betong_bau", round(v), a, sista_ar=b,
                                energiklass="Ouppvärmt" if t == "mobilitetshus" else "C", palning=t == "flerbostadshus")
                       for t, v in bta.items()]
    sb["mark"]["overgangar"] = []
    sb = fran_json(till_json(sb), fb)
    sb = bas("Malmö", lasta, fil, ["jagersro"], "Jägersro BaU (Betong BAU, klass C)", bygger=False, scen=sb)
    sc = copy.deepcopy(sb)
    sc["byggnader"] = []
    sc = bas("Malmö", lasta, fil, ["jagersro"], "Jägersro: ÖP 2023:s schablon (ytan bygger)", bygger=True, scen=sc)
    scen = {"A": sa, "B": sb, "C": sc}
    for s in scen.values():
        s["budget"]["yta"] = dict(omradesbudget.STANDARD)
    skriv("jagersro", fil, data, "Jagersro_Road2Zero_indata.xlsx", scen)
    return {"id": "jagersro", "namn": "Jägersro (Malmö)", "kommun": "Malmö", "kommunkod": "1280",
            "crb": f"jagersro/{fil}", "excel": "jagersro/Jagersro_Road2Zero_indata.xlsx",
            "beskrivning": "Utbyggnadsområdet Jägersro i ÖP 2023 (92,7 ha) med tre sätt att bygga det: standardprojektet, "
                           "BaU med betongstomme och klass C, och ÖP:s schablon där ytan bygger 3 500 bostäder. Markkolet och "
                           "skogen kommer ur kolkartan.",
            "scenarier": {sid: s["projekt"]["namn"] for sid, s in scen.items()}, "_scen": scen}


# ---------------------------------------------------------------- Gävle, Bomhus
def gavle_bomhus() -> dict:
    import shapefile  # pyshp
    zf = zipfile.ZipFile(ROT / "underlag" / "gavle_bomhus_bebyggelseytor.zip")
    las = {n.rsplit(".", 1)[-1]: io.BytesIO(zf.read(n)) for n in zf.namelist() if n.rsplit(".", 1)[-1] in ("shp", "shx", "dbf")}
    r = shapefile.Reader(shp=las["shp"], shx=las["shx"], dbf=las["dbf"], encoding="utf-8")
    till = Transformer.from_crs("EPSG:3010", "EPSG:4326", always_xy=True)       # SWEREF 99 16 30 → WGS 84
    falt = [f[0] for f in r.fields[1:]]
    poster = []
    for sh, rec in zip(r.shapes(), r.records()):
        d = dict(zip(falt, rec))
        delar = list(sh.parts) + [len(sh.points)]
        ringar = [[list(till.transform(x, y)) for x, y in sh.points[delar[i]:delar[i + 1]]] for i in range(len(delar) - 1)]
        for rg in ringar:
            rg[:] = [[round(x, 7), round(y, 7)] for x, y in rg]
        g = {"type": "Polygon", "coordinates": ringar} if len(ringar) == 1 else \
            {"type": "MultiPolygon", "coordinates": [[rg] for rg in ringar]}      # shapefilens delar är separata ytor
        poster.append((d, g))
    antal = defaultdict(int)
    for d, _ in poster:
        antal[d["BETECKNING"]] += 1
    nr = defaultdict(int)
    ytor, bebyggelse, kat = [], [], {}
    for i, (d, g) in enumerate(sorted(poster, key=lambda p: (p[0]["BETECKNING"].split(".")[1], p[0]["BETECKNING"]))):
        bet = d["BETECKNING"]
        nr[bet] += 1
        strategisk = d["URSPRUNG"] == "Strategiskt område"
        fokus = 2 if strategisk else 1
        a, b = (2037, 2050) if strategisk else (2027, 2050)
        namn = d["BETECKNI_1"] or "Strategiskt område"
        namn += f" (del {nr[bet]})" if antal[bet] > 1 else ""     # Road2Zero sätter beteckningen först (B.B.5 …)
        fid = "bomhus_" + bet.replace(".", "").lower() + (f"_{nr[bet]}" if antal[bet] > 1 else "")
        ha = area_m2(g) / 10_000
        bostader = int(round(ha * TATHET_GAVLE / 10) * 10)
        attr = {"namn": namn, "omrade_id": fid, "kategori": d["URSPRUNG"], "fokus": fokus, "bostader": bostader,
                "arbetsplatser": 0, "beteckning": bet,
                "kalla": f"Översiktsplan Gävle stad 2025 (antagen {d['ANTAGANDED'] or '2009-04-27'}), bebyggelseytor i Bomhus; "
                         f"bostäder = {TATHET_GAVLE:.0f} per ha av ytan (modellval)"}
        ytor.append(mark(fid, g, attr, a, b))
        bebyggelse.append(byggnad(f"{fid}-bostader", g, attr, "Flerbostadshus", bostader * BTA_PER_BOSTAD, a, b))
        kat[fid] = strategisk
    nb = sum(f["geojson"]["properties"]["bostader"] for f in ytor)
    data = crb("Gävle: Bomhus, bebyggelseytor i ÖP Gävle stad 2025",
               f"{len(ytor)} bebyggelseytor i Bomhus ur Översiktsplan Gävle stad 2025 (antagen 2009-04-27): bostadsområden "
               f"(B.B) och strategiska områden (B.S). Planen anger inga bostäder; här {TATHET_GAVLE:.0f} bostäder per ha av "
               f"ytan, {tal(nb)} bostäder (modellval, ändra per yta i Excel-mallens blad 3b Ytor). "
               "Byggår: bostadsområden 2027–2050, strategiska områden 2037–2050.", ytor, bebyggelse, "Bebyggelseytor (mark)")
    lasta = kolkarta.las_ytfil(data)
    namn = {"A": "Bomhus: alla nio ytor", "B": "Bomhus: bostadsområdena (B.B)", "C": "Bomhus: strategiska områdena (B.S)"}
    urval = {"A": [y["id"] for y in lasta], "B": [y["id"] for y in lasta if not kat[y["id"]]],
             "C": [y["id"] for y in lasta if kat[y["id"]]]}
    scen = {}
    for sid in "ABC":
        s = bas("Gävle", lasta, "Gavle_Bomhus.crb", urval[sid], namn[sid])
        s["mobilitet"] = standard_mobilitet(fb, "Gävle")
        s["budget"]["yta"] = {**omradesbudget.STANDARD, "omrade": "Sverige"}
        scen[sid] = s
    skriv("gavle_bomhus", "Gavle_Bomhus.crb", data, "Gavle_Bomhus_Road2Zero_indata.xlsx", scen)
    return {"id": "gavle_bomhus", "namn": "Gävle: Bomhus", "kommun": "Gävle", "kommunkod": "2180",
            "crb": "gavle_bomhus/Gavle_Bomhus.crb", "excel": "gavle_bomhus/Gavle_Bomhus_Road2Zero_indata.xlsx",
            "beskrivning": f"Nio bebyggelseytor i Bomhus ur Översiktsplan Gävle stad 2025. Bostäderna är ett antagande: "
                           f"{TATHET_GAVLE:.0f} per ha, {tal(nb)} totalt; ändra dem i mallens blad 3b Ytor. Kolkartan för Gävle "
                           "är okalibrerad och saknar takandel och skog enligt NMD.",
            "scenarier": namn, "_scen": scen}


if __name__ == "__main__":
    ex = [bygg() for bygg in (jagersro, malmo_op2023, gavle_bomhus)]
    for e in ex:                                      # en kort text per exempel: innehåll, scenarier och hur det läses in
        crb_n, xl_n = e["crb"].split("/")[1], e["excel"].split("/")[1]
        (UT / e["id"] / "README.md").write_text(
            f"# {e['namn']}\n\n{e['beskrivning']}\n\n"
            + "\n".join(f"- Scenario {sid}: {t}" for sid, t in e["scenarier"].items())
            + f"\n\n**Filer:** `{crb_n}` (ytor och bebyggelse) och `{xl_n}` (Excel-mallen för indata, scenario A–C).\n\n"
            "**Läs in i Road2Zero-CityScenario:** välj exemplet under Exempel i sidopanelen och tryck Läs in exemplet. "
            f"Eller för hand: lägg `{crb_n}` i rutan Ytor att välja bland under Karta & områden och sedan `{xl_n}` i rutan "
            "för hela projektet i sidopanelen.\n\nByggt av `verktyg/bygg_exempel.py`; ändra skriptet, inte filerna.\n",
            encoding="utf-8")
    (UT / "exempel.json").write_text(json.dumps({"modellversion": __version__, "exempel": [
        {k: v for k, v in e.items() if k != "_scen"} for e in ex]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for e in ex:
        print(e["namn"])
        kontrollera(e["id"], e.pop("_scen"), e["kommunkod"])
