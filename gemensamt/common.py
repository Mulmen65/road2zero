"""Gemensamt för gränssnittet: sessionstillstånd, tabellredigering, format och sidopanel."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from road2zero import __version__
from road2zero.engine import Resultat, berakna
from road2zero.factlib import Faktabibliotek, ladda
from road2zero.konstanter import KATEGORI_NAMN, NIVA_NAMN
from road2zero.excel_indata import fran_excel, till_excel
from road2zero.excel_mall import ar_mall, lasa_mall, ovanpa
from road2zero.scenario import fran_json, standardprojekt, till_json, tomt

LOGO = (Path(__file__).parent / "logo.svg").read_text(encoding="utf-8")
ss = st.session_state


# ---------- format ----------
def fmt(x, d: int = 0) -> str:
    """Svenskt talformat: mellanslag som tusentalsavgränsare och decimalkomma."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "–"
    s = f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    return s.replace("-", "−") if s.startswith("-") else s


def fb() -> Faktabibliotek:
    return ladda()


# ---------- tillstånd ----------
def init():
    ss["_senare"] = []
    if "scen" not in ss:
        ss.scen = standardprojekt(fb())
        ss.v = 0


def senare(fn):
    """Reserverar en plats på sidan som fylls när alla indata är lästa och resultatet är beräknat.
    Då visar tabeller och diagram i indataflikarna alltid aktuella värden, även när indata ändras i en annan flik."""
    ss.setdefault("_senare", []).append((st.container(), fn))


def kor_senare(res):
    for plats, fn in ss.pop("_senare", []):
        with plats:
            fn(res)


def ny_version():
    """Ny nyckeluppsättning för alla fält, så att de läser om värdena ur scenariot."""
    ss.v = ss.get("v", 0) + 1
    if "versioner" in ss and ss.get("aktiv") in ss.versioner:      # Road2Zero-CityScenario: eget nummerområde per scenario
        ss.versioner[ss.aktiv] = ss.v
    for k in [k for k in ss.keys() if str(k).startswith("bas_")]:
        del ss[k]


def ladda_indata(s: dict):
    ss.scen = s
    ny_version()


def k(namn: str) -> str:
    """Widgetnyckel som byts när nya indata läses in."""
    return f"{namn}__{ss.v}"


@st.cache_data(max_entries=30, show_spinner=False)
def _berakna(scen_json: str) -> Resultat:
    return berakna(json.loads(scen_json))


def resultat() -> Resultat:
    return _berakna(till_json(ss.scen))


def editor(namn: str, bygg, **kw) -> pd.DataFrame:
    """st.data_editor med stabil utgångstabell: utgångsläget sparas en gång per scenarioversion,
    och redigeringarna läggs ovanpå. Returnerar den redigerade tabellen."""
    nyckel = k(namn)
    bas = "bas_" + nyckel
    if bas not in ss:
        ss[bas] = bygg()
    return st.data_editor(ss[bas], key=nyckel, width="stretch", **kw)


def giltigt(v, alternativ: list, reserv=None, etikett=None):
    """Ett giltigt alternativ för ett val i st.radio eller st.selectbox.

    Streamlit sparar valet som etikettens text. Om etiketten eller alternativen har ändrats sedan sidan ritades (till exempel
    när ett scenario byter namn medan appen räknar) lämnar Streamlit tillbaka texten i stället för alternativet. Då mappas
    texten tillbaka via etiketten eller början av texten, annars används reserven eller första alternativet."""
    if v in alternativ:
        return v
    s = str(v)
    for a in alternativ:
        if (etikett and s == str(etikett(a))) or s.startswith(str(a)):
            return a
    return reserv if reserv in alternativ else (alternativ[0] if alternativ else None)


def kalla_text(ids: str) -> str:
    """Kortnamn med länk för en kommaseparerad lista med käll-id."""
    out = []
    for rid in str(ids).split(","):
        r = fb().referens(rid.strip())
        out.append(f"[{r['kortnamn']}]({r['url']})" if r.get("url") else r["kortnamn"])
    return ", ".join(out)


def kalla_kort(ids: str) -> str:
    return ", ".join(fb().referens(r.strip())["kortnamn"] for r in str(ids).split(",") if r.strip())


def param_info(pid: str) -> str:
    r = fb().param_rad(pid)
    return f"{r['status']} · {kalla_kort(r['kalla'])}"


def eget_param(pid: str) -> float:
    egna = ss.scen.get("parametrar", {})
    return float(egna[pid]) if pid in egna and egna[pid] not in (None, "") else fb().param(pid)


# ---------- visningsval som sparas med projektet ----------
def vald(namn: str, std):
    """Sparat visningsval (enhet, nivå, perspektiv, kryssrutor m.m.) eller standardvärdet.

    Valen ligger i ss.installningar, inte i widgetarnas egna nycklar, så att de finns kvar när man byter flik och kan sparas
    och läsas in med alla tre scenarierna. Widgetarna får nycklar med k(), så att de läser om valet efter en inläsning."""
    return ss.setdefault("installningar", {}).get(namn, std)


