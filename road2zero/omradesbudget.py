"""Klimatbudget för den exploaterade ytan, som Malmö kolkartas flik Klimatbudget.

Utsläppen i de valda klimatkategorierna (standard: förändrad markanvändning och de nya hushållens bilar, som kolkartan)
jämförs med den del av de nya invånarnas klimatbudget som kategorierna får efter sin andel av konsumtionsutsläppen:

1. Global budget B från 2026: Forster m.fl. (2026) för vald temperatur och sannolikhet, eller Weber m.fl. (2026) som funktion
   av metanminskningen till 2050 (kolkartans linjära tolkning, budgeten från 2025 minskad med 2025 års utsläpp).
2. Budget per person och år som i Road2Zero (budget.andel_per_person: bana, påslag för andra växthusgaser, världsbefolkningen).
3. Andelar per kategori, delat med hela fotavtrycket (hushåll + offentlig konsumtion + investeringar), Konsumtionskompassen
   2022 och SEI 2026: Energi = boende, Mobilitet = transport utan flyg, Flygresor = flyg, Matkonsumtion = livsmedel,
   Övrig konsumtion = hushållens övriga, Offentliga investeringar = offentlig konsumtion, Anläggning = investeringarnas
   anläggningsdel × nybyggnad; Byggnad och Förändrad markanvändning delar investeringar × nybyggnationens andel (lika när
   båda väljs). Varje andel kan ändras; en egen andel för den ena dras av från posten och den andra får resten.
4. Ytans budget år t = invånare(t) × budget per person(t) × andel. Utsläpp före 2026 räknas men ger ingen budget.
"""
from __future__ import annotations

import pandas as pd

from .factlib import DATA, Faktabibliotek
from .modules.budget import andel_per_person, global_gt
from .omraden import kartytor

# samma förval som kolkartans flik Klimatbudget: Weber m.fl., 1,7 °C, metan −30 %, Malmös andelar, till och med 2050
STANDARD = {"kalla": "weber", "temperatur": "1,7", "sannolikhet": 50, "metan": None, "omrade": "Malmö",
            "andel_trafik": None, "andel_mark": None, "slutar": 2050,
            "kategorier": ["Förändrad markanvändning", "Mobilitet och transport"], "andelar": {}}
KATEGORI = {"mark": "Förändrad markanvändning", "trafik": "Mobilitet och transport"}
KALLOR = {"weber": "Weber m.fl. (2026)", "forster": "Forster m.fl. (2026)"}     # val för ytans budget (gränssnittet och Excelmallen)
TEMP = ["1,5", "1,6", "1,7", "1,8", "1,9", "2,0"]
SANNOLIKHET = [10, 17, 33, 50, 67, 83, 90]
OMRADEN_STD = ["Malmö", "Skåne", "Sverige"]
# Kategorier som delar samma post i fotavtrycket; posten delas lika mellan de valda (modellval). En egen andel för den ena
# dras av från posten och den andra får det som blir kvar.
DELAD_POST = {"Byggnad": "nybyggnad", "Förändrad markanvändning": "nybyggnad"}


def _p(fb: Faktabibliotek, scen: dict, pid: str) -> float:
    egna = scen.get("parametrar", {})
    return float(egna[pid]) if egna.get(pid) not in (None, "") else fb.param(pid)


def nybyggnadsandel(fb: Faktabibliotek) -> float:
    """Nybyggnationens andel av investeringarnas utsläpp (byggprodukter × bostäder och lokaler × nybyggnad), som i OP."""
    d = pd.read_csv(DATA / "nybyggnadsandel.csv", sep=";").set_index("post")["varde"].astype(float)
    return (d["byggprodukter_ghg"] / d["investeringar_ghg"]
            * (d["bygginv_bostader"] + d["bygginv_lokaler"]) / (d["bygginv_bostader"] + d["bygginv_lokaler"] + d["bygginv_anlaggningar"])
            * d["nybyggnad_ghg"] / (d["nybyggnad_ghg"] + d["ombyggnad_ghg"]))


