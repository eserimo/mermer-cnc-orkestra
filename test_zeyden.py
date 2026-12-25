"""Zeyden işi: tezgahın içinde kalan işaret noktaları (10, 11, 13) ve eksik bilgide 'hazır' engeli."""
import json
import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from mermer import leica, leica_kural as K
from mermer.ajanlar import Baglam
from mermer.nesting import Slab
from mermer.orkestra import Orkestra

L = "examples/zeyden/zeyden_2d.dxf"
NOT = open("examples/zeyden/zeyden_2d_not.txt", encoding="utf-8").read()
TAM = NOT + "işaret noktaları: 10, 11, 13\nboşluk yok\narka yok\n"


def _calistir(tmp_path, metin, dxf=L, onayli=False):
    b = Baglam(girdi_dxf=dxf, girdi_metin=metin, cikti_dizin=str(tmp_path / "is"),
               stok=[Slab(f"P{i}", 3400, 2000) for i in range(3)], onayli=onayli)
    o = Orkestra(); o.calistir(b)
    return o.durum, [s.mesaj for s in b.sorunlar if s.seviye == "kritik"], b


def test_isaretler_ayiklanir_ve_mimarla_ortusur():
    o = leica.oku(L, NOT); leica.kenarlari_uygula(o, NOT)
    assert sorted(r["no"] for r in o.referanslar) == ["10", "11", "13"]
    assert abs(o.teta) < 1
    m = json.load(open("examples/zeyden/zeyden_mimar_kontur.json", encoding="utf-8"))
    bolge = box(-5000, m["olculen_alt_y"], 5000, 5000)
    mim = unary_union([Polygon(p).buffer(1) for p in m["parcalar"]]).buffer(-1).intersection(bolge)
    biz = o.kontur.intersection(bolge)
    assert biz.intersection(mim).area / biz.union(mim).area >= 0.97
    assert biz.boundary.hausdorff_distance(mim.boundary) <= 25


def test_notsuz_olcu_hazir_olmaz(tmp_path):
    durum, k, _ = _calistir(tmp_path, "")
    assert durum == "onay_bekliyor"
    for beklenen in ("işaret sayıldı", "uçları duvara", "eviye/ocak", "Duvar kenarına"):
        assert any(beklenen in x for x in k), (beklenen, k)


@pytest.mark.parametrize("cikan, beklenen", [("işaret noktaları: 10, 11, 13\n", "işaret sayıldı"), ("boşluk yok\n", "eviye/ocak"),
                                             ("alın kenarları: 1-4, 24-27\n", "uçları duvara"), ("arka yok\n", "Duvar kenarına")])
def test_tek_eksik_bile_durdurur(tmp_path, cikan, beklenen):
    durum, k, _ = _calistir(tmp_path, TAM.replace(cikan, ""))
    assert durum == "onay_bekliyor" and len(k) == 1 and beklenen in k[0], k


def test_bilgiler_tamsa_hazir(tmp_path):
    durum, k, b = _calistir(tmp_path, TAM)
    assert durum == "hazir", k
    assert any(p.tip == "alin" for p in b.parts)


def test_yeri_belli_olmayan_eviye_durdurur(tmp_path):
    durum, k, b = _calistir(tmp_path, TAM.replace("boşluk yok", "eviye 840x480 r17.5"))
    assert durum == "onay_bekliyor" and any("yeri işaretlenmemiş" in x for x in k)
    assert not b.leica.bosluklar                      # 10-11 çifti yanlışlıkla eviye yeri sayılmaz


def test_gercek_kenar_notu_isaret_tahminini_ezer(tmp_path):
    o = leica.oku(L, "kenar noktaları: 10-11")
    assert not {"10", "11"} & {r["no"] for r in o.referanslar}
    assert o.kontur.area < leica.oku(L).kontur.area - 1e5      # oyuk gerçekten kesiliyor


def test_dik_oyuk_isaret_sayilmaz():
    P = [(0, 0), (3000, 0), (3000, 600), (1900, 600), (1900, 300), (1100, 300), (1100, 600), (0, 600)]
    Q, _, refs = K.referanslari_ayikla(P, [str(i) for i in range(1, 9)])
    assert len(Q) == 8 and not refs


def test_intema_notsuz_durur(tmp_path):
    durum, k, _ = _calistir(tmp_path, "", "examples/intema_guzelbahce_2d.dxf")
    assert durum == "onay_bekliyor" and k
