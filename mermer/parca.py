"""Parça kenarları: cila, 45° ve yazı yerleri, yuvarlatılmış iç köşe, nota yazılan serbest parça.

Mimarın kesim listesindeki işaretler: 'alt' tezgaha oturan kenar, 'i' cilalı kenar (yanındaki sayı cilalı boy, cm),
kırmızı yarım daire 45° gönyeli kenar."""
from __future__ import annotations
import math
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

YANLAR = ("alt", "ust", "sol", "sag")
YAN_AD = {"alt": "alt", "ust": "üst", "sol": "sol", "sag": "sağ", "kertik": "kertik"}


def _taban(poly) -> dict:
    """Parçanın dört yanının doğrusu. Üst kenar eğik olabilir (iki ucu farklı yükseklikte panel, yamuk söve)."""
    x0, y0, x1, y1 = poly.bounds; c = list(poly.exterior.coords)
    ucu = lambda x: max((q[1] for q in c if abs(q[0] - x) < 0.6), default=y1)
    return {"alt": ((x0, y0), (x1, y0)), "ust": ((x0, ucu(x0)), (x1, ucu(x1))), "sol": ((x0, y0), (x0, y1)), "sag": ((x1, y0), (x1, y1))}


def _birlestir(l: list) -> list:
    if not l: return []
    g = linemerge(l) if len(l) > 1 else l[0]
    return [LineString([s.coords[0], s.coords[-1]]) if s.length - math.dist(s.coords[0], s.coords[-1]) < 0.01 else s for s in getattr(g, "geoms", [g])]


def yan_kenarlari(poly, yan: str, taban=None) -> list:
    """Parçanın bir yanındaki kenarlar (LineString). 'kertik': dört yanın dışında kalan, içeri giren kenarlar."""
    taban = taban or _taban(poly); c = list(poly.exterior.coords); out = []
    def uzerinde(a, b, y):
        l = LineString(taban[y]); return l.distance(Point(a)) < 0.6 and l.distance(Point(b)) < 0.6
    for a, b in zip(c, c[1:]):
        if math.dist(a, b) < 0.01: continue
        if (not any(uzerinde(a, b, y) for y in YANLAR)) if yan == "kertik" else uzerinde(a, b, yan):
            out.append(LineString([a, b]))
    if yan != "kertik": return _birlestir(out)
    ayri = []                                                  # oyuğun her kenarı ayrı işaretlenir; yalnız aynı doğrudakiler birleşir
    for s in out:
        if ayri and math.dist(ayri[-1].coords[-1], s.coords[0]) < 0.01 and LineString([ayri[-1].coords[0], s.coords[-1]]).distance(Point(s.coords[0])) < 0.05: ayri[-1] = LineString([ayri[-1].coords[0], s.coords[-1]])
        else: ayri.append(s)
    return ayri


def cila_kenarlari(poly, spec: dict, taban=None) -> list:
    """spec: {yan: (cilalı boy ya da None, 'soldan' / 'sagdan')}. Yan kenarda boy üstten aşağı ölçülür.
    Döner: [(çizimdeki yazı, kenar)]."""
    x0, y0, x1, y1 = poly.bounds; out = []
    for yan, (boy, nereden) in spec.items():
        yan = "ust" if yan == "ust_sag" else yan
        for s in yan_kenarlari(poly, yan, taban):
            if boy and yan != "kertik":
                if yan in ("sol", "sag"):
                    u = max(q[1] for q in s.coords); s = s.intersection(box(x0 - 1, u - boy, x1 + 1, u + 1))
                else: s = s.intersection(box(x0 - 1, y0 - 1, x0 + boy, y1 + 1) if nereden != "sagdan" else box(x1 - boy, y0 - 1, x1 + 1, y1 + 1))
                if s.is_empty or s.geom_type != "LineString": continue
            out.append((f"i{boy / 10:g}" if boy else "i", s))
    return out


def cila_yazisi(spec: dict) -> str:
    """Parça tablosundaki açıklama."""
    ad = []
    for yan in ("sol", "sag", "ust", "ust_sag", "alt", "kertik"):
        if yan not in spec: continue
        boy, nereden = spec[yan]; yan = "ust" if yan == "ust_sag" else yan
        ad.append("kertik kenarları" if yan == "kertik" else f"{YAN_AD[yan]} kenar" + (f" {'sağdan' if nereden == 'sagdan' else 'soldan' if yan in ('ust', 'alt') else 'üstten'} {boy:.0f} mm" if boy else ""))
    return "; cila: " + ", ".join(ad) if ad else ""


