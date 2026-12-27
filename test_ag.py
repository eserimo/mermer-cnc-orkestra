"""Wi-Fi erişimi: telefon yalnız anahtarlı adresle girer ve yalnız çizim hazırlar. Gerçek ağ açılmaz, istemci adresi taklit edilir."""
import http.client, json, os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
import sunucu


@pytest.fixture
def iste(tmp_path, monkeypatch):
    (tmp_path / "isler" / "IS-1").mkdir(parents=True); (tmp_path / "isler" / "IS-1" / "a.dxf").write_text("cizim"); (tmp_path / "stok.json").write_text("[]"); (tmp_path / "isler2").mkdir(); (tmp_path / "isler2" / "b.txt").write_text("gizli")
    monkeypatch.setattr(sunucu, "VERI", str(tmp_path)); ip = {"v": "192.168.1.50"}
    kur = sunucu.H.setup
    def setup(self): kur(self); self.client_address = (ip["v"], self.client_address[1])
    monkeypatch.setattr(sunucu.H, "setup", setup)
    srv, _ = sunucu.baslat(0); srv.anahtar = sunucu.ag_anahtari()
    def f(m, yol, veri=None, cerez=None, adres="192.168.1.50"):
        ip["v"] = adres; c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        c.request(m, yol, None if veri is None else json.dumps(veri), {"Cookie": cerez} if cerez else {}); r = c.getresponse(); b = r.read(); c.close(); return r.status, b, r.headers
    f.anahtar = srv.anahtar
    yield f
    srv.shutdown(); srv.server_close()


def test_anahtarsiz_girilmez(iste):
    for yol in ("/", "/api/sonuc", "/dosya/isler/IS-1/a.dxf", "/api/ayar", "/yanlisss"):
        assert iste("GET", yol)[0] == 403 and iste("GET", yol, cerez="mermer=yanlis12")[0] == 403
    s, b, _ = iste("GET", "/"); assert "anahtarla" in b.decode()
    assert iste("POST", "/api/isaret", {})[0] == 403


def test_anahtarla_yalniz_cizim(iste):
    s, _, h = iste("GET", "/" + iste.anahtar.upper()); assert s == 302 and "HttpOnly" in h["Set-Cookie"]; c = h["Set-Cookie"].split(";")[0]
    for yol in ("/", "/isaret.js", "/bosluk.js", "/adim.js", "/api/olaylar?n=0", "/api/sonuc", "/dosya/isler/IS-1/a.dxf"): assert iste("GET", yol, cerez=c)[0] == 200, yol
    for yol in ("/api/stok", "/api/ayar", "/api/kuyruk", "/dosya/stok.json", "/dosya/ag_anahtari.txt", "/dosya/isler/../stok.json", "/dosya/isler2/b.txt", "/dosya/..%2f..%2fetc/hosts"): assert iste("GET", yol, cerez=c)[0] == 403, yol
    for yol in ("/api/gonder", "/api/ayar", "/api/stok/ekle", "/api/stok/sil"): assert iste("POST", yol, {}, cerez=c)[0] == 403, yol
    assert iste("POST", "/api/isaret", {"metin": ""}, cerez=c)[0] == 400          # girdi, yalnız DXF eksik


def test_bu_bilgisayar_anahtarsiz(iste):
    for yol in ("/", "/api/stok", "/api/ayar", "/dosya/stok.json"): assert iste("GET", yol, adres="127.0.0.1")[0] == 200


def test_anahtar_kalici_ve_varsayilan_kapali(iste, tmp_path):
    assert sunucu.ag_anahtari() == iste.anahtar and len(iste.anahtar) == 8 and (os.stat(tmp_path / "ag_anahtari.txt").st_mode & 0o77) == 0
    srv, url = sunucu.baslat(0); assert srv.server_address[0] == "127.0.0.1" and srv.anahtar is None and url.startswith("http://127.0.0.1:"); srv.shutdown(); srv.server_close()
