"""Dört gerçek iş, uçtan uca: 2D lazer ölçüsü + saha notu -> mimarın final kesim parçaları."""
import ezdxf, pytest
from mermer import leica, mimar as M
from mermer.final_dogrula import calistir, karsilastir

EN_AZ = {"zeyden": 99.3, "lavinia": 99.8, "zeyden2": 99.7, "marmaris": 99.7}


@pytest.mark.parametrize("ad", list(EN_AZ))
def test_mimarin_finaliyle_ortusur(ad):
    r = karsilastir(ad)
    assert r["durum"] == "hazir", r["kritik"]
    assert r["parca"][0] == r["parca"][1]                       # parça sayısı mimarla aynı
    assert r["ortusme"] >= EN_AZ[ad], r
    assert all(p["sapma_mm"] <= 11 and all(b <= 10 for b in p["bosluk_fark_mm"]) for p in r["parcalar"]), r["parcalar"]


@pytest.mark.parametrize("ad", list(EN_AZ))
def test_bilgi_yoksa_durur_ve_sorar(ad):
    o, b = calistir(ad, "")
    assert o.durum == "onay_bekliyor" and len(b.leica.sorular) >= 3
    assert all(s["oneri"] for s in b.leica.sorular)


def test_capraz_ek_zeyden_ve_intema():
    for f, uz in (("examples/zeyden/zeyden_2d.dxf", 319), ("examples/intema_guzelbahce_2d.dxf", 217)):
        o = leica.oku(f, ""); leica.kenarlari_uygula(o, "açık uç yok\narka yok")
        _, ek = M.koseden_bol(o.konturlar[0], o.paylar[0], M.Polygon(o.tezgahlar[0].exterior))
        assert len(ek) == 1 and abs(ek[0].length - uz) < 25, (f, ek[0].length)


def test_u_tezgahta_orta_kol_iki_koseyi_alir():
    _, b = calistir("lavinia")
    boylar = sorted(round(max(p.w, p.h)) for p in b.parts if p.tip == "tezgah")
    assert boylar[-1] > 2850 and len(boylar) == 3


def test_final_cizim(tmp_path):
    _, b = calistir("zeyden")
    f = next(x for x in b.dosyalar if x.endswith("final_cizim.dxf"))
    msp = ezdxf.readfile(f).modelspace()
    kontur = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "0"]
    assert len(kontur) == len(b.parts) + sum(len(p.cutouts) for p in b.parts)
    assert len([e for e in msp.query("ARC") if e.dxf.layer == "HIDDEN"]) >= 6      # alınlı kenarlar işaretli


def test_davlumbaz_ek_yerine_denk_gelince_kaybolmaz():
    _, b = calistir("zeyden2")
    assert sum("davlumbaz" in p.not_ for p in b.parts) == 1


TEMEL = "işaret noktaları: 8, 9\naçık uç yok\nön taşma 10\ntezgah arası 50 cm\neviye 840x480 r17.5 yer 32+606\n"
OCAK = "ocak 564x494 r5 yer 8-9\n"


@pytest.mark.parametrize("metin, beklenen", [
    (TEMEL, "ocak geçmiyor"),
    (TEMEL + OCAK + "davlumbaz 700x197", "davlumbaz var ama"),
    (TEMEL + OCAK + "davlumbaz 700x197 yer 98-99", "ölçüde yok: 98, 99"),
    (TEMEL.replace("açık uç yok", "açık uç: 90-91") + OCAK, "ölçüde yok: 90, 91"),
    (TEMEL + OCAK + "uzat 90-91: 500", "ölçüde yok: 90, 91"),
    (TEMEL + OCAK + "uzat 1-13: 500", "aynı kenarda değil"),
])
def test_hatali_ya_da_eksik_not_durdurur(metin, beklenen):
    o, b = calistir("zeyden2", metin)
    k = [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]
    assert o.durum == "onay_bekliyor" and any(beklenen in x for x in k), k


def test_ocak_yok_yazilinca_gecer():
    assert calistir("zeyden2", TEMEL + "ocak yok")[0].durum == "hazir"


def _paneller(ad):
    return sorted((round(p.w), p.not_) for p in calistir(ad)[1].parts if p.tip == "yan_panel")


