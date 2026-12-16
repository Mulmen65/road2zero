"""Bygg en självständig budgetvy ur ett privat underlag utan att packa upp arkivet på disk."""
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

# Git-objekt för den granskade körbara sidan i Malmö kolkarta, revision d276815.
# Kör aldrig godtycklig HTML eller JavaScript från en uppladdad ZIP-fil.
KOD = {"budget.html": "9bbfee12e9bb8feb85f31a8e02a7d416edbab8af",
       "modell/klimatbudget.js": "54ec884069bcc8002ead19f48ffe32346b8ae79c"}
LAGER = ("soc", "dom", "bio", "flaggor", "tak")
JSONFILER = ("rutnat.json", "deso.geojson", "omraden.geojson", "vagtrafik.json")
LEAFLET = Path(__file__).parent / "leaflet" / "leaflet.js"


def _bygg(las):
    kod = {}
    for namn, sha in KOD.items():
        data = las(namn)
        huvud = f"blob {len(data)}\0".encode()
        if hashlib.sha1(huvud + data).hexdigest() != sha:
            raise ValueError("Budgetvyn har en annan kodversion. Välj Malmö kolkarta med budgetversion 4.20 (d276815).")
        kod[namn] = data.decode("utf-8")
    inline = {"data/" + n: json.loads(las("data/" + n)) for n in JSONFILER}
    for k in LAGER:
        fil = f"data/{k}.bin.gz"
        if inline["data/rutnat.json"]["filer"][k]["fil"] != fil:
            raise ValueError(f"Oväntad rasterfil för {k}.")
        inline[fil] = base64.b64encode(las(fil)).decode("ascii")
    payload = json.dumps(inline, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    leaflet = LEAFLET.read_text(encoding="utf-8")
    return kod["budget.html"].replace(
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>',
        f"<script>window.__INLINE={payload}</script><script>{leaflet}</script>"
    ).replace('<script src="modell/klimatbudget.js"></script>', f"<script>{kod['modell/klimatbudget.js']}</script>")


def fran_mapp(mapp):
    rot = Path(mapp)
    return _bygg(lambda namn: (rot / namn).read_bytes())


def fran_zip(data):
    try:
        with ZipFile(io.BytesIO(data)) as z:
            kandidater = [f for f in z.namelist() if f == "budget.html" or f.endswith("/budget.html")]
            if len(kandidater) != 1:
                raise ValueError("ZIP-filen ska innehålla en budget.html från Malmö kolkarta.")
            prefix = kandidater[0][:-len("budget.html")]

            def las(namn):
                info = z.getinfo(prefix + namn)
                if info.file_size > 16 * 1024 * 1024:
                    raise ValueError(f"{namn} är större än ett budgetunderlag i den här versionen.")
                return z.read(info)

            return _bygg(las)
    except BadZipFile as e:
        raise ValueError("Filen är inte ett läsbart ZIP-arkiv.") from e
    except KeyError as e:
        raise ValueError(f"Budgetunderlaget saknar {e}.") from e
