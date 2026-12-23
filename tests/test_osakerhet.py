"""Osäkerhets- och väsentlighetsanalysen (0.44.0): Monte Carlo med latinsk hyperkub, banor och väsentlighet."""
import copy

import numpy as np
import pytest

from road2zero import osakerhet as osak
from road2zero.engine import berakna
from road2zero.factlib import ladda
from road2zero.konstanter import KATEGORI_NAMN
from road2zero.omraden import materialisera
from road2zero.scenario import fran_json, standardprojekt, till_json
from road2zero.utveckling import Utveckling

FB = ladda()


@pytest.fixture(scope="module")
def scen():
    return fran_json(till_json(standardprojekt(FB)), FB)


def test_tabellen_har_kallor_och_giltiga_nycklar():
    t = osak.tabell()
    ref = set(FB.referenser["id"])
    assert set(t["typ"]) == {"faktor", "bana"}
    assert (t["sigma"] >= 0).all() and set(t["fordelning"]) <= {"normal", "lognormal"}
    for k in t["kalla"]:
        assert all(x in ref for x in k.split(",")), k
    faktorer = set(FB.utveckling["faktor"]) | {"bygg.generisk"}
    for r in t[t["typ"] == "bana"].itertuples():
        assert set(r.nyckellista) <= faktorer, r.id
    # en faktors nycklar är parametrar (k.p) eller de punkter i motorn som läser k.mc()
    mc_punkter = {"el", "fjv", "anl.ytor", "mat", "ovrig", "flyg.per_inv", "flyg.hoghojd", "off.konsumtion", "off.investeringar",
                  "off.andel"} | {f"bygg.{s}" for s in ("generisk", "betong_bau", "betong_bast", "stal_bau", "stal_bast", "tra_bau", "tra_bast")}
    for r in t[t["typ"] == "faktor"].itertuples():
        for n in r.nyckellista:
            assert n in set(FB.parametrar["id"]) or n in mc_punkter, n


def test_utan_osakerhet_ger_basresultatet(scen):
    """σ = 0 för alla rader: varje körning blir exakt basvärdet, och kor_en räknar som berakna."""
    t = osak.tabell()
    t["sigma"] = 0.0
    a = osak.kor(scen, FB, n=4, tab=t)
    assert np.allclose(a.korningar, a.bas)
    assert a.bas.sum() == pytest.approx(berakna(scen, FB).lang["t"].sum(), rel=1e-12)
    assert "_mc" not in scen


def test_samma_fro_samma_resultat(scen):
    a1 = osak.kor(scen, FB, n=6, fro=11)
    a2 = osak.kor(scen, FB, n=6, fro=11)
    a3 = osak.kor(scen, FB, n=6, fro=12)
    assert np.array_equal(a1.korningar, a2.korningar)
    assert not np.array_equal(a1.korningar, a3.korningar)


def test_latinsk_hyperkub_ett_varde_per_del():
    n = 200
    z = osak.dragningar(n, 5, fro=3)
    from statistics import NormalDist
    u = np.vectorize(NormalDist().cdf)(z)
    for j in range(5):
        assert sorted((u[:, j] * n).astype(int)) == list(range(n))


def test_fordelningarna_har_medel_ett_och_vald_spridning():
    z = osak.dragningar(20000, 1, fro=5)[:, 0]
    for ford in ("normal", "lognormal"):
        m = osak.multiplikator(z, 0.2, ford)
        assert m.mean() == pytest.approx(1.0, abs=0.01)
        assert m.std() == pytest.approx(0.2, abs=0.01)
        assert (m >= 0).all()
    assert osak.multiplikator(-10.0, 0.2) == 0.0           # nedre gräns 0 för normalfördelningen


def test_delad_faktor_dras_en_gang(scen):
    t = osak.tabell()
    medel = osak.banmedel(scen, FB)
    z = osak.dragningar(3, len(t), fro=1)
    mc = osak.mc_dict(z[0], t, medel)
    assert mc["mult"]["mob.bensin.ttw"] == mc["mult"]["mob.diesel.ttw"]
    assert mc["mult"]["bygg.betong_bau"] == mc["mult"]["bygg.generisk"]
    bygg = t[t["id"] == "bana.bygg"].index[0]
    for f in ("bygg.betong_bau", "bygg.tra_bast", "anl"):       # samma dragning för hela banan, skalad med faktorns egen takt
        assert mc["bana"][f] == pytest.approx(z[0][bygg] * 0.5 * abs(medel[f]))


