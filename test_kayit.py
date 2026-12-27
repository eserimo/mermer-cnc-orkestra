"""İş kaydetme (app/kayit.py), yeniden açma ve DWG yazma (mermer/dwg.py). ODA kurulu değilse yerine sahte dönüştürücü kullanılır."""
import base64, json, os, stat, sys, time
from collections import Counter
import ezdxf, pytest
from app import kayit
from mermer import dwg
from test_ag import iste, sunucu  # noqa: F401

DXF = "examples/gizea/gizea1_2d.dxf"
B64 = base64.b64encode(open(DXF, "rb").read()).decode()
YENI = {"dxf_b64": B64, "dxf_ad": "Ali Bey mutfak_2D.dxf", "metin": ""}


def test_is_kaydedilir_ve_aynen_acilir(tmp_path):
    v = str(tmp_path); r = kayit.yaz(v, YENI); assert r["ad"] == "Ali Bey mutfak" and r["surum"] == 1 and r["son"] is None
    not_ = "İş adı: Ayşe Hanım ğüşöçİ\r\nön taşma 20\n  boşluklu satır  \n"
    r = kayit.yaz(v, {"no": r["no"], "surum": 1, "metin": not_}); a = kayit.ac(v, r["no"])
    assert a["metin"] == not_ and a["dxf_b64"] == B64 and a["ad"] == "Ayşe Hanım ğüşöçİ" and a["surum"] == 2 and a["dxf_ad"] == YENI["dxf_ad"]
    assert kayit.yaz(v, {"no": r["no"], "surum": 2, "metin": not_})["surum"] == 2      # değişmeyen not yeni sürüm sayılmaz


@pytest.mark.parametrize("ad,beklenen", [("Zeyden_2D.dxf", "Zeyden"), ("a/b/x 2d.DXF", "x"), ("mutfak.dxf", "mutfak"), ("2D.dxf", "Adsız iş"), ("", "Adsız iş"), (None, "Adsız iş"), ("oda2d.dxf", "oda")])
def test_is_ismi(ad, beklenen):
    assert kayit.is_ismi("", ad) == beklenen and kayit.is_ismi("İş adı: \nön taşma 10", ad) == beklenen and kayit.is_ismi("İş adı: K", ad) == "K"


def test_iki_ekran_birbirinin_ustune_yazmaz(tmp_path):
    v = str(tmp_path); n = kayit.yaz(v, {**YENI, "ekran": "a", "sira": 1})["no"]
    y = lambda ekran, sira, surum, m: kayit.yaz(v, {"no": n, "ekran": ekran, "sira": sira, "surum": surum, "metin": m})
    assert y("b", 1, 1, "b1")["surum"] == 2
    with pytest.raises(kayit.Cakisma) as e: y("a", 2, 1, "a1")
    assert e.value.tur == "eskidi" and kayit.ac(v, n)["metin"] == "b1"
    assert y("b", 3, 2, "b3")["surum"] == 3
    y("b", 2, 2, "b2 geç geldi"); assert kayit.ac(v, n)["metin"] == "b3"                # sayfa kapanırken gönderilen son yazma korunur
    kayit.yaz(v, {"no": n, "ekran": "b", "sira": 4, "surum": 2, "metin": "b4"}); assert kayit.ac(v, n)["metin"] == "b4"      # aynı ekranın yanıtını beklemeden gönderdiği


def test_liste_silme_ve_bozuk_kayit(tmp_path):
    v = str(tmp_path); assert kayit.listele(v) == []
    a, b = kayit.yaz(v, YENI)["no"], kayit.yaz(v, {**YENI, "dxf_b64": base64.b64encode(b"baska").decode()})["no"]
    time.sleep(.01); kayit.yaz(v, {"no": a, "surum": 1, "metin": "x"}); assert [i["no"] for i in kayit.listele(v)] == [a, b]
    assert [i["no"] for i in kayit.listele(v, B64)] == [a]
    (tmp_path / "kayitlar" / b / "is.json").write_text("{yarım"); assert [i["no"] for i in kayit.listele(v)] == [a]      # bozuk kayıt listeyi kapatmaz
    kayit.sil(v, a); assert kayit.listele(v) == [] and len(list((tmp_path / "silinen").iterdir())) == 1 and next((tmp_path / "silinen").iterdir()).joinpath("olcu.dxf").read_bytes() == open(DXF, "rb").read()
    for f in (lambda: kayit.ac(v, a), lambda: kayit.yaz(v, {"no": a, "surum": 2, "metin": "y"}), lambda: kayit.sil(v, a)):
        with pytest.raises(kayit.Cakisma) as e: f()
        assert e.value.tur == "yok"