def test_plakaya_sigmayan_panel_tezgah_ekinden_bolunur():
    """z-o: 3499 mm arka duvar; mimar 2874 (davlumbazlı) + 613 kesmiş."""
    w = _paneller("zeyden2")
    assert [x for x, n in w if "davlumbaz" in n and abs(x - 2874) <= 15]
    assert [x for x, n in w if "paneli" in n and abs(x - 613) <= 20]


def test_plakaya_sigan_panel_bolunmez():
    """Lavin: mimarın 1444, 1527 ve 2890 panelleri tezgah ekine rağmen tek parça."""
    w = [x for x, _ in _paneller("lavinia")]
    assert all(any(abs(x - m) <= 10 for x in w) for m in (1444, 1527, 2890))


def test_panel_kesimi_davlumbazdan_ve_plakadan_tasmaz():
    for u, ek, yasak in ((3499, [628], (1700, 450)), (3499, [1700], (1700, 450)), (5591, [638, 3747], None), (9000, [], None), (7000, [3400], (2333, 450))):
        k = leica._panel_kes(u, 3300, ek, yasak)
        assert k[0] == 0 and k[-1] == u and all(0 < b - a <= 3300.001 for a, b in zip(k, k[1:])), k
        assert yasak is None or all(abs(c - yasak[0]) >= yasak[1] - .001 for c in k[1:-1]), k


PANEL = TEMEL + OCAK + "davlumbaz 700x197 yer 8-9\n"


def _panel(metin):
    o, b = calistir("zeyden2", metin)
    return o.durum, [(p.not_, round(p.w)) for p in b.parts if p.tip == "yan_panel"], [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]


def test_panel_yok_yalniz_o_duvari_kaldirir():
    _, once, _ = _panel(PANEL); durum, sonra, _ = _panel(PANEL + "panel yok: 3-4")
    assert durum == "hazir" and [n for n, _ in once if n not in [m for m, _ in sonra]] == ["Duvar 3-4 paneli"] and len(sonra) == len(once) - 1
    fark = [(n, w - dict(sonra)[n]) for n, w in once if n in dict(sonra) and dict(sonra)[n] != w]      # arka panel artık tek yandan dayanıyor (mimar 613 + 2874 kesmiş)
    assert fark == [("Duvar 5-12 paneli 1/2", 11)] and [w for n, w in sonra if "5-12" in n] == [612, 2871]


@pytest.mark.parametrize("satir, genislik", [("pencere: 15-21", None), ("pencere 1200 yer 15-21", 1200), ("pencere 1200 yer 13+1000", 1200)])
def test_pencere_paneli_boler(satir, genislik):
    durum, p, k = _panel(PANEL + satir)
    sol = [w for n, w in p if "Duvar 13-23" in n]
    assert durum == "hazir", k
    assert len(sol) == 2
    if genislik: assert abs(2534 - sum(sol) - genislik) <= 3


@pytest.mark.parametrize("satir, beklenen", [
    ("panel yok", "hangi duvar"), ("panel yok: 1-2", "bir duvara denk gelmiyor"), ("panel yok: 90-91", "ölçüde yok: 90, 91"),
    ("panel yok: 5-12", "Davlumbaz, panel gelmeyecek"), ("pencere var", "yeri okunamadı"), ("pencere: 98-99", "ölçüde yok: 98, 99"),
    ("pencere 3000 yer 15-21", "sığmıyor"), ("pencere 900 yer 8-9", "Davlumbaz çıkıntısı"), ("pencere 1200x400 yer 15-21", "okunamadı"),
    ("panel yok: 13-23\npencere: 15-21", "panel gelmeyecek denilen"), ("pencere: 15-21\npencere 500 yer 15-21", "çakışıyor")])
def test_hatali_panel_notu_durdurur(satir, beklenen):
    durum, _, k = _panel(PANEL + satir)
    assert durum == "onay_bekliyor" and any(beklenen in x for x in k), (durum, k)


@pytest.mark.parametrize("ayrac", [", ", " ve ", " / ", "; ", " "])
def test_listede_ikinci_aralik_kaybolmaz(ayrac):
    from mermer.leica_kural import not_ayarlari, not_noktalari
    ay = not_ayarlari(f"Panel yok: 3-4{ayrac}24-26\nAçık uç: 4-5{ayrac}21-22\npencere: 14-15{ayrac}18-19")
    assert ay["panel_yok"] == [("3", "4"), ("24", "26")] and ay["acik_uc"] == {("4", "5"), ("21", "22")}
    assert [p[1::2] for p in ay["pencere"]] == [("14", "15"), ("18", "19")]
    assert not_noktalari("işaret noktaları: 8 ve 9")[0] == {"8", "9"}


