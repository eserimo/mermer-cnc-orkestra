from __future__ import annotations
from dataclasses import dataclass, field
from shapely.geometry import Polygon
from shapely import affinity

# Parça tipleri
TEZGAH, ALIN, SUPURGELIK, YAN_PANEL, DIGER = "tezgah", "alin", "supurgelik", "yan_panel", "diger"


@dataclass
class Part:
    id: str
    tip: str
    outline: Polygon                      # dış kontur (mm, sol-alt köşe 0,0'a yakın)
    cutouts: list[Polygon] = field(default_factory=list)  # eviye / ocak boşlukları
    kalinlik: float = 20.0
    damar_kilit: bool = False             # True: damar yönü korunmalı, 90° döndürülemez
    not_: str = ""
    alin: list = field(default_factory=list)   # alınlı (45° gönye) kenarlar: LineString
    bekleyen: list = field(default_factory=list)   # yeri belli, kesim ölçüsü bilinmeyen boşluk: (tür, dolabın kapladığı alan)
    yazilar: list = field(default_factory=list)    # kenar yazıları: ("alt" tezgaha oturan, "i33.3" cilalı kenar ve boyu cm, kenar LineString)
    ad: str = ""                                   # parçanın yeri: 'pencere sol', '2. kat' gibi

    def normalized(self) -> "Part":
        minx, miny, *_ = self.outline.bounds
        t = lambda g: affinity.translate(g, -minx, -miny)
        return Part(self.id, self.tip, t(self.outline), [t(c) for c in self.cutouts],
                    self.kalinlik, self.damar_kilit, self.not_, [t(a) for a in self.alin],
                    [(tur, t(g)) for tur, g in self.bekleyen], [(y, t(k)) for y, k in self.yazilar], self.ad)

    @property
    def w(self): b = self.outline.bounds; return b[2] - b[0]
    @property
    def h(self): b = self.outline.bounds; return b[3] - b[1]
    @property
    def alan_m2(self): return self.outline.area / 1e6


def classify(w: float, h: float) -> str:
    kisa, uzun = sorted((w, h))
    if kisa <= 45: return ALIN            # 40 mm alın / kalınlaştırma şeridi
    if kisa <= 170 and uzun >= 600: return SUPURGELIK if kisa <= 100 or uzun > 1000 else YAN_PANEL
    if kisa >= 400: return TEZGAH
    return DIGER
