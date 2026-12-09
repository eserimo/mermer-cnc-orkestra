"""Leica 3D Disto ham ölçüsü (2D DXF) okuyucu.

Disto, tezgah şablonunu nokta nokta ölçüp ardışık çizgilerle verir. Birim çoğu zaman metredir.
Bu modül: birimi bulur, konturu (gerekirse) kapatır, nokta numaralarını korur ve
ölçü kalitesi bulgularını (açık kontur, sivri köşe, ince boğaz) çıkarır."""
from __future__ import annotations
import math
from dataclasses import dataclass, field
import ezdxf
from shapely.geometry import Polygon, Point
from shapely.validation import make_valid


@dataclass
class LeicaOlcu:
    kontur: Polygon                      # mm, kapalı
    noktalar: list[tuple]                # mm, ölçüm sırasıyla
    numaralar: list[str]                 # Disto nokta numaraları
    acik_bosluk: float = 0.0             # son-ilk nokta arası (mm), 0 = kapalı ölçülmüş
    olcek: float = 1000.0
    bulgular: list[tuple] = field(default_factory=list)   # (seviye, mesaj)
    tezgahlar: list = field(default_factory=list)         # mimar kurallarıyla ayrılmış tezgah konturları
    referanslar: list = field(default_factory=list)       # kenar sayılmayan işaret noktaları
    gecisler: list = field(default_factory=list)          # (nokta i, nokta j, uzunluk) tezgahlar arası geçiş
    bosluklar: list = field(default_factory=list)         # eviye/ocak kesimleri (Polygon, tanım)
    ham: list = field(default_factory=list)               # tezgah başına (noktalar, numaralar) referanssız ham ölçü
    kenarlar: list = field(default_factory=list)          # tezgah başına kenar türleri ('alin' / 'duvar')
    ayar: dict = field(default_factory=dict)
    teta: float = 0.0                                     # ölçünün ana eksen açısı (derece)


def leica_mi(path: str) -> bool:
    doc = ezdxf.readfile(path)
    return any(l.dxf.name.lower().startswith("leica_3ddisto") for l in doc.layers)


def ham_leica_mi(path: str) -> bool:
    """Ham Disto ölçüsü: Leica katmanları var ve çizgilerin hepsi Leica katmanında (mimar çizimi değil)."""
    doc = ezdxf.readfile(path)
    if not any(l.dxf.name.lower().startswith("leica_3ddisto") for l in doc.layers):
        return False
    cizgi = [e for e in doc.modelspace() if e.dxftype() in ("LINE", "LWPOLYLINE", "ARC", "POLYLINE")]
    return bool(cizgi) and all("leica" in e.dxf.layer.lower() for e in cizgi)


def oku(path: str) -> LeicaOlcu:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    cizgiler = [e for e in msp if e.dxftype() == "LINE" and "2d" in e.dxf.layer.lower()]
    if not cizgiler:
        cizgiler = [e for e in msp if e.dxftype() == "LINE"]
    if not cizgiler:
        raise ValueError("Leica dosyasında çizgi yok")
    # Birim: $INSUNITS yoksa boyutlardan tahmin (tezgah < 100 birim ise metre)
    xs = [v for e in cizgiler for v in (e.dxf.start.x, e.dxf.end.x)]
    ys = [v for e in cizgiler for v in (e.dxf.start.y, e.dxf.end.y)]
    boyut = max(max(xs) - min(xs), max(ys) - min(ys))
    birim = doc.header.get("$INSUNITS", 0)
    olcek = {4: 1.0, 5: 10.0, 6: 1000.0}.get(birim) or (1000.0 if boyut < 100 else 10.0 if boyut < 1000 else 1.0)

    # Çizgileri uç uca zincirle (Disto sırası korunur)
    pts = [(cizgiler[0].dxf.start.x, cizgiler[0].dxf.start.y)]
    for e in cizgiler:
        a, b = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if math.dist(a, pts[-1]) > 1e-6:
            pts.append(a)
        pts.append(b)
    pts = [(x * olcek, y * olcek) for x, y in pts]
    # Nokta numaraları (TEXT, ID katmanı) en yakın noktaya eşlenir
    etiketler = [(e.dxf.text, (e.dxf.insert.x * olcek, e.dxf.insert.y * olcek)) for e in msp
                 if e.dxftype() == "TEXT" and "id" in e.dxf.layer.lower()]
    numara = []
    for i, p in enumerate(pts):
        yakin = min(etiketler, key=lambda t: math.dist(t[1], p), default=None)
        numara.append(yakin[0] if yakin and math.dist(yakin[1], p) < 5 else str(i + 1))

    bulgular = []
    bosluk = math.dist(pts[0], pts[-1])
    if bosluk < 2:
        pts = pts[:-1]; numara = numara[:-1]; bosluk = 0.0
    tezgahlar, referanslar, gecisler, ham = _mimar_kurallari(pts, numara, bulgular, bosluk)
    from shapely.ops import unary_union
    from shapely.geometry.polygon import orient
    tezgahlar = [orient(t) for t in tezgahlar]
    kontur = unary_union(tezgahlar) if len(tezgahlar) > 1 else tezgahlar[0]
    from . import leica_kural as K
    return LeicaOlcu(kontur, pts, numara, bosluk, olcek, bulgular, tezgahlar, referanslar, gecisler, ham=ham,
                     teta=K.baskin_aci(pts))


