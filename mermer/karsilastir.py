"""Doğrulama: sistemin Leica ölçüsünden ürettiği tezgahı mimarın DWG'siyle (cevap anahtarı) karşılaştırır.

Mimar DWG'sinde Leica katmanları (nokta + numara) aynen durur. Aynı numaralı noktalar eşleştirilip
katı dönüşüm (döndürme + öteleme, Kabsch) bulunur; böylece iki çizim milimetre hassasiyetinde üst üste gelir.
Sonra mimarın Leica bölgesindeki tezgah yüzeyleri ile bizim parçalar karşılaştırılır.
"""
from __future__ import annotations
import math
import numpy as np
import ezdxf
from ezdxf import path as ep
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union
from shapely import affinity

ATLA = {"DIMENS", "Defpoints", "HIDDEN"}


def _numarali_noktalar(msp, olcek=1.0):
    P = {}
    for t in msp.query("TEXT"):
        if "LEICA" in t.dxf.layer.upper() and t.dxf.text.strip().isdigit():
            P[int(t.dxf.text)] = (t.dxf.insert.x * olcek, t.dxf.insert.y * olcek)
    return P


def kabsch(A: dict, B: dict):
    """A noktalarını B'ye taşıyan (R, t). Ortak numaralar kullanılır."""
    ort = sorted(set(A) & set(B))
    a = np.array([A[k] for k in ort]); b = np.array([B[k] for k in ort])
    ca, cb = a.mean(0), b.mean(0)
    U, _, Vt = np.linalg.svd((a - ca).T @ (b - cb))
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1, d]) @ U.T
    t = cb - R @ ca
    hata = np.linalg.norm((a @ R.T + t) - b, axis=1)
    return R, t, ort, float(hata.max())


def donustur(g, R, t):
    return affinity.affine_transform(g, [R[0, 0], R[0, 1], R[1, 0], R[1, 1], t[0], t[1]])


def mimar_yuzeyleri(dxf_yolu: str, pay=150):
    """Mimar çizimindeki, Leica noktalarının kapsadığı bölgedeki kapalı yüzeyler (tezgah parçaları)."""
    doc = ezdxf.readfile(dxf_yolu); msp = doc.modelspace()
    P = _numarali_noktalar(msp)
    if P:
        xs = [p[0] for p in P.values()]; ys = [p[1] for p in P.values()]
    else:                                   # numarasız Leica katmanı: çizgilerin kapsamı
        L2 = [e for e in msp if e.dxftype() == "LINE" and "LEICA" in e.dxf.layer.upper()]
        xs = [v for e in L2 for v in (e.dxf.start.x, e.dxf.end.x)]; ys = [v for e in L2 for v in (e.dxf.start.y, e.dxf.end.y)]
    B = box(min(xs) - pay, min(ys) - pay, max(xs) + pay, max(ys) + pay)
    ls = []
    for e in msp:
        if e.dxftype() not in ("LINE", "LWPOLYLINE", "ARC", "POLYLINE") or e.dxf.layer in ATLA:
            continue
        if "LEICA" in e.dxf.layer.upper():
            continue
        try:
            v = [(q.x, q.y) for q in ep.make_path(e).flattening(2)]
        except Exception:
            continue
        if len(v) > 1 and LineString(v).intersects(B):
            ls.append(LineString(v))
    yuz = [g for g in polygonize(unary_union(ls)) if g.area > 2e4 and B.contains(g.representative_point())]
    # Leica noktasına yakın olmayan yüzeyler (başlık, kesit, plaka çizimi) elenir
    from shapely.geometry import Point
    if P:
        yuz = [g for g in yuz if any(g.buffer(60).contains(Point(p)) for p in P.values())]
    birlesik = unary_union([g.buffer(2) for g in yuz]).buffer(-2)
    # eviye/ocak: yay ya da çok köşeli kapalı polyline'lar tezgahın içindeyse boşluktur
    bosluk = []
    for e in msp.query("LWPOLYLINE"):
        if not e.closed or e.dxf.layer in ATLA or "LEICA" in e.dxf.layer.upper():
            continue
        v = [(q.x, q.y) for q in ep.make_path(e).flattening(2)]
        if len(v) < 8:
            continue
        g = Polygon(v)
        if g.is_valid and 5e4 < g.area < 8e5 and birlesik.buffer(-5).contains(g):
            bosluk.append(g)
    if bosluk:
        birlesik = birlesik.difference(unary_union(bosluk))
    tezgahlar = list(getattr(birlesik, "geoms", [birlesik]))
    if not bosluk:
        bosluk = [Polygon(r) for t in tezgahlar for r in t.interiors if 5e4 < Polygon(r).area < 8e5]
    return P, sorted(tezgahlar, key=lambda g: -g.area), bosluk


