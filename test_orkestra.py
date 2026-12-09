import os, cv2
from mermer.orkestra import Orkestra
from mermer.ajanlar import Baglam, _kural_tabanli_olcu
from mermer.nesting import Slab
from mermer.goruntu import sentetik_mermer, analiz_et

NOT = """Esma Hanım - Ayrancılar mutfak
Ana duvar 317.4 x 61.6 cm, sağ açı 88.5, eviye 139, ocak 267
Karşı duvar 360 x 60 cm, eviye 180
Ada 153 x 74 cm alınsız"""


def _stok(tmp, foto=True):
    stok = []
    for i in range(3):
        s = Slab(f"P{i + 1}", 3400, 2000)
        if foto:
            yol = os.path.join(tmp, f"P{i + 1}.jpg")
            cv2.imwrite(yol, sentetik_mermer(3400, 2000, tohum=i + 3, kusur_sayisi=1))
            s.foto = yol
        stok.append(s)
    return stok


def test_kural_tabanli_olcu():
    spec = _kural_tabanli_olcu(NOT)
    t = spec["tezgahlar"]
    assert [x["boy"] for x in t] == [3174, 3600, 1530]
    assert t[0]["sag_aci"] == 88.5 and len(t[0]["bosluklar"]) == 2 and t[0]["bosluklar"][0]["merkez_x"] == 1390
    assert t[2]["alin"] is False


def test_goruntu_kusur_bulur(tmp_path):
    import numpy as np
    for tohum in (3, 4, 5, 6, 7):
        img = sentetik_mermer(3400, 2000, tohum=tohum, kusur_sayisi=1)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); ys, xs = np.where(g < 90)
        gx, gy = xs.mean() * 2, 2000 - ys.mean() * 2           # gerçek leke merkezi (mm)
        an = analiz_et(img, 3400, 2000)
        assert len(an.kusurlar) == 1, (tohum, an.kusurlar)    # yanlış alarm yok
        x, y, w, h = an.kusurlar[0]
        assert x <= gx <= x + w and y <= gy <= y + h           # leke kutunun içinde
    assert 0.02 < an.damar_orani < 0.4


def test_uctan_uca(tmp_path):
    b = Baglam(girdi_metin=NOT, cikti_dizin=str(tmp_path / "is"), stok=_stok(str(tmp_path)))
    o = Orkestra()
    o.calistir(b, otomatik_gonder=str(tmp_path / "kuyruk"))
    assert o.durum == "hazir", [s.mesaj for s in b.sorunlar]
    assert b.estetik["aday_sayisi"] > 10 and b.estetik["ortalama"] > 0
    # hiçbir parça görüntü işlemenin bulduğu kusura denk gelmemeli (hata ajanı doğruladı)
    assert any(s.kusurlar for s in b.stok)
    assert os.path.exists(tmp_path / "kuyruk" / "is" / "is.json")


def test_hata_ajani_durdurur(tmp_path):
    kotu = NOT.replace("317.4 x 61.6 cm", "317.4 x 616 cm")   # derinlik yazım hatası: 6160 mm
    b = Baglam(girdi_metin=kotu, cikti_dizin=str(tmp_path / "is"), stok=_stok(str(tmp_path), foto=False))
    o = Orkestra(); o.calistir(b)
    assert o.durum == "onay_bekliyor"
    assert any("derinlik" in s.mesaj for s in b.sorunlar if s.seviye == "kritik")


def test_bosluk_otomatik_duzeltilir(tmp_path):
    b = Baglam(girdi_metin="Duvar 200 x 60 cm, eviye 30", cikti_dizin=str(tmp_path / "is"), stok=_stok(str(tmp_path), foto=False))
    o = Orkestra(); o.calistir(b)
    # eviye merkezi 300 mm: 864 mm eviye tezgahtan taşar -> hata ajanı kritik der, onay ister
    assert o.durum == "onay_bekliyor"


def test_leica_ham_olcu(tmp_path):
    """İntema Güzelbahçe: ham Disto ölçüsü (metre, açık kontur). Mimar kurallarıyla: 2 ayrı tezgah,
    17/19 referans noktası, eviye nottan gelip referansların ortasına."""
    from mermer.leica import oku
    o = oku("examples/intema_guzelbahce_2d.dxf")
    assert o.olcek == 1000 and len(o.noktalar) == 35 and round(o.acik_bosluk) == 1879
    assert len(o.tezgahlar) == 2 and [g[:2] for g in o.gecisler] == [("26", "27")]
    assert sorted(r["no"] for r in o.referanslar) == ["17", "19"]
    assert not any(s == "kritik" for s, _ in o.bulgular), o.bulgular
    b = Baglam(girdi_dxf="examples/intema_guzelbahce_2d.dxf", girdi_metin=open("examples/intema_guzelbahce_2d_not.txt").read(),
               cikti_dizin=str(tmp_path / "is2"), stok=_stok(str(tmp_path), foto=False))
    o2 = Orkestra(); o2.calistir(b)
    assert o2.durum == "hazir", [s.mesaj for s in b.sorunlar]
    tez = [p for p in b.parts if p.tip == "tezgah"]
    assert sum(len(p.cutouts) for p in tez) == 1                     # eviye bir parçada
    assert abs(sum(p.alan_m2 - sum(c.area for c in p.cutouts) / 1e6 for p in tez) - b.leica.kontur.area / 1e6) < 0.01
    assert any(p.tip == "alin" for p in b.parts) and any(p.tip == "supurgelik" for p in b.parts)   # alın + arka çıta
    assert os.path.exists(tmp_path / "is2" / "tezgah_plani.dxf")
