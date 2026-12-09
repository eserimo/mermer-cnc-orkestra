"""Yerel uygulama sunucusu: arayüz (ui.html) + JSON API. Masaüstü penceresi bunun üstünde açılır."""
from __future__ import annotations
import base64, json, mimetypes, os, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
from mermer.orkestra import Orkestra
from mermer.ajanlar import Baglam, CncAjani
from mermer.nesting import Slab
from mermer.report import _3d_data
from mermer import gorsel

VERI = os.environ.get("MERMER_VERI", os.path.join(KOK, "veri"))
os.makedirs(os.path.join(VERI, "plakalar"), exist_ok=True)
os.makedirs(os.path.join(VERI, "isler"), exist_ok=True)
STOK_DOSYA, AYAR_DOSYA = os.path.join(VERI, "stok.json"), os.path.join(VERI, "ayar.json")


def oku(yol, vars):
    return json.load(open(yol)) if os.path.exists(yol) else vars


def yaz(yol, veri):
    json.dump(veri, open(yol, "w"), ensure_ascii=False, indent=2)


class Durum:
    son_girdi: dict | None = None
    ork: Orkestra | None = None
    baglam: Baglam | None = None
    is_id: str | None = None


def stok_nesneleri():
    out = []
    for s in oku(STOK_DOSYA, []):
        sl = Slab(s["id"], s["w"], s["h"], artik=s.get("artik", False), kusurlar=[tuple(k) for k in s.get("kusurlar", [])])
        sl.foto = os.path.join(VERI, s["foto"]) if s.get("foto") else None
        out.append(sl)
    return out


def plaka_svg(l, is_dizin):
    foto = os.path.join(is_dizin, f"plaka_{l.slab.id}_foto.jpg")
    href = f"/dosya/{os.path.relpath(foto, VERI)}" if os.path.exists(foto) else None
    return gorsel.plaka_svg(l, href)


def plan_svg(b):
    return gorsel.plan_svg(b)


def sonuc_json():
    b, ork = Durum.baglam, Durum.ork
    if not b:
        return {"var": False}
    net = sum(p.alan_m2 for p in b.parts)
    brut = sum(l.slab.w * l.slab.h / 1e6 for l in b.layouts) or 1
    is_dizin = b.cikti_dizin
    return {
        "var": True, "durum": ork.durum, "is": Durum.is_id, "proje": (b.spec or {}).get("proje", ""),
        "spec": b.spec if b.spec and not b.spec.get("_dxf") else None,
        "ozet": {"parca": len(b.parts), "plaka": len(b.layouts), "net": round(net, 2), "brut": round(brut, 2),
                 "verim": round(net / brut * 100, 1) if b.layouts else 0, "estetik": b.estetik.get("ortalama"),
                 "aday": b.estetik.get("aday_sayisi")},
        "sorunlar": [{"seviye": s.seviye, "kaynak": s.kaynak, "mesaj": s.mesaj} for s in b.sorunlar],
        "plakalar": [{"id": l.slab.id, "w": l.slab.w, "h": l.slab.h, "artik": l.slab.artik, "verim": round(l.verim * 100, 1),
                      "parca": len(l.placements), "svg": plaka_svg(l, is_dizin),
                      "artiklar": [f"{r[2]:.0f}×{r[3]:.0f}" for r in l.artiklar()]} for l in b.layouts],
        "parcalar": [{"id": p.id, "tip": p.tip, "w": round(p.w, 1), "h": round(p.h, 1), "bosluk": len(p.cutouts),
                      "m2": round(p.alan_m2, 3), "not": p.not_,
                      "damar": b.estetik.get("parca", {}).get(p.id, {}).get("puan")} for p in b.parts],
        "uc_boyut": _3d_data(b.parts),
        "plan": plan_svg(b) if b.leica is not None and b.parts else None,
        "leica": b.leica is not None,
        "dosyalar": [os.path.relpath(f, VERI) for f in b.dosyalar],
    }


def is_baslat(veri, onayli=False):
    Durum.son_girdi = veri
    is_id = time.strftime("IS-%Y%m%d-%H%M%S")
    dizin = os.path.join(VERI, "isler", is_id)
    os.makedirs(dizin, exist_ok=True)
    b = Baglam(girdi_metin=veri.get("metin", ""), cikti_dizin=dizin, stok=stok_nesneleri(), onayli=onayli)
    if veri.get("spec"):
        b.spec = veri["spec"]
    if veri.get("dxf_b64"):
        import re as _re
        ad = _re.sub(r"[^\w\-. ]", "_", os.path.basename(veri.get("dxf_ad") or "girdi.dxf"))
        yol = os.path.join(dizin, ad if ad.lower().endswith(".dxf") else ad + ".dxf")
        open(yol, "wb").write(base64.b64decode(veri["dxf_b64"]))
        b.girdi_dxf = yol
    if not b.stok:
        raise ValueError("Plaka stoğu boş: önce plaka ekleyin")
    Durum.ork, Durum.baglam, Durum.is_id = Orkestra(), b, is_id
    ayar = oku(AYAR_DOSYA, {})
    sicak = ayar.get("sicak_klasor") if veri.get("otomatik_gonder") else None

    def is_parcacigi():
        Durum.ork.calistir(b, otomatik_gonder=sicak)
        if sicak and Durum.ork.durum == "hazir":
            artik_kaydet(b)          # kesime gönderildi: plakalar stoktan düşer
    threading.Thread(target=is_parcacigi, daemon=True).start()
    return is_id


