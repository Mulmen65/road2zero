"""Översätt planobjekt från CRB till redigerbara grupper av BTA och anläggningsyta."""
from collections import Counter
import json
import math

from .konstanter import (ANLAGGNINGSTYPER, ANLAGGNING_FRAN_NAMN, BYGGNADSTYPER,
                         STOMMAR, STOMME_MIGRERING, TYP_FRAN_NAMN)
from .scenario import ny_andel, standard_mobilitet, tomt

BYGGTYP = {**{v.casefold(): k for v, k in TYP_FRAN_NAMN.items()}, **{k: k for k in BYGGNADSTYPER}, "radhus": "småhus"}
YTTYP = {"gårdar och kvartersytor": "bostadsgard", "trädgårdar": "bostadsgard", "park och grönytor": "park",
         "planteringsstråk": "park", "gator och stråk": "lokalgata",
         **{v.casefold(): k for v, k in ANLAGGNING_FRAN_NAMN.items()}, **{k: k for k in ANLAGGNINGSTYPER}}
MATERIAL = {**STOMME_MIGRERING, **{v.casefold(): k for k, v in STOMMAR.items()}, **{k: k for k in STOMMAR}}


def las(data: bytes):
    d = json.loads(data.decode("utf-8-sig"))
    if not isinstance(d, dict) or d.get("format") != "klimatanalys-project":
        raise ValueError("Välj en CRB-export med formatet klimatanalys-project.")
    if str(d.get("format_version", "")).split(".")[0] != "1":
        raise ValueError(f"CRB-formatversion {d.get('format_version')} stöds inte.")
    lager = d.get("data_files")
    if not isinstance(lager, list) or not lager or not isinstance(d.get("project"), dict):
        raise ValueError("Projektuppgifter eller datalager saknas i CRB-filen.")
    if any(not isinstance(x, dict) or not isinstance(x.get("features"), list) for x in lager):
        raise ValueError("Ett lager saknar sin lista över objekt.")
    return d


def _varde(*varden):
    return next((v for v in varden if v is not None and v != ""), None)


