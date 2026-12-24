"""Gizea Çeşme: 4 lazer ölçümü + ölçü kağıdı -> final çizim. Beklenen sayılar kağıttan (mm)."""
import functools, math, os, tempfile
import ezdxf, pytest
from shapely.geometry import LineString, Point, Polygon
from mermer import leica, leica_kural as K, mimar as M
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples", "gizea")


@functools.lru_cache
def kos(i, ek="", onayli=True):
    metin = open(f"{KOK}/gizea{i}_2d_not.txt", encoding="utf-8").read() + ek
    b = Baglam(girdi_dxf=f"{KOK}/gizea{i}_2d.dxf", girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(), sade=True, onayli=onayli)
    o = Orkestra(); o.calistir(b)
    return o, b


def boy(i, a, b, karsi=False):
    """Paysız kenar boyu; karsi: aynı çizginin karşı duvara kadar uzunluğu (kağıtta ön kenar böyle ölçülmüş)."""
    ko = kos(i)[1].leica.konturlar[0]; h = M.kose_noktalari(ko.kenarlar)
    j = next(j for j, e in enumerate(ko.kenarlar) if a in e.adlar and b in e.adlar); e = ko.kenarlar[j]
    p, q = h[j], h[(j + 1) % len(h)]
    if not karsi: return math.dist(p, q)
    m = ((p[0] + q[0]) / 2 - e.d[1] * 2, (p[1] + q[1]) / 2 + e.d[0] * 2)
    l = LineString([(m[0] - e.d[0] * 9e3, m[1] - e.d[1] * 9e3), (m[0] + e.d[0] * 9e3, m[1] + e.d[1] * 9e3)]).intersection(Polygon(h).buffer(0))
    return min(getattr(l, "geoms", [l]), key=lambda g: g.distance(Point(m))).length


@pytest.mark.parametrize("i,a,b,karsi,kagit", [
    (1, "8", "12", False, 2871), (1, "2", "5", True, 2795), (1, "13", "15", False, 1652), (1, "18", "19", True, 1586),
    (2, "9", "13", False, 2702), (2, "18", "1", True, 2720), (2, "6", "8", False, 1184), (2, "2", "3", True, 1207),
    (3, "9", "12", False, 2415), (3, "13", "14", False, 55), (3, "17", "18", False, 1146), (3, "19", "20", False, 550),
    (3, "21", "22", True, 1205), (3, "22", "1", True, 2880), (3, "6", "8", False, 1755),
    (4, "20", "22", False, 1386), (4, "1", "25", True, 1430), (4, "2", "3", True, 2367), (4, "4", "6", True, 2198)])
def test_lazer_kagitla_tutar(i, a, b, karsi, kagit):
    assert boy(i, a, b, karsi) == pytest.approx(kagit, abs=8)


@pytest.mark.parametrize("i,paylar", [
    (1, {("8", "12"): -5, ("6", "7"): -5, ("13", "15"): -7.7, ("2", "5"): 10, ("18", "19"): 10}),
    (2, {("9", "13"): -5, ("6", "8"): -5, ("4", "5"): -5, ("16", "17"): 20, ("18", "1"): 10, ("2", "3"): 10}),
    (3, {("15", "16"): -5, ("4", "5"): -5, ("17", "18"): 15, ("19", "20"): 15, ("21", "22"): 10, ("22", "1"): 10, ("2", "3"): 10}),
    (4, {("20", "22"): -5.7, ("9", "11"): 230, ("7", "8"): 39, ("4", "6"): 10, ("2", "3"): 10, ("1", "25"): 10})])
def test_yesil_iceri_pembe_disari(i, paylar):
    L = kos(i)[1].leica
    for (a, b), v in paylar.items():
        assert next(p for p, n in zip(L.paylar[0], L.kenar_adlari[0]) if a in n and b in n) == pytest.approx(v, abs=0.1), (a, b)


@pytest.mark.parametrize("i,olculer", [
    (1, [(2860, 594, 589), (1645, 589, 589)]), (2, [(2700, 589, 589), (1175, 589, 592)]),
    (3, [(1735, 589, 584)]), (4, [(2530, 591, 590), (1365, 588, 591)])])
