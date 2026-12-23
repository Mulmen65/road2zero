"""Färdiga exempel (0.45.0): par av CRB-fil med ytor och Excel-mall för indata i mappen exempel/, listade i exempel.json.

Ett exempel läses in samma väg som när användaren lägger filerna själv i CityScenario: CRB-filens ytor under Karta & områden
(alla scenarier, med kolet och skogen per 10 m-ruta, läget och underlaget för förändrad markanvändning) och sedan Excel-mallen
i rutan för hela projektet, som väljer ytor och indata för scenario A, B och C. Filerna byggs av verktyg/bygg_exempel.py.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from road2zero import omraden
from road2zero.excel_mall import lasa_mall, ovanpa
from road2zero.scenario import tomt

from . import kolkarta

MAPP = Path(__file__).resolve().parents[1] / "exempel"
NAMN = ["A", "B", "C"]


def lista() -> list[dict]:
    """Exemplen i den ordning de visas: id, namn, beskrivning, kommun, crb, excel (sökvägar i exempel/) och scenarier."""
    f = MAPP / "exempel.json"
    if not f.is_file():
        return []
    return [e for e in json.loads(f.read_text(encoding="utf-8"))["exempel"]
            if (MAPP / e["crb"]).is_file() and (MAPP / e["excel"]).is_file()]


def hamta(eid: str) -> dict:
    for e in lista():
        if e["id"] == eid:
            return e
    raise KeyError(f"Exemplet {eid} finns inte.")


def filer(eid: str) -> tuple[tuple[str, bytes], tuple[str, bytes]]:
    """(filnamn, innehåll) för exemplets CRB-fil och Excel-mall."""
    e = hamta(eid)
    c, x = MAPP / e["crb"], MAPP / e["excel"]
    return (c.name, c.read_bytes()), (x.name, x.read_bytes())


def ytor_till(scen: dict, ytor: list[dict], fil: str, kommunkod: str | None = None) -> None:
    """Lägger ytfilens ytor i scenariot som filrutan under Karta & områden gör."""
    omraden.satt_ytor(scen, copy.deepcopy(ytor), fil)
    g = scen.setdefault("geografi", {})
    if kommunkod and not g.get("deso"):
        g["kommunkod"] = kommunkod


def scenarier(eid: str, fb, ytor: list[dict] | None = None, kommunkod: str | None = None) -> tuple[dict[str, dict], list[str]]:
    """Exemplets tre scenarier, inlästa från tomma scenarier: ytorna först, sedan mallen ovanpå (ifyllda celler går före).
    ytor kan ges om de redan är lästa (appen cachar läsningen). Returnerar scenarierna och mallens varningar."""
    (cnamn, cdata), (_, xdata) = filer(eid)
    ytor = ytor if ytor is not None else kolkarta.las_ytfil(cdata)
    ra = lasa_mall(xdata, fb)
    ut, varningar = {}, []
    for sid in NAMN:
        s = tomt(fb)
        s["projekt"]["namn"] = f"Scenario {sid}"
        ytor_till(s, ytor, cnamn, kommunkod)
        if sid in ra:
            s, v = ovanpa(s, ra[sid], fb)
            kolkarta.uppdatera_bilmodell(s)
            kolkarta.uppdatera_lage(s)
            varningar += [f"Scenario {sid}: {x}" for x in v]
        ut[sid] = s
    return ut, varningar
