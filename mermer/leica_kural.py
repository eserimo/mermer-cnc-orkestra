"""Mimar kuralları: ham Leica Disto ölçüsünü mimarın yorumladığı gibi tezgah konturlarına çevirir.

İntema Güzelbahçe işinde mimarın DWG'si ile karşılaştırarak çıkarılan kurallar:
 1. Geçiş çizgisi: operatör bir tezgahtan ötekine geçerken Disto o hareketi de çizgi olarak kaydeder.
    Dizi, her biri kendi üzerine kapanan alt döngülere ayrılabiliyorsa bunlar ayrı tezgahlardır.
 2. Referans noktası: düz bir kenarın ortasında tek noktalık V girinti (ör. eviye / dolap ekseni işareti)
    tezgah kenarı değildir; kontur düz çekilir, nokta işaret olarak saklanır.
 3. Diklik: mimar duvardaki küçük sapmaları ve pahları düzeltip köşeleri dik çizer. Kenar, üzerindeki
    gerçek ölçü noktalarının dışa doğru en uçtakine oturur (pah köşesinden türetilen nokta sayılmaz).
 4. Boşluklar: eviye / ocak ölçüsü Leica'da yoktur, ölçü notundan gelir; yeri referans noktalarından alınır.
"""
from __future__ import annotations
import math, re
from shapely.geometry import Polygon, LineString, Point, box
from shapely.validation import make_valid
from shapely import affinity

GECIS_MIN = 600        # mm: bundan kısa çizgi geçiş sayılmaz
REF_MIN_DERIN = 30     # mm
REF_DOGRUSAL = 4.0     # derece
PAH_MAX = 350          # mm: daha kısa eğik kenar pah sayılır
EKSEN_TOL = 12.0       # derece: kenar yatay/dikey sayılır
BIRLES_TOL = 20        # mm: aynı doğrultudaki kenarlar arası fark


def _poly(pts):
    p = Polygon(pts)
    if not p.is_valid:
        g = make_valid(p); p = max(getattr(g, "geoms", [g]), key=lambda q: getattr(q, "area", 0))
    return p


# ── 1. Tezgahlara ayır ──
def tezgahlara_ayir(pts: list[tuple]) -> tuple[list[list[int]], list[tuple]]:
    gecisler = []

    def ayir(idx):
        n = len(idx)
        if n < 8:
            return [idx]
        bosluk = math.dist(pts[idx[-1]], pts[idx[0]])
        en_iyi = None
        for k in range(3, n - 4):
            A, B = idx[:k + 1], idx[k + 1:]
            e = math.dist(pts[idx[k]], pts[idx[k + 1]])
            if e < GECIS_MIN:
                continue
            g1 = math.dist(pts[A[0]], pts[A[-1]]); g2 = math.dist(pts[B[0]], pts[B[-1]])
            if g1 + g2 >= 0.35 * (e + bosluk):
                continue
            pa, pb = _poly([pts[i] for i in A]), _poly([pts[i] for i in B])
            if pa.area < 1.5e5 or pb.area < 1.5e5 or pa.intersection(pb).area > 0.05 * min(pa.area, pb.area):
                continue
            skor = g1 + g2 - e - bosluk
            if en_iyi is None or skor < en_iyi[0]:
                en_iyi = (skor, A, B, (idx[k], idx[k + 1], e))
        if not en_iyi:
            return [idx]
        gecisler.append(en_iyi[3])
        return ayir(en_iyi[1]) + ayir(en_iyi[2])

    return ayir(list(range(len(pts)))), gecisler


# ── 2. Referans noktaları ──
def _aci(u, v):
    a = math.degrees(math.atan2(u[1], u[0]) - math.atan2(v[1], v[0])) % 180
    return min(a, 180 - a)


