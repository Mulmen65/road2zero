# Road2Zero – instruktioner för Claude

Road2Zero är en familj av evidensbaserade klimatmodeller för staden. Alla har samma huvudnamn, logotyp, mörkgröna meny och
förklaringssidor (Karta & områden, Så räknas resultatet, Antaganden & scenario, Trafik & geodata, Metod & källor).
Användaren är klimatforskare och skriver svenska; svara och skriv all text i gränssnitten på svenska.

| Modell | Huvudfil | Vad den gör |
|---|---|---|
| Road2Zero-OP | `op/streamlit_app.py` | Hela staden per DeSO enligt översiktsplanen, med karta (OpenStreetMap). Projekt per stad i `op/projekt/`; först Malmö_ÖP. |
| Road2Zero-Plan | `plan/streamlit_app.py` | En plan (t.ex. Jägersro): tio klimatkategorier år för år mot en koldioxidbudget, med karta. |
| Road2Zero-CityScenario | `cityscenario/streamlit_app.py` | Tre scenarier (samma eller olika stadsdelar) mot varandra, indata från JSON eller Excel. |

Repot är `Mulmen65/road2zero`. Alla tre apparna publiceras från samma repo på Streamlit Community Cloud med var sin huvudfil.
`streamlit_app.py` i roten kör Road2Zero-Plan, så att äldre publiceringar fortsätter att fungera.

## Kör och testa

```bash
pip install -r requirements.txt
python -m pytest -q                                              # alla Python-tester, även op/tests; ska vara grönt före commit
node op/tests/test_model.js                                      # beräkningstester för Road2Zero-OP
node op/tests/test_resultat.js                                   # resultatvyn och klimatbudgeten i Road2Zero-OP
python -m streamlit run plan/streamlit_app.py --server.port 8501
python -m streamlit run cityscenario/streamlit_app.py --server.port 8502
python -m streamlit run op/streamlit_app.py --server.port 8503
python verktyg/las_tabell_a.py                                   # läser underlag/tabell_a_utokad.xlsx till faktabiblioteket
python verktyg/jagersro.py                                       # bygger standardprojektet ur underlag/jagersro_*
python verktyg/bygg_malmofall.py                                 # bygger fall/ (Västra hamnen, Varvsstaden, Jägersro SMT)
python verktyg/bygg_exempel.py                                   # bygger exempel/ (CRB och Excel-mall per exempel); Gävle kräver pyshp
python verktyg/hamta_vagvis.py sökväg/vagvis_data.json           # DeSO-underlag ur Vägvis till gemensamt/data/vagvis_deso.json
python verktyg/hamta_kolkarta.py sökväg/Malmo_kolkarta             # Malmöutdraget av kolkartan till gemensamt/data/kolkarta/
```

Efter en ändring i gränssnittet: starta appen, öppna den i webbläsaren och titta på sidan du ändrat. Testerna fångar inte layoutfel.
Streamlit läser inte om moduler utanför appens mapp (`gemensamt/`, `road2zero/`) när de ändras: starta om servern.

## Struktur

- `road2zero/` – beräkningsmotorn för Plan och CityScenario. Beroende av Streamlit får inte införas här.
  - `engine.py` – `berakna(indata) -> Resultat`.
  - `scenario.py` – indatamodell, standardvärden (`tomt()`), validering, JSON och migrering av äldre sparade filer.
  - `ritning.py` – import av ritningar (0.31.0, ihopslagen som 0.33.0): DWG översätts till DXF (inbyggd statisk LibreDWG `dwg2dxf` i `bin/` för Linux,
    annars `dwg2dxf`/ODA File Converter på datorn eller `R2Z_DWG2DXF`), ezdxf läser slutna ytor per lager, koordinatsystemet läses ur
    ritningens text (SWEREF 99 TM/lokala zoner, RT 90). Användaren väljer lager för planerade byggnader (BTA = yta × våningar,
    förval `ritning.vaningar`) och anläggningsytor; `till_crb()` ger CRB-formatet och resten går genom CRB-importen (`gemensamt/ui_ritning.py`).
  - `excel_indata.py` – indata som Excel (`till_excel`, `fran_excel`) för ett eller flera scenarier.
  - `excel_mall.py` – Excel-mallen för indata (0.32.0, användarens önskan): ett blad per indataflik, en kolumn per scenario,
    rullistor (dolt blad `_listor`), en rad per andel i listbladen. `fran_excel()` känner igen mallen. Nya indatafält ska
    läggas in i `_vardeblad()` eller `LISTBLAD` (0.43.0, användarens krav: alla indata utom CRB-filens och kolkartans ska gå att
    ange i mallen; `tests/test_excel_alla_indata.py` kontrollerar det: lägg in ett nytt fält med ett ändrat värde i testets scenario). Har scenariot en CRB-fil (`crb_import`, filnamnet i `crb_import.fil`) läggs mallen
    ovanpå med `ovanpa()` (användarens val: CRB ger kartan, Excel styr indata; ifyllda celler går före, tomma behåller CRB-värdet).
  - `jamforelse.py` – rättvis jämförelse (CityScenario och `verktyg/jamfor_stadsdelar.py`).
  - `flygunderlag.py` – härledning och korskontroller för flygets värde per invånare (`data/flyg_underlag.csv`).
  - `osakerhet.py` – osäkerhets- och väsentlighetsanalys (0.44.0): Monte Carlo med latinsk hyperkub över `data/osakerhet.csv`
    (faktorer och banor), motorn läser `scen["_mc"]` (`Kontext.p()`/`mc()`, `Utveckling.index()`), väsentlighet med SRC², en i taget
    och delposternas andel. Nya emissionsfaktorer ska få en rad i `osakerhet.csv` och, om de inte är en parameter, en `k.mc()`-punkt.
  - `utveckling.py` – index per emissionsfaktor och år. `algoritmer.py` – formler och text på sidan Så räknas resultatet.
  - `modules/` – en modul per indatamodul och klimatbudget. `data/` – faktabiblioteket (CSV med `;`, JSON), kolumnen `kalla`
    med id i `referenser.csv`.
