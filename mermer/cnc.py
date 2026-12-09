"""CNC çıktıları: plaka başına katmanlı DXF (CAM yazılımına girdi) + genel ISO G-kodu.

DXF katmanları:
  PLAKA      plaka sınırı          KUSUR     işaretli kusurlar (kesilmez)
  KESIM_DIS  parça dış konturu     KESIM_IC  eviye/ocak boşlukları (router/waterjet)
  ETIKET     parça kodları
G-kodu genel bir şablondur; makinenin (Breton, Intermac, Prussiani, Thibaut...)
post-processor'u ile uyarlanmalıdır.
"""
from __future__ import annotations
import ezdxf
from .nesting import SlabLayout, placed_geom

RENK = {"PLAKA": 8, "KESIM_DIS": 1, "KESIM_IC": 5, "ETIKET": 3, "KUSUR": 6}


def export_dxf(lay: SlabLayout, path: str):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # mm
    for ad, c in RENK.items():
        doc.layers.add(ad, color=c)
    msp = doc.modelspace()
    s = lay.slab
    msp.add_lwpolyline([(0, 0), (s.w, 0), (s.w, s.h), (0, s.h)], close=True, dxfattribs={"layer": "PLAKA"})
    for k in s.kusurlar:
        x, y, w, h = k
        msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": "KUSUR"})
    for pl in lay.placements:
        out, cuts = placed_geom(pl)
        msp.add_lwpolyline(list(out.exterior.coords), close=True, dxfattribs={"layer": "KESIM_DIS"})
        for c in cuts:
            msp.add_lwpolyline(list(c.exterior.coords), close=True, dxfattribs={"layer": "KESIM_IC"})
        cx, cy = out.centroid.x, out.centroid.y
        hgt = max(15, min(60, min(pl.part.w, pl.part.h) * 0.5))
        msp.add_text(pl.part.id, height=hgt, dxfattribs={"layer": "ETIKET"}).set_placement(
            (cx, cy), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    doc.saveas(path)


def export_gcode(lay: SlabLayout, path: str, kalinlik=20.0, paso=5.0, ilerleme=1500, guvenli_z=30.0):
    L = [f"( MERMER-AI  plaka {lay.slab.id}  {lay.slab.w:.0f}x{lay.slab.h:.0f} mm )",
         "( GENEL SABLON - makinenin post-processor'u ile dogrulayin )",
         "G21 G90 G17", f"G0 Z{guvenli_z:.1f}"]

    def kontur(coords, etiket):
        L.append(f"( {etiket} )")
        x0, y0 = coords[0]
        L.append(f"G0 X{x0:.2f} Y{y0:.2f}")
        z = 0.0
        while z < kalinlik + 1e-6:
            z = min(z + paso, kalinlik + 1)   # 1 mm alt taşma
            L.append(f"G1 Z{-z:.2f} F{ilerleme // 3}")
            for x, y in coords[1:]:
                L.append(f"G1 X{x:.2f} Y{y:.2f} F{ilerleme}")
            if z >= kalinlik + 1: break
        L.append(f"G0 Z{guvenli_z:.1f}")

    # Önce iç boşluklar (parça plakaya bağlıyken), sonra dış konturlar
    for pl in lay.placements:
        for i, c in enumerate(placed_geom(pl)[1]):
            kontur(list(c.exterior.coords), f"{pl.part.id} BOSLUK {i + 1} - G41 ile takim telafisi")
    for pl in lay.placements:
        kontur(list(placed_geom(pl)[0].exterior.coords), f"{pl.part.id} DIS KONTUR - G42")
    L += ["M5", "M30"]
    open(path, "w").write("\n".join(L) + "\n")
