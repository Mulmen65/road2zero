# Road2Zero

<img src="gemensamt/logo.svg" width="72" align="right" alt="Road2Zero">

Road2Zero är en familj av evidensbaserade klimatmodeller för staden. Alla tre har samma logotyp, samma mörkgröna meny och samma
förklaringssidor (**Karta & områden, Så räknas resultatet, Antaganden & scenario, Trafik & geodata, Metod & källor**), och alla visar
kartor med DeSO-områden och OpenStreetMap i bakgrunden.

| Modell | Huvudfil | Använd när du vill … |
|---|---|---|
| **Road2Zero-OP** | `op/streamlit_app.py` | se hela stadens klimatavtryck per DeSO enligt översiktsplanen: energi i befintliga byggnader, mobilitet och utbyggnaden 2030–2050, och jämföra klimatavtrycket med stadens territoriella bokföring och GHG Protocol for Cities. Ett projekt per stad i `op/projekt/`; först **Malmö_ÖP**. |
| **Road2Zero-Plan** | `plan/streamlit_app.py` | analysera en plan i detalj (till exempel Jägersro): tio klimatkategorier år för år mot en koldioxidbudget. |
| **Road2Zero-CityScenario** | `cityscenario/streamlit_app.py` | testa planer mot varandra, i samma eller olika stadsdelar, med rättvis jämförelse. Indata från CRB, JSON eller Excel. |

Plan och CityScenario räknar med samma motor (`road2zero/`) och jämför nettoutsläppen med en vetenskapligt baserad
koldioxidbudget (Forster m.fl. 2026), fördelad lika per person på de invånare som faktiskt bor i området. Alla schabloner är
förifyllda och varje värde hänvisar till en publicerad källa eller är tydligt markerat som modellval. Road2Zero-OP bygger på
MalmoOP 1.2 och räknar i webbläsaren.

