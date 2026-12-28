"""Yerel uygulama sunucusu: arayüz (ui.html) + JSON API. Masaüstü penceresi bunun üstünde açılır."""
from __future__ import annotations
import base64, contextlib, hmac, json, mimetypes, os, secrets, socket, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
from shapely.geometry import Point
from mermer.final import _tasi
from mermer.orkestra import Orkestra
from mermer.ajanlar import Baglam, CncAjani
from mermer.nesting import Slab, placed_geom
from mermer.report import RENKLER, _path, _3d_data
from mermer import dwg
from app import kayit

VERI = os.environ.get("MERMER_VERI", os.path.join(KOK, "veri"))
os.makedirs(os.path.join(VERI, "plakalar"), exist_ok=True)
os.makedirs(os.path.join(VERI, "isler"), exist_ok=True)
DWG_KILIT = threading.Lock()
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
    kayit: str | None = None         # çalışan işin kaydı
    metin: str = ""                  # sonucun çıktığı not, yazıldığı gibi
    ad: str = ""
    suruyor = False                  # iş parçacığı çalışıyor: final kayda işlenmeden ekrana "hazır" denmez


def stok_nesneleri():
    out = []
    for s in oku(STOK_DOSYA, []):
        sl = Slab(s["id"], s["w"], s["h"], artik=s.get("artik", False), kusurlar=[tuple(k) for k in s.get("kusurlar", [])])
        sl.foto = os.path.join(VERI, s["foto"]) if s.get("foto") else None
        out.append(sl)
    return out


def plaka_svg(l, is_dizin):
    s = l.slab
    foto = f"plaka_{s.id}_foto.jpg"
    o = [f'<svg viewBox="-20 -20 {s.w + 40} {s.h + 40}" class="slab">']
    if os.path.exists(os.path.join(is_dizin, foto)):
        rel = os.path.relpath(os.path.join(is_dizin, foto), VERI)
        o.append(f'<image href="/dosya/{rel}" x="0" y="0" width="{s.w}" height="{s.h}" preserveAspectRatio="none"/>')
    o.append(f'<g transform="translate(0,{s.h}) scale(1,-1)"><rect x="0" y="0" width="{s.w}" height="{s.h}" class="plaka"/>')
    for k in s.kusurlar:
        o.append(f'<rect x="{k[0]}" y="{k[1]}" width="{k[2]}" height="{k[3]}" class="kusur"/>')
    for r in l.artiklar():
        o.append(f'<rect x="{r[0]}" y="{r[1]}" width="{r[2]}" height="{r[3]}" class="artik"/>')
    et = []
    for pl in l.placements:
        out, cuts = placed_geom(pl)
        d = _path(out) + "".join(_path(c) for c in cuts)
        o.append(f'<path d="{d}" style="--c:{RENKLER.get(pl.part.tip)}" fill-rule="evenodd" class="parca"><title>{pl.part.id} {pl.part.w:.0f}×{pl.part.h:.0f}</title></path>')
        b = out.bounds; cx, cy = (b[0] + b[2]) / 2, s.h - (b[1] + b[3]) / 2
        fs = max(14, min(70, min(b[2] - b[0], b[3] - b[1]) * 0.6, (b[2] - b[0]) / max(4, len(pl.part.id)) * 1.4))
        rot = f' transform="rotate(-90 {cx:.0f} {cy:.0f})"' if (b[3] - b[1]) > (b[2] - b[0]) * 2 else ""
        for _, g in pl.part.bekleyen:                           # ölçüsü bekleyen eviye/ocak yeri
            o.append(f'<path d="{_path(_tasi(g, pl, 0))}" fill="none" stroke="#c0392b" stroke-width="6" stroke-dasharray="30 20"/>')
        for a in pl.part.alin:                                  # alınlı kenar: mimarın kırmızı yarım dairesi
            g = _tasi(a, pl, 0); (ax, ay), (bx, by) = g.coords[0], g.coords[-1]; r = min(45.5, g.length / 2)
            m = ((ax + bx) / 2, (ay + by) / 2); n = (-(by - ay) / g.length, (bx - ax) / g.length)
            if not out.contains(Point(m[0] + n[0] * 3, m[1] + n[1] * 3)): n = (-n[0], -n[1])
            e = (n[1] * r, -n[0] * r)
            o.append(f'<path d="M{m[0] + e[0]:.1f} {m[1] + e[1]:.1f}A{r:.1f} {r:.1f} 0 0 1 {m[0] - e[0]:.1f} {m[1] - e[1]:.1f}" class="alinyay"/>')
        et.append(f'<text x="{cx:.0f}" y="{cy:.0f}" font-size="{fs:.0f}"{rot}>{pl.part.id}</text>')
    o.append("</g>" + "".join(et) + "</svg>")
    return "".join(o)