def anlaggningsandel() -> float:
    """Anläggningarnas del av investeringarnas utsläpp vid nybyggnad: byggprodukter × anläggningar / alla bygginvesteringar
    × nybyggnad / (nybyggnad + ombyggnad)."""
    d = pd.read_csv(DATA / "nybyggnadsandel.csv", sep=";").set_index("post")["varde"].astype(float)
    return (d["byggprodukter_ghg"] / d["investeringar_ghg"]
            * d["bygginv_anlaggningar"] / (d["bygginv_bostader"] + d["bygginv_lokaler"] + d["bygginv_anlaggningar"])
            * d["nybyggnad_ghg"] / (d["nybyggnad_ghg"] + d["ombyggnad_ghg"]))


def andelar(fb: Faktabibliotek, omrade: str = "Malmö") -> dict:
    """Standardandel av fotavtrycket per post (andel 0–1). trafik och mark som i kolkartan; per kategori i 'kategori'."""
    d = pd.read_csv(DATA / "budgetandelar.csv", sep=";")
    r = d[d["omrade"] == omrade].iloc[0]
    tot = r["hushall_kg"] + r["offentlig_kg"] + r["investeringar_kg"]
    ny = float(r["investeringar_kg"] * nybyggnadsandel(fb) / tot)
    kat = {
        "Byggnad": ny,
        "Energi": float(r["boende_kg"] / tot),
        "Anläggning": float(r["investeringar_kg"] * anlaggningsandel() / tot),
        "Förändrad markanvändning": ny,
        "Mobilitet och transport": float((r["transport_kg"] - r["flyg_kg"]) / tot),
        "Flygresor": float(r["flyg_kg"] / tot),
        "Matkonsumtion": float(r["livsmedel_kg"] / tot),
        "Övrig konsumtion": float((r["hushall_kg"] - r["boende_kg"] - r["transport_kg"] - r["livsmedel_kg"]) / tot),
        "Offentliga investeringar": float(r["offentlig_kg"] / tot),
        "Negativa utsläpp": 0.0,
    }
    return {"trafik": kat["Mobilitet och transport"], "mark": ny, "ar": int(r["ar"]), "kategori": kat}