def test_ek_basamagi_6_mm_esmada_da_tutar():
    """6 mm kuralı Lavin, z-o ve Marmaris'ten çıktı; Esma'da kullanılmadı ama mimarın 3174'ünü verir."""
    from mermer.dogrula import tek_is
    r = tek_is("examples/esma/esma_ana_tezgah_2d.dxf", "examples/esma/esma_mimar.dxf")
    assert abs(max(max(p["olcu"]) for p in r["bizim_parcalar"]) - 3174) <= 2


@pytest.mark.parametrize("ad, adet", [("zeyden", 3), ("lavinia", 2), ("zeyden2", 2)])
def test_alin_seridi_sayisi_mimarla_ayni(ad, adet):
    s = [p for p in calistir(ad)[1].parts if p.tip == "alin"]
    assert len(s) == adet and len({round(p.w) for p in s}) == 1


def test_zo_panelleri_ve_seritleri_mimarla_ayni():
    b = calistir("zeyden2")[1]
    assert sorted(round(p.w) for p in b.parts if p.tip == "yan_panel") == [304, 383, 613, 700, 1000, 2874]
    assert sorted((round(p.w), round(p.h, 1)) for p in b.parts if p.tip in ("alin", "supurgelik")) == [(1700, 50), (3190, 25.5), (3190, 25.5)]


@pytest.mark.parametrize("satir, beklenen", [
    ("taşma 1-13: 5", "bir kenara denk gelmiyor"), ("taşma 1-3 5", "okunamadı"), ("panel 3-4 700", "okunamadı"), ("panel 3-4: 1500", "toplamı 1500"),
    ("panel 13-23: 383+304\npencere: 15-21", "pencere satırını kaldırın"), ("panel 3-4: 700\npanel yok: 3-4", "hem panel boyu hem"),
    ("panel 1-2: 700", "tek bir duvara")])
def test_yeni_not_satirlari_hatada_durur(satir, beklenen):
    durum, _, k = _panel(PANEL + satir)
    assert durum == "onay_bekliyor" and any(beklenen in x for x in k), (durum, k)


def test_kenara_ozel_tasma_yalniz_o_kenari_oynatir():
    def alan(ek): return calistir("zeyden2", PANEL + ek)[1].leica.kontur.bounds
    a, b = alan(""), alan("taşma 3-4: -30")
    assert 25 <= a[2] - b[2] <= 36 and abs(a[0] - b[0]) < 1 and abs(a[1] - b[1]) < 1 and abs(a[3] - b[3]) < 1


def test_on_tasma_yoksa_durur():
    durum, _, k = _panel(PANEL.replace("ön taşma 10\n", ""))
    assert durum == "onay_bekliyor" and any("Ön taşma kaç mm" in x for x in k)


def test_ters_oturan_parca_kabul_edilmez():
    """Marmaris'in ocaklı parçası 180° dönünce de %99 örtüşür; 45° işareti ters yönü eler."""
    from mermer.final_dogrula import karsilastir
    from mermer import final_dogrula as F
    import json
    from shapely.geometry import Polygon
    m = next(m for m in json.load(open("examples/marmaris/marmaris_mimar_parcalar.json", encoding="utf-8"))["parcalar"] if len(m["bosluklar"]) == 1 and m["isaret45"][0][0] < 800)
    p = next(p for p in calistir("marmaris")[1].parts if p.id == "T1")
    mp = Polygon(m["kontur"], m["bosluklar"])
    T = F._ince(Polygon(p.outline.exterior, [c.exterior for c in p.cutouts]), mp, p.alin, m["isaret45"])[1]
    assert T(p.cutouts[0]).centroid.distance(Polygon(m["bosluklar"][0]).centroid) < 5
    ters = [[2095 - x, 660 - y] for x, y in m["isaret45"]]          # işaret karşı kenardaysa aynı yön seçilemez
    U = F._ince(Polygon(p.outline.exterior, [c.exterior for c in p.cutouts]), mp, p.alin, ters)[1]
    assert U is None or U(p.cutouts[0]).centroid.distance(T(p.cutouts[0]).centroid) > 50


