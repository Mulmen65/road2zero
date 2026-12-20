"""Flygets klimatpåverkan på sidan Metod & källor: härledning, korskontroller, känslighet, jämförelser och vanliga frågor.

Alla tal räknas fram ur data/flyg_underlag.csv (road2zero/flygunderlag.py), så att texten följer underlaget.
"""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from road2zero import flygunderlag
from road2zero.omradesbudget import DATA

from .common import eget_param, fb, fmt, kalla_text, ss

HOGHOJD = "Höghöjdseffekt"


def _tabell(rubriker: list[str], rader: list[list[str]]) -> str:
    """Markdowntabell, så att källorna kan vara länkar. Tal och enhet hålls ihop på samma rad."""
    rader = [[re.sub(r"(?<=\d) (?=%|t\b)", "\u00a0", c) for c in r] for r in rader]
    return "\n".join(["| " + " | ".join(rubriker) + " |", "|" + "---|" * len(rubriker)] + ["| " + " | ".join(r) + " |" for r in rader])


def _kalla(ids: str) -> str:
    return kalla_text(",".join(i for i in ids.split(",") if i.strip() != "MODELLVAL")) + (" (antagande)" if "MODELLVAL" in ids else "")


def _flyg_i_kommunen() -> dict[str, float]:
    d = pd.read_csv(DATA / "budgetandelar.csv", sep=";").set_index("omrade")["flyg_kg"]
    return {o: float(x) for o, x in d.items()}


