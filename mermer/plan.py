"""Tezgah plan çizimi (mimarın çizimi yerine): kontur, ek yerleri, parça kodları, kenar ölçüleri,
Disto nokta numaraları. DXF her zaman yazılır; ODA File Converter kuruluysa aynı çizim DWG olarak da yazılır."""
from __future__ import annotations
import math, os
import ezdxf
from shapely.geometry import Polygon
from ezdxf.enums import TextEntityAlignment

ODA_MAC = "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter"


def plan_ciz(kontur, parcalar, ek_cizgileri, noktalar, numaralar, yol_dxf, baslik="", kenarlar=None, ayar=None):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    for ad, renk in (("45", 1), ("CITA", 5), ("BOSLUK", 4), ("KONTUR", 7), ("PARCA", 8), ("EK_YERI", 6), ("OLCU", 3), ("NOKTA", 5), ("ETIKET", 2)):
        doc.layers.add(ad, color=renk)
    msp = doc.modelspace()
    tezgahlar = list(getattr(kontur, "geoms", [kontur]))
    for t in tezgahlar:
        msp.add_lwpolyline(list(t.exterior.coords), close=True, dxfattribs={"layer": "KONTUR", "lineweight": 50})
        for r in t.interiors:
            msp.add_lwpolyline(list(r.coords), close=True, dxfattribs={"layer": "BOSLUK", "lineweight": 50})
            g = Polygon(r); c = g.centroid; w, h = _olcu(g)
            msp.add_text(f"BOŞLUK {w:.0f}x{h:.0f}", height=40, dxfattribs={"layer": "BOSLUK"}).set_placement(
                (c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER)
    # mimarın gösterimi: alınlı (45° gönye) kenar kırmızı "45" katmanında, duvar kenarında arka çıta
    ayar = ayar or {}
    for tt in kenarlar or []:
        for a, b, tur in tt:
            if tur == "alin":
                msp.add_line(a, b, dxfattribs={"layer": "45", "lineweight": 70})
            elif math.dist(a, b) >= 200 and ayar.get("cita_mm"):
                msp.add_line(a, b, dxfattribs={"layer": "CITA", "lineweight": 35})
    if kenarlar:
        x0, y0, x1, y1 = kontur.bounds
        for j, yazi in enumerate((f"KIRMIZI: ALIN {ayar.get('alin_mm', 40) / 10:g} CM (45° GÖNYE), ÖN TAŞMA {ayar.get('on_tasma', 10):g} MM",
                                  f"MAVİ: ARKA ÇITA {ayar.get('cita_mm', 40) / 10:g} CM, DUVARDAN MONTAJ PAYI 2-5 MM")):
            msp.add_text(yazi, height=45, dxfattribs={"layer": "ETIKET"}).set_placement((x0, y0 - 350 - j * 90))
    for i, p in enumerate(parcalar):
        msp.add_lwpolyline(list(p["poly"].exterior.coords), close=True, dxfattribs={"layer": "PARCA"})
        c = p["poly"].representative_point()
        b = p["poly"].bounds
        msp.add_text(f'{p["id"]}  {p["w"]:.0f}x{p["h"]:.0f}', height=55, dxfattribs={"layer": "ETIKET"}).set_placement(
            (c.x, c.y), align=TextEntityAlignment.MIDDLE_CENTER)
    for g in ek_cizgileri:
        (x0, y0), (x1, y1) = list(g.coords)[0], list(g.coords)[-1]
        dik = abs(x1 - x0) < abs(y1 - y0)
        msp.add_line((x0, y0), (x1, y1), dxfattribs={"layer": "EK_YERI", "lineweight": 70})
        msp.add_text(f"EK {g.length:.0f}", height=40, rotation=90 if dik else 0,
                     dxfattribs={"layer": "EK_YERI"}).set_placement(((x0 + x1) / 2 + 30, (y0 + y1) / 2 + 30))
    # kenar ölçüleri (dış tarafa)
    for a, b in ((a, b) for t in tezgahlar for pts in [list(t.exterior.coords)[:-1]] for a, b in zip(pts, pts[1:] + pts[:1])):
        L = math.dist(a, b)
        if L < 150:
            continue
        dim = msp.add_aligned_dim(p1=a, p2=b, distance=120, dimstyle="EZDXF", dxfattribs={"layer": "OLCU"},
                                  override={"dimtxt": 45, "dimasz": 30, "dimdec": 0, "dimlfac": 1.0, "dimexe": 20, "dimexo": 10})
        dim.render()
    for (x, y), n in zip(noktalar, numaralar):
        msp.add_circle((x, y), 12, dxfattribs={"layer": "NOKTA"})
        msp.add_text(n, height=35, dxfattribs={"layer": "NOKTA"}).set_placement((x + 20, y + 20))
    if baslik:
        x0, y0, x1, y1 = kontur.bounds
        msp.add_text(baslik, height=90, dxfattribs={"layer": "ETIKET"}).set_placement((x0, y1 + 400))
    doc.saveas(yol_dxf)
    return doc


def _olcu(g):
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    return sorted((math.dist(c[0], c[1]), math.dist(c[1], c[2])), reverse=True)


def _cizgi(kontur, eks, v):
    from shapely.geometry import LineString
    x0, y0, x1, y1 = kontur.bounds
    return LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])


def dwg_yaz(dxf_yolu: str) -> str | None:
    """ODA File Converter varsa DXF'i DWG'ye çevirir; yoksa None."""
    from ezdxf.addons import odafc
    if os.path.exists(ODA_MAC):
        ezdxf.options.set("odafc-addon", "unix_exec_path", ODA_MAC)
    if not odafc.is_installed():
        return None
    dwg = os.path.splitext(dxf_yolu)[0] + ".dwg"
    odafc.export_dwg(ezdxf.readfile(dxf_yolu), dwg, version="R2018", replace=True)
    return dwg
