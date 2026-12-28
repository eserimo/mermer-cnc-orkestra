"""İş kütüphanesi (resim ve ayrıntılar) ile ekrandaki mesafeler: eviye / ocaktan taşın kenarlarına, merkez, ön ve arka yazıları."""
import base64, math, shutil
import pytest
from shapely.geometry import LineString, Polygon
from app import kayit
from mermer import isaret as I
from test_bosluk import DOSYALAR, UCLAR, ekran
import os

DXF = "examples/gizea/gizea1_2d.dxf"
B64 = base64.b64encode(open(DXF, "rb").read()).decode()
dugum = pytest.mark.skipif(not shutil.which("node"), reason="node kurulu değil")


def test_kutuphane_ayrintilari(tmp_path):
    v = str(tmp_path); metin = open("examples/gizea/gizea1_2d_not.txt", encoding="utf-8").read(); r = kayit.yaz(v, {"dxf_b64": B64, "dxf_ad": "a_2D.dxf", "metin": ""}); i = kayit.kutuphane(v)[0]
    assert i["no"] == r["no"] and i["acildi"] <= i["degisti"] and i["resim"]["eviye"] == 0 and i["resim"]["kontur"] and i["resim"]["en"] > 500
    kayit.yaz(v, {"no": r["no"], "surum": 1, "metin": metin}); j = kayit.kutuphane(v)[0]; assert j["resim"]["eviye"] == 1 and j["resim"]["ocak"] == 1 and len(j["resim"]["kesimler"]) == 2 and j["acildi"] == i["acildi"]      # not değişince resim yenilenir


def test_bozuk_cizim_kutuphaneyi_kapatmaz(tmp_path):
    v = str(tmp_path); kayit.yaz(v, {"dxf_b64": base64.b64encode(b"bozuk").decode(), "dxf_ad": "x.dxf", "metin": ""}); kayit.yaz(v, {"dxf_b64": B64, "dxf_ad": "y.dxf", "metin": ""})
    assert {i["ad"]: i["resim"] is None for i in kayit.kutuphane(v)} == {"x": True, "y": False}


@dugum
@pytest.mark.parametrize("yol", DOSYALAR)
def test_mesafeler_motorun_kesimiyle_ayni(yol):
    """Ekranda yazan dört mesafe, motorun açtığı kesimden bitmiş taşa ölçülenle aynı; merkez = kenar + yarım kesim."""
    uc = UCLAR.get(os.path.basename(yol), "açık uç yok"); bos, l = I.durum(yol, uc), []
    for e in [e for e in bos["kenarlar"] if e["on"] and e["sec"] and not e["basamak"]]:
        for oran in (.3, .5, .7):
            x = round(math.dist(e["sol"], e["sag"]) * oran); d = I.durum(yol, I.uygula(yol, uc, {"is": "ekle", "oge": {"tur": "eviye", "kenar": e["ad"], "yan": "soldan", "bas": x, "w": 500, "h": 390, "r": 0, "montaj": "alttan"}}))
            if d["kesimler"]: l.append({"ad": e["ad"], "x": x, "d": d})
    assert l
    S = ekran('IS.d = g.d; return g.l.map(i => bsMesafe(bsKutu("eviye", isKenar(i.ad), i.x, {w: 500, h: 390, montaj: "alttan"})))', d=bos, l=l)
    for i, m in zip(l, S):
        kes = Polygon(i["d"]["kesimler"][0]["yol"]); tas = next(t for t in map(Polygon, i["d"]["kontur"]) if t.contains(kes.centroid)); c = kes.centroid
        for ad, yari in (("sol", 250), ("sag", 250), ("on", 195), ("arka", 195)):
            assert abs(m[ad]["merkezden"] - m[ad]["kenardan"] - yari) < .01 and math.dist(m[ad]["p"], (c.x, c.y)) == pytest.approx(yari, abs=1.5)
            q = m[ad]["q"]; u = [(q[k] - (c.x, c.y)[k]) / m[ad]["merkezden"] for k in (0, 1)]; iz = LineString([(c.x, c.y), (c.x + u[0] * 2e4, c.y + u[1] * 2e4)]).intersection(tas.exterior)
            if ad != "on": assert c.distance(iz) == pytest.approx(m[ad]["merkezden"], abs=2)
    ilk = l[0]["d"]; s = ekran("IS.d = g.d; return bsMesafeYazi(g.d.kesimler[0].yazi)", d=ilk); assert s.startswith("sol ") and "arka" in s and s.endswith(" cm")


@dugum
def test_on_belli_degilse_arka_yazilmaz():
    kod = 'IS.d = g.d; IS.kadraj = {s: .2, W: 900, h: 700}; const X = g.d.kontur.flat(), x0 = Math.min(...X.map(p => p[0])), y0 = Math.min(...X.map(p => p[1])); P = (x, y) => [80 + (x - x0) * .2, 600 - (y - y0) * .2]; return isOnArka()'
    s = ekran(kod, d=I.durum(DXF, "açık uç yok")); assert ">ÖN" in s and ">ARKA" in s
    assert ekran(kod, d=I.durum("examples/esma/esma_ana_tezgah_2d.dxf", "")) == ""


@dugum
def test_izgara_araligi():
    s = ekran("return [.05, .2, .5, 1, 3].map(isAralik)"); assert s == [[200, 1000], [100, 500], [20, 100], [10, 50], [10, 50]]
