"""Mimarın final çizimlerindeki öğeler: köşe dönüşü, 45° birleşim, 'alt' ve 'i' (cila) yazıları, yuvarlak iç köşe, delikli ve köşesi kesik parçalar, kesim listesi."""
import math, os, sys, tempfile
import ezdxf, pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from ezdxf import bbox
from mermer import dwg, isaret as I, leica, leica_kural as K, parca as P
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra
from shapely.geometry import LineString, box
from test_adim import YURU
from test_bosluk import ekran

LAVIN, MARMARIS = "examples/lavinia/lavinia_2d.dxf", "examples/marmaris/marmaris_2d.dxf"
oku = lambda n: open(n, encoding="utf-8").read()
yalin = lambda yol: "\n".join(s for s in oku(yol.replace(".dxf", "_not.txt")).splitlines() if not s.startswith("panel "))


def calistir(yol, metin):
    b = Baglam(girdi_dxf=yol, girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(prefix="parca"), sade=True, onayli=True); o = Orkestra(); o.calistir(b)
    return o.durum, b


def paneller(yol, metin):
    durum, b = calistir(yol, metin); assert durum == "hazir", [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]
    return {p.not_.split(" paneli")[0].removeprefix("Duvar "): p for p in b.parts if p.tip == "yan_panel"}


# ── notta yazım ──
SATIRLAR = ["cila duvar 2-3 sol üst 333", "cila duvar 18-19 sağ üst sağdan 360", "cila duvar 1-3 sol 281 sağ üst kertik", "cila duvar 12-19 sol 281 sağ 281 üst soldan 120 üst sağdan 150", "parça adı: 1. kat sol",
            "ek parça 968x583 duvara cila: üst sağdan 523", "ek parça 2833x620 45: üst, sol, sağ, kertik oyuk üst soldan 1801 694x399", "ek parça 600x300 cila: üst kertik kertik sol üst 100x50", "ek parça 880x70", "ek parça 2 adet 880x238,5",
            "ek parça 954x110-93 45: alt ad: Pencere Sol Üstü", "ek parça 2357x1065 45: alt, üst, sol, sağ delik 881x491 r5 soldan 738 alttan 85 delik 881x126 r5 soldan 738 alttan 631",
            "ek parça 1522x579 cila: sol üst kertik delik 120x63 r5 soldan 40 alttan 135 kertik sol üst 1229x423 ad: 2. kat", "ek parça 2127x634 cila: üst sağdan 320 köşe sağ alt 68x207 kertik sol alt 40x215",
            "ek parça 2890x601 oyuk üst soldan 1116,3 643x316 oyuk sağ alttan 100 40x60", "panel var: 22-23", "panel yok: 3-4", "iç köşe r5", "panel kalınlığı 12 mm", "pencere kenarı 45"]


@pytest.mark.parametrize("s", SATIRLAR)
def test_satir_okunur_ve_ayni_yazilir(s):
    d = I.satir_oku(s)
    if d is not None: assert I.satir_yaz(d) == s
    ay = K.not_ayarlari(s); assert not ay["panel_not_hatasi"] and ay != K.not_ayarlari("")


def test_ek_parcanin_yeri_ayar_sayilmaz():
    """'ad: 2. kat pencere' ya da 'ad: eviye yanı' bir pencere, eviye ya da taş satırı değildir."""
    bos = K.not_ayarlari("")
    for ad in ("pencere sol 1.kat", "eviye yanı", "ocak arkası 60 cm", "taş dolap 4 cm", "davlumbaz üstü"):
        ay = K.not_ayarlari(f"ek parça 900x100 45: alt ad: {ad}"); p = ay.pop("ek_parca"); assert p[0]["ad"] == ad
        assert ay == {k: v for k, v in bos.items() if k != "ek_parca"}, ad


@pytest.mark.parametrize("s, x", [("ek parça 880x70 45", "okunamadı"), ("ek parça 300x300 delik 400x100 soldan 10 alttan 10", "sığmıyor"), ("ek parça 300x300 kertik sol üst 300x100", None)])
def test_hatali_ek_parca_durdurur(s, x):
    _, b = calistir(MARMARIS, oku(MARMARIS.replace(".dxf", "_not.txt")) + "\n" + s)
    k = [q.mesaj for q in b.sorunlar if q.seviye == "kritik"]; assert k and (x is None or any(x in q for q in k)), k


