"""Förhandsgranska en CRB-fil innan det valda scenariot ersätts."""
import hashlib

import pandas as pd
import streamlit as st

from road2zero import crb
from road2zero.konstanter import ANLAGGNINGSTYPER, BYGGNADSTYPER, STANDARD_VIRKESPRODUKT, STOMMAR, TRASTOMMAR, VIRKESPRODUKTER

from . import kolkarta
from .common import fb, fmt, k


def forhandsgranska(fil, mal, d=None, underlag=False):
    """Förhandsgranska en CRB-fil, eller med d en ritning som redan gjorts om till samma format (`ritning.till_crb`).
    underlag=True visar om kolkartan räcker för förändrad markanvändning (CityScenario, 0.45.0)."""
    data = fil.getvalue()
    prefix = k(("ritn_" if d is not None else "crb_") + mal + "_" + hashlib.sha256(data).hexdigest()[:16])
    if d is None:
        d = crb.las(data)
    sb = st.sidebar
    sb.markdown("#### Import från Klimatanalys" if d.get("app_version") != "ritning" else "#### Ytor att importera")
    sb.write(d["project"].get("name") or fil.name)
    sb.caption(f"Importen ersätter {mal} med ett nytt projekt. Övriga moduler får Road2Zeros standardvärden. "
               "Kontrollera sedan hushåll, energi, mobilitet och markövergångar under Indata.")
    filer = d["data_files"]
    lager = sb.multiselect("Datalager att räkna med", range(len(filer)),
                           default=[i for i, f in enumerate(filer) if f.get("is_active", True)],
                           format_func=lambda i: f"{i + 1}. {filer[i].get('name') or 'Datalager'}",
                           key=prefix + "lager", help="Välj en planvariant om flera lager beskriver samma yta.")
    if len(lager) > 1:
        sb.warning(f"{len(lager)} datalager är valda och deras byggnader och ytor läggs ihop. Beskriver lagren varianter av samma "
                   "plan (till exempel olika stommar) blir BTA:n för stor: välj då ett lager per scenario. Kartan och markkolet "
                   "räknar varje ruta en gång.")
    kommuner = fb().kommuner["kommun"].tolist()
    kommun = sb.selectbox("Kommun för scenariot", kommuner, index=kommuner.index("Annan kommun"), key=prefix + "kommun")
    sb.caption("Objekt utan byggår fördelas jämnt över följande period. Anger filen ett enda år används det året.")
    col1, col2 = sb.columns(2)
    a = col1.number_input("Första år", 1990, 2150, 2027, key=prefix + "start")
    b = col2.number_input("Sista år", 1990, 2150, 2027, key=prefix + "slut")
    geometrier = []
    rader, bort = crb.grupper(d, lager, a, b, geometrier)
    kol = kolkarta.berika(rader, geometrier) if geometrier else None
    if kol and kol["ha"]:
        sb.caption(f"Kolet i marken under ytorna (10 m-rutor): {fmt(kol['ha'], 1)} ha, markkol {fmt(kol['soc_t'])} t C, "
                   f"förna och död ved {fmt(kol['dom_t'])} t C, biomassa {fmt(kol['bio_t'])} t C. Förlusten räknas under "
                   "Förändrad markanvändning.")
    elif geometrier:
        sb.caption("Ytorna ligger utanför kartunderlaget för kolet i marken. Ange markövergångar under Förändrad markanvändning.")
    if underlag and geometrier and kolkarta.nagot_utdrag():
        sm = kolkarta.tackning_summa(kolkarta.tackning([(i, g) for i, _, g in geometrier]))
        (sb.info if sm["omdome"] == "Ja" else sb.warning)(
            f"Underlag för förändrad markanvändning: {sm['omdome']} ({round(100 * sm['andel'])} % av de valda objektens yta "
            f"inom kolkartan{', ' + sm['utdrag'] if sm['utdrag'] else ''}). {sm['anmarkning']}")
    elif underlag and not geometrier:
        sb.warning("Underlag för förändrad markanvändning: Nej. De valda objekten saknar karta (geometri), så kolet i marken "
                   "kan inte räknas ur kolkartan. Ange markövergångar under Indata → Förändrad markanvändning.")
    if bort:
        sb.write("Objekt utanför importen", bort)
    for klass, titel, typer in [("byggnad", "Byggnader", {t: v[0] for t, v in BYGGNADSTYPER.items()}),
                                ("anläggning", "Anläggningsytor", ANLAGGNINGSTYPER)]:
        grupp = [r for r in rader if r["klass"] == klass]
        if not grupp:
            continue
        etikett = "BTA" if klass == "byggnad" else "yta"
        with sb.expander(f"{titel} · {sum(r['antal'] for r in grupp)} objekt"):
            for r in grupp:
                id_ = prefix + str((klass, r["grupp"], r["material"], r["start"], r["slut"], tuple(lager)))
                st.write(f"{r['grupp']} · {r['antal']} objekt · {fmt(r['mangd'])} m² {etikett} · {r['start']}–{r['slut']}")
                val = {"": "Utelämna", **typer}
                r["typ"] = st.selectbox("Typ i Road2Zero", list(val), index=list(val).index(r["typ"]),
                                        format_func=val.get, key=id_ + "typ")
                if klass == "byggnad":
                    r["stomme"] = st.selectbox("Stomme", list(STOMMAR), index=list(STOMMAR).index(r["stomme"]),
                                               format_func=STOMMAR.get, key=id_ + "stomme",
                                               help=f"CRB-material: {r['material'] or 'saknas'}. Generisk motsvarar Betong BAU.")
                if klass == "byggnad" and r["stomme"] in TRASTOMMAR:
                    produkt = STANDARD_VIRKESPRODUKT[r["stomme"]]
                    v, f = fb().param("bygg.virke_m3_m2"), fb().param(VIRKESPRODUKTER[produkt])
                    m2 = r["mangd"] + r.get("tillagg", 0)
                    st.caption(f"Kolinlagring i trästommen: −{fmt(v * f, 1)} kg CO2/m² BTA, −{fmt(v * f * m2 / 1000)} t CO2 "
                               f"({produkt.lower()}, {fmt(v, 2)} m³ virke/m² BTA). Redovisas som negativt utsläpp, även med filens "
                               "byggpåverkan; ändras under Byggnader.")
                if klass == "byggnad" and any(r.get(x) is not None for x in crb.NYCKELTAL):
                    delar = []
                    if r.get("bygg_kg_m2") is not None:
                        delar.append(f"byggpåverkan {fmt(r['bygg_kg_m2'], 1)} kg CO2e/m² BTA")
                    if r.get("fjv_kwh_m2") is not None or r.get("el_kwh_m2") is not None:
                        delar.append(f"fjärrvärme {fmt(r.get('fjv_kwh_m2') or 0, 1)} och el {fmt(r.get('el_kwh_m2') or 0, 1)} kWh/m² BTA och år")
                    st.caption("Filens nyckeltal: " + ", ".join(delar) + ".")
                if r["saknas"]:
                    st.caption(f"{r['saknas']} objekt saknar giltig {etikett}. Ange deras sammanlagda area för att inkludera dem.")
                    if r["bya_utan_bta"]:
                        st.caption(f"Registrerad byggnadsarea för dessa objekt: {fmt(r['bya_utan_bta'])} m² BYA.")
                    r["tillagg"] = st.number_input(f"Kompletterande {etikett} (m²)", min_value=0., key=id_ + "extra")
        total = sum(r["mangd"] + r.get("tillagg", 0) for r in grupp if r["typ"])
        sb.write(f"{fmt(total)} m² {etikett} valda för import.")
    saknas = sum(r["saknas"] for r in rader if r["typ"] and not r.get("tillagg"))
    utelamnas = sum(r["antal"] for r in rader if not r["typ"]) + sum(bort.values())
    if saknas or utelamnas:
        sb.warning(f"{saknas} objekt i valda grupper saknar area. {utelamnas} objekt har utelämnats genom klass- eller statusval.")
    finns_nt = any(r.get(x) is not None for r in rader if r["klass"] == "byggnad" for x in crb.NYCKELTAL)
    nt = finns_nt and sb.checkbox(
        "Använd filens byggpåverkan och energi per m² BTA", value=True, key=prefix + "nyckeltal",
        help="Filen anger byggpåverkan (kg CO2e/m² BTA) och köpt fjärrvärme och el (kWh/m² BTA och år) per byggnadstyp. "
             "De läggs in som egna värden på andelarna under Byggnader. Utan bock används modellens schabloner.")
    lage = kol is not None and sb.checkbox(
        "Bilar och körsträcka efter läget", value=True, key=prefix + "lage",
        help="Bilar per hushåll ur täthet och avstånd till Malmö C och körsträcka per bil skattad per DeSO (metoderna Täthet och "
             "läge och Skattad per DeSO under Mobilitet). Utan bock används kommunens värden.")
    if sb.button(f"Importera till {mal}", key=prefix + "import"):
        s = crb.skapa(d, rader, bort, kommun, lager, fb(), geometrier, nyckeltal=bool(nt))
        s["crb_import"]["fil"] = fil.name
        mob = kolkarta.mobilitet_fran_lage(s) if lage else None
        if mob:
            s["mobilitet"].update({x: v for x, v in mob.items() if x not in ("tathet", "dist_km")})
        return s
    return None


