"""Mimarın / Leica 3D Disto'nun DXF'ini okuyup parçalara ayırır."""
from __future__ import annotations
import ezdxf
from ezdxf import path as P
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union
from .model import Part, classify

ISARET_KATMANLARI = {"HIDDEN", "DIMENS", "Defpoints"}


def import_dxf(path: str, kalinlik: float = 20.0) -> list[Part]:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    lines = []
    for e in msp:
        if e.dxf.layer in ISARET_KATMANLARI:
            continue
        if e.dxftype() in ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "CIRCLE", "SPLINE", "ELLIPSE"):
            pts = [(v.x, v.y) for v in P.make_path(e).flattening(0.3)]
            if len(pts) >= 2:
                lines.append(LineString(pts))
    faces = [f for f in polygonize(unary_union(lines)) if f.area > 1000]  # < 10 cm² gürültü
    # Bir yüzün boşluğu içinde kalan yüzler = kesim boşlukları (eviye/ocak)
    holes = [Polygon(r) for f in faces for r in f.interiors]
    parts: list[Part] = []
    for f in faces:
        if any(h.buffer(1).contains(f) for h in holes):
            continue
        cut = [Polygon(r) for r in f.interiors]
        outline = Polygon(f.exterior)
        b = outline.bounds
        tip = classify(b[2] - b[0], b[3] - b[1])
        parts.append(Part("", tip, outline, cut, kalinlik))
    # okuma sırası: yukarıdan aşağı, soldan sağa
    parts.sort(key=lambda p: (-round(p.outline.bounds[3], -2), p.outline.bounds[0]))
    sayac: dict[str, int] = {}
    for p in parts:
        sayac[p.tip] = sayac.get(p.tip, 0) + 1
        p.id = f"{p.tip[:3].upper()}-{sayac[p.tip]:02d}"
    return [p.normalized() for p in parts]
