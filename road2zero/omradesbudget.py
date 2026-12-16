"""Klimatbudget för den exploaterade ytan, som Malmö kolkartas flik Klimatbudget.

Utsläppen från förändrad markanvändning och från de nya hushållens bilar jämförs med den del av de nya invånarnas
klimatbudget som mark och trafik får efter sin andel av konsumtionsutsläppen:

1. Global budget B från 2026: Forster m.fl. (2026) för vald temperatur och sannolikhet, eller Weber m.fl. (2026) som funktion
   av metanminskningen till 2050 (kolkartans linjära tolkning, budgeten från 2025 minskad med 2025 års utsläpp).
2. Budget per person och år som i Road2Zero (budget.andel_per_person: bana, påslag för andra växthusgaser, världsbefolkningen).
3. Andelar: trafik = hushållens transport utan flyg, mark = investeringar × nybyggnationens andel, båda delat med hela
   fotavtrycket (hushåll + offentlig konsumtion + investeringar), Konsumtionskompassen 2022 och SEI 2026.
4. Ytans budget år t = invånare(t) × budget per person(t) × andel. Utsläpp före 2026 räknas men ger ingen budget.
"""
from __future__ import annotations

import pandas as pd

from .factlib import DATA, Faktabibliotek
from .modules.budget import andel_per_person, global_gt

# samma förval som kolkartans flik Klimatbudget: Weber m.fl., 1,7 °C, metan −30 %, Malmös andelar, till och med 2050
STANDARD = {"kalla": "weber", "temperatur": "1,7", "sannolikhet": 50, "metan": None, "omrade": "Malmö",
            "andel_trafik": None, "andel_mark": None, "slutar": 2050}
KATEGORI = {"mark": "Förändrad markanvändning", "trafik": "Mobilitet och transport"}


def _p(fb: Faktabibliotek, scen: dict, pid: str) -> float:
    egna = scen.get("parametrar", {})
    return float(egna[pid]) if egna.get(pid) not in (None, "") else fb.param(pid)


def nybyggnadsandel(fb: Faktabibliotek) -> float:
    """Nybyggnationens andel av investeringarnas utsläpp (byggprodukter × bostäder och lokaler × nybyggnad), som i OP."""
    d = pd.read_csv(DATA / "nybyggnadsandel.csv", sep=";").set_index("post")["varde"].astype(float)
    return (d["byggprodukter_ghg"] / d["investeringar_ghg"]
            * (d["bygginv_bostader"] + d["bygginv_lokaler"]) / (d["bygginv_bostader"] + d["bygginv_lokaler"] + d["bygginv_anlaggningar"])
            * d["nybyggnad_ghg"] / (d["nybyggnad_ghg"] + d["ombyggnad_ghg"]))


def andelar(fb: Faktabibliotek, omrade: str = "Malmö") -> dict:
    d = pd.read_csv(DATA / "budgetandelar.csv", sep=";")
    r = d[d["omrade"] == omrade].iloc[0]
    tot = r["hushall_kg"] + r["offentlig_kg"] + r["investeringar_kg"]
    return {"trafik": float((r["transport_kg"] - r["flyg_kg"]) / tot),
            "mark": float(r["investeringar_kg"] * nybyggnadsandel(fb) / tot), "ar": int(r["ar"])}


def weber_gt(fb: Faktabibliotek, scen: dict, T: float, metan: float) -> float:
    """Weber m.fl. (2026) enligt kolkartans tolkning, Gt CO2 från 2026."""
    m = max(0.0, float(metan))
    b17 = max(0.0, _p(fb, scen, "budget.weber_bas17") + _p(fb, scen, "budget.weber_lutning") * m)
    b20 = max(0.0, _p(fb, scen, "budget.weber_bas20") + _p(fb, scen, "budget.weber_lutning") * m)
    T = round(T, 1)
    if T <= 1.5:
        gt = 0.0
    elif T < 1.7:
        gt = b17 * (T - 1.5) / 0.2
    elif T >= 2.0:
        gt = b20
    elif T == 1.7:
        gt = b17
    else:
        gt = b17 + (T - 1.7) / 0.3 * (b20 - b17)
    return max(0.0, gt - _p(fb, scen, "budget.e0"))


