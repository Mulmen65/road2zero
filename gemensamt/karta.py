"""Karta med DeSO-områden och OpenStreetMap i bakgrunden, gemensam för Road2Zero-Plan och Road2Zero-CityScenario.

Kartan är en Streamlit-komponent (st.components.v2) med Leaflet 1.9.4 inbäddat, så att den fungerar utan extra paket.
Bakgrundskartan hämtas från OpenStreetMap i användarens webbläsare. Ett klick på en DeSO skickas tillbaka till Python,
där sidan bestämmer vad klicket gör (till exempel lägger till eller tar bort DeSO i planområdet).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from . import geodata

MAPP = Path(__file__).resolve().parent / "leaflet"
OSM = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>-bidragsgivare'

_JS = r"""
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const L = window.L;
  let rot = parentElement.querySelector('.r2z-karta');
  if (!rot) {
    rot = document.createElement('div');
    rot.className = 'r2z-karta';
    parentElement.appendChild(rot);
  }
  rot.style.height = data.hojd + 'px';
  let s = parentElement.__r2z;
  if (!s || s.sig !== data.sig) {
    if (s) { s.map.remove(); }
    const map = L.map(rot, { scrollWheelZoom: false, zoomSnap: 0.25 });
    L.tileLayer(data.osm, { maxZoom: 19, attribution: data.attr }).addTo(map);
    const lager = {};
    const grupp = L.featureGroup();
    for (const o of data.omraden) {
      const delar = o.ringar.map(r => [r.map(p => [p[1], p[0]])]);
      const poly = L.polygon(delar, { weight: 0.7, color: '#4b6b64', fillOpacity: 0.03, fillColor: '#ffffff' });
      poly.bindTooltip(o.tips, { sticky: true, direction: 'top', className: 'r2z-tips' });
      poly.on('click', () => { if (s && s.valbar) { setTriggerValue('klick', o.kod + '|' + Date.now()); } });
      poly.addTo(grupp);
      lager[o.kod] = poly;
    }
    const legend = L.control({ position: 'bottomleft' });
    legend.onAdd = () => { const d = L.DomUtil.create('div', 'r2z-legend'); return d; };
    legend.addTo(map);
    const info = L.control({ position: 'topright' });
    info.onAdd = () => L.DomUtil.create('div', 'r2z-info');
    info.addTo(map);
    s = parentElement.__r2z = { sig: data.sig, map, lager, grupp, legend, info, anpassad: false, ytor: null, bild: null, val: null };
    setTimeout(() => map.invalidateSize(), 50);
  }
  s.valbar = data.valbar;
  if (data.visaDeso && !s.map.hasLayer(s.grupp)) { s.grupp.addTo(s.map); }
  if (!data.visaDeso && s.map.hasLayer(s.grupp)) { s.map.removeLayer(s.grupp); }
  if (s.bild) { s.map.removeLayer(s.bild); s.bild = null; }
  if (data.bild) {
    s.bild = L.imageOverlay(data.bild.url, data.bild.granser, { opacity: data.bild.opacitet ?? 0.85, className: 'r2z-raster' }).addTo(s.map);
  }
  if (s.ytor) { s.map.removeLayer(s.ytor); s.ytor = null; }
  if (data.ytor && data.ytor.length) {
    s.ytor = L.featureGroup().addTo(s.map);
    for (const y of data.ytor) {
      L.geoJSON(y.geojson, {
        style: f => ({ color: y.farg, weight: f.properties.klass === 'byggnad' ? 1.6 : 1.0,
                       fillColor: y.farg, fillOpacity: data.bild ? 0.0 : (f.properties.klass === 'byggnad' ? 0.55 : 0.22) }),
        onEachFeature: (f, l) => l.bindTooltip(`<b>${y.namn}</b><br>${f.properties.grupp || ''}`,
                                               { sticky: true, direction: 'top', className: 'r2z-tips' })
      }).addTo(s.ytor);
    }
  }
  if (s.val) { s.map.removeLayer(s.val); s.val = null; }
  if (data.val && data.val.geojson && data.val.geojson.features.length) {
    s.val = L.geoJSON(data.val.geojson, {
      style: f => ({ color: f.properties.vald ? data.val.farg : '#3c4a46', weight: f.properties.vald ? 2.6 : 1.6,
                     dashArray: f.properties.vald ? null : '5 4', fill: true, fillColor: '#ffffff', fillOpacity: 0.0 }),
      onEachFeature: (f, l) => {
        l.bindTooltip(f.properties.tips, { sticky: true, direction: 'top', className: 'r2z-tips' });
        l.on('click', () => setTriggerValue('klick', 'yta:' + f.properties.id + '|' + Date.now()));
      }
    }).addTo(s.map);
  }
  const ie = s.info.getContainer();
  ie.innerHTML = data.info || '';
  ie.style.display = data.info ? 'block' : 'none';
  const farg = {};
  for (const g of data.lager) { for (const kod of g.koder) { (farg[kod] = farg[kod] || []).push(g.farg); } }
  const valda = [];
  for (const [kod, poly] of Object.entries(s.lager)) {
    const f = farg[kod];
    if (f) {
      poly.setStyle({ weight: 2.4, color: f[0], fillColor: f[0], fillOpacity: f.length > 1 ? 0.5 : 0.32,
                      dashArray: f.length > 1 ? '6 4' : null });
      poly.bringToFront();
      valda.push(poly);
    } else {
      poly.setStyle({ weight: 0.7, color: '#4b6b64', fillColor: '#ffffff', fillOpacity: 0.03, dashArray: null });
    }
  }
  const el = s.legend.getContainer();
  const fmt = x => x.toLocaleString('sv-SE', { maximumFractionDigits: 1 });
  el.innerHTML = (data.visaDeso ? data.lager.filter(g => g.koder.length).map(g =>
    `<div><span style="background:${g.farg}"></span>${g.namn}</div>`).join('') : '') +
    (data.ytor || []).map(y => `<div><span style="background:${y.farg}"></span>${y.namn}</div>`).join('') +
    (data.bild ? `<div class="r2z-rubrik">${data.bild.namn}, t C/ha</div>` + data.bild.farger.map((f, i) =>
      `<div><span style="background:${f}"></span>${i === 0 ? '≤ ' + fmt(data.bild.klasser[0]) :
        i === data.bild.farger.length - 1 ? '> ' + fmt(data.bild.klasser[i - 1]) :
        fmt(data.bild.klasser[i - 1]) + '–' + fmt(data.bild.klasser[i])}</div>`).join('') : '') +
    (data.valbar && data.visaDeso ? '<div class="r2z-hint">Klicka på en DeSO för att lägga till eller ta bort den.</div>' : '') +
    (s.val ? '<div class="r2z-hint">Streckade ytor går att välja: klicka för att lägga till eller ta bort.</div>' : '');
  el.style.display = el.innerHTML ? 'block' : 'none';
  if (!s.anpassad || s.fokus !== data.fokus) {
    const b = s.val ? s.val.getBounds() : s.ytor ? s.ytor.getBounds() : valda.length ? L.featureGroup(valda).getBounds() : s.grupp.getBounds();
    if (b.isValid()) { s.map.fitBounds(b, { padding: [24, 24], maxZoom: s.val || s.ytor || valda.length ? 16 : 13 }); }
    s.anpassad = true; s.fokus = data.fokus;
  }
  setTimeout(() => s.map.invalidateSize(), 50);
}
"""

_CSS = """
.r2z-karta {width: 100%; border-radius: 12px; border: 1px solid #dce3de; overflow: hidden; background: #eef2ef;}
.r2z-legend {background: rgba(255,255,255,.94); border-radius: 8px; padding: 8px 10px; font: 12px/1.45 system-ui, sans-serif;
  color: #283f44; box-shadow: 0 1px 4px rgba(0,0,0,.15); max-width: 260px;}
.r2z-legend span {display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 7px; vertical-align: -1px;}
.r2z-hint {color: #647579; margin-top: 3px;}
.r2z-tips {font: 12px/1.4 system-ui, sans-serif; color: #183b3b;}
.r2z-rubrik {font-weight: 600; margin-top: 4px;}
.r2z-raster {image-rendering: pixelated;}
.r2z-info {background: rgba(255,255,255,.95); border-radius: 10px; padding: 10px 12px; font: 12px/1.45 system-ui, sans-serif;
  color: #17211d; box-shadow: 0 1px 2px rgba(16,40,32,.06), 0 1px 8px rgba(16,40,32,.08); border: 1px solid #dde3e0; max-width: 270px;}
.r2z-info h4 {margin: 0 0 4px; font-size: 12px; color: #5b6762; font-weight: 600;}
.r2z-info .tal {font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums;}
.r2z-info table {border-collapse: collapse; width: 100%; margin-top: 4px;}
.r2z-info td {padding: 1px 0;} .r2z-info td + td {text-align: right; font-variant-numeric: tabular-nums;}
"""


@st.cache_resource
def _komponent():
    js = (MAPP / "leaflet.js").read_text(encoding="utf-8") + "\n" + _JS
    css = (MAPP / "leaflet.css").read_text(encoding="utf-8") + _CSS
    return st.components.v2.component("road2zero_karta", js=js, css=css, isolate_styles=False)


def _sv(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def _tips(d: dict) -> str:
    return (f"<b>{d['kod']}</b><br>{d['namn']}<br>{_sv(d['invanare'])} invånare · {_sv(d['hushall'])} hushåll<br>"
            f"{_sv(d['bilar_per_hushall'], 2)} bilar per hushåll · {_sv(d['km_per_bil'])} km per bil")


def karta(kommuner: list[str], lager: list[dict], *, nyckel: str, valbar: bool = False, on_klick=None, hojd: int = 540,
          fokus: str = "", visa_deso: bool = True, ytor: list[dict] | None = None, bild: dict | None = None,
          info: str = "", val: dict | None = None) -> str | None:
    """Ritar kommunernas DeSO med lagren ovanpå.

    lager: [{"namn": "Planområdet", "farg": "#167567", "koder": ["1280C1780", ...]}].
    valbar: klick på en DeSO anropar on_klick (som kan läsa DeSO-koden med klickad(nyckel)).
    fokus: ändras värdet zoomar kartan om till lagren.
    visa_deso: DeSO-gränserna ritas (annars bara bakgrundskartan och ytorna).
    ytor: [{"namn": "Scenario A", "farg": "#2a78d6", "geojson": FeatureCollection}] (exploaterade ytor ur CRB).
    bild: rasterlager ur kolkarta.rasterbild(); info: HTML i rutan uppe till höger.
    val: {"geojson": FeatureCollection, "farg"} med ytor att välja (properties id, vald, tips); ett klick ger "yta:<id>".
    Returnerar koden för den DeSO som klickades i den här körningen, annars None."""
    kommuner = [k for k in dict.fromkeys(kommuner) if k]
    omraden = [{"kod": d["kod"], "ringar": d["ringar"], "tips": _tips(d)} for k in kommuner for d in geodata.deso(k)]
    data = {"omraden": omraden, "lager": [{**g, "koder": geodata.giltiga(g["koder"])} for g in lager], "valbar": valbar,
            "hojd": hojd, "sig": ",".join(kommuner), "fokus": fokus, "osm": OSM, "attr": OSM_ATTR,
            "visaDeso": visa_deso, "ytor": ytor or [], "bild": bild, "info": info, "val": val}
    res = _komponent()(key=nyckel, data=data, height=hojd + 4, on_klick_change=on_klick or (lambda: None))
    return klickad(res)


def klickad(res_eller_nyckel) -> str | None:
    """DeSO-koden från det senaste klicket (komponentens resultat eller dess nyckel i sessionen)."""
    res = st.session_state.get(res_eller_nyckel) if isinstance(res_eller_nyckel, str) else res_eller_nyckel
    if res is None:
        return None
    v = res.get("klick") if hasattr(res, "get") else getattr(res, "klick", None)
    return str(v).split("|")[0] if v else None
