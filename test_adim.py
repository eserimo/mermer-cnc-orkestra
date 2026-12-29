"""Adım adım akış (app/adim.js): her soru bir adımda, her bilgi kontrol listesinde. node kurulu değilse atlanır."""
import glob, os, re
import pytest
from mermer import isaret as I
from test_bosluk import DOSYALAR, UCLAR, ekran, pytestmark  # noqa: F401  (node yoksa atla)
from test_isaret import parcalar

NOTLAR = [(f, n) for f in DOSYALAR for n in sorted(glob.glob(f.replace(".dxf", "*_not.txt")) + glob.glob(f.replace("_2d.dxf", "_2d_tam_not.txt")))]
NOTLAR = sorted(set(NOTLAR))
YURU = """
  IS.d = g.d; IS.adim = null; const say = [], html = []; adBasla(); const ilk = IS.adim, gorulen = [...IS.goruldu]; let i = ilk;
  for (; say.length < 9; i = adSonraki(i)) { IS.adim = i; say.push(i); html.push(adForm()); if (i === KONTROL) break; IS.goruldu.add(i) }
  const hepsi = ADIM.map((_, k) => { IS.adim = k; return adForm() });
  return {ilk, gorulen, say, hepsi, ogeler: g.d.ogeler.map(isOgeYazi), farklar: g.d.kenarlar.filter(e => e.sec && Object.keys(e.satir).length).map(e => e.ad)}"""


def oku(n): return open(n, encoding="utf-8").read()


@pytest.mark.parametrize("yol", DOSYALAR)
def test_bos_iste_sorular_adim_adim(yol):
    d = I.durum(yol, ""); s = ekran(YURU, d=d)
    assert s["say"] == [0, 1, 2, 3, 4], "yeni işte bütün adımlar sırayla gelir"
    konular = {x["konu"] for x in d["eksik"]}
    isaretler = {"isaret": "ustanın koyduğu işaret", "uclar": "Odaya bakan kenarlar bulunamadı" if any(x.get("on_yok") for x in d["eksik"]) else "nereye dayanıyor", "on_tasma": "ne kadar taşacak", "eviye": "Eviye nerede?", "ocak": "Ocak nerede?", "arka": "Duvara ne gelecek?"}
    yer = {"isaret": 0, "uclar": 0, "on_tasma": 0, "eviye": 1, "ocak": 1, "arka": 2}
    for k in konular: assert isaretler[k] in s["hepsi"][yer[k]], k
    assert f"{len(d['eksik'])} eksik bilgi var" in s["hepsi"][4] and "final çizimi hazırla" not in s["hepsi"][4], "eksikle kontrol bitmez"


@pytest.mark.parametrize("yol,n", NOTLAR, ids=lambda x: os.path.basename(x))
def test_dolu_notta_eksik_adimdan_baslar_ve_hicbir_bilgi_gizli_kalmaz(yol, n):
    d = I.durum(yol, oku(n)); s = ekran(YURU, d=d); son = s["hepsi"][4]
    konu = {"isaret": 0, "uclar": 0, "on_tasma": 0, "eviye": 1, "ocak": 1, "kesim": 1, "arka": 2}
    if d["eksik"]: assert s["ilk"] <= min(konu[x["konu"]] for x in d["eksik"])
    assert all(konu[x["konu"]] not in s["gorulen"] for x in d["eksik"]) and s["say"][-1] == 4
    for o, yazi in zip(d["ogeler"], s["ogeler"]):
        kisa = re.sub(r"^(Ek parça|Ek tezgah|Eviye|Ocak|Priz|Pencere|Kertik|Davlumbaz)[ ·]*", "", yazi)
        assert kisa in son or o["yazi"] in son, (o["yazi"], "kontrol listesinde yok")
    for e in s["farklar"]: assert f">Kenar {e}<" in son or f">Duvar {e}<" in son, e
    for x in d["elle"]: assert x["yazi"].replace("'", "") in son.replace("'", ""), x
    assert ("final çizimi hazırla" in son) == (not d["eksik"] and not d["hatalar"])


