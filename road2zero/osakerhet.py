"""Osäkerhets- och väsentlighetsanalys för ett scenario (0.44.0, användarens önskan).

Monte Carlo: emissionsfaktorerna och banorna i data/osakerhet.csv dras med latinsk hyperkub (McKay m.fl. 1979) och ett fast frö.
En faktor som används på flera ställen dras en gång (alla nycklar på raden får samma multiplikator), och en bana får samma
avvikelse i årlig takt i alla perioder från 2027 till osak.bana_slutar. Indata varieras inte. Kol i mark och biogent kol
(markkol, biomassa, förlorad skogstillväxt, stadsträd, biokol och trästommens kolinlagring) hålls fasta.

Varje körning räknas med motorns moduler (engine.kor_moduler) och sparas som utsläpp per år och klimatkategori, så att
period, nivå, kategorier och enhet kan väljas i efterhand utan nya körningar.

Väsentlighet: emissionsfaktorernas andel av variansen (standardiserade regressionskoefficienter i kvadrat, Saltelli m.fl.
2008) och ett tornadodiagram (varje faktor till sin 5:e och 95:e percentil, en i taget); indata ±10 % en i taget och
delposternas andel av resultatet (de som tillsammans utgör 95 % markeras som väsentliga).

Modulen har inget beroende av Streamlit."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from statistics import NormalDist

import numpy as np
import pandas as pd

from .engine import kor_moduler
from .factlib import Faktabibliotek, _csv
from .konstanter import BYGGNADSTYPER, KATEGORI_NAMN, NIVA
from .utveckling import BASAR, PROCENTENHETER, Utveckling

ENHETER = {"inv_ar": "t CO₂e per invånare och år", "inv": "t CO₂e per invånare"}
NETTO = "Netto"
_ND = NormalDist()
Z_P95 = _ND.inv_cdf(0.95)             # tornadodiagrammet: 5:e och 95:e percentilen


def tabell() -> pd.DataFrame:
    """Osäkerheterna i faktabiblioteket (data/osakerhet.csv), med sigma som tal och nycklarna som lista."""
    t = _csv("osakerhet.csv")
    t["sigma"] = t["sigma"].astype(float)
    t["nyckellista"] = t["nycklar"].map(lambda v: [x.strip() for x in v.split(",") if x.strip()])
    return t


def med_egna(tab: pd.DataFrame, egna: dict | None) -> pd.DataFrame:
    """Tabellen med användarens egna val: {id: {"sigma": tal, "fordelning": "normal"|"lognormal", "med": bool}}."""
    t = tab.copy()
    t["med"] = True
    for i, r in t.iterrows():
        e = (egna or {}).get(r["id"]) or {}
        if e.get("sigma") not in (None, ""):
            t.at[i, "sigma"] = max(0.0, float(e["sigma"]))
        if e.get("fordelning") in ("normal", "lognormal"):
            t.at[i, "fordelning"] = e["fordelning"]
        if e.get("med") is not None:
            t.at[i, "med"] = bool(e["med"])
    return t[t["med"]].reset_index(drop=True)


# ---------- dragningar ----------
def dragningar(n: int, d: int, fro: int = 2026) -> np.ndarray:
    """n × d standardnormala dragningar med latinsk hyperkub: varje dimension har exakt en dragning per n-del av fördelningen."""
    rng = np.random.default_rng(fro)
    z = np.empty((n, d))
    for j in range(d):
        u = (rng.permutation(n) + rng.random(n)) / n
        z[:, j] = [_ND.inv_cdf(min(max(x, 1e-12), 1 - 1e-12)) for x in u]
    return z


def multiplikator(z: np.ndarray | float, sigma: float, fordelning: str = "normal"):
    """Multiplikator med medelvärde 1 och relativ standardavvikelse sigma. Normal: 1 + σz, nedre gräns 0.
    Lognormal (IPCC 2006 för skeva fördelningar och osäkerhet över cirka 30 %): exp(μ + s z) med samma medel och spridning."""
    if fordelning == "lognormal" and sigma > 0:
        s = np.sqrt(np.log(1 + sigma ** 2))
        return np.exp(-s ** 2 / 2 + s * np.asarray(z))
    return np.maximum(0.0, 1 + sigma * np.asarray(z))


def banmedel(scen: dict, fb: Faktabibliotek) -> dict[str, float]:
    """Banans genomsnittliga årliga förändring 2027–osak.bana_slutar (% per år, eller procentenheter per år för andelar),
    för scenariots egna banor. Avvikelsen i Monte Carlo är z × σ × |medelförändringen|."""
    u = Utveckling(fb, {k: v for k, v in scen.items() if k != "_mc"})
    slut = int(fb.param("osak.bana_slutar"))
    n = slut - BASAR
    ut = {}
    for f in list(u.takt) + ["fjv"]:
        try:
            i0, i1 = u.index(f, BASAR), u.index(f, slut)
        except (KeyError, TypeError):
            continue
        if f in PROCENTENHETER:
            ut[f] = (i1 - i0) / n * 100
        else:
            ut[f] = ((i1 / i0) ** (1 / n) - 1) * 100 if i0 > 0 and i1 > 0 else -100.0
    return ut


def mc_dict(rad_z: np.ndarray, tab: pd.DataFrame, medel: dict[str, float]) -> dict:
    """Motorns indata för en körning: {"mult": {nyckel: multiplikator}, "bana": {faktor: procentenheter per år}}."""
    mult, bana = {}, {}
    for zj, r in zip(rad_z, tab.itertuples()):
        if r.typ == "faktor":
            m = float(multiplikator(zj, r.sigma, r.fordelning))
            for nyc in r.nyckellista:
                mult[nyc] = m
        else:
            for f in r.nyckellista:
                if f in medel:
                    bana[f] = float(zj) * r.sigma * abs(medel[f])
    return {"mult": mult, "bana": bana}


# ---------- körningar ----------
def kor_en(scen: dict, fb: Faktabibliotek, mc: dict | None = None) -> tuple[np.ndarray, dict[int, float]]:
    """En körning: utsläpp per år och klimatkategori (år × KATEGORI_NAMN, t CO₂e) och invånare per år."""
    s = dict(scen)
    if mc:
        s["_mc"] = mc
    else:
        s.pop("_mc", None)
    k, inv = kor_moduler(s, fb)
    ar0 = k.ar[0]
    kol = {c: i for i, c in enumerate(KATEGORI_NAMN)}
    a = np.zeros((len(k.ar), len(KATEGORI_NAMN)))
    for r in k.rader:
        a[r["ar"] - ar0, kol[r["kategori"]]] += r["t"]
    return a, dict(inv)


@dataclass
class Analys:
    """Resultatet av en Monte Carlo-analys: körningar × år × kategorier, med dragningarna för väsentlighetsanalysen."""
    ar: list[int]
    invanare: dict[int, float]
    bas: np.ndarray                     # år × kategorier, utan osäkerhet
    korningar: np.ndarray               # n × år × kategorier
    z: np.ndarray                       # n × antal rader i tabellen
    tab: pd.DataFrame
    fro: int
    medel: dict[str, float] = field(default_factory=dict)


def kor(scen: dict, fb: Faktabibliotek, n: int = 1500, fro: int = 2026, tab: pd.DataFrame | None = None,
        framsteg=None) -> Analys:
    """Monte Carlo med n körningar. framsteg(i, n) anropas efter varje körning (för en förloppsindikator)."""
    tab = tabell() if tab is None else tab
    medel = banmedel(scen, fb)
    bas, inv = kor_en(scen, fb)
    z = dragningar(n, len(tab), fro)
    ut = np.empty((n,) + bas.shape)
    for i in range(n):
        ut[i], _ = kor_en(scen, fb, mc_dict(z[i], tab, medel))
        if framsteg:
            framsteg(i + 1, n)
    ar = list(range(int(scen["projekt"]["startar"]), int(scen["projekt"]["slutar"]) + 1))
    return Analys(ar=ar, invanare=inv, bas=bas, korningar=ut, z=z, tab=tab, fro=fro, medel=medel)


# ---------- enheter och urval ----------
def kategorier_for(niva: int, urval: list[str] | None = None) -> list[str]:
    """Kategorierna i nivån (som i Resultat), eventuellt begränsade till ett urval."""
    kat = [c for c in KATEGORI_NAMN if NIVA[c] <= niva]
    return [c for c in kat if c in urval] if urval else kat


def delare(ar: list[int], inv: dict[int, float], period: tuple[int, int], enhet: str) -> float | None:
    """t CO₂e per invånare och år: periodens personår. t CO₂e per invånare: invånare vid full utbyggnad."""
    if enhet == "inv_ar":
        d = sum(inv.get(y, 0.0) for y in ar if period[0] <= y <= period[1])
    elif enhet == "inv":
        d = max(inv.values()) if inv else 0.0
    else:
        d = 1.0
    return d or None


def varden(a: Analys, period: tuple[int, int], kategorier: list[str], enhet: str) -> tuple[pd.DataFrame, pd.Series]:
    """Varje körnings resultat per kategori och netto i vald enhet för perioden (n × kategorier + Netto), och basvärdet."""
    rad = [i for i, y in enumerate(a.ar) if period[0] <= y <= period[1]]
    kol = [KATEGORI_NAMN.index(c) for c in kategorier]
    d = delare(a.ar, a.invanare, period, enhet)
    if d is None:
        raise ValueError("Scenariot har inga invånare under perioden.")
    summa = a.korningar[:, rad, :][:, :, kol].sum(axis=1) / d
    df = pd.DataFrame(summa, columns=kategorier)
    df[NETTO] = df.sum(axis=1)
    b = pd.Series(a.bas[rad][:, kol].sum(axis=0) / d, index=kategorier)
    b[NETTO] = b.sum()
    return df, b


def sammanfattning(df: pd.DataFrame, bas: pd.Series) -> pd.DataFrame:
    """Basvärde, medel, standardavvikelse, variationskoefficient och percentilerna 5, 25, 50, 75 och 95 per kolumn."""
    q = df.quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    ut = pd.DataFrame({"Basvärde": bas, "Medel": df.mean(), "Standardavvikelse": df.std(ddof=1),
                       "P5": q.loc[0.05], "P25": q.loc[0.25], "Median": q.loc[0.5], "P75": q.loc[0.75], "P95": q.loc[0.95]})
    ut["Variationskoefficient (%)"] = (ut["Standardavvikelse"] / ut["Medel"].abs().replace(0, np.nan) * 100)
    return ut


def konvergens(serie: pd.Series, steg: int = 50) -> pd.DataFrame:
    """Median och kvartiler för de första n körningarna, för att se att antalet körningar räcker."""
    rader = []
    for n in range(steg, len(serie) + 1, steg):
        s = serie.iloc[:n]
        rader.append({"n": n, "P25": s.quantile(0.25), "Median": s.median(), "P75": s.quantile(0.75)})
    return pd.DataFrame(rader)


# ---------- väsentlighet: emissionsfaktorer ----------
def varians_andel(a: Analys, y: pd.Series) -> tuple[pd.DataFrame, float]:
    """Andel av variansen per faktor och bana: SRC² = (β·sd(z)/sd(y))², normerat till 100 %. R² visar hur väl en linjär
    modell förklarar körningarna (nära 1 = andelarna går att tolka direkt)."""
    X = a.z
    yv = y.to_numpy()
    if yv.std() == 0:
        return pd.DataFrame(columns=["id", "namn", "grupp", "typ", "src", "andel"]), 0.0
    A = np.column_stack([np.ones(len(yv)), X])
    beta, *_ = np.linalg.lstsq(A, yv, rcond=None)
    pred = A @ beta
    r2 = 1 - ((yv - pred) ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    src = beta[1:] * X.std(axis=0, ddof=1) / yv.std(ddof=1)
    ut = a.tab[["id", "namn", "grupp", "typ"]].copy()
    ut["src"] = src
    tot = float((src ** 2).sum())
    ut["andel"] = (src ** 2) / tot * 100 if tot else 0.0
    return ut.sort_values("andel", ascending=False).reset_index(drop=True), float(r2)


def tornado(scen: dict, fb: Faktabibliotek, tab: pd.DataFrame, framsteg=None) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Varje rad i tabellen till sin 5:e och 95:e percentil, en i taget, övriga på basvärdet: {id: (låg, hög)} som år × kategorier."""
    medel = banmedel(scen, fb)
    ut = {}
    d = len(tab)
    for j, r in enumerate(tab.itertuples()):
        par = []
        for zj in (-Z_P95, Z_P95):
            z = np.zeros(d)
            z[j] = zj
            par.append(kor_en(scen, fb, mc_dict(z, tab, medel))[0])
        ut[r.id] = (par[0], par[1])
        if framsteg:
            framsteg(j + 1, d)
    return ut