Bilinnehavet per DeSO kommer från **Vägvis 2.3.1** ([Mulmen65/vagvisa](https://github.com/Mulmen65/vagvisa)): hushåll, invånare och
personbilar per DeSO 2024 ur SCB:s register och körsträcka per bil per kommun. I Plan och CityScenario väljer du planens DeSO på
kartan och kan föra över bilinnehavet till mobiliteten (sidan Trafik & geodata). Vägvis ändras inte; underlaget läses in med
`verktyg/hamta_vagvis.py`.

## Mappar

```
road2zero/          beräkningsmotorn för Plan och CityScenario (oberoende av Streamlit)
gemensamt/          gemensamt gränssnitt: logotyp, meny, förklaringssidor, karta, DeSO-underlag, indata- och resultatsidor
plan/               Road2Zero-Plan            (streamlit_app.py)
cityscenario/       Road2Zero-CityScenario    (streamlit_app.py, scenarier.py, ui_jamforelse.py)
op/                 Road2Zero-OP              (streamlit_app.py, app/, projekt/malmo_op/, tools/, tests/)
fall/               färdiga fall för CityScenario (Västra hamnen, Varvsstaden, Jägersro SMT)
verktyg/            skript som bygger faktabibliotek, standardprojekt, fall och DeSO-underlag
underlag/           källfiler som skripten läser; visas inte i apparna
tests/              tester för motorn och gränssnittet
streamlit_app.py    kör Road2Zero-Plan (för äldre publiceringar)
```

## Kör lokalt

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run plan/streamlit_app.py                    # eller cityscenario/streamlit_app.py eller op/streamlit_app.py
```

Startskripten tar appens namn: `./starta_mac_linux.sh cityscenario` eller `starta_windows.bat op` (standard är `plan`).

## Publicera på Streamlit Community Cloud

Skapa en app per modell från samma repo (`Mulmen65/road2zero`, grenen `main`), med huvudfilen `plan/streamlit_app.py`,
`cityscenario/streamlit_app.py` eller `op/streamlit_app.py`. Python 3.12 eller senare; testat med Python 3.13 och Streamlit 1.66.
Varje push till `main` uppdaterar alla tre.

## Road2Zero-Plan

Menyn: **Översikt** (nyckeltal, vägen mot noll, summa per kategori, planområdet på kartan), **Indata** (moduler 0–8 och
klimatbudget), **Resultat** (välj redovisningsnivå, klimatkategorier, analysperiod och flygets höghöjdseffekt; översikt, över tid,
per person, klimatbudget, tabeller och export, källor och beräkning) och förklaringssidorna. Indata sparas och öppnas som JSON eller
Excel från sidopanelen.

## Road2Zero-CityScenario

Välj överst på sidorna vilket av scenario A, B och C du ändrar; alla indata, emissionsfaktorer över tid och egna parametrar gäller
det valda scenariot. **Jämförelse** och **Rättvis jämförelse** visar alla tre sida vid sida. I sidopanelen läser **Öppna fil** en
JSON- eller Excel-fil: en fil med alla tre scenarier läses till A, B och C, en fil med ett scenario till det valda. Spara alla tre
eller ett i taget som JSON eller Excel, eller kopiera ett scenario till ett annat. Filer läses in i rutan för scenario A, B eller C.

**Spara allt (0.30.0):** överst under Öppna och spara sparas hela projektet som JSON eller Excel: alla tre scenarierna med alla värden
(importerade CRB-värden och allt som ändrats under Indata och Antaganden), namnen, vilket scenario som ändras och visningsvalen
(enhet, nivå, perspektiv, år, budgetunderlag och vilka scenarier som visas). Rutan Läs in sparat projekt läser tillbaka allt.
Visningsvalen ligger kvar när man byter flik. I Excel står visningsvalen på bladet *Inställningar*.

**Excel:** arbetsboken har bladet *Värden* (alla enskilda värden, Scenario · Sökväg · Värde), bladet *Utveckling* (årlig förändring
per faktor och period), ett blad per lista (till exempel *byggnader* och *anlaggning.ytor*, en rad per post) och bladet *Läs mig*.
Spara en arbetsbok från appen och använd den som mall. Värden som saknas får standardvärden när filen läses in.

**Excel-mall för indata (0.32.0):** en ren arbetsbok att fylla i för hand (sidopanelen → Excel-mall för indata: *Tom mall* eller
*Mall med A–C*). Samma flikar som Indata: *0 Projekt*, *1 Byggnader*, *2a–2e Anläggning*, *3 Markanvändning*, *4 Mobilitet*, *5 Mat*,
*6 Konsumtion och flyg*, *7 Offentlig sektor*, *8a–8b Negativa utsläpp*, *9 Emissionsfaktorer* och *Egna faktorer*. Blad med enskilda
värden har en kolumn per scenario bredvid enhet, standardvärde och förklaring; blad med listor har en rad per post (till exempel en
rad per byggnadstyp, stomme och energiklass) och scenariot i första kolumnen. Val görs med rullistor, tomma celler ger
standardvärdet. Mallen läses i samma filrutor som övriga filer (`road2zero/excel_mall.py`). `verktyg/bygg_exempel_excelmall.py`
bygger en ifylld mall med tre exempelscenarier för standardprojektet.
*Alla indata (0.43.0):* allt som går att ange i Plan och CityScenario går också att ange i mallen, utom det som kommer från
CRB-filen och Malmö kolkarta (ytornas geometri, markkolet per 10 m-ruta och kolkartans val för biomassan och skogen). Utöver
flikarna ovan har mallen klimatbudgeten för den exploaterade ytan (källa, temperatur, metan eller sannolikhet, slutår,
standardandelar, kategorier och egna andelar) och ytornas inställningar (bygger scenariot, byggår) i *0 Projekt*, metoden för
bilar per hushåll (kommunens värde, täthet och läge, DeSO, P-tal eller eget värde) med P-talet och metoden för körsträckan i
*4 Mobilitet*, bevarad andel per markövergång i *3 Markanvändning*, bladet *3c Markens kolförråd* (kolförråd per marktyp och
bevarad andel per markanvändning; en ifylld pool kompletteras med faktabibliotekets värden för de andra) och mobilitetens
fordons- och bränslefaktorer under *Egna faktorer*. Parametrar som också är egna fält i scenariot (till exempel drivlinemixen och
den offentliga sektorn) står bara på sin flik. Täthet och läge och värden per DeSO räknas när mallen läses in ovanpå en CRB-fil i
Malmö. `tests/test_excel_alla_indata.py` skriver ett scenario där allt är ändrat till mallen och läser tillbaka det.
*Karta från CRB, indata från Excel:* läs först in CRB-filen i scenariots ruta (karta, ytor, markkol), sedan mallen. Har scenariot en
CRB-fil läggs mallen ovanpå (`excel_mall.ovanpa()`): ifyllda celler går före, tomma behåller CRB-filens värden, ett listblad med rader
ersätter hela listan. Raden *CRB-fil som hör till scenariot* i 0 Projekt ger en varning om scenariot har en annan CRB-fil.
*Ritningar (0.33.0):* en DWG- eller DXF-ritning läses in i samma steg och samma ruta som CRB-filen (steg 1). Välj koordinatsystem,
lager med planerade byggnader (BTA = yta × våningar) och anläggningsytor, därefter samma granskning som för en CRB-fil
(`road2zero/ritning.py`, `gemensamt/ui_ritning.py`). DWG översätts med LibreDWG:s `dwg2dxf` (medföljer för Linux/Streamlit Cloud,
se `road2zero/bin/`) eller ODA File Converter; utan översättare går det att spara ritningen som DXF.

**Osäkerhet (0.44.0):** fliken Osäkerhet gör en Monte Carlo-analys och en väsentlighetsanalys för ett valt scenario
(`road2zero/osakerhet.py`, `cityscenario/ui_osakerhet.py`). Emissionsfaktorernas startvärden och de viktigaste banorna i
`road2zero/data/osakerhet.csv` dras med latinsk hyperkub och fast frö (standard 1 500 körningar, valbart 500–5 000), och varje
körning räknas med hela motorn. En faktor får en multiplikator med medelvärde 1 och relativ standardavvikelse σ (normal med nedre
gräns 0, eller lognormal); en faktor som används på flera ställen dras en gång. En bana får en avvikelse i årlig takt, samma i alla
perioder till 2050 (`osak.bana_slutar`), med σ som andel av banans genomsnittliga förändring 2027–2050, så att ±2σ spänner från
oförändrad till dubbelt så snabb förändring. Banor: byggande och anläggning (gemensam), el, fjärrvärme, elbilar, bilproduktion och
övrig konsumtion (gemensam), mat, flyg och offentlig sektor. Indata, kol i mark och biogent kol (markkol, biomassa, förlorad
skogstillväxt, stadsträd, biokol, trästommens kolinlagring) hålls fasta. σ utan publicerat intervall sätts efter datastatus:
officiell statistik och lagstiftning 5 %, litteratur och branschschabloner 10 %, härledda värden 15 %, antaganden och modellval
25 %; σ och fördelning går att ändra per rad och sparas med projektets inställningar. Resultatet visas i t CO₂e per invånare och år
(periodens summa / personår) och t CO₂e per invånare (periodens summa / invånare vid full utbyggnad), som en punkt per körning med
median, 25:e–75:e percentil och basvärde, för vald nivå, kategorier och period (standard 2027–2050). Väsentlighet: andel av
variansen (standardiserade regressionskoefficienter i kvadrat, med R²), emissionsfaktorerna en i taget vid 5:e och 95:e
percentilen, indata ±10 % en i taget och delposternas andel av de positiva utsläppen (de som tillsammans utgör 95 % markeras).
Uppslagen av byggschabloner och energiklasser cachas sedan 0.44.0, så att en körning tar cirka 0,05 s.

**Exempel, inlästa filer och underlaget för markanvändning (0.45.0):** under Exempel i sidopanelen finns tre färdiga par av CRB-fil
och Excel-mall i `exempel/` (byggda av `verktyg/bygg_exempel.py`, listade i `exempel/exempel.json`): Jägersro (ÖP 2023:s
utbyggnadsområde 28 som yta; A standardprojektet, B Jägersro BaU, C ÖP:s schablon där ytan bygger 3 500 bostäder), Malmö ÖP 2023
(36 utbyggnadsområden; A alla, B fokus 1, C fokus 2) och Gävle Bomhus (nio bebyggelseytor ur Översiktsplan Gävle stad 2025; planen
anger inga bostäder, så de sätts till 20 per hektar av ytan, ett antagande som ändras per yta i mallens blad 3b Ytor). Läs in
exemplet läser ytorna som under Karta & områden och mallen som under Hela projektet, i alla tre scenarierna; båda filerna går att
hämta. Varje fil som läses in sparas i sessionen och kan hämtas igen, en och en eller som zip, och följer med i Spara JSON under
Hela projektet (aldrig på servern). När en CRB-fil eller ytfil läses in visar appen om modellen har underlag för förändrad
markanvändning: per yta Ja (minst 95 % av ytan inom kolkartan för Malmö eller Gävle), Delvis eller Nej (utanför eller inget land
med data; då anges markövergångar under Indata), och vad utdraget saknar (Gävle: okalibrerad biomassa, ingen takandel och ingen skog
enligt NMD; bilar efter läget bara i Malmö). Översikt visar arbetsgången i åtta steg.

## CRB från Klimatanalys 3.0 och Klimatbudget

I Plan och CityScenario väljer du **Öppna fil** i sidopanelen och laddar upp en CRB-projektfil
(formatversion 1.x, provkörd med en export från Klimatanalys 3.0.4). I CityScenario ersätter importen det valda scenariot.
Välj datalager, kommun och byggperiod för objekt som saknar årtal. Granska **Byggnader** och **Anläggningsytor**
och välj sedan **Importera**. Varje import skapar ett nytt projekt med modellens standardantaganden.

**Kolet i marken (Malmö):** ligger CRB-ytorna i Malmö räknas kolförrådet under dem per 10 m-ruta med samma underlag och
regler som Malmö kolkarta 5.0: markkol (SOC 0–0,5 m) och förna och död ved (DOM) ur SLU:s markkolskartor 2023 och biomassa
ur SLU:s Skogliga grunddata (urvalet Vegetation). Under Indata → 3 Markanvändning väljer du hur stor andel av varje pool som
förloras (standard 100 %) och om biomassan ska ingå (standard nej). Förlusten bokförs under Förändrad markanvändning i jämn takt
under varje grupps byggår. Underlaget byggs med `python verktyg/hamta_kolkarta.py sökväg/Malmo_kolkarta`.

**Kolet i marken (Gävle och fler områden, 0.39.0):** kolkartan kan ha fler utdrag än Malmö. Gävle kommun finns i
`gemensamt/data/kolkarta/gavle/`, delat i plattor om 10 × 10 km (bara de plattor som en yta berör läses). Varje CRB-yta räknas
i det utdrag den ligger i; ytor utanför alla utdrag räknas med markövergångar som förut. Gävle bygger på öppna källor med
samma regler som Malmö: SLU:s markkolskartor 2023 (Gävleborgs länsfil, södra delen ur Uppsala läns), SGD2_BIO × 0,47 i urvalet
Vegetation (Sentinel-2 NDVI ≥ 0,5 ur 16 molnfria sommarscener 2024–2025, inte NMD byggnad eller vatten), NMD 2023 och kommunens
DeSO (SCB 2025) som gräns; hav (NMD 62) räknas inte som land. Skillnader mot Malmö: biomassan är inte kalibrerad (kolkartans
kalibrering gäller Malmös stadsträd), takandelen saknas än (OSM-byggnader; NMD tar bort rutor som är byggnader) och
percentilklasserna i kartlagret räknas bland Gävles egna landrutor. Bilmodellen Täthet och läge gäller bara Malmö.
Contains modified Copernicus Sentinel data 2024–2025. Byggs med `verktyg/kolkarta_omrade.py` (se skriptets hjälptext).

**Road2Zero och Malmö kolkarta speglar varandra (0.41.0, kolkartan 5.0):** samma scenario ger samma resultat i båda modellerna,
inom 0,5 % för markkol, förlorad skogstillväxt, bilar och budget (kontrollerat för alla 36 utbyggnadsområden i ÖP 2023, för fokus 1
och för varje område för sig; största skillnad 0,2 %). Det som är gemensamt:

* **Personbilarnas utsläppsbana** (`road2zero/personbilsbana.py`, `data/personbil_bana.csv`): livscykelfaktor per drivlina (ICCT 2025)
  där elbilarnas andel av körsträckan (raden `bev` i `utveckling.csv`) är kalibrerad så att bränsledelen per fordonskm följer
  Naturvårdsverkets scenario med beslutade styrmedel för inrikes transporter (KR2026, tabell 4, delat med trafikarbetet +0,87 %
  per år enligt Trafikverket), med reduktionsplikten 10 % (från 1 juli 2025). 214 g CO₂e per fordonskm 2026, 182 g 2030, 91 g 2040
  och 52 g 2050. Laddhybriderna ökar 2026–2030 och fasas ut till 2050 (fordonsflottans medellivslängd 16,9 år, Morfeldt m.fl. 2021).
  Banan byggs med `python verktyg/bygg_personbilsbana.py`, som också skriver OP:s index. Road2Zero-OP och kolkartan har valet
  *elektrifiering fem år senare*.
* **Halvårsregel** för hushåll, bilar och budget i båda modellerna: de som flyttar in under ett år räknas ett halvt år.
* **Förlorad skogstillväxt** (Framtida förlorat upptag): skog enligt NMD 2023:s skogsklasser på fastmark i den exploaterade ytan
  (nytt skikt `skog.bin.gz` i kolutdraget, `verktyg/hamta_kolkarta.py`) × Skogskolmodellen 10.6:s nettoupptag år 0–50 per hektar för
  klassens trädslag (`data/nmd_skog.csv`: tallskog = tall, granskog = gran, barrblandskog = barrskog, lövblandad barrskog och
  triviallövskog = blandskog, ädellövskog = bok; ålder 40 år) × andelen träd som tas bort. Den redovisas som egen delpost och räknas
  oavsett om biomassan ingår. Ytor utan skogsklasser (äldre filer) räknas som förut, per ton biomassakol, när biomassan räknas som utsläpp.
* **Skog som tas bort per yta** (0.42.0): en egen andel i procent per yta (tabellen i Karta & områden, kolumnen *Skog som tas bort (%)*
  i Excelmallens blad Ytor eller fältet `skog_bort` i CRB-filen) ersätter scenariots andel för ytans förlorade skogstillväxt, så att
  en yta kan spara en park eller ett trädbälte utan att andra ytor påverkas. Tomt = scenariots andel. Biomassan och markkolet följer
  scenariots andelar. Malmö kolkarta 5.1 har samma val per utbyggnadsområde.
* **Skogskurvorna** ur Skogskolmodellen 10.6 (södra Sverige, H100 24 m, förädlingsvinst 0 %), byggda med
  `node verktyg/bygg_skogskurvor.cjs <skogsmotor_10_6.js>`. Tidigare 10.4 med 20 % förädlingsvinst och bonitet 6.
* **Förädlingsvinst** är ett tillval för nyplanterad skog (Indata → Markövergångar, och Excel-mallen): 0 % som standard, 10, 15, 20
  eller 25 % (Skogforsk: dagens plantor 10–15 %, nya fröplantager 25–34 %).
* **Bilar per hushåll efter läget per yta:** varje yta i Karta & områden får täthet (bostäder per hektar av ytans area) och avstånd
  (medel över ytans hektarrutor till Malmö C) som i kolkartan, kolkartans regressionsmodell för bilar per hushåll och körsträckan för
  ytans DeSO (Vägvis B_gtfs). Mobiliteten räknas per yta med ytans egna hushåll och år.

**Ytor som bygger scenariot (0.41.0):** ytorna i en CRB-fil med översiktsplanens utbyggnadsområden har bostäder, arbetsplatser och
byggår. När kryssrutan *Ytorna bygger scenariot* är på (standard när ytorna har bostäder) ger de valda ytorna scenariots byggnader
(flerbostadshus = bostäder × BTA per hushåll, kontor = arbetsplatser × m² per arbetsplats), hushåll, bilar, markkol och skog, var och en
med sin egen byggperiod. Karta & områden visar resultatet per yta. Excel-mallen har bladet *3b Ytor* med en rad per yta: bostäder,
arbetsplatser, byggår och egna bilar per hushåll eller km per bil går att ändra, och kolumnerna Scenario A–C kryssas för urvalet.
Läget (täthet, avstånd, bilar per hushåll och km per bil efter läget) och kolet visas som information. Mallen läggs ovanpå CRB-filen,
som ger kartan och kolet.

**Ytor per scenario (CityScenario, 0.40.0):** under Karta & områden går det att läsa in en CRB-fil med planerade ytor
(till exempel översiktsplanens utbyggnadsområden, objektklass Mark) en gång och välja vilka ytor som hör till scenario A, B
och C, i en tabell eller genom att klicka på ytan i kartan. Kolet i marken räknas per yta ur kolkartan (Malmö eller Gävle).
De valda ytorna blir scenariots exploaterade yta under Förändrad markanvändning och ersätter CRB-importens yta; utan valda ytor
gäller CRB-importen. Byggåren är förvalda till scenariots byggår och kan ändras per scenario. Utan *Ytorna bygger scenariot* kommer byggnader, BTA
och övriga indata som förut från scenariots egen fil (CRB, ritning, JSON eller Excel-mallen). Ytorna och valet sparas i scenariot
(`mark.karta.omraden`), också med Spara allt och i Excel. Lägg inte samma mark som markövergång, då räknas den två gånger.

**Karta och bilar (Malmö):** Karta & områden visar ytorna på OpenStreetMap (DeSO-gränserna tänds vid behov) och kolet
i marken per 10 m-ruta. Under Indata → 4 Mobilitet väljs bilar per hushåll som kommunens värde, täthet och läge (kolkartans
statistiska modell över Malmös DeSO), värdet i områdets DeSO i dag, P-tal eller eget värde, och körsträckan som kommunens
värde, Vägvis skattning per DeSO (kollektivtrafik, avstånd till centrum och dagligvaror, inkomst) eller eget värde.

**Klimatbudget för den exploaterade ytan:** sidan Klimatbudget visar som standard utsläppen från förändrad markanvändning och
hushållens bilar mot den del av de nya invånarnas klimatbudget som mark och trafik får (Konsumtionskompassen 2022: trafik 10,4 %,
mark 5,1 %), med samma metod och förval som Malmö kolkarta (Weber m.fl. 2026, 1,7 °C, metan −30 %, till och med 2050).
Forster m.fl. 2026, andra temperaturer, Skånes eller Sveriges andelar och egna andelar går att välja. Sedan 0.23.0 kan alla
klimatkategorier tas med, var och en med en förifylld andel av budgeten (Konsumtionskompassen) som går att ändra. I CityScenario visas de tre
scenarierna sida vid sida.

**Gränssnitt i CityScenario (0.22.0):** som Malmö kolkarta, med en mörkgrön rubrik överst (Road2Zero-logotypen,
sidans namn och modellversionen), flikarna därunder och resultatet i korthet (ett kort per scenario: nettoutsläpp, BTA, invånare och hur många gånger
ytans budget mark och trafik tar) högst upp på varje sida. Sidopanelen har en filruta per scenario: en CRB-, JSON- eller Excelfil i rutan för A läses till scenario A, och så vidare.
Malmös DeSO-gränser är klippta mot land och går inte ut i havet (0.22.2).
Resultaten redovisas i tre enheter (0.22.5): t CO₂e för hela den exploaterade ytan, t CO₂e per invånare vid full utbyggnad och
kg CO₂e per m² BTA, alla som summa över perioden, och t CO₂e per invånare och år (0.22.6). Jämförelsen har ett val av enhet
för diagram och tabell och ett reglage för ett enskilt år med staplar per klimatkategori det året.
Sedan 0.34.0 ingår Byggnad och Energi i alla enheter, även per invånare och per person, i tabeller och diagram i alla flikar
(0.25.0–0.33.2 tog bort dem där). De hör till bebyggelsen (bostäder, kontor, skolor) och visas därför också i kg CO₂e per m² BTA.
Klimatbudget för den exploaterade ytan (0.26.0) har samma val av enhet som Jämförelsen och kryssrutor för vilka scenarier som
visas. Per invånare och år visas diagrammet år för år; i de andra enheterna ackumulerat. Antalet gånger budgeten beror inte på enheten.
Sedan 0.27.0 visas alla klimatkategorier som kort i vald enhet, och diagrammet visar kvar av budgeten år för år som staplar
(negativa när budgeten är förbrukad). En förklaring av kolumnen Post i fotavtrycket visar hur andelarna räknas. Sedan 0.27.1 redovisas Byggnad och Energi i Klimatbudget
i samma enhet som övriga kategorier, även per invånare.
CRB-importen (0.24.1) tar med filens byggpåverkan och köpta energi per m² BTA och förväljer bilar per hushåll efter täthet och
läge och körsträcka per DeSO för ytor i Malmö.

Planerade byggnader sammanställs efter typ, material och byggperiod. Filens BTA summeras i m².
För byggnader som saknar BTA visas känd BYA som stöd. Ange deras sammanlagda BTA separat.
Anläggningsytorna räknas med vald ytschablon. Exempelvis föreslås bostadsgård för kvartersytor och park för planteringsstråk.
Vattenytor och okända typer lämnas för eget typval. Förhandsgranskningen visar även objekt som faller bort på grund av status,
scenarioalternativ eller objektklass. Välj ett lager i taget när flera beskriver alternativa planer för samma yta.

Under **Indata → Importunderlag från CRB** finns mängder, typval och kompletteringar vid importen.
Road2Zero räknar själv från dessa mängder. Exporterade resultatsummor och kartpolygoner ingår inte i omräkningen.
Komplettera exempelvis tidigare markanvändning, masshantering, energival och mobilitet under Indata.

Menysidan **Klimatbudget** har två underlag. **Aktivt projekt** följer projektets befolkning, byggperiod, utsläpp
och budgetinställningar. **Malmö kolkarta** öppnar originalets interaktiva Malmöanalys med områdesval, etappindelning,
markkol, biomassa, vägtrafik, temperaturmål, budgetbanor och CSV-export. Den använder Malmö ÖP:s geografiska underlag.

Öppna kolkartans ZIP-arkiv i budgetvyn en gång per session. Version 5.1 stöds (revision `7defa56`; egen andel skog som tas bort per område, som Road2Zero 0.42.0),
liksom 5.0 (revision `da17443`; samma bana för personbilarna, halvårsregel och förlorad skogstillväxt som Road2Zero 0.41.0) och 4.20 (Malmo_kolkarta, revision `d276815`). Road2Zero läser budgetsidans filer direkt ur arkivet. Kartunderlaget lagras i användarens Streamlit-session.
För en installation där budgetunderlaget ska finnas för alla appens användare kan driftansvarig peka miljövariabeln
`R2Z_MALMO_KOLKARTA` på en separat mapp med den versionen av kolkartan. Då öppnas fliken direkt.

## Road2Zero-OP

Varje stad eller plan är ett projekt i `op/projekt/<id>/` med `projekt.json` (namn, kommun, rubriker) och `data/`. Appen visar en
rullista när det finns fler än ett projekt. Sidan **Underlag** laddar ned underlaget eller läser in nya energideklarationer.

Lägg till en stad:
1. Kopiera `op/projekt/malmo_op/` till `op/projekt/<ny_id>/` och ändra `projekt.json`.
2. Byt filerna i `data/kalla/` (DeSO-gränser, energideklarationer, OSM-byggnader, utbyggnadsområden, Vägvis-underlag för kommunen).
3. Bygg underlaget med projektet valt: `R2Z_OP_PROJEKT=op/projekt/<ny_id> python op/tools/build_energi.py` (och de andra skripten i
   `op/tools/`; `node op/tools/build_mobilitet.js` för mobiliteten).
4. Läs igenom texterna i `op/app/app.js`, som på några ställen gäller Malmö.

## Byggbeståndet

Varje rad är en andel av byggbeståndet: en byggnadstyp, en stomme och en BTA, med egen energiklass, andel fjärrvärme och värmepump för fastighetsvärmen, valfri egen köpt el och fjärrvärme per m² BTA, och solceller. Byggpåverkan och energi hör alltså alltid till samma BTA.

- **Stomme:** Generisk (= Betong BAU), Betong BAU, Betong BÄST, Stål BAU, Stål BÄST, Trä BAU eller Trä BÄST. Rullistan visar förifylld byggpåverkan i kg CO2e/m² BTA för den valda byggnadstypen (A1–A5) ur Tabell A utökad, med SBUF-kategori/proxy och startankare (BAU = SBUF 14381 Insteg, BÄST = SBUF 14381 Färdplan; startvärden enligt Malmqvist m.fl. 2023). Tabellens värde gäller 2026 och följer stommens index under Antaganden & scenario → Emissionsfaktorer över tid för året då BTA:n blir klar.
- **Kolinlagring i trästomme:** för Trä BAU och Trä BÄST räknas −(BTA × v × F_produkt) som negativt utsläpp, fördelat över byggtiden. F_produkt är bundet kol per m³ enligt EN 16449: stomvirke 720,7, limträ 786,0 och KL-trä 680,7 kg CO2/m³. Schablon: stomvirke för Trä BAU, limträ för Trä BÄST och v = 0,25 m³/m² BTA (modellval; Dodoo m.fl. 2026 anger 0,15). Både träprodukt och mängd virke kan väljas.
- **Energi:** energiklassen ger köpt fjärrvärme och el per m² Atemp för byggnadstypens kategori i Boverkets byggregler. Klass C motsvarar nybyggnadskravet och är förvald. Fastighetsvärmen delas mellan fjärrvärme och värmepump (el) i procent. Egen köpt el och egen köpt fjärrvärme anges per m² BTA och ersätter klassens värden. Garage, industri och övriga byggnader är uppvärmda eller ouppvärmda och har bara el.
- **Utbyggnadstakt:** färdigställd BTA per år och andel; jämn, framtung, baktung eller egen tabell.

Formuläret *Lägg till byggbestånd* fördelar en byggnadstyps BTA på flera stommar, och varje rad blir en egen andel med egna energival.

## Emissionsfaktorer över tid

Varje faktor har ett startvärde som gäller 2026 och en årlig förändring i procent per period: 2027–2030, 2031–2035, 2036–2040, 2041–2045, 2046–2050, 2051–2060, 2061–2070 och 2071–2100. Negativt värde betyder minskning. Elbilar och laddhybrider ökar i procentenheter av körsträckan per år och kan tillsammans bli högst 100 %.

| Faktor | Standard | Källa |
|---|---|---|
| Byggpåverkan per stomme | Kurvorna i Tabell A utökad (SBUF 14381 till 2035, försiktig extrapolering till 2070, därefter 0 %); Generisk följer Betong BAU | Tabell A utökad, SBUF 14381 |
| Anläggning | Samma som Betong BAU | Modellval enligt beställning |
| El, tre val | **Boverket** (standard): 37 g CO2e/kWh, EU:s referensscenario 2020 till 2050, därefter samma takt. **IEA handelskorrigerad**: 26 g CO2e/kWh med livscykel och nätförluster, −6,68 % per år 2027–2030 och därefter −3,7 %. **Eget startvärde**: användarens värde, Sveriges WEM-prognos (−8,2 % per år 2027–2030, −1,69 %, −0,91 %, därefter 0 %) | Boverket; EU Reference Scenario 2020; IEA timdata 2025/26 och Electricity 2026; Naturvårdsverket 2025 (WEM) |
| Fjärrvärme | Malmö/Burlöv 107,7 g CO₂e/kWh med 0 eller 1 % minskning (1 % förval i Jägersro och i de tre Malmöfallen), även med CCS från 2030 eller 2035. Sverige 55,4 g med 0, 2 eller 4 %. Egen bana har redigerbart startvärde och periodtakter. | Energiföretagen 2025, Naturvårdsverket 2026, Sysav och modellantaganden |
| Bilproduktion och övrig konsumtion | Global elens klimatfaktor −3,7 % per år | IEA Electricity 2026 |
| Elbilar (0.41.0) | +3,26, +3,79, +4,92, +2,18 och +1,57 procentenheter per år 2027–2050, så att bränslet per fordonskm följer Naturvårdsverkets scenario med beslutade styrmedel; 100 % 2060 | Naturvårdsverket KR2026, tabell 4; Trafikverket 2025; Trafikanalys |
| Laddhybrider (0.41.0) | +1,7 procentenheter per år 2027–2030, därefter −1,12 till 0 % 2050 | Trafikanalys; Morfeldt m.fl. 2021 (medellivslängd 16,9 år) |
| Reduktionsplikt (0.41.0) | 10 % biodrivmedel i bensin och diesel (fossil andel 0,87 och 0,88) | Riksdagen, från 1 juli 2025 |
| Bilar per hushåll, körsträcka, förbränningsbilar | 0 % | Användarval |
| Matkonsumtion | −1,73 % per år | Naturvårdsverket: livsmedel per person −23 % 2008–2023 |
| Flyg | 0,60 t CO2e per invånare 2026 (höghöjdsfaktor 1,7); −1,9 till −4,4 % per år till 2050, sedan −1,5 %. Härledning, korskontroller och frågor och svar: Metod & källor, `flyg_underlag.csv` | ReFuelEU Aviation (hållbart flygbränsle 6–70 %) och bränsleeffektivitet (IATA) |
| Offentlig sektor | −5,74 % per år 2027–2030, −13,96 % per år 2031–2050, därefter 0 % | EU:s klimatlag: −55 % 2030, −90 % 2040; EEA 2025 |

Fjärrvärmebanan väljs per scenario under Antaganden & scenario → Emissionsfaktorer över tid. För de sju banorna gäller basvärdet till och med 2026. Första minskningen görs 2027 och 2050 års värde används även efter 2050. CCS får halvt genomslag första året. Med Egen kurva anges startvärde, minskning i procent av startvärdet, form (linjär, exponentiell med samma procent varje år eller logaritmisk med det mesta tidigt) och mellan vilka år minskningen sker; förvalet 50 % 2027–2050 är ett modellval. Vid rättvis jämförelse med fasta faktorer används den valda banans basvärde.

Elvalet görs under Antaganden & scenario → Emissionsfaktorer över tid och gäller hela modellen: byggnadernas el, elbilarnas laddning och solel. Samma tre val finns i Road2Zero-OP och i Vägvis 2.4.0. IEA-värdet bygger på IEA:s handelskorrigerade timvärden för Sverige juli 2025–juni 2026 (9,4 g CO2/kWh vid förbränning, viktat med SCB:s elanvändning) plus livscykel för vatten-, kärn-, vind- och solkraft och nätförluster. Äldre sparade filer med eget startvärde öppnas som Eget startvärde med sin tidigare kurva.

## Arbeta med Claude Code

- `CLAUDE.md` innehåller modellbesluten och arbetsreglerna för alla tre modeller. Claude Code läser filen i början av varje session.
- `.claude/skills/uppdatera-tabell-a/` är en projekt-skill: skriv `/uppdatera-tabell-a` när en ny version av Tabell A utökad ska
  läsas in.
- Claude arbetar på en egen gren och pushar den; du godkänner sammanslagningen till `main`.

## Tester

```bash
pip install -r requirements-dev.txt
python -m pytest -q              # motor, gränssnitt, Excel, DeSO-underlag och Road2Zero-OP:s sidbygge
node op/tests/test_model.js      # Road2Zero-OP:s beräkningar
```

## Spara och öppna indata

Indata sparas som JSON eller Excel från sidopanelen och kan öppnas igen. Filen innehåller modellversionen. Nycklar som saknas fylls
med standardvärden när filen öppnas, så att äldre filer fortsätter att fungera. Egna nycklar, till exempel en `dokumentation` med
källor och antaganden, behålls i JSON. Resultatexporten (Excel) har också indata i bladet Indata, en JSON-rad per rad.

I CityScenario läses en scenariofil i scenariots ruta i sidopanelen (A, B eller C) eller i rutan för hela projektet. Hamnar den
i rutan för ytor under Karta & områden känns den igen och kan läsas in till det valda scenariot därifrån (0.44.1). Analysen som
laddas ner från fliken Osäkerhet är en resultatfil och kan inte läsas in som indata; inläsningen säger då vilken fil som behövs.

## Färdiga fall

`fall/vastra_hamnen.json` (2000–2050), `fall/varvsstaden.json` (2020–2050) och `fall/jagersro_smt.json` (2030–2050) kan öppnas som vanliga filer (`fall/malmofallen.json` har alla tre och läses till A, B och C); appen visar dem inte längre som färdiga fall. Alla tre har samma schabloner för arbetsplatser, närservice, mobilitetshus, gator och fjärrvärme. Fjärrvärmen följer den lokala banan för Malmö/Burlöv, 107,7 g CO₂e/kWh med 1 % årlig minskning från 2027 (sedan 0.36.1 i alla tre; tidigare bara i Jägersro SMT). Varje fil har en `dokumentation` med källor, kalibrering och status per andel (Uppgift, Kalibrerat eller Antagande). Varje fall har också förslag på de DeSO det ligger i (kontrollera på kartan). Filerna byggs av `python verktyg/bygg_malmofall.py`; ändra skriptet och kör det igen för att uppdatera fallen.

## Jämföra stadsdelar

```bash
python verktyg/jamfor_stadsdelar.py fall/a.json fall/b.json fall/c.json --referens 3 --ut jamforelse.xlsx
```

Samma beräkning som sidan Rättvis jämförelse i Road2Zero-CityScenario. Verktyget delar nivå 1 på funktion: bostäder och närservice (skolor) per invånare, verksamheter per arbetsplats (20 m² BTA per arbetsplats); parkering, anläggning, mark och stadsträd fördelas efter BTA. Det räknar både med lika förutsättningar (alla emissionsfaktorer på 2026 års nivå, så att bara utformningen skiljer) och med faktisk tidpunkt. Engångsutsläpp fördelas på 50 år och läggs till ett års drift vid full utbyggnad. Den standardiserade stadsdelen väger varje stadsdels intensitet per m² med referensfallets fördelning mellan bostäder och verksamheter.

## Befintliga stadsdelar

Startåret kan sättas från 1990, så att en stadsdel kan räknas från första spadtaget. År före 2026 använder startvärdena 2026 för alla emissionsfaktorer (ingen bakåtskrivning), så utsläppen före 2026 blir en undre skattning. Klimatbudgeten börjar 2026; jämför därför också perioden från 2026 när fall med olika startår jämförs.
