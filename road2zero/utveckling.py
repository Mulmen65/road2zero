"""Emissionsfaktorernas utveckling över tid: procentuell förändring per år och period, 2027–2100.

Varje faktor har en årlig förändring i procent per period (negativt = minskning). Index 2026 = 1, och
index(t) = index(t−1) · (1 + r(t)/100) från 2027. För el- och laddhybridbilarnas andel av körsträckan
anges förändringen i procentenheter per år. Standardvärdena står i data/utveckling.csv med källa.
"""
from __future__ import annotations

from .factlib import Faktabibliotek

BASAR = 2026
SLUTAR = 2100
PERIODER = [(2027, 2030), (2031, 2035), (2036, 2040), (2041, 2045), (2046, 2050), (2051, 2060), (2061, 2070), (2071, 2100)]
PERIODNAMN = [f"{a}–{b}" for a, b in PERIODER]
PERIODKOL = [f"p{a}_{b}" for a, b in PERIODER]
PROCENTENHETER = {"bev", "phev"}           # andelar som ändras i procentenheter per år
# Äldre faktornamn för stommar i sparade indata
MIGRERING = {"bygg.betong": "bygg.betong_bau", "bygg.klimatförbättrad_betong": "bygg.betong_bast", "bygg.stål": "bygg.stal_bau",
             "bygg.klimatförbättrat_stål": "bygg.stal_bast", "bygg.trä": "bygg.tra_bau", "bygg.klimatförbättrat_trä": "bygg.tra_bast"}
KOPPLINGAR = {"anl": ("anl_foljer_betong", "bygg.betong_bau"), "ovrig": ("ovrig_foljer_bilprod", "bilprod")}
# Elens klimatfaktor: tre val, vart och ett med eget startvärde (parametrar.csv) och egen kurva (utveckling.csv)
EL_VAL = ("boverket", "iea", "egen")
EL_RAD = {"boverket": "el", "iea": "el_iea", "egen": "el_wem"}
EL_START = {"boverket": "el.startvarde", "iea": "el.startvarde_iea", "egen": "el.startvarde_egen"}
EL_ETIKETT = {"boverket": "Boverket", "iea": "IEA handelskorrigerad", "egen": "Eget startvärde"}


def el_val(scen: dict) -> str:
    """Valt alternativ för elens klimatfaktor; Boverket om inget giltigt val finns."""
    v = (scen.get("utveckling") or {}).get("el_val")
    return v if v in EL_VAL else "boverket"


FJV_FORMER = {"linjar": "Linjär", "exponentiell": "Exponentiell (samma procent varje år)",
              "logaritmisk": "Logaritmisk (det mesta tidigt)"}


def fjv_kurva(fb: Faktabibliotek, scen: dict) -> dict:
    """Den egna kurvan för fjärrvärmen med förval ur faktabiblioteket: startvärde 2026 (g CO2e/kWh), minskning i procent
    av startvärdet till slutåret, form och årtal."""
    varme = scen.get("fjarrvarme", {})
    k = dict(varme.get("egen_kurva") or {})
    std = {"startvarde": float(varme.get("startvarde", fb.param("fjv.startvarde"))),
           "minskning": fb.param("fjv.kurva_minskning"), "form": "linjar",
           "start_ar": int(fb.param("fjv.kurva_start")), "slut_ar": int(fb.param("fjv.kurva_slut"))}
    for nyckel, v in std.items():
        if k.get(nyckel) in (None, ""):
            k[nyckel] = v
    k["form"] = k["form"] if k["form"] in FJV_FORMER else "linjar"
    k["start_ar"] = int(k["start_ar"])
    k["slut_ar"] = max(int(k["slut_ar"]), k["start_ar"])
    k["startvarde"] = float(k["startvarde"])
    k["minskning"] = min(max(float(k["minskning"]), 0.0), 100.0)
    return k


def fjv_kurva_andel(k: dict, y: int, branthet: float) -> float:
    """Andel av startvärdet år y. Startvärdet gäller till och med året före start_ar; minskningen är nådd slut_ar.
    x = andel av tiden (0–1). Linjär: 1 − M·x. Exponentiell: (1 − M)^x, samma procentuella minskning varje år.
    Logaritmisk: 1 − M·ln(1 + k·x)/ln(1 + k), det mesta av minskningen tidigt."""
    a, b = k["start_ar"] - 1, k["slut_ar"]
    x = min(max((y - a) / (b - a), 0.0), 1.0) if b > a else (1.0 if y >= b else 0.0)
    m = k["minskning"] / 100
    if k["form"] == "exponentiell" and m < 1:
        return (1 - m) ** x
    if k["form"] == "logaritmisk" and branthet > 0:
        import math
        return 1 - m * math.log(1 + branthet * x) / math.log(1 + branthet)
    return 1 - m * x


def fjv_val(fb: Faktabibliotek, scen: dict) -> str:
    """Ett uttryckligt val gäller före nätets förval."""
    data = fb.fjarrvarmebanor
    varme = scen.get("fjarrvarme", {})
    vald = varme.get("bana")
    if vald:
        if vald not in ("egen", "kurva") and vald not in data["banor"]:
            raise ValueError(f"Okänd fjärrvärmebana: {vald}")
        return vald
    projekt = scen.get("projekt", {})
    namn = projekt.get("namn", "").casefold()
    if projekt.get("kommun") in data["lokala_kommuner"] or any(p.casefold() in namn for p in data["lokala_projektnamn"]):
        # Äldre filer och direkta motoranrop kan innehålla egna antaganden utan sparat banval.
        if "startvarde" in varme and float(varme["startvarde"]) != fb.param("fjv.startvarde"):
            return "egen"
        takt = ((scen.get("utveckling") or {}).get("takt") or {}).get("fjv")
        if takt is not None:
            rad = fb.utveckling.loc[fb.utveckling["faktor"] == "fjv"].iloc[0]
            if list(takt) != [float(rad[c]) for c in PERIODKOL]:
                return "egen"
        return "malmo_1"
    return "egen"