# ── parça geometrisi ──
def test_cila_boyu_ustten_ve_yazilan_uctan():
    c = dict(P.cila_kenarlari(box(0, 0, 1000, 540), {"sag": (None, None), "ust": (360.0, "sagdan")}, None) and [(round(g.length), (t, g)) for t, g in P.cila_kenarlari(box(0, 0, 1000, 540), {"sag": (None, None), "ust": (360.0, "sagdan")}, None)])
    assert c[540][0] == "i" and c[360][0] == "i36" and c[360][1].bounds == (640, 540, 1000, 540)
    (t, g), = P.cila_kenarlari(box(0, 0, 1000, 540), {"sol": (281.0, None)}, None); assert t == "i28.1" and g.bounds == (0, 259, 0, 540)


def test_ic_kose_yalniz_iceri_koseleri_yuvarlar():
    L = box(0, 0, 1000, 600).difference(box(700, 300, 1000, 600)); y = P.ic_kose(L, 5); assert L.bounds == y.bounds
    assert abs((y.area - L.area) - 25 * (1 - math.pi / 4)) < 0.2 and P.ic_kose(box(0, 0, 100, 100), 5).equals(box(0, 0, 100, 100))


def test_serbest_parca_yamuk_delik_kertik():
    e, = K.not_ayarlari("ek parça 954x110-93 45: alt cila: üst")["ek_parca"]; k, d, g, c = P.serbest_parca(e)
    assert k.area == 954 * (110 + 93) / 2 and not d and [round(x.length) for x in g] == [954] and c[0][0] == "i"
    e, = K.not_ayarlari("ek parça 2890x601 oyuk üst soldan 1116 643x316 oyuk sağ alttan 100 40x60")["ek_parca"]; k = P.serbest_parca(e)[0]
    assert k.area == 2890 * 601 - 643 * 316 - 40 * 60 and k.bounds == (0, 0, 2890, 601)
    with pytest.raises(ValueError, match="köşeye taşıyor"): P.serbest_parca(K.not_ayarlari("ek parça 2890x601 oyuk üst soldan 2300 643x316")["ek_parca"][0])
    e, = K.not_ayarlari("ek parça 1522x579 delik 120x63 r5 soldan 40 alttan 60 kertik sol üst 1229x423 köşe sağ alt 68x100")["ek_parca"]; k, d, g, c = P.serbest_parca(e)
    assert abs(k.area - (1522 * 579 - 1229 * 423 - 68 * 100 / 2)) < 1 and d[0].bounds == (40, 60, 160, 123) and abs(d[0].area - (120 * 63 - 25 * (4 - math.pi))) < 1


# ── paneller ──
def test_kose_donusu_45_ve_kisa_uc():
    """Lavin: mimar 9 numaralı köşede 66 mm'lik dönüş parçasını 45° kesmiş, 22-23 kısa ucuna panel koymamış."""
    p = paneller(LAVIN, yalin(LAVIN)); d = p["8-10"]; assert 60 <= d.w <= 75 and len(d.alin) == 1 and "22-23" not in p
    for ad, m in (("6-8", 1062), ("10-11", 1444), ("12-18", 2890), ("19-21", 1527)): assert abs(p[ad].w - m) <= 10, (ad, p[ad].w)
    assert "8-10" not in paneller(LAVIN, yalin(LAVIN) + "\npanel yok: 8-10") and "22-23" in paneller(LAVIN, yalin(LAVIN) + "\npanel var: 22-23")


def test_panel_kalinligi_45_payini_belirler():
    a, b = (paneller(LAVIN, yalin(LAVIN) + f"\npanel kalınlığı {k} mm")["8-10"].w for k in (20, 12)); assert abs(a - b - 8) < 0.5


def test_ekrandan_panel_ve_cila():
    m = yalin(LAVIN); d = I.durum(LAVIN, m); e = {x["tad"]: x for x in d["kenarlar"] if x["panel"]}
    assert e["8-10"]["panel"]["kisa"] and e["22-23"]["panel"]["yok"] and e["22-23"]["panel"]["kisa_uc"]
    y = lambda m, ad, alan, v: I.uygula(LAVIN, m, {"is": "kenar", "kenar": ad, "alan": alan, "deger": v})
    n = y(m, "22-23", "panel_yok", False); assert "panel var: 22-23" in n and y(n, "22-23", "panel_yok", True).strip() == m.strip()
    n = y(m, "8-10", "panel_yok", True); assert "panel yok: 8-10" in n and y(n, "8-10", "panel_yok", False).strip() == m.strip()
    n = y(m, "10-11", "cila", {"sag": True, "ust_sag": 360}); assert "cila duvar 10-11 sağ üst sağdan 360" in n.splitlines()
    assert y(n, "10-11", "cila", {}).strip() == m.strip()
    h = ekran(YURU, d=I.durum(LAVIN, n))["hepsi"]; assert "Köşe dönüşü 8-10" in h[2] and "cilalı: sağ, üst sağdan 36 cm" in h[4] and "konmaz" not in h[2] + h[4]


