"""Kesim listesi: her parça ayrı ayrı, ölçülü, işaretli. Mimarın DWG'sindeki üçüncü bölüm.

Ölçülü planın sağına yazılır; parçalar plakaya dizilmeden önceki duruşundadır (alt kenar altta)."""
from __future__ import annotations
import math
from . import parca as P

ARA, SATIR = 260.0, 7000.0               # parçalar arası boşluk, bir satırın en çok eni (mm)


def _olcu(msp, a, b, uzak):
    if math.dist(a, b) < 12: return
    msp.add_aligned_dim(p1=a, p2=b, distance=uzak, dimstyle="EZDXF", dxfattribs={"layer": "DIMENS"},
                        override={"dimtxt": 32, "dimasz": 18, "dimdec": 0, "dimlfac": 1.0, "dimexe": 10, "dimexo": 8, "dimclrd": 256, "dimclre": 256, "dimclrt": 256}).render()


def parca_ciz(msp, p, dx, dy):
    """Tek parça: kontur, delikler, 45° ve cilalı kenarlar, yazılar, dış ölçüler ve deliklerin yeri."""
    from shapely import affinity
    t = lambda g: affinity.translate(g, dx, dy); g = t(p.outline); x0, y0, x1, y1 = g.bounds
    P.kontur_yaz(msp, g, layer="0")
    for s in p.alin: msp.add_line(*[(c[0] + dx, c[1] + dy) for c in (s.coords[0], s.coords[-1])], dxfattribs={"layer": "45"})
    for y, s in p.yazilar:
        if y.startswith("i"): msp.add_line(*[(c[0] + dx, c[1] + dy) for c in (s.coords[0], s.coords[-1])], dxfattribs={"layer": "APC"})
    P.isaret_yaz(msp, g, [t(s) for s in p.alin], [(y, t(s)) for y, s in p.yazilar], "0")
    k = list(g.exterior.coords)[:-1]; kose = lambda x, y: min(k, key=lambda c: math.dist(c, (x, y)))
    sa, sg, ua, ug = kose(x0, y0), kose(x1, y0), kose(x0, y1), kose(x1, y1)
    _olcu(msp, sa, sg, -70); _olcu(msp, sa, ua, 70)
    if abs(math.dist(sg, ug) - math.dist(sa, ua)) > 0.5: _olcu(msp, sg, ug, -70)
    if abs(math.dist(ua, ug) - math.dist(sa, sg)) > 0.5: _olcu(msp, ua, ug, 70)
    # girinti çıkıntı: üst çizgide basamak yapan kenarlar
    for a, b in zip(k, k[1:] + k[:1]):
        L = math.dist(a, b)
        if L > 30 and not any(math.dist(a, q) < 1 and math.dist(b, r) < 1 for q, r in ((sa, sg), (sg, ug), (ug, ua), (ua, sa), (sg, sa), (ug, sg), (ua, ug), (sa, ua))): _olcu(msp, a, b, -26 if g.exterior.is_ccw else 26)
    for c in p.cutouts:
        c = t(c); P.kontur_yaz(msp, c, layer="0"); a0, b0, a1, b1 = c.bounds; m = (b0 + b1) / 2
        _olcu(msp, (a0, b0 + 12), (a1, b0 + 12), 1); _olcu(msp, (a0 + 12, b0), (a0 + 12, b1), -1); _olcu(msp, (x0, m), (a0, m), 1)
        if (alt := [q for q in g.exterior.coords if q[1] < b0]): _olcu(msp, ((a0 + a1) / 2, min(q[1] for q in alt)), ((a0 + a1) / 2, b0), -1)
    msp.add_text(f"{p.id}  {p.w:.0f}x{p.h:.0f}" + (f"  {p.ad}" if p.ad else ""), height=38, dxfattribs={"layer": "0"}).set_placement((x0, y1 + 105))


def kesim_listesi(msp, parcalar, x0: float, y1: float):
    """Parçaları (x0, y1) sol üst köşesinden başlayarak satır satır dizer. Aynı ölçüdeki şeritler alt alta gelir."""
    msp.add_text("KESİM LİSTESİ", height=70, dxfattribs={"layer": "0"}).set_placement((x0, y1 + 120))
    x, y, satir = x0, y1 - 60, 0.0
    for p in sorted(parcalar, key=lambda p: (min(p.w, p.h) < 100, )):                          # şeritler sonda
        if x > x0 and x + p.w > x0 + SATIR: x, y, satir = x0, y - satir, 0.0
        b = p.outline.bounds; parca_ciz(msp, p, x + 100 - b[0], y - 160 - p.h - b[1])
        x += p.w + ARA + 120; satir = max(satir, p.h + ARA + 160)