# ---------- väsentlighet: indata ----------
def _ytor(d: dict) -> list[dict]:
    return ((d.get("mark") or {}).get("karta") or {}).get("omraden", {}).get("ytor") or []


def _skala_ytor(d: dict, falt: tuple[str, ...], f: float) -> None:
    """Skalar fält i ytorna (valda ytor och CRB-importens ytor) i kopian d."""
    mk = d.get("mark", {}).get("karta") or {}
    for lista in (mk.get("omraden", {}).get("ytor") or [], mk.get("ytor") or []):
        for y in lista:
            for fl in falt:
                if y.get(fl) not in (None, ""):
                    y[fl] = float(y[fl]) * f
            if "skog" in falt and isinstance(y.get("skog"), dict):
                y["skog"] = {kk: float(v) * f for kk, v in y["skog"].items()}


def indata_grupper(scen: dict, fb: Faktabibliotek) -> list[tuple[str, str, object]]:
    """(id, namn, funktion(kopia, faktor)) för de numeriska indata som ökas och minskas en i taget. Kopian är redan
    materialiserad (ytornas byggnader står i byggbeståndet) och får ändras."""
    from .modules.byggnader import energi_kwh_m2, fjv_andel
    from .scenario import ar_tra

    def bta_typ(typ):
        def f(d, x):
            for b in d["byggnader"]:
                if b.get("typ") == typ:
                    b["bta"] = float(b["bta"]) * x
                    if b.get("fordelning") == "egen" and b.get("takt"):
                        b["takt"] = {k: float(v or 0) * x for k, v in b["takt"].items()}
        return f

    def energi(d, x):
        at = fb.param("allm.atemp_andel")
        for b in d["byggnader"]:
            e = energi_kwh_m2(fb, b, at)
            b["egen_fjv_kwh"], b["egen_el_kwh"] = e["fjv"] * x, e["el"] * x

    def fjv_ande(d, x):
        for b in d["byggnader"]:
            klass = fb.energiklass(b["typ"], b.get("energiklass") or "C")["klass"]
            b["fjv_andel"] = min(100.0, fjv_andel(b, klass) * 100 * x)

    def sol(d, x):
        for b in d["byggnader"]:
            b["sol_m2"] = float(b.get("sol_m2") or 0) * x

    def grund(d, x):
        for b in d["byggnader"]:
            b["paln_andel"] = min(100.0, float(b.get("paln_andel", 100) or 0) * x)
            b["spont_m2"] = float(b.get("spont_m2") or 0) * x

    def virke(d, x):
        v0 = fb.param("bygg.virke_m3_m2")
        for b in d["byggnader"]:
            if ar_tra(b):
                v = b.get("virke_m3_m2")
                b["virke_m3_m2"] = (float(v) if v not in (None, "") else v0) * x

    def hushall(falt):
        def f(d, x):
            d["hushall"][falt] = float(d["hushall"][falt]) * x
        return f

    def bilar(d, x):
        d["mobilitet"]["bilar_per_hushall"] = float(d["mobilitet"]["bilar_per_hushall"]) * x
        _skala_ytor(d, ("bph", "egen_bph"), x)

    def km(d, x):
        d["mobilitet"]["km_per_bil"] = float(d["mobilitet"]["km_per_bil"]) * x
        _skala_ytor(d, ("km", "egen_km"), x)

    def anl(d, x):
        a = d.get("anlaggning") or {}
        for lista, fl in (("ytor", "yta_m2"), ("betong", "volym_m3"), ("massor", "volym_m3"), ("ledningar", "meter"),
                          ("engangsvarden", "t_co2e")):
            for r in a.get(lista) or []:
                r[fl] = float(r.get(fl) or 0) * x

    def mark(d, x):
        for o in d.get("mark", {}).get("overgangar") or []:
            o["ha"] = float(o.get("ha") or 0) * x
        _skala_ytor(d, ("soc_t", "dom_t", "bio_t", "ha", "skog"), x)

    def negativa(d, x):
        n = d.get("negativa") or {}
        for r in n.get("trad") or []:
            r["antal"] = float(r.get("antal") or 0) * x
        for r in n.get("biokol") or []:
            r["gropar"] = float(r.get("gropar") or 0) * x

    from .omraden import byggbestand
    typer = []
    for b in byggbestand(scen, fb):
        if b.get("typ") in BYGGNADSTYPER and b["typ"] not in typer and float(b.get("bta") or 0) > 0:
            typer.append(b["typ"])
    g = [(f"bta.{t}", f"BTA: {BYGGNADSTYPER[t][0]}", bta_typ(t)) for t in typer]
    g += [("energi", "Energianvändning i byggnaderna (kWh per m²)", energi),
          ("fjv_andel", "Andel fjärrvärme av fastighetsvärmen", fjv_ande),
          ("sol", "Solceller (m²)", sol),
          ("grund", "Pålning och spont", grund),
          ("virke", "Virkesmängd i trästomme", virke),
          ("pph", "Personer per hushåll", hushall("personer_per_hushall")),
          ("bta_hh", "BTA per bostad", hushall("bta_per_hushall")),
          ("bilar", "Bilar per hushåll", bilar),
          ("km", "Körsträcka per bil", km),
          ("anl", "Anläggning: mängder och engångsvärden", anl),
          ("mark", "Exploaterad mark (hektar och kolförråd)", mark),
          ("negativa", "Stadsträd och biokol (antal)", negativa)]
    return g