- `gemensamt/` – gränssnitt som Plan och CityScenario delar.
  - `varumarke.py` – logotyp (`logo.svg`), färger, mörkgrön meny (`meny()`), sidrubriker, kort och steg.
  - `forklaring.py` – sidorna Karta & områden, Så räknas resultatet, Antaganden & scenario, Trafik & geodata, Metod & källor.
  - `karta.py` – karta med DeSO och OpenStreetMap (Leaflet i `leaflet/`, st.components.v2; klick på en DeSO skickas till Python).
  - `geodata.py` – DeSO-underlaget i `data/vagvis_deso.json` (hushåll, invånare, bilar, körsträcka, polygoner) utan Streamlit.
  - `common.py` – `fmt()` (svenskt talformat), `editor()`, `senare()`, `ny_version()`, `giltigt()` och sidopanelen.
  - `ui_*.py` – indata, resultat (urval av nivå och kategorier), emissionsfaktorer över tid, faktorer, beräkningar, referenser.
- `plan/streamlit_app.py` – Road2Zero-Plan. Menyn: Översikt, Indata, Resultat och förklaringssidorna.
- `cityscenario/` – Road2Zero-CityScenario: `streamlit_app.py`, `scenarier.py` (ss.scen pekar på scenariot som ändras, eget
  nummerområde för ss.v per scenario), `ui_jamforelse.py` (Jämförelse och Rättvis jämförelse), `ui_osakerhet.py` (fliken Osäkerhet),
  `filer.py` (inlästa filer, 0.45.0).
- `exempel/` – färdiga exempel (0.45.0): per exempel en CRB-fil med ytor, en Excel-mall för A–C och en README, listade i
  `exempel/exempel.json`; byggda av `verktyg/bygg_exempel.py` (ändra skriptet, inte filerna). `gemensamt/exempel.py` läser in dem.
- `op/` – Road2Zero-OP (från MalmoOP 1.2): `app/` (HTML, JavaScript och CSS; beräkningen i `model.js`), `projekt/<id>/` med
  `projekt.json` och `data/`, `tools/` (bygger underlaget; välj projekt med miljövariabeln `R2Z_OP_PROJEKT`), `tests/`.
- `fall/` – fall för `verktyg/jamfor_stadsdelar.py` och testerna (visas inte i appen sedan 0.22.3), byggda av `verktyg/bygg_malmofall.py`. Ändra skriptet, inte JSON-filerna.
- `verktyg/` – skript som bygger data. `underlag/` – källfiler som skripten läser; visas aldrig i gränssnittet.
- `tests/test_motor.py` – regressionstester, källkonsistens, Excel, geodata och test för rent gränssnitt.

## Grundregler

1. **Inga siffror i beräkningskoden.** Alla faktorer ligger i `road2zero/data/` med källa. Ny källa läggs in i `referenser.csv`.
   Värden utan extern källa får källan `MODELLVAL` och statusen Modellval eller Antagande.
2. **Rent gränssnitt.** Gränssnittet, faktabiblioteket och koden får inte hänvisa till internt eller tidigare bilagt underlag
   (Klimatanalys 3.0, Jägersro-modellen, Oceanhamnen, QA-underlag). Hänvisa till de publicerade källorna. Vägvis är en publicerad,
   kopplad modell (github.com/Mulmen65/vagvisa) och får nämnas. `test_rent_granssnitt` kontrollerar `gemensamt/`, `plan/`,
   `cityscenario/`, `road2zero/` och rotens startfil. Undantag: standardprojektets JSON-fil, `fall/`, skriptet som bygger fallen,
   DeSO-underlaget, `op/`, `exempel/` och `verktyg/bygg_exempel.py` får namnge verkliga platser (exemplens namn visas ur
   `exempel.json`, inte ur koden).
3. **Startläge:** Road2Zero-Plan startar med standardprojektet (`scenario.standardprojekt()`, Jägersro, Svensk Travsports del).
   CityScenario startar med tre tomma scenarier; filer läses in per scenario (0.22.3: inga färdiga fall i appen). `scenario.exempel()` används bara av testerna.
4. **Allt indata som påverkar resultatet har ett förifyllt värde med källa** som användaren kan ändra.
5. **Svenskt talformat** i gränssnittet: mellanslag som tusentalsavgränsare och decimalkomma (`fmt()`).
   Källor skrivs med `kalla_text()` i Markdown och med `kalla_html()` inne i html-block (steg, kort, notiser), där Markdown inte tolkas.
6. **Sidor som visar resultat** ritar dem med `senare()`, så att de fylls efter att sidans indata lästs och resultatet beräknats.
   Appen ritar en sida per körning: sidans indata, sedan `resultat()`, `kor_senare(res)` och sidopanelen.
7. **Diagram**: den dova färgskalan i `road2zero/konstanter.py` (kategorier) och `gemensamt/diagram.py` (layout och övriga linjer);
   aldrig två y-axlar. Scenariofärgerna A, B och C står i `cityscenario/scenarier.py`. Förklaringen ligger längst ned i figuren
   (`diagram.FORKLARING`, yref container, 0.36.2), aldrig med negativt y mot ritytan: då täcker den axelns tal på vissa skärmbredder.
   0.30.0 (användarens val, ännu dovare än 0.29.0): dämpad jordfärgsskala, OKLCH L 0,42–0,74 och C 0,065–0,085 (inte pasteller),
   ljusheten växlar mellan grannar; kontrollerad för färgblindhet (intilliggande ΔE ≥ 8, normalt seende ≥ 15);
   scenarierna A skifferblå `#335578`, B sandockra `#c89b69`, C gråturkos `#518a7b`.
8. **Sparade indata** ska fortsätta gå att öppna, som JSON och som Excel. Ändras datamodellen: lägg migrering i
   `scenario.fran_json()` (Excel går via den) och ett test.
9. **Val i st.radio och st.selectbox:** Streamlit sparar valet som etikettens text. Etiketter som kan ändras (namn, parametervärden)
   ska inte användas som `format_func`; använd fasta etiketter och kör värdet genom `common.giltigt()`. Menyn har fasta etiketter.
