"""İşaretleme ekranı: yalnız ekran seçimleriyle kurulan iş, elle yazılmış (kağıtla doğrulanmış) notla aynı parçaları vermeli."""
import base64, glob, math, os, sys, tempfile
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from mermer import isaret as I, leica, leica_kural as K
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra

DOSYALAR = [f for f in sorted(glob.glob("examples/**/*2d*.dxf", recursive=True)) if leica.ham_leica_mi(f)]


def notu(yol):
    tam = yol.replace(".dxf", "_not_tam.txt")
    return open(tam if os.path.exists(tam) else yol.replace(".dxf", "_not.txt"), encoding="utf-8").read()


def parcalar(yol, metin):
    b = Baglam(girdi_dxf=yol, girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(prefix="isaret"), sade=True, onayli=True)
    o = Orkestra(); o.calistir(b)
    return o.durum, [(p.id, p.tip, round(p.w, 1), round(p.h, 1), round(p.alan_m2, 4), [tuple(round(v, 1) for v in c.bounds) for c in p.cutouts],
                      [(t, tuple(round(v, 1) for v in g.bounds)) for t, g in p.bekleyen], round(sum(a.length for a in p.alin), 1),
                      sorted((round(x, 1) + 0.0, round(y, 1) + 0.0) for x, y in p.outline.exterior.coords[:-1])) for p in b.parts]


class Ekran:
    """Sitedeki seçimleri sırayla yapar."""
    def __init__(self, yol, metin=""): self.yol, self.m = yol, metin
    def yap(self, **i): self.m = I.uygula(self.yol, self.m, i); return self
    def genel(self, **a):
        for k, v in a.items(): self.yap(**{"is": "genel", "alan": k, "deger": v})
        return self
    def uclar(self, **a): return self.yap(**{"is": "uclar", "secim": {k[1:].replace("_", "-"): v for k, v in a.items()}})
    def kenar(self, ad, **a):
        for k, v in a.items(): self.yap(**{"is": "kenar", "kenar": ad, "alan": k, "deger": v})
        return self
    def ekle(self, tur, kenar=None, **a): return self.yap(**{"is": "ekle", "oge": {"tur": tur, "kenar": kenar, **a}})
    def durum(self): return I.durum(self.yol, self.m)


def gizea1():
    e = Ekran("examples/gizea/gizea1_2d.dxf").genel(is_adi="Gizea Çeşme 1", duvar_payi=5, on_tasma=10, serit=38).uclar(k16_17=False, k6_7=False)
    e.genel(arka={"tur": "panel", "mm": 627}, kalinlik_dus=38).kenar("16-17", dik=True, panel_yok=True).kenar("6-7", panel_yok=True)
    e.ekle("eviye", "2-5", yan="soldan", bas=600, dolap=1125).ekle("ocak", "18-19", w=560, h=490, r=5, yan="sagdan", bas=20, dolap=565, kay=-60)
    e.kenar("8-12", panel_boy=[2860], panel_h={"sol": 632, "sag": 627}).kenar("13-15", panel_boy=[1645], panel_h={"sol": 627, "sag": 627})
    return e.ekle("priz", "8-12", adet=4, sol=2350, neden="ustten", dik=340)


def gizea2():
    e = Ekran("examples/gizea/gizea2_2d.dxf").uclar(k4_5=False, k16_17=True).genel(duvar_payi=5, on_tasma=10, serit=38, arka={"tur": "panel", "mm": 627}, kalinlik_dus=38)
    e.kenar("16-17", tasma=20).kenar("4-5", panel_yok=True).ekle("eviye", "18-1", yan="soldan", bas=1200, dolap=900)
    e.ekle("ocak", "2-3", w=560, h=490, r=5, yan="sagdan", bas=20, dolap=565, kay=-60)
    e.kenar("9-14", panel_boy=[2700], panel_h={"sol": 627, "sag": None}).kenar("6-8", panel_boy=[1175], panel_h={"sol": 627, "sag": 630})
    e.ekle("priz", "9-14", adet=2, sol=300, neden="ustten", dik=325).ekle("priz", "9-14", adet=3, sol=2205, neden="ustten", dik=345)
    return e.ekle("ek_tezgah", w=600, h=435, alin=["on", "sol"])


