"""Bygger en ifylld Excel-mall med tre scenarier för standardprojektet (Jägersro, Svensk Travsports del).

    python verktyg/bygg_exempel_excelmall.py utfil.xlsx

BTA per byggnadstyp, anläggningsytor och stadsträd kommer ur standardprojektet. Stommar, energival, mobilitet och kost är
exempelantaganden som visar hur mallen fylls i; de är inte uppgifter ur planen.
  A  Referens: betong BAU, energiklass C, all värme från fjärrvärme, kommunens bilinnehav.
  B  Trä och låg energi: trästomme, klass A–B, solceller, värmepump i småhusen.
  C  Klimatsmart stadsdel: som B med blandade stommar, klimatförbättrad anläggning, färre bilar, kostomställning,
     biokol och fler träd.
"""
import copy
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from road2zero.excel_mall import till_mall  # noqa: E402
from road2zero.factlib import ladda  # noqa: E402
from road2zero.scenario import fran_json, ny_andel, standardprojekt  # noqa: E402

if len(sys.argv) != 2:
    sys.exit(__doc__)
fb = ladda()
bas = standardprojekt(fb)
bta = defaultdict(float)
for b in bas["byggnader"]:
    bta[b["typ"]] += float(b["bta"])
A0, A1 = 2030, 2045


def andel(typ, stomme, andel_bta=1.0, **kw):
    return ny_andel(typ, stomme, round(bta[typ] * andel_bta), A0, sista_ar=A1, **kw)


# A: referens
a = copy.deepcopy(bas)
a["projekt"]["namn"] = "Referens: betong och fjärrvärme"
a["byggnader"] = [andel(t, "betong_bau", energiklass="Ouppvärmt" if t == "mobilitetshus" else "C",
                        palning=t == "flerbostadshus") for t in bta]
a["mark"]["overgangar"] = [{"fran": "Betes- och gräsmark", "till": "Bebyggd kvartersmark", "ha": 26.0, "ar": A0},
                           {"fran": "Betes- och gräsmark", "till": "Park", "ha": 6.5, "ar": A0}]

# B: trä och låg energi
b = copy.deepcopy(a)
b["projekt"]["namn"] = "Trä och låg energi"
b["byggnader"] = [
    andel("flerbostadshus", "tra_bast", energiklass="A", sol_m2=12000, palning=True),
    andel("småhus", "tra_bau", energiklass="A", fjv_andel=0.0, sol_m2=3000),
    andel("kontor", "betong_bast", energiklass="B", sol_m2=1500, palning=True),
    andel("skola", "tra_bast", energiklass="A", sol_m2=2000),
    andel("mobilitetshus", "stal_bast", energiklass="Ouppvärmt", sol_m2=4000),
]

# C: klimatsmart stadsdel
c = copy.deepcopy(b)
c["projekt"]["namn"] = "Klimatsmart stadsdel"
c["byggnader"] = [
    andel("flerbostadshus", "tra_bast", 0.7, energiklass="A", fjv_andel=50.0, sol_m2=10000, palning=True, namn="Flerbostadshus i trä"),
    andel("flerbostadshus", "betong_bast", 0.3, energiklass="B", egen_el_kwh=30.0, egen_fjv_kwh=40.0, sol_m2=4000, palning=True,
          namn="Flerbostadshus i klimatförbättrad betong"),
    andel("småhus", "tra_bast", energiklass="A", fjv_andel=0.0, sol_m2=3500),
    andel("kontor", "tra_bast", energiklass="A", sol_m2=2000),
    andel("skola", "tra_bast", energiklass="A", sol_m2=2500),
    andel("mobilitetshus", "tra_bau", 0.5, energiklass="Ouppvärmt", sol_m2=4000, namn="Mobilitetshus, halva ytan"),
]
for y in c["anlaggning"]["ytor"]:
    y["utforande"] = "klimatförbättrad"
c["mark"]["overgangar"] = [{"fran": "Betes- och gräsmark", "till": "Bebyggd kvartersmark", "ha": 24.0, "ar": A0},
                           {"fran": "Betes- och gräsmark", "till": "Park", "ha": 6.5, "ar": A0},
                           {"fran": "Betes- och gräsmark", "till": "Bevarad", "ha": 2.0, "ar": A0}]
c["mobilitet"].update(bilar_per_hushall=0.35, kommunvarden=False, bilmetod="egen", kmmetod="kommun")
c["utveckling"]["takt"]["bilar_hh"] = [-1.0] * 8
c["mat"].update(omstallning=True, malar=2040,
                mal_andelar={"vegan": 0.10, "vegetarian": 0.40, "fisk": 0.15, "kott_lag": 0.20, "kott_medel": 0.10, "kott_hog": 0.05})
c["fjarrvarme"]["bana"] = "malmo_ccs2030"
c["negativa"]["biokol"] = [{"gropar": 400, "ar": A0 + i, "certifierat": True} for i in range(0, 16, 5)]
c["negativa"]["trad"] = [{"antal": 250.0, "planteringsar": t["planteringsar"]} for t in bas["negativa"]["trad"]]

scen = {sid: fran_json(json.dumps(s, ensure_ascii=False), fb) for sid, s in (("A", a), ("B", b), ("C", c))}
Path(sys.argv[1]).write_bytes(till_mall(scen, fb))
print(sys.argv[1], ", ".join(s["projekt"]["namn"] for s in scen.values()))
