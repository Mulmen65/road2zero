"""Modul 3 Förändrad markanvändning: kolförlust per pool, förlorad skogstillväxt, ny skog och förgröning.

Skog räknas med Skogskolmodellen 10.6 (förberäknat kurvbibliotek, H100 24, förädlingsvinst 0 % om inget annat väljs). Öppen mark kompletteras med
kolförråd per pool (SOC, DOM, biomassa) där riksgenomsnittet är standard och användaren kan ange egna värden.

Två delar som inte överlappar redovisas var för sig:
- kolförlusten: kolet som finns i marken (SOC, DOM) och i träden (biomassa) när ytan tas i anspråk (förrådet år 0);
- förlorad skogstillväxt: det upptag som skogen hade gjort under de följande 50 åren (ökningen av ekosystemets
  kolförråd år 0–50 enligt Skogskolmodellen), när träden tas bort. Horisonten är låst till 50 år.
"""
from __future__ import annotations

from ..kontext import Kontext
from ..omraden import kartytor
from ..factlib import Faktabibliotek
from ..konstanter import (FORADLINGSVINST, FORGRONING_FRAN, FORGRONING_TILL, KARTA_SKOG, SKOGSTYPER, SKOTSEL,
                          TIDIGARE_MARK_FOR_SKOG, TRADSLAG)

MODUL = "3 Förändrad markanvändning"
# Två grupper som går att skilja åt i alla tabeller, diagram och exporter (användarens önskan): kol som försvinner direkt när
# ytan tas i anspråk och upptag som uteblir under de följande 50 åren. Gruppen står först i delpostens namn.
MOMENTAN = "Momentan kolförlust"
FRAMTIDA = "Framtida förlorat upptag"
TILLVAXT = f"{FRAMTIDA}: förlorad skogstillväxt 50 år"


def _p(fb: Faktabibliotek, scen: dict, pid: str) -> float:
    egna = scen.get("parametrar", {})
    return float(egna[pid]) if egna.get(pid) not in (None, "") else fb.param(pid)


def foradlingsvinst(o: dict) -> int:
    """Förädlingsvinst i procent för ny skog: 0 som standard, annars närmaste förberäknade nivå (FORADLINGSVINST)."""
    try:
        v = float(o.get("foradlingsvinst") or 0)
    except (TypeError, ValueError):
        v = 0.0
    return min(FORADLINGSVINST, key=lambda x: abs(x - v))


def nyskog_kurva(prior: str, sp: str, mg: str, fv: int = 0) -> str:
    return f"nybeskogning|{prior}|{sp}|{mg}|{'fv' + str(fv) if fv else ''}"


def horisont(fb: Faktabibliotek) -> int:
    """Tidshorisonten för förlorad skogstillväxt. Låst (användarens val): egna värden i indata används inte."""
    return int(fb.param("mark.horisont"))


def skogskurva(fb: Faktabibliotek, skog: str, alder) -> "object":
    """Befintlig skog som växer fritt, för en marktyp (Barrskog, Tallskog …) eller ett trädslag (spruce, pine …)."""
    alder = 80 if int(alder or 40) >= 60 else 40
    art = SKOGSTYPER.get(skog, skog)
    return fb.skogskurva(f"befintlig_skog|forest|{art}|natural|{alder}")


def tillvaxt_per_ha(fb: Faktabibliotek, skog: str, alder) -> float:
    """Förlorad skogstillväxt i t CO2/ha: ekosystemets nettoupptag år 0–50 i befintlig skog (Skogskolmodellen), för en
    marktyp eller ett trädslag."""
    d = skogskurva(fb, skog, alder)
    return float(d.loc[d["ar"] == horisont(fb), "netto_kumulativt_tCO2_ha"].iloc[0])


def karta_skog(fb: Faktabibliotek, scen: dict) -> tuple[str, int]:
    km = scen.get("mark", {}).get("karta", {})
    skog = km.get("skog") if km.get("skog") in SKOGSTYPER else KARTA_SKOG
    alder = km.get("skogsalder") or _p(fb, scen, "mark.karta_skogsalder")
    return skog, 80 if int(alder) >= 60 else 40


def tillvaxt_per_t_bio(fb: Faktabibliotek, scen: dict) -> float:
    """Förlorad skogstillväxt per ton biomassakol som tas bort i kartans exploaterade yta (t CO2 per t C).
    Skogskolmodellens upptag år 0–50 per hektar delat med skogens biomassakol per hektar år 0 (andel biomassa enligt SLU)."""
    skog, alder = karta_skog(fb, scen)
    d = skogskurva(fb, skog, alder)
    bio = float(d.loc[d["ar"] == 0, "projekt_ekosystem_tC_ha"].iloc[0]) * _p(fb, scen, "mark.skog_andel_bio")
    return tillvaxt_per_ha(fb, skog, alder) / bio if bio else 0.0


