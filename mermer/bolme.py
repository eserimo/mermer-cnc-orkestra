"""Plakadan büyük tezgahı (L, U, uzun düz) ek yerlerinden parçalara böler.

Aday ek çizgileri: içbükey köşelerden (L/U birleşimleri) geçen yatay/dikey çizgiler;
yetmezse uzun düz koşularda ara kesimler. En kısa toplam ek boyunu veren bölme seçilir
(kısa ek = daha az görünen birleşim, daha kolay montaj)."""
from __future__ import annotations
import math
from functools import lru_cache
from shapely.geometry import Polygon, LineString, MultiPolygon
from shapely.ops import split
from shapely import wkt


def sigar(p: Polygon, W: float, H: float) -> bool:
    c = list(p.minimum_rotated_rectangle.exterior.coords)
    a, b = sorted((math.dist(c[0], c[1]), math.dist(c[1], c[2])))
    x0, y0, x1, y1 = p.bounds
    bw, bh = sorted((x1 - x0, y1 - y0))
    kisa, uzun = sorted((W, H))
    return (bw <= kisa and bh <= uzun) or (a <= kisa and b <= uzun)


def _icbukey(p: Polygon):
    pts = list(p.exterior.coords)[:-1]
    n = len(pts)
    ccw = p.exterior.is_ccw
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if (cross < 0) == ccw and abs(cross) > 1e3:
            yield b


def _adaylar(p: Polygon, W: float, H: float):
    x0, y0, x1, y1 = p.bounds
    seen = set()
    for (x, y) in _icbukey(p):
        for c in (("x", round(x, 1)), ("y", round(y, 1))):
            if c not in seen:
                seen.add(c); yield c
    for r in p.interiors:
        bx0, by0, bx1, by1 = Polygon(r).bounds
        for c in (("x", round((bx0 - BOSLUK_PAY - 5) / 10) * 10), ("x", round((bx1 + BOSLUK_PAY + 5) / 10) * 10)):
            if c not in seen:
                seen.add(c); yield c
    mx = max(W, H) - 100
    for eks, a, b in (("x", x0, x1), ("y", y0, y1)):
        L = b - a
        if L > max(W, H):                      # mimar: uzun parça plakanın izin verdiği kadar uzun, ek uca yakın
            for v in (round(b - max(W, H) + 20), round(a + max(W, H) - 20)):
                if (eks, v) not in seen:
                    seen.add((eks, v)); yield (eks, v)
        if L > mx:
            for k in range(1, math.ceil(L / mx) + 1):
                v = round((a + L * k / (math.ceil(L / mx) + 1)) / 10) * 10
                if (eks, v) not in seen:
                    seen.add((eks, v)); yield (eks, v)


BOSLUK_PAY = 100.0   # mm: ek çizgisi eviye/ocak boşluğuna bu kadar yaklaşmaz


def _cizgi(p, eks, v):
    x0, y0, x1, y1 = p.bounds
    return LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])


def _kes(p: Polygon, eks, v):
    x0, y0, x1, y1 = p.bounds
    line = LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])
    parcalar = [g for g in split(p, line).geoms if g.area > 2000]
    # kenar boyunca giden (kenarla çakışan) kısım ek değildir
    ek = p.intersection(line).difference(p.exterior.buffer(2)).length
    return parcalar, ek


UZUN_ODUL = 1e-5     # mm eşdeğeri / mm²; hep ≥ 0 (arama budaması bozulmasın)
L_CEZA = 1500.0
KUCUK_ALAN, KUCUK_CEZA = 3e5, 400.0   # mm eşdeğeri: mimar köşede L parça kesmez, düz parçalar ister


def _dikdortgenlik(g: Polygon) -> float:
    return g.area / g.minimum_rotated_rectangle.area


def bol(poly: Polygon, W: float, H: float, min_en=150.0, derinlik=4, duz_tercih=False):
    """Döner: (parçalar listesi, toplam ek boyu mm, ek çizgileri).
    duz_tercih: dikdörtgen olmayan (L/U) parçaya ceza verir; mimar düz parça + köşede dik ek kullanır."""
    @lru_cache(maxsize=None)
    def coz(pw: str, d: int):
        p = wkt.loads(pw)
        # gerçek L/U parça (iki uzun kol) cezalı; köşedeki küçük, girintili parça (mimarın 5 köşeli köşe parçası) değil
        ceza = L_CEZA if duz_tercih and _dikdortgenlik(Polygon(p.exterior)) < 0.85 and min(_boyut(p)) > 800 else 0.0
        if duz_tercih and p.area < KUCUK_ALAN:   # mimar 0,3 m²'den küçük tezgah parçası kesmez
            ceza += KUCUK_CEZA
        if duz_tercih and sigar(p, W, H):   # kısa parça cezası: eşitlikte uzun parça + uca yakın ek (mimar tercihi)
            ceza += UZUN_ODUL * (max(W, H) ** 2 - max(_boyut(p)) ** 2)
        if sigar(p, W, H) and (ceza == 0 or d == 0):
            return ceza, (pw,), ()
        if d == 0:
            return math.inf, (pw,), ()
        en_iyi = (ceza, (pw,), ()) if sigar(p, W, H) else (math.inf, (pw,), ())
        for eks, v in _adaylar(p, W, H):
            parcalar, ek = _kes(p, eks, v)
            if len(parcalar) < 2 or ek >= en_iyi[0]:
                continue
            if p.interiors and min(Polygon(r).distance(_cizgi(p, eks, v)) for r in p.interiors) < BOSLUK_PAY:
                continue
            # şerit gibi ince parça bırakma
            if any(min(_boyut(g)) < min_en for g in parcalar):
                continue
            top, ps, cz = ek, (), ((eks, v, ek),)
            for g in parcalar:
                c, gp, gc = coz(wkt.dumps(g, rounding_precision=2), d - 1)
                top += c; ps += gp; cz += gc
                if top >= en_iyi[0]:
                    break
            if top < en_iyi[0]:
                en_iyi = (top, ps, cz)
        return en_iyi
    maliyet, parcalar, cizgiler = coz(wkt.dumps(poly, rounding_precision=2), derinlik)
    if math.isinf(maliyet):
        raise ValueError("Tezgah plakaya sığacak şekilde bölünemedi (plaka küçük ya da şekil çok karmaşık)")
    return [wkt.loads(p) for p in parcalar], maliyet, list(cizgiler)


def _boyut(g: Polygon):
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    return sorted((math.dist(c[0], c[1]), math.dist(c[1], c[2])))