10. **Byte av sida eller scenario** anropar `ny_version()`, så att alla fält läser om sina värden ur indata.
11. **Samma utseende i alla tre:** logotyp, färger och menyns förklaringssidor ändras i `gemensamt/varumarke.py` och i
    `op/app/shell.html` och `op/app/malmoop.css` samtidigt. Undantag (0.22.0, användarens val): CityScenario har rubriken och flikarna överst
    (`varumarke.flikar()`, rubrik med logotyp och modellversion) och resultat i korthet (`sammanfattning()`) som Malmö kolkarta;
    Plan har kvar menyn i sidopanelen (`varumarke.meny()`). Sidopanelen i CityScenario har en rad per scenario (A, B, C): namn (0.29.0, `scenarier.byt_namn()`, går att ändra även för importerade filer), spara som JSON eller Excel, töm och en filruta.
    0.30.0 (användarens val): sidopanelen börjar med Hela projektet: Spara allt (JSON/Excel, `scenarier.paket()`) och Läs in sparat
    projekt; filen har alla tre scenarierna, `installningar` (visningsval) och `aktiv`. Visningsval (enhet, nivå, perspektiv, år,
    budgetunderlag, kryssrutor, resultatets urval) sparas med `common.vald()`/`minns()` i `ss.installningar`, med nycklar via `k()`,
    så att de ligger kvar mellan flikarna och läses om efter en inläsning. Nya visningsval ska gå samma väg. Excel: bladet Inställningar.
    Rättvis jämförelse varnar när två scenarier bara skiljer sig i emissionsfaktorernas utveckling (blir lika med Lika förutsättningar;
    0.36.2: `jm.samma_utformning()` kräver samma BTA, invånare och utsläpp per kategori, inte bara samma nyckeltal);
    Klimatbudget säger till när kvoten är lika fast nettot skiljer (skillnaden ligger i kategorier som inte är valda).
    Resultat i tre enheter (0.22.5, `common.TRE_ENHETER`, `delare()`, `i_enhet()`): t CO₂e för hela ytan, t per invånare vid full
    utbyggnad och kg per m² BTA, alla som summa över perioden; i resultatkorten, Jämförelse (val av enhet), Klimatbudget och Resultat.
    0.37.0 (användarens val): diagrammet Per person och år med snittet (`ui_resultat.per_person_ar()`) visas först i Resultat → Översikt,
    i CityScenario (Resultat per scenario) och Plan, och ligger kvar under Per person.
    0.22.6: fjärde enheten t per invånare och år (summan / personår; per år: årets invånare från 10 % av full utbyggnad) och
    reglaget Visa ett år i Jämförelse med staplar per kategori det året i vald enhet (`delare_ar()`: årets invånare, all BTA).
    0.34.0 (användarens val, ersätter 0.25.0): Byggnad och Energi ingår i alla enheter, även per invånare och per person, i tabeller
    och diagram i alla flikar (`common.netto_i_enhet()`). De visas också i kg per m² BTA (`per_m2_bta()`, kortet i Jämförelse och
    tabellen under Summa per klimatkategori per invånare). Nivåerna förklaras kort med `common.niva_forklaring()`.
    0.26.0 (användarens val): Klimatbudget → Exploaterad yta har enhetsvalet (`kb_enhet`, `ui_klimatbudget.i_vald_enhet()`;
    per invånare och år = personår t.o.m. budgetens slutår, diagram år för år) och kryssrutor `kb_visa_A/B/C` för scenarierna som visas.
    0.27.0 (användarens val): där också ett kort per klimatkategori (alla tio, i vald enhet; budget för de valda) och
    stapeldiagrammet Kvar av budgeten år för år (hela periodens budget minus ackumulerade utsläpp, randigt under noll) i stället
    för linjerna; expandern Post i fotavtrycket (`_fotavtryck_text()`) förklarar andelarna med områdets siffror.
    0.27.1 (användarens val): i Klimatbudget ingår Byggnad och Energi i alla enheter, även per invånare (undantag från 0.25.0);
    deras kort visar också kg per m² BTA.
    0.27.3: ändras stomme eller energiklass i Byggbeståndet tas oförändrade egna värden bort (`ui_indata._byt_bort_egna()`:
    eget byggvärde vid ny stomme, egen köpt el och fjärrvärme vid ny klass), så att CRB-filens nyckeltal inte döljer valet.
    0.28.1: samma sak när andelen fjärrvärme ändras (egen köpt el och fjärrvärme tas bort), så att valet slår igenom i Energi.

## Modellbeslut (ändras bara om användaren ber om det)

- **Kategorier och nivåer:** Byggnad, Energi, Anläggning, Förändrad markanvändning (nivå 1); Mobilitet och transport, Flygresor,
  Matkonsumtion, Övrig konsumtion (nivå 2); Offentliga investeringar (nivå 3); Negativa utsläpp dras av på alla nivåer.
  Undvikna utsläpp från exporterad solel redovisas utanför nettot.
- **Tid:** hela år, standard 2026–2076. Startår från 1990 går att välja för befintliga stadsdelar; år före 2026 använder startvärdena
  (ingen bakåtskrivning) och får ingen budgetandel. Byggskedet bokförs det år BTA:n blir klar. Drift och invånare med halvårsregel.
- **Emissionsfaktorer över tid:** startvärdet gäller 2026; från 2027 till 2100 årlig förändring i procent per period
  (2027–2030, 2031–2035, 2036–2040, 2041–2045, 2046–2050, 2051–2060, 2061–2070, 2071–2100). Elbilar och laddhybrider i procentenheter.
- **Byggbestånd som andelar:** varje andel har byggnadstyp, en stomme, BTA, utbyggnadstakt och egna energival:
  energiklass (Boverket), andel fjärrvärme för fastighetsvärmen (resten värmepump/el) och valfri egen köpt el och fjärrvärme per m² BTA.
- **Stommar:** Generisk (= Betong BAU), Betong BAU, Betong BÄST, Stål BAU, Stål BÄST, Trä BAU, Trä BÄST. Startvärden och kurvor ur
  Tabell A utökad (`underlag/tabell_a_utokad.xlsx`): BAU = SBUF 14381 Insteg, BÄST = SBUF 14381 Färdplan, startvärden Malmqvist m.fl. 2023.
  Generisk följer alltid Betong BAU, både värde och kurva. Lokaler och underjordisk parkering använder kontorets värden (proxy).
- **Kolinlagring i trästomme:** för Trä BAU och Trä BÄST, −(BTA × v × F_produkt), fördelat över byggtiden. F enligt EN 16449:
  stomvirke 720,7, limträ 786,0, KL-trä 680,7 kg CO2/m³. Schablon: stomvirke för Trä BAU, limträ för Trä BÄST, v = 0,25 m³/m² BTA (användarens val 0.26.1; Dodoo m.fl. 2026: 0,15).
  Inget krav på CCF-certifikat. Tabellen Byggbeståndet visar kolinlagringen per andel i kg CO2/m² BTA och t CO2 (0.26.1, räknas
  fram, ej redigerbar), även för importerade andelar och andelar med eget byggvärde; CRB-importen visar den per grupp med trästomme.