def test_panelden_kalinlik_duser(i, olculer):
    P = [p for p in kos(i)[1].parts if p.id.startswith("P")]
    for w, sol, sag in olculer:
        p = next(p for p in P if abs(p.w - w) < 1); c = list(p.outline.exterior.coords)
        assert max(y for x, y in c if x < 1) == pytest.approx(sol, abs=0.6)
        assert max(y for x, y in c if x > p.w - 1) == pytest.approx(sag, abs=0.6)


def test_priz_ve_kertik_yeri():
    p = next(p for p in kos(4)[1].parts if p.id.startswith("P") and p.w > 2000)
    a, c = sorted(p.cutouts, key=lambda c: c.bounds[0])
    assert a.bounds[0] == pytest.approx(274.5, abs=0.1) and c.bounds[2] - c.bounds[0] == pytest.approx(193)
    assert 591 - a.bounds[3] == pytest.approx(338.5, abs=0.5)
    assert not p.outline.contains(Point(223, 588)) and p.outline.contains(Point(205, 588)) and p.outline.contains(Point(240, 588))
    assert "cila: sol kenar, üst kenar soldan 212 mm" in p.not_


def test_ek_parcalar():
    v = lambda i, on: sorted((round(p.w), round(p.h)) for p in kos(i)[1].parts if p.id.startswith(on))
    assert v(2, "E") == [(600, 435)] and v(3, "E") == [(580, 580), (885, 540)] and v(3, "S") == [(55, 287), (560, 287)]
    assert {(760, 909), (595, 909)} <= set(v(4, "A")) and {(1156, 155), (579, 155)} <= set(v(3, "A"))


def test_eviye_olcusu_yoksa_kesmez_ve_onay_ister():
    o, b = kos(1, onayli=False)
    assert o.durum == "onay_bekliyor" and any("Eviye kesim ölçüsü notta yok" in s.mesaj for s in b.sorunlar)
    o, b = kos(1); t = next(p for p in b.parts if p.bekleyen)
    assert not t.cutouts and "eviye kesimi bekliyor" in t.not_
    yazi = [t.dxf.text for t in ezdxf.readfile(b.dosyalar[0]).modelspace().query("TEXT")]
    assert "EVİYE KESİMİ BEKLİYOR" in yazi


def test_eviye_olcusu_yazilinca_acilir():
    metin = open(f"{KOK}/gizea1_2d_not.txt", encoding="utf-8").read().replace("eviye kenar", "eviye 760x440 r15 alttan kenar")
    b = Baglam(girdi_dxf=f"{KOK}/gizea1_2d.dxf", girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(), sade=True)
    o = Orkestra(); o.calistir(b)
    assert o.durum == "hazir" and sum(len(p.cutouts) for p in b.parts if p.tip == "tezgah") == 2 and not any(p.bekleyen for p in b.parts)


def test_duvar_payi_degisir():
    metin = lambda v: open(f"{KOK}/gizea1_2d_not.txt", encoding="utf-8").read().replace("duvar payı 5 mm", f"duvar payı {v}")
    def alan(v):
        L = leica.oku(f"{KOK}/gizea1_2d.dxf", metin(v)); b = leica.kenarlari_uygula(L, metin(v)); return L.paylar[0], b
    p, b = alan("0,5 mm"); assert min(abs(x) for x in p) == pytest.approx(0.5); assert any("sıkışabilir" in m for _, m in b)
    p, b = alan("0,5 cm"); assert min(abs(x) for x in p) == pytest.approx(5); assert not any("sıkışabilir" in m for _, m in b)


@pytest.mark.parametrize("satir", ["duvar payı bes", "priz 4'lü duvar 8-12 soldan 2350", "kertik 45 duvar 8-12", "ayak 6-7", "ek tezgah 600",
                                   "alın 6-7: kalın", "uç dik", "duvar çizgisi 13", "cila duvar 8-12", "kalınlık düş"])
def test_yarim_satir_sessizce_gecmez(satir):
    assert any("okunamadı" in m for m in K.not_ayarlari(satir)["panel_not_hatasi"]), satir


@pytest.mark.parametrize("ek", ["\npriz 2'li duvar 8-12 soldan 2800 üstten 340", "\npriz 2'li duvar 6-7 soldan 200 üstten 340", "\npriz 2'li duvar 8-12 soldan 2400 üstten 340"])
def test_yanlis_priz_yeri_durdurur(ek):
    o, b = kos(1, ek); assert o.durum != "hazir" and any("priz" in s.mesaj and s.seviye == "kritik" for s in b.sorunlar)