def pooler(k: Kontext, marktyp: str, alder: int = 40) -> dict:
    """Kolförråd i t C/ha per pool för en marktyp."""
    egna = k.scen["mark"].get("pooler", {}).get(marktyp)
    if egna:
        return {p: float(egna[p]) for p in ("soc", "dom", "bio")}
    if marktyp in SKOGSTYPER:
        k.tabell("skogskol_kurvbibliotek")
        d = skogskurva(k.fb, marktyp, alder)
        tot = float(d.loc[d["ar"] == 0, "projekt_ekosystem_tC_ha"].iloc[0])
        return {"soc": tot * k.p("mark.skog_andel_soc"), "dom": tot * k.p("mark.skog_andel_dom"),
                "bio": tot * k.p("mark.skog_andel_bio")}
    k.tabell("markpooler")
    r = k.fb.markpooler[k.fb.markpooler["marktyp"] == marktyp].iloc[0]
    return {"soc": float(r["soc_tc_ha"]), "dom": float(r["dom_tc_ha"]), "bio": float(r["bio_tc_ha"])}


def bevarat(k: Kontext, o: dict) -> dict:
    if all(o.get(f"bevarat_{p}") not in (None, "") for p in ("soc", "dom", "bio")):
        return {p: float(o[f"bevarat_{p}"]) / 100 for p in ("soc", "dom", "bio")}
    egna = k.scen["mark"].get("bevarande", {}).get(o["till"])
    if egna:
        return {p: float(egna[p]) / 100 for p in ("soc", "dom", "bio")}
    k.tabell("bevarande")
    r = k.fb.bevarande[k.fb.bevarande["till_markanvandning"] == o["till"]].iloc[0]
    return {p: float(r[p]) / 100 for p in ("soc", "dom", "bio")}


POOLER_KARTA = {"soc": f"{MOMENTAN}: markkol (SOC)", "dom": f"{MOMENTAN}: förna och död ved (DOM)",
                "bio": f"{MOMENTAN}: biomassa"}


def grupp(kategori: str, delpost: str) -> str:
    """Markpostens grupp (momentan kolförlust eller framtida förlorat upptag) för en delpost; tom text för andra poster."""
    if kategori != "Förändrad markanvändning":
        return ""
    for g in (MOMENTAN, FRAMTIDA):
        if str(delpost).startswith(g):
            return g
    return ""


def uppdelning(lang) -> "object":
    """Förändrad markanvändning per grupp och delpost med delsummor (t CO2e över perioden), för tabeller och Excel."""
    import pandas as pd
    d = lang[lang["kategori"] == "Förändrad markanvändning"].groupby("delpost", as_index=False)["t"].sum()
    if d.empty:
        return pd.DataFrame([{"Grupp": "Summa", "Delpost": "Förändrad markanvändning", "t CO2e": 0.0}])
    d["grupp"] = [grupp("Förändrad markanvändning", x) for x in d["delpost"]]
    rader = []
    for g in (MOMENTAN, FRAMTIDA):
        dd = d.loc[d["grupp"] == g]
        for r in dd.itertuples():
            namn = r.delpost.split(": ", 1)[-1]
            rader.append({"Grupp": g, "Delpost": namn[:1].upper() + namn[1:], "t CO2e": r.t})
        rader.append({"Grupp": g, "Delpost": f"Delsumma {g.lower()}", "t CO2e": float(dd["t"].sum())})
    ovr = d.loc[d["grupp"] == ""]
    for r in ovr.itertuples():
        rader.append({"Grupp": "Övrigt", "Delpost": r.delpost, "t CO2e": r.t})
    rader.append({"Grupp": "Summa", "Delpost": "Förändrad markanvändning", "t CO2e": float(d["t"].sum())})
    return pd.DataFrame(rader)


def karta_forlust(k: Kontext) -> dict[str, float]:
    """Andel per pool som förloras i den exploaterade ytan (0–1); biomassan bara när den räknas som utsläpp."""
    bio = k.scen["mark"].get("karta", {}).get("bio", "nej")
    return {"soc": k.p("mark.karta_forlust_soc") / 100, "dom": k.p("mark.karta_forlust_dom") / 100,
            "bio": k.p("mark.karta_forlust_bio") / 100 if bio == "utslapp" else 0.0}


