"""Beräkningskontext: årsaxel, tidskurvor, parameteruppslag med spårning, resultatrader och mellanled."""
from __future__ import annotations

from dataclasses import dataclass, field

from .factlib import Faktabibliotek
from .utveckling import BASAR, EL_START, Utveckling, fjv_arsfaktor


@dataclass
class Kontext:
    fb: Faktabibliotek
    scen: dict
    ar: list[int] = field(default_factory=list)
    rader: list[dict] = field(default_factory=list)       # resultat: ar, kategori, delpost, modul, t
    utanfor: list[dict] = field(default_factory=list)     # undvikna utsläpp (utanför nettot)
    spar: list[dict] = field(default_factory=list)        # mellanled för fliken Beräkningar
    anvanda: set = field(default_factory=set)             # parameter-id som använts
    anvanda_tabeller: set = field(default_factory=set)
    bta_i_drift_bostad: dict = field(default_factory=dict)
    per_yta: list[dict] = field(default_factory=list)      # resultat per yta (Karta & områden): yta, ar, kategori, t
    inv_yta: dict = field(default_factory=dict)            # invånare per yta och år, när ytorna bygger scenariot

    def __post_init__(self):
        # Osäkerhetsanalys (0.44.0): scen["_mc"] = {"mult": {nyckel: faktor}, "bana": {faktor: procentenheter per år}}.
        # Saknas nyckeln räknar motorn som vanligt. Multiplikatorerna gäller parametrar (k.p) och de punkter som läser k.mc().
        self._mult = (self.scen.get("_mc") or {}).get("mult") or {}
        p = self.scen["projekt"]
        self.ar = list(range(int(p["startar"]), int(p["slutar"]) + 1))
        self.utv = Utveckling(self.fb, self.scen)
        self._el = self._bygg_elkurva()
        self._fjv = self._bygg_fjvkurva()

    # ---------- parametrar ----------
    def p(self, pid: str) -> float:
        self.anvanda.add(pid)
        egna = self.scen.get("parametrar", {})
        if pid in egna and egna[pid] not in (None, ""):
            v = float(egna[pid])
        else:
            v = self.fb.param(pid)
        return v * self._mult[pid] if pid in self._mult else v

    def mc(self, nyckel: str) -> float:
        """Osäkerhetsanalysens multiplikator för en emissionsfaktor (1 utanför analysen)."""
        return float(self._mult.get(nyckel, 1.0))

    def tabell(self, namn: str):
        self.anvanda_tabeller.add(namn)

    # ---------- tidskurvor ----------
    def _bygg_elkurva(self):
        self.tabell("utveckling")
        return self.p(EL_START[self.utv.el_val])

    def _bygg_fjvkurva(self):
        if self.utv.fjv_kurva is not None:
            for pid in ("fjv.kurva_minskning", "fjv.kurva_start", "fjv.kurva_slut", "fjv.kurva_log_branthet"):
                self.anvanda.add(pid)
            return self.utv.fjv_kurva["startvarde"]
        if self.utv.fjv_val != "egen":
            self.tabell("fjarrvarmebanor")
            return fjv_arsfaktor(self.fb.fjarrvarmebanor, self.utv.fjv_val, BASAR)
        self.anvanda.add("fjv.startvarde")
        return float(self.scen["fjarrvarme"]["startvarde"])

    def el(self, y: int) -> float:
        """Elens klimatfaktor, g CO2e/kWh: det valda startvärdet 2026 gånger index för den valda kurvan."""
        return self._el * self.mc("el") * self.utv.index(self.utv.el_rad(), y)

    def fjv(self, y: int) -> float:
        """Fjärrvärmens klimatfaktor, g CO2e/kWh: vald banas startvärde gånger dess årsindex."""
        return self._fjv * self.mc("fjv") * self.utv.index("fjv", y)

    def index(self, faktor: str, y: int) -> float:
        """Index relativt 2026 för en emissionsfaktor (fliken Emissionsfaktorer över tid)."""
        return self.utv.index(faktor, y)

    # ---------- resultat ----------
    def add(self, kategori: str, delpost: str, modul: str, y: int, t: float, yta: str | None = None):
        """Ett resultat för år y. Med yta (id för en yta i Karta & områden) räknas det också till ytans resultat."""
        if t and self.ar[0] <= y <= self.ar[-1]:
            self.rader.append({"ar": int(y), "kategori": kategori, "delpost": delpost, "modul": modul, "t": float(t)})
            if yta is not None:
                self.per_yta.append({"yta": str(yta), "ar": int(y), "kategori": kategori, "delpost": delpost, "t": float(t)})

    def add_utanfor(self, delpost: str, modul: str, y: int, t: float):
        if t and self.ar[0] <= y <= self.ar[-1]:
            self.utanfor.append({"ar": int(y), "delpost": delpost, "modul": modul, "t": float(t)})

    def steg(self, modul: str, rubrik: str, varde, enhet: str = "", kommentar: str = ""):
        self.spar.append({"modul": modul, "rubrik": rubrik, "varde": varde, "enhet": enhet, "kommentar": kommentar})
