"""Bulut web sunucusu (FastAPI).

Kullanıcı tarafı (çerezle oturum):  /api/kayit, /api/giris, /api/isler, /api/stok, /api/kullanicilar, /api/cihazlar
Atölye ajanı (Bearer cihaz anahtarı): /api/ajan/...

Roller:  yonetici  her şey + kullanıcı onayı + atölye cihazları
         usta      iş yükler, onaylar, atölyeye gönderir, plaka stoğunu yönetir
         izleyici  yalnız görür
İlk kaydolan kullanıcı otomatik yönetici olur; sonrakiler yönetici onaylayana kadar giriş yapamaz.
"""
from __future__ import annotations
import base64, binascii, json, os, re, shutil, time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from .ayar import Ayar
from .db import DB
from . import guvenlik as G
from .isler import (BITMIS, CNC_UZANTI, DOSYA_ADI, IS_ID, GonderimHatasi, Isci, gonderime_al, guvenli_dosya_adi,
                    yeni_is_id, zaman)

CEREZ = "mermer_oturum"
ROL_SIRA = {"izleyici": 0, "usta": 1, "yonetici": 2}
EPOSTA = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
PLAKA_ID = re.compile(r"^[\w\-]{1,40}$")
STATIK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


# ── istek gövdeleri ──
class KayitG(BaseModel):
    eposta: str = Field(max_length=254)
    ad: str = Field(min_length=1, max_length=80)
    sifre: str = Field(min_length=8, max_length=200)


class GirisG(BaseModel):
    eposta: str = Field(max_length=254)
    sifre: str = Field(max_length=200)


class KullaniciG(BaseModel):
    onayli: bool | None = None
    rol: str | None = None


class IsG(BaseModel):
    metin: str = Field("", max_length=20000)
    dxf_b64: str | None = None
    dxf_ad: str | None = Field(None, max_length=200)
    otomatik_gonder: bool = False


class OnayG(BaseModel):
    spec: dict | None = None


class PlakaG(BaseModel):
    id: str = Field("", max_length=40)
    w: float = Field(gt=100, lt=10000)
    h: float = Field(gt=100, lt=10000)
    artik: bool = False
    foto_b64: str | None = None
    demo_foto: bool = False
    kusur: int = Field(1, ge=0, le=5)


class CihazG(BaseModel):
    ad: str = Field(min_length=1, max_length=80)


class AjanDurumG(BaseModel):
    durum: str
    mesaj: str = Field("", max_length=500)


def _b64(veri: str) -> bytes:
    try:
        return base64.b64decode(veri.split(",")[-1], validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "Dosya okunamadı (base64)")


