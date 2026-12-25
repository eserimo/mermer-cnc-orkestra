"""Mimarla karşılaştırma testleri. Mimarın çizimi cevap anahtarıdır."""
import os, pytest
from mermer.dogrula import tek_is
from mermer.dwg import dwg2dxf_yolu

L = "examples/intema_guzelbahce_2d.dxf"
M = "examples/mimar/intema_guzelbahce_mimar.dxf"


def test_hizalama_milimetrik():
    """Karşılaştırma aracı doğru çalışıyor mu: 35 Leica noktası mimar çizimine 1 mm altında oturmalı."""
    r = tek_is(L, M)
    assert r["hizalama"]["ortak_nokta"] == 35
    assert r["hizalama"]["max_hata_mm"] < 1


@pytest.mark.skipif(not dwg2dxf_yolu(), reason="LibreDWG yok")
def test_dwg_dogrudan_okunur():
    r = tek_is(L, "examples/mimar/intema_guzelbahce_mimar.dwg")
    assert r["hizalama"]["max_hata_mm"] < 1


def test_intema_mimarla_ayni():
    """İntema: 2 tezgah, eviye yeri, kenar payları; mimarla %97+ örtüşme, 25 mm altı sapma."""
    r = tek_is(L, M)
    assert r["mimar_tezgah_sayisi"] == 2
    assert r["gecti"], (r["alan"], r["hausdorff_mm"])
    assert len(r["bosluk"]["bizim"]) == len(r["bosluk"]["mimar"]) == 1
    assert r["bosluk"]["merkez_farki_mm"][0] < 30
    # mimar gibi düz parçalar: köşede L parça yok, uzun parça eviyeli
    olc = sorted(p["olcu"][0] for p in r["bizim_parcalar"])
    assert len(olc) == 4 and olc[-1] > 3000


def test_esma_mimarla_ayni():
    """Esma Hanım ana L tezgah: mimar 3174x616 + 1200x616 (kol köşeyi alır, tek ek)."""
    r = tek_is("examples/esma/esma_ana_tezgah_2d.dxf", "examples/esma/esma_mimar.dxf")
    assert r["gecti"], (r["alan"], r["hausdorff_mm"])
    olc = sorted(tuple(p["olcu"]) for p in r["bizim_parcalar"])
    assert len(olc) == 2
    for (a, b), (ma, mb) in zip(olc, [(1200, 616), (3174, 616)]):
        assert abs(a - ma) <= 15 and abs(b - mb) <= 5, olc   # ek, ön taşma payı (10 mm) kadar kayabilir


def test_not_ayarlari():
    from mermer.leica_kural import not_ayarlari
    ay = not_ayarlari("alın kenarları: 1-2, 6-1, 23-25\nalın 5 cm\narka çıta 15,9 cm\nön taşma 20\nplaka 3300x1470")
    assert ay["alin_kenar"] == {("1", "2"), ("1", "6"), ("23", "24"), ("24", "25")}
    assert ay["alin_mm"] == 50 and ay["cita_mm"] == 159 and ay["on_tasma"] == 20 and ay["plaka"] == (3300, 1470)