@pytest.mark.parametrize("no", ["../stok", "..", "", "K20260101-000000-abcd/../..", None, "/etc"])
def test_klasor_disina_cikilmaz(tmp_path, no):
    (tmp_path / "is.json").write_text("{}")
    for f in (lambda: kayit.ac(str(tmp_path), no), lambda: kayit.sil(str(tmp_path), no)):
        with pytest.raises(kayit.Cakisma): f()


def test_final_ise_baglanir(tmp_path):
    v = str(tmp_path); n = kayit.yaz(v, {**YENI, "metin": "ön taşma 20"})["no"]; d = tmp_path / "isler" / "IS-1"; d.mkdir(parents=True); (d / "final_cizim.dxf").write_text("x")
    kayit.bitti(v, n, "ön taşma 20", "IS-1", ["isler/IS-1/final_cizim.dxf", "isler/IS-1/yok.dxf"]); s = kayit.ac(v, n)
    assert s["son"]["dosyalar"] == ["isler/IS-1/final_cizim.dxf"] and not s["son"]["eski"] and s["son_metin"] == "ön taşma 20"
    assert kayit.yaz(v, {"no": n, "surum": 1, "metin": "ön taşma 30"})["son"]["eski"]
    (d / "final_cizim.dxf").unlink(); assert kayit.listele(v)[0]["son"] is None             # dosyası silinmiş final gösterilmez


# ── sunucu ──
def bekle(iste):
    for _ in range(600):
        o = json.loads(iste("GET", "/api/olaylar?n=0", adres="127.0.0.1")[1])
        if o["durum"] not in ("calisiyor", "bos"): return o["durum"]
        time.sleep(.05)
    raise AssertionError("iş bitmedi")


@pytest.fixture
def sahte_oda(tmp_path, monkeypatch):
    """Gerçek dönüştürücünün komut satırıyla çağrılır; DXF'i imzayla sarıp DWG adıyla yazar."""
    p = tmp_path / "oda.py"; p.write_text(f"""#!{sys.executable}
import sys, os
gir, cik, surum, tur, alt, denetle, ad = sys.argv[1:]
assert (surum, tur, alt, denetle) == ("ACAD2018", "DWG", "0", "1")
open(os.path.join(cik, ad[:-4] + ".dwg"), "wb").write(b"AC1032" + open(os.path.join(gir, ad), "rb").read())
"""); p.chmod(p.stat().st_mode | stat.S_IXUSR); monkeypatch.setenv("MERMER_ODA", str(p)); return p


def test_bastan_sona(iste, sahte_oda):  # noqa: F811
    p = lambda yol, v, **k: (lambda r: (r[0], json.loads(r[1])))(iste("POST", yol, v, adres="127.0.0.1", **k))
    metin = open("examples/gizea/gizea1_2d_not.txt", encoding="utf-8").read(); k = p("/api/kayit/yaz", {**YENI, "metin": metin})[1]
    assert p("/api/calistir", {"dxf_b64": B64, "dxf_ad": YENI["dxf_ad"], "metin": metin, "kayit": k["no"]})[0] == 200
    durum = bekle(iste); s = json.loads(iste("GET", "/api/sonuc", adres="127.0.0.1")[1]); assert s["kayit"] == k["no"] and s["metin"] == metin
    if durum == "onay_bekliyor":
        assert p("/api/onayla", {"is": "IS-20000101-000000"})[0] == 409                    # başka işin onayı bu işe uygulanmaz
        time.sleep(1.1); assert p("/api/onayla", {"is": s["is"]})[0] == 200; durum = bekle(iste)
    assert durum == "hazir"; l = p("/api/kayit/liste", {})[1]; i = l["isler"][0]
    assert l["dwg"] and i["no"] == k["no"] and i["son"] and not i["son"]["eski"] and {os.path.basename(f) for f in i["son"]["dosyalar"]} == {"final_cizim.dxf", "tezgah_plani.dxf"}
    kod, r = p("/api/dwg", {"is": i["son"]["is"]}); assert kod == 200; b = iste("GET", "/dosya/" + r["dosya"], adres="127.0.0.1"); assert b[0] == 200 and b[1][:6] == b"AC1032"
    yol = os.path.join(sunucu.VERI, r["dosya"]); os.utime(yol, (1, 1)); p("/api/dwg", {"is": i["son"]["is"]}); assert os.path.getmtime(yol) == 1      # ikinci istekte yeniden çevrilmez