def _tal(v):
    try:
        x = float(str(v).replace(",", "."))
    except (ValueError, TypeError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def _ar(v):
    if v is None:
        return None
    x = _tal(v)
    if x is None or not x.is_integer() or not 1990 <= x <= 2150:
        raise ValueError(f"Ogiltigt byggår {v}. Modellen hanterar 1990–2150.")
    return int(x)


def _avrunda(c):
    return [_avrunda(x) for x in c] if isinstance(c, list) and c and isinstance(c[0], list) else [round(float(v), 6) for v in c]


def nyckeltal(d) -> dict[str, dict]:
    """Byggpåverkan (kg CO2e/m² BTA) och köpt fjärrvärme och el (kWh/m² BTA och år vid full drift) per objekt-id.
    Läses ur objektets egenskaper (bygg_kg_co2e_m2, fjv_kwh_m2_bta, el_kwh_m2_bta) eller ur filens sparade beräkning."""
    ut = {}
    for res in d.get("calculation_results") or []:
        for o in (res.get("object_results") or []) if isinstance(res, dict) else []:
            p = o.get("parameters") or {}
            bta = _tal(_varde(o.get("bta_m2"), p.get("bta_m2"), p.get("bta")))
            if not bta or str(o.get("feature_category", "")).casefold() != "byggnad":
                continue
            rader = [r for r in o.get("rows") or [] if r.get("calc_dimension") == "energy"]
            sista = max((r.get("year", 0) for r in rader), default=None)
            kwh = {k: sum(float(r.get("quantity") or 0) for r in rader if r.get("year") == sista
                          and r.get("activity_id") == "energy." + k) / bta for k in ("district_heating", "electricity")}
            n = {"bygg": _tal(p.get("material_factor_kg_co2_per_m2"))}
            if rader:
                n.update(fjv=kwh["district_heating"], el=kwh["electricity"])
            ut[o.get("feature_id")] = {k: v for k, v in n.items() if v is not None}
    for skikt in d["data_files"]:
        for f in skikt["features"]:
            gj = f.get("geojson") or {}
            p = gj.get("properties") or {}
            n = {k: x for k, x in (("bygg", _tal(p.get("bygg_kg_co2e_m2"))), ("fjv", _noll(p.get("fjv_kwh_m2_bta"))),
                                   ("el", _noll(p.get("el_kwh_m2_bta")))) if x is not None}
            if n:
                ut.setdefault(gj.get("id") or p.get("id"), {}).update(n)
    return ut


def _noll(v):
    """Som _tal men 0 är ett giltigt värde (t.ex. ingen fjärrvärme)."""
    try:
        x = float(str(v).replace(",", "."))
    except (ValueError, TypeError):
        return None
    return x if math.isfinite(x) and x >= 0 else None


def grupper(d, lager, start, slut, geometrier: list | None = None):
    """Summerar valda objekt per grupp. Med listan geometrier läggs (radens id, objektklass, GeoJSON-geometri) till för
    varje objekt som räknas, byggnader före anläggningsytor."""
    if not 1990 <= start <= slut <= 2150:
        raise ValueError("Kontrollera byggperiodens första och sista år.")
    rader, bort = {}, Counter()
    nt = nyckeltal(d)
    for i in dict.fromkeys(lager):
        skikt = d["data_files"][i]
        gruppnamn = {g.get("id"): g.get("name") for g in skikt.get("feature_groups", [])}
        for f in skikt["features"]:
            db = f.get("db_fields") or {}
            p = (f.get("geojson") or {}).get("properties") or {}
            status = _varde(db.get("status"), p.get("status"))
            if db.get("scenario_id") or db.get("base_feature_id"):
                bort["Scenarioalternativ i CRB-filen"] += 1
                continue
            if str(status).casefold() not in ("planned", "planerad", "planerat", "nybyggnad"):
                bort["Status " + str(status or "saknas")] += 1
                continue
            klass = str(_varde(db.get("feature_category"), p.get("featureCategory"), p.get("objklass")) or "").casefold()
            if klass not in ("byggnad", "anläggning"):
                bort["Objektklass " + (klass or "saknas")] += 1
                continue
            a = _ar(_varde(db.get("construction_start_year"), p.get("construction_start_year")))
            b = _ar(_varde(db.get("construction_end_year"), p.get("construction_end_year")))
            a, b = a or b or start, b or a or slut
            if b < a:
                raise ValueError(f"Slutår före startår i lager {skikt.get('name', i + 1)}.")
            grupp = _varde(p.get("grupp"), p.get("groupName"), gruppnamn.get(db.get("group_id")))
            material = ""
            if klass == "byggnad":
                namn = str(_varde(db.get("building_type"), p.get("byggnadstyp"), p.get("byggntyp"), grupp) or "Okänd")
                typ = BYGGTYP.get(namn.casefold(), "")
                material = str(_varde(db.get("material_type"), p.get("material_type")) or "")
                stomme = MATERIAL.get(material.casefold(), "generisk")
                matt = _tal(_varde(db.get("bta"), p.get("bta_m2"), p.get("bta")))
            else:
                # En generell typ (t.ex. Övrig anläggning) får inte dölja en känd grupp som Gator och stråk.
                kandidater = [str(v) for v in (db.get("facility_type"), p.get("anlaggningstyp"), p.get("anläggningstyp"),
                                               grupp) if v not in (None, "")]
                namn = next((k for k in kandidater if k.casefold() in YTTYP), kandidater[0] if kandidater else "Okänd")
                typ, stomme = YTTYP.get(namn.casefold(), ""), ""
                matt = _tal(_varde(db.get("area_m2"), p.get("area_m2"), p.get("yta_m2")))
            key = klass, namn, material, a, b
            rad = rader.setdefault(key, dict(id=str(len(rader)), klass=klass, grupp=namn, typ=typ, material=material,
                                              stomme=stomme, start=a, slut=b, antal=0, mangd=0.0, saknas=0, bya_utan_bta=0.0,
                                              _nt={}))
            g = (f.get("geojson") or {}).get("geometry")
            if geometrier is not None and isinstance(g, dict) and g.get("type") in ("Polygon", "MultiPolygon"):
                geometrier.append((rad["id"], klass, {"type": g["type"], "coordinates": _avrunda(g["coordinates"])}))
            rad["antal"] += 1
            if matt is None:
                rad["saknas"] += 1
                if klass == "byggnad":
                    rad["bya_utan_bta"] += _tal(_varde(db.get("bya"), p.get("bya_m2"))) or 0
            else:
                rad["mangd"] += matt
                if klass == "byggnad":
                    n = nt.get((f.get("geojson") or {}).get("id")) or nt.get(p.get("id")) or {}
                    for k_, v in n.items():
                        s_ = rad["_nt"].setdefault(k_, [0.0, 0.0])
                        s_[0] += v * matt
                        s_[1] += matt
    for rad in rader.values():
        # BTA-viktat medel, bara när alla objekt med BTA i gruppen har nyckeltalet
        for k_, (summa, m) in rad.pop("_nt").items():
            if m and abs(m - rad["mangd"]) < 1e-6 * max(1.0, rad["mangd"]):
                rad[{"bygg": "bygg_kg_m2", "fjv": "fjv_kwh_m2", "el": "el_kwh_m2"}[k_]] = round(summa / m, 4)
    if geometrier is not None:
        geometrier.sort(key=lambda x: x[1] != "byggnad")
    return list(rader.values()), dict(bort)


KARTFALT = ("soc_t", "dom_t", "bio_t", "ha")


NYCKELTAL = {"bygg_kg_m2": "manuellt_kg_m2", "fjv_kwh_m2": "egen_fjv_kwh", "el_kwh_m2": "egen_el_kwh"}


def skapa(d, rader, bort, kommun, lager, fb, geometrier: list | None = None, nyckeltal: bool = True):
    """Nytt scenario ur granskade rader. Med nyckeltal=True får byggnaderna filens byggpåverkan och köpta energi per m² BTA
    när filen anger dem; annars modellens schabloner för typ, stomme och energiklass. Rader med kolförråd ur kartan (soc_t, dom_t, bio_t, ha) ger den exploaterade ytans
    markkol; geometrierna sparas för kartan."""
    s = tomt(fb)
    s["projekt"].update(namn=d["project"].get("name") or "CRB-projekt", kommun=kommun)
    s["mobilitet"] = standard_mobilitet(fb, kommun)
    poster = []
    for r in rader:
        tillagg = float(r.get("tillagg", 0) or 0)
        if not math.isfinite(tillagg) or tillagg < 0:
            raise ValueError("Kompletterad area måste vara ett positivt tal eller noll.")
        mangd = r["mangd"] + tillagg
        poster.append(dict(r, tillagg=tillagg))
        if not r["typ"] or not mangd:
            continue
        if r["klass"] == "byggnad":
            b = ny_andel(r["typ"], r["stomme"], mangd, r["start"], sista_ar=r["slut"])
            if nyckeltal:
                b.update({falt: r[k] for k, falt in NYCKELTAL.items() if r.get(k) is not None})
            s["byggnader"].append(b)
        else:
            s["anlaggning"]["ytor"].append(dict(typ=r["typ"], utforande="standard", namn=r["grupp"],
                                                yta_m2=mangd, forsta_ar=r["start"], sista_ar=r["slut"]))
        if r.get("ha"):
            s["mark"]["karta"]["ytor"].append(dict(id=r["id"], grupp=r["grupp"], klass=r["klass"], start=r["start"],
                                                   slut=r["slut"], **{f: float(r[f]) for f in KARTFALT},
                                                   **({"skog": dict(r["skog"])} if r.get("skog") is not None else {})))
    anvanda = s["byggnader"] + s["anlaggning"]["ytor"]
    if not anvanda:
        raise ValueError("Inga klassade ytor med positiv BTA eller anläggningsarea har valts.")
    p = s["projekt"]
    p["startar"] = min(p["startar"], *(r["forsta_ar"] for r in anvanda))
    p["slutar"] = max(p["slutar"], *(r["sista_ar"] for r in anvanda))
    s["crb_import"] = {"appversion": d.get("app_version", ""), "formatversion": d["format_version"],
                       "lager": [d["data_files"][i].get("name") or str(i + 1) for i in lager],
                       "grupper": poster, "undantagna": bort}
    if geometrier:
        valda = {r["id"]: r for r in rader if r["typ"]}
        s["crb_import"]["geojson"] = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": g, "properties": {"id": i, "klass": kl, "grupp": valda[i]["grupp"],
                                                              "typ": valda[i]["typ"]}}
            for i, kl, g in geometrier if i in valda]}
    return s