def gizea3():
    e = Ekran("examples/gizea/gizea3_2d.dxf").genel(duvar_payi=5, on_tasma=10, serit=38, arka={"tur": "panel", "mm": 627}, kalinlik_dus=38)
    e.uclar(k4_5=False, k19_20=True).uclar(k17_18=True)
    for k in ("17-18", "19-20"): e.kenar(k, tasma=15, kenar_alin=155)
    e.ekle("eviye", "22-1", yan="soldan", bas=1190, dolap=565).ekle("ocak", "2-3", w=560, h=490, r=5, yan="sagdan", bas=260, dolap=565)
    e.kenar("4-5", panel_yok=True).kenar("9-12", panel_boy=[2395], panel_h={"sol": 623, "sag": 627}).kenar("6-8", panel_boy=[1735], panel_h={"sol": 627, "sag": 622})
    e.ekle("kertik", "9-12", w=45, h=315, sol=0).ekle("priz", "9-12", adet=2, sol=60, neden="ustten", dik=335).ekle("priz", "9-12", adet=3, sol=1975, neden="ustten", dik=357)
    return e.ekle("ek_parca", w=560, h=287).ekle("ek_parca", w=55, h=287).ekle("ek_tezgah", w=885, w2=820, h=540, alin=["on"]).ekle("ek_tezgah", w=580, h=580, alin=["on", "sol"])


def gizea4():
    e = Ekran("examples/gizea/gizea4_2d.dxf").yap(**{"is": "nokta", "adlar": ["12"], "tur": "isaret"}).yap(**{"is": "duvar_cizgi", "k": ["13", "14"], "deger": True})
    e.uclar(k23_24=False, k7_8=True).uclar(k9_11=True).genel(duvar_payi=5, on_tasma=10, serit=38, arka={"tur": "panel", "mm": 629}, kalinlik_dus=38)
    e.kenar("9-11", tasma=230, ayak={"w": 595, "h": 909}).kenar("7-8", tasma=39, ayak={"w": 760, "h": 909}).kenar("23-24", panel_yok=True)
    e.ekle("eviye", "2-4", yan="soldan", bas=1124, dolap=630).ekle("ocak", "25-1", w=560, h=490, r=5, yan="sagdan", bas=198, dolap=565)
    e.kenar("15-19", panel_boy=[2530], panel_h={"sol": 629, "sag": 628}, cila={"sol": True, "ust": 212}).kenar("20-22", panel_boy=[1365], panel_h={"sol": 626, "sag": 629})
    return e.ekle("kertik", "15-19", w=22, h=12, sol=212).ekle("priz", "15-19", adet=2, sol=270, neden="ustten", dik=340).ekle("priz", "15-19", adet=3, sol=2018, neden="ustten", dik=340)


def zeyden():
    e = Ekran("examples/zeyden/zeyden_2d.dxf").yap(**{"is": "nokta", "adlar": ["10", "11", "13"], "tur": "isaret"}).uclar(k24_25=True, k4_7=True)
    e.yap(**{"is": "kismi", "kenar": "19-23", "bas": "23", "son": "21"}).genel(on_tasma=20, arka={"tur": "yok"}, tas={"ad": "Amazonica", "mm": 39}, plaka=[3200, 1600])
    e.kenar("24-25", uzat=490).kenar("4-7", tasma=0).kenar("21-23", tasma=5)
    return e.ekle("eviye", yer="1+1445", w=840, h=480, r=17.5, montaj="ustten").ekle("ocak", yer="1+325", w=561, h=491, r=5)


