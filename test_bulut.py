"""Bulut sunucusu: giriş/kayıt, roller, iş kuyruğu, atölye ajanı (uçtan uca)."""
import base64, json, os, time
import pytest
from fastapi.testclient import TestClient
from bulut.ayar import Ayar
from bulut.sunucu import uygulama
from atolye_ajani import AtolyeAjani, SunucuHatasi

H = {"X-Mermer": "1"}
NOT = """Esma Hanım - Ayrancılar mutfak
Ana duvar 317.4 x 61.6 cm, sağ açı 88.5, eviye 139, ocak 267
Karşı duvar 360 x 60 cm, eviye 180
Ada 153 x 74 cm alınsız"""


@pytest.fixture()
def ortam(tmp_path):
    app = uygulama(Ayar(veri=str(tmp_path / "veri"), guvenli_cerez=False))
    with TestClient(app) as c:
        yield c, app, tmp_path


def kaydol(c, eposta, sifre="cokgizli123", ad="Ad"):
    return c.post("/api/kayit", json={"eposta": eposta, "ad": ad, "sifre": sifre}, headers=H)


def giris(c, eposta, sifre="cokgizli123"):
    return c.post("/api/giris", json={"eposta": eposta, "sifre": sifre}, headers=H)


def bekle(c, is_id, sure=120):
    t0 = time.time()
    while time.time() - t0 < sure:
        r = c.get(f"/api/isler/{is_id}").json()
        if r["durum"] not in ("sirada", "calisiyor"):
            return r
        time.sleep(0.2)
    raise AssertionError("iş bitmedi")


def test_kayit_giris_ve_onay(ortam):
    c, app, _ = ortam
    assert c.get("/api/ben").status_code == 401
    r = kaydol(c, "Yonetici@Atolye.com")
    assert r.json()["onayli"] is True                         # ilk kullanıcı yönetici
    assert c.get("/api/ben").json()["rol"] == "yonetici"
    # ikinci kullanıcı onay bekler
    u = TestClient(app)
    assert kaydol(u, "usta@atolye.com").json()["onayli"] is False
    assert kaydol(u, "usta@atolye.com").status_code == 409
    assert giris(u, "usta@atolye.com").status_code == 403
    assert giris(u, "usta@atolye.com", "yanlis-sifre").status_code == 401
    kid = next(k["id"] for k in c.get("/api/kullanicilar").json() if k["eposta"] == "usta@atolye.com")
    assert c.post(f"/api/kullanicilar/{kid}", json={"onayli": True}, headers=H).status_code == 200
    assert giris(u, "usta@atolye.com").status_code == 200
    assert u.get("/api/ben").json()["rol"] == "usta"
    assert u.get("/api/kullanicilar").status_code == 403      # usta yönetici sayfasını göremez
    # onay geri alınınca oturum düşer
    c.post(f"/api/kullanicilar/{kid}", json={"onayli": False}, headers=H)
    assert u.get("/api/ben").status_code == 401
    # çıkış
    assert c.post("/api/cikis", headers=H).status_code == 200
    assert c.get("/api/ben").status_code == 401


def test_sifre_veritabaninda_acik_degil(ortam):
    c, app, _ = ortam
    kaydol(c, "a@b.co", "benim-sifrem-1")
    r = app.state.db.bir("SELECT sifre FROM kullanicilar")
    assert "benim-sifrem-1" not in r["sifre"] and r["sifre"].startswith("scrypt$")
    t = app.state.db.bir("SELECT token FROM oturumlar")["token"]
    assert t != c.cookies.get("mermer_oturum")                # oturum anahtarı da özet olarak saklanır


def test_csrf_ve_kaba_kuvvet(ortam):
    c, _, _ = ortam
    assert c.post("/api/kayit", json={"eposta": "a@b.co", "ad": "A", "sifre": "cokgizli123"}).status_code == 403
    kaydol(c, "a@b.co")
    u = TestClient(c.app)
    for _ in range(8):
        assert giris(u, "a@b.co", "yanlis-sifre").status_code == 401
    assert giris(u, "a@b.co").status_code == 429              # doğru şifre bile geçici olarak engelli


def test_izleyici_is_yukleyemez(ortam):
    c, app, _ = ortam
    kaydol(c, "y@a.co")
    u = TestClient(app); kaydol(u, "i@a.co")
    kid = next(k["id"] for k in c.get("/api/kullanicilar").json() if k["eposta"] == "i@a.co")
    c.post(f"/api/kullanicilar/{kid}", json={"onayli": True, "rol": "izleyici"}, headers=H)
    giris(u, "i@a.co")
    assert u.get("/api/isler").status_code == 200
    assert u.post("/api/isler", json={"metin": NOT}, headers=H).status_code == 403
    assert u.post("/api/stok", json={"w": 3400, "h": 2000}, headers=H).status_code == 403