def fjv_arsfaktor(data: dict, bana: str, ar: int) -> float:
    """Absolut faktor per levererad kWh med halv CCS-effekt under startåret."""
    rad = data["banor"][bana]
    ar = min(max(ar, BASAR), data["sista_ar"])
    index = (1 - rad["minskning_procent"] / 100) ** (ar - BASAR)
    start = data["startvarden"][rad["nat"]]
    driftar = rad.get("ccs_ar")
    if driftar is None or ar < driftar:
        return start * index
    ccs = data["ccs"]
    drift = ccs["andel_startaret"] if ar == driftar else 1.0
    return (start - ccs["avfallsforbranning"] * ccs["genomslag"] * drift) * index + ccs["kedjepaslag"] * drift


def standard(fb: Faktabibliotek) -> dict:
    """Standardtakter ur faktabiblioteket."""
    return {
        "takt": {r["faktor"]: [float(r[c]) for c in PERIODKOL] for _, r in fb.utveckling.iterrows()},
        "anl_foljer_betong": True,
        "ovrig_foljer_bilprod": True,
        "el_val": "boverket",
    }


def period_for(y: int) -> int | None:
    for i, (a, b) in enumerate(PERIODER):
        if a <= y <= b:
            return i
    return None


class Utveckling:
    """Index per faktor och år, byggt ur indata (eller standard när en faktor saknas)."""

    def __init__(self, fb: Faktabibliotek, scen: dict):
        u = scen.get("utveckling") or {}
        std = standard(fb)
        self.takt: dict[str, list[float]] = {f: list(v) for f, v in std["takt"].items()}
        for f, v in (u.get("takt") or {}).items():
            f = MIGRERING.get(f, f)
            if f in self.takt and len(v) == len(PERIODER):
                self.takt[f] = [float(x or 0) for x in v]
        for f, (flagga, kalla) in KOPPLINGAR.items():
            if u.get(flagga, std[flagga]):
                self.takt[f] = list(self.takt[kalla])
        self.takt["bygg.generisk"] = list(self.takt["bygg.betong_bau"])   # Generisk = Betong BAU
        self.el_val = el_val(scen)
        self.fjv_val = fjv_val(fb, scen)
        self.fjv_data = fb.fjarrvarmebanor
        self.fjv_kurva = fjv_kurva(fb, scen) if self.fjv_val == "kurva" else None
        self._fjv_branthet = fb.param("fjv.kurva_log_branthet")
        self._cache: dict[str, dict[int, float]] = {}
        # Osäkerhetsanalys: avvikelse i årlig takt (procentenheter per år) per faktor, från 2027 till osak.bana_slutar
        self.avvikelse = {f: float(v) for f, v in ((scen.get("_mc") or {}).get("bana") or {}).items() if v}
        self._avvik_slut = int(fb.param("osak.bana_slutar")) if self.avvikelse else SLUTAR

    def el_rad(self) -> str:
        """Raden i utveckling.csv som elens klimatfaktor följer med det val som gjorts."""
        return EL_RAD[self.el_val]

    def arstakt(self, faktor: str, y: int) -> float:
        i = period_for(y)
        return self.takt[faktor][i] if i is not None else 0.0

    def _serie(self, faktor: str) -> dict[int, float]:
        if faktor not in self._cache:
            s = {BASAR: 1.0 if faktor not in PROCENTENHETER else 0.0}
            v = s[BASAR]
            for y in range(BASAR + 1, SLUTAR + 1):
                r = self.arstakt(faktor, y)
                v = v + r / 100 if faktor in PROCENTENHETER else v * max(0.0, 1 + r / 100)
                s[y] = v
            self._cache[faktor] = s
        return self._cache[faktor]

    def index(self, faktor: str, y: int) -> float:
        """Index relativt 2026 (1 = startvärdet), med osäkerhetsanalysens avvikelse i årlig takt när den finns."""
        v = self._index(faktor, y)
        d = self.avvikelse.get(faktor)
        if d and y > BASAR:
            n = min(int(y), self._avvik_slut) - BASAR
            v = v + d / 100 * n if faktor in PROCENTENHETER else v * max(0.0, 1 + d / 100) ** n
        return v

    def _index(self, faktor: str, y: int) -> float:
        if faktor == "fjv" and self.fjv_kurva is not None:
            return fjv_kurva_andel(self.fjv_kurva, int(y), self._fjv_branthet)
        if faktor == "fjv" and self.fjv_val != "egen":
            start = self.fjv_data["startvarden"][self.fjv_data["banor"][self.fjv_val]["nat"]]
            return fjv_arsfaktor(self.fjv_data, self.fjv_val, y) / start
        s = self._serie(faktor)
        return s[min(max(int(y), BASAR), SLUTAR)]

    def tillskott(self, faktor: str, y: int) -> float:
        """Ackumulerad förändring i andel (0–1) sedan 2026, för faktorer i procentenheter."""
        return self.index(faktor, y)
