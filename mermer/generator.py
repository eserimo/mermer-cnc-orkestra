"""Ölçü spesifikasyonundan (JSON) parça üretimi: 'mimar' kural motoru.

Bir LLM, sahadan gelen serbest notu / Leica ölçüsünü bu JSON'a çevirir;
geometri her zaman bu deterministik kodla üretilir (yapay zeka ölçü uydurmaz).
"""
from __future__ import annotations
import math
from shapely.geometry import Polygon, box
from shapely import affinity
from .model import Part, TEZGAH, ALIN, SUPURGELIK, YAN_PANEL
from .katalog import KATALOG

VARSAYILAN_KURAL = {
    "alin_yukseklik": 40,        # alın / kalınlaştırma şeridi
    "supurgelik_yukseklik": 50,
    "max_parca_boy": 3200,       # plakadan çıkabilecek en uzun parça
    "bosluk_ek_mesafe": 100,     # ek yeri bir boşluğa bu mesafeden yakın olamaz
    "bosluk_kenar_min": 40,      # boşluk ile tezgah kenarı arası minimum malzeme (atölye kuralı)
}


def rounded_rect(w, h, r, cx, cy) -> Polygon:
    r = min(r, w / 2 - 0.01, h / 2 - 0.01)
    core = box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r)
    return core.buffer(r, quad_segs=8) if r > 0 else box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def tezgah_outline(boy, derinlik, sol_aci=90.0, sag_aci=90.0) -> Polygon:
    """Ön kenar düz (boy), arka kenar duvar açısına göre uzar/kısalır (gönye dışı duvar)."""
    dl = derinlik / math.tan(math.radians(sol_aci)) if sol_aci != 90 else 0
    dr = derinlik / math.tan(math.radians(sag_aci)) if sag_aci != 90 else 0
    return Polygon([(0, 0), (boy, 0), (boy + dr, derinlik), (-dl, derinlik)])


def _ek_yerleri(boy, bosluklar_x, kural) -> list[float]:
    """Parça boyu limiti aşarsa ek yerlerini boşluklardan uzak seç."""
    mx = kural["max_parca_boy"]
    if boy <= mx:
        return []
    n = math.ceil(boy / mx)
    ekler = []
    for i in range(1, n):
        hedef = boy * i / n
        aday = sorted(range(int(hedef - 600), int(hedef + 600), 10), key=lambda x: abs(x - hedef))
        for x in aday:
            if all(abs(x - a) > w / 2 + kural["bosluk_ek_mesafe"] for a, w in bosluklar_x) \
               and x - (ekler[-1] if ekler else 0) <= mx and boy - x <= mx * (n - i):
                ekler.append(float(x)); break
        else:
            raise ValueError(f"{boy} mm tezgahta boşluklara uygun ek yeri bulunamadı")
    return ekler


def generate(spec: dict) -> tuple[list[Part], list[str]]:
    kural = {**VARSAYILAN_KURAL, **spec.get("kurallar", {})}
    kal = spec.get("malzeme", {}).get("kalinlik", 20)
    damar = spec.get("malzeme", {}).get("damar_kilit", False)
    parts: list[Part] = []
    uyarilar: list[str] = []
    for ti, t in enumerate(spec["tezgahlar"], 1):
        ad, boy, der = t["ad"], t["boy"], t["derinlik"]
        outline = tezgah_outline(boy, der, t.get("sol_aci", 90), t.get("sag_aci", 90))
        cuts, bx = [], []
        for b in t.get("bosluklar", []):
            w, h, r = KATALOG[b["model"]] if "model" in b else (b["en"], b["boy"], b.get("r", 5))
            cy = b.get("on_mesafe", (der - h) / 2) + h / 2
            c = rounded_rect(w, h, r, b["merkez_x"], cy)
            if not outline.buffer(-kural["bosluk_kenar_min"]).contains(c):
                uyarilar.append(f"{ad}: {b.get('model', 'boşluk')} kenara {kural['bosluk_kenar_min']} mm'den yakın!")
            cuts.append(c); bx.append((b["merkez_x"], w))
        ekler = _ek_yerleri(boy, bx, kural)
        if ekler:
            uyarilar.append(f"{ad}: {boy} mm tek parça çıkmaz, ek yeri(leri): {', '.join(f'{e:.0f}' for e in ekler)} mm")
        sinirlar = [-1e5] + ekler + [1e5]
        for si in range(len(sinirlar) - 1):
            kes = box(sinirlar[si], -1, sinirlar[si + 1], der + 1)
            pz = outline.intersection(kes)
            parca_cut = [c for c in cuts if kes.contains(c)]
            suf = f"{chr(65 + si)}" if ekler else ""
            parts.append(Part(f"T{ti}{suf}", TEZGAH, pz, parca_cut, kal, damar, ad))
            seg_boy = pz.bounds[2] - pz.bounds[0]
            if t.get("alin", True):
                parts.append(Part(f"T{ti}{suf}-AL", ALIN, box(0, 0, seg_boy, kural["alin_yukseklik"]), [], kal, damar, f"{ad} alın"))
        for kenar in t.get("supurgelik", ["arka"]):
            L = {"arka": outline.exterior.coords[2][0] - outline.exterior.coords[3][0],
                 "sol": der, "sag": der}[kenar]
            for si, (a, b_) in enumerate(_parcala(L, kural["max_parca_boy"])):
                parts.append(Part(f"T{ti}-SP-{kenar}{si + 1 if L > kural['max_parca_boy'] else ''}", SUPURGELIK,
                                  box(0, 0, b_ - a, kural["supurgelik_yukseklik"]), [], kal, damar, f"{ad} süpürgelik {kenar}"))
        for yp in t.get("yan_paneller", []):
            parts.append(Part(f"T{ti}-YP", YAN_PANEL, box(0, 0, yp["en"], yp["yukseklik"]), [], kal, damar, f"{ad} yan panel"))
    return [p.normalized() for p in parts], uyarilar


def _parcala(L, mx):
    n = math.ceil(L / mx)
    return [(L * i / n, L * (i + 1) / n) for i in range(n)]