def test_banans_avvikelse_vaxer_till_slutaret(scen):
    s = copy.deepcopy(scen)
    s["_mc"] = {"bana": {"mat": 1.0}}
    u0, u1 = Utveckling(FB, scen), Utveckling(FB, s)
    for y, n in ((2026, 0), (2030, 4), (2050, 24), (2070, 24)):
        assert u1.index("mat", y) == pytest.approx(u0.index("mat", y) * 1.01 ** n)
    s["_mc"] = {"bana": {"bev": 2.0}}                        # andelar i procentenheter
    assert Utveckling(FB, s).index("bev", 2040) == pytest.approx(Utveckling(FB, scen).index("bev", 2040) + 0.28)


def test_mark_och_biogent_kol_halls_fasta(scen):
    a = osak.kor(scen, FB, n=8)
    for c in ("Förändrad markanvändning", "Negativa utsläpp"):
        i = KATEGORI_NAMN.index(c)
        assert np.allclose(a.korningar[:, :, i], a.bas[:, i])
    i = KATEGORI_NAMN.index("Byggnad")
    assert a.korningar[:, :, i].std(axis=0).max() > 0


def test_flygets_hoghojdseffekt_skalar_totalen(scen):
    b, _ = osak.kor_en(scen, FB)
    h, _ = osak.kor_en(scen, FB, {"mult": {"flyg.hoghojd": 0.0}})       # bara koldioxiden kvar
    i = KATEGORI_NAMN.index("Flygresor")
    f = FB.param("flyg.hoghojd_faktor")
    assert h[:, i].sum() == pytest.approx(b[:, i].sum() / f)


def test_enheter_och_sammanfattning(scen):
    a = osak.kor(scen, FB, n=30)
    per = (2027, 2050)
    kat = osak.kategorier_for(3)
    df, bas = osak.varden(a, per, kat, "inv_ar")
    rad = [i for i, y in enumerate(a.ar) if per[0] <= y <= per[1]]
    pa = sum(a.invanare.get(y, 0) for y in a.ar if per[0] <= y <= per[1])
    assert bas[osak.NETTO] == pytest.approx(a.bas[rad].sum() / pa)
    df2, bas2 = osak.varden(a, per, kat, "inv")
    assert bas2[osak.NETTO] == pytest.approx(a.bas[rad].sum() / max(a.invanare.values()))
    s = osak.sammanfattning(df, bas)
    assert (s["P5"] <= s["P25"]).all() and (s["P25"] <= s["Median"]).all() and (s["Median"] <= s["P75"]).all()
    v, r2 = osak.varians_andel(a, df[osak.NETTO])
    assert v["andel"].sum() == pytest.approx(100.0) and 0 < r2 <= 1


def test_indata_med_faktor_ett_ger_basresultatet(scen):
    b, _ = osak.kor_en(scen, FB)
    for gid, namn, fn in osak.indata_grupper(scen, FB):
        d = copy.deepcopy(materialisera(scen, FB))
        fn(d, 1.0)
        a, _ = osak.kor_en(d, FB)
        assert a.sum() == pytest.approx(b.sum(), rel=1e-12), namn


def test_indata_och_tornado(scen):
    ind = osak.indata(scen, FB)
    namn, (lag, il), (hog, ih) = ind["pph"]
    ar = list(range(scen["projekt"]["startar"], scen["projekt"]["slutar"] + 1))
    assert max(ih.values()) == pytest.approx(max(il.values()) * 1.1 / 0.9)
    t = osak.tabell()
    torn = osak.tornado(scen, FB, t[t["id"].isin(["el", "bana.mat"])].reset_index(drop=True))
    lo, hi = torn["el"]
    kat = osak.kategorier_for(3)
    assert osak.i_enhet(lo, il, ar, (2027, 2050), kat, "t") < osak.i_enhet(hi, il, ar, (2027, 2050), kat, "t")


def test_delposter_summerar_till_hundra(scen):
    lang = berakna(scen, FB).lang
    dp = osak.delposter(lang, (2027, 2050), osak.kategorier_for(3))
    assert dp.loc[dp["t"] > 0, "andel"].sum() == pytest.approx(100.0)
    vas = dp[dp["vasentlig"]]
    assert vas["andel"].sum() >= 95.0 and vas["andel"].iloc[:-1].sum() < 95.0


def test_resultatfilen_kanns_igen_vid_inlasning():
    """Osäkerhetsflikens Excel är en resultatfil: inläsningen säger det i stället för att be om bladet Värden (0.44.1)."""
    import io
    from openpyxl import Workbook
    from road2zero.excel_indata import fran_excel
    wb = Workbook()
    wb.active.title = "Sammanfattning nivå 3, inv_ar"
    for namn in ("Körningar nivå 3, inv_ar", "Delposter", "Osäkerheter"):
        wb.create_sheet(namn)
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(ValueError, match="resultatfil från fliken Osäkerhet"):
        fran_excel(buf.getvalue(), ladda())
