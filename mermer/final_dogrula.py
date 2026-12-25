"""Uçtan uca doğrulama: 2D ölçü + saha notu -> kesim parçaları, mimarın final parçalarıyla karşılaştırılır.

Kullanım: python -m mermer.final_dogrula [iş adı ...]"""
from __future__ import annotations
import json, os, sys, tempfile
from shapely import affinity
from shapely.geometry import Point, Polygon

KOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
ISLER = ("zeyden", "lavinia", "zeyden2", "marmaris")
# Plaka boyu, mimarın plaka boyunca kestiği alın şeritlerinden (3250 / 3400 / 3350 mm) çıkarıldı


def calistir(ad: str, metin: str | None = None):
    from .ajanlar import Baglam
    from .orkestra import Orkestra
    d = os.path.join(KOK, ad)
    if metin is None:
        tam = os.path.join(d, f"{ad}_2d_not_tam.txt")
        metin = open(tam if os.path.exists(tam) else os.path.join(d, f"{ad}_2d_not.txt"), encoding="utf-8").read()
    b = Baglam(girdi_dxf=os.path.join(d, f"{ad}_2d.dxf"), girdi_metin=metin, cikti_dizin=tempfile.mkdtemp(prefix=ad), sade=True)
    o = Orkestra(); o.calistir(b)
    return o, b


def _ince(p, m, on=(), isaret=()):
    """Parçayı (boşluklarıyla) mimarınkinin üstüne küçük açı ve kaydırmayla tam oturt: (örtüşme, dönüştüren işlev).
    on: bizim ön (45°) kenarlarımız, isaret: mimarın 45° işaretleri. Dikdörtgene yakın parça ters de oturur;
    işaretleri ön kenara düşmeyen dönüş bu yüzden elenir (Marmaris'te ocağın 95 mm kaydığını gizlemişti)."""
    en = None
    for r in (0, 90, 180, 270):
        q = affinity.rotate(p, r, origin=(0, 0)); c, d = q.envelope.centroid, m.envelope.centroid
        qb, mb = q.bounds, m.bounds                       # kutusu tutmayan dönüşü hiç deneme
        if any(abs((qb[i + 2] - qb[i]) - (mb[i + 2] - mb[i])) > 250 for i in (0, 1)):
            continue
        f = lambda g, a, x, y, r=r, t=(d.x - c.x, d.y - c.y): affinity.translate(
            affinity.rotate(affinity.translate(affinity.rotate(g, r, origin=(0, 0)), *t), a, origin=d), x, y)
        iou = lambda k: (lambda g: g.intersection(m).area / g.union(m).area)(f(p, *k))
        k = [0.0, 0.0, 0.0]; best = iou(k); st = [0.8, 32.0, 32.0]
        while st[1] > 0.1:
            y = max(((iou(v), v) for i in range(3) for sg in (1, -1) for v in [[k[j] + (sg * st[j] if j == i else 0) for j in range(3)]]), key=lambda z: z[0])
            if y[0] > best + 1e-6: best, k = y
            else: st = [v / 2 for v in st]
        if on and any(min(f(e, *k).distance(Point(i)) for e in on) > 30 for i in isaret):
            continue
        if en is None or best > en[0]:
            en = (best, lambda g, f=f, k=tuple(k): f(g, *k))
    return en or (0.0, None)


def karsilastir(ad: str):
    o, b = calistir(ad)
    M = json.load(open(os.path.join(KOK, ad, f"{ad}_mimar_parcalar.json"), encoding="utf-8"))["parcalar"]
    biz = [p for p in b.parts if p.tip == "tezgah"]; kalan = list(biz); satir = []; ort = birl = 0.0
    for m in sorted(M, key=lambda m: -Polygon(m["kontur"]).area):
        mp = Polygon(m["kontur"], m["bosluklar"])
        if not kalan:
            satir.append({"mimar": [round(v) for v in mp.bounds[2:]], "ortusme": 0}); birl += mp.area; continue
        (s, T), p = max(((_ince(Polygon(p.outline.exterior, [c.exterior for c in p.cutouts]), mp, p.alin, m["isaret45"]), p) for p in kalan), key=lambda x: x[0][0])
        if T is None:
            satir.append({"mimar": [round(v) for v in mp.bounds[2:]], "ortusme": 0, "sapma_mm": 1e9, "bosluk_fark_mm": []}); birl += Polygon(m["kontur"]).area; continue
        kalan.remove(p); g, dis = T(p.outline), Polygon(m["kontur"]); bos = [T(c) for c in p.cutouts]
        ort += g.intersection(dis).area; birl += g.union(dis).area
        satir.append({"mimar": [round(v) for v in dis.bounds[2:]], "biz": [round(g.bounds[2] - g.bounds[0]), round(g.bounds[3] - g.bounds[1])],
                      "ortusme": round(100 * g.intersection(dis).area / g.union(dis).area, 1), "sapma_mm": round(g.exterior.hausdorff_distance(dis.exterior), 1),
                      "bosluk_fark_mm": [round(min((Polygon(c).centroid.distance(k.centroid) for k in bos), default=-1), 1) for c in m["bosluklar"]]})
    birl += sum(p.outline.area for p in kalan)
    return {"is": ad, "durum": o.durum, "parca": [len(biz), len(M)], "ortusme": round(100 * ort / birl, 1), "parcalar": satir,
            "kritik": [s.mesaj for s in b.sorunlar if s.seviye == "kritik"]}


if __name__ == "__main__":
    for ad in sys.argv[1:] or ISLER:
        print(json.dumps(karsilastir(ad), ensure_ascii=False, indent=1))