SIRA = lambda l: sorted(l, key=lambda p: (p[1], p[0]) if p[1] == "tezgah" else (p[1], str(p[2:])))
YALIN = lambda l: [p[1:] for p in SIRA(l)]


@pytest.mark.parametrize("kur", [gizea1, gizea2, gizea3, gizea4, zeyden], ids=lambda f: f.__name__)
def test_yalniz_ekranla_kurulan_is_dogrulanmis_notla_ayni(kur):
    e = kur(); d = e.durum(); assert not d["hatalar"], d["hatalar"]
    d1, p1 = parcalar(e.yol, e.m); d2, p2 = parcalar(e.yol, notu(e.yol))
    assert d1 == d2 == "hazir" and YALIN(p1) == YALIN(p2)


@pytest.mark.parametrize("yol", DOSYALAR)
def test_ornek_satirlar_gidis_donus_ayni(yol):
    ek = lambda m: {**(a := K.not_ayarlari(m)), "panel_h": {k: v if isinstance(v, tuple) else (v, v) for k, v in a["panel_h"].items()}}
    bos = lambda m: [{k: v for k, v in b.items() if k != "ad"} for b in K.not_bosluklari(m)]
    for s in notu(yol).splitlines():
        if (d := I.satir_oku(s)) is None: continue
        y = I.satir_yaz(d)
        assert I.satir_oku(y) == d and ek(y) == ek(s.split("#")[0]) and bos(y) == bos(s.split("#")[0]), (s, y)


@pytest.mark.parametrize("yol", DOSYALAR)
def test_bos_nottan_ve_dolu_nottan_ekran_acilir(yol):
    d = I.durum(yol, ""); k = [x["konu"] for x in d["eksik"]]
    assert {"uclar", "on_tasma", "arka", "eviye", "ocak"} <= set(k) and not d["hatalar"] and any(e["sec"] for e in d["kenarlar"])
    adlar = [e["ad"] for e in d["kenarlar"] if e["sec"]]; assert len(adlar) == len(set(adlar))
    d = I.durum(yol, notu(yol)); assert not d["hatalar"], d["hatalar"]


@pytest.mark.parametrize("yol", DOSYALAR)
def test_her_kenar_acikta_ve_duvarda_yapilabilir(yol):
    """Çizimdeki hangi kenara tıklanırsa tıklansın yalnız o kenar değişir ve geri alınabilir."""
    e0 = Ekran(yol); d = e0.durum()
    e0.yap(**{"is": "nokta", "adlar": next((x["noktalar"] for x in d["eksik"] if x["konu"] == "isaret"), []), "tur": "isaret"})
    d = e0.durum(); uc = [k["ad"] for k in d["kenarlar"] if k["uc"] and k["sec"]]
    if uc: e0.yap(**{"is": "uclar", "secim": {k: False for k in uc}})
    acik = lambda e: {k["ad"]: k["on"] for k in e.durum()["kenarlar"] if k["sec"] and not k["basamak"]}
    for ad, on in acik(e0).items():
        e = Ekran(yol, e0.m); once = acik(e); e.yap(**{"is": "uclar", "secim": {ad: not on}}); sonra = acik(e)
        assert {k for k in sonra if sonra[k] != once.get(k)} == {ad}, (ad, e.m)
        e.yap(**{"is": "uclar", "secim": {ad: on}}); assert acik(e) == once, (ad, e.m)


def test_uclar_cevaplanmadan_tek_kenar_acilamaz():
    e = Ekran("examples/gizea/gizea4_2d.dxf")
    with pytest.raises(ValueError, match="23-24, 7-8"): e.uclar(k9_11=True)