def test_yazilmayan_deger_kontrolde_gorunur():
    d = I.durum("examples/gizea/gizea1_2d.dxf", "açık uç yok\nön taşma 10\neviye yok\nocak yok\ntezgah arası 60 cm"); son = ekran(YURU, d=d)["hepsi"][4]
    for x in ("0,5 cm, uçlarda 0,2 cm (yazılmadı)", "4 cm (yazılmadı)", "320 × 160 cm (yazılmadı)"): assert x in son, x
    assert "Turuncu" in son
    d = I.durum("examples/gizea/gizea1_2d.dxf", "açık uç yok\nön taşma 10\nduvar payı 5 mm\nalın şeridi 38 mm\nplaka 3200x1600\ntaş: X 4 cm\neviye yok\nocak yok\narka yok"); assert "Turuncu" not in ekran(YURU, d=d)["hepsi"][4]


def test_uc_cevabi_sonra_da_degisir():
    """Açıkta seçilen uç listeden kaybolmaz, yanındaki duvar uç sanılmaz."""
    yol = "examples/gizea/gizea1_2d.dxf"; ad = lambda m: [(e["ad"], e["on"]) for e in I.durum(yol, m)["kenarlar"] if e["uc0"] and e["sec"]]
    assert ad("") == ad("açık uç yok") == [(a, False) for a, _ in ad("")] and len(ad("")) == 2
    m = I.uygula(yol, "açık uç yok", {"is": "uclar", "secim": {"16-17": True}})
    assert dict(ad(m)) == {"16-17": True, "6-7": False}
    assert dict(ad(I.uygula(yol, m, {"is": "uclar", "secim": {"16-17": False}}))) == {"16-17": False, "6-7": False}


def test_on_kenari_bulunamayan_parca_sessizce_duvar_sayilmaz():
    """İki parçalı işte adanın ön kenarı bulunamıyor: yalnız uçlar sorulup geçilmez, seçilmezse kontrolde görünür."""
    yol = "examples/intema_guzelbahce_2d.dxf"; s = ekran(YURU, d=I.durum(yol, ""))["hepsi"][0]
    assert "Kenarları çizimde seç" in s and "nereye dayanıyor" not in s
    m = I.uygula(yol, "", {"is": "uclar", "secim": {"21-22": True, "3-5": False}}); h = ekran(YURU, d=I.durum(yol, m))["hepsi"]
    assert "2. parça (" in h[0] and "her yanı duvar sayılıyor" in h[4]
    m = I.uygula(yol, m, {"is": "uclar", "secim": {"27-28": True}}); h = ekran(YURU, d=I.durum(yol, m))["hepsi"]
    assert "2. parça (" not in h[0] and "her yanı duvar" not in h[4]


def test_dolap_basi_ile_ortasi_karismaz():
    """Ortası yazılmış eviye dolaba göre açılınca eski ölçü dolabın başı sayılmaz."""
    d = I.durum("examples/gizea/gizea1_2d.dxf", "açık uç yok\neviye 510x300 r10 alttan kenar 2-5 soldan 1300 ortası")
    s = ekran("""IS.d = g.d; isCiz = isForm = isHayalet = () => {}; isDuzelt(g.d.ogeler[0].yazi, true); const a = {...IS.form.v}; await isYap({y: "o", k: "bas", d: 600}); await isYap({y: "o", k: "mod", d: "orta"}); return {a, b: IS.form.v}""", d=d)
    assert s["a"]["mod"] == "dolap" and s["a"]["bas"] is None and s["b"]["bas"] is None


# ── uzun kolun eki ve kısa kenarlar ──
MARMARIS = "examples/marmaris/marmaris_2d.dxf"


@pytest.mark.parametrize("yol,n", NOTLAR, ids=lambda x: os.path.basename(x))
def test_gosterilen_bolunus_motorun_kestigiyle_ayni(yol, n):
    d = I.durum(yol, oku(n)); _, p = parcalar(yol, oku(n)); boy = [(q[2], q[3]) for q in p if q[1] == "tezgah"]      # kısa ekin derinliği boyundan büyük olabilir
    for k in d["uzun_kollar"]:
        for v in k["parcalar"]:
            i = min(range(len(boy)), key=lambda i: min(abs(x - v) for x in boy[i])); assert min(abs(x - v) for x in boy.pop(i)) < 0.2, (v, boy)
    s = ekran(YURU, d=d)["hepsi"]; var = bool(d["uzun_kollar"]) or d["genel"]["uzun_parca"] is not None
    assert ('data-f="g:uzun_parca"' in s[3]) == var and ("Uzun kolun eki" in s[4]) == bool(d["uzun_kollar"])