- **Grundläggning:** pålning 26 kg CO2e/m² BTA; spontyta 0 m² som standard (280,5 kg/m²). Båda redovisas under Anläggning.
- **Anläggning:** följer Betong BAU:s kurva som standard; engångsvärden räknas som angivna.
- **El (0.14.0):** tre val, `scen["utveckling"]["el_val"]`: Boverket 37 g CO2e/kWh med EU:s referensscenario 2020 (standard, raden `el`);
  IEA handelskorrigerad 26 g CO2e/kWh (IEA:s timdata för Sverige 2025/26, 9,4 g vid förbränning, plus livscykel och nätförluster;
  sammansatt IEA-kurva, raden `el_iea`); eget startvärde `el.startvarde_egen` med Sveriges WEM-prognos (raden `el_wem`).
  Samma elfaktor i hela modellen (byggnader, elbilar, solel), i OP (`EL_ALT` i `model.js`, även elbilarnas laddel ur Vägvis) och i Vägvis 2.4.0.
- **Fjärrvärme i Plan och CityScenario:** sju banor ur `fjarrvarmebanor.json` eller egen ortsfaktor med periodtakter. Jägersro har Malmö/Burlöv med 1 % årlig minskning från 2027 som förval. Alla tre Malmöfallen
  har samma bana (0.36.1, användarens val), så att de går att jämföra; ett test kontrollerar det. De sju banorna behåller 2050 års nivå därefter.
  Egen kurva (0.28.0, användarens val, `fjarrvarme.bana` = `kurva`, data i `fjarrvarme.egen_kurva`): startvärde, minskning i % av startvärdet,
  form linjär, exponentiell eller logaritmisk (`utveckling.fjv_kurva_andel()`) och årtal; förval 50 %, 2027–2050 (Modellval). Tabell under Energi och diagrammet följer.
- **Mobilitet:** de boendes bilar: hushåll × bilar per hushåll × körsträcka; livscykelfaktor per drivlina (ICCT 2025, direktiv 2015/652).
  Drivlinemix 2025 (Trafikanalys). Bilproduktionen följer den globala elens klimatfaktor (IEA). Bilar per hushåll och körsträcka
  är kommunens värden som standard; användaren kan föra över värdena för planens DeSO från Vägvis 2.3.1 (sidan Trafik & geodata).
  Under Mobilitet (0.30.0) finns bilinnehavets och körsträckans förändring i % per år för alla perioder (som kolkartans Bilinnehavet
  minskar; standard 0 %, kolkartan 1 % minskning) och året då bilarnas ackumulerade utsläpp når markens kolförlust (kolkartans jämvikt).
  0.41.0 (användarens val): **personbilarnas gemensamma bana** för Plan, CityScenario, OP och Malmö kolkarta. Strukturen är
  livscykelfaktorn per drivlina; elbilarnas takt (raden `bev` i `utveckling.csv`) är kalibrerad av `verktyg/bygg_personbilsbana.py`
  så att bränsledelen per fordonskm följer Naturvårdsverkets KR2026 (tabell 4, `nv_inrikes_transporter.csv`, delat med trafikarbetet
  `mob.trafikokning` 0,87 %/år) vart femte år till 2050; 100 % elbilar 2060. Reduktionsplikten 10 % (`mob.bensin.fossil` 0,87,
  `mob.diesel.fossil` 0,88). Laddhybrider +1,7 pe/år till 2030, sedan ut till 2050 (Morfeldt m.fl. 2021). Skriptet skriver
  `personbil_bana.csv` (referens och senare = fem år senare) och OP:s block PERSONBIL i `op/app/model.js`; kolkartan bygger
  `modell/personbilsbana.js` ur csv:n. Ändras mobilitetens data: kör skriptet, sedan kolkartans `verktyg/personbilsbana.py`.
  Ytor (Karta & områden) räknas per yta i `mobilitet.py` med `omraden.mobilitet_per_yta()` och `k.inv_yta` (halvårsregel).
- **Geografi:** planen beskrivs med SCB:s DeSO 2025 (`geografi.kommunkod`, `geografi.deso`). Valet styr kartorna och påverkar
  beräkningen först när bilinnehavet förs över till mobiliteten. DeSO-underlaget finns för Malmö, Helsingborg och Gävle.
- **Mat:** kostprofiler med andelar och avtryck ur EPIC-Oxford-kohorten (Scarborough m.fl. 2023), redovisade som en delpost per
  kostprofil och som standard kalibrerade till svensk nivå 1,75 t per invånare och år (svenska LCA-studier, Bälter m.fl. 2017);
  utveckling enligt den svenska trenden för livsmedel per person, −1,73 % per år (Naturvårdsverket 2008–2023).
- **Övrig konsumtion:** sju kategorier ur Konsumtionskompassen 2.1, ändringsbara; följer bilproduktionens kurva (globalt elsnitt).
- **Flygresor (0.35.0, användarens uppdatering):** egen kategori, 0,60 t per invånare år 2026 (osäkerhet 0,55–0,65): 8,7 Mt CO2e år 2017
  (Åkerman m.fl. 2022), framräknat med Trafikanalys passagerarstatistik 2017–2025, folkmängd och −1,9 % per personkilometer och år (Kamb och
  Larsson 2018). Redovisas som två delposter, koldioxid från bränslet och höghöjdseffekt (faktor 1,7, GWP100 enligt Lee m.fl. 2021; tidigare
  0,88 t och 1,89). Utveckling enligt ReFuelEU Aviation (hållbart flygbränsle, antagen livscykelminskning 70 %, bara på koldioxiden) och
  bränsleeffektivitet −1,5 % per år (IATA). Äldre sparade filer behåller sitt eget värde per invånare och sina egna takter. Flygets andel
  av klimatbudgeten (`flyg_kg` i `budgetandelar.csv`) är Konsumtionskompassens värde för 2022 med en höghöjdseffekt på nära två gånger koldioxiden.
  Underlag och motivering (0.36.0, användarens önskan: resultatet ska gå att försvara): `flyg_underlag.csv` och `road2zero/flygunderlag.py`
  räknar fram värdet (0,598 t) med korskontroller; `gemensamt/ui_flyg.py` visar härledning, känslighet, jämförelser och frågor och svar på
  Metod & källor. Ett test kräver att härledningen ger `flyg.per_inv`: ändra underlaget och parametern tillsammans.
