"""Bygg en självständig budgetvy ur ett privat underlag utan att packa upp arkivet på disk."""
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

# Git-objekt för de granskade körbara sidorna i Malmö kolkarta: 5.1 (revision 7defa56; egen andel skog som tas bort per område), 5.0 (revision
# da17443; gemensam personbilsbana och förlorad skogstillväxt) och 4.20 (revision d276815). Kör aldrig godtycklig HTML eller JavaScript från en uppladdad ZIP-fil.
VERSIONER = {
    "5.1": {"kod": {"budget.html": "366cadab7c966705ce3cfa0996326457507a9bc7",
                    "modell/klimatbudget.js": "5bb17869b0449ca8bb64a92ef0880690efac23fd",
                    "modell/personbilsbana.js": "fdc974c047346ab8e6f7b8b32a0784a83c5e933f",
                    "modell/skogstillvaxt.js": "dfd60585b28c739e6df4f8944112fa649653e72a"},
            "lager": ("soc", "dom", "bio", "flaggor", "tak", "nmd")},
    "5.0": {"kod": {"budget.html": "e92954e72169b3b9f11f8cef6bcf361dddab31a7",
                    "modell/klimatbudget.js": "5bb17869b0449ca8bb64a92ef0880690efac23fd",
                    "modell/personbilsbana.js": "fdc974c047346ab8e6f7b8b32a0784a83c5e933f",
                    "modell/skogstillvaxt.js": "dfd60585b28c739e6df4f8944112fa649653e72a"},
            "lager": ("soc", "dom", "bio", "flaggor", "tak", "nmd")},
    "4.20": {"kod": {"budget.html": "9bbfee12e9bb8feb85f31a8e02a7d416edbab8af",
                     "modell/klimatbudget.js": "54ec884069bcc8002ead19f48ffe32346b8ae79c"},
             "lager": ("soc", "dom", "bio", "flaggor", "tak")},
}
KOD = VERSIONER["5.1"]["kod"]
LAGER = VERSIONER["5.1"]["lager"]
JSONFILER = ("rutnat.json", "deso.geojson", "omraden.geojson", "vagtrafik.json")
LEAFLET = Path(__file__).parent / "leaflet" / "leaflet.js"


def _sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def _bygg(las):
    sida = las("budget.html")
    version = next((v for v, d in VERSIONER.items() if d["kod"]["budget.html"] == _sha(sida)), None)
    if version is None:
        raise ValueError("Budgetvyn har en annan kodversion. Välj Malmö kolkarta 5.1 (7defa56), 5.0 (da17443) eller 4.20 (d276815).")
    kod = {}
    for namn, sha in VERSIONER[version]["kod"].items():
        data = las(namn)
        if _sha(data) != sha:
            raise ValueError(f"Budgetvyn har en annan kodversion ({namn}). Välj Malmö kolkarta 5.1 (7defa56), 5.0 (da17443) eller 4.20 (d276815).")
        kod[namn] = data.decode("utf-8")
    inline = {"data/" + n: json.loads(las("data/" + n)) for n in JSONFILER}
    for k in VERSIONER[version]["lager"]:
        fil = f"data/{k}.bin.gz"
        if inline["data/rutnat.json"]["filer"][k]["fil"] != fil:
            raise ValueError(f"Oväntad rasterfil för {k}.")
        inline[fil] = base64.b64encode(las(fil)).decode("ascii")
    payload = json.dumps(inline, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    leaflet = LEAFLET.read_text(encoding="utf-8")
    html = kod["budget.html"].replace(
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>',
        f"<script>window.__INLINE={payload}</script><script>{leaflet}</script>")
    for namn in kod:
        if namn.startswith("modell/"):
            html = html.replace(f'<script src="{namn}"></script>', f"<script>{kod[namn]}</script>")
    return html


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