def test_uzun_parca_ekrandan_yazilir_ve_silinir():
    m = oku(MARMARIS.replace(".dxf", "_not.txt")); bos = I.uygula(MARMARIS, m, {"is": "genel", "alan": "uzun_parca", "deger": None})
    assert "uzun" not in bos and I.durum(MARMARIS, bos)["uzun_kollar"][0]["parcalar"] == [2940.0, 2000.2]
    y = I.uygula(MARMARIS, bos, {"is": "genel", "alan": "uzun_parca", "deger": 3081}); s = y.splitlines()
    assert s[s.index("uzun parça 3081") - 1].startswith("plaka") and sorted(s) == sorted(m.strip().splitlines())
    d = I.durum(MARMARIS, y); assert d["genel"]["uzun_parca"] == 3081 and d["uzun_kollar"][0]["parcalar"] == [3081.0, 1859.2] and not any("uzun" in x["yazi"] for x in d["elle"])
    h = ekran(YURU, d=d)["hepsi"]; assert "308,1 + 185,9" in h[3] and "308,1 + 185,9" in h[4] and "tutmadı" not in h[3] + h[4]
    h = ekran(YURU, d=I.durum(MARMARIS, bos))["hepsi"]; assert "294 + 200" in h[3] and "294 + 200 cm (yazılmadı)" in h[4]
    assert "uzun parça 3000" in I.uygula(MARMARIS, "plaka 3100x1520\nuzun parça ___   # en uzun kenar", {"is": "genel", "alan": "uzun_parca", "deger": 3000}).splitlines()
    for v in (30, 9000):
        with pytest.raises(ValueError, match="Uzun parça boyu"): I.uygula(MARMARIS, bos, {"is": "genel", "alan": "uzun_parca", "deger": v})


def test_uzun_parca_tutmazsa_soylenir_plaka_boyu_uce_bolmez():
    m = oku(MARMARIS.replace(".dxf", "_not.txt")); yaz = lambda x: m.replace("uzun parça 3081", x)
    for v in (3090, 3095, 3500):                                 # 3100'lük plakadan net 3090 çıkar
        d = I.durum(MARMARIS, yaz(f"uzun parça {v}")); h = ekran(YURU, d=d)["hepsi"]; assert d["uzun_kollar"][0]["parcalar"] == [3090.0, 1850.2], v
        assert ("tutmadı" in h[3]) == ("tutmadı" in h[4]) == (v > 3090), v
    s, p = parcalar(MARMARIS, yaz("uzun parça 3090")); assert s == "hazir" and sum(q[1] == "tezgah" for q in p) == 3
    for x, v in (("uzun parça 308,1 cm", 3081), ("uzun parça: 3081 mm", 3081), ("uzun parça 308,1", None), ("uzun parça ___", None)):
        assert I.durum(MARMARIS, yaz(x))["genel"]["uzun_parca"] == v, x
    d = I.durum("examples/gizea/gizea1_2d.dxf", "açık uç yok\nuzun parça 2000"); assert "bu ölçü kullanılmaz" in ekran(YURU, d=d)["hepsi"][3]


def test_kisa_kenar_listeden_acilir():
    m = oku(MARMARIS.replace(".dxf", "_not.txt")); bos = m.replace("taşma 24-25: 15\n", ""); bolum = lambda s: s.split("Kısa kenarlar")[1] if "Kısa kenarlar" in s else ""
    k = bolum(ekran(YURU, d=I.durum(MARMARIS, bos))["hepsi"][0]); assert "Kenar 24-25, " in k and "3 cm dışarı (genel)" in k and "Payını yaz" in k and '"ad":"24-25"' in k.replace("&quot;", '"')
    y = I.uygula(MARMARIS, bos, {"is": "kenar", "kenar": "24-25", "alan": "tasma", "deger": 15}); assert "taşma 24-25: 15" in y
    s = ekran(YURU, d=I.durum(MARMARIS, y))["hepsi"][0]; assert "1,5 cm dışarı<" in bolum(s) and "Düzelt" in bolum(s) and s.count("Kenar 24-25") == 2, "aynı kenar iki yerde yazmaz (satır ve düğmenin adı)"
    k = bolum(ekran(YURU, d=I.durum("examples/gizea/gizea3_2d.dxf", "açık uç yok"))["hepsi"][0]); assert "Kenar 13-14" in k and "0,5 cm içeri (genel)" in k
    assert not bolum(ekran(YURU, d=I.durum("examples/gizea/gizea1_2d.dxf", ""))["hepsi"][0])
