"""Ölçülü çalışma çizimi (DXF): mimarın AutoCAD düzeni ve katman adlarıyla.

Mimarın altı dosyasında da katmanlar aynı: 0 kontur ve yazı, 45 alınlı kenar (kırmızı), APC cilalı kenar, BOUNDARY,
DIMENS ölçü, HIDDEN kesik çizgi, LEICA_3DDISTO_* ham ölçüm. Çizim ham lazer noktalarının üstüne, aynı koordinatta yapılır."""
from __future__ import annotations
import datetime, math
import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import LineString, Point, Polygon

KATMANLAR = (("45", 1, "CONTINUOUS"), ("APC", 142, "CONTINUOUS"), ("BOUNDARY", 80, "CONTINUOUS"), ("DIMENS", 36, "CONTINUOUS"),
             ("HIDDEN", 7, "HIDDEN"), ("LEICA_3DDISTO_2D", 251, "CONTINUOUS"), ("LEICA_3DDISTO_ID", 1, "CONTINUOUS"),
             ("LEICA_3DDISTO_POINT_ENTITY", 6, "CONTINUOUS"))
MUSLUK_R, MUSLUK_ARA = 17.5, 54.0     # alttan eviyede musluk deliği: Ø35, ortası eviyenin 54 mm arkasında (Lavin, Marmaris, İntema)


def _olcu_ciz(msp, a, b, uzak):
    if math.dist(a, b) < 20:
        return
    msp.add_aligned_dim(p1=a, p2=b, distance=uzak, dimstyle="EZDXF", dxfattribs={"layer": "DIMENS"},
                        override={"dimtxt": 40, "dimasz": 25, "dimdec": 0, "dimlfac": 1.0, "dimexe": 15, "dimexo": 10, "dimclrd": 256, "dimclre": 256, "dimclrt": 256}).render()