def _mimar_kurallari(pts, numara, bulgular, bosluk):
    from shapely import affinity
    from . import leica_kural as K
    runs, gecisler = K.tezgahlara_ayir(pts)
    gecisler = [(numara[i], numara[j], e) for i, j, e in gecisler]
    for a, b_, e in gecisler:
        bulgular.append(("uyari", f"Nokta {a}→{b_} arası {e:.0f} mm çizgi tezgah kenarı değil, geçiş sayıldı "
                                  f"(ölçü {len(runs)} ayrı tezgaha ayrıldı)"))
    teta = K.baskin_aci(pts)
    tezgahlar, referanslar, ham = [], [], []
    for k, run in enumerate(runs, 1):
        P = [pts[i] for i in run]; N = [numara[i] for i in run]
        kap = math.dist(P[0], P[-1])
        olculmus = bosluk == 0 and run[0] == 0 and run[-1] == len(pts) - 1   # kapanış çizgisi ölçüde var
        if kap > 2 and not olculmus:
            sev = "kritik" if len(runs) == 1 and kap > 300 else "uyari"
            bulgular.append((sev, f"Tezgah {k}: nokta {N[-1]}–{N[0]} arası {kap:.0f} mm ölçülmemiş; düz kenarla kapatıldı, teyit edin"))
        P, N, refs = K.referanslari_ayikla(P, N)
        ham.append((P, N))
        for r in refs:
            r["tezgah"] = k - 1
            bulgular.append(("bilgi", f"Nokta {r['no']}: düz kenarda {r['derinlik']} mm tek nokta girinti — kenar değil, "
                                      f"referans işareti sayıldı (eviye/dolap ekseni olabilir)"))
        referanslar += refs
        dondur = [affinity.rotate(Point(p), -teta, origin=(0, 0)).coords[0] for p in P]
        poly = affinity.rotate(K.diklestir(dondur), teta, origin=(0, 0))
        tezgahlar.append(poly)
        _kalite(poly, P, N, k if len(runs) > 1 else None, bulgular)
    return tezgahlar, referanslar, gecisler, ham


def kenarlari_uygula(L: LeicaOlcu, metin: str) -> list[tuple]:
    """Ölçü notundaki alın kenarlarına göre payları uygular (alın dışa, duvar içe)."""
    from . import leica_kural as K
    from shapely.ops import unary_union
    ay = K.not_ayarlari(metin); L.ayar = ay
    bul = []
    if ay["alin_kenar"] is None:
        bul.append(("uyari", "Notta alın kenarları yok (ör. 'alın kenarları: 23-26, 1-2'); tüm kenarlar duvar kabul edildi, "
                             "ön taşma ve alın parçaları eklenmedi"))
    L.kenarlar = []
    for k, (t, (P, N)) in enumerate(zip(L.tezgahlar, L.ham)):
        tur = K.kenar_turleri(t, P, N, ay["alin_kenar"])
        yeni = K.kenar_otele(t, tur, ay["on_tasma"])
        L.tezgahlar[k] = yeni
        pts = list(yeni.exterior.coords)[:-1]
        L.kenarlar.append([(a, b, tr) for a, b, tr in zip(pts, pts[1:] + pts[:1], tur)])
    n_alin = sum(e[2] == "alin" for tt in L.kenarlar for e in tt)
    if ay["alin_kenar"] is not None:
        bul.append(("bilgi", f"{n_alin} alın kenarı {ay['on_tasma']:g} mm dışa taşırıldı, duvar kenarları montaj payı "
                             f"(2–5 mm) kadar içeri çekildi"))
    L.kontur = unary_union(L.tezgahlar) if len(L.tezgahlar) > 1 else L.tezgahlar[0]
    L.bulgular += bul
    return bul


def aksesuarlar(L: LeicaOlcu, max_boy: float):
    """Alın şeritleri (alın kenarları) ve arka çıtalar (duvar kenarları): [(tip, uzunluk, en, açıklama)]."""
    out = []
    ay = L.ayar or {}
    for k, kenarlar in enumerate(L.kenarlar, 1):
        for i, (a, b, tur) in enumerate(kenarlar):
            u = math.dist(a, b)
            if tur == "alin":
                en, tip, ad = ay.get("alin_mm", 40) + ay.get("gonye_payi", 2), "alin", "alın (45° gönye)"
            elif ay.get("cita_mm", 40) and u >= 200:
                en, tip, ad = ay.get("cita_mm", 40), "supurgelik", "arka çıta"
            else:
                continue
            adet = max(1, math.ceil(u / max_boy))
            for j in range(adet):
                out.append((tip, u / adet, en, f"Tezgah {k} kenar {i + 1} {ad}" + (f" {j + 1}/{adet}" if adet > 1 else "")))
    return out


