"""Yalnız 2D lazer çizimi + not -> final çizim: stok, fotoğraf, G-kodu ve makine yok."""
import os
import ezdxf, pytest
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra


def _not(ad):
    d = f"examples/{ad}/{ad}_2d_not"
    return open(d + ("_tam" if os.path.exists(d + "_tam.txt") else "") + ".txt", encoding="utf-8").read()


def _calistir(tmp_path, metin, dxf):
    b = Baglam(girdi_dxf=dxf, girdi_metin=metin, cikti_dizin=str(tmp_path / "is"), sade=True)
    o = Orkestra(); o.calistir(b)
    return o, b


@pytest.mark.parametrize("ad", ["zeyden", "lavinia", "zeyden2", "marmaris"])
def test_stoksuz_final_cizim(tmp_path, ad):
    o, b = _calistir(tmp_path, _not(ad), f"examples/{ad}/{ad}_2d.dxf")
    assert o.durum == "hazir", [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]
    assert [os.path.basename(f) for f in b.dosyalar][:2] == ["final_cizim.dxf", "tezgah_plani.dxf"]
    assert not [f for f in os.listdir(b.cikti_dizin) if f.endswith(".nc")]
    kontur = [e for e in ezdxf.readfile(b.dosyalar[0]).modelspace().query("LWPOLYLINE") if e.dxf.layer == "0"]
    assert len(kontur) == len(b.parts) + sum(len(p.cutouts) for p in b.parts)
    assert sum(len(l.placements) for l in b.layouts) == len(b.parts)


@pytest.mark.parametrize("ek, olcu, uyari", [("", (3200, 1600), True), ("\nplaka 3300x1470", (3300, 1470), False),
                                             ("\nplaka 1470x3300", (3300, 1470), False), ("\nplaka 330x147", (3300, 1470), False)])
def test_plaka_olcusu_nottan(tmp_path, ek, olcu, uyari):
    o, b = _calistir(tmp_path, _not("zeyden2").replace("plaka 3200x1600\n", "") + ek, "examples/zeyden2/zeyden2_2d.dxf")
    assert o.durum == "hazir" and all((l.slab.w, l.slab.h) == olcu for l in b.layouts)
    assert any("plaka ölçüsü yok" in s.mesaj for s in b.sorunlar) == uyari


def test_lazer_olcumu_olmayan_dosya_reddedilir(tmp_path):
    o, b = _calistir(tmp_path, "", "examples/ads_esma_hanim_ayrancilar.dxf")
    assert o.durum == "hata" and "ham lazer ölçümü değil" in b.sorunlar[-1].mesaj


def test_eksik_bilgide_final_cikmaz(tmp_path):
    o, b = _calistir(tmp_path, "", "examples/zeyden2/zeyden2_2d.dxf")
    assert o.durum == "onay_bekliyor" and not b.dosyalar
