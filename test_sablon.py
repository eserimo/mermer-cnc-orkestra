"""Not kalıbı: her ham ölçüden üretilir, ipuçları cevap sayılmaz, boş ve yarım satırlar güvenli işlenir."""
import math
import base64, glob, re, sys, os, tempfile
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from mermer import leica
from mermer.leica_kural import kalibi_temizle, not_ayarlari
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra

DOSYALAR = [f for f in sorted(glob.glob("examples/**/*2d*.dxf", recursive=True)) if leica.ham_leica_mi(f)]
DOLU = {"İş adı: ": "İş adı: Deneme", "eviye": "eviye 840x480 r17.5 yer 32+606", "ocak": "ocak 564x494 r5 yer 8-9",
        "işaret noktaları": "işaret noktaları: 8, 9", "açık uç": "açık uç: yok", "ön taşma": "ön taşma 6", "alın şeridi": "alın şeridi 25,5 mm",
        "tezgah arası": "tezgah arası 50 cm", "plaka": "plaka 3200x1600", "davlumbaz": "davlumbaz 700 yer 8-9", "panel ___": "panel 5-12: 613+2874"}


def calistir(ad, metin):
    """Sitenin kullandığı sade akış."""
    b = Baglam(girdi_dxf=f"examples/{ad}/{ad}_2d.dxf", girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(prefix=ad), sade=True)
    o = Orkestra(); o.calistir(b)
    return o, b


def doldur(kalip, dolu):
    out = []
    for s in kalip.splitlines():
        a = next((a for a in dolu if s.startswith(a)), None)
        out.append(dolu[a] + ("   #" + s.split("#", 1)[1] if "#" in s else "") if a else s)
    return "\n".join(out)


def test_ornekler_bulundu():
    assert len(DOSYALAR) >= 5, DOSYALAR


@pytest.mark.parametrize("yol", DOSYALAR)
def test_her_olcuden_kalip_cikar_ve_ipucu_cevap_sayilmaz(yol):
    L = leica.oku(yol, ""); k = leica.sablon(L)
    for s in ("eviye ___", "ocak ___", "açık uç: ___", "ön taşma ___", "tezgah arası ___"):
        assert s in k
    ipucu = "\n".join(s.split("#", 1)[1] for s in k.splitlines() if re.match(r"(açık uç|ön taşma|panel yok|işaret)", s) and "#" in s)
    for a in re.findall(r"(?<![\w.])(\d+)-(\d+) \(|(?<=: )(\d+)-(\d+)", ipucu):
        assert all(n in L.numaralar for n in a if n), (a, L.numaralar)
    temiz, bos, yarim = kalibi_temizle(k)
    assert not yarim and len(bos) >= 9 and "#" not in temiz and "_" not in temiz
    assert not_ayarlari(temiz) == not_ayarlari("")          # boş kalıp hiçbir ayarı değiştirmez


def test_bos_kalip_durur_ve_sorar():
    o, b = calistir("zeyden2", leica.sablon(leica.oku("examples/zeyden2/zeyden2_2d.dxf", "")))
    k = " ".join(s.mesaj for s in b.sorunlar if s.seviye == "kritik")
    assert o.durum == "onay_bekliyor" and "Ön taşma" in k


def test_doldurulan_kalip_elle_yazilan_notla_ayni():
    k = doldur(leica.sablon(leica.oku("examples/zeyden2/zeyden2_2d.dxf", "")), DOLU)
    o1, b1 = calistir("zeyden2", k); o2, b2 = calistir("zeyden2", "\n".join(v.replace("uç: yok", "uç yok") for v in DOLU.values()))
    ol = lambda b: [(p.tip, round(p.w, 1), round(p.h, 1)) for p in b.parts]
    assert o1.durum == o2.durum == "hazir" and ol(b1) == ol(b2)


@pytest.mark.parametrize("satir", ["eviye 840x480 r17.5 yer ___", "panel 13-23: ___", "ön taşma 6 ___"])
def test_yarim_satir_durdurur(satir):
    o, b = calistir("zeyden2", "\n".join(DOLU.values()).replace("uç: yok", "uç yok") + "\n" + satir)
    assert o.durum == "onay_bekliyor" and any("yarım kalan" in s.mesaj and satir in s.mesaj for s in b.sorunlar if s.seviye == "kritik")


def test_site_kalip_ucu():
    from sunucu import sablon_hazirla
    b64 = lambda f: base64.b64encode(open(f, "rb").read()).decode()
    r = sablon_hazirla({"dxf_b64": b64("examples/zeyden2/zeyden2_2d.dxf")})
    assert "eviye ___" in r["sablon"] and r["svg"].count("<text") == 32
    with pytest.raises(ValueError, match="ham lazer"):
        sablon_hazirla({"dxf_b64": b64("examples/esma/esma_mimar.dxf")})


@pytest.mark.parametrize("ad, beklenen", [("marmaris", "3"), ("lavinia", "15, 16"), ("zeyden2", "8, 9")])
def test_uygulamanin_soracagi_noktalar_kalipta_var(ad, beklenen):
    k = leica.sablon(leica.oku(f"examples/{ad}/{ad}_2d.dxf", ""))
    assert f"işaret noktaları: ___   # şüpheli: {beklenen};" in k


def test_marmaris_kalibi_doldurulunca_hazir():
    d = {"İş adı": "İş adı: Deneme", "eviye": "eviye 710x390 r17.5 yer 29+1595 alttan", "ocak": "ocak 561x486 r5 yer 1+308", "işaret": "işaret noktaları: 3",
         "açık uç": "açık uç: yok", "ön taşma": "ön taşma 30", "taş:": "taş: Milet 4 cm", "tezgah arası": "tezgah arası 52 cm",
         "plaka": "plaka 3100x1520", "taşma": "taşma 24-25: 15\ntaşma 5-6: -40", "uzun parça": "uzun parça 3081"}
    o, b = calistir("marmaris", doldur(leica.sablon(leica.oku("examples/marmaris/marmaris_2d.dxf", "")), d))
    mimar = [(660, 2095), (653, 3081), (651, 1859)]
    def en_boy(p):                                    # parça hafif eğik durur; dış kutusu değil kendi eni ve boyu
        k = list(p.outline.minimum_rotated_rectangle.exterior.coords)
        return sorted((math.dist(k[0], k[1]), math.dist(k[1], k[2])))
    biz = [en_boy(p) for p in b.parts if p.tip == "tezgah"]
    assert o.durum == "hazir" and len(biz) == 3 and b.spec["proje"] == "Deneme"
    assert all(min(max(abs(a - x), abs(c - y)) for x, y in mimar) <= 8 for a, c in biz), biz