def uygulama(ayar: Ayar | None = None, isci_baslat: bool = True) -> FastAPI:
    ayar = ayar or Ayar.ortamdan()
    for d in (ayar.veri, ayar.isler_dizini, ayar.plakalar_dizini):
        os.makedirs(d, exist_ok=True)
    db = DB(ayar.db_yolu)
    isci = Isci(db, ayar.isler_dizini, ayar.plakalar_dizini)
    sinir = G.Sinirlayici()

    @asynccontextmanager
    async def omur(_app):
        if isci_baslat:
            isci.baslat()
        yield
        isci.durdur()

    app = FastAPI(title="Mermer AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=omur)
    app.state.db, app.state.isci, app.state.ayar = db, isci, ayar

    @app.exception_handler(HTTPException)
    async def _hata(_, e: HTTPException):
        return JSONResponse({"hata": e.detail}, status_code=e.status_code)

    @app.middleware("http")
    async def koruma(request: Request, call_next):
        # Büyük yükleme sınırı
        if int(request.headers.get("content-length") or 0) > ayar.max_yukleme:
            return JSONResponse({"hata": "Dosya çok büyük"}, status_code=413)
        # CSRF: tarayıcıdan gelen yazma isteklerinde özel başlık zorunlu (başka siteden form ile gönderilemez)
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/") \
                and not request.url.path.startswith("/api/ajan/") and request.headers.get("x-mermer") != "1":
            return JSONResponse({"hata": "Geçersiz istek"}, status_code=403)
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "same-origin"
        if ayar.guvenli_cerez:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        return r

    # ── oturum ──
    def oturum_ac(resp: Response, kid: int):
        t = G.yeni_anahtar()
        db.yaz("INSERT INTO oturumlar(token,kullanici_id,bitis) VALUES(?,?,?)",
               G.anahtar_ozeti(t), kid, time.time() + ayar.oturum_gun * 86400)
        resp.set_cookie(CEREZ, t, max_age=ayar.oturum_gun * 86400, httponly=True, secure=ayar.guvenli_cerez,
                        samesite="strict", path="/")

    def kullanici(request: Request) -> dict:
        t = request.cookies.get(CEREZ)
        if not t:
            raise HTTPException(401, "Giriş yapın")
        k = db.bir("SELECT k.id, k.eposta, k.ad, k.rol, k.onayli FROM oturumlar o JOIN kullanicilar k ON k.id=o.kullanici_id "
                   "WHERE o.token=? AND o.bitis>?", G.anahtar_ozeti(t), time.time())
        if not k or not k["onayli"]:
            raise HTTPException(401, "Oturum geçersiz, tekrar giriş yapın")
        return k

    def rol(gerekli: str):
        def kontrol(k: dict = Depends(kullanici)) -> dict:
            if ROL_SIRA[k["rol"]] < ROL_SIRA[gerekli]:
                raise HTTPException(403, "Bu işlem için yetkiniz yok")
            return k
        return kontrol

    def cihaz(request: Request) -> dict:
        h = request.headers.get("authorization", "")
        if not h.lower().startswith("bearer "):
            raise HTTPException(401, "Cihaz anahtarı gerekli")
        c = db.bir("SELECT id, ad FROM cihazlar WHERE token=?", G.anahtar_ozeti(h[7:].strip()))
        if not c:
            raise HTTPException(401, "Geçersiz cihaz anahtarı")
        db.yaz("UPDATE cihazlar SET son_gorulme=? WHERE id=?", zaman(), c["id"])
        return c

    def is_kaydi(is_id: str) -> dict:
        if not IS_ID.match(is_id):
            raise HTTPException(404, "İş bulunamadı")
        r = db.bir("SELECT * FROM isler WHERE id=?", is_id)
        if not r:
            raise HTTPException(404, "İş bulunamadı")
        return r

    # ── kayıt / giriş ──
    @app.post("/api/kayit")
    def kayit(v: KayitG, response: Response):
        e = v.eposta.strip().lower()
        if not EPOSTA.match(e):
            raise HTTPException(400, "Geçerli bir e-posta girin")
        with db.baglan() as c:
            c.execute("BEGIN IMMEDIATE")
            ilk = c.execute("SELECT COUNT(*) FROM kullanicilar").fetchone()[0] == 0
            if c.execute("SELECT 1 FROM kullanicilar WHERE eposta=?", (e,)).fetchone():
                raise HTTPException(409, "Bu e-posta ile kayıt var")
            kid = c.execute("INSERT INTO kullanicilar(eposta,ad,sifre,rol,onayli,olusturma) VALUES(?,?,?,?,?,?)",
                            (e, v.ad.strip(), G.sifre_ozeti(v.sifre), "yonetici" if ilk else "usta", int(ilk), zaman())).lastrowid
        if ilk:
            oturum_ac(response, kid)
            return {"onayli": True, "mesaj": "İlk hesap: yönetici olarak açıldı"}
        return {"onayli": False, "mesaj": "Kaydınız alındı. Yönetici onayladıktan sonra giriş yapabilirsiniz."}

    @app.post("/api/giris")
    def giris(v: GirisG, request: Request, response: Response):
        e = v.eposta.strip().lower()
        anahtar = f"{request.client.host if request.client else '-'}|{e}"
        if sinir.engelli(anahtar):
            raise HTTPException(429, "Çok fazla hatalı deneme. 15 dakika sonra tekrar deneyin.")
        k = db.bir("SELECT id, sifre, onayli FROM kullanicilar WHERE eposta=?", e)
        if not G.sifre_dogru(v.sifre, k["sifre"] if k else G.SAHTE_OZET) or not k:
            sinir.basarisiz(anahtar)
            raise HTTPException(401, "E-posta ya da şifre hatalı")
        sinir.sifirla(anahtar)
        if not k["onayli"]:
            raise HTTPException(403, "Hesabınız yönetici onayı bekliyor")
        db.yaz("DELETE FROM oturumlar WHERE bitis<?", time.time())
        oturum_ac(response, k["id"])
        return {"ok": True}

    @app.post("/api/cikis")
    def cikis(request: Request, response: Response):
        t = request.cookies.get(CEREZ)
        if t:
            db.yaz("DELETE FROM oturumlar WHERE token=?", G.anahtar_ozeti(t))
        response.delete_cookie(CEREZ, path="/")
        return {"ok": True}

    @app.get("/api/ben")
    def ben(k: dict = Depends(kullanici)):
        return {"id": k["id"], "eposta": k["eposta"], "ad": k["ad"], "rol": k["rol"]}

    # ── kullanıcı yönetimi ──
    @app.get("/api/kullanicilar")
    def kullanicilar(_: dict = Depends(rol("yonetici"))):
        return db.hepsi("SELECT id, eposta, ad, rol, onayli, olusturma FROM kullanicilar ORDER BY onayli, id")

    @app.post("/api/kullanicilar/{kid}")
    def kullanici_guncelle(kid: int, v: KullaniciG, ben_: dict = Depends(rol("yonetici"))):
        if kid == ben_["id"]:
            raise HTTPException(400, "Kendi hesabınızın rolünü / onayını değiştiremezsiniz")
        if not db.bir("SELECT 1 FROM kullanicilar WHERE id=?", kid):
            raise HTTPException(404, "Kullanıcı yok")
        if v.rol is not None:
            if v.rol not in ROL_SIRA:
                raise HTTPException(400, "Geçersiz rol")
            db.yaz("UPDATE kullanicilar SET rol=? WHERE id=?", v.rol, kid)
        if v.onayli is not None:
            db.yaz("UPDATE kullanicilar SET onayli=? WHERE id=?", int(v.onayli), kid)
            if not v.onayli:
                db.yaz("DELETE FROM oturumlar WHERE kullanici_id=?", kid)
        return {"ok": True}

    @app.delete("/api/kullanicilar/{kid}")
    def kullanici_sil(kid: int, ben_: dict = Depends(rol("yonetici"))):
        if kid == ben_["id"]:
            raise HTTPException(400, "Kendi hesabınızı silemezsiniz")
        db.yaz("DELETE FROM kullanicilar WHERE id=?", kid)
        return {"ok": True}

    # ── işler ──
    @app.get("/api/isler")
    def isler(_: dict = Depends(kullanici)):
        rs = db.hepsi("SELECT i.id, i.olusturma, i.durum, i.gonderim, i.gonderim_mesaj, i.onceki, i.sonuc, i.girdi, k.ad AS kullanici "
                      "FROM isler i LEFT JOIN kullanicilar k ON k.id=i.kullanici_id ORDER BY i.olusturma DESC, i.id DESC LIMIT 100")
        out = []
        for r in rs:
            s = json.loads(r.pop("sonuc") or "{}"); g = json.loads(r.pop("girdi"))
            r["proje"] = s.get("proje") or (g.get("metin", "").strip().splitlines() or [g.get("dxf") or "İş"])[0][:60]
            r["ozet"] = s.get("ozet")
            out.append(r)
        return out

    @app.post("/api/isler")
    def is_olustur(v: IsG, k: dict = Depends(rol("usta"))):
        if not v.metin.strip() and not v.dxf_b64:
            raise HTTPException(400, "Ölçü notu yazın ya da DXF yükleyin")
        is_id = yeni_is_id()
        dizin = os.path.join(ayar.isler_dizini, is_id)
        os.makedirs(dizin, exist_ok=True)
        girdi = {"metin": v.metin, "otomatik_gonder": v.otomatik_gonder}
        if v.dxf_b64:
            ad = guvenli_dosya_adi(v.dxf_ad)
            if not ad.lower().endswith(".dxf"):
                ad += ".dxf"
            open(os.path.join(dizin, ad), "wb").write(_b64(v.dxf_b64))
            girdi["dxf"] = ad
        db.yaz("INSERT INTO isler(id,kullanici_id,olusturma,durum,girdi) VALUES(?,?,?,?,?)",
               is_id, k["id"], zaman(), "sirada", json.dumps(girdi, ensure_ascii=False))
        isci.haber_ver()
        return {"is": is_id}

    @app.get("/api/isler/{is_id}")
    def is_detay(is_id: str, n: int = 0, _: dict = Depends(kullanici)):
        r = is_kaydi(is_id)
        g = json.loads(r["girdi"])
        return {"id": r["id"], "olusturma": r["olusturma"], "durum": r["durum"], "gonderim": r["gonderim"],
                "gonderim_mesaj": r["gonderim_mesaj"], "gonderim_zaman": r["gonderim_zaman"], "onceki": r["onceki"],
                "girdi": {"metin": g.get("metin", ""), "dxf": g.get("dxf"), "onayli": g.get("onayli", False)},
                "olaylar": db.hepsi("SELECT n, t, ajan, mesaj FROM olaylar WHERE is_id=? AND n>=? ORDER BY n", is_id, n),
                "sonuc": json.loads(r["sonuc"]) if r["sonuc"] and r["durum"] in BITMIS else None,
                "sira": db.bir("SELECT COUNT(*) AS n FROM isler WHERE durum='sirada' AND (olusturma, id) < (?, ?)",
                               r["olusturma"], r["id"])["n"] if r["durum"] == "sirada" else None}

    @app.get("/api/isler/{is_id}/dosya/{ad}")
    def is_dosya(is_id: str, ad: str, _: dict = Depends(kullanici)):
        is_kaydi(is_id)
        if not DOSYA_ADI.match(ad) or ad.startswith("."):
            raise HTTPException(404, "Dosya yok")
        yol = os.path.join(ayar.isler_dizini, is_id, ad)
        if not os.path.isfile(yol):
            raise HTTPException(404, "Dosya yok")
        indir = ad.lower().endswith((".dxf", ".nc", ".dwg"))
        return FileResponse(yol, filename=ad if indir else None,
                            media_type="text/html; charset=utf-8" if ad.endswith(".html") else None)

    @app.post("/api/isler/{is_id}/onayla")
    def is_onayla(is_id: str, v: OnayG, k: dict = Depends(rol("usta"))):
        """İnsan onayı: düzeltilmiş spesifikasyonla ya da bulguları kabul ederek işi yeniden çalıştırır (yeni iş)."""
        r = is_kaydi(is_id)
        if r["durum"] != "onay_bekliyor":
            raise HTTPException(400, "Bu iş onay beklemiyor")
        g = json.loads(r["girdi"])
        yeni = yeni_is_id()
        dizin = os.path.join(ayar.isler_dizini, yeni)
        os.makedirs(dizin, exist_ok=True)
        girdi = {"metin": g.get("metin", ""), "otomatik_gonder": g.get("otomatik_gonder", False)}
        if v.spec is not None:
            if not isinstance(v.spec.get("tezgahlar"), list):
                raise HTTPException(400, "Spesifikasyonda 'tezgahlar' listesi olmalı")
            girdi["spec"] = v.spec
        else:
            girdi["onayli"] = True
            if g.get("spec"):
                girdi["spec"] = g["spec"]
            if g.get("dxf"):
                shutil.copy2(os.path.join(ayar.isler_dizini, is_id, g["dxf"]), os.path.join(dizin, g["dxf"]))
                girdi["dxf"] = g["dxf"]
        db.yaz("INSERT INTO isler(id,kullanici_id,olusturma,durum,girdi,onceki) VALUES(?,?,?,?,?,?)",
               yeni, k["id"], zaman(), "sirada", json.dumps(girdi, ensure_ascii=False), is_id)
        isci.haber_ver()
        return {"is": yeni}

    @app.post("/api/isler/{is_id}/gonder")
    def is_gonder(is_id: str, k: dict = Depends(rol("usta"))):
        is_kaydi(is_id)
        try:
            gonderime_al(db, is_id, k["ad"])
        except GonderimHatasi as e:
            raise HTTPException(400, str(e))
        return {"ok": True}

    # ── plaka stoğu ──
    @app.get("/api/stok")
    def stok(_: dict = Depends(kullanici)):
        rs = db.hepsi("SELECT id, w, h, artik, kusurlar, foto, kaynak FROM plakalar ORDER BY artik, id")
        for r in rs:
            r["artik"] = bool(r["artik"]); r["kusurlar"] = json.loads(r["kusurlar"]); r["foto"] = bool(r["foto"])
        return rs

    @app.post("/api/stok")
    def stok_ekle(v: PlakaG, _: dict = Depends(rol("usta"))):
        pid = v.id.strip()
        if not pid:
            n = db.bir("SELECT COUNT(*) AS n FROM plakalar")["n"] + 1
            while db.bir("SELECT 1 FROM plakalar WHERE id=?", f"P{n}"):
                n += 1
            pid = f"P{n}"
        if not PLAKA_ID.match(pid):
            raise HTTPException(400, "Plaka kodu yalnız harf, rakam, - ve _ içerebilir")
        if db.bir("SELECT 1 FROM plakalar WHERE id=?", pid):
            raise HTTPException(409, f"{pid} zaten stokta")
        foto = None
        if v.foto_b64:
            foto = f"{pid}.jpg"
            open(os.path.join(ayar.plakalar_dizini, foto), "wb").write(_b64(v.foto_b64))
        elif v.demo_foto:
            import cv2
            from mermer.goruntu import sentetik_mermer
            n = db.bir("SELECT COUNT(*) AS n FROM plakalar")["n"]
            img = sentetik_mermer(v.w, v.h, tohum=n + 3, kusur_sayisi=v.kusur, damar_aci=0.2 + 0.35 * (n % 3))
            foto = f"{pid}.jpg"
            cv2.imwrite(os.path.join(ayar.plakalar_dizini, foto), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        db.yaz("INSERT INTO plakalar(id,w,h,artik,kusurlar,foto) VALUES(?,?,?,?,'[]',?)", pid, v.w, v.h, int(v.artik), foto)
        return {"id": pid}

    @app.delete("/api/stok/{pid}")
    def stok_sil(pid: str, _: dict = Depends(rol("usta"))):
        r = db.bir("SELECT foto FROM plakalar WHERE id=?", pid)
        if not r:
            raise HTTPException(404, "Plaka yok")
        db.yaz("DELETE FROM plakalar WHERE id=?", pid)
        if r["foto"]:
            try: os.remove(os.path.join(ayar.plakalar_dizini, r["foto"]))
            except OSError: pass
        return {"ok": True}

    @app.get("/api/stok/{pid}/foto")
    def stok_foto(pid: str, _: dict = Depends(kullanici)):
        r = db.bir("SELECT foto FROM plakalar WHERE id=?", pid)
        if not r or not r["foto"]:
            raise HTTPException(404, "Fotoğraf yok")
        return FileResponse(os.path.join(ayar.plakalar_dizini, r["foto"]), media_type="image/jpeg")

    # ── atölye cihazları ──
    @app.get("/api/atolye")
    def atolye(_: dict = Depends(kullanici)):
        """Atölye ajanlarının son görülme zamanı ve kuyruktaki işler (herkes görebilir)."""
        return {"cihazlar": db.hepsi("SELECT id, ad, son_gorulme FROM cihazlar ORDER BY id"),
                "kuyruk": db.hepsi("SELECT id, gonderim, gonderim_mesaj, gonderim_zaman FROM isler WHERE gonderim IS NOT NULL "
                                   "ORDER BY gonderim_zaman DESC LIMIT 30"),
                "simdi": zaman()}

    @app.post("/api/cihazlar")
    def cihaz_ekle(v: CihazG, _: dict = Depends(rol("yonetici"))):
        t = G.yeni_anahtar()
        cid = db.yaz("INSERT INTO cihazlar(ad,token,olusturma) VALUES(?,?,?)", v.ad.strip(), G.anahtar_ozeti(t), zaman())
        return {"id": cid, "anahtar": t, "uyari": "Bu anahtar yalnız şimdi gösterilir; atölye bilgisayarına kaydedin."}

    @app.delete("/api/cihazlar/{cid}")
    def cihaz_sil(cid: int, _: dict = Depends(rol("yonetici"))):
        db.yaz("DELETE FROM cihazlar WHERE id=?", cid)
        return {"ok": True}

    # ── atölye ajanı API'si ──
    @app.get("/api/ajan/isler")
    def ajan_isler(_: dict = Depends(cihaz)):
        out = []
        for r in db.hepsi("SELECT id, sonuc, gonderim_zaman, gonderim_mesaj FROM isler WHERE gonderim='bekliyor' ORDER BY gonderim_zaman, id"):
            s = json.loads(r["sonuc"])
            out.append({"is": r["id"], "dosyalar": [f for f in s["dosyalar"] if f.lower().endswith(CNC_UZANTI)],
                        "manifest": {"is": r["id"], "proje": s.get("proje", ""), "zaman": r["gonderim_zaman"],
                                     "gonderen": r["gonderim_mesaj"], "durum": "kuyrukta", "plakalar": s["manifest_plakalar"]}})
        return out

    @app.get("/api/ajan/isler/{is_id}/dosya/{ad}")
    def ajan_dosya(is_id: str, ad: str, _: dict = Depends(cihaz)):
        r = is_kaydi(is_id)
        if r["gonderim"] not in ("bekliyor", "alindi") or ad not in json.loads(r["sonuc"])["dosyalar"] \
                or not ad.lower().endswith(CNC_UZANTI):
            raise HTTPException(404, "Dosya yok")
        return FileResponse(os.path.join(ayar.isler_dizini, is_id, ad), media_type="application/octet-stream")

    @app.post("/api/ajan/isler/{is_id}/durum")
    def ajan_durum(is_id: str, v: AjanDurumG, c: dict = Depends(cihaz)):
        is_kaydi(is_id)
        if v.durum not in ("alindi", "hata"):
            raise HTTPException(400, "durum 'alindi' ya da 'hata' olmalı")
        mesaj = f"{c['ad']}: {v.mesaj}" if v.mesaj else c["ad"]
        n = db.yaz("UPDATE isler SET gonderim=?, gonderim_mesaj=?, gonderim_zaman=? WHERE id=? AND gonderim='bekliyor'",
                   v.durum, mesaj, zaman(), is_id)
        if not n:
            raise HTTPException(409, "İş atölye kuyruğunda değil")
        return {"ok": True}

    # ── arayüz ──
    @app.get("/")
    def ana():
        return FileResponse(os.path.join(STATIK, "index.html"), media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-cache"})

    return app