def ic_kose(poly, r: float):
    """İçeri giren köşeleri r yarıçapla yuvarlatır (taş köşede çatlamasın; mimar R5 bırakıyor)."""
    if not r or r <= 0: return poly
    c = list(poly.exterior.coords)[:-1]; yon = 1 if poly.exterior.is_ccw else -1; out = []; n = len(c)
    for i in range(n):
        a, p, b = c[i - 1], c[i], c[(i + 1) % n]; la, lb = math.dist(a, p), math.dist(p, b)
        if min(la, lb) < 1e-6: continue
        u, v = ((a[0] - p[0]) / la, (a[1] - p[1]) / la), ((b[0] - p[0]) / lb, (b[1] - p[1]) / lb)
        don = yon * ((-u[0]) * v[1] - (-u[1]) * v[0]); ic = math.acos(max(-1, min(1, u[0] * v[0] + u[1] * v[1])))
        t = r / math.tan(ic / 2) if ic > 0.01 else 1e9
        if don > -0.2 or t > min(la, lb) * 0.45:                 # dışa dönen ya da neredeyse düz köşe; yarıçapa yer yoksa keskin kalır
            out.append(p); continue
        k = (u[0] + v[0], u[1] + v[1]); kl = math.hypot(*k); h = r / math.sin(ic / 2)
        m = (p[0] + k[0] / kl * h, p[1] + k[1] / kl * h); s = math.atan2(p[1] + u[1] * t - m[1], p[0] + u[0] * t - m[0]); e = math.atan2(p[1] + v[1] * t - m[1], p[0] + v[0] * t - m[0])
        d = (e - s + math.pi) % (2 * math.pi) - math.pi
        out += [(m[0] + r * math.cos(s + d * j / 8), m[1] + r * math.sin(s + d * j / 8)) for j in range(9)]
    q = Polygon(out)
    return q if q.is_valid else poly


def yuvarla_delik(poly, r: float):
    """Priz ve pencere deliğinin köşeleri: kesici yarıçapı."""
    x0, y0, x1, y1 = poly.bounds
    if not r or r <= 0 or min(x1 - x0, y1 - y0) <= 2 * r or abs(poly.area - (x1 - x0) * (y1 - y0)) > 1: return poly
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=8)


def serbest_parca(d: dict):
    """Nota yazılan ek parça -> (kontur, delikler, 45° kenarlar, cila [(yazı, kenar)]). Ölçüler parçanın sol alt köşesinden."""
    w, h, h2 = d["w"], d["h"], d.get("h2") or d["h"]; g = Polygon([(0, 0), (w, 0), (w, h2), (0, h)]); taban = _taban(g)
    for tur, yan, dik, kw, kh in d.get("kose") or ():
        if kw >= w or kh >= min(h, h2): raise ValueError(f"Ek parça {w:g}x{h:g}: {tur} {kw:g}x{kh:g} parçadan büyük")
        if tur == "oyuk":                                      # kenarın ortasından: üst / alt kenarda soldan, sol / sağ kenarda alttan ölçülür
            boy, en = (w, kw) if yan in ("ust", "alt") else (h if yan == "sol" else h2, kh)
            if dik < 5 or dik + en > boy - 5: raise ValueError(f"Ek parça {w:g}x{h:g}: oyuk {kw:g}x{kh:g} köşeye taşıyor; köşedeyse 'kertik' yazın")
            if yan == "ust": y = min(h + (h2 - h) * t / w for t in (dik, dik + kw)); k = box(dik, y - kh, dik + kw, max(h, h2) + 5)
            elif yan == "alt": k = box(dik, -5, dik + kw, kh)
            else: k = box(-5, dik, kw, dik + kh) if yan == "sol" else box(w - kw, dik, w + 5, dik + kh)
            g = g.difference(k); continue
        x, y = (0 if yan == "sol" else w), (0 if dik == "alt" else (h if yan == "sol" else h2)); sx, sy = (1 if yan == "sol" else -1), (1 if dik == "alt" else -1)
        o = (x - sx * 5, y - sy * 5); kes = [o, (x + sx * kw, o[1]), (x + sx * kw, y + sy * kh), (o[0], y + sy * kh)] if tur == "kertik" else None
        if tur == "kertik": g = g.difference(Polygon(kes))
        else: g = g.difference(Polygon([(x, y), (x + sx * kw, y), (x, y + sy * kh)]))
    if g.geom_type != "Polygon": raise ValueError(f"Ek parça {w:g}x{h:g}: köşe kesikleri parçayı bölüyor")
    delik = []
    for dw, dh, r, sol, alt in d.get("delik") or ():
        k = yuvarla_delik(box(sol, alt, sol + dw, alt + dh), r)
        if not g.buffer(-5).contains(k): raise ValueError(f"Ek parça {w:g}x{h:g}: {dw:g}x{dh:g} delik parçaya sığmıyor")
        if any(k.distance(q) < 5 for q in delik): raise ValueError(f"Ek parça {w:g}x{h:g}: delikler üst üste geliyor")
        delik.append(k)
    return g, delik, [s for y in d.get("gonye") or () for s in yan_kenarlari(g, y, taban)], cila_kenarlari(g, d.get("cila") or {}, taban)