def artik_kaydet(b):
    """Kullanılan plakaları stoktan düş, yeniden kullanılabilir artıkları stoğa ekle."""
    stok = oku(STOK_DOSYA, [])
    kullanilan = {l.slab.id for l in b.layouts}
    yeni = [s for s in stok if s["id"] not in kullanilan]
    for l in b.layouts:
        for i, r in enumerate(l.artiklar(min_kisa=300, min_alan_m2=0.25)):
            yeni.append({"id": f"ARTIK-{l.slab.id}-{i + 1}", "w": round(r[2]), "h": round(r[3]), "artik": True,
                         "kaynak": f"{Durum.is_id} / {l.slab.id}"})
    yaz(STOK_DOSYA, yeni)


def plaka_ekle(v):
    import cv2, numpy as np
    from mermer.goruntu import sentetik_mermer
    stok = oku(STOK_DOSYA, [])
    pid = v.get("id") or f"P{len(stok) + 1}"
    if any(s["id"] == pid for s in stok):
        raise ValueError(f"{pid} zaten stokta")
    kayit = {"id": pid, "w": float(v["w"]), "h": float(v["h"]), "artik": bool(v.get("artik")), "kusurlar": []}
    rel = os.path.join("plakalar", f"{pid}.jpg")
    if v.get("foto_b64"):
        open(os.path.join(VERI, rel), "wb").write(base64.b64decode(v["foto_b64"].split(",")[-1]))
        kayit["foto"] = rel
    elif v.get("demo_foto"):
        img = sentetik_mermer(kayit["w"], kayit["h"], tohum=len(stok) + 3, kusur_sayisi=int(v.get("kusur", 1)),
                              damar_aci=0.2 + 0.35 * (len(stok) % 3))
        cv2.imwrite(os.path.join(VERI, rel), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        kayit["foto"] = rel
    stok.append(kayit)
    yaz(STOK_DOSYA, stok)
    return kayit


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, veri, kod=200):
        b = json.dumps(veri, ensure_ascii=False).encode()
        self.send_response(kod); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _dosya(self, yol, tip=None):
        if not os.path.isfile(yol):
            return self._json({"hata": "yok"}, 404)
        b = open(yol, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", tip or mimetypes.guess_type(yol)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); p = u.path
        if p == "/":
            return self._dosya(os.path.join(KOK, "app", "ui.html"), "text/html; charset=utf-8")
        if p == "/api/olaylar":
            from urllib.parse import parse_qs
            n = int(parse_qs(u.query).get("n", ["0"])[0])
            o = Durum.ork
            return self._json({"durum": o.durum if o else "bos", "olaylar": o.olaylar[n:] if o else []})
        if p == "/api/sonuc":
            return self._json(sonuc_json())
        if p == "/api/stok":
            return self._json(oku(STOK_DOSYA, []))
        if p == "/api/ayar":
            return self._json(oku(AYAR_DOSYA, {"sicak_klasor": os.path.join(VERI, "cnc_kuyruk")}))
        if p == "/api/kuyruk":
            k = oku(AYAR_DOSYA, {}).get("sicak_klasor", os.path.join(VERI, "cnc_kuyruk"))
            isler = []
            if os.path.isdir(k):
                for d in sorted(os.listdir(k), reverse=True):
                    m = os.path.join(k, d, "is.json")
                    if os.path.exists(m): isler.append(json.load(open(m)))
            return self._json(isler)
        if p.startswith("/dosya/"):
            yol = os.path.realpath(os.path.join(VERI, unquote(p[7:])))
            if not yol.startswith(os.path.realpath(VERI)):
                return self._json({"hata": "izin yok"}, 403)
            return self._dosya(yol)
        self._json({"hata": "bulunamadı"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        v = json.loads(self.rfile.read(n) or b"{}")
        p = urlparse(self.path).path
        try:
            if p == "/api/calistir":
                if Durum.ork and Durum.ork.durum == "calisiyor":
                    return self._json({"hata": "Bir iş zaten çalışıyor"}, 409)
                return self._json({"is": is_baslat(v)})
            if p == "/api/stok/ekle":
                return self._json(plaka_ekle(v))
            if p == "/api/stok/sil":
                yaz(STOK_DOSYA, [s for s in oku(STOK_DOSYA, []) if s["id"] != v["id"]]); return self._json({"ok": True})
            if p == "/api/ayar":
                a = oku(AYAR_DOSYA, {}); a.update(v); yaz(AYAR_DOSYA, a); return self._json(a)
            if p == "/api/gonder":
                b = Durum.baglam
                if not b or Durum.ork.durum != "hazir":
                    return self._json({"hata": "Gönderilecek onaylı iş yok"}, 400)
                k = oku(AYAR_DOSYA, {}).get("sicak_klasor", os.path.join(VERI, "cnc_kuyruk"))
                hedef = CncAjani.kuyruga_gonder(b, k, Durum.is_id)
                artik_kaydet(b)
                Durum.ork.durum = "gonderildi"
                return self._json({"hedef": hedef})
            if p == "/api/onayla":
                # İnsan onayı: düzeltilmiş spesifikasyonla ya da (Leica/DXF) bulguları kabul ederek tekrar çalıştır
                if v.get("spec"):
                    return self._json({"is": is_baslat({"spec": v["spec"], "metin": v.get("metin", "")})})
                if not Durum.son_girdi:
                    return self._json({"hata": "Onaylanacak iş yok"}, 400)
                return self._json({"is": is_baslat(Durum.son_girdi, onayli=True)})
        except Exception as e:
            return self._json({"hata": f"{type(e).__name__}: {e}"}, 400)
        self._json({"hata": "bulunamadı"}, 404)


def baslat(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"
