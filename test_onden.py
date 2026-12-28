"""Eviye / ocak kesiminin önden mesafesi: nota yazılır, motor o kadar içeri koyar, ekran aynı yeri gösterir; anlaşılmayan söz sessiz geçmez."""
import json, math, os, re, tempfile
import ezdxf, pytest
from shapely.geometry import LineString, Polygon
from mermer import isaret as I, leica_kural as K
from mermer.ajanlar import Baglam
from mermer.orkestra import Orkestra
from test_bosluk import DOSYALAR, UCLAR, ekran
from test_bosluk import pytestmark as node_gerek

U = "examples/grauwacke_u_mutfak/grauwacke_u_mutfak_2d.dxf"
INTEMA, ZEYDEN = (next(f for f in DOSYALAR if f.endswith(n)) for n in ("intema_guzelbahce_2d.dxf", "zeyden2_2d.dxf"))
u_mutfak = pytest.mark.skipif(not os.path.exists(U), reason="yarımadalı örnek bu kopyada yok")
ADA = "eviye yok\nalın kenarları: 1-2, 23-26, 27-28, 29-31, 31-33\nön taşma 10\narka çıta yok\nplaka 3300x1470\n"      # adanın dört yanı açık


def oku(n): return open(n, encoding="utf-8").read()
def u_notu(ocak="ocak 751x491 yer 17+778"): return oku(U.replace(".dxf", "_not.txt")).replace("ocak 751x491 yer 17+778", ocak)


def uzak(d, tur, ad):
    k, = [k for k in d["kesimler"] if k["tur"] == tur]; e = next(e for e in d["kenarlar"] if e["ad"] == ad)
    return LineString([e["a"], e["b"]]).distance(Polygon(k["yol"]))


def calis(yol, metin, onayli=False):
    b = Baglam(girdi_dxf=yol, girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(prefix="onden"), sade=True, onayli=onayli); o = Orkestra(); o.calistir(b)
    return o.durum, b


@pytest.mark.parametrize("yazi,mm", [("önden 50", 50), ("onden 50", 50), ("ÖNDEN 50", 50), ("önden: 50 mm", 50), ("önden 5 cm", 50), ("önden 52,5", 52.5), ("önden  50 mm içeride", 50)])
@pytest.mark.parametrize("satir", ["ocak 560x490 r5 yer 8-9 {}", "ocak 560x490 r5 {} yer 8-9", "ocak 560x490 r5 yer 8-9, {}", "eviye 760x440 r15 alttan kenar 2-5 soldan 1160 ortası {}",
                                   "eviye 760x440 r15 alttan kenar 2-5 soldan 600 dolap 1125 sola 60 {}"])
def test_onden_okunur(satir, yazi, mm):
    s = satir.format(yazi); (t,) = K.not_bosluklari(s); (y,) = K.not_bosluklari(satir.format("").rstrip(" ,"))
    assert t["onden"] == mm and not t["fazla"] and y["onden"] is None
    assert {k: v for k, v in t.items() if k not in ("ad", "onden")} == {k: v for k, v in y.items() if k not in ("ad", "onden")}
    o = I.satir_oku(s); assert o and o["onden"] == mm and I.satir_oku(I.satir_yaz(o)) == o            # ekran da aynı değeri okur, yazdığını geri okur


@pytest.mark.parametrize("satir,kalan", [("ocak 560x490 r5 yer 8-9 abc xyz", "abc xyz"), ("ocak 560x490 r5 yer 8-9 arkadan 50", "arkadan 50"), ("ocak 560x490 r5 yer 8-9, arkadan 50", "arkadan 50"),
                                         ("ocak 560x490 yer 8-9 önden 50 önden 60", "önden 60"), ("ocak 560x490 yer 8-9 önden", "önden"), ("ocak 560x490 yer 8-9 önden -50", "önden -50"),
                                         ("ocak 560x490 kenar 2-5 solda 900 ortası", "kenar 2-5 solda 900 ortası"), ("eviye 710x390 yer 1-2 ocak 560x490 yer 3-4", "ocak 560x490 yer 3-4")])
def test_anlasilmayan_soz_kalir(satir, kalan):
    assert K.not_bosluklari(satir)[0]["fazla"] == kalan


@pytest.mark.parametrize("satir", ["eviye 840x480 r17.5 yer 32+606 üstten", "eviye: 840 x 480 mm, alttan montaj", "ocak 560x490 r5 kenar 2-3 sağdan 20 dolap 565 sola 60", "eviye 710x390 r17,5 yer 29+1595 alttan.",
                                   "eviye blanco subline 500u alttan", "eviye kenar 22-1 soldan 1190 dolap 565"])