def test_marmaris_panelleri_mimarla_ayni():
    b = calistir("marmaris")[1]
    ol = lambda tip: sorted((round(p.w, 1), round(p.h, 1)) for p in b.parts if p.tip == tip)
    assert ol("yan_panel") == [(841, 500), (1946, 520), (2088, 720), (2738, 520)]
    assert ol("supurgelik") == [(880, 70), (880, 238.5)]
    p = next(p for p in b.parts if p.h > 700 and p.tip == "yan_panel")
    assert [round(x) for x, y in p.outline.exterior.coords if y > 600] == pytest.approx([602, 1443], abs=3)


@pytest.mark.parametrize("satir", ["ek parça 880", "ek parça: iki tane 880x70"])
def test_okunmayan_ek_parca_durur(satir):
    durum, _, k = _panel(PANEL + satir)
    assert durum == "onay_bekliyor" and any("ek parça" in x.lower() or "ek parca" in x.lower() for x in k), (durum, k)


def test_davlumbaz_noktadan_mesafeyle():
    def orta(yer):
        b = calistir("zeyden2", open("examples/zeyden2/zeyden2_2d_not.txt", encoding="utf-8").read().replace("davlumbaz 700 yer 8-9", "davlumbaz 700 yer " + yer))[1]
        p = next(p for p in b.parts if p.tip == "yan_panel" and p.h > 600)
        return sorted(x for x, y in p.outline.exterior.coords if y > 600)[0]
    a = orta("2+500"); assert abs(abs(a - orta("2+600")) - 100) < 1.5


def test_duvar_payi_5_uc_payi_2_mm():
    """Mimarın lazer noktaları üstündeki planlarından: duvar 5 mm, yan duvara dayanan uç 0-3 mm (2 alındı)."""
    L = calistir("lavinia")[1].leica
    pay = {tuple(sorted((int(n) for n in e.adlar if n.isdigit()))): p for e, p in zip(L.konturlar[0].kenarlar, L.paylar[0])}
    assert pay[(12, 13, 14, 17, 18)] == -5 and pay[(10, 11)] == -5 and pay[(4, 5)] == -2 and pay[(24, 25)] == 25


def test_serit_eni_tas_kalinligindan():
    b = calistir("marmaris")[1]
    assert {round(p.h) for p in b.parts if p.tip == "alin"} == {40}
    m = open("examples/marmaris/marmaris_2d_not.txt", encoding="utf-8").read().replace("Milet 4 cm", "Milet 2,4 cm")
    assert {round(p.h) for p in calistir("marmaris", m)[1].parts if p.tip == "alin"} == {24}


def test_davlumbaz_ust_parcasi():
    n = open("examples/zeyden2/zeyden2_2d_not.txt", encoding="utf-8").read()
    ust = lambda m: [(round(p.w), round(p.h)) for p in calistir("zeyden2", m)[1].parts if "üstü" in p.not_]
    assert ust(n) == [(700, 500)] and ust(n + "davlumbaz üstü yok\n") == [] and ust(n + "davlumbaz üstü 60 cm\n") == [(700, 600)]


def test_calisma_cizimi_mimarin_katmanlarinda():
    b = calistir("marmaris")[1]
    d = ezdxf.readfile(b.dosyalar_plan[0]); ms = d.modelspace()
    assert {"45", "APC", "BOUNDARY", "DIMENS", "HIDDEN", "LEICA_3DDISTO_2D", "LEICA_3DDISTO_ID", "LEICA_3DDISTO_POINT_ENTITY"} <= {l.dxf.name.upper() for l in d.layers}
    olcu = [round(e.get_measurement()) for e in ms.query("DIMENSION")]
    assert 105 in olcu and 390 in olcu and 710 in olcu                      # alttan eviye: önden 105
    assert len([e for e in ms.query("TEXT") if e.dxf.layer == "LEICA_3DDISTO_ID"]) == 29
    assert any(e.dxf.text == "ALTTAN" for e in ms.query("TEXT")) and len(ms.query("CIRCLE")) == 1 and not d.audit().errors