def visa(res):
    f = fb()
    v = {r["id"]: r for g in ("harledning", "kontroll", "osakerhet", "jamforelse", "hoghojd") for r in flygunderlag.rader(g, f)}
    h, std = flygunderlag.harled(f), f.param("flyg.per_inv")
    lag, hog = v["osak_lag"]["varde"], v["osak_hog"]["varde"]
    f_lag, _, f_hog = flygunderlag.faktorintervall(f)
    faktor, eget = eget_param("flyg.hoghojd_faktor"), float(ss.scen["flyg"]["per_inv"])

    st.markdown("#### Flygets klimatpåverkan: underlag och motivering")
    st.markdown(f"Standardvärdet är **{fmt(std, 2)} t CO₂e per invånare och år 2026**, med osäkerheten {fmt(lag, 2)}–{fmt(hog, 2)} t. "
                f"Av det är {fmt(std / f.param('flyg.hoghojd_faktor'), 2)} t koldioxid från bränslet och resten höghöjdseffekt. "
                "Värdet gäller den svenska befolkningens flygresor, inrikes och utrikes, även resor som startar i ett annat land.")
    if abs(eget - std) > 1e-9 or abs(faktor - f.param("flyg.hoghojd_faktor")) > 1e-9:
        st.info(f"Det här scenariot använder egna värden: {fmt(eget, 2)} t per invånare och höghöjdsfaktor {fmt(faktor, 2)}.")

    # ---------- härledning ----------
    st.markdown("##### Så är värdet framtaget")

    def pax(slag: str) -> str:
        return f"{fmt(v[f'pax_{slag}_2017']['varde'], 1)} → {fmt(v[f'pax_{slag}_2025']['varde'])} miljoner"

    ut_folk = (v["folk_2026"]["varde"] / v["folk_2017"]["varde"] - 1) * 100
    st.markdown(_tabell(["Steg", "Underlag", "Resultat", "Källa"], [
        ["1. Utsläpp per invånare 2017", f"{fmt(v['utslapp_2017']['varde'], 1)} Mt CO₂e ÷ {fmt(v['folk_2017']['varde'], 2)} miljoner invånare",
         f"{fmt(h['per_inv_2017'], 2)} t", _kalla("AKERMAN2022,SCB_FOLK2025")],
        ["2. Utrikes passagerare 2017–2025", f"{pax('utr')}, 2026 {fmt(v['tillv_utr_2026']['varde'], 1)} % fler", f"{fmt((h['resor_utr'] - 1) * 100)} % per invånare",
         _kalla("TRAFA_LUFT2017,TRAFA_LUFT2025,TS_LUFT2026,MODELLVAL")],
        ["3. Inrikes passagerare 2017–2025", f"{pax('inr')}, 2026 {fmt(-v['tillv_inr_2026']['varde'])} % färre", f"{fmt((h['resor_inr'] - 1) * 100)} % per invånare",
         _kalla("TRAFA_LUFT2017,TRAFA_LUFT2025,TS_LUFT2026,MODELLVAL")],
        ["4. Folkmängd 2017–2026", f"{fmt(v['folk_2017']['varde'], 2)} → {fmt(v['folk_2026']['varde'], 2)} miljoner", f"+{fmt(ut_folk, 1)} %, ingår i steg 2 och 3",
         _kalla("SCB_FOLK2025,SCB_BEF2026")],
        ["5. Effektivare flyg", f"−{fmt(v['effektivisering']['varde'], 1)} % per personkilometer och år i {flygunderlag.NIVAAR - flygunderlag.BASAR} år", f"{fmt((h['effekt'] - 1) * 100)} %",
         _kalla("KAMB2018,CHALMERS2024")],
        ["**6. Nivå 2026**", f"Utrikes {fmt(h['niva_utr'], 2)} t + inrikes {fmt(h['niva_inr'], 2)} t", f"**{fmt(h['co2e'], 3)} t, avrundat {fmt(std, 2)} t**", "Beräkning"],
    ]))
    st.caption(f"Andelen utrikes 2017 är {fmt(v['andel_utrikes']['varde'] * 100)} %. Reslängden och andelen svenskar bland passagerarna antas vara oförändrade sedan 2017. "
               "Beräkningen finns i `road2zero/flygunderlag.py` och ett test kontrollerar att den ger modellens standardvärde.")

    st.markdown("##### Korskontroller")
    st.markdown(_tabell(["Kontroll", "Beräkning", "Nivå", "Källa"],
                        [[r["namn"], r["text"], f"{fmt(r['varde'], 2)} t", _kalla(r["kalla"])] for r in flygunderlag.kontroller(f)]))
    st.caption("Båda kontrollerna utgår från 2017 års nivå men använder andra uppgifter om utvecklingen därefter. Båda ligger inom osäkerheten.")

    # ---------- känslighet ----------
    st.markdown("##### Vad höghöjdsfaktorn betyder för resultatet")
    d = res.lang[res.lang["kategori"] == "Flygresor"]
    bransle, flyg = float(d.loc[d["delpost"] != HOGHOJD, "t"].sum()), float(d["t"].sum())
    n3 = float(res.netto(3))
    rad = []
    for m in flygunderlag.rader("matt", f):
        t = bransle * m["varde"]
        andring = (t - flyg) / n3 * 100 if flyg and n3 > 0 else None
        rad.append([m["namn"], fmt(m["varde"], 1), f"{fmt(eget / faktor * m['varde'], 2)} t", f"{fmt(t)} t" if flyg else "–",
                    "–" if andring is None else "oförändrat" if abs(andring) < 0.05 else f"{'+' if andring > 0 else ''}{fmt(andring, 1)} %", m["kommentar"]])
    st.markdown(_tabell(["Klimatmått", "Faktor", "Per invånare 2026", "Flyg i ditt scenario", "Ändring av nivå 3", "Vad måttet visar"], rad))
    st.caption(f"Faktorerna kommer från tabell 5 i Lee m.fl. 2021. Osäkerheten i höghöjdseffekten motsvarar faktor {fmt(f_lag, 1)}–{fmt(f_hog, 1)} med GWP100, "
               "om 5–95 %-intervallet för strålningsdrivningen förs över proportionellt (en förenkling som inte görs i artikeln).")

    # ---------- jämförelse ----------
    st.markdown("##### Jämförelse med Europa och världen")
    h17 = h["per_inv_2017"]
    rad = [["Modellens standardvärde, Sverige 2026", f"{fmt(std / f.param('flyg.hoghojd_faktor'), 2)}", f"{fmt(std, 2)}", "Se ovan"]]
    for r in flygunderlag.rader("jamforelse", f):
        med = h17 if r["id"] == "j_se_2017" else r["varde"] * v["h_utrikes"]["varde"]
        rad.append([r["namn"], fmt(r["varde"], 2), fmt(med, 2), _kalla(r["kalla"])])
    st.markdown(_tabell(["Område och mått", "Utan höghöjdseffekt (t CO₂)", "Med höghöjdseffekt (t CO₂e)", "Källa"], rad))
    st.caption("Ton per person och år. Befolkningens resor och avgående flyg är olika mått och ska inte jämföras rad mot rad: avgående flyg räknar utländska besökare "
               "men inte svenskars resor från Kastrup eller efter byte utomlands.")

    _fragor(f, v, h, std, f_lag, f_hog)