def _kalite(poly, pts, numara, k, bulgular):
    on = f"Tezgah {k}, " if k else ""
    # Sivri köşeler (iç açı < 25°): kırılma riski
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1, v2 = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 < 1 or l2 < 1:
            continue
        aci = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))))
        ic = aci if poly.buffer(0.5).contains(Point(b[0] + (v1[0] / l1 + v2[0] / l2) * 2, b[1] + (v1[1] / l1 + v2[1] / l2) * 2)) else 360 - aci
        if ic < 25:
            bulgular.append(("kritik", f"{on}Nokta {numara[i]}: {ic:.0f}° sivri köşe — taş bu uçta kırılır (ölçü hatası ya da yanlış kapatma olabilir)"))

    # İnce boğazlar: 100 mm'den dar bölgeler
    ince = poly.difference(poly.buffer(-50, join_style=2).buffer(50, join_style=2))
    for g in getattr(ince, "geoms", [ince]):
        if g.area > 20000:
            c = g.centroid
            yakin = min(range(n), key=lambda i: math.dist(pts[i], (c.x, c.y)))
            bulgular.append(("kritik", f"{on}Nokta {numara[yakin]} çevresi: {g.area / 1e4:.0f} cm² alan 100 mm'den ince — kesilemez/kırılır"))


def bosluklari_yerlestir(L: LeicaOlcu, metin: str) -> list[tuple]:
    """Ölçü notundaki eviye/ocak tanımlarını referans noktası çiftlerine sırayla yerleştirir."""
    from . import leica_kural as K
    bul = []
    tanimlar = K.not_bosluklari(metin)
    yuvalar = []
    for k, t in enumerate(L.tezgahlar):
        for y in K.referans_yuvalari([r for r in L.referanslar if r["tezgah"] == k], t):
            y["tezgah"] = k; yuvalar.append(y)
    for y, t in zip(yuvalar, tanimlar):
        if not t["w"]:
            bul.append(("uyari", f"{t['tur'].capitalize()} '{t['ad']}' ölçüsü bilinmiyor; nokta {y['refler'][0]}–{y['refler'][1]} arası boş bırakıldı"))
            continue
        tez = L.tezgahlar[y["tezgah"]]
        g = K.yuvarlak_dikdortgen(*y["merkez"], t["w"], t["h"], min(t["r"], t["h"] / 2 - 1), y["aci"])
        if not tez.buffer(-40).contains(g):
            bul.append(("kritik", f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} nokta {y['refler'][0]}–{y['refler'][1]} arasına sığmıyor (kenara 40 mm'den yakın)"))
            continue
        L.tezgahlar[y["tezgah"]] = tez.difference(g)
        L.bosluklar.append((g, t))
        bul.append(("bilgi", f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} R{t['r']:g}: nokta {y['refler'][0]}–{y['refler'][1]} işaretlerinin ortasına yerleştirildi"))
    for y in yuvalar[len(tanimlar):]:
        bul.append(("uyari", f"Nokta {y['refler'][0]}–{y['refler'][1]} arası {y['genislik']:.0f} mm işaretlenmiş ama notta eviye/ocak yok — boşluk açılmadı"))
    for t in tanimlar[len(yuvalar):]:
        bul.append(("kritik", f"Notta {t['tur']} var ama ölçüde yeri işaretlenmemiş — yerini teyit edin"))
    from shapely.ops import unary_union
    L.kontur = unary_union(L.tezgahlar) if len(L.tezgahlar) > 1 else L.tezgahlar[0]
    L.bulgular += bul
    return bul


def tasarla(L: LeicaOlcu, W: float, H: float):
    """Her tezgahı plakaya sığacak şekilde böler. Döner: (parçalar, toplam ek, ek çizgisi parçaları)."""
    from .bolme import bol
    from .leica_kural import baskin_aci
    from shapely.geometry import LineString
    from shapely import affinity
    parcalar, toplam, segler = [], 0.0, []
    for t0 in L.tezgahlar:
        # tezgahın kendi ekseninde böl (kenarlar tam yatay/dikey olsun), sonra geri döndür
        teta = L.teta                     # diklik kuralının kullandığı eksen: kenarlar bu çerçevede tam yatay/dikey
        t = affinity.rotate(t0, -teta, origin=(0, 0))
        geri = lambda g: affinity.rotate(g, teta, origin=(0, 0))
        ps, ek, cz = bol(t, W, H, duz_tercih=True)
        parcalar += [geri(p) for p in ps]; toplam += ek
        x0, y0, x1, y1 = t.bounds
        for eks, v, _ in cz:
            ln = LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])
            g = t.intersection(ln).difference(t.exterior.buffer(2))
            segler += [geri(s) for s in getattr(g, "geoms", [g]) if s.length > 1]
    return parcalar, toplam, segler