def minns(namn: str, v):
    """Sparar ett visningsval och returnerar det."""
    ss.setdefault("installningar", {})[namn] = v
    return v


def index_for(namn: str, alternativ: list, std) -> int:
    """Index för ett sparat val i en lista, annars för standardvärdet."""
    v = vald(namn, std)
    return alternativ.index(v) if v in alternativ else (alternativ.index(std) if std in alternativ else 0)


# ---------- sidopanel ----------
def sidopanel(res: Resultat):
    """Sidopanelen under menyn: resultat i korthet och filhantering."""
    sb = st.sidebar
    sb.divider()
    p = ss.scen["projekt"]
    nk = res.nyckeltal()
    b = res.budget
    sb.markdown("##### Resultat i korthet")
    for L in (1, 2, 3):
        sb.markdown(f"<div class='r2z-sb-rad'><span>{NIVA_NAMN[L]}</span><b>{fmt(nk['netto'][L])} t</b></div>", unsafe_allow_html=True)
    slut = b["slutar"].get(int(ss.scen["budget"]["niva"]))
    sb.markdown(f"<div class='r2z-sb-not'><b>{p['namn']}</b> · {p['kommun']} · {p['startar']}–{p['slutar']}<br>"
                f"{fmt(nk['bta'])} m² BTA · {fmt(nk['invanare_full'])} invånare vid full utbyggnad · "
                f"budgeten förbrukad {slut or 'inte under perioden'} på nivå {ss.scen['budget']['niva']}</div>", unsafe_allow_html=True)
    fel = [x for x in res.kontroller if x[0] == "fel"]
    varn = [x for x in res.kontroller if x[0] == "varning"]
    if fel:
        sb.markdown(f"<div class='r2z-sb-status fel'>{len(fel)} fel i indata. Se Indata.</div>", unsafe_allow_html=True)
    elif varn:
        sb.markdown(f"<div class='r2z-sb-status varning'>{len(varn)} varningar i indata. Se Indata.</div>", unsafe_allow_html=True)
    elif ss.scen.get("crb_import"):
        sb.caption("CRB-import. Kontrollera areor och schabloner under Indata.")
    else:
        sb.markdown("<div class='r2z-sb-status ok'>Indata är kompletta.</div>", unsafe_allow_html=True)

    sb.divider()
    sb.markdown("##### Indata")
    if ss.get("_meddelande"):
        sb.info(ss.pop("_meddelande"))
    c1, c2 = sb.columns(2)
    c1.download_button("Spara (JSON)", data=till_json(ss.scen).encode("utf-8"),
                       file_name=f"road2zero_{p['namn']}.json".replace(" ", "_"), mime="application/json", width="stretch")
    c2.download_button("Spara (Excel)", data=till_excel({"Plan": ss.scen}),
                       file_name=f"road2zero_{p['namn']}.xlsx".replace(" ", "_"),
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                       help="Arbetsbok med alla indata. Fyll i och öppna den här igen, eller i Road2Zero-CityScenario.")
    fil = sb.file_uploader("Öppna fil (CRB, JSON, Excel eller ritning)", type=["crb", "json", "xlsx", "dwg", "dxf"],
                           key=k("uppladdning"), help="Ritningar (DWG eller DXF): välj vilka lager som är planerade byggnader och ytor.")
    if fil is not None:
        try:
            if fil.name.lower().endswith((".crb", ".dwg", ".dxf")):
                ritn = not fil.name.lower().endswith(".crb")
                if ritn:
                    from .ui_ritning import forhandsgranska
                else:
                    from .ui_crb import forhandsgranska
                nytt = forhandsgranska(fil, "planen")
                if nytt is not None:
                    ladda_indata(nytt)
                    ss["_meddelande"] = ("Ritningen" if ritn else "CRB-filen") + " har lästs in. Importunderlaget finns under Indata."
                    st.rerun()
            else:
                if fil.name.lower().endswith(".xlsx") and ar_mall(fil.getvalue()) and ss.scen.get("crb_import"):
                    ra = lasa_mall(fil.getvalue(), fb())
                    s, varningar = ovanpa(ss.scen, next(iter(ra.values())), fb())
                    from . import kolkarta
                    kolkarta.uppdatera_bilmodell(s)
                    ladda_indata(s)
                    ss["_meddelande"] = "Excel-mallen har lagts ovanpå CRB-filen. " + " ".join(varningar)
                elif fil.name.lower().endswith(".xlsx"):
                    delar = fran_excel(fil.getvalue(), fb())
                    ladda_indata(next(iter(delar.values())))
                    if len(delar) > 1:
                        ss["_meddelande"] = f"Arbetsboken har {len(delar)} scenarier; det första ({next(iter(delar))}) lästes in."
                else:
                    ladda_indata(fran_json(fil.getvalue().decode("utf-8"), fb()))
                st.rerun()
        except Exception as e:  # noqa: BLE001
            sb.error(f"Filen kunde inte läsas: {e}")
    std = standardprojekt(fb())
    if sb.button("Ladda standardprojektet", width="stretch", help=f"{std['projekt']['namn']}: ersätter alla indata med standardprojektet"):
        ladda_indata(std); st.rerun()
    if sb.button("Börja om med tomt projekt", width="stretch", help="Tar bort alla indata och återställer alla schabloner"):
        ladda_indata(tomt(fb())); st.rerun()