def referanslari_ayikla(P: list[tuple], N: list[str]):
    P, N = list(P), list(N); refs = []
    degisti = True
    while degisti and len(P) > 4:
        degisti = False
        alan = _poly(P).area
        for i in range(len(P)):
            n = len(P)
            a0, a, b, c, c1 = P[i - 2], P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]
            ac = (c[0] - a[0], c[1] - a[1]); L = math.hypot(*ac)
            if L < 150:
                continue
            derin = abs(ac[0] * (b[1] - a[1]) - ac[1] * (b[0] - a[0])) / L
            if derin < REF_MIN_DERIN or derin > 0.8 * L:
                continue
            dogrusal = _aci((a[0] - a0[0], a[1] - a0[1]), ac) < REF_DOGRUSAL or _aci((c1[0] - c[0], c1[1] - c[1]), ac) < REF_DOGRUSAL
            if not dogrusal:
                continue
            Q = P[:i] + P[i + 1:]
            if _poly(Q).area <= alan:        # yalnız içe girinti (çıkıntı değil)
                continue
            t = ((b[0] - a[0]) * ac[0] + (b[1] - a[1]) * ac[1]) / L ** 2
            refs.append({"no": N[i], "nokta": b, "kenar": (a, c), "ayak": (a[0] + t * ac[0], a[1] + t * ac[1]), "derinlik": round(derin)})
            del P[i]; del N[i]; degisti = True
            break
    return P, N, refs


# ── 3. Diklik ──
def baskin_aci(pts):
    sx = sy = 0.0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        L = math.dist(a, b); t = math.atan2(b[1] - a[1], b[0] - a[0]) * 4
        sx += L * math.cos(t); sy += L * math.sin(t)
    return math.degrees(math.atan2(sy, sx) / 4)


def _sinif(a, b):
    t = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
    if min(t, 180 - t) < EKSEN_TOL: return "H"
    if abs(t - 90) < EKSEN_TOL: return "V"
    return "D"


def _kesisim(p1, p2, q1, q2):
    d = (p2[0] - p1[0]) * (q2[1] - q1[1]) - (p2[1] - p1[1]) * (q2[0] - q1[0])
    if abs(d) < 1e-9:
        return None
    t = ((q1[0] - p1[0]) * (q2[1] - q1[1]) - (q1[1] - p1[1]) * (q2[0] - q1[0])) / d
    return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))


def diklestir(P: list[tuple]) -> Polygon:
    """Eksene hizalı (döndürülmüş) çerçevede çağrılır."""
    if not Polygon(P).exterior.is_ccw:
        P = P[::-1]
    # kısa (< 30 mm) kenarları sil
    P = [p for i, p in enumerate(P) if math.dist(p, P[i - 1]) >= 30] or P
    # pahları köşeye çevir
    sentetik = set()
    degisti = True
    while degisti and len(P) > 4:
        degisti = False
        n = len(P)
        for i in range(n):
            a, b, c, d = P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]
            if _sinif(b, c) == "D" and math.dist(b, c) < PAH_MAX and {_sinif(a, b), _sinif(c, d)} == {"H", "V"}:
                k = _kesisim(a, b, c, d)
                if k:
                    P[i] = k; sentetik.add(k); del P[(i + 1) % n]; degisti = True; break
    # kenarları eksene oturt: kenar, üzerindeki gerçek ölçü noktalarının dışa doğru en uçtakine oturur
    n = len(P); kenar = []
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]; s = _sinif(a, b)
        j = 1 if s == "H" else 0
        olc = [q[j] for q in (a, b) if q not in sentetik] or [(a[j] + b[j]) / 2]
        kenar.append([s, olc, a, b])
    # aynı doğrultuda ardışık, farkı küçük kenarları birleştir
    i = 0
    while i < len(kenar) and len(kenar) > 3:
        e, f = kenar[i], kenar[(i + 1) % len(kenar)]
        if e[0] == f[0] != "D" and abs(sum(e[1]) / len(e[1]) - sum(f[1]) / len(f[1])) < BIRLES_TOL:
            kenar[i] = [e[0], e[1] + f[1], e[2], f[3]]; del kenar[(i + 1) % len(kenar)]
        else:
            i += 1
    for e in kenar:                         # CCW: +x giden yatayın dışı -y (min), +y giden düşeyin dışı +x (max)
        if e[0] == "H":
            e[1] = min(e[1]) if e[3][0] > e[2][0] else max(e[1])
        elif e[0] == "V":
            e[1] = max(e[1]) if e[3][1] > e[2][1] else min(e[1])

    def cizgi(e):
        if e[0] == "H": return (0, e[1]), (1, e[1])
        if e[0] == "V": return (e[1], 0), (e[1], 1)
        return e[2], e[3]
    Q = []
    for i in range(len(kenar)):
        e, f = kenar[i - 1], kenar[i]
        if e[0] == f[0] != "D":              # paralel, kademeli: dik bağlantı
            x = f[2]
            Q += [(x[0], e[1]), (x[0], f[1])] if e[0] == "H" else [(e[1], x[1]), (f[1], x[1])]
            continue
        k = _kesisim(*cizgi(e), *cizgi(f))
        Q.append(k if k else f[2])
    Q = [p for i, p in enumerate(Q) if math.dist(p, Q[i - 1]) > 0.5]
    q = Polygon(Q).simplify(0.5)
    if not q.is_valid or abs(q.area - Polygon(P).area) > 0.15 * Polygon(P).area:
        return _poly(P)
    return q