- **Offentlig sektor:** offentlig konsumtion plus bara den offentliga andelen av investeringarna; följer EU:s klimatmål
  (−55 % 2030, −90 % 2040 jämfört med 1990).
- **Mark:** Skogskolmodellen 10.6 för skog (0.41.0: `verktyg/bygg_skogskurvor.cjs`, H100 24, förädlingsvinst 0 %; ny skog också med
  10, 15, 20 och 25 % förädlingsvinst som tillval per markövergång, `foradlingsvinst`, `konstanter.FORADLINGSVINST`); åker, gräsmark och urban grönyta med kolförråd per pool som användaren kan ändra.
  Våtmark och befintlig bebyggelse ingår inte.
  0.38.0 (användarens val): förlorad skogstillväxt räknas alltid över 50 år (`mark.horisont` låst; egna värden tas bort i
  `fran_json()` och används inte). Posten Förändrad markanvändning är korrekt för både marken och skogen: kolförlusten (förrådet år 0)
  redovisas per pool (Markkol (SOC), Förna och död ved (DOM), Biomassa), också för markövergångar, och delposten Förlorad skogstillväxt
  (ekosystemets ökning år 0–50 enligt Skogskolmodellen, för den andel av träden som tas bort) bredvid; de två överlappar inte.
  Kartans exploaterade yta (0.41.0, användarens val): skog = NMD:s skogsklasser 111–117 per yta (`y["skog"]` {kod: ha} ur
  `kolkarta.berika`, skiktet `skog.bin.gz`), förlorad tillväxt = ha × `tillvaxt_per_ha` (trädslag ur `nmd_skog.csv`, ålder
  `mark.karta.skogsalder` 40) × `mark.karta_forlust_bio`, alltid, oavsett biomassans val, och då dras den aldrig från budgeten
  (`omradesbudget.biomassa_avdrag` tar bara biomassans kol). Ytor utan `skog` (äldre filer, Gävle) som före 0.41.0: per ton
  biomassakol (`mark.tillvaxt_per_t_bio`, skogstyp `mark.karta.skog`) och bara när biomassan räknas som utsläpp (med avdrag följer den
  med i avdraget). Bokförs under byggåren, per yta i `res.per_yta`. Tallskog finns som marktyp (Skogskolmodellens tallkurva); Barrskog är granskog.
  Användarens önskan: kol som försvinner momentant och framtida förlorat upptag ska gå att skilja åt. Delposterna börjar med gruppen
  (`mark.MOMENTAN` "Momentan kolförlust: …", `mark.FRAMTIDA` "Framtida förlorat upptag: …"); `mark.grupp()` och `mark.uppdelning()`
  (delsummor) används i Resultat (tabell under Delposter, kolumnen Grupp, en extra nivå i trädkartan), Indata (modulens bidrag) och
  Excel (bladet Markanvändning, kolumnen grupp i Lång tabell). Nya markposter ska få en av grupperna.
- **Exploaterad yta per 10 m-ruta (0.18.0):** CRB-ytor i Malmö läggs på kolkartans rutnät (`gemensamt/kolkarta.py`,
  underlag `gemensamt/data/kolkarta/` byggt av `verktyg/hamta_kolkarta.py` ur Malmo_kolkarta; bara öppna källor, aldrig trädatlasen).
  En ruta räknas när mittpunkten ligger i ytan, en gång vid överlapp, byggnader först. SOC, DOM och biomassa (urvalet Vegetation,
  kalibrerad) summeras per CRB-grupp i `scen.mark.karta.ytor` och förloras i jämn takt under gruppens byggår med andelarna
  `mark.karta_forlust_*` (standard 100 %); biomassan bara när `scen.mark.karta.bio` = `utslapp` (standard `nej`), som kolkartan 4.20.
  Geometrierna sparas i `crb_import.geojson` för kartan.
  Flera utdrag (0.39.0, användarens önskan: Gävle får inte ändra Malmö): `kolkarta.utdrag()` = Malmö (`data/kolkarta/`, orört,
  sha256 i `tests/test_kolkarta_omraden.py`) + undermappar med `kolkarta.json` (`omrade`, `plattor`, `klassgranser`, `kalibrering` null).
  Nya utdrag byggs av `verktyg/kolkarta_omrade.py` ur öppna källor i plattor om 1 000 × 1 000 rutor; `berika` och `rasterbild`
  läser bara plattor som ytorna berör. Gävle kommun (2180): hela kommunen, okalibrerad biomassa, ännu utan takandel.
  Bilmodellen, `lage` och `mobilitet_fran_lage` gäller bara Malmö.
  Ytor per scenario (0.40.0, användarens val: välj i Karta & områden): `road2zero/omraden.py` och `gemensamt/ui_omraden.py`.
  En CRB-fil med planerade ytor (objektklass Mark, annars alla planerade polygoner) läses en gång och läggs i alla scenarier
  (`mark.karta.omraden`: `ytor` med geometri och kol per yta ur `kolkarta.berika`, `valda`, `start`, `slut`). Valet görs i en
  tabell (kryss per scenario) eller med klick i kartan (lagret `val` i `karta.karta`, klick ger `yta:<id>`). Har scenariot valda
  ytor ersätter de `mark.karta.ytor` överallt via `omraden.kartytor()` (beräkning, budgetavdrag, Indata, kartans ruta) och
  `omraden.geojson()` på kartan; utan valda gäller CRB-importen. Läs alltid den exploaterade ytan med `kartytor()`.
  Byggår förval `omraden.standard_ar()` (byggnadernas och anläggningarnas år).
  Ytor som bygger scenariot (0.41.0, användarens val): ytorna får `bostader`, `arbetsplatser`, `start`, `slut`, `kategori` och `fokus`
  ur CRB-filen (`omraden.YTFALT`) och läget ur `kolkarta.lage_yta()` (`ha_yta`, `tathet`, `dist_km`, `km`, `bph_deso`, `bph`; exakt som
  kolkartan, `hektar_deso.json`). När `omraden.bygger(scen)` (kryssrutan, `o["bygger"]`, och någon vald yta har bostäder eller
  arbetsplatser) ger `omraden.byggbestand()` scenariots byggnader (flerbostadshus och kontor per yta, nyckeln `yta`) med ytans egna år;
  läs byggbeståndet med `byggbestand()`, aldrig `scen["byggnader"]` direkt. `materialisera()` för Rättvis jämförelse. Resultat per yta
  i `Resultat.per_yta` (`Kontext.add(..., yta=)`) och tabellen `ui_omraden.resultat_per_yta`. Excel-mallen: bladet `3b Ytor`
  (`excel_mall.YTKOL`), läses till `mark.karta.omraden` och läggs ovanpå med `omraden.uppdatera_ytor()`; egna bilar per hushåll och km
  (`egen_bph`, `egen_km`) går före läget. Jämförelse med kolkartan 5.0: alla 36 ÖP-områden, fokus 1 och varje område inom 0,5 %.
  Skog som tas bort per yta (0.42.0, användarens val): `skog_bort` (%) per yta (tabellen i Karta & områden, kolumnen i blad 3b Ytor,
  CRB-fältet `skog_bort`) ersätter `mark.karta_forlust_bio` för ytans förlorade skogstillväxt; tomt = scenariots andel. Biomassan och
  markkolet följer scenariots andelar. Kolkartan 5.1 har samma val per utbyggnadsområde (`S.skogOmr`).