def test_turu_degisen_kenarin_eski_olculeri_silinir():
    e = gizea4(); assert "taşma 9-11: 230" in e.m and "ayak 9-11" in e.m
    e.uclar(k9_11=False); assert "9-11" not in e.m                      # duvar olan kenar 23 cm dışarı taşmasın
    e = gizea1(); e.uclar(k8_12=True); assert "duvar 8-12" not in e.m and "panel 8-12" not in e.m and "yüksekliği 8-12" not in e.m


def test_elle_yazilan_satirlar_korunur_ve_yerinde_degisir():
    m = "Ali Bey mutfak, ön taşma 20, tezgah arası 60 cm olsun\n# usta notu\nkapı tarafı dikkat\nplaka 3200x1600   # büyük plaka"
    e = Ekran("examples/gizea/gizea2_2d.dxf", m).genel(on_tasma=10, arka={"tur": "panel", "mm": 627}, is_adi="Ali")
    assert e.m.splitlines() == ["İş adı: Ali", "Ali Bey mutfak, ön taşma 10, tezgah arası 62,7 cm olsun", "# usta notu", "kapı tarafı dikkat", "plaka 3200x1600   # büyük plaka"]
    d = e.durum(); assert d["genel"]["on_tasma"] == 10 and d["genel"]["arka"] == {"tur": "panel", "mm": 627}
    assert e.genel(on_tasma=None).m.splitlines()[1] == "Ali Bey mutfak, tezgah arası 62,7 cm olsun"


def test_tas_kalinligi_degisince_ada_karismaz():
    e = Ekran("examples/gizea/gizea2_2d.dxf").genel(tas={"ad": "Amazonica", "mm": 39}); g = e.durum()["genel"]; assert (g["tas"], g["kalinlik"]) == ("Amazonica", 39)
    e.genel(tas={"ad": g["tas"], "mm": 20}); g = e.durum()["genel"]; assert e.m == "taş: Amazonica 2 cm" and (g["tas"], g["kalinlik"]) == ("Amazonica", 20)


def test_bos_is_adi_satiri_final_cizimin_basligina_karismaz():
    assert K.is_adi("İş adı: \nön taşma 10") == "" and K.is_adi("ön taşma 10\niş adı: Ali Bey \nplaka 3200x1600") == "Ali Bey"


def test_kalibin_bos_satirlari_doldurulur():
    yol = "examples/gizea/gizea2_2d.dxf"; k = leica.sablon(leica.oku(yol, "")); e = Ekran(yol, k); n = len(k.splitlines())
    e.genel(on_tasma=10, duvar_payi=5, arka={"tur": "cita", "mm": 40}).uclar(k4_5=False, k16_17=False).ekle("ocak", "2-3", w=560, h=490, yan="soldan", bas=900)
    assert len(e.m.splitlines()) == n and "ön taşma ___" not in e.m and "açık uç: ___" not in e.m and "ocak ___" not in e.m
    assert not {"on_tasma", "arka", "uclar", "ocak"} & {x["konu"] for x in e.durum()["eksik"]}
    assert e.durum()["genel"]["is_adi"] == ""                                       # boş 'İş adı:' satırı alttaki satırı ad sanmasın
    e.genel(eviye_yok=True); assert len(e.m.splitlines()) == n and e.m.splitlines()[1] == "eviye yok"


@pytest.mark.parametrize("alan,v,ne", [("on_tasma", 1000, "birimi"), ("on_tasma", None, None), ("duvar_payi", 500, "birimi"), ("tas", {"ad": "Milet"}, "kalınlığı"), ("on_tasma", 12.5, "tam milimetre")])
def test_birim_hatasi_nota_yazilmaz(alan, v, ne):
    e = Ekran("examples/gizea/gizea2_2d.dxf", "ön taşma 10")
    if ne is None: assert e.genel(**{alan: v}).m == ""; return
    with pytest.raises(ValueError, match=ne): e.genel(**{alan: v})
    assert e.m == "ön taşma 10"