# ───────────────────────── çizime yazma ─────────────────────────
def yayli_noktalar(halka) -> list:
    """Kapalı halkanın köşeleri: (x, y, bulge). Kırık çizgiyle gelen yuvarlak köşeler gerçek yay olur; makine düz parçacıklarla değil yayla keser."""
    p = [(q[0], q[1]) for q in halka]
    if len(p) > 1 and math.dist(p[0], p[-1]) < 1e-9: p.pop()
    n = len(p)
    if n < 6: return [(x, y, 0.0) for x, y in p]
    def cember(a, b, c):
        d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
        if abs(d) < 1e-9: return None
        A, B, C = (q[0] ** 2 + q[1] ** 2 for q in (a, b, c))
        m = ((A * (b[1] - c[1]) + B * (c[1] - a[1]) + C * (a[1] - b[1])) / d, (A * (c[0] - b[0]) + B * (a[0] - c[0]) + C * (b[0] - a[0])) / d)
        return m, math.dist(m, a)
    def aci(m, a, b):
        return (math.atan2(b[1] - m[1], b[0] - m[0]) - math.atan2(a[1] - m[1], a[0] - m[0]) + math.pi) % (2 * math.pi) - math.pi
    o = (p[0][0], p[0][1]); y = [(a - o[0], b - o[1]) for a, b in p]              # büyük koordinatta hassasiyet kaybolmasın
    def kosu(i):                                                                    # i'den başlayan yayın kaç parça sürdüğü
        k = cember(y[i], y[(i + 1) % n], y[(i + 2) % n])
        if not k or not 0.5 < k[1] < 2000: return 0, None
        m, r = k; adim = aci(m, y[i], y[(i + 1) % n]); j = 0
        if not 0.01 < abs(adim) < 0.53: return 0, None                              # 30°'den büyük dönüş köşedir, yay parçası değil
        while j < n and abs(math.dist(m, y[(i + j + 1) % n]) - r) < 0.01 and abs(aci(m, y[(i + j) % n], y[(i + j + 1) % n]) - adim) < 0.02: j += 1
        return (j, (m, r, adim)) if j >= 3 else (0, None)
    bas = next((i for i in range(n) if kosu(i)[0] and not (kosu(i - 1)[0] > kosu(i)[0])), None)
    if bas is None: return [(x, z, 0.0) for x, z in p]
    out, i = [], 0
    while i < n:
        k = (bas + i) % n; j, c = kosu(k); j = min(j, n - i)
        if j >= 3:
            en = max(1, int(math.radians(170) / abs(c[2])))                         # tek bulge en çok 170° taşısın
            while j > 0:
                a = min(j, en); out.append((*p[k], math.tan(a * c[2] / 4))); k = (k + a) % n; i += a; j -= a
        else: out.append((*p[k], 0.0)); i += 1
    return out


def kontur_yaz(msp, g, **ek):
    """Parça konturu ya da delik: kapalı, gerçek yaylı LWPOLYLINE."""
    return msp.add_lwpolyline(yayli_noktalar((g.exterior if hasattr(g, "exterior") else g).coords), format="xyb", close=True, dxfattribs=ek)


def ice_yon(poly, s):
    """Kenarın ortası ve parçanın içine bakan birim yön."""
    a, b = s.coords[0], s.coords[-1]; L = math.dist(a, b) or 1; m = s.interpolate(0.5, normalized=True); n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
    if not poly.contains(Point(m.x + n[0] * 2, m.y + n[1] * 2)): n = (-n[0], -n[1])
    return (m.x, m.y), n


def isaret_yaz(msp, poly, alin=(), yazilar=(), yazi_kat="YAZI", yari=45.5):
    """45° yarım daireleri ve kenar yazıları ('alt', 'i33.3')."""
    from ezdxf.enums import TextEntityAlignment
    x0, y0, x1, y1 = poly.bounds; dik = y1 - y0 > x1 - x0
    for s in alin:
        m, n = ice_yon(poly, s); t = math.degrees(math.atan2(n[1], n[0])); msp.add_arc(m, min(yari, s.length / 2), t - 90, t + 90, dxfattribs={"layer": "HIDDEN", "color": 1})
    h = max(10, min(40, min(x1 - x0, y1 - y0) * 0.22))
    for t, s in yazilar:
        m, n = ice_yon(poly, s); w = h * 0.72 * max(1, len(t)); yatay = abs(n[0]) * w + abs(n[1]) * h if not dik else abs(n[1]) * w + abs(n[0]) * h; d = yatay / 2 + h * 0.45
        msp.add_text(t, height=h, rotation=90 if dik else 0, dxfattribs={"layer": yazi_kat}).set_placement((m[0] + n[0] * d, m[1] + n[1] * d), align=TextEntityAlignment.MIDDLE_CENTER)
