"""Plaka yerleşimi (nesting).

Köprü testere düz kesimle çalıştığı için 'giyotin' yerleşim kullanılır:
her kesim plakayı/artığı baştan sona iki parçaya böler -> makinede gerçekten kesilebilir.
Testere payı (kerf), kenar temizleme payı, damar kilidi, plakadaki kusurlar ve
stoktaki artık (fire) parçalar desteklenir.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from shapely.geometry import box, Polygon
from .model import Part


@dataclass
class Slab:
    id: str
    w: float
    h: float
    artik: bool = False                       # daha önceki işten kalan parça mı
    kusurlar: list[tuple] = field(default_factory=list)  # (x, y, w, h) çatlak/leke
    fiyat_m2: float = 0.0


@dataclass
class Placement:
    part: Part
    x: float
    y: float
    rot: bool


@dataclass
class SlabLayout:
    slab: Slab
    placements: list[Placement]
    free: list[tuple]                         # kalan serbest dikdörtgenler

    @property
    def kullanilan_m2(self): return sum(p.part.outline.area for p in self.placements) / 1e6
    @property
    def verim(self): return self.kullanilan_m2 / (self.slab.w * self.slab.h / 1e6)
    def artiklar(self, min_kisa=150, min_alan_m2=0.1):
        return [r for r in self.free if min(r[2], r[3]) >= min_kisa and r[2] * r[3] / 1e6 >= min_alan_m2]


class _Guillotine:
    def __init__(self, slab: Slab, trim: float, kerf: float, kusur_modu: str = "en_buyuk"):
        self.kerf = kerf
        self.kusur_modu = kusur_modu
        self.free = [(trim, trim, slab.w - 2 * trim, slab.h - 2 * trim)]
        for k in slab.kusurlar:          # kusurlu bölgeyi serbest alandan düş
            self._block(box(k[0] - kerf, k[1] - kerf, k[0] + k[2] + kerf, k[1] + k[3] + kerf))

    def _block(self, poly):
        yeni = []
        for (x, y, w, h) in self.free:
            r = box(x, y, x + w, y + h)
            if not r.intersects(poly) or r.intersection(poly).area < 1:
                yeni.append((x, y, w, h)); continue
            bx0, by0, bx1, by1 = poly.bounds
            bx0, by0, bx1, by1 = max(bx0, x), max(by0, y), min(bx1, x + w), min(by1, y + h)
            # kusuru çevreleyen, birbiriyle çakışmayan giyotin parçaları.
            # yatay: alt/üst tam genişlik şerit + ortada sol/sağ blok; dikey: sol/sağ tam yükseklik + orta alt/üst
            yatay = [(x, y, w, by0 - y), (x, by1, w, y + h - by1),
                     (x, by0, bx0 - x, by1 - by0), (bx1, by0, x + w - bx1, by1 - by0)]
            dikey = [(x, y, bx0 - x, h), (bx1, y, x + w - bx1, h),
                     (bx0, y, bx1 - bx0, by0 - y), (bx0, by1, bx1 - bx0, y + h - by1)]
            enb = lambda rs: max((r[2] * r[3] for r in rs if r[2] > 0 and r[3] > 0), default=0)
            sec = {"yatay": yatay, "dikey": dikey}.get(self.kusur_modu) or (yatay if enb(yatay) >= enb(dikey) else dikey)
            for c in sec:
                if c[2] > 0 and c[3] > 0:
                    yeni.append(c)
        self.free = yeni

    def insert(self, pw, ph, can_rot):
        best = None
        for i, (x, y, w, h) in enumerate(self.free):
            for rot, (a, b) in ((False, (pw, ph)), (True, (ph, pw))):
                if rot and not can_rot:
                    continue
                if a <= w and b <= h:
                    skor = (w * h - a * b, min(w - a, h - b))   # en iyi alan uyumu
                    if best is None or skor < best[0]:
                        best = (skor, i, rot, a, b)
        if best is None:
            return None
        _, i, rot, a, b = best
        x, y, w, h = self.free.pop(i)
        k = self.kerf
        # kısa artık ekseninden böl (daha büyük artık parça kalır)
        if (w - a) < (h - b):
            r1, r2 = (x + a + k, y, w - a - k, b), (x, y + b + k, w, h - b - k)
        else:
            r1, r2 = (x + a + k, y, w - a - k, h), (x, y + b + k, a, h - b - k)
        self.free += [r for r in (r1, r2) if r[2] > 1 and r[3] > 1]
        # çakışan kusur bloklarını tekrar uygula gerekmez: kusurlar baştan düşüldü
        return x, y, rot


SIRALAMALAR = {
    "alan": lambda p: -p.outline.area,
    "uzun_kenar": lambda p: -max(p.w, p.h),
    "kisa_kenar": lambda p: -min(p.w, p.h),
    "cevre": lambda p: -(p.w + p.h),
}


def _yerlestir(parts, stok, kerf, trim, siralama, kusur_modu="en_buyuk"):
    order = sorted(parts, key=SIRALAMALAR[siralama])
    layouts: list[tuple[_Guillotine, SlabLayout]] = []
    stok = list(stok)
    for p in order:
        yer = None
        for g, lay in layouts:
            r = g.insert(p.w, p.h, not p.damar_kilit)
            if r: yer = (lay, r); break
        if yer is None:
            # Parçanın gerçekten sığdığı ilk stok plakayı aç (artıklar önce). Plakada kusur varsa,
            # kusur çevresindeki bölme yönü (tercih edilen, sonra yatay/dikey) bu ilk parçaya göre seçilir.
            modlar = list(dict.fromkeys([kusur_modu, "yatay", "dikey"]))
            for i, s in enumerate(stok):
                if not _sigar(p, s, trim):
                    continue
                for mod in (modlar if s.kusurlar else [kusur_modu]):
                    g = _Guillotine(s, trim, kerf, mod)
                    r = g.insert(p.w, p.h, not p.damar_kilit)
                    if r:
                        lay = SlabLayout(stok.pop(i), [], g.free)
                        layouts.append((g, lay)); yer = (lay, r)
                        break
                if yer:
                    break
            if yer is None:
                raise ValueError(f"{p.id} ({p.w:.0f}x{p.h:.0f}) stoktaki hiçbir plakaya sığmıyor (kusurlar dahil)")
        lay, (x, y, rot) = yer
        lay.placements.append(Placement(p, x, y, rot))
    for g, lay in layouts:
        lay.free = g.free
    return [lay for _, lay in layouts]


def _sigar(p, s, trim):
    W, H = s.w - 2 * trim, s.h - 2 * trim
    return (p.w <= W and p.h <= H) or (not p.damar_kilit and p.h <= W and p.w <= H)


def nest(parts: list[Part], stok: list[Slab], kerf=4.0, trim=15.0) -> list[SlabLayout]:
    """Tüm sıralamaları dener; en az plaka, sonra en büyük tek parça artık kalanı seçer."""
    stok = sorted(stok, key=lambda s: (not s.artik, s.w * s.h))   # önce artıklar, küçükten büyüğe
    sonuc = None
    for ad in SIRALAMALAR:
        try:
            lays = _yerlestir(parts, stok, kerf, trim, ad)
        except ValueError as e:
            hata = e; continue
        tam = sum(not l.slab.artik for l in lays)
        en_buyuk_artik = max((r[2] * r[3] for l in lays for r in l.free), default=0)
        skor = (tam, len(lays), -en_buyuk_artik)
        if sonuc is None or skor < sonuc[0]:
            sonuc = (skor, lays, ad)
    if sonuc is None:
        raise hata
    return sonuc[1]


def placed_geom(pl: Placement):
    """Parçanın plaka üzerindeki gerçek geometrisi (kontur, boşluklar)."""
    from shapely import affinity
    def tf(g):
        if pl.rot:
            g = affinity.rotate(g, 90, origin=(0, 0))
            g = affinity.translate(g, pl.part.h, 0)
        return affinity.translate(g, pl.x, pl.y)
    return tf(pl.part.outline), [tf(c) for c in pl.part.cutouts]


def dogrula(layouts: list[SlabLayout], kerf: float, trim: float) -> list[str]:
    """Üretime göndermeden önce: çakışma, plaka dışına taşma, kusur üstüne yerleşim."""
    hatalar = []
    for l in layouts:
        s = l.slab
        alan = box(trim - 0.01, trim - 0.01, s.w - trim + 0.01, s.h - trim + 0.01)
        geos = [(pl.part.id, placed_geom(pl)[0]) for pl in l.placements]
        for pid, g in geos:
            if not alan.contains(g):
                hatalar.append(f"{s.id}: {pid} plaka/temizleme payı dışına taşıyor")
            for k in s.kusurlar:
                if g.intersects(box(k[0], k[1], k[0] + k[2], k[1] + k[3])):
                    hatalar.append(f"{s.id}: {pid} kusurlu bölgeye denk geliyor")
        for i in range(len(geos)):
            for j in range(i + 1, len(geos)):
                if geos[i][1].buffer(kerf / 2 - 0.05).intersection(geos[j][1].buffer(kerf / 2 - 0.05)).area > 0.01:
                    hatalar.append(f"{s.id}: {geos[i][0]} ile {geos[j][0]} arasında testere payı yok / çakışma")
    return hatalar


def adaylar(parts: list[Part], stok: list[Slab], kerf=4.0, trim=15.0, max_permutasyon=6):
    """Estetik seçim için çok sayıda geçerli yerleşim üretir.

    Değişkenler: sıralama stratejisi x yatay/dikey aynalama x hangi plakanın önce kullanılacağı.
    Aynalama giyotin yapısını bozmaz; kusurlar aynalanmış çerçevede hesaba katılır.
    """
    import itertools
    from dataclasses import replace
    artik = [s for s in stok if s.artik]
    tam = [s for s in stok if not s.artik]
    perms = list(itertools.islice(itertools.permutations(range(min(len(tam), 4))), max_permutasyon))
    for perm in perms:
        sirali_tam = [tam[i] for i in perm] + tam[len(perm):]
        for ax, ay in ((False, False), (True, False), (False, True), (True, True)):
            ayna = {}
            for s in artik + sirali_tam:
                k = [((s.w - x - w) if ax else x, (s.h - y - h) if ay else y, w, h) for x, y, w, h in s.kusurlar]
                ayna[s.id] = replace(s, kusurlar=k)
            modlar = ("yatay", "dikey") if any(s.kusurlar for s in stok) else ("en_buyuk",)
            for sir, mod in itertools.product(SIRALAMALAR, modlar):
                try:
                    lays = _yerlestir(parts, [ayna[s.id] for s in sorted(artik, key=lambda s: s.w * s.h)] + [ayna[s.id] for s in sirali_tam], kerf, trim, sir, mod)
                except ValueError:
                    continue
                orj = {s.id: s for s in stok}
                for l in lays:
                    s = orj[l.slab.id]
                    for pl in l.placements:
                        bw, bh = (pl.part.h, pl.part.w) if pl.rot else (pl.part.w, pl.part.h)
                        if ax: pl.x = s.w - pl.x - bw
                        if ay: pl.y = s.h - pl.y - bh
                    l.free = [((s.w - x - w) if ax else x, (s.h - y - h) if ay else y, w, h) for x, y, w, h in l.free]
                    l.slab = s
                yield {"strateji": sir, "ayna": (ax, ay), "sira": [s.id for s in sirali_tam], "layouts": lays}