@pytest.mark.parametrize("ad", ["examples/esma/esma_mimar", "examples/mimar/intema_guzelbahce_mimar"])
def test_dwg_okuyucu_dxf_ile_ayni(ad):
    from mermer.dwgoku import oku
    E, _, hata, _ = oku(ad + ".dwg"); ms = [e for e in E if e["mod"] == 2]; d = ezdxf.readfile(ad + ".dxf").modelspace()
    assert not hata
    assert sorted(round(e["m"], 1) for e in ms if e["t"] == "DIM") == sorted(round(e.get_measurement(), 1) for e in d.query("DIMENSION"))
    A = [e["a"] + e["b"] for e in ms if e["t"] == "LINE"]
    B = [(e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y) for e in d.query("LINE")]
    assert len(A) == len(B) and all(any(max(abs(u - v) for u, v in zip(p, q)) < 0.01 for q in B) for p in A)


def test_eviye_alttan_onden_105_ustten_ortada():
    n = open("examples/marmaris/marmaris_2d_not.txt", encoding="utf-8").read()
    def on(m):
        ms = ezdxf.readfile(calistir("marmaris", m)[1].dosyalar_plan[0]).modelspace()
        return {round(e.get_measurement()) for e in ms.query("DIMENSION")}
    assert 105 in on(n)
    u = on(n.replace("alttan", "üstten"))
    assert 105 not in u and u & {130, 131}                                  # (651 - 390) / 2


def test_kaliptaki_alttan_ipucu_cevap_sayilmaz():
    from mermer.leica_kural import kalibi_temizle, not_ayarlari
    k = leica.sablon(leica.oku("examples/marmaris/marmaris_2d.dxf", ""))
    assert "alttan ya da üstten" in k
    t = kalibi_temizle(k); assert not_ayarlari(t[0] if isinstance(t, tuple) else t)["eviye_montaj"] is None


LAVIN = open("examples/lavinia/lavinia_2d_not.txt", encoding="utf-8").read()


def _nottan_paneller(ad, metin):
    o, b = calistir(ad, metin)
    assert o.durum == "hazir", [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]
    return {p.not_: p for p in b.parts if p.tip == "yan_panel"}


def test_lavin_pencere_priz_ve_panel_yuksekligi_mimarla_ayni():
    """Mimarın kesim dosyasından: pencere 1116-1759, tezgahtan 285; prizler 213-335, 2695-2820 ve 942-1065; ocak duvarı 1062x1200."""
    p = _nottan_paneller("lavinia", LAVIN)
    uz = p["Duvar 12-18 paneli + pencere + priz"]
    assert [round(v) for v in (uz.w, uz.h)] == [2890, 600] and len(uz.cutouts) == 2
    bosluk = uz.outline.envelope.difference(uz.outline).bounds
    assert bosluk == pytest.approx((1116, 285, 1759, 600), abs=2)
    kutu = sorted(c.bounds for c in uz.cutouts)
    assert kutu[0] == pytest.approx((213, 158, 335, 221), abs=1) and kutu[1] == pytest.approx((2695, 158, 2820, 221), abs=1)
    assert p["Duvar 19-21 paneli + priz"].cutouts[0].bounds == pytest.approx((942, 160, 1065, 222), abs=1)
    ocak = p["Duvar 6-8 paneli"]; assert (round(ocak.w), round(ocak.h)) == (1062, 1200)
    assert round(p["Duvar 10-11 paneli"].h) == 600 and not any("4-5" in k for k in p)


def test_priz_ve_pencere_final_cizimde():
    b = calistir("lavinia", LAVIN)[1]
    k = [e for e in ezdxf.readfile(b.dosyalar[0]).modelspace().query("LWPOLYLINE") if e.dxf.layer == "0"]
    olcu = []
    for e in k:
        xs, ys = [q[0] for q in e.get_points()], [q[1] for q in e.get_points()]
        olcu.append(tuple(sorted((round(max(xs) - min(xs)), round(max(ys) - min(ys))))))
    assert olcu.count((63, 122)) == 1 and olcu.count((63, 125)) == 1 and olcu.count((62, 123)) == 1
    assert any(len(e.get_points()) == 8 for e in k)                           # pencere oyuklu panel