def biomassa_avdrag(scen: dict, fb: Faktabibliotek) -> dict[int, float]:
    """Kolkartans val att dra biomassan från markens del av budgeten (scen.mark.karta.bio = budget), i samma takt som marken
    bebyggs. Budgeten kan då bli negativ."""
    km = scen.get("mark", {}).get("karta", {})
    if km.get("bio") != "budget":
        return {}
    f = _p(fb, scen, "mark.karta_forlust_bio") / 100 * fb.param("allm.c_till_co2")
    ut: dict[int, float] = {}
    for y in km.get("ytor") or []:
        ar = list(range(int(y["start"]), max(int(y["start"]), int(y["slut"])) + 1))
        for a in ar:
            ut[a] = ut.get(a, 0.0) + float(y.get("bio_t") or 0) * f / len(ar)
    return ut


def val(scen: dict) -> dict:
    return {**STANDARD, **(scen.get("budget", {}).get("yta") or {})}


def berakna(res, fb: Faktabibliotek) -> dict:
    """Ytans budget och utsläpp år för år för mark och trafik. res: Resultat från engine.berakna."""
    s = res.scen
    v = val(s)
    T = float(str(v["temperatur"]).replace(",", "."))
    if v["kalla"] == "weber":
        metan = v["metan"] if v["metan"] is not None else _p(fb, s, "budget.weber_metan")
        B = weber_gt(fb, s, T, metan)
        kalla = f"Weber m.fl. (2026), {v['temperatur']} °C, 50 %, metan −{metan:g} %"
    else:
        B = global_gt(fb, v["temperatur"], v["sannolikhet"])
        kalla = f"Forster m.fl. (2026), {v['temperatur']} °C, {v['sannolikhet']} %"
    a = andelar(fb, v["omrade"])
    andel = {"trafik": a["trafik"] if v["andel_trafik"] is None else float(v["andel_trafik"]) / 100,
             "mark": a["mark"] if v["andel_mark"] is None else float(v["andel_mark"]) / 100}
    ar = [y for y in res.ar() if y <= int(v["slutar"])]
    if B > 0:
        pp, banatext = andel_per_person(fb, B, _p(fb, s, "budget.e0"), _p(fb, s, "budget.k"), ar)
    else:
        pp, banatext = {}, "Budgeten är redan förbrukad"
    per = res.lang.groupby(["ar", "kategori"])["t"].sum()
    avdrag = biomassa_avdrag(s, fb)
    rader = []
    kum = {"budget_mark": 0.0, "budget_trafik": 0.0, "mark": 0.0, "trafik": 0.0}
    for y in ar:
        inv = float(res.invanare.get(y, 0.0))
        r = {"ar": y, "invanare": inv, "per_person_t": pp.get(y, 0.0)}
        for g in ("mark", "trafik"):
            r[f"budget_{g}"] = inv * pp.get(y, 0.0) * andel[g]
            r[g] = float(per.get((y, KATEGORI[g]), 0.0))
        r["avdrag"] = avdrag.get(y, 0.0)
        r["budget_mark"] -= r["avdrag"]
        for x in kum:
            kum[x] += r[x]
            r[f"{x}_kum"] = kum[x]
        r["budget_kum"] = kum["budget_mark"] + kum["budget_trafik"]
        r["utslapp_kum"] = kum["mark"] + kum["trafik"]
        rader.append(r)
    df = pd.DataFrame(rader)
    bud = kum["budget_mark"] + kum["budget_trafik"]
    utsl = kum["mark"] + kum["trafik"]
    over = df[df["utslapp_kum"] > df["budget_kum"].iloc[-1]] if len(df) else df
    return {"tabell": df, "global_gt": B, "kalla": kalla, "bana": banatext, "andel": andel, "andel_ar": a["ar"],
            "omrade": v["omrade"], "slutar": ar[-1] if ar else None, "budget_t": bud, "utslapp_t": utsl,
            "mark_t": kum["mark"], "trafik_t": kum["trafik"], "budget_mark_t": kum["budget_mark"],
            "budget_trafik_t": kum["budget_trafik"], "avdrag_t": float(df["avdrag"].sum()) if len(df) else 0.0,
            "kvot": utsl / bud if bud > 0 else float("inf"),
            "forbrukad": int(over["ar"].iloc[0]) if len(over) else None}