def plan_svg(b):
    L = b.leica
    if L is None:
        return None
    x0, y0, x1, y1 = L.kontur.bounds
    pad = 250
    o = [f'<svg viewBox="{x0 - pad} {-y1 - pad} {x1 - x0 + 2 * pad} {y1 - y0 + 2 * pad}" class="slab plan"><g transform="scale(1,-1)">']
    for i, poly in enumerate(_parca_poligonlari(b)):
        o.append(f'<path d="{_tam_path(poly)}" fill-rule="evenodd" class="parca" style="--c:{["#c9b79c", "#b9a88c", "#d6c6ab", "#a99a80", "#cdbb9f", "#bfae92"][i % 6]}"/>')
    o.append(f'<path d="{_tam_path(L.kontur)}" fill="none" stroke="#2b2520" stroke-width="8"/>')
    for g in b.ekler:
        (a, c), (d, e) = list(g.coords)[0], list(g.coords)[-1]
        o.append(f'<line x1="{a}" y1="{c}" x2="{d}" y2="{e}" class="ek"/>')
    for (x, y) in L.noktalar:
        o.append(f'<circle cx="{x}" cy="{y}" r="14" class="nokta"/>')
    o.append("</g>")
    for (x, y), n in zip(L.noktalar, L.numaralar):
        o.append(f'<text x="{x + 22}" y="{-y - 18}" font-size="46" class="nno">{n}</text>')
    for i, poly in enumerate(_parca_poligonlari(b)):
        c = poly.representative_point(); p = b.parts[i]
        o.append(f'<text x="{c.x:.0f}" y="{-c.y:.0f}" font-size="70">{p.id}</text>'
                 f'<text x="{c.x:.0f}" y="{-c.y + 80:.0f}" font-size="46" class="alt">{p.w:.0f}×{p.h:.0f}</text>')
    o.append("</svg>")
    return "".join(o)


def _tam_path(g):
    from shapely.geometry import Polygon
    return "".join(_path(p) + "".join(_path(Polygon(r)) for r in p.interiors) for p in getattr(g, "geoms", [g]))


def _parca_poligonlari(b):
    return getattr(b, "plan_parcalar", [])


def sonuc_json():
    b, ork = Durum.baglam, Durum.ork
    if not b:
        return {"var": False}
    net = sum(p.alan_m2 for p in b.parts)
    brut = sum(l.slab.w * l.slab.h / 1e6 for l in b.layouts) or 1
    is_dizin = b.cikti_dizin
    return {
        "var": True, "durum": ork.durum, "is": Durum.is_id, "kayit": Durum.kayit, "metin": Durum.metin, "ad": Durum.ad, "dwg": dwg.var(), "proje": (b.spec or {}).get("proje", ""),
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
        "sorular": b.leica.sorular if b.leica is not None else [],
        "dosyalar": [os.path.relpath(f, VERI) for f in b.dosyalar],
    }


def sablon_hazirla(veri):
    """Seçilen lazer çizimine göre not kalıbı ve numaralı önizleme (iş başlatmaz)."""
    from mermer import leica
    with olcu_dosyasi(veri) as yol:
        L = leica.oku(yol, "")
    return {"sablon": leica.sablon(L), "svg": olcu_svg(L)}


@contextlib.contextmanager
def olcu_dosyasi(veri):
    """Tarayıcıdan gelen lazer çizimini geçici dosyaya yazar; ham lazer ölçümü değilse durur."""
    import ezdxf
    from mermer import leica
    if not veri.get("dxf_b64"):
        raise ValueError("Önce 2D lazer çizimini (DXF) seçin")
    with tempfile.TemporaryDirectory() as d:
        yol = os.path.join(d, "olcu.dxf")
        with open(yol, "wb") as f:
            f.write(base64.b64decode(veri["dxf_b64"]))
        try:
            ham = leica.ham_leica_mi(yol)
        except (OSError, ezdxf.DXFError, UnicodeError):
            raise ValueError("Dosya açılamadı: geçerli bir DXF değil. Leica'nın 2D DXF dosyasını yeniden kaydedip seçin") from None
        if not ham:
            raise ValueError("Bu dosya ham lazer ölçümü değil: Leica 3D Disto'nun 2D DXF dosyasını seçin")
        yield yol