def test_eviye_yanlis_kenara_ve_kucuk_olcuyle_konmaz():
    e = Ekran("examples/gizea/gizea2_2d.dxf").uclar(k4_5=False, k16_17=False)
    with pytest.raises(ValueError, match="ön kenardan"): e.ekle("eviye", "9-14", yan="soldan", bas=500, dolap=900)
    with pytest.raises(ValueError, match="birimi"): e.ekle("eviye", "18-1", yan="soldan", bas=500, dolap=900, w=76, h=44)      # mm yerine cm
    with pytest.raises(ValueError, match="duvar kenarına"): e.ekle("priz", "18-1", adet=2, sol=100, dik=100)


def test_eviye_yok_ile_eviye_birlikte_kalmaz():
    e = Ekran("examples/gizea/gizea2_2d.dxf", "eviye yok, ocak yok").ekle("eviye", "18-1", yan="soldan", bas=1200, dolap=900)
    assert "eviye yok" not in e.m and "ocak yok" in e.m and e.durum()["genel"]["eviye"] == "var"
    e.genel(eviye_yok=True); assert "kenar 18-1" not in e.m and e.durum()["genel"]["eviye"] == "yok"


def test_satir_metniyle_silinir_ve_duzeltilir():
    e = gizea2(); p = [o for o in e.durum()["ogeler"] if o["tur"] == "priz"]; assert len(p) == 2
    e.genel(is_adi="Yeni"); e.yap(**{"is": "sil", "yazi": p[0]["yazi"]})                  # üste satır eklense de doğru satır silinir
    assert p[0]["yazi"] not in e.m and p[1]["yazi"] in e.m
    e.yap(**{"is": "degistir", "yazi": p[1]["yazi"], "oge": {**p[1], "sol": 2000}}); assert "priz 3'lü duvar 9-14 soldan 2000 üstten 345" in e.m
    with pytest.raises(ValueError, match="artık yok"): e.yap(**{"is": "sil", "yazi": p[0]["yazi"]})


def test_soldan_ve_ortasindan_yazilan_yerler_eski_yazimla_ayni_yere_duser():
    yol = "examples/gizea/gizea2_2d.dxf"; ort = "ön taşma 10\naçık uç yok\ntezgah arası 60 cm\nocak yok\neviye 760x440 r15 alttan kenar 18-1 soldan {}\n"
    a, b = (parcalar(yol, ort.format(x)) for x in ("1200 dolap 900", "1650 ortası")); assert a == b and a[0] == "hazir"
    t = ort.format("1200 dolap 900"); H = 600
    a, b = (parcalar(yol, t + x) for x in (f"priz 122x63 duvar 9-14 soldan 500 üstten {H - 158 - 63}", "priz 122x63 duvar 9-14 soldan 500 tezgahtan 158")); assert a == b and any(p[5] for p in a[1] if p[0].startswith("P"))
    u = next(e for e in I.durum(yol, t)["kenarlar"] if e["ad"] == "9-14")
    L = leica.oku(yol, t); leica.kenarlari_uygula(L, t); d = next(w for w in leica._duvarlar(L) if "10" in w["adlar"]); x = leica._konum(d, dict(zip(L.numaralar, L.noktalar))["11"])
    for eski, yeni in ((f"pencere 600 yer 11+{{}} tezgahtan 285", "pencere 600 duvar 9-14 soldan {} tezgahtan 285"), ("pencere 600 yer 11+{}", "pencere 600 duvar 9-14 soldan {}"), ("davlumbaz 600 yer 11+{}", "davlumbaz 600 duvar 9-14 soldan {}")):
        orta = x + 200 if u["u"] - x >= x else x - 200                    # 'yer 11+200' duvarın uzun tarafına gider
        a, b = parcalar(yol, t + eski.format(200)), parcalar(yol, t + yeni.format(str(round(orta - 300, 1)).replace(".", ",")))
        assert a[0] == b[0] == "hazir" and len(a[1]) == len(b[1]), (yeni, a, b)
        for p, q in zip(a[1], b[1]): assert p[:2] == q[:2] and abs(p[2] - q[2]) < 1 and abs(p[3] - q[3]) < 1 and abs(p[4] - q[4]) < 0.001