- **Karta & områden (0.19.0):** OpenStreetMap i bakgrunden, DeSO-gränserna släckta som standard (tänds med en knapp),
  de exploaterade CRB-ytorna (valt scenario eller alla tre i CityScenario), rutan med kolförråd och förlust, och kolet i marken
  per 10 m-ruta som valbart lager (`kolkarta.rasterbild`, kolkartans gröna skala, percentiler bland utdragets landrutor; lika steg
  mellan 5 och 95 % när SLU:s klassade värden ger sammanfallande percentiler). Malmös DeSO är klippta mot land (0.22.2,
  `gemensamt/data/kolkarta/deso_land.json` ur kolkartans deso.geojson; `geodata.data()` byter ringarna), så att gränserna inte går ut i havet.
  0.38.1 (användarens önskan): lagren Markkol och DOM (`kol`), Biogent kol (biomassa) (`bio`) och Totalt (`tot` = kol + bio) först i
  rullistan, sedan SOC och DOM var för sig; varje lager har egna percentilgränser. Rutan på kartan visar också totalen. Visar bara förrådet;
  beräkningen och biomassans val (`mark.karta.bio`) påverkas inte.
- **Hushållens bilar (0.20.0):** `mobilitet.bilmetod` kommun | modell | deso | ptal | egen och `mobilitet.kmmetod` kommun | deso | egen.
  Gränssnittet räknar fram `bilar_per_hushall` och `km_per_bil` (motorn oförändrad). Modell = kolkartans WLS över Malmös 209 DeSO
  (ln hushåll/ha + km från hushållsviktad mittpunkt till Malmö C, vikt hushåll, klämd till min–max; `kolkarta.bilmodell`), täthet =
  hushåll vid full utbyggnad / CRB-ytornas area. deso = areaviktat över DeSO under ytorna. ptal = bilar per hushåll lika med
  P-talet (bilplatser per bostad), påverkar inte körsträckan. Körsträcka deso = Vägvis B_gtfs (kollektivtrafik, avstånd, inkomst).
- **Ytans klimatbudget (0.21.0, `road2zero/omradesbudget.py`, sidan Klimatbudget → Exploaterad yta):** som kolkartans Klimatbudget.
  Förändrad markanvändning och Mobilitet och transport mot nya invånare × budget per person (`andel_per_person`) × andel
  (trafik = transport − flyg, mark = investeringar × nybyggnadsandel, delat med hela fotavtrycket; `budgetandelar.csv`).
  Förval som kolkartan: Weber m.fl. 2026, 1,7 °C, metan −30 % (452 Gt från 2026), Malmös andelar, t.o.m. 2050; valen i
  `scen.budget.yta` och i CityScenario samma för alla tre. `mark.karta.bio` = `budget` drar biomassan från markens budget.
  Alla kategorier (0.23.0, användarens val): `scen.budget.yta.kategorier` (standard mark och trafik) och `andelar` (egen andel i
  procent per kategori; `andel_trafik`/`andel_mark` läses fortfarande). Standardandel per post i `budgetandelar.csv`, delat med hela
  fotavtrycket: Energi = boende, Flygresor = flyg, Matkonsumtion = livsmedel (1,08 t, SEI 2026, samma för alla områden),
  Övrig konsumtion = hushåll − boende − transport − livsmedel, Offentliga investeringar = offentlig konsumtion, Anläggning =
  investeringar × anläggningarnas andel × nybyggnad (`anlaggningsandel()`); Byggnad och Förändrad markanvändning delar
  investeringar × nybyggnadsandel lika när båda väljs (modellval, `DELAD_POST`); 0.39.1: en egen andel för den ena dras av
  från posten och den andra får resten (aldrig under noll), så att summan inte överstiger posten. Negativa utsläpp får ingen budget.
- **Klimatbudget:** Forster m.fl. 2026, uppräknad för andra växthusgaser (56,8/43,2), fördelad lika per person på de invånare som
  faktiskt bor i området år för år. Resultatfliken jämför också snittet per person och år för en vald analysperiod (standard
  2027–2050) med budgetutrymmet per person för valfri temperatur (1,5–2,0 °C) och sannolikhet.
- **Standardprojektet:** BTA per byggnadstyp ur underlaget, utbyggnad 2030–2045; varje typ 50 % Trä BÄST klass A, 25 % Betong BAU
  klass C, 25 % Betong BÄST klass A. Anläggning ur planskissens färgytor skalade till 401 000 m², minus byggnadernas BYA.
  3 000 stadsträd i jämn takt 2030–2045. Förändrad markanvändning är inte ifylld.

- **Osäkerhet (CityScenario, 0.44.0, användarens önskan):** fliken Osäkerhet, ett scenario i taget. Monte Carlo (standard 1 500
  körningar, latinsk hyperkub, frö 2026) över emissionsfaktorernas startvärden och de viktigaste banorna i `osakerhet.csv`; normal
  (1 + σz, nedre gräns 0) som standard, lognormal valbart per rad. Banor: avvikelse i årlig takt z·σ·|medeltakt 2027–2050|, samma i
  alla perioder, till `osak.bana_slutar` (2050). Indata, kol i mark och biogent kol hålls fasta. σ utan publicerat intervall efter
  datastatus (5/10/15/25 %, Modellval). Enheter: t CO₂e per invånare och år (periodens personår) och t CO₂e per invånare (full
  utbyggnad), standardperiod 2027–2050. Väsentlighet: SRC² med R², tornado vid P5/P95, indata ±10 %, delposter till 95 %. Ändrade σ
  sparas i `ss.installningar` (`osak_egna`), inte i scenariot.
