# Underlag

Källfiler som skripten i `verktyg/` läser. Filerna visas aldrig i appen; appen hänvisar till de publicerade källorna i
`road2zero/data/referenser.csv`.

| Fil | Läses av | Ger |
|---|---|---|
| `tabell_a_utokad.xlsx` | `python verktyg/las_tabell_a.py` | Startvärden per byggnadstyp och stomme, reduktionskurvor och standardtakter för byggpåverkan |
| `jagersro_underlag.xlsx` | `python verktyg/jagersro.py` | BTA och byggnadsarea per objekt för standardprojektet |
| `jagersro_markyta.webp` | `python verktyg/jagersro.py` | Planskissen med markyta per kategori; ytorna mäts pixelvis och skalas till 401 000 m² |
| `gavle_bomhus_bebyggelseytor.zip` | `python verktyg/bygg_exempel.py` | Bebyggelseytor i Bomhus ur Översiktsplan Gävle stad 2025 (antagen 2009-04-27), shapefil i SWEREF 99 16 30; användarens fil, 2026-12-23 |

Byt ut filen mot en ny version med samma bladnamn och kör skriptet och testerna. Håll repot privat om filerna inte ska vara offentliga.