def test_agdan_gelen_acar_kaydeder_ama_silemez(iste):  # noqa: F811
    c = f"mermer={iste.anahtar}"; r = iste("POST", "/api/kayit/yaz", YENI, cerez=c); assert r[0] == 200; no = json.loads(r[1])["no"]
    assert iste("GET", "/kayit.js", cerez=c)[0] == 200 and iste("POST", "/api/kayit/ac", {"no": no}, cerez=c)[0] == 200 and iste("POST", "/api/kayit/liste", {}, cerez=c)[0] == 200
    assert iste("POST", "/api/kayit/sil", {"no": no}, cerez=c)[0] == 403 and iste("GET", f"/dosya/kayitlar/{no}/is.json", cerez=c)[0] == 403
    for yol in ("yaz", "ac", "liste"): assert iste("POST", "/api/kayit/" + yol, {"no": no})[0] == 403      # anahtarsız
    r = iste("POST", "/api/kayit/yaz", {"no": no, "surum": 9, "metin": "x"}, cerez=c); assert r[0] == 409 and json.loads(r[1])["tur"] == "eskidi"
    assert iste("POST", "/api/kayit/sil", {"no": no}, adres="127.0.0.1")[0] == 200


# ── DWG ──
@pytest.fixture(scope="module")
def ciftler(tmp_path_factory):
    from mermer.ajanlar import Baglam; from mermer.orkestra import Orkestra
    out = []
    for i, (d, n) in enumerate((("examples/gizea/gizea1_2d.dxf", "examples/gizea/gizea1_2d_not.txt"), ("examples/marmaris/marmaris_2d.dxf", "examples/marmaris/marmaris_2d_not.txt"))):
        b = Baglam(girdi_metin=open(n, encoding="utf-8").read(), cikti_dizin=str(tmp_path_factory.mktemp(f"i{i}")), sade=True, onayli=True); b.girdi_dxf = d; Orkestra().calistir(b); out.append((b.cikti_dizin + "/final_cizim.dxf", b.cikti_dizin + "/tezgah_plani.dxf"))
    return out


def test_plan_ve_final_tek_cizimde_eksiksiz(ciftler):
    say = lambda d: Counter((e.dxftype(), e.dxf.layer) for e in d.modelspace())
    from ezdxf import bbox
    for f, p in ciftler:
        F, P, d = ezdxf.readfile(f), ezdxf.readfile(p), dwg.birlestir(f, p); assert say(F) + say(P) == say(d) and not d.audit().errors
        pl = lambda D, ic: sorted((round(max(x) - min(x), 3), round(max(y) - min(y), 3), e.dxf.layer) for e in D.modelspace().query("LWPOLYLINE") if ic(e) for x, y in [list(zip(*[(q[0], q[1]) for q in e.get_points()]))])
        x1 = bbox.extents(P.modelspace(), fast=True).extmax.x; sag = lambda e: min(q[0] for q in e.get_points()) > x1 + dwg.ARA - 1
        assert pl(F, lambda e: 1) == pl(d, sag) and pl(P, lambda e: 1) == pl(d, lambda e: not sag(e))      # hiçbir parça ölçü değiştirmez, plan ile plakalar üst üste binmez
        yazi = lambda D: sorted(e.dxf.text for e in D.modelspace().query("TEXT")); assert yazi(d) == sorted(yazi(F) + yazi(P))
        assert all(e.dxf.color == 1 for e in d.modelspace().query("ARC") if e.dxf.layer == "HIDDEN")      # alın işareti kırmızı kalır


def test_dwg_yoksa_ya_da_bozuksa_soylenir(ciftler, tmp_path, monkeypatch, sahte_oda):
    f, p = ciftler[0]; h = str(tmp_path / "a.dwg"); assert dwg.var() and open(dwg.yaz(f, p, h), "rb").read(6) == b"AC1032"; os.remove(h)
    sahte_oda.write_text(f"#!{sys.executable}\nprint('bozuk')\n")
    with pytest.raises(ValueError, match="DWG yazılamadı"): dwg.yaz(f, p, h)
    monkeypatch.setattr(dwg, "oda_yolu", lambda: None); assert not dwg.var()
    with pytest.raises(ValueError, match="ODA File Converter"): dwg.yaz(f, p, h)
    assert not os.path.exists(h) and not os.path.exists(h + ".yeni")


@pytest.mark.skipif(not dwg.var(), reason="ODA File Converter kurulu değil")
def test_gercek_dwg_dxf_ile_ayni(ciftler, tmp_path):
    from mermer.dwgoku import oku
    for i, (f, p) in enumerate(ciftler):
        h = dwg.yaz(f, p, str(tmp_path / f"{i}.dwg")); d = dwg.birlestir(f, p).modelspace(); E = [e for e in oku(h)[0] if e["mod"] == 2]
        for t, T in (("LINE", "LINE"), ("PL", "LWPOLYLINE"), ("TEXT", "TEXT"), ("ARC", "ARC"), ("DIM", "DIMENSION"), ("CIRCLE", "CIRCLE")): assert sum(e["t"] == t for e in E) == len(d.query(T)), T
        k = lambda P: sorted((round(x, 2), round(y, 2)) for x, y in P)
        assert k(q[:2] for e in E if e["t"] == "PL" for q in e["p"]) == k(q[:2] for e in d.query("LWPOLYLINE") for q in e.get_points())