def isaretle(veri):
    """İşaretleme ekranı: seçim varsa nota yazar, sonra notun çizimdeki halini döner (iş başlatmaz)."""
    from mermer import isaret
    metin = veri.get("metin", "")
    with olcu_dosyasi(veri) as yol:
        if veri.get("islem"):
            metin = isaret.uygula(yol, metin, veri["islem"])
        return isaret.durum(yol, metin)


def olcu_svg(L):
    import html
    xs, ys = [p[0] for p in L.noktalar], [p[1] for p in L.noktalar]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); en = max(x1 - x0, y1 - y0); pad, fs = en * 0.06, en * 0.022
    o = [f'<svg viewBox="{x0 - pad:.0f} {-y1 - pad:.0f} {x1 - x0 + 2 * pad:.0f} {y1 - y0 + 2 * pad:.0f}" class="slab olcu">']
    for P in L.cizgiler:
        o.append(f'<polyline points="{" ".join(f"{x:.0f},{-y:.0f}" for x, y in P)}" fill="none" stroke="var(--acc)" stroke-width="{en * 0.0025:.1f}"/>')
    dolu = []
    for (x, y), n in zip(L.noktalar, L.numaralar):
        aday = [(x + fs * a, -y + fs * b) for a, b in ((.9, -.7), (-.9, -.7), (.9, .9), (-.9, .9), (0, -1.5), (0, 1.7), (1.9, 0), (-1.9, 0))]
        t = max(aday, key=lambda q: min([((q[0] - r[0]) ** 2 + (q[1] - r[1]) ** 2) ** .5 for r in dolu] + [fs * 1.6]))
        dolu += [t]
        o.append(f'<circle cx="{x:.0f}" cy="{-y:.0f}" r="{en * 0.004:.1f}" fill="var(--bad)"/><text x="{t[0]:.0f}" y="{t[1]:.0f}" font-size="{fs:.0f}">{html.escape(str(n))}</text>')
    return "".join(o) + "</svg>"


def is_baslat(veri, onayli=False):
    if not veri.get("dxf_b64"):
        raise ValueError("Önce 2D lazer çizimini (DXF) seçin")
    Durum.son_girdi = veri
    is_id = time.strftime("IS-%Y%m%d-%H%M%S")
    dizin = os.path.join(VERI, "isler", is_id)
    os.makedirs(dizin, exist_ok=True)
    b = Baglam(girdi_metin=veri.get("metin", ""), cikti_dizin=dizin, sade=True, onayli=onayli)
    if veri.get("spec"):
        b.spec = veri["spec"]
    if veri.get("dxf_b64"):
        import re as _re
        ad = _re.sub(r"[^\w\-. ]", "_", os.path.basename(veri.get("dxf_ad") or "girdi.dxf"))
        yol = os.path.join(dizin, ad if ad.lower().endswith(".dxf") else ad + ".dxf")
        open(yol, "wb").write(base64.b64decode(veri["dxf_b64"]))
        b.girdi_dxf = yol
    Durum.ork, Durum.baglam, Durum.is_id = Orkestra(), b, is_id
    Durum.kayit, Durum.metin, Durum.ad = no, metin, ad = veri.get("kayit"), veri.get("metin", ""), kayit.is_ismi(veri.get("metin", ""), veri.get("dxf_ad"))
    ork, Durum.suruyor = Durum.ork, True
    ayar = oku(AYAR_DOSYA, {})
    sicak = ayar.get("sicak_klasor") if veri.get("otomatik_gonder") else None

    def is_parcacigi():
        try:
            ork.calistir(b, otomatik_gonder=sicak)
            if no and ork.durum == "hazir":
                with contextlib.suppress(kayit.Cakisma):      # iş bu arada silinmiş olabilir
                    kayit.bitti(VERI, no, metin, is_id, [os.path.relpath(f, VERI) for f in b.dosyalar])
            if sicak and ork.durum == "hazir":
                artik_kaydet(b)      # kesime gönderildi: plakalar stoktan düşer
        finally:
            Durum.suruyor = False
    threading.Thread(target=is_parcacigi, daemon=True).start()
    return is_id


