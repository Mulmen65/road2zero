"""Modul 4 Mobilitet och transport: de boendes bilar (hushållsmodell) med livscykelfaktor per drivlina.

Livscykelfaktorn per drivlina (g CO2e per fordonskm) består av förbränning, bränslets tidigare led,
el till laddning, fordons- och batteritillverkning fördelad på livslängden samt underhåll (ICCT 2025,
direktiv 2015/652). Biogen CO2 och möjlig återvinningskredit ingår inte i totalen. Elens klimatfaktor
är modellens gemensamma kurva.
"""
from __future__ import annotations

from ..kontext import Kontext
from ..konstanter import DRIVLINOR
from ..omraden import mobilitet_per_yta

MODUL = "4 Mobilitet och transport"
BASAR = 2025  # år för drivlinemix och körsträcka (Trafikanalys); används som utgångsläge 2026


def mix_for_ar(k: Kontext, y: int) -> dict:
    """Drivlinemix (andel av körsträckan) år y. Elbilar och laddhybrider ökar med procentenheter per år enligt
    fliken Emissionsfaktorer över tid, tillsammans högst 100 %; övriga drivlinor minskar i proportion."""
    m = dict(k.scen["mobilitet"]["mix"])
    k.tabell("utveckling")
    bev0, phev0 = m.get("bev", 0.0), m.get("phev", 0.0)
    bev = min(1.0, max(0.0, bev0 + k.utv.tillskott("bev", y)))
    phev = min(1.0 - bev, max(0.0, phev0 + k.utv.tillskott("phev", y)))
    ovriga = {d: v for d, v in m.items() if d not in ("bev", "phev")}
    rest0 = sum(ovriga.values())
    rest = max(0.0, 1.0 - bev - phev)
    out = {d: (v / rest0 * rest if rest0 else 0.0) for d, v in ovriga.items()}
    out["bev"] = bev
    out["phev"] = phev
    return out


def faktorer(k: Kontext, y: int) -> dict[str, dict[str, float]]:
    """Livscykelfaktor per drivlina, g CO2e per fordonskm, år y."""
    vv = k.fb.personbil
    r = vv["profil"]["rules"]
    mob = k.scen["mobilitet"]
    bransle = {
        "petrol": {"fossil": float(mob["bensin_fossil"]), "ttw": k.p("mob.bensin.ttw"), "wtt": k.p("mob.bensin.wtt"), "bio": k.p("mob.bensin.bio")},
        "diesel": {"fossil": float(mob["diesel_fossil"]), "ttw": k.p("mob.diesel.ttw"), "wtt": k.p("mob.diesel.wtt"), "bio": k.p("mob.diesel.bio")},
        "biogas": {"fossil": 0.0, "ttw": k.p("mob.biogas.ttw"), "wtt": 0.0, "bio": k.p("mob.biogas.bio")},
    }
    k.anvanda.update({"mob.bensin.fossil", "mob.diesel.fossil", "mob.phev_eldrift"})
    mj0, kwh0 = k.p("mob.mj_per_km"), k.p("mob.kwh_per_km")
    eta, ovr = k.p("mob.laddverkningsgrad"), k.p("mob.ovrigt")
    liv, kaross = k.p("mob.livslangd"), k.p("mob.kaross")
    bat_kwh, bat_ef, underhall = k.p("mob.batteri_kwh"), k.p("mob.batteri_ef"), k.p("mob.underhall")
    eff_f = k.index("forbranning", y)       # förbränningsbilarnas utsläpp per km
    prod_f = k.index("bilprod", y)          # bilproduktion: globalt elsnitt
    phev_el = float(mob["phev_eldrift"])
    ut = {}
    for d in DRIVLINOR:
        el_andel = 1.0 if d == "bev" else phev_el if d == "phev" else 0.0
        termisk = 1 - el_andel
        mj = mj0 * r["energy"].get(d, 1.0) * termisk
        ttw = up = 0.0
        if termisk:
            f = bransle["petrol" if d in ("phev", "hev") else d]
            ttw = (mj * f["fossil"] * f["ttw"] + ovr * termisk) * eff_f
            up = mj * (f["fossil"] * f["wtt"] + (1 - f["fossil"]) * f["bio"]) * eff_f
        el = el_andel * kwh0 * r["kwh"].get(d, 1.0) / eta * k.el(y)
        kropp = kaross * r["body"].get(d, 1.0)
        fordon = kropp * 1000 / liv * prod_f
        kap = r["battery"].get(d, bat_kwh if d == "bev" else 0.0)
        batteri = kap * bat_ef * 1000 / liv * prod_f
        uh = underhall * r["maint"].get(d, 1.0)
        ut[d] = {"bransle": ttw + up, "el": el, "fordon": fordon + batteri, "underhall": uh}
        ut[d]["total"] = sum(ut[d].values())
    return ut