def test_pes_pese_cila_secimi_kaybolmaz():
    """Cila boyu yazılıp kaydı beklenmeden kenar seçilince yazılan boy silinmez."""
    s = ekran("""IS.d = g.d; IS.birim = "cm"; IS.sec = {t: "kenar", ad: "10-11"}; const l = [];
      isIstek = async i => { l.push(i.deger); await new Promise(r => setTimeout(r, 5)); isKenar(i.kenar).satir.cila = i.deger; return true };
      isAlanYaz("k:cila_ust_sag", "36"); isYap({y: "cila", a: "sag"}); await isKuyruk; return l""", d=I.durum(LAVIN, yalin(LAVIN)))
    assert len(s) == 2 and s[1]["ust_sag"] == 360 and s[1]["sag"] is True, s


def test_ekrandan_ek_parca():
    m = yalin(LAVIN); o = {"tur": "ek_parca", "adet": 2, "w": 954, "h": 110, "h2": 93, "gonye": ["alt"], "cila": {"ust": [None, None]}, "ad": "pencere sol", "delik": [{"w": 60, "h": 40, "r": 5, "sol": 100, "alt": 20}], "kose": []}
    n = I.uygula(LAVIN, m, {"is": "ekle", "oge": o}); s = "ek parça 2 adet 954x110-93 45: alt cila: üst delik 60x40 r5 soldan 100 alttan 20 ad: pencere sol"; assert s in n.splitlines()
    x = next(q for q in I.durum(LAVIN, n)["ogeler"] if q["tur"] == "ek_parca"); assert I.uygula(LAVIN, n, {"is": "sil", "yazi": x["yazi"]}).strip() == m.strip()
    with pytest.raises(ValueError, match="sığmıyor"): I.uygula(LAVIN, m, {"is": "ekle", "oge": {**o, "delik": [{"w": 960, "h": 40, "sol": 0, "alt": 20}]}})
    b = calistir(LAVIN, n)[1]; k = [p for p in b.parts if p.ad == "pencere sol"]; assert len(k) == 2 and all(p.w == 954 and len(p.cutouts) == 1 and len(p.alin) == 1 and [t for t, _ in p.yazilar] == ["i"] for p in k)


# ── çizim ──
@pytest.fixture(scope="module")
def cizim():
    durum, b = calistir(LAVIN, yalin(LAVIN) + "\niç köşe r5\ncila duvar 10-11 sağ üst sağdan 360\nek parça 954x110-93 45: alt ad: pencere sol\nek parça 600x400 delik 120x63 r5 soldan 40 alttan 135"); assert durum == "hazir"
    return b, b.cikti_dizin + "/final_cizim.dxf", b.cikti_dizin + "/tezgah_plani.dxf"


def test_final_cizimde_yazilar_ve_gercek_yaylar(cizim):
    b, f, _ = cizim; msp = ezdxf.readfile(f).modelspace(); yazi = [e.dxf.text for e in msp.query("TEXT")]
    assert "i" in yazi and "i36" in yazi and any("pencere sol" in t for t in yazi) and yazi.count("alt") >= sum(p.tip == "yan_panel" for p in b.parts)
    assert any(p.has_arc for p in msp.query("LWPOLYLINE") if p.dxf.layer == "0" and p.closed)


def test_kesim_listesinde_her_parca_bir_kez(cizim):
    b, _, p = cizim; d = ezdxf.readfile(p); msp = d.modelspace(); ks = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "0" and e.closed]
    olcu = lambda e: tuple(sorted(round(v) for v in list(bbox.extents([e]).size)[:2])); hepsi = [olcu(e) for e in ks]
    for q in b.parts: assert any(abs(o[0] - min(q.w, q.h)) <= 1 and abs(o[1] - max(q.w, q.h)) <= 1 for o in hepsi), (q.id, q.w, q.h)
    assert not d.audit().errors
