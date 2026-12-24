"""Final kesim çizimi: mimarın teslim ettiği düzende tek DXF.

Mimarın dosyalarındaki gibi parça konturları ve boşluklar "0" katmanında, alınlı (45° gönye) kenarlar
"HIDDEN" katmanında kırmızı yarım daireyle, parça adları yazıyla; plakalar yan yana dizilir."""
from __future__ import annotations
import math
import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely import affinity
from .nesting import placed_geom

YAY_R = 45.5


def _tasi(g, pl, dx):
    if pl.rot:
        g = affinity.translate(affinity.rotate(g, 90, origin=(0, 0)), pl.part.h, 0)
    return affinity.translate(g, pl.x + dx, pl.y)


def final_ciz(layouts, yol: str, baslik: str = "", notlar=()):
    doc = ezdxf.new("R2000", setup=True)
    doc.header["$INSUNITS"] = 4
    doc.encoding = "cp1254"; doc.header["$DWGCODEPAGE"] = "ANSI_1254"      # İ, ş, ğ düzgün görünsün
    doc.layers.add("HIDDEN", color=1); doc.layers.add("PLAKA", color=8); doc.layers.add("YAZI", color=3)
    msp = doc.modelspace(); dx = 0.0
    for l in layouts:
        s = l.slab
        msp.add_lwpolyline([(dx, 0), (dx + s.w, 0), (dx + s.w, s.h), (dx, s.h)], close=True, dxfattribs={"layer": "PLAKA"})
        msp.add_text(f"{s.id}  {s.w:.0f}x{s.h:.0f}", height=60, dxfattribs={"layer": "YAZI"}).set_placement((dx, s.h + 40))
        for x, y, w, h in s.kusurlar:
            msp.add_lwpolyline([(dx + x, y), (dx + x + w, y), (dx + x + w, y + h), (dx + x, y + h)], close=True, dxfattribs={"layer": "PLAKA"})
        for pl in l.placements:
            out, cuts = placed_geom(pl)
            out = affinity.translate(out, dx, 0)
            msp.add_lwpolyline(list(out.exterior.coords)[:-1], close=True, dxfattribs={"layer": "0"})
            for c in cuts:
                msp.add_lwpolyline(list(affinity.translate(c, dx, 0).exterior.coords)[:-1], close=True, dxfattribs={"layer": "0"})
            for tur, g in pl.part.bekleyen:                          # kesim ölçüsü bilinmeyen eviye/ocak: dolabın yeri kesik çizgi
                g = _tasi(g, pl, dx); q = list(g.exterior.coords)[:-1]
                msp.add_lwpolyline(q, close=True, dxfattribs={"layer": "HIDDEN", "linetype": "DASHED", "ltscale": 40})
                x0, y0, x1, y1 = out.bounds; dik = (y1 - y0) > (x1 - x0)
                msp.add_text(f"{'EVİYE' if tur == 'eviye' else 'OCAK'} KESİMİ BEKLİYOR", height=28, rotation=90 if dik else 0, dxfattribs={"layer": "HIDDEN"}).set_placement(
                    (g.centroid.x + (110 if dik else 0), g.centroid.y - (0 if dik else 110)), align=TextEntityAlignment.MIDDLE_CENTER)
            for a in pl.part.alin:
                g = _tasi(a, pl, dx); (x0, y0), (x1, y1) = g.coords[0], g.coords[-1]
                m = ((x0 + x1) / 2, (y0 + y1) / 2); L = math.dist((x0, y0), (x1, y1)) or 1
                n = (-(y1 - y0) / L, (x1 - x0) / L)                  # parçanın içine bakan yarım daire
                from shapely.geometry import Point
                if not out.contains(Point(m[0] + n[0] * 3, m[1] + n[1] * 3)):
                    n = (-n[0], -n[1])
                t = math.degrees(math.atan2(n[1], n[0]))
                msp.add_arc(m, min(YAY_R, L / 2), t - 90, t + 90, dxfattribs={"layer": "HIDDEN"})
            c = out.representative_point(); kisa = min(pl.part.w, pl.part.h)
            x0, y0, x1, y1 = out.bounds
            msp.add_text(f"{pl.part.id} {pl.part.w:.0f}x{pl.part.h:.0f}", height=max(12, min(45, kisa * 0.4)),
                         rotation=90 if (y1 - y0) > (x1 - x0) else 0, dxfattribs={"layer": "YAZI"}).set_placement(
                (c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER)
        dx += s.w + 500
    for i, t in enumerate(([baslik] if baslik else []) + list(notlar)):
        msp.add_text(t, height=60, dxfattribs={"layer": "YAZI"}).set_placement((0, -120 - i * 90))
    doc.saveas(yol)