def berakna(k: Kontext, invanare: dict[int, float]):
    """De boendes bilar år för år. När valda ytor bygger scenariot räknas varje ytas hushåll med ytans bilar per hushåll
    och körsträcka (läget, som i Malmö kolkarta); övriga invånare med scenariots värden."""
    mob = k.scen["mobilitet"]
    pph = float(k.scen["hushall"]["personer_per_hushall"])
    bph = float(mob["bilar_per_hushall"]); km = float(mob["km_per_bil"])
    k.tabell("kommuner")
    per_yta = mobilitet_per_yta(k.scen)
    tot = 0.0
    for y in k.ar:
        n = invanare.get(y, 0.0)
        if n <= 0:
            continue
        idx = k.index("bilar_hh", y) * k.index("km_bil", y)
        grupper = []
        rest = n
        for yid, (b_, km_) in per_yta.items():
            ny = k.inv_yta.get(yid, {}).get(y, 0.0)
            if ny > 0:
                grupper.append((yid, ny / pph * b_ * km_ * idx))
                rest -= ny
        if rest > 1e-9:
            grupper.append((None, rest / pph * bph * km * idx))
        mix = mix_for_ar(k, y)
        f = faktorer(k, y)
        for delpost, nyckel in (("Bränsle och avgaser", "bransle"), ("El till laddning", "el"),
                                ("Fordon och batteri", "fordon"), ("Underhåll", "underhall")):
            g = sum(mix[d] * f[d][nyckel] for d in mix) / 1e6
            for yid, fkm in grupper:
                v = fkm * g
                k.add("Mobilitet och transport", delpost, MODUL, y, v, yta=yid)
                tot += v
    f0 = faktorer(k, k.ar[0])
    for d, namn in DRIVLINOR.items():
        k.steg(MODUL, f"Livscykelfaktor {namn} {k.ar[0]}", round(f0[d]["total"], 1), "g CO2e/fkm",
               f"bränsle {f0[d]['bransle']:.1f}, el {f0[d]['el']:.1f}, fordon {f0[d]['fordon']:.1f}, underhåll {f0[d]['underhall']:.1f}")
    if per_yta:
        k.steg(MODUL, "Bilar per hushåll och körsträcka per yta", f"{len(per_yta)} ytor", "",
               "; ".join(f"{yid}: {b_:.3f} · {km_:,.0f}".replace(",", " ") for yid, (b_, km_) in per_yta.items()))
    else:
        k.steg(MODUL, "Bilar per hushåll och körsträcka", f"{bph:.3f} · {km:,.0f}".replace(",", " "), "bilar · km/år")
    m30, m50 = mix_for_ar(k, 2030), mix_for_ar(k, 2050)
    k.steg(MODUL, "Elbilar och laddhybrider 2030 / 2050", f"{m30['bev']:.0%} + {m30['phev']:.0%} / {m50['bev']:.0%} + {m50['phev']:.0%}", "av körsträckan")
    k.steg(MODUL, "Mobilitet och transport totalt", round(tot, 1), "t CO2e")