def kategori_ordning(df: pd.DataFrame, kol: str = "kategori") -> pd.DataFrame:
    df[kol] = pd.Categorical(df[kol], categories=KATEGORI_NAMN, ordered=True)
    return df.sort_values(kol)


# Resultat i tre enheter: hela den exploaterade ytan, per invånare och per m² BTA (summa över perioden).
TRE_ENHETER = {"t": "t CO₂e, hela området", "inv": "t CO₂e per invånare", "inv_ar": "t CO₂e per invånare och år",
               "m2": "kg CO₂e per m² BTA"}
ENHET_KORT = {"t": "t", "inv": "t/inv.", "inv_ar": "t/inv. och år", "m2": "kg/m² BTA"}


def delare(res: Resultat, enhet: str) -> float | None:
    """Delare som räknar om t CO₂e till vald enhet: per invånare vid full utbyggnad, eller kg per m² BTA (t × 1000 / BTA).
    None när underlaget saknas (inga invånare eller ingen BTA)."""
    if enhet == "inv":
        n = max(res.invanare.values()) if res.invanare else 0.0
        return n or None
    if enhet == "inv_ar":                  # per invånare och år = summan delad med personår (invånare år för år)
        return res.personar() or None
    if enhet == "m2":
        bta = res.bta_totalt()
        return bta / 1000 if bta else None
    return 1.0


def delare_ar(res: Resultat, enhet: str, ar: int) -> float | None:
    """Delare för ett enskilt år: per invånare = det årets invånare (samma för inv och inv_ar), per m² = all BTA."""
    if enhet in ("inv", "inv_ar"):
        return res.invanare.get(ar, 0.0) or None
    return delare(res, enhet)


def i_enhet(res: Resultat, t: float, enhet: str) -> float | None:
    d = delare(res, enhet)
    return None if d is None else t / d


# Byggnad och Energi hör till bebyggelsen (bostäder, kontor, skolor) och redovisas per m² BTA, inte per invånare (0.25.0,
# användarens val): i enheterna per invånare och per person ingår de inte, så att områden med olika andel verksamheter kan jämföras.
BTA_KATEGORIER = ("Byggnad", "Energi")
PER_PERSON = {"inv", "inv_ar", "person"}
UTAN_BTA_TEXT = "Per invånare utan Byggnad och Energi; de redovisas per m² BTA."
NIVA_KORT = {1: "Nivå 1: det som byggs – byggnader, energi i drift, anläggning och mark (minus negativa utsläpp).",
             2: "Nivå 2: nivå 1 plus invånarnas mobilitet, flygresor, mat och övrig konsumtion.",
             3: "Nivå 3: nivå 2 plus offentlig sektor (offentliga investeringar)."}


def niva_forklaring() -> str:
    """Kort förklaring av de tre redovisningsnivåerna för en bildtext."""
    return " ".join(NIVA_KORT.values())


def utan_bta(enhet: str) -> bool:
    return enhet in PER_PERSON


def kategorier_i_enhet(kat, enhet: str) -> list[str]:
    """Kategorierna som visas i enheten: utan Byggnad och Energi per invånare och per person."""
    return [c for c in kat if not (utan_bta(enhet) and c in BTA_KATEGORIER)]


def bta_del(res: Resultat) -> float:
    """t CO₂e i Byggnad och Energi under perioden."""
    tot = res.totalt_per_kategori()
    return float(sum(tot.get(c, 0.0) for c in BTA_KATEGORIER))


def netto_i_enhet(res: Resultat, niva: int, enhet: str) -> float | None:
    """Netto för nivån i vald enhet; per invånare utan Byggnad och Energi."""
    t = res.netto(niva) - (bta_del(res) if utan_bta(enhet) else 0.0)
    return i_enhet(res, t, enhet)


def per_m2_bta(res: Resultat) -> dict[str, float | None]:
    """Byggnad och Energi i kg CO₂e per m² BTA (summa över perioden)."""
    tot = res.totalt_per_kategori()
    return {c: i_enhet(res, float(tot.get(c, 0.0)), "m2") for c in BTA_KATEGORIER}


def tre_enheter(res: Resultat, t: float) -> str:
    """'12 345 t · 1,6 t/inv. · 27 kg/m² BTA' för en summa i t CO₂e."""
    delar = [f"{fmt(t)} t"]
    v = i_enhet(res, t, "inv")
    delar.append(f"{fmt(v, 2)} t per invånare" if v is not None else "– per invånare")
    v = i_enhet(res, t, "m2")
    delar.append(f"{fmt(v)} kg per m² BTA" if v is not None else "– per m² BTA")
    return " · ".join(delar)