def olcu(p):
    c = list(p.minimum_rotated_rectangle.exterior.coords)
    a, b = sorted((math.dist(c[0], c[1]), math.dist(c[1], c[2])), reverse=True)
    return round(a), round(b)


def karsilastir(leica_dxf: str, mimar_dxf: str, bizim_parcalar: list[Polygon], bizim_noktalar: dict):
    Pm, tezgahlar, m_bosluk = mimar_yuzeyleri(mimar_dxf)
    if len(set(Pm) & set(bizim_noktalar)) >= 3:
        R, t, ort, hata = kabsch(bizim_noktalar, Pm)
    else:                                   # aynı koordinat sistemi (Leica çizgileri mimar dosyasından)
        R, t, ort, hata = np.eye(2), np.zeros(2), [], 0.0
    bp = [donustur(p, R, t) for p in bizim_parcalar]
    dolu = lambda g: unary_union([Polygon(q.exterior) for q in getattr(g, "geoms", [g])])
    biz_tum = unary_union(bp)
    # yalnız bizim tezgahlara değen mimar yüzeyleri (mimar çiziminde başka işler de olabilir)
    tezgahlar = [g for g in tezgahlar if g.intersection(biz_tum.buffer(50)).area > 0.2 * g.area]
    biz = dolu(biz_tum); mim = dolu(unary_union(tezgahlar))
    yalniz_biz = biz.difference(mim); yalniz_mim = mim.difference(biz)
    rapor = {
        "hizalama": {"ortak_nokta": len(ort), "max_hata_mm": round(hata, 1)},
        "mimar_tezgah_sayisi": len(tezgahlar),
        "bizim_parca_sayisi": len(bp),
        "mimar_tezgahlar": [{"olcu": olcu(g), "alan_m2": round(g.area / 1e6, 3)} for g in tezgahlar],
        "bizim_parcalar": [{"olcu": olcu(g), "alan_m2": round(g.area / 1e6, 3)} for g in bp],
        "alan": {"bizim_m2": round(biz.area / 1e6, 3), "mimar_m2": round(mim.area / 1e6, 3),
                 "ortusme_yuzde": round(100 * biz.intersection(mim).area / biz.union(mim).area, 1),
                 "yalniz_bizde_m2": round(yalniz_biz.area / 1e6, 3),
                 "yalniz_mimarda_m2": round(yalniz_mim.area / 1e6, 3)},
        "bosluk": {"mimar": [olcu(g) for g in m_bosluk if mim.contains(g.centroid)],
                   "bizim": [olcu(Polygon(r)) for p in bp for r in p.interiors],
                   "merkez_farki_mm": [round(min(Polygon(r).centroid.distance(g.centroid) for p in bp for r in p.interiors), 1)
                                       for g in m_bosluk if mim.contains(g.centroid)] if any(p.interiors for p in bp) else None},
        "hausdorff_mm": round(biz.boundary.hausdorff_distance(mim.boundary), 0),
    }
    return rapor, {"biz": bp, "mimar": [g for g in tezgahlar], "yalniz_biz": yalniz_biz, "yalniz_mim": yalniz_mim,
                   "noktalar": Pm}


def cizim(geo, yol, baslik=""):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(11, 9))
    def ciz(g, **kw):
        for q in getattr(g, "geoms", [g]):
            if q.is_empty or q.geom_type != "Polygon":
                continue
            x, y = q.exterior.xy; ax.fill(x, y, **kw)
            for r in q.interiors:
                x, y = r.xy; ax.plot(x, y, color=kw.get("ec", "k"), lw=kw.get("lw", 1), ls=kw.get("ls", "-"))
    for g in geo["mimar"]:
        ciz(g, fc="#2e7d3233", ec="#2e7d32", lw=2)
    for g in geo["biz"]:
        ciz(g, fc="none", ec="#c62828", lw=1.4, ls="--")
    ciz(geo["yalniz_biz"], fc="#c6282855", ec="none")
    ciz(geo["yalniz_mim"], fc="#1565c055", ec="none")
    for k, (x, y) in geo["noktalar"].items():
        ax.plot(x, y, "o", ms=2.5, color="#333"); ax.text(x, y, f" {k}", fontsize=7, color="#333")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(fc="#2e7d3233", ec="#2e7d32", label="Mimarın tezgahları"),
                       Patch(fc="none", ec="#c62828", ls="--", label="Bizim parçalar"),
                       Patch(fc="#c6282855", label="Yalnız bizde (fazla taş)"),
                       Patch(fc="#1565c055", label="Yalnız mimarda (eksik taş)")], loc="upper right", fontsize=8)
    ax.set_aspect("equal"); ax.axis("off"); ax.set_title(baslik)
    plt.savefig(yol, dpi=120, bbox_inches="tight"); plt.close(fig)
