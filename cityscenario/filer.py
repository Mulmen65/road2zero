"""Inlästa filer (0.45.0): originalen till de CRB-, ritnings-, JSON- och Excelfiler som har lästs in, så att de kan hämtas igen.

Filerna sparas per fack: scenario A, B och C (filer lästa till ett scenario), hela projektet (filer som gäller alla tre, till
exempel Excel-mallen med A–C) och ytorna under Karta & områden. Den senaste filen av varje sort (CRB, ritning, JSON, Excel)
behålls per fack. Filerna finns bara i sessionen och i projektfilen som sparas med Spara JSON under Hela projektet, aldrig på
servern: Streamlit Community Cloud sparar inget mellan sessioner, och andra användare ska inte se dem.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import zipfile
from zoneinfo import ZoneInfo

import streamlit as st

ss = st.session_state
FACK = ["A", "B", "C", "projekt", "ytor"]
RUBRIK = {"A": "Scenario A", "B": "Scenario B", "C": "Scenario C", "projekt": "Hela projektet", "ytor": "Ytor (Karta & områden)"}
SORT = {".crb": "CRB", ".dwg": "ritning", ".dxf": "ritning", ".json": "JSON", ".xlsx": "Excel"}
TZ = ZoneInfo("Europe/Stockholm")


def sort(namn: str) -> str:
    n = namn.lower()
    return next((v for k, v in SORT.items() if n.endswith(k)), "fil")


def _alla() -> dict:
    return ss.setdefault("filer", {})


def minns(fack: str, namn: str, data: bytes) -> None:
    """Sparar en inläst fil i facket; en äldre fil av samma sort i facket ersätts."""
    lista = _alla().setdefault(fack, [])
    s = sort(namn)
    lista[:] = [f for f in lista if f["sort"] != s]
    lista.append({"namn": namn, "sort": s, "tid": dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M"), "data": bytes(data)})


def glom(fack: str) -> None:
    _alla().pop(fack, None)


def lista(fack: str) -> list[dict]:
    return list(_alla().get(fack) or [])


def finns() -> bool:
    return any(_alla().get(f) for f in FACK)


def zip_alla() -> bytes:
    """Alla inlästa filer i en zip, en mapp per fack."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fack in FACK:
            for f in lista(fack):
                z.writestr(f"{RUBRIK[fack]}/{f['namn']}", f["data"])
    return buf.getvalue()


def till_paket() -> dict:
    """Filerna för projektfilen (JSON), med innehållet som base64."""
    return {fack: [{**{k: v for k, v in f.items() if k != "data"}, "data": base64.b64encode(f["data"]).decode("ascii")}
                   for f in lista(fack)] for fack in FACK if lista(fack)}


def fran_paket(d: dict | None) -> None:
    """Läser tillbaka filerna ur en sparad projektfil. En projektfil utan filer tömmer listan."""
    ss["filer"] = {}
    for fack, poster in (d or {}).items():
        if fack not in FACK:
            continue
        for p in poster or []:
            try:
                ss["filer"].setdefault(fack, []).append({"namn": str(p["namn"]), "sort": str(p.get("sort") or sort(p["namn"])),
                                                         "tid": str(p.get("tid") or ""), "data": base64.b64decode(p["data"])})
            except (KeyError, ValueError, TypeError):
                continue


def knappar(behallare, fack: str, nyckel: str) -> None:
    """En hämtknapp per inläst fil i facket."""
    for i, f in enumerate(lista(fack)):
        behallare.download_button(f"Hämta {f['namn']}", data=f["data"], file_name=f["namn"], mime="application/octet-stream",
                                  width="stretch", key=f"hamta_{nyckel}_{fack}_{i}",
                                  help=f"{f['sort']}-filen som lästes in {f['tid']}")