def plan_ciz(kontur, parcalar, ek_cizgileri, noktalar, numaralar, yol_dxf, baslik="", kenarlar=None, ayar=None, cizgiler=None, bekleyen=(), liste=()):
    from .parca import kontur_yaz
    ayar = ayar or {}
    doc = ezdxf.new("R2010", setup=True); doc.header["$INSUNITS"] = 4; doc.header["$LTSCALE"] = 40
    if "HIDDEN" not in doc.linetypes:
        doc.linetypes.add("HIDDEN", [9.525, 6.35, -3.175])
    for ad, renk, tip in KATMANLAR:
        doc.layers.add(ad, color=renk, linetype=tip)
    msp = doc.modelspace(); yaz = lambda t, h, p, kat="0", **k: msp.add_text(t, height=h, dxfattribs={"layer": kat}, **k).set_placement(p)
    # ham lazer ölçümü
    for a, b in cizgiler or zip(noktalar, noktalar[1:]):
        msp.add_line(a, b, dxfattribs={"layer": "LEICA_3DDISTO_2D"})
    for (x, y), n in zip(noktalar, numaralar):
        msp.add_point((x, y), dxfattribs={"layer": "LEICA_3DDISTO_POINT_ENTITY"})
        for i in (-1, 1):
            msp.add_line((x - 18, y - 18 * i), (x + 18, y + 18 * i), dxfattribs={"layer": "LEICA_3DDISTO_POINT_ENTITY"})
        yaz(n, 35, (x + 22, y + 12), "LEICA_3DDISTO_ID")
    # tezgah konturu: alınlı kenar 45 katmanında, duvar kenarı 0'da; her kenarın ölçüsü dışında
    tezgahlar = list(getattr(kontur, "geoms", [kontur]))
    alin = [LineString([a, b]) for tt in kenarlar or [] for a, b, tur in tt if tur == "alin"]
    for t in tezgahlar:
        pts = list(t.exterior.coords)[:-1]; ccw = t.exterior.is_ccw
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            msp.add_line(a, b, dxfattribs={"layer": "45" if any(l.distance(m) < 1 for l in alin) else "0"})
            _olcu_ciz(msp, a, b, -110 if ccw else 110)
        for r in t.interiors:
            g = Polygon(r); kontur_yaz(msp, r, layer="0")
            onu = min((b["on_yeri"] for b in ayar.get("bosluklar", []) if b.get("on_yeri")), key=lambda p: g.distance(Point(p)), default=None)
            _bosluk_olcusu(msp, t, g, alin, onu)
            c = g.centroid; w, h = _olcu(g)
            if ayar.get("eviye_montaj") and any(b["tur"] != "ocak" and abs(b["w"] - w) < 3 and abs(b["h"] - h) < 3 for b in ayar.get("bosluklar", [])):
                yaz(ayar["eviye_montaj"].upper().replace("USTTEN", "ÜSTTEN"), 40, (c.x - 100, c.y - 90))
                if ayar["eviye_montaj"] == "alttan":
                    _musluk(msp, t, g, alin, onu)
    for tur, yan, orta in bekleyen or ():             # ölçüsü beklenen eviye/ocak: dolabın yanları kesik çizgi
        for a, b in yan:
            msp.add_line(a, b, dxfattribs={"layer": "HIDDEN"})
        msp.add_line(*[((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in yan], dxfattribs={"layer": "HIDDEN"})
        _olcu_ciz(msp, yan[0][0], yan[1][0], 60)
        yaz(f"{tur.upper().replace('EVIYE', 'EVİYE')} KESİMİ BEKLİYOR", 35, (orta[0] - 280, orta[1] + 25), "45")
    for p in parcalar:
        c = p["poly"].representative_point()
        yaz(f'{p["id"]}', 60, (c.x, c.y))
    for g in ek_cizgileri:                            # ek yeri, parçaların birleştiği çizgi
        a, b = g.coords[0], g.coords[-1]
        msp.add_line(a, b, dxfattribs={"layer": "45"}); _olcu_ciz(msp, a, b, 60)
    # başlık kutusu ve açıklama
    x0, y0, x1, y1 = kontur.bounds; y = y0 - 420
    for i, s in enumerate((baslik, f"Taş adı: {ayar.get('tas', '')}", f"Tarih: {datetime.date.today():%d.%m.%Y}",
                           f"ALIN {(ayar.get('kalinlik_mm') or ayar.get('serit_mm') or ayar.get('alin_mm', 40)) / 10:g} CM   ÖN TAŞMA {ayar.get('on_tasma', 0):g} MM",
                           f"TEZGAH ARASI {ayar['panel_mm'] / 10:g} CM" if ayar.get("panel_mm") else f"ARKA ÇITA {ayar['cita_mm'] / 10:g} CM" if ayar.get("cita_mm") else "ARKA YOK")):
        msp.add_lwpolyline([(x0, y - i * 80), (x0 + 1800, y - i * 80), (x0 + 1800, y - (i + 1) * 80), (x0, y - (i + 1) * 80)], close=True, dxfattribs={"layer": "0"})
        yaz(s, 45, (x0 + 20, y - i * 80 - 62), "45" if i == 3 else "0")
    for i, s in enumerate(("KIRMIZI KENAR / YARIM DAİRE: 45° GÖNYE", "alt: TEZGAHA OTURAN KENAR", "i: CİLALI KENAR (SAYI: CİLALI BOY, CM)") if liste else ()):
        yaz(s, 32, (x0 + 1860, y - i * 62 - 45))
    if liste:
        from .liste import kesim_listesi
        kesim_listesi(msp, liste, x1 + 900, y1)
    doc.saveas(yol_dxf)
    return doc


def _kesit(t, g, alin, onu=None):
    """Boşluğun ortasından, en yakın ön kenara dik kesit: (ön kenar noktası, boşluk ön, boşluk arka, arka kenar noktası, birim yön).
    İki yan da açıksa (yarımada) ön, motorun ön saydığı yandır (onu)."""
    c = g.centroid
    if not alin:
        return None
    k = list(g.minimum_rotated_rectangle.exterior.coords); a, b = max(zip(k, k[1:]), key=lambda s: math.dist(*s))
    ek = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)); en = None
    for u in (ek, (-ek[1], ek[0])):
        kes = LineString([(c.x - u[0] * 3000, c.y - u[1] * 3000), (c.x + u[0] * 3000, c.y + u[1] * 3000)])
        dis = min((s for s in getattr(kes.intersection(Polygon(t.exterior)), "geoms", [kes.intersection(Polygon(t.exterior))])), key=lambda s: s.distance(c))
        for on, arka in ((dis.coords[0], dis.coords[-1]), (dis.coords[-1], dis.coords[0])):
            if min(l.distance(Point(on)) for l in alin) < 1 and (en is None or (fark := math.dist(on, arka) - math.dist(en[0], en[3])) < -1e-6 or (onu and fark < 1e-6 and math.dist(on, onu) < math.dist(en[0], onu))):
                i = kes.intersection(g); p = sorted((i.coords[0], i.coords[-1]), key=lambda q: math.dist(q, on)); d = math.dist(on, arka)
                en = (on, p[0], p[1], arka, ((arka[0] - on[0]) / d, (arka[1] - on[1]) / d))
    return en


def _bosluk_olcusu(msp, t, g, alin, onu=None):
    k = _kesit(t, g, alin, onu)
    if k:
        on, a, b, arka, u = k; w, h = _olcu(g); d = math.dist(a, b); en = h if abs(d - w) < abs(d - h) else w
        for p, q in ((on, a), (a, b), (b, arka)):
            _olcu_ciz(msp, p, q, 1)
        c = g.centroid; s = (-u[1], u[0]); y = (c.x + u[0] * d * 0.25, c.y + u[1] * d * 0.25)
        _olcu_ciz(msp, (y[0] - s[0] * en / 2, y[1] - s[1] * en / 2), (y[0] + s[0] * en / 2, y[1] + s[1] * en / 2), 1)


def _musluk(msp, t, g, alin, onu=None):
    k = _kesit(t, g, alin, onu)
    if k:
        _, _, b, arka, u = k; m = (b[0] + u[0] * MUSLUK_ARA, b[1] + u[1] * MUSLUK_ARA)
        if math.dist(b, arka) > MUSLUK_ARA + MUSLUK_R + 10:
            msp.add_circle(m, MUSLUK_R, dxfattribs={"layer": "0"})


def _olcu(g):
    c = list(g.minimum_rotated_rectangle.exterior.coords)
    return sorted((math.dist(c[0], c[1]), math.dist(c[1], c[2])), reverse=True)


def _cizgi(kontur, eks, v):
    from shapely.geometry import LineString
    x0, y0, x1, y1 = kontur.bounds
    return LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])