def test_bilinen_yazimlar_hata_olmaz(satir):
    t, = K.not_bosluklari(satir); assert not t["fazla"]


def test_ornek_notlarda_anlasilmayan_soz_yok():
    for yol in DOSYALAR:
        for n in (yol.replace(".dxf", "_not.txt"), yol.replace(".dxf", "_not_tam.txt")):
            if os.path.exists(n):
                m = K.kalibi_temizle(oku(n))[0]; assert not [t for t in K.not_bosluklari(m) if t.get("fazla")] and not K.sahipsiz_onden(m), n


@u_mutfak
def test_yarimadada_ocak_ic_kenardan_50():
    """Bitti sayılma şartı: 'önden 50' ocağı iç kenardan 50 mm içeri koyar; firmanın yerinden en çok 5 mm sapar."""
    d = I.durum(U, u_notu("ocak 751x491 yer 17+778 önden 50")); k = next(k for k in d["kesimler"] if k["tur"] == "ocak")
    assert not d["hatalar"] and abs(uzak(d, "ocak", "17-1") - 50) < 1 and (k["onden"], k["on_kenar"]) == (50, "17-1")
    f = json.load(open(U.replace("_2d.dxf", "_firma.json"))); firma = Polygon([(x - f["orijin"][0], y - f["orijin"][1]) for x, y in f["ocak"]]).centroid; biz = Polygon(k["yol"]).centroid
    assert abs(biz.x - firma.x) < 5
    durum, b = calis(U, u_notu("ocak 751x491 yer 17+778 önden 50")); kes = [(p, c) for p in b.parts for c in p.cutouts if abs(c.area - 751 * 491) < 500]
    assert durum == "hazir" and len(kes) == 1 and abs(kes[0][0].outline.exterior.distance(kes[0][1]) - 50) < 1       # kesilecek parçada da aynı


@u_mutfak
def test_yazilmazsa_yer_degismez():
    d = I.durum(U, u_notu()); assert 225 < uzak(d, "ocak", "17-1") < 240 and next(k for k in d["kesimler"] if k["tur"] == "ocak")["on_kenar"] == "17-1"


@pytest.mark.parametrize("ad", ["27-28", "31-33"])
@pytest.mark.parametrize("onu,mm", [("", 82), (" önden 45", 45), (" önden 120", 120)])
def test_adada_on_adi_gecen_kenardir(ad, onu, mm):
    """İki uzun kenar da açık: ölçü, notta adı geçen kenardan alınır (eskiden motor karşı kenarı da seçebiliyordu)."""
    d = I.durum(INTEMA, ADA + f"ocak 500x400 r5 kenar {ad} soldan 700 ortası{onu}"); k, = d["kesimler"]
    assert k["on_kenar"] == ad and (abs(uzak(d, "ocak", ad) - mm) < 1 if onu else abs(uzak(d, "ocak", "27-28") - uzak(d, "ocak", "31-33")) < 6)
    t = I.durum(INTEMA, ADA.replace("eviye yok", "ocak yok") + f"eviye 500x300 r5 alttan kenar {ad} soldan 700 ortası"); assert t["kesimler"][0]["on_kenar"] == ad and abs(uzak(t, "eviye", ad) - 105) < 1


@pytest.mark.parametrize("mm,olur", [(40, True), (39, False), (5000, False), (0, False)])
def test_kenara_yakin_ya_da_sigmayan_hata_verir(mm, olur):
    m = oku(ZEYDEN.replace(".dxf", "_not.txt")); s = next(s for s in m.splitlines() if s.startswith("ocak")); d = I.durum(ZEYDEN, m.replace(s, f"{s} önden {mm}"))
    assert any(k["tur"] == "ocak" for k in d["kesimler"]) == olur and any("sığmıyor" in h and f"önden {mm} mm" in h for h in d["hatalar"]) != olur


@pytest.mark.parametrize("ek", [" abc xyz", " arkadan 50", "\nönden 50"])
def test_anlasilmayan_soz_onayla_da_gecmez(ek):
    m = oku(ZEYDEN.replace(".dxf", "_not.txt")); s = next(s for s in m.splitlines() if s.startswith("ocak")); assert calis(ZEYDEN, m)[0] == "hazir"
    for onayli in (False, True):
        durum, b = calis(ZEYDEN, m.replace(s, s + ek), onayli); assert durum == "onay_bekliyor" and not b.dosyalar and any(x.seviye == "kritik" and ek.strip() in x.mesaj for x in b.sorunlar)
    assert calis(ZEYDEN, m.replace(s, f"{s}   # abc xyz önden 50"))[0] == "hazir"