- **Exempel (CityScenario, 0.45.0, användarens önskan):** Exempel i sidopanelen läser in ett par av CRB och Excel-mall i alla tre
  scenarierna, samma väg som för hand (`exempel.scenarier()`: ytorna som under Karta & områden, sedan mallen ovanpå som under Hela
  projektet; `scenarier.las_exempel()`), och båda filerna går att hämta. Jägersro = ÖP 2023:s område 28 som yta (A standardprojektet,
  B Jägersro BaU, C ÖP:s schablon där ytan bygger; inga markövergångar, kolkartan ger markkolet); Malmö ÖP 2023 = de 36
  utbyggnadsområdena (A alla, B fokus 1, C fokus 2); Gävle Bomhus = nio bebyggelseytor ur Översiktsplan Gävle stad 2025 (användarens
  shapefil, `underlag/gavle_bomhus_bebyggelseytor.zip`, SWEREF 99 16 30), bostäder = 20 per ha av ytan (`TATHET_GAVLE`, Modellval,
  ändras i blad 3b), A alla, B bostadsområdena, C de strategiska områdena. `verktyg/bygg_exempel.py` kontrollerar att exemplet läst
  som i appen ger samma resultat som scenarierna det byggdes av.
- **Underlag för förändrad markanvändning (0.45.0, användarens önskan):** `kolkarta.tackning()` per yta: utdrag (Malmö, Gävle eller
  inget), andel av ytans area inom kolkartan (rutor med mittpunkten i ytan, också vatten), land med data, vad utdraget har
  (`utdrag_info`: kalibrerad biomassa, takandel, skog enligt NMD, bilar efter läget) och omdöme Ja (minst 95 %), Delvis eller Nej
  (under 5 % eller inget land) med text om vad som saknas (`tackning_text`). Ytfilen (`kolkarta.las_ytfil`, som också ger kol, skog
  och läge) sparar omdömet på ytan (`tackning`); Karta & områden visar det per yta, CRB-förhandsgranskningen för de valda objekten
  (`tackning_summa`).
- **Inlästa filer (CityScenario, 0.45.0, användarens önskan):** `cityscenario/filer.py` sparar originalet till varje inläst fil per
  fack (A, B, C, hela projektet, ytor), den senaste av varje sort (CRB, ritning, JSON, Excel). Hämtknappar per fil och en zip;
  Spara JSON under Hela projektet tar med filerna (base64, `filer`) och en inläst projektfil lägger tillbaka dem. Aldrig på servern
  (Streamlit Community Cloud sparar inget mellan sessioner, och andra användare ska inte se dem). Ytornas filruta har nyckeln
  `omr_fil_<omr_filversion>`, som räknas upp när ett exempel läses in så att en äldre ytfil inte läses om.
- **Rättvis jämförelse (CityScenario):** funktionsuppdelning (boende och närservice per invånare, verksamheter per arbetsplats;
  parkering, anläggning, mark och träd fördelas efter BTA), lika förutsättningar (alla förändringstakter 0, faktorer på 2026 års nivå),
  livscykel per år (engångsutsläpp / 50 år + ett års drift vid full utbyggnad), standardiserad blandning och exakt uppdelning i
  yta och intensitet (`road2zero/jamforelse.py`).