def karta_alder(fb: Faktabibliotek, scen: dict) -> int:
    return karta_skog(fb, scen)[1]


def tillvaxt_yta(fb: Faktabibliotek, scen: dict, y: dict) -> tuple[float, str]:
    """Förlorad skogstillväxt i t CO2 om all skog i en exploaterad yta tas bort, och hur den räknats.

    Med NMD:s skogsklasser för ytan (0.41.0): hektar skog per klass × Skogskolmodellens upptag år 0–50 per hektar för
    klassens trädslag (data/nmd_skog.csv). Ytor utan skogsklasser (äldre sparade filer, utdrag utan NMD-skikt): ytans
    biomassakol × upptaget per ton biomassakol för kartans skogstyp (som före 0.41.0)."""
    alder = karta_alder(fb, scen)
    skog = y.get("skog")
    if skog is not None:
        tm = fb.nmd_tradslag()
        return sum(float(ha) * tillvaxt_per_ha(fb, tm[kod], alder) for kod, ha in skog.items() if kod in tm), "skog"
    return float(y.get("bio_t") or 0) * tillvaxt_per_t_bio(fb, scen), "biomassa"


def karta_ar(y: dict) -> list[int]:
    a0, a1 = int(y["start"]), int(y["slut"])
    return list(range(a0, max(a0, a1) + 1))


def berakna_karta(k: Kontext, c2co2: float):
    """Kolet i den exploaterade ytan (per 10 m-ruta) förloras i jämn takt under ytans byggår. Skog som tas bort ger också
    förlorad tillväxt under 50 år, bokförd i samma takt (ett åtagande när träden tas bort). Den redovisas för sig och
    räknas oavsett om biomassan ingår (0.41.0, användarens val). Ytor utan NMD:s skogsklasser (äldre filer, utdrag utan
    NMD-skikt) räknas som före 0.41.0: ur biomassakolet, som utsläpp bara när biomassan räknas som utsläpp (med avdrag från
    budgeten följer tillväxten med i avdraget, omradesbudget.biomassa_avdrag)."""
    ytor = kartytor(k.scen)
    if not ytor:
        return
    andel = karta_forlust(k)
    tot = {p: 0.0 for p in POOLER_KARTA}
    for y in ytor:
        ar = karta_ar(y)
        for p, namn in POOLER_KARTA.items():
            v = float(y.get(f"{p}_t") or 0) * andel[p] * c2co2
            tot[p] += v
            for a in ar:
                k.add("Förändrad markanvändning", namn, MODUL, a, v / len(ar), yta=y.get("yta"))
    ha = sum(float(y.get("ha") or 0) for y in ytor)
    for p, namn in POOLER_KARTA.items():
        lager = sum(float(y.get(f"{p}_t") or 0) for y in ytor)
        k.steg(MODUL, f"Exploaterad yta: {namn}", round(tot[p], 1), "t CO2",
               f"{lager:.1f} t C i {ha:.1f} ha × {andel[p]:.0%} × 44/12")
    k.tabell("skogskol_kurvbibliotek")
    k.p("mark.karta_skogsalder"); k.anvanda.add("mark.horisont")
    bort = k.p("mark.karta_forlust_bio") / 100          # andelen av träden som tas bort
    tv, satt, skog_ha, egna = 0.0, set(), 0.0, 0
    for y in ytor:
        ar = karta_ar(y)
        v0, hur = tillvaxt_yta(k.fb, k.scen, y)
        if hur == "biomassa" and (k.scen["mark"].get("karta") or {}).get("bio", "nej") != "utslapp":
            continue
        satt.add(hur)
        andel = float(y["skog_bort"]) / 100 if y.get("skog_bort") not in (None, "") else bort   # egen andel per yta (0.42.0)
        egna += y.get("skog_bort") not in (None, "")
        skog_ha += sum(float(x) for x in (y.get("skog") or {}).values()) * andel
        v = v0 * andel
        tv += v
        if v:
            for a in ar:
                k.add("Förändrad markanvändning", TILLVAXT, MODUL, a, v / len(ar), yta=y.get("yta"))
    if not satt:
        return
    alder = karta_alder(k.fb, k.scen)
    if "biomassa" in satt:
        k.p("mark.skog_andel_bio")
    text = (f"{skog_ha:.1f} ha skog (NMD) som tas bort × upptag år 0–50 per trädslag, {alder} år" if satt == {"skog"} else
            f"biomassakol × {tillvaxt_per_t_bio(k.fb, k.scen):.2f} t CO2 per t C ({karta_skog(k.fb, k.scen)[0]}, {alder} år)")
    andel_text = f"{bort:.0%} av träden" + (f", egen andel för {egna} {'yta' if egna == 1 else 'ytor'}" if egna else "")
    k.steg(MODUL, f"Exploaterad yta: förlorad skogstillväxt {horisont(k.fb)} år", round(tv, 1), "t CO2",
           f"{text} × {andel_text}, Skogskolmodellen")