def test_yersiz_eviyede_isaretlerin_ortasinda_onden():
    """Yer yazılmamış eviye iki işaretin arasına konur; önden yazılırsa derinliği ondan alınır."""
    m = oku(INTEMA.replace(".dxf", "_not.txt")); a, b = I.durum(INTEMA, m), I.durum(INTEMA, m.replace("r10 alttan", "r10 alttan önden 60")); ad = b["kesimler"][0]["on_kenar"]
    assert abs(uzak(b, "eviye", ad) - 60) < 1 and not b["hatalar"]; e = next(e for e in b["kenarlar"] if e["ad"] == ad); L = math.dist(e["a"], e["b"])
    boyunca = lambda d: (lambda c: ((c.x - e["a"][0]) * (e["b"][0] - e["a"][0]) + (c.y - e["a"][1]) * (e["b"][1] - e["a"][1])) / L)(Polygon(d["kesimler"][0]["yol"]).centroid)
    assert abs(boyunca(a) - boyunca(b)) < 2


def test_duvar_kenarindan_yazilinca_on_karsi_kenardir():
    d = I.durum(INTEMA, "eviye yok\n" + oku(INTEMA.replace(".dxf", "_not.txt")).split("ocak yok")[1] + "ocak 560x400 r5 kenar 14-20 soldan 1500 ortası önden 60"); assert abs(uzak(d, "ocak", "23-26") - 60) < 1


def test_yarimadada_musluk_arkada():
    def musluk(ad):
        _, b = calis(INTEMA, ADA.replace("eviye yok", "ocak yok") + f"eviye 500x300 r5 alttan kenar {ad} soldan 700 ortası", True); d = I.durum(INTEMA, b.girdi_metin)
        plan = next(f for f in b.dosyalar_plan if f.endswith(".dxf")); c = [c.dxf.center for c in ezdxf.readfile(plan).modelspace().query("CIRCLE") if abs(c.dxf.radius - 17.5) < .1]
        e = next(e for e in d["kenarlar"] if e["ad"] == ad); assert len(c) == 1; return LineString([e["a"], e["b"]]).distance(Polygon([(c[0].x, c[0].y), (c[0].x + .1, c[0].y), (c[0].x, c[0].y + .1)]))
    assert all(abs(musluk(ad) - (105 + 300 + 54)) < 2 for ad in ("27-28", "31-33"))


# ── ekran ──
@node_gerek
@pytest.mark.parametrize("yol", DOSYALAR + ["ada"])
def test_onden_onizleme_motorla_ayni(yol):
    uc = UCLAR.get(os.path.basename(yol), "açık uç yok") if yol != "ada" else ADA
    if yol == U: uc = "açık uç: 13-16, 16-17"
    yol = INTEMA if yol == "ada" else yol; bos, l = I.durum(yol, uc), []
    for e in [e for e in bos["kenarlar"] if e["on"] and e["sec"] and not e["basamak"]]:
        for oran in (.25, .5, .75):
            for tur, h, montaj, onden in (("ocak", 300, None, 50), ("ocak", 300, None, None), ("eviye", 300, "alttan", 150), ("eviye", 300, "alttan", None)):
                x = round(math.dist(e["sol"], e["sag"]) * oran); oge = {"tur": tur, "kenar": e["ad"], "yan": "soldan", "bas": x, "w": 400, "h": h, "r": 0, "montaj": montaj, "onden": onden}
                d = I.durum(yol, I.uygula(yol, uc, {"is": "ekle", "oge": oge})); k = [k for k in d["kesimler"] if k["tur"] == tur]
                if k: l.append({"t": tur, "ad": e["ad"], "x": x, "v": {"w": 400, "h": h, "montaj": montaj, "onden": onden}, "motor": k[0]["yol"], "onden": k[0]["onden"]})
    assert any(i["v"]["onden"] for i in l)
    for i, k in zip(l, ekran('IS.d = g.d; return g.l.map(i => bsKutu(i.t, isKenar(i.ad), i.x, i.v))', d=bos, l=l)):
        assert k and max(min(math.dist(a, b) for b in i["motor"]) for a in k["yol"]) < 1.5 and abs(k["onden"] - i["onden"]) < 1.5, (i, k)


KART = """
  let not = g.metin; const istek = []; IS.d = g.d; IS.dxf = "x"; isCiz = isForm = isHayalet = isCizim = () => {};
  isIstek = async i => { istek.push(i); return true };
"""