- **Road2Zero-OP:** beräkningen per DeSO för hela staden körs i webbläsaren (`op/app/model.js`, från MalmoOP 1.2): energi i befintliga
  byggnader ur energideklarationer, mobilitet ur Vägvis 2.3.1 (modell A eller B, adderas aldrig) och exploatering enligt
  översiktsplanens utbyggnadsområden 2030–2050. Sidan Resultat & klimatbudget (`op/app/resultat.js`) visar samma resultatvy som
  Plan med samma kategorier, färger och budget (Forster m.fl. 2026, 1,5–2,0 °C enligt Parisavtalet); budgetperioden är 2026–2050.
  Budgettabell, befolkning, påslag och färger läses från `road2zero/data` och `road2zero/konstanter.py` när sidan byggs, och
  Plotly.js från Python-paketet plotly, så att diagrammen ser ut som i Plan.
  Emissionsfaktorer över tid (MalmoOP 1.3): el och fjärrvärme som i Plan, startvärde till och med 2026 och årlig förändring per
  period, standard EU:s referensscenario 2020 (`UTV` i `model.js`; testet jämför med `road2zero/data/utveckling.csv`). Sysavs
  koldioxidavskiljning är ett valbart steg för fjärrvärmen (av som standard; 2030, −43 %). Klimattrappa för nybyggnation: Boverkets
  gränsvärden 2030 (standard), Boverkets färdplan, linjär bana, SBUF Insteg, SBUF Färdplan, referensvärden eller egen takt.
  Budgettilldelning (0.12.0): de valda kategorierna jämförs med sin andel av budgeten, a_g = gruppens utsläpp per person / hela
  fotavtrycket (hushåll + offentlig konsumtion + investeringar). Grupper: boende = Energi; investeringar = Byggnad och Förändrad
  markanvändning (nybyggnation hör till investeringarna oavsett byggherre, aldrig till hushållens boende), × nybyggnationens andel
  av investeringarnas utsläpp n (0.12.1: 21,1 % = F41–F43 / fasta bruttoinvesteringar, SCB 2023 × (bostäder + lokaler) /
  bygginvesteringar, Byggföretagen 2023 × nybyggnad / (nybyggnad + ombyggnad), Boverket 2015; `nybyggnadsandel.csv`);
  transport = Mobilitet och transport, hushållens transport minus flyget.
  Värden i `road2zero/data/budgetandelar.csv` (Konsumtionskompassen 2022 för Malmö, Skåne och Sverige; offentligt och
  investeringar SEI 2026). Standard Malmö (27,8 %); val: Skåne, Sverige, egna andelar, hela budgeten (faktor 1).
  Stadens klimatredovisning (0.13.0, `op/app/stad.js`, `op/projekt/<id>/data/klimatbokforing.json`): sidorna GHG Protocol for
  Cities och Stadens klimatbokföring. Ändrar inte OP:s beräkning. Trafiken alltid territoriellt (Vägvis A, bara avgaser = scope 1);
  fjärrvärmen som i klimatkontraktet (produktionen i scope 1, energiindustri, ingår i summan); el i scope 2 = SCB:s el utom
  transporter × den valda elfaktorn; industri, sjöfart/järnväg/flyg, arbetsmaskiner, produktanvändning, avfall och jordbruk börjar
  på Miljöbarometerns 2024 och förändras med egen takt (standard 0 %); energisektorn följer fjärrvärmens index. Speglas mot
  Miljöbarometern och klimatkontraktet, kalibreras inte. Mål 2030 mot 1990: −70 % (staden), −80 % (EU-missionen); budget 6 600 kt.
  Resultaten redovisas i de officiella kategorierna (0.13.1): klimatkontraktets fem kategorier × scope, GPC:s undersektorer med IE/NE,
  Miljöbarometerns åtta sektorer; skillnaderna förklaras per kategori och en brygga går från OP:s klimatavtryck till territoriellt och GPC.
  Jämför räknesätten (0.15.0, vy `jamfor` i `stad.js`, sida 05): `jamforelse(res, j)` summerar utsläppskällorna (`KALLOR`) per
  räknesätt för en period (standard 2027–2050) eller ett år, GPC som BASIC+ (standard) eller BASIC. Klimatavtrycket med perspektiv A
  och alla kategorier; per invånare = medel av årens värden. Kolumnen om vad översiktsplanen kan påverka är en bedömning (modellval).
  Datakällor (0.15.1, användarens val): standard egen källa per räknesätt, valbart samma trafikmodell (Vägvis A, som 0.15.0).
  Klimatavtrycket följer sidomenyn (A eller B, `mobDelar`); bokföringens vägtrafik på Miljöbarometerns nivå; GPC valbart Miljöbarometern,
  klimatkontraktets transport (SMED, standard) eller hela klimatkontraktet. Källfaktorer ur underlaget (`kallfaktorer` i `berakna`):
  källans nivå samma år delat med modellens eller Miljöbarometerns; utvecklingen följer modellen. Sidorna 03 och 04 räknar som förut.
  Energi i byggnader valbar (0.16.0, `energiVal` 'med' (standard) | 'utan'): `aktiva(P)` i `model.js` styr vilka komponenter som ingår i
  `view().total`, `exploatering` och `cityByYear().total`; `totalAlla` tar alltid med alla. Komponenterna beräknas alltid. Lokaliseringskartan
  visas utan energi (användarens förslag till Malmö stad); laddelen ligger kvar i mobiliteten; sidorna 03–05 tar alltid med energin.
  Fordonsflottan (0.16.1, 0.41.0: `flottaVal` 'nv2026' (standard) | 'senare' | 'oforandrad' | 'egen'): mobiliteten delas i bränslekedja
  (ttw + wtt − el), laddel och tillverkning ur Vägvis underlag. 'nv2026' och 'senare' följer personbilarnas gemensamma bana som index
  mot 2026 (`PERSONBIL` i `model.js`, byggt av `verktyg/bygg_personbilsbana.py`, testas mot `personbil_bana.csv`): bränslekedjan,
  laddelen (kWh per fordonskm × elvalet) och fordonen. 'oforandrad' och 'egen' skalar hela livscykelfaktorn som i 1.3.
  Standard 2050: 192,2 kt (A), 'senare' 217,4 kt.
  Förlorad skogstillväxt (0.41.0, komponent `skog`): NMD:s skog per utbyggnadsområde (`skog` i `exploatering_op2023.json`,
  `skogstillvaxt.t_co2_ha`, byggt av `op/tools/build_exploatering.py --skog` med Road2Zeros kolutdrag) × `skogBort` (standard 1),
  fördelad på områdets DeSO som marken och bokförd under byggåren; delposten Förlorad skogstillväxt 50 år under Förändrad markanvändning.
  Lokaliseringskartan (0.16.2, `R.tillkommande`, `tillkommande()` i `model.js`): per DeSO klimatpåverkan per ny bostad och arbetsplats
  2030–2050 (trafik, bygg, mark, energi; energin i summan bara med `energiVal` 'med'); kartans nyckeltal `ny_bostad` och `ny_arbetsplats`
  (alltid per enhet, enhetsvalet avstängt), flaggor T och M (`flaggor()`, `FLAGG_T` 1,25). Parametrar `nyTyp`, `btaSmahus`, `byggSmahusFaktor`,
  `tathetFbh`, `tathetSmahus`, `nyArbTyp`, `tathetArb`, `nyMark` ('op' = ÖP-områdenas marktäcke i DeSO:n, annars bebyggd). Arbetsplatstrafik saknas ännu.
  Samma resultat på tre sidor (0.16.3): `kontextRad()` i `app.js` (raden Visas nu) på Översikt, Resultat och Karta; `resultat.js` räknar med
  `urval(ctx)` som tar bort Energi när `ctx.utanEnergi`; `sammanfattning(ctx, B)` ger Översiktens spegelkort; `kartaText()` förklarar kartans nyckeltal.

## Kända osäkerheter

- Fullständig referens till Dodoo m.fl. 2026 saknas.
- Boverkets rapport 2026:16 är inte genomläst.
- Riksgenomsnitt för markkol 0–50 cm saknas; gräsmark och urban grönyta använder SLU:s länsvärde för Uppsala.
- DeSO för Malmöfallen och standardprojektet är förslag som användaren ska kontrollera på kartan.
- Road2Zero-OP har text som gäller Malmö i `op/app/app.js`; en ny stad kräver att texterna läses igenom.

## Arbetsgång vid ändringar

1. Större ändringar: börja i planläge och beskriv vad som ändras innan filer ändras.
2. Ändra data i `road2zero/data/`, logik i `road2zero/`, gränssnitt i `gemensamt/`, `plan/` och `cityscenario/`; OP i `op/`.
3. Uppdatera `algoritmer.py` när en formel ändras och `README.md` när ett modellbeslut ändras.
4. Kör `python -m pytest -q`. Justera förväntade värden i testerna bara när ändringen är avsiktlig, och säg vilka som ändrades och varför.
5. Starta apparna och titta på de sidor som berörs.
6. Höj `__version__` i `road2zero/__init__.py` (0.x.y) och skriv commit-meddelandet på svenska.