def andel_per_kategori(fb: Faktabibliotek, v: dict) -> dict[str, float]:
    """Andel (0–1) för varje vald kategori: egen andel i procent om den är angiven, annars standard. Poster som delas
    (nybyggnad: Byggnad och Förändrad markanvändning): egna andelar dras av från posten och det som blir kvar (aldrig under
    noll) delas lika mellan de valda kategorierna utan egen andel, så att summan inte överstiger posten."""
    std = andelar(fb, v["omrade"])["kategori"]
    valda = list(v["kategorier"])
    egna = dict(v.get("andelar") or {})
    if v.get("andel_trafik") is not None:          # äldre sparade val
        egna.setdefault("Mobilitet och transport", v["andel_trafik"])
    if v.get("andel_mark") is not None:
        egna.setdefault("Förändrad markanvändning", v["andel_mark"])
    har_egen = {k: egna.get(k) not in (None, "") for k in valda}
    ut = {k: float(egna[k]) / 100 for k in valda if har_egen[k]}
    for k in valda:
        if har_egen[k]:
            continue
        post = DELAD_POST.get(k)
        if not post:
            ut[k] = std[k]
            continue
        delning = [x for x in valda if DELAD_POST.get(x) == post]
        utan = [x for x in delning if not har_egen[x]]
        kvar = max(0.0, std[k] - sum(ut[x] for x in delning if har_egen[x]))
        ut[k] = kvar / len(utan)
    return {k: ut[k] for k in valda}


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
    bebyggs. Budgeten kan då bli negativ. Ytor med NMD:s skogsklasser (0.41.0): bara biomassans kol, eftersom den förlorade
    skogstillväxten alltid redovisas som utsläpp (egen delpost). Ytor utan skogsklasser: trädens förlorade tillväxt under
    50 år följer med biomassan, som före 0.41.0."""
    from .modules.mark import tillvaxt_per_t_bio
    km = scen.get("mark", {}).get("karta", {})
    if km.get("bio") != "budget":
        return {}
    bort = _p(fb, scen, "mark.karta_forlust_bio") / 100
    c2, tv = fb.param("allm.c_till_co2"), tillvaxt_per_t_bio(fb, scen)
    ut: dict[int, float] = {}
    for y in kartytor(scen):
        f = bort * (c2 + (0.0 if y.get("skog") is not None else tv))
        ar = list(range(int(y["start"]), max(int(y["start"]), int(y["slut"])) + 1))
        for a in ar:
            ut[a] = ut.get(a, 0.0) + float(y.get("bio_t") or 0) * f / len(ar)
    return ut


def val(scen: dict) -> dict:
    v = {**STANDARD, **(scen.get("budget", {}).get("yta") or {})}
    v["kategorier"] = [k for k in v.get("kategorier") or STANDARD["kategorier"]]
    v["andelar"] = dict(v.get("andelar") or {})
    return v


def berakna(res, fb: Faktabibliotek) -> dict:
    """Ytans budget och utsläpp år för år för de valda kategorierna. res: Resultat från engine.berakna."""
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
    andel_k = andel_per_kategori(fb, v)
    valda = list(andel_k)
    andel = {"trafik": andel_k.get(KATEGORI["trafik"], 0.0), "mark": andel_k.get(KATEGORI["mark"], 0.0), "kategori": andel_k}
    ar = [y for y in res.ar() if y <= int(v["slutar"])]
    if B > 0:
        pp, banatext = andel_per_person(fb, B, _p(fb, s, "budget.e0"), _p(fb, s, "budget.k"), ar)
    else:
        pp, banatext = {}, "Budgeten är redan förbrukad"
    per = res.lang.groupby(["ar", "kategori"])["t"].sum()
    avdrag = biomassa_avdrag(s, fb) if KATEGORI["mark"] in valda else {}
    rader = []
    kum = {f"budget|{k}": 0.0 for k in valda} | {f"utslapp|{k}": 0.0 for k in valda} | {"budget": 0.0, "utslapp": 0.0}
    for y in ar:
        inv = float(res.invanare.get(y, 0.0))
        r = {"ar": y, "invanare": inv, "per_person_t": pp.get(y, 0.0), "budget": 0.0, "utslapp": 0.0}
        for k in valda:
            r[f"budget|{k}"] = inv * pp.get(y, 0.0) * andel_k[k]
            r[f"utslapp|{k}"] = float(per.get((y, k), 0.0))
        r["avdrag"] = avdrag.get(y, 0.0)
        if KATEGORI["mark"] in valda:
            r[f"budget|{KATEGORI['mark']}"] -= r["avdrag"]
        r["budget"] = sum(r[f"budget|{k}"] for k in valda)
        r["utslapp"] = sum(r[f"utslapp|{k}"] for k in valda)
        for g, kat in KATEGORI.items():             # kolumner som förut för mark och trafik
            r[g] = r.get(f"utslapp|{kat}", 0.0)
            r[f"budget_{g}"] = r.get(f"budget|{kat}", 0.0)
        for x in kum:
            kum[x] += r[x]
        r["budget_kum"] = kum["budget"]
        r["utslapp_kum"] = kum["utslapp"]
        rader.append(r)
    df = pd.DataFrame(rader)
    bud, utsl = kum["budget"], kum["utslapp"]
    over = df[df["utslapp_kum"] > df["budget_kum"].iloc[-1]] if len(df) else df
    per_kat = {k: {"utslapp_t": kum[f"utslapp|{k}"], "budget_t": kum[f"budget|{k}"], "andel": andel_k[k]} for k in valda}
    return {"tabell": df, "global_gt": B, "kalla": kalla, "bana": banatext, "andel": andel, "andel_ar": a["ar"],
            "omrade": v["omrade"], "slutar": ar[-1] if ar else None, "budget_t": bud, "utslapp_t": utsl,
            "kategorier": per_kat,
            "mark_t": kum.get(f"utslapp|{KATEGORI['mark']}", 0.0), "trafik_t": kum.get(f"utslapp|{KATEGORI['trafik']}", 0.0),
            "budget_mark_t": kum.get(f"budget|{KATEGORI['mark']}", 0.0),
            "budget_trafik_t": kum.get(f"budget|{KATEGORI['trafik']}", 0.0),
            "avdrag_t": float(df["avdrag"].sum()) if len(df) else 0.0,
            "kvot": utsl / bud if bud > 0 else float("inf"),
            "forbrukad": int(over["ar"].iloc[0]) if len(over) else None}