def test_yaricap_virgulle_yazilinca_satirin_kalani_kaybolmaz():
    b, = K.not_bosluklari("eviye 710x390 r17,5 yer 29+1595 alttan")
    assert b["r"] == 17.5 and b["yer"] == ("29", "+", "1595") and b["montaj"] == "alttan"
    assert [x["tur"] for x in K.not_bosluklari("eviye 710x390 yer 1-2, ocak 560x490 yer 3-4")] == ["eviye", "ocak"]


def test_egik_duvar_eklenir_kaldirilir_ve_koseyi_kesmeyen_kabul_edilmez():
    e = Ekran("examples/gizea/gizea4_2d.dxf").yap(**{"is": "duvar_cizgi", "k": ["13", "14"], "deger": True}); d = e.durum()
    assert e.m.splitlines() == ["işaret noktaları: 13, 14", "duvar çizgisi 13-14"] and d["duvar_cizgileri"] == [{"k": ["13", "14"], "yazi": "duvar çizgisi 13-14"}] and not d["elle"] and not d["ogeler"]
    assert any("Dışarı +" in h for h in d["hatalar"]) and not gizea4().durum()["hatalar"]                    # yandaki kenarın taşması yazılınca düzelir
    assert e.yap(**{"is": "duvar_cizgi", "k": ["13", "14"], "deger": False}).m == "işaret noktaları: 13, 14"
    for k in (["2", "3"], ["13", "15"]):
        with pytest.raises(ValueError, match="kesmiyor|art arda"): e.yap(**{"is": "duvar_cizgi", "k": k, "deger": True})


def test_son_noktadan_ilk_noktaya_gecen_kenar():
    assert K.not_ayarlari("açık uç: 22-1")["acik_uc"] == {("22", "1")} and I._parcala(["20", "22", "1", "2"]) == [("20", "22"), ("22", "1"), ("1", "2")]
    assert I._sirali(["1", "19", "18"], [str(i) for i in range(1, 20)]) == ["18", "19", "1"]


def test_sunucu_ucu():
    import sunucu
    dxf = base64.b64encode(open("examples/gizea/gizea2_2d.dxf", "rb").read()).decode()
    r = sunucu.isaretle({"dxf_b64": dxf, "metin": "", "islem": {"is": "genel", "alan": "on_tasma", "deger": 10}})
    assert r["metin"] == "ön taşma 10" and r["genel"]["on_tasma"] == 10 and len(r["noktalar"]) == 19
    with pytest.raises(ValueError, match="DXF"): sunucu.isaretle({"metin": ""})
    b64 = lambda v: base64.b64encode(v).decode()
    with pytest.raises(ValueError, match="geçerli bir DXF değil"): sunucu.isaretle({"dxf_b64": b64(b"bu bir dxf degil"), "metin": ""})
    with pytest.raises(ValueError, match="ham lazer ölçümü değil"): sunucu.isaretle({"dxf_b64": b64(open("examples/esma/esma_mimar.dxf", "rb").read()), "metin": ""})


