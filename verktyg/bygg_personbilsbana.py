"""Kalibrerar elbilarnas takt mot Naturvårdsverkets bana och bygger data/personbil_bana.csv.

Elbilarnas ökning i procentenheter av körsträckan per period (raden bev i data/utveckling.csv) väljs så att modellens
bränsledel per fordonskm (livscykelfaktor per drivlina, ICCT 2025) har samma index som Naturvårdsverkets scenario med
beslutade styrmedel i slutet av varje period 2030, 2035, 2040, 2045 och 2050. Laddhybridernas takt (raden phev) är
indata. Efter 2050 når elbilarna 100 % av körsträckan 2060 (förbränningsbilarna har då skrotats, cirka 25 år efter
försäljningsstoppet 2035).

Skriptet skriver också banan som index till Road2Zero-OP (blocket PERSONBIL i op/app/model.js). Malmö kolkarta läser
data/personbil_bana.csv med sitt eget verktyg (verktyg/personbilsbana.py i Malmo_kolkarta).

Kör: python verktyg/bygg_personbilsbana.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT))

from road2zero import personbilsbana as pb  # noqa: E402
from road2zero.factlib import DATA, ladda  # noqa: E402
from road2zero.utveckling import PERIODER  # noqa: E402

SLUT_PERIODER = [b for _, b in PERIODER[:5]]


def kalibrera(fb):
    s = pb.standardscenario(fb)
    mal = pb.nv_index(fb)
    takt = list(s["utveckling"]["takt"]["bev"])
    for p, slut in enumerate(SLUT_PERIODER):
        lo, hi = -5.0, 15.0
        for _ in range(60):
            mid = (lo + hi) / 2
            takt[p] = mid
            s["utveckling"]["takt"]["bev"] = list(takt)
            v = pb.bransle_index(fb, s)[slut]
            if v > mal[slut]:
                lo = mid
            else:
                hi = mid
        takt[p] = round((lo + hi) / 2, 3)
        s["utveckling"]["takt"]["bev"] = list(takt)
    d = pb.bana(fb, s).set_index("ar")
    takt = [float(x) for x in takt]
    takt[5] = round(float(max(0.0, (1 - d.loc[2050, "elbil"] - d.loc[2060, "laddhybrid"]) * 100 / 10)), 3)
    takt[6] = takt[7] = 0.0
    s["utveckling"]["takt"]["bev"] = list(takt)
    return s, takt


def skriv_utveckling(takt):
    p = DATA / "utveckling.csv"
    rader = p.read_text(encoding="utf-8").splitlines()
    for i, r in enumerate(rader):
        if r.startswith("bev;"):
            rader[i] = ("bev;Mobilitet;Elbilar, andel av körsträckan;procentenheter per år;" + ";".join(f"{x:g}" for x in takt)
                        + ";NV_KR2026_T4,TV_UTSLAPP_2025,TRAFA_KM_2025;Härlett;\"Kalibrerat så att bränsledelen per fordonskm "
                        "följer Naturvårdsverkets scenario med beslutade styrmedel (KR2026, tabell 4, delat med trafikarbetet "
                        "+0,87 % per år) i slutet av varje period till 2050 (verktyg/bygg_personbilsbana.py). Startvärde 11 % "
                        "2025 (Trafikanalys). Efter 2050 når elbilarna 100 % av körsträckan 2060. Taket är 100 %; övriga "
                        "drivlinor minskar i proportion.\"")
    p.write_text("\n".join(rader) + "\n", encoding="utf-8")


OP_MODEL = ROT / "op" / "app" / "model.js"
OP_AR = range(2026, 2051)


def op_block(t) -> str:
    """Banan som index mot 2026 för Road2Zero-OP: bränslekedjan, elbilarnas laddel (kWh per fordonskm) och fordonen
    (tillverkning och underhåll), per variant och år 2026–2050."""
    rader = ["  /* PERSONBIL-BÖRJAN: byggd av verktyg/bygg_personbilsbana.py ur road2zero/data/personbil_bana.csv. Ändra inte för hand.",
             "     Index mot 2026 per år 2026–2050 för bränslekedjan, elbilarnas laddel (kWh per fordonskm) och fordonen. */",
             "  const PERSONBIL = {"]
    for v in ("referens", "senare"):
        d = t[t.variant == v].set_index("ar")
        b = d.loc[2026]
        def serie(f):
            return "[" + ", ".join(f"{float(f(d.loc[y]) / f(b)):.6g}" for y in OP_AR) + "]"
        rader.append(f"    {v}: {{bransle: {serie(lambda r: r.bransle_g)},")
        rader.append(f"      el: {serie(lambda r: r.el_kwh)},")
        rader.append(f"      fordon: {serie(lambda r: r.fordon_g + r.underhall_g)}}},")
    rader.append("  };")
    rader.append("  /* PERSONBIL-SLUT */")
    return "\n".join(rader)


def skriv_op(t):
    s = OP_MODEL.read_text(encoding="utf-8")
    a, b = s.index("  /* PERSONBIL-BÖRJAN"), s.index("  /* PERSONBIL-SLUT */") + len("  /* PERSONBIL-SLUT */")
    OP_MODEL.write_text(s[:a] + op_block(t) + s[b:], encoding="utf-8")


def main():
    fb = ladda()
    s, takt = kalibrera(fb)
    skriv_utveckling(takt)
    if hasattr(ladda, 'cache_clear'):
        ladda.cache_clear()
    fb = ladda()
    t = pb.tabell(fb)
    t.round(6).to_csv(DATA / "personbil_bana.csv", sep=";", index=False)
    skriv_op(pb.las_tabell())
    mal = pb.nv_index(fb)
    ref = t[t.variant == "referens"].set_index("ar")
    print("elbilar, procentenheter per år:", takt)
    print("NV-takter (% per år):", [float(x) for x in pb.nv_takter(fb)])
    for y in (2026, 2030, 2035, 2040, 2045, 2050, 2060):
        print(y, f"elbil {ref.loc[y, 'elbil']:.3f} laddhybrid {ref.loc[y, 'laddhybrid']:.3f} bränsle {ref.loc[y, 'bransle_g']:.1f} "
                 f"(index {ref.loc[y, 'bransle_g'] / ref.loc[2026, 'bransle_g']:.3f}, NV {mal.get(y, float('nan')):.3f}) "
                 f"total {ref.loc[y, 'total_g']:.1f} g/fkm")


if __name__ == "__main__":
    main()