def _fragor(f, v: dict, h: dict, std: float, f_lag: float, f_hog: float):
    kom = _flyg_i_kommunen()
    kvot = kom["Malmö"] / kom["Sverige"]
    wtt = v["bransleproduktion"]["varde"]
    st.markdown("##### Vanliga frågor och invändningar")
    for fraga, svar in [
        ("Varför inte 1,1 ton per person, som ofta citeras?",
         f"Talet gäller 2017 och bygger på höghöjdsfaktorn 1,9 ({_kalla('KAMB2018')}). Med den uppdaterade faktorn 1,7 blev utsläppen "
         f"{fmt(v['utslapp_2017']['varde'], 1)} Mt, vilket är {fmt(h['per_inv_2017'], 2)} t per invånare ({_kalla('AKERMAN2022')}). Sedan dess flyger svenskarna mindre "
         f"per person och flyget har blivit effektivare. Det ger {fmt(std, 2)} t 2026. Åkerman m.fl. anger också 1,1 t i texten, men det stämmer inte med deras egen "
         "tabell (905 kg) eller med 8,7 Mt delat på folkmängden."),
        ("Varför räknas höghöjdseffekten in, när den är osäker?",
         f"Flyget värmer genom kondensstrimmor, cirrusmoln och kväveoxider utöver koldioxiden. De stod för 66 % av flygets samlade strålningsdrivning 2018, "
         f"men intervallet är brett: {fmt(v['erf_icke_lag']['varde'])}–{fmt(v['erf_icke_hog']['varde'])} mW/m² runt {fmt(v['erf_icke']['varde'], 1)} ({_kalla('LEE2021')}). "
         "Att utelämna effekten vore att sätta den till noll, och noll ligger utanför intervallet. Modellen redovisar den som egen delpost, så att den kan väljas bort under Resultat."),
        ("Varför faktor 1,7 och inte 3?",
         f"Faktor 3 (GWP*) beskriver hur snabbt flyget värmer just nu, när trafiken har vuxit. Kvoten ändras kraftigt om tillväxten ändras ({_kalla('LEE2021')}). "
         f"Megill m.fl. avråder från att ersätta GWP med GWP* i flygpolitiken ({_kalla('MEGILL2024')}). Resten av modellen räknar med GWP100, och då är 1,7 det värde som går att "
         f"lägga ihop med övriga kategorier. Chalmers använder samma faktor ({_kalla('CHALMERS2024')})."),
        ("Borde faktorn vara lägre med ny forskning?",
         f"Det finns tecken på det. Johansson m.fl. värderar kondensstrimmornas skada till 0,075–0,57 av koldioxidens, men räknar inte med kväveoxider ({_kalla('JOHANSSON2025')}). "
         f"Teoh m.fl. finner att kondensstrimmornas strålningsdrivning var 17–23 % lägre 2023–2025 än 2019 ({_kalla('TEOH2026')}), men det är en preprint som inte är fackgranskad. "
         f"Modellen behåller 1,7, med intervallet {fmt(f_lag, 1)}–{fmt(f_hog, 1)}, tills det finns en ny samlad bedömning. Faktorn kan ändras under Antaganden & scenario."),
        ("Varför räknas befolkningens resor och inte flyget från svenska flygplatser?",
         f"Modellen räknar invånarnas klimatavtryck. Metoden följer svenskarnas hela resor, även via Kastrup och efter byten utomlands ({_kalla('LARSSON2018,KAMB2018')}). "
         f"Avgångar från svenska flygplatser ger {fmt(v['j_se_avg']['varde'], 2)} t CO₂ per person, ett lägre tal som blandar svenskar och utländska besökare."),
        ("Är värdet aktuellt?",
         f"Ja, det är framräknat till 2026 med statistik till och med 2025. Utrikesresandet ökade 3 % under 2025 ({_kalla('TRAFA_LUFT2025')}). Bränslet som tankades för utrikesflyg "
         f"2025 motsvarade 1,9 Mt CO₂e, {fmt(v['nv_minskning']['varde'])} % mindre än 2019 ({_kalla('NV_UTRIKESFLYG2025')}). Den senaste fullständiga beräkningen av befolkningens resor "
         "är dock från 2017, så värdet är en framskrivning och inte en mätning."),
        ("Gäller riksvärdet för min kommun?",
         f"Det är ett riksgenomsnitt. I Konsumtionskompassen flyger Malmöborna {fmt((kvot - 1) * 100)} % mer än rikssnittet ({_kalla('KK2022')}). Samma skillnad skulle ge "
         f"{fmt(std * kvot, 2)} t per invånare. Passagerarstatistiken täcker inte svenskar som reser från Kastrup, vilket är viktigast i södra Sverige. Värdet kan ändras under Indata."),
        ("Ingår flygbränslets produktion?",
         f"Nej. Den skulle öka koldioxiddelen med {fmt(wtt)} % ({_kalla('CHALMERS2024')}), det vill säga {fmt(h['co2'] * wtt / 100, 2)} t per invånare och år. "
         "För bilarna räknar modellen med bränslets produktion, så flyget är i den delen något underskattat."),
        ("Kan en plan påverka flyget?",
         "Knappt. Värdet per invånare är detsamma i alla planer, så flyget följer antalet invånare och skiljer inte planer åt per person. Det ingår från nivå 2 för att visa "
         "hela klimatavtrycket mot klimatbudgeten. Nivå 1, som planen styr, innehåller inget flyg."),
        ("Vad antas om framtiden?",
         f"Antalet resor per invånare hålls oförändrat. EU:s krav på hållbart flygbränsle (6 % 2030, 70 % 2050) minskar koldioxiden ({_kalla('REFUELEU2023')}) med en antagen "
         f"livscykelminskning på 70 %, och bränsleeffektiviteten förbättras med 1,5 % per år ({_kalla('IATA_EFF2024')}). Höghöjdseffekten minskar bara med effektiviteten."),
        ("Vad döljer medelvärdet?",
         f"Flygandet är mycket ojämnt fördelat. Globalt flög högst 11 % av befolkningen 2018, och omkring 1 % orsakade ungefär hälften av utsläppen ({_kalla('GOSSLING2020')}). "
         "Värdet säger vad ett helt område orsakar i snitt, inte vad en enskild person gör."),
    ]:
        with st.expander(fraga, expanded=False):
            st.markdown(svar)
    st.markdown("**Det här bör man känna till när resultatet används**\n"
                f"- År före 2026 använder 2026 års nivå. Flyget i stadsdelar som byggdes tidigare underskattas därför; 2017 var nivån {fmt(h['per_inv_2017'], 2)} t.\n"
                "- Äldre sparade projekt behåller det värde de sparades med. Jämför med standardvärdet under Indata.\n"
                f"- Flygets andel av klimatbudgeten kommer från Konsumtionskompassen 2022, som räknar med en höghöjdseffekt på nära två gånger koldioxiden ({_kalla('KK_METOD2022')}).")