def indata(scen: dict, fb: Faktabibliotek, andring: float = 0.10, framsteg=None) -> dict:
    """Varje indatagrupp −10 % och +10 %, en i taget: {id: (namn, (låg år × kat, inv), (hög år × kat, inv))}."""
    from .omraden import materialisera
    bas = materialisera(scen, fb)
    bas.pop("_mc", None)
    grupper = indata_grupper(scen, fb)
    ut = {}
    for j, (gid, namn, fn) in enumerate(grupper):
        par = []
        for x in (1 - andring, 1 + andring):
            d = copy.deepcopy({k: v for k, v in bas.items() if k != "crb_import"})
            d["crb_import"] = bas.get("crb_import")          # geometrin ändras inte och kopieras inte
            fn(d, x)
            par.append(kor_en(d, fb))
        ut[gid] = (namn, par[0], par[1])
        if framsteg:
            framsteg(j + 1, len(grupper))
    return ut


def i_enhet(arr: np.ndarray, inv: dict, ar: list[int], period: tuple[int, int], kategorier: list[str], enhet: str) -> float:
    """En körnings netto för perioden och kategorierna i vald enhet."""
    rad = [i for i, y in enumerate(ar) if period[0] <= y <= period[1]]
    kol = [KATEGORI_NAMN.index(c) for c in kategorier]
    d = delare(ar, inv, period, enhet) or float("nan")
    return float(arr[rad][:, kol].sum()) / d


def delposter(lang: pd.DataFrame, period: tuple[int, int], kategorier: list[str], grans: float = 95.0) -> pd.DataFrame:
    """Delposternas andel av de positiva utsläppen under perioden, största först, med kumulativ andel. Väsentliga är de
    delposter som tillsammans utgör grans % (Pareto). Negativa poster redovisas med sin andel men räknas inte in."""
    d = lang[(lang["ar"] >= period[0]) & (lang["ar"] <= period[1]) & (lang["kategori"].isin(kategorier))]
    g = d.groupby(["kategori", "delpost"], as_index=False)["t"].sum()
    pos = g[g["t"] > 0].sort_values("t", ascending=False)
    tot = float(pos["t"].sum()) or 1.0
    g["andel"] = g["t"] / tot * 100
    g = g.sort_values("t", ascending=False).reset_index(drop=True)
    kum, ut = 0.0, []
    for _, r in g.iterrows():
        if r["t"] > 0:
            vasentlig = kum < grans
            kum += r["andel"]
        else:
            vasentlig = False
        ut.append({**r.to_dict(), "kumulativ": kum if r["t"] > 0 else None, "vasentlig": vasentlig})
    return pd.DataFrame(ut)
