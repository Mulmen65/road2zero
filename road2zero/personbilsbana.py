"""Personbilarnas utsläpp per fordonskm år för år: den gemensamma banan för Road2Zero (Plan, CityScenario, OP) och
Malmö kolkarta.

Strukturen är Road2Zeros livscykelfaktor per drivlina (ICCT 2025, modules/mobilitet.py). Elbilarnas andel av
körsträckan (raden bev i data/utveckling.csv) är kalibrerad så att bränsledelen per fordonskm följer Naturvårdsverkets
scenario med beslutade styrmedel för inrikes transporter (KR2026, tabell 4), räknat om till utsläpp per fordonskm med
Trafikverkets ökning av de lätta fordonens trafikarbete. Laddhybridernas andel (raden phev) är satt för sig.

data/personbil_bana.csv är tabellen som OP och kolkartan läser; den byggs av verktyg/bygg_personbilsbana.py med
modellens standardvärden och elens klimatfaktor enligt Boverket. Två banor: referens och senare (elektrifieringen tar
fem år längre till 2050 års nivå, som Trafikverkets känslighetsfall med senarelagd elektrifiering).
"""
from __future__ import annotations

import copy

import pandas as pd

from .factlib import DATA, Faktabibliotek
from .kontext import Kontext
from .konstanter import DRIVLINOR
from .modules import mobilitet as mob

START, SLUT = 2026, 2100
KOMPONENTER = ("bransle", "el", "fordon", "underhall")


def nv_index(fb: Faktabibliotek) -> dict[int, float]:
    """Naturvårdsverkets bana (KR2026, beslutade styrmedel) som index per fordonskm, 2026 = 1, till 2050.

    Årlig takt per period = (utsläpp i periodens slut / i början)^(1/5) / (1 + trafikökningen) − 1. Perioden 2025–2030
    gäller åren 2027–2030 och 2041–2045 års takt fortsätter 2046–2050 (som Road2Zero-OP)."""
    d = pd.read_csv(DATA / "nv_inrikes_transporter.csv", sep=";").set_index("ar")["mt_co2e"]
    g = fb.param("mob.trafikokning") / 100
    takt = {}
    ar = list(d.index)
    for a, b in zip(ar, ar[1:]):
        takt[(a, b)] = (d[b] / d[a]) ** (1 / (b - a)) / (1 + g)
    perioder = [((2027, 2030), takt[(2025, 2030)]), ((2031, 2035), takt[(2030, 2035)]),
                ((2036, 2040), takt[(2035, 2040)]), ((2041, 2045), takt[(2040, 2045)]), ((2046, 2050), takt[(2040, 2045)])]
    ut, i = {START: 1.0}, 1.0
    for (a, b), r in perioder:
        for y in range(a, b + 1):
            i *= r
            ut[y] = i
    return ut


def nv_takter(fb: Faktabibliotek) -> list[float]:
    """Naturvårdsverkets bana som % per år för perioderna 2027–2030 … 2046–2050 (som UTV.flotta_nv2026 i OP)."""
    i = nv_index(fb)
    return [round(float((i[b] / i[a - 1]) ** (1 / (b - a + 1)) - 1) * 100, 2)
            for a, b in ((2027, 2030), (2031, 2035), (2036, 2040), (2041, 2045), (2046, 2050))]


def _mix(m0: dict, bev: float, phev: float) -> dict:
    """Drivlinemix med givna andelar för elbilar och laddhybrider; övriga minskar i proportion (som mix_for_ar)."""
    ovriga = {d: v for d, v in m0.items() if d not in ("bev", "phev")}
    rest0 = sum(ovriga.values())
    rest = max(0.0, 1.0 - bev - phev)
    out = {d: (v / rest0 * rest if rest0 else 0.0) for d, v in ovriga.items()}
    out["bev"], out["phev"] = bev, phev
    return out


def komponenter(k: Kontext, y: int, mix: dict) -> dict:
    """g CO2e per fordonskm per delpost och kWh el per fordonskm år y för en drivlinemix."""
    f = mob.faktorer(k, y)
    ut = {c: sum(mix[d] * f[d][c] for d in mix) for c in KOMPONENTER}
    el = k.el(y)
    ut["el_kwh"] = ut["el"] / el if el else 0.0
    ut["total"] = sum(ut[c] for c in KOMPONENTER)
    return ut


def bana(fb: Faktabibliotek, scen: dict, variant: str = "referens") -> pd.DataFrame:
    """Andelar och g CO2e per fordonskm år för år, 2026–2100, för scenariots mobilitet och förändringstakter."""
    k = Kontext(fb=fb, scen=scen)
    m0 = dict(scen["mobilitet"]["mix"])
    ref = {y: mob.mix_for_ar(k, y) for y in range(START, SLUT + 1)}
    rader = []
    for y in range(START, SLUT + 1):
        if variant == "senare":
            tau = START + (y - START) * 24 / 29 if y <= 2055 else y - 5
            a = int(tau)
            w = tau - a
            b_ = min(a + 1, SLUT)
            bev = ref[a]["bev"] * (1 - w) + ref[b_]["bev"] * w
            phev = ref[a]["phev"] * (1 - w) + ref[b_]["phev"] * w
            mix = _mix(m0, bev, phev)
        else:
            mix = ref[y]
        c = komponenter(k, y, mix)
        rader.append({"ar": y, "variant": variant, "elbil": mix["bev"], "laddhybrid": mix["phev"],
                      "bransle_g": c["bransle"], "el_kwh": c["el_kwh"], "el_g": c["el"], "fordon_g": c["fordon"],
                      "underhall_g": c["underhall"], "total_g": c["total"]})
    return pd.DataFrame(rader)


def standardscenario(fb: Faktabibliotek) -> dict:
    from .scenario import standard_mobilitet, tomt
    s = tomt(fb)
    s["mobilitet"] = standard_mobilitet(fb, "Annan kommun")
    return copy.deepcopy(s)


def bransle_index(fb: Faktabibliotek, scen: dict) -> dict[int, float]:
    """Modellens bränsledel per fordonskm som index, 2026 = 1."""
    d = bana(fb, scen).set_index("ar")["bransle_g"]
    return {int(y): float(v / d[START]) for y, v in d.items()}


def tabell(fb: Faktabibliotek) -> pd.DataFrame:
    """Tabellen data/personbil_bana.csv: båda banorna med modellens standardvärden."""
    s = standardscenario(fb)
    return pd.concat([bana(fb, s, "referens"), bana(fb, s, "senare")], ignore_index=True)


def las_tabell() -> pd.DataFrame:
    return pd.read_csv(DATA / "personbil_bana.csv", sep=";")


__all__ = ["nv_index", "nv_takter", "bana", "tabell", "bransle_index", "las_tabell", "DRIVLINOR"]