def dwg_hazirla(is_id):
    """Bitmiş işin DWG'si: mimarın dosyasındaki gibi plan ve plakalar tek çizimde. İlk istekte yazılır, sonra saklanır."""
    import re
    dizin = os.path.join(VERI, "isler", str(is_id))
    if not re.fullmatch(r"IS-\d{8}-\d{6}", str(is_id)) or not os.path.isfile(os.path.join(dizin, "final_cizim.dxf")):
        raise ValueError("Bu işin final çizimi bulunamadı; yeniden hazırlayın")
    hedef = os.path.join(dizin, "final_cizim.dwg")
    with DWG_KILIT:
        if not os.path.exists(hedef): dwg.yaz(os.path.join(dizin, "final_cizim.dxf"), os.path.join(dizin, "tezgah_plani.dxf"), hedef)
    return {"dosya": os.path.relpath(hedef, VERI)}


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


# Wi-Fi'den (MERMER_AG=1) gelen cihaz anahtarlı adresle girer ve yalnız çizim hazırlar; ayar, stok ve CNC'ye gönderme bu bilgisayarda kalır
AGDAN_ACIK = {"/api/calistir", "/api/sablon", "/api/isaret", "/api/onayla", "/api/dwg", "/api/kayit/yaz", "/api/kayit/ac", "/api/kayit/liste"}
AGDAN_OKUR = {"/", "/isaret.js", "/bosluk.js", "/adim.js", "/kayit.js", "/api/olaylar", "/api/sonuc"}
ANAHTARSIZ = """<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mermer AI</title>
<body style="font:17px/1.5 system-ui;margin:12vh auto;max-width:24em;padding:0 20px"><h1 style="font-size:22px">Bu adres anahtarla açılır</h1>
<p>Bilgisayarda "Telefondan" diye yazan adresi, sonundaki harflerle birlikte yazın.</p>"""