@node_gerek
def test_kartta_onden_yazilir_silinir_tasinca_kalir():
    m = "açık uç yok\nön taşma 20\nocak 560x490 r5 kenar 1-4 soldan 900 ortası"; d = I.durum(ZEYDEN, m); ad = next(e["ad"] for e in d["kenarlar"] if e["on"] and e["sec"] and e["u"] > 1500); m = m.replace("1-4", ad); d = I.durum(ZEYDEN, m)
    s = ekran(KART + """
      const yazi = g.d.ogeler.find(o => o.tur === "ocak").yazi; IS.form = bsFormu(yazi); const kart = bsKart();
      await bsAlan("onden", 50); await bsAlan("onden", null); await bsAlan("onden", 50); await bsAlan("sol", 950); return {kart, istek}""", metin=m, d=d)
    assert 'data-f="b:onden"' in s["kart"] and f"taşın {ad} kenarından" in s["kart"]
    assert [i["oge"].get("onden") for i in s["istek"]] == [50, None, 50, 50] and [i["oge"]["bas"] for i in s["istek"]] == [900, 900, 900, 950]
    y = I.uygula(ZEYDEN, m, s["istek"][0]); assert y.splitlines()[-1] == f"ocak 560x490 r5 kenar {ad} soldan 900 ortası önden 50"
    assert I.uygula(ZEYDEN, y, {"is": "degistir", "yazi": y.splitlines()[-1], "oge": {**s["istek"][0]["oge"], "onden": None}}) == m


@node_gerek
@u_mutfak
def test_yarimadada_kart_motorun_on_kenarini_acar():
    """'yer 17+778' ocağı iki açık kenarın ortasında: kart hangi kenarın ön olduğunu motordan alır, nota yer yazısını bozmadan yazar."""
    d = I.durum(U, u_notu()); s = ekran(KART + """
      const f = bsFormu("ocak 751x491 yer 17+778"); IS.form = f; const kart = bsKart(), kenar = f.kenar; await bsAlan("onden", 50); return {kart, kenar, istek}""", metin="", d=d)
    assert s["kenar"] == "17-1" and "taşın 17-1 kenarından" in s["kart"]
    assert "ocak 751x491 yer 17+778 önden 50" in [re.sub(r" r10\b", "", x) for x in I.uygula(U, u_notu(), s["istek"][0]).splitlines()]


@node_gerek
def test_cok_yakin_yazilinca_kart_duzeltilebilir_kalir():
    """Kesim açılamayınca (kenara 3 cm) çizimde yeri kalmaz; kartta 'Önden' alanı ve nedeni yine durur, hem açık kartta hem yeniden açılınca."""
    m = oku(ZEYDEN.replace(".dxf", "_not.txt")); s = next(s for s in m.splitlines() if s.startswith("ocak")); d = I.durum(ZEYDEN, m); r = I.durum(ZEYDEN, m.replace(s, s + " önden 30"))
    assert not [k for k in r["kesimler"] if k["tur"] == "ocak"]
    k = ekran(KART + """
      isIstek = async i => { IS.d = g.r; return true }; IS.form = bsFormu(g.s); const once = IS.form.kenar; await bsAlan("onden", 30); const acik = bsKart(), kenar = IS.form.kenar;
      IS.form = bsFormu(g.s + " önden 30"); return {once, kenar, acik, yeniden: bsKart()}""", metin=m, d=d, r=r, s=s)
    assert k["once"] == k["kenar"] and all('data-f="b:onden"' in k[x] and "sorun kritik" in k[x] for x in ("acik", "yeniden"))


@node_gerek
def test_yazilmayan_onden_kontrolde_turuncu():
    m = oku(ZEYDEN.replace(".dxf", "_not.txt")); s = next(s for s in m.splitlines() if s.startswith("ocak")); f = 'IS.d = g.d; return adListe()[1][2]'
    bos, dolu = (ekran(f, d=I.durum(ZEYDEN, x)) for x in (m, m.replace(s, s + " önden 60")))
    ocak = lambda l: l[next(i for i, x in enumerate(l) if x[0] == "Ocak"):]
    assert ocak(bos)[1][0] == "– önden" and "(yazılmadı)" in ocak(bos)[1][1] and ocak(bos)[1][2] and "önden 6" in ocak(dolu)[0][1] and [x[0] for x in ocak(dolu)] == ["Ocak", "– taş kenarına"] and "ön 6," in ocak(dolu)[1][1]
