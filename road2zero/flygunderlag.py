"""Flygets värde per invånare: härledning, korskontroller och känslighet ur data/flyg_underlag.csv.

Beräkningen i modellen använder parametrarna flyg.per_inv och flyg.hoghojd_faktor. Den här modulen visar hur de är framtagna,
så att värdet kan räknas om och granskas. Ett test kontrollerar att härledningen ger samma värde som parametern.
"""
from __future__ import annotations

from .factlib import Faktabibliotek, ladda

BASAR, HISTORIK, NIVAAR = 2017, 2025, 2026     # år för utgångsvärdet, senaste passagerarstatistiken och modellens startvärde


def _varden(fb: Faktabibliotek) -> dict[str, float]:
    return {r.id: float(r.varde) for r in fb.flyg_underlag.itertuples()}


def rader(grupp: str, fb: Faktabibliotek | None = None) -> list[dict]:
    """Underlagets rader i en grupp (harledning, kontroll, hoghojd, matt, jamforelse, osakerhet), med värdet som tal."""
    d = (fb or ladda()).flyg_underlag
    return [{**r, "varde": float(r["varde"])} for r in d[d["grupp"] == grupp].to_dict("records")]


def harled(fb: Faktabibliotek | None = None) -> dict[str, float]:
    """Befolkningens flygresor per invånare 2026, i t CO2e och uppdelat på koldioxid och höghöjdseffekt.

    Utsläppen 2017 delas på utrikes och inrikes, räknas om till per invånare och skalas med antalet passagerare per invånare och
    med utsläppen per personkilometer. Höghöjdsfaktorn skiljer mellan utrikes och inrikes.
    """
    v = _varden(fb or ladda())
    folk = v["folk_2026"] / v["folk_2017"]
    effekt = (1 - v["effektivisering"] / 100) ** (NIVAAR - BASAR)
    ut = {"per_inv_2017": v["utslapp_2017"] / v["folk_2017"], "effekt": effekt}
    co2 = co2e = co2_2017 = 0.0
    for slag, andel in (("utr", v["andel_utrikes"]), ("inr", 1 - v["andel_utrikes"])):
        h = v["h_utrikes"] if slag == "utr" else v["h_inrikes"]
        bas = ut["per_inv_2017"] * andel                                        # t CO2e per invånare 2017
        pax = v[f"pax_{slag}_2025"] * (1 + v[f"tillv_{slag}_2026"] / 100)       # miljoner passagerare 2026
        resor = pax / v[f"pax_{slag}_2017"] / folk                              # passagerare per invånare, 2026 mot 2017
        ut[f"bas_{slag}"], ut[f"resor_{slag}"], ut[f"niva_{slag}"] = bas, resor, bas * resor * effekt
        co2e += ut[f"niva_{slag}"]
        co2 += ut[f"niva_{slag}"] / h
        co2_2017 += bas / h
    ut.update(co2e=co2e, co2=co2, hoghojd=co2e - co2, faktor=co2e / co2, co2_2017=co2_2017)
    return ut


def kontroller(fb: Faktabibliotek | None = None) -> list[dict]:
    """Två oberoende uppgifter som ger en nivå för flyget efter pandemin (t CO2e per invånare och år)."""
    fb = fb or ladda()
    v, h = _varden(fb), harled(fb)
    sei = h["per_inv_2017"] * (1 - v["sei_minskning"] / 100)
    bunker = h["bas_utr"] * (1 - v["nv_minskning"] / 100) / (v["folk_2025"] / v["folk_2019"]) + h["niva_inr"]
    return [{"id": "sei", "namn": "Minskat flygresande enligt Konsumtionskompassen", "varde": sei, "kalla": "SEI2026",
             "text": f"2017 års nivå minus {v['sei_minskning']:.0f} %, utan effektivare flyg"},
            {"id": "bunker", "namn": "Minskat bränsle till utrikesflyget", "varde": bunker, "kalla": "NV_UTRIKESFLYG2025",
             "text": f"Utrikesdelen minus {v['nv_minskning']:.0f} % och folkökningen sedan 2019"}]


def faktorintervall(fb: Faktabibliotek | None = None) -> tuple[float, float, float]:
    """Höghöjdsfaktorn (GWP100) med 5–95 %-intervallet för strålningsdrivningen fört över proportionellt (förenkling)."""
    v = _varden(fb or ladda())
    icke = v["co2e_2018"] / v["co2_2018"] - 1
    return tuple(1 + icke * v[k] / v["erf_icke"] for k in ("erf_icke_lag", "erf_icke", "erf_icke_hog"))