def protokoll(s):
    prot = s.get("crb_import")
    if not prot:
        return
    with st.expander("Importunderlag från CRB"):
        st.write("Datalager: " + ", ".join(prot["lager"]))
        st.caption("Värden och typval vid importen. Senare ändringar görs i respektive indatamodul. "
                   "BYA används aldrig som BTA. Markövergångar kräver uppgifter om tidigare markanvändning.")
        df = pd.DataFrame(prot["grupper"]).rename(columns={
            "klass": "Objektklass", "grupp": "Källgrupp", "typ": "Vald typ", "material": "Material i filen",
            "stomme": "Vald stomme", "start": "Första år", "slut": "Sista år", "antal": "Antal",
            "mangd": "BTA eller yta i filen (m²)", "saknas": "Utan giltig area", "tillagg": "Tillagd area (m²)",
            "bya_utan_bta": "Känd BYA för byggnader utan BTA (m²)",
            "bygg_kg_m2": "Byggpåverkan i filen (kg CO2e/m² BTA)", "fjv_kwh_m2": "Fjärrvärme i filen (kWh/m² BTA, år)",
            "el_kwh_m2": "El i filen (kWh/m² BTA, år)"})
        st.dataframe(df, hide_index=True)
        if prot.get("undantagna"):
            st.write("Undantagna objekt", prot["undantagna"])