@pytest.mark.parametrize("satir, beklenen", [
    ("priz 122x63 yer 18+217", "okunamadı"), ("priz 122x63 yer 18+240 tezgahtan 158", "çakışıyor"), ("priz 122x63 yer 99+2 tezgahtan 158", "ölçüde yok"),
    ("priz 122x63 yer 4+300 tezgahtan 158", "panel gelmeyecek"), ("priz 122x63 yer 13+400 tezgahtan 590", "sığmıyor"),
    ("priz 122x63 yer 14+230 tezgahtan 400", "çakışıyor"), ("pencere 643x316 yer 14+220", "okunamadı"), ("pencere 400 yer 14+900 tezgahtan 5", "tezgahtan ölçüsüz"),
    ("pencere 400 yer 11+700 tezgahtan 700", "sığmıyor"), ("panel yüksekliği 60 cm", "okunamadı"), ("panel yüksekliği 6-8: 120", "okunamadı"),
    ("panel yüksekliği 4-5: 90 cm", "hem panel yüksekliği"), ("panel yüksekliği 10-11: 900 cm", "birimini"),
    ("panel 10-11: 700\npriz 122x63 yer 11+900 tezgahtan 158", "panel olmayan yere")])
def test_yanlis_panel_kesigi_isi_durdurur(satir, beklenen):
    o, b = calistir("lavinia", LAVIN + satir + "\n")
    assert o.durum == "onay_bekliyor" and any(beklenen in s.mesaj for s in b.sorunlar if s.seviye == "kritik")


def test_panel_kesigi_yazim_bicimleri():
    p = _nottan_paneller("lavinia", LAVIN + "panel 10-11 yükseklik 90 cm\npriz deliği 80x80 yer 11+500 tezgahtan 20 cm\n")["Duvar 10-11 paneli + priz"]
    assert round(p.h) == 900 and p.cutouts[0].bounds[1] == 200
    p = _nottan_paneller("lavinia", LAVIN + "pencere 500x150 yer 11+700 tezgahtan 200\n")["Duvar 10-11 paneli + pencere"]
    assert len(p.cutouts) == 1 and p.cutouts[0].area == pytest.approx(75000)
    p = _nottan_paneller("lavinia", LAVIN + "pencere: 10-11 tezgahtan 30 cm\n")["Duvar 10-11 paneli + pencere"]
    assert round(p.outline.area / 1449) == 300 and len(p.outline.exterior.coords) == 5      # uçta ince dil kalmaz


def test_priz_panel_ekine_denk_gelirse_onayda_kalir_ya_da_hata():
    n = open("examples/zeyden2/zeyden2_2d_not.txt", encoding="utf-8").read()
    L = calistir("zeyden2")[1].leica
    d = next(d for d in leica._duvarlar(L) if d["ad"] == "5-12"); nok = dict(zip(L.numaralar, L.noktalar))
    k = leica._konum(d, nok["12"]); mm = round(613 - k)
    o, b = calistir("zeyden2", n + f"priz 122x63 yer 12+{mm} tezgahtan 158\n")
    assert o.durum != "hazir" and any("ekine" in s.mesaj for s in b.sorunlar)


def test_kesiksiz_paneller_degismedi():
    assert all(not p.cutouts and "priz" not in p.not_ for p in calistir("marmaris")[1].parts if p.tip == "yan_panel")


def _basamakli(kayma, orta=0):
    """2000 mm tezgah; sol arkada 65 mm basamakla ayrılan 500 mm'lik kısa duvar. kayma: o duvarın sol ucu bu kadar içeride, orta: ortadaki nokta."""
    P = [(1000, 0), (2000, 0), (2000, 700), (500, 700), (500, 635), (250, 635 - kayma / 2 - orta), (0, 635 - kayma), (0, 0)]
    k = M.kontur_kur(P, [str(i) for i in range(1, 9)], 0.0)
    return next(e for e in k.kenarlar if "6" in e.adlar), P


def test_egik_olculen_kisa_duvar_egik_kalir():
    """Alpesin 4-5: düzlenince taş duvarın içine giriyordu. Taş hiçbir ölçü noktasını geçmemeli."""
    e, P = _basamakli(30)                                       # 3,4 derece
    assert not e.on and all(abs(M._uzaklik(e.p, e.d, q)) < 1 for q in P[4:7])


@pytest.mark.parametrize("kayma, orta", [(60, 0), (30, 9)])     # 6,8 derece; noktalar tek doğruda değil
def test_dik_pah_ya_da_daginik_nokta_duzlenir(kayma, orta):
    e, _ = _basamakli(kayma, orta)
    assert abs(e.d[1]) < 1e-6
