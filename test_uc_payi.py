"""Bir kenarın iki ucuna ayrı pay (dolaba dayanan uç: arkadan 4, önden 2 mm)."""
import math
import pytest
from mermer import isaret as I, leica, leica_kural as K
from test_bosluk import ekran, pytestmark as node_gerekir
from test_isaret import DOSYALAR, parcalar

GIZEA = "examples/gizea/gizea1_2d.dxf"


def _pay(p, a, b): return ((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / math.dist(a, b)      # + dışarı


def bosluklar(yol, metin):
    """Kenar başına, lazer çizgisine göre taşın iki ucundaki pay: {ad: (başta, sonda)}."""
    L = I._oku(yol, metin)[0]; out = {}
    for k, tt in enumerate(L.kenarlar):
        for (p, q, _), ad, h in zip(tt, L.kenar_adlari[k], L.kenar_ham[k]):
            if h[0] is not None and math.dist(*h) > 1: out[frozenset(ad)] = (_pay(p, *h), _pay(q, *h))
    return out


def yan_kenarlar(d): return [e for e in d["kenarlar"] if e["pay_uc"] and e["sec"]]


@pytest.mark.parametrize("yol", DOSYALAR)
def test_arkadan_4_onden_2(yol):
    """Ölçü hangi yönde alınmış olursa olsun 4 mm duvar tarafına, 2 mm mutfak tarafına gelir; öbür kenarlar oynamaz."""
    m = "açık uç yok\nön taşma 20"; d = I.durum(yol, m); once = bosluklar(yol, m); yanlar = yan_kenarlar(d)
    for e in yanlar:
        arka, on = e["pay_uc"]; v = [0, 0]; v[arka], v[on] = -4, -2
        uc = (e["a"], e["b"]); onler = [x for x in d["kenarlar"] if x["on"] and x["tezgah"] == e["tezgah"]]
        yakin = lambda p: min(math.dist(p, q) for x in onler for q in (x["a"], x["b"])); assert yakin(uc[on]) < 1 < yakin(uc[arka]), e["ad"]
        y = I.uygula(yol, m, {"is": "kenar", "kenar": e["ad"], "alan": "tasma", "deger": v}); b = bosluklar(yol, y); ad = frozenset(e["adlar"])
        k = next(x for x in b if ad <= x); assert abs(b[k][arka] + 4) < .3 and abs(b[k][on] + 2) < .3, (e["ad"], b[k])
        assert all(abs(b[x][i] - once[x][i]) < .3 for x in b if x != k for i in (0, 1)), e["ad"]
        s = next(x for x in I.durum(yol, y)["kenarlar"] if x["ad"] == e["ad"] and x["sec"])["satir"]["tasma"]["mm"]; assert s == v, "ekran yazdığını geri okur"
        assert not [h for h in I.durum(yol, y)["hatalar"] if "aşma" in h]
    if yol == GIZEA: assert len(yanlar) == 2


def test_final_parca_egik_kesilir():
    ort = "eviye yok\nocak yok\narka yok\naçık uç yok\nön taşma 10\nplaka 3200x1600\n"; d = I.durum(GIZEA, ort); e = yan_kenarlar(d)[0]; arka, on = e["pay_uc"]
    v = [0, 0]; v[arka], v[on] = -4, -2; m = I.uygula(GIZEA, ort, {"is": "kenar", "kenar": e["ad"], "alan": "tasma", "deger": v})
    (s0, p0), (s1, p1), (s2, p2) = (parcalar(GIZEA, x) for x in (ort, m, I.uygula(GIZEA, ort, {"is": "kenar", "kenar": e["ad"], "alan": "tasma", "deger": -4})))
    alan = lambda p: sum(q[4] for q in p if q[1] == "tezgah"); assert s0 == s1 == s2 == "hazir" and len(p0) == len(p1)
    uz = e["ham_u"] / 1000; assert abs((alan(p0) - alan(p1)) - uz * .001) < 3e-4 and abs((alan(p0) - alan(p2)) - uz * .002) < 3e-4, "2/2'den 4/2'ye üçgen, 4/4'e şerit kadar azalır"


@pytest.mark.parametrize("satir,deger", [("-4/-2", (-4, -2)), ("-4 / -2 mm", (-4, -2)), ("-0,4/-0,2 cm", (-4, -2)), ("-0,4 cm/-0,2", (-4, -2)), ("-4/-4", -4), ("0,4 cm", 4), ("15", 15), ("5/-3", (5, -3))])
def test_not_satiri(satir, deger):
    ay = K.not_ayarlari("taşma 5-6: " + satir); assert ay["kenar_tasma"] == [("5", "6", deger)] and not ay["tasma_hatasi"]
    d = I.satir_oku("taşma 5-6: " + satir); assert d["mm"] == deger and I.satir_oku(I.satir_yaz(d)) == d


@pytest.mark.parametrize("satir", ["-4 -2", "4 ve 2", "-4/-2/3", "-4, -2", "arkadan 4 önden 2", "0, 21-23: 5"])
def test_okunamayan_ikinci_sayi_sessizce_atlanmaz(satir):
    assert I.satir_oku("taşma 5-6: " + satir) is None
    assert any("okunamadı" in h for h in I.durum(GIZEA, f"açık uç yok\nön taşma 10\ntaşma 6-7: {satir}")["hatalar"])


def test_ters_yazilan_noktalar_ayni_ucu_gosterir():
    e = yan_kenarlar(I.durum(GIZEA, "açık uç yok"))[0]; a, b = e["adlar"][0], e["adlar"][-1]; m = "açık uç yok\nön taşma 10\n"
    x, y = (bosluklar(GIZEA, m + s) for s in (f"taşma {a}-{b}: -4/-2", f"taşma {b}-{a}: -2/-4")); assert x == y


def test_tur_degisince_iki_uclu_pay_silinir():
    m = "açık uç yok\nön taşma 10\ntaşma 6-7: -4/-2"; assert "taşma" not in I.uygula(GIZEA, m, {"is": "uclar", "secim": {"6-7": True}}).replace("ön taşma", "")
    assert "taşma 6-7" not in I.uygula(GIZEA, m, {"is": "kenar", "kenar": "6-7", "alan": "tasma", "deger": None})


FORM = """IS.d = g.d; IS.birim = g.birim; IS.form = null; IS.tasma = g.yon; IS.cift = g.cift; const e = isKenar(g.ad); IS.sec = {t: "kenar", ad: g.ad}; return {form: isKenarForm(e), fark: adFark(e)}"""


@pytest.mark.skipif(node_gerekir.args[0], reason="node yok")
def test_ekranda_arkadan_onden():
    f = lambda m, ad, yon=None, cift=None, birim="cm": ekran(FORM, d=I.durum(GIZEA, m), ad=ad, yon=yon, cift=cift, birim=birim); m = "açık uç yok\nön taşma 10\n"
    s = f(m, "6-7")["form"]; assert "Arkadan" not in s and "k:tasma" not in s, "seçilmeden kutu çıkmaz"
    s = f(m, "6-7", "ic")["form"]; assert "Arkadan içeri" in s and "Önden içeri" in s and "4 mm için 0,4 yazın" in s and "k:tasma" not in s
    y = I.uygula(GIZEA, m, {"is": "kenar", "kenar": "6-7", "alan": "tasma", "deger": [(-4, -2), (-2, -4)][next(e for e in I.durum(GIZEA, m)["kenarlar"] if e["ad"] == "6-7")["pay_uc"][0]]})
    s = f(y, "6-7"); assert s["fark"] == "arkadan 0,4 cm, önden 0,2 cm içeri" and 'value="0,4"' in s["form"] and 'value="0,2"' in s["form"] and s["form"].index('value="0,4"') < s["form"].index('value="0,2"')
    assert f(y, "6-7", birim="mm")["fark"] == "arkadan 4 mm, önden 2 mm içeri"
    s = f(m, "2-5", "dis")["form"]; assert "k:tasma" in s and "İki ucu farklı" in s
    s = f(m, "2-5", "dis", "2-5")["form"]; assert "Sol uçta dışarı" in s and "Sağ uçta dışarı" in s and "k:tasma" not in s


@pytest.mark.skipif(node_gerekir.args[0], reason="node yok")
def test_iki_ucu_farkli_dugmesi_secimi_kapatmaz():
    """'İçeri' seçiliyken basılır: yön korunur, iki kutu açılır (düğme seçimi sıfırlayınca kutular kapanıyordu)."""
    s = ekran("""IS.d = g.d; IS.birim = "cm"; IS.form = null; IS.sec = {t: "kenar", ad: "2-5"}; IS.tasma = "ic"; IS.goruldu = new Set(); IS.adim = 0; IS.taslak = {}; isYap({y: "cift"}); return {yon: IS.tasma, cift: IS.cift, form: isKenarForm(isKenar("2-5"))}""", d=I.durum(GIZEA, "açık uç yok\nön taşma 10"))
    assert s["yon"] == "ic" and s["cift"] == "2-5" and "Sol uçta içeri" in s["form"]