# ── 4. Boşluklar (eviye / ocak) ──
def not_bosluklari(metin: str):
    """Ölçü notundan sırayla eviye/ocak tanımları: [{'tur','w','h','r','ad'}]."""
    from .katalog import KATALOG
    out = []
    for m in re.finditer(r"(eviye|lavabo|ocak)\s*[:=]?\s*([^\n,;]*)", metin or "", re.I):
        tur, kalan = m.group(1).lower(), m.group(2)
        o = re.search(r"(\d{3,4})\s*[x×*]\s*(\d{3,4})(?:.*?\br\s*(\d+(?:[.,]\d+)?))?", kalan, re.I)
        if o:
            out.append({"tur": tur, "w": float(o.group(1)), "h": float(o.group(2)),
                        "r": float((o.group(3) or "10").replace(",", ".")), "ad": kalan.strip()})
            continue
        anahtar = re.sub(r"[^a-z0-9]+", "_", kalan.lower().replace("ı", "i")).strip("_")
        es = next((k for k in KATALOG if anahtar and (anahtar.startswith(k) or k.startswith(anahtar))), None)
        if es:
            w, h, r = KATALOG[es]; out.append({"tur": tur, "w": w, "h": h, "r": r, "ad": es})
        else:
            out.append({"tur": tur, "w": None, "h": None, "r": 10, "ad": kalan.strip()})
    return out


def yuvarlak_dikdortgen(cx, cy, w, h, r, aci=0.0):
    g = box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r).buffer(r, quad_segs=4) if r > 0 \
        else box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return affinity.rotate(g, aci, origin=(cx, cy))


def referans_yuvalari(refs: list[dict], tezgah: Polygon):
    """Aynı kenardaki ardışık referans çiftleri -> boşluk yuvası (merkez, kenar yönü, genişlik)."""
    yuvalar = []
    kullanilan = set()
    for i, r1 in enumerate(refs):
        for j in range(i + 1, len(refs)):
            r2 = refs[j]
            if i in kullanilan or j in kullanilan:
                continue
            a, b = r1["ayak"], r2["ayak"]
            d = math.dist(a, b)
            ka = r1["kenar"]; yon = math.atan2(ka[1][1] - ka[0][1], ka[1][0] - ka[0][0])
            yon2 = math.atan2(b[1] - a[1], b[0] - a[0])
            if 300 < d < 1500 and _aci((math.cos(yon), math.sin(yon)), (math.cos(yon2), math.sin(yon2))) < 3:
                kullanilan |= {i, j}
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                # kenara dik doğrultuda tezgah derinliği
                nx, ny = -math.sin(yon), math.cos(yon)
                ic = tezgah.intersection(LineString([(mx - nx * 3000, my - ny * 3000), (mx + nx * 3000, my + ny * 3000)]))
                parca = min(getattr(ic, "geoms", [ic]), key=lambda g: g.distance(Point(mx, my)))
                c = parca.centroid
                yuvalar.append({"merkez": (c.x, c.y), "aci": math.degrees(yon) % 180, "genislik": d,
                                "derinlik": parca.length, "refler": (r1["no"], r2["no"])})
    return yuvalar