def test_birak_sonra_olcu_sec():
    """Ekranda eviye önce yerine bırakılır, ölçüsü sonra seçilir: ölçüsüzken satırıyla birlikte bekler, seçilince aynı ortada kesilir."""
    e = Ekran("examples/gizea/gizea1_2d.dxf").uclar(k16_17=False, k6_7=False)
    on = max((k for k in e.durum()["kenarlar"] if k["on"] and k["sec"] and not k["basamak"]), key=lambda k: k["u"]); orta = round(on["u"] / 2)
    e.ekle("eviye", on["ad"], yan="soldan", bas=orta); d = e.durum(); yazi = d["ogeler"][0]["yazi"]
    assert [b["yazi"] for b in d["bekleyen"]] == [yazi] and not d["kesimler"]
    e.yap(**{"is": "degistir", "yazi": yazi, "oge": {"tur": "eviye", "kenar": on["ad"], "yan": "soldan", "bas": orta, "w": 500, "h": 400, "r": 10, "montaj": "alttan"}}); d = e.durum()
    assert not d["bekleyen"] and len(d["kesimler"]) == 1 and d["kesimler"][0]["yazi"] == d["ogeler"][0]["yazi"]
    yol = d["kesimler"][0]["yol"]; m = [(min(p[i] for p in yol) + max(p[i] for p in yol)) / 2 for i in (0, 1)]
    s, g = on["sol"], on["sag"]; L = ((g[0] - s[0]) ** 2 + (g[1] - s[1]) ** 2) ** .5
    assert abs(((m[0] - s[0]) * (g[0] - s[0]) + (m[1] - s[1]) * (g[1] - s[1])) / L - orta) < 2


def _kesim_yonu(d, i=0):
    y = d["kesimler"][i]["yol"]; a, b = max(zip(y, y[1:]), key=lambda c: (c[1][0] - c[0][0]) ** 2 + (c[1][1] - c[0][1]) ** 2)
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180


def _kenar_yonu(e): return math.degrees(math.atan2(e["b"][1] - e["a"][1], e["b"][0] - e["a"][0])) % 180


def test_kosedeki_kesim_yerinde_kalir():
    """Köşede kenarın hizasında taş bitmez: kesim öbür kolun ucuna gitmez, kenarın uzantısının önünde açılır."""
    d = I.durum("examples/gizea/gizea1_2d.dxf", "eviye 400x300 r10 alttan kenar 2-5 soldan 300 ortası\nocak 300x300 r5 kenar 2-5 sağdan 300 ortası\naçık uç: 6-7, 16-17"); e = next(k for k in d["kenarlar"] if k["ad"] == "2-5")
    L = math.dist(e["sol"], e["sag"]); q = [(e["sag"][i] - e["sol"][i]) / L for i in (0, 1)]
    for k, x in zip(sorted(d["kesimler"], key=lambda k: k["tur"] == "ocak"), (300, L - 300)):
        m = [(min(p[i] for p in k["yol"]) + max(p[i] for p in k["yol"])) / 2 - e["sol"][i] for i in (0, 1)]
        assert abs(m[0] * q[0] + m[1] * q[1] - x) < 3 and 150 < m[1] * q[0] - m[0] * q[1] < 450
    assert len(d["kesimler"]) == 2


@pytest.mark.parametrize("satir", ["kenar 21-23 soldan 1340 ortası", "kenar 21-23 sağdan 3078 ortası", "kenar 26-29 soldan 1340 ortası"])
def test_kesim_onundeki_kenara_paralel(satir):
    """Marmaris'in uzun kolunda iki ön kenar var, aralarında 1,4° fark: ölçü hangisinden verilirse verilsin kesim önündeki kenara (26-29) paralel açılır."""
    d = I.durum("examples/marmaris/marmaris_2d.dxf", f"eviye 710x390 r17,5 alttan {satir}\naçık uç yok"); k = {e["ad"]: e for e in d["kenarlar"] if e["sec"]}
    assert abs(_kenar_yonu(k["26-29"]) - _kenar_yonu(k["21-23"])) > 1 and len(d["kesimler"]) == 1
    assert abs(_kesim_yonu(d) - _kenar_yonu(k["26-29"])) < .05
    d = I.durum("examples/marmaris/marmaris_2d.dxf", "eviye 510x300 r17,5 alttan kenar 21-23 sağdan 650 ortası\naçık uç yok")           # kendi kenarının önünde kendi yönü
    assert abs(_kesim_yonu(d) - _kenar_yonu(k["21-23"])) < .05