def test_uctan_uca_telefondan_atolyeye(ortam):
    c, app, tmp = ortam
    kaydol(c, "y@a.co", ad="Yönetici")
    for _ in range(3):
        assert c.post("/api/stok", json={"w": 3400, "h": 2000}, headers=H).status_code == 200
    assert c.post("/api/stok", json={"id": "ARTIK-17", "w": 1600, "h": 800, "artik": True}, headers=H).status_code == 200
    # telefondan ölçü yüklendi → iş kendiliğinden başlar
    is_id = c.post("/api/isler", json={"metin": NOT}, headers=H).json()["is"]
    r = bekle(c, is_id)
    assert r["durum"] == "hazir", [s["mesaj"] for s in r["sonuc"]["sorunlar"]]
    assert r["olaylar"] and any(o["ajan"] == "CNC" for o in r["olaylar"])
    s = r["sonuc"]
    assert s["ozet"]["plaka"] >= 1 and any(f.endswith(".nc") for f in s["dosyalar"]) and "rapor.html" in s["dosyalar"]
    assert c.get(f"/api/isler/{is_id}/dosya/rapor.html").status_code == 200
    assert c.get(f"/api/isler/{is_id}/dosya/..%2Fmermer.db").status_code == 404
    assert c.get("/api/isler/../../mermer.db").status_code == 404
    # atölye cihazı
    anahtar = c.post("/api/cihazlar", json={"ad": "Köprü testere PC"}, headers=H).json()["anahtar"]
    assert c.get("/api/ajan/isler", headers={"Authorization": "Bearer yanlis"}).status_code == 401

    def istek(yontem, yol, govde=None):
        y = c.request(yontem, yol, json=govde, headers={"Authorization": f"Bearer {anahtar}"})
        return y.status_code, y.content

    sicak = tmp / "cnc_kuyruk"
    ajan = AtolyeAjani(istek, str(sicak), yazdir=lambda *_: None)
    assert ajan.bir_tur() == 0                                 # gönderilmemiş iş atölyeye gitmez
    # usta gönderir → stok güncellenir
    kullanilan = s["kullanilan_plakalar"]
    assert c.post(f"/api/isler/{is_id}/gonder", headers=H).status_code == 200
    assert c.post(f"/api/isler/{is_id}/gonder", headers=H).status_code == 400   # iki kez gönderilmez
    stok = {p["id"] for p in c.get("/api/stok").json()}
    assert not set(kullanilan) & stok
    assert ajan.bir_tur() == 1
    klasor = sicak / is_id
    manifest = json.loads((klasor / "is.json").read_text())
    assert manifest["is"] == is_id and len(manifest["plakalar"]) == len(kullanilan)
    assert sorted(p.name for p in klasor.iterdir() if p.suffix == ".nc") == sorted(f"plaka_{k}.nc" for k in kullanilan)
    assert not any(p.name.startswith(".") for p in sicak.iterdir())       # yarım klasör kalmadı
    a = c.get("/api/atolye").json()
    assert a["cihazlar"][0]["son_gorulme"] and a["kuyruk"][0]["gonderim"] == "alindi"
    assert c.get(f"/api/isler/{is_id}").json()["gonderim"] == "alindi"
    assert ajan.bir_tur() == 0
    # silinen cihazın anahtarı artık çalışmaz
    c.delete(f"/api/cihazlar/{a['cihazlar'][0]['id']}", headers=H)
    with pytest.raises(SunucuHatasi):
        ajan.bir_tur()


def test_onay_bekleyen_is_duzeltilip_tekrar_calisir(ortam):
    c, _, _ = ortam
    kaydol(c, "y@a.co")
    for _ in range(2):
        c.post("/api/stok", json={"w": 3400, "h": 2000}, headers=H)
    kotu = NOT.replace("317.4 x 61.6 cm", "317.4 x 616 cm")
    is_id = c.post("/api/isler", json={"metin": kotu}, headers=H).json()["is"]
    r = bekle(c, is_id)
    assert r["durum"] == "onay_bekliyor"
    assert c.post(f"/api/isler/{is_id}/gonder", headers=H).status_code == 400
    spec = r["sonuc"]["spec"]
    spec["tezgahlar"][0]["derinlik"] = 616
    yeni = c.post(f"/api/isler/{is_id}/onayla", json={"spec": spec}, headers=H).json()["is"]
    r2 = bekle(c, yeni)
    assert r2["onceki"] == is_id and r2["durum"] == "hazir"


def test_dxf_yukleme_ve_otomatik_gonderim(ortam):
    c, _, _ = ortam
    kaydol(c, "y@a.co")
    for _ in range(2):
        c.post("/api/stok", json={"w": 3400, "h": 2000}, headers=H)
    dxf = base64.b64encode(open("examples/intema_guzelbahce_2d.dxf", "rb").read()).decode()
    is_id = c.post("/api/isler", json={"metin": open("examples/intema_guzelbahce_2d_not.txt").read(), "dxf_b64": dxf,
                                       "dxf_ad": "../../kotu ad.dxf", "otomatik_gonder": True}, headers=H).json()["is"]
    r = bekle(c, is_id)
    assert r["durum"] == "hazir", [s["mesaj"] for s in r["sonuc"]["sorunlar"]]
    assert r["girdi"]["dxf"] == "kotu ad.dxf"
    assert r["sonuc"]["plan"] and "tezgah_plani.dxf" in r["sonuc"]["dosyalar"]
    assert r["gonderim"] == "bekliyor"


def test_bos_stok_hata_verir(ortam):
    c, _, _ = ortam
    kaydol(c, "y@a.co")
    r = bekle(c, c.post("/api/isler", json={"metin": NOT}, headers=H).json()["is"])
    assert r["durum"] == "hata" and any("stoğu boş" in s["mesaj"] for s in r["sonuc"]["sorunlar"])