# ── 5. Kenar türleri ve paylar (iki projeden: İntema + Esma Hanım) ──
# Alınlı (45° gönye, çizimde kırmızı "45" katmanı) ön kenar: ölçünün ON_TASMA mm dışına taşar.
# Duvar kenarı: montaj payı kadar içeri çekilir; payı kenar uzadıkça artar (≈ 2 mm + 1 mm / 1,3 m).
VARSAYILAN_AYAR = {"alin_kenar": None, "alin_mm": 40, "gonye_payi": 2, "cita_mm": 40, "on_tasma": 10, "plaka": None}


def montaj_payi(uzunluk: float) -> float:
    return round(2 + uzunluk / 1300)


def not_ayarlari(metin: str) -> dict:
    ay = dict(VARSAYILAN_AYAR)
    t = (metin or "").lower().translate(str.maketrans("ıçşöüğİ", "icsougi"))
    m = re.search(r"alin\s*kenar\w*\s*[:=]\s*([0-9\-–, ]+)", t)
    if m:
        ciftler = set()
        for parca in re.split(r"[,\s]+", m.group(1).strip()):
            r = re.match(r"(\d+)\s*[-–]\s*(\d+)$", parca)
            if r:
                a, b = int(r.group(1)), int(r.group(2))
                if b > a:                         # 23-26: 23-24, 24-25, 25-26
                    ciftler |= {(str(i), str(i + 1)) for i in range(a, b)}
                else:                             # 6-1: tek kenar (son noktadan ilk noktaya kapanış)
                    ciftler.add((str(a), str(b)))
        ay["alin_kenar"] = {tuple(sorted(c)) for c in ciftler}
    m = re.search(r"alin\s*(?:yuksekli\w*)?\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    if m: ay["alin_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1)
    m = re.search(r"(?:arka\s*)?cita\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    if m: ay["cita_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1)
    if re.search(r"cita\s*yok", t): ay["cita_mm"] = 0
    m = re.search(r"on\s*tasma\s*(\d+)", t)
    if m: ay["on_tasma"] = float(m.group(1))
    m = re.search(r"plaka\s*(\d{3,4})\s*[x×*]\s*(\d{3,4})", t)
    if m: ay["plaka"] = (float(m.group(1)), float(m.group(2)))
    return ay


def kenar_turleri(poly: Polygon, P: list[tuple], N: list[str], alin: set | None):
    """Son konturun her kenarını, üzerine düşen ham ölçü çiftlerine göre 'alin' / 'duvar' sayar."""
    pts = list(poly.exterior.coords)[:-1]
    ciftler = [(P[i], P[(i + 1) % len(P)], tuple(sorted((N[i], N[(i + 1) % len(N)])))) for i in range(len(P))]
    turler = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        L = math.dist(a, b)
        tur = "duvar"
        if alin and L > 1:
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            for p, q, ad in ciftler:
                if ad not in alin:
                    continue
                dp = abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux); dq = abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux)
                tp = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy; tq = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                if dp < 60 and dq < 60 and max(tp, tq) > 0 and min(tp, tq) < L:
                    tur = "alin"; break
        turler.append(tur)
    return turler


def kenar_otele(poly: Polygon, turler: list[str], on_tasma: float) -> Polygon:
    """Alın kenarlarını dışa, duvar kenarlarını içe kaydırır (köşeler yeni çizgilerin kesişimi)."""
    if not poly.exterior.is_ccw:
        raise ValueError("CCW bekleniyor")
    pts = list(poly.exterior.coords)[:-1]; n = len(pts)
    cizgi = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]; L = math.dist(a, b)
        d = on_tasma if turler[i] == "alin" else -montaj_payi(L)
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L          # CCW için dış normal
        cizgi.append(((a[0] + nx * d, a[1] + ny * d), (b[0] + nx * d, b[1] + ny * d)))
    yeni = []
    for i in range(n):
        k = _kesisim(*cizgi[i - 1], *cizgi[i])
        yeni.append(k if k and math.dist(k, pts[i]) < 200 else cizgi[i][0])
    q = Polygon(yeni)
    return q if q.is_valid else poly