def berakna(k: Kontext):
    c2co2 = k.p("allm.c_till_co2")
    berakna_karta(k, c2co2)
    for o in k.scen["mark"]["overgangar"]:
        ha = float(o.get("ha") or 0)
        ar = int(o.get("ar") or k.ar[0])
        if ha <= 0:
            continue
        rubrik = f"{o['fran']} → {o['till']}"
        if o["till"] == "Bevarad":
            k.steg(MODUL, rubrik, 0, "t CO2e", f"{ha:g} ha bevaras, ingen förändring")
            continue
        pl = pooler(k, o["fran"], o.get("skogsalder", 40))
        bv = bevarat(k, o)
        # kolförlust per pool (förrådet år 0): marken (SOC, DOM) och träden (biomassa) var för sig
        forlust = 0.0
        for p, namn in POOLER_KARTA.items():
            v = ha * pl[p] * (1 - bv[p]) * c2co2
            forlust += v
            if v:
                k.add("Förändrad markanvändning", namn, MODUL, ar, v)
        k.steg(MODUL, f"{rubrik}: kolförlust", round(forlust, 1), "t CO2",
               f"{ha:g} ha × (SOC {pl['soc']:.0f}·{1-bv['soc']:.0%} + DOM {pl['dom']:.0f}·{1-bv['dom']:.0%} + bio {pl['bio']:.0f}·{1-bv['bio']:.0%}) t C/ha × 44/12")
        # förlorad skogstillväxt: upptaget år 0–50 som skogen hade gjort, för den andel av träden som tas bort
        if o["fran"] in SKOGSTYPER and bv["bio"] < 1:
            k.anvanda.add("mark.horisont")
            h = horisont(k.fb)
            alder = 80 if int(o.get("skogsalder") or 40) >= 60 else 40
            kum = tillvaxt_per_ha(k.fb, o["fran"], alder)
            v = kum * ha * (1 - bv["bio"])
            k.add("Förändrad markanvändning", TILLVAXT, MODUL, ar, v)
            k.steg(MODUL, f"{rubrik}: förlorad skogstillväxt {h} år", round(v, 1), "t CO2",
                   f"{ha:g} ha × {1-bv['bio']:.0%} av träden × {kum:.1f} t CO2/ha ({o['fran']}, {alder} år, Skogskolmodellen)")
        # ny skog
        if o["till"] == "Nyplanterad skog":
            k.tabell("skogskol_kurvbibliotek")
            sp = TRADSLAG.get(o.get("tradslag") or "Blandskog (gran/bok)", "mixed")
            mg = SKOTSEL.get(o.get("skotsel") or "Fri utveckling", "natural")
            prior = TIDIGARE_MARK_FOR_SKOG.get(o["fran"], "grassland")
            fv = foradlingsvinst(o)
            d = k.fb.skogskurva(nyskog_kurva(prior, sp, mg, fv))
            serie = dict(zip(d["ar"].astype(int), d["netto_arligt_tCO2_ha"].astype(float)))
            tot = 0.0
            for y in k.ar:
                kk = y - ar + 1
                if kk >= 1 and kk in serie:
                    v = serie[kk] * ha
                    k.add("Negativa utsläpp", "Ny skog", MODUL, y, -v)
                    tot += v
            k.steg(MODUL, f"{rubrik}: upptag i ny skog", round(-tot, 1), "t CO2",
                   f"kurva {prior}, {o.get('tradslag')}, {o.get('skotsel')}, förädlingsvinst {fv} %, från {ar}")
        # förgröning av hårdgjord mark
        if o["fran"] in FORGRONING_FRAN and o["till"] in FORGRONING_TILL:
            g0 = k.p("mark.forgroning_start"); m = k.p("mark.forgroning_mattnad"); n = int(k.p("mark.forgroning_ar"))
            tot = 0.0
            for y in k.ar:
                t = y - ar
                if t < 0:
                    continue
                f = 1 - (1 - m) * min(t, n) / n
                v = ha * 10000 * g0 * f / 1000
                k.add("Negativa utsläpp", "Förgröning", MODUL, y, -v)
                tot += v
            k.steg(MODUL, f"{rubrik}: förgröning", round(-tot, 1), "t CO2")