def ag_anahtari():
    """Wi-Fi adresinin sonundaki anahtar. Bir kez üretilir; veri/ag_anahtari.txt silinirse yenisi verilir."""
    yol = os.path.join(VERI, "ag_anahtari.txt")
    a = open(yol).read().strip() if os.path.exists(yol) else ""
    if len(a) < 8:
        a = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))
        with open(os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: f.write(a)
    return a


def ag_adresi(srv):
    """Telefona yazılacak adres; bilgisayar bir ağa bağlı değilse None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]      # paket gitmez, yalnız hangi ağ kartının kullanılacağı öğrenilir
    except OSError:
        return None
    finally:
        s.close()
    return None if ip.startswith("127.") else f"http://{ip}:{srv.server_address[1]}/{srv.anahtar}"


# hatası olduğu gibi kullanıcıya gösterilen işlemler
KULLANICI = {"/api/isaret": lambda v: isaretle(v), "/api/dwg": lambda v: dwg_hazirla(v.get("is")),
             "/api/kayit/yaz": lambda v: kayit.yaz(VERI, v), "/api/kayit/ac": lambda v: kayit.ac(VERI, v.get("no")),
             "/api/kayit/liste": lambda v: {"isler": kayit.kutuphane(VERI) if v.get("resimli") else kayit.listele(VERI, v.get("dxf_b64")), "dwg": dwg.var()}, "/api/kayit/sil": lambda v: kayit.sil(VERI, v.get("no")) or {"ok": True}}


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

    def _agdan(self): return self.client_address[0] != "127.0.0.1"

    def _anahtarli(self):
        """Ağdan gelen cihaz, anahtarlı adresi bir kez açmış mı (çerez)."""
        a = self.server.anahtar; c = [x.strip().partition("=") for x in (self.headers.get("Cookie") or "").split(";")]
        return bool(a) and any(k == "mermer" and hmac.compare_digest(v.encode(), a.encode()) for k, _, v in c)

    def do_GET(self):
        u = urlparse(self.path); p = u.path
        if self._agdan():
            a = self.server.anahtar
            if a and hmac.compare_digest(p.strip("/").lower().encode(), a.encode()):
                self.send_response(302); self.send_header("Location", "/"); self.send_header("Content-Length", "0")
                self.send_header("Set-Cookie", f"mermer={a}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"); self.end_headers(); return
            if not self._anahtarli():
                b = ANAHTARSIZ.encode(); self.send_response(403); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
            if p not in AGDAN_OKUR and not p.startswith("/dosya/"):
                return self._json({"hata": "Bu bilgi yalnız ana bilgisayarda görünür"}, 403)
        if p == "/":
            return self._dosya(os.path.join(KOK, "app", "ui.html"), "text/html; charset=utf-8")
        if p in ("/isaret.js", "/bosluk.js", "/adim.js", "/kayit.js"):
            return self._dosya(os.path.join(KOK, "app", p[1:]), "text/javascript; charset=utf-8")
        if p == "/api/olaylar":
            from urllib.parse import parse_qs
            n = int(parse_qs(u.query).get("n", ["0"])[0])
            o = Durum.ork
            return self._json({"durum": "calisiyor" if Durum.suruyor else o.durum if o else "bos", "olaylar": o.olaylar[n:] if o else []})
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
            if not yol.startswith(os.path.join(os.path.realpath(VERI), *(["isler"] if self._agdan() else []), "")):
                return self._json({"hata": "izin yok"}, 403)
            return self._dosya(yol)
        self._json({"hata": "bulunamadı"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        p = urlparse(self.path).path
        if self._agdan() and (not self._anahtarli() or p not in AGDAN_ACIK or n > 40_000_000):
            self.close_connection = True
            return self._json({"hata": "Bu işlem yalnız ana bilgisayardan yapılır" if self._anahtarli() else "Önce bilgisayarda yazan anahtarlı adresi açın"}, 403)
        v = json.loads(self.rfile.read(n) or b"{}")
        try:
            if p == "/api/calistir":
                if Durum.suruyor:
                    return self._json({"hata": "Bir iş zaten çalışıyor"}, 409)
                return self._json({"is": is_baslat(v)})
            if p == "/api/sablon":
                return self._json(sablon_hazirla(v))
            if p in KULLANICI:
                try:
                    return self._json(KULLANICI[p](v))
                except kayit.Cakisma as e:
                    return self._json({"hata": str(e), "tur": e.tur}, 409)
                except ValueError as e:                      # kullanıcıya gösterilecek açıklama
                    return self._json({"hata": str(e)}, 400)
            if p == "/api/stok/ekle":
                return self._json(plaka_ekle(v))
            if p == "/api/stok/sil":
                yaz(STOK_DOSYA, [s for s in oku(STOK_DOSYA, []) if s["id"] != v["id"]]); return self._json({"ok": True})
            if p == "/api/ayar":
                a = oku(AYAR_DOSYA, {}); a.update(v); yaz(AYAR_DOSYA, a); return self._json(a)
            if p == "/api/gonder":
                b = Durum.baglam
                if not b or b.sade or Durum.ork.durum != "hazir":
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
                if v.get("is") and v["is"] != Durum.is_id:
                    return self._json({"hata": "Bu arada başka bir iş hazırlandı. \"Final çizimi hazırla\"ya yeniden basın"}, 409)
                if not Durum.son_girdi:
                    return self._json({"hata": "Onaylanacak iş yok"}, 400)
                return self._json({"is": is_baslat(Durum.son_girdi, onayli=True)})
        except Exception as e:
            return self._json({"hata": f"{type(e).__name__}: {e}"}, 400)
        self._json({"hata": "bulunamadı"}, 404)


class Sunucu(ThreadingHTTPServer):
    gelen = set()
    anahtar = None               # yalnız ağa açıkken

    def verify_request(self, request, client_address):
        """Ağdan ilk kez bağlanan cihazı yazar: telefon buraya ulaşıyor mu, görülsün."""
        ip = client_address[0]
        if ip != "127.0.0.1" and ip not in self.gelen:
            self.gelen.add(ip); print("Ağdan bağlanan cihaz:", ip, flush=True)
        return True


def baslat(port=0, ag=False):
    srv = Sunucu(("0.0.0.0" if ag else "127.0.0.1", port), H)
    if ag: srv.anahtar = ag_anahtari()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"
