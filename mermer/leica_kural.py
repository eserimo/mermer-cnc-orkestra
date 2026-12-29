"""Mimar kuralları: ham Leica Disto ölçüsünü mimarın yorumladığı gibi tezgah konturlarına çevirir.

İntema Güzelbahçe işinde mimarın DWG'si ile karşılaştırarak çıkarılan kurallar:
 1. Geçiş çizgisi: operatör bir tezgahtan ötekine geçerken Disto o hareketi de çizgi olarak kaydeder.
    Dizi, her biri kendi üzerine kapanan alt döngülere ayrılabiliyorsa bunlar ayrı tezgahlardır.
 2. Referans noktası: düz bir kenarın ortasında tek noktalık V girinti (ör. eviye / dolap ekseni işareti)
    tezgah kenarı değildir; kontur düz çekilir, nokta işaret olarak saklanır. Yanları eğik 2-3 noktalık
    girinti de işarettir (Zeyden işi: 10-11), ama gerçek oyuk olabileceği için insan onayı istenir.
 3. Diklik: mimar duvardaki küçük sapmaları ve pahları düzeltip köşeleri dik çizer. Kenar, üzerindeki
    gerçek ölçü noktalarının dışa doğru en uçtakine oturur (pah köşesinden türetilen nokta sayılmaz).
 4. Boşluklar: eviye / ocak ölçüsü Leica'da yoktur, ölçü notundan gelir; yeri referans noktalarından alınır.
"""
from __future__ import annotations
import math, re
from shapely.geometry import Polygon, LineString, Point, box
from shapely.validation import make_valid
from shapely import affinity

GECIS_MIN = 600        # mm: bundan kısa çizgi geçiş sayılmaz
REF_MIN_DERIN = 30     # mm
REF_DOGRUSAL = 4.0     # derece
GRUP_MAX = 3           # tek girintide en çok bu kadar işaret noktası
GRUP_MAX_EGIM = 70.0   # derece
GRUP_MAX_BOY = 1500    # mm: girintinin kenar üzerindeki açıklığı
GRUP_MIN_EGIM = 8.0    # derece: yanları kenara dik olan girinti gerçek oyuktur (kolon vb.), işaret sayılmaz
PAH_MAX = 350          # mm: daha kısa eğik kenar pah sayılır
EKSEN_TOL = 12.0       # derece: kenar yatay/dikey sayılır
BIRLES_TOL = 20        # mm: aynı doğrultudaki kenarlar arası fark


def _poly(pts):
    p = Polygon(pts)
    if not p.is_valid:
        g = make_valid(p); p = max(getattr(g, "geoms", [g]), key=lambda q: getattr(q, "area", 0))
    return p


# ── 1. Tezgahlara ayır ──
def tezgahlara_ayir(pts: list[tuple]) -> tuple[list[list[int]], list[tuple]]:
    gecisler = []

    def ayir(idx):
        n = len(idx)
        if n < 8:
            return [idx]
        bosluk = math.dist(pts[idx[-1]], pts[idx[0]])
        en_iyi = None
        for k in range(3, n - 4):
            A, B = idx[:k + 1], idx[k + 1:]
            e = math.dist(pts[idx[k]], pts[idx[k + 1]])
            if e < GECIS_MIN:
                continue
            g1 = math.dist(pts[A[0]], pts[A[-1]]); g2 = math.dist(pts[B[0]], pts[B[-1]])
            if g1 + g2 >= 0.35 * (e + bosluk):
                continue
            pa, pb = _poly([pts[i] for i in A]), _poly([pts[i] for i in B])
            if pa.area < 1.5e5 or pb.area < 1.5e5 or pa.intersection(pb).area > 0.05 * min(pa.area, pb.area):
                continue
            skor = g1 + g2 - e - bosluk
            if en_iyi is None or skor < en_iyi[0]:
                en_iyi = (skor, A, B, (idx[k], idx[k + 1], e))
        if not en_iyi:
            return [idx]
        gecisler.append(en_iyi[3])
        return ayir(en_iyi[1]) + ayir(en_iyi[2])

    return ayir(list(range(len(pts)))), gecisler


# ── 2. Referans noktaları ──
def _aci(u, v):
    a = math.degrees(math.atan2(u[1], u[0]) - math.atan2(v[1], v[0])) % 180
    return min(a, 180 - a)


def _isaret_grubu(P, kenar_no, N):
    """Düz kenardan tezgahın içine girip aynı kenara dönen 2-3 noktalık eğik girinti: (başlangıç, adet) ya da None.
    Gerçek oyuktan (kolon, baca) farkı: iki yanı da kenara dik değil, eğiktir."""
    n = len(P); alan = _poly(P).area
    for m in range(2, GRUP_MAX + 1):
        if n - m < 4:
            break
        for i in range(n):
            ix = [(i + 1 + k) % n for k in range(m)]
            if any(N[k] in kenar_no for k in ix):
                continue
            a0, a, c, c1 = P[i - 1], P[i], P[(i + m + 1) % n], P[(i + m + 2) % n]
            ac = (c[0] - a[0], c[1] - a[1]); L = math.hypot(*ac)
            if not 150 <= L <= GRUP_MAX_BOY:
                continue
            u = (ac[0] / L, ac[1] / L)
            boy = [(P[k][0] - a[0]) * u[0] + (P[k][1] - a[1]) * u[1] for k in ix]
            der = [(P[k][1] - a[1]) * u[0] - (P[k][0] - a[0]) * u[1] for k in ix]
            if min(abs(d) for d in der) < REF_MIN_DERIN or max(abs(d) for d in der) > 0.8 * L or min(der) * max(der) < 0:
                continue
            if not all(-40 < t < L + 40 for t in boy) or boy != sorted(boy):
                continue
            egim = [math.degrees(math.atan2(boy[0], abs(der[0]))), math.degrees(math.atan2(L - boy[-1], abs(der[-1])))]
            if max(egim) < GRUP_MIN_EGIM or max(egim) > GRUP_MAX_EGIM:   # iki yanı da dik: gerçek oyuk; çok yatık: basamak
                continue
            if not any(math.dist(p, q) >= 100 and _aci((q[0] - p[0], q[1] - p[1]), ac) < REF_DOGRUSAL for p, q in ((a0, a), (c, c1))):
                continue
            if _poly([p for k, p in enumerate(P) if k not in ix]).area > alan:
                return i, m
    return None


def referanslari_ayikla(P: list[tuple], N: list[str], isaret=frozenset(), kenar_no=frozenset()):
    """Kenar olmayan işaret noktalarını ayıklar. 'grup' işaretli olanlar eviye/ocak yeri göstermez.
    isaret / kenar_no: ölçü notunda elle belirtilen işaret ve gerçek kenar noktaları (tahminin önüne geçer)."""
    P, N = list(P), list(N); refs = []
    kenar_no = set(kenar_no) | ({N[0], N[-1]} - set(isaret))   # ölçünün ilk/son noktası ön köşedir, işaret olamaz

    def grup_cikar(i, m):
        n = len(P); ix = [(i + 1 + k) % n for k in range(m)]
        a, c = P[i], P[(i + m + 1) % n]; L = math.dist(a, c) or 1.0
        for k in ix:
            p = P[k]; t = ((p[0] - a[0]) * (c[0] - a[0]) + (p[1] - a[1]) * (c[1] - a[1])) / L ** 2
            ayak = (a[0] + t * (c[0] - a[0]), a[1] + t * (c[1] - a[1]))
            refs.append({"no": N[k], "nokta": p, "kenar": (a, c), "ayak": ayak, "derinlik": round(math.dist(p, ayak)), "grup": True})
        for k in sorted(ix, reverse=True):
            del P[k]; del N[k]
    degisti = True
    while degisti and len(P) > 4:
        degisti = False
        alan = _poly(P).area
        for i in range(len(P)):
            n = len(P)
            if N[i] in kenar_no:
                continue
            a0, a, b, c, c1 = P[i - 2], P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]
            ac = (c[0] - a[0], c[1] - a[1]); L = math.hypot(*ac)
            if L < 150:
                continue
            derin = abs(ac[0] * (b[1] - a[1]) - ac[1] * (b[0] - a[0])) / L
            if derin < REF_MIN_DERIN or derin > 0.8 * L:
                continue
            dogrusal = _aci((a[0] - a0[0], a[1] - a0[1]), ac) < REF_DOGRUSAL or _aci((c1[0] - c[0], c1[1] - c[1]), ac) < REF_DOGRUSAL
            if not dogrusal:
                continue
            Q = P[:i] + P[i + 1:]
            if _poly(Q).area <= alan:        # yalnız içe girinti (çıkıntı değil)
                continue
            t = ((b[0] - a[0]) * ac[0] + (b[1] - a[1]) * ac[1]) / L ** 2
            refs.append({"no": N[i], "nokta": b, "kenar": (a, c), "ayak": (a[0] + t * ac[0], a[1] + t * ac[1]), "derinlik": round(derin)})
            del P[i]; del N[i]; degisti = True
            break
        if not degisti:
            g = _isaret_grubu(P, kenar_no, N)
            if g:
                grup_cikar(*g); degisti = True
    for no in [x for x in N if x in isaret]:        # notta işaret denmiş ama kural yakalamamış
        if len(P) > 4:
            grup_cikar((N.index(no) - 1) % len(N), 1)
    return P, N, refs


# ── 3. Diklik ──
def baskin_aci(pts):
    sx = sy = 0.0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        L = math.dist(a, b); t = math.atan2(b[1] - a[1], b[0] - a[0]) * 4
        sx += L * math.cos(t); sy += L * math.sin(t)
    return math.degrees(math.atan2(sy, sx) / 4)


def _sinif(a, b):
    t = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
    if min(t, 180 - t) < EKSEN_TOL: return "H"
    if abs(t - 90) < EKSEN_TOL: return "V"
    return "D"


def _kesisim(p1, p2, q1, q2):
    d = (p2[0] - p1[0]) * (q2[1] - q1[1]) - (p2[1] - p1[1]) * (q2[0] - q1[0])
    if abs(d) < 1e-9:
        return None
    t = ((q1[0] - p1[0]) * (q2[1] - q1[1]) - (q1[1] - p1[1]) * (q2[0] - q1[0])) / d
    return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))


def diklestir(P: list[tuple]) -> Polygon:
    """Eksene hizalı (döndürülmüş) çerçevede çağrılır."""
    if not Polygon(P).exterior.is_ccw:
        P = P[::-1]
    # kısa (< 30 mm) kenarları sil
    P = [p for i, p in enumerate(P) if math.dist(p, P[i - 1]) >= 30] or P
    # pahları köşeye çevir
    sentetik = set()
    degisti = True
    while degisti and len(P) > 4:
        degisti = False
        n = len(P)
        for i in range(n):
            a, b, c, d = P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]
            if _sinif(b, c) == "D" and math.dist(b, c) < PAH_MAX and {_sinif(a, b), _sinif(c, d)} == {"H", "V"}:
                k = _kesisim(a, b, c, d)
                if k:
                    P[i] = k; sentetik.add(k); del P[(i + 1) % n]; degisti = True; break
    # kenarları eksene oturt: kenar, üzerindeki gerçek ölçü noktalarının dışa doğru en uçtakine oturur
    n = len(P); kenar = []
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]; s = _sinif(a, b)
        j = 1 if s == "H" else 0
        olc = [q[j] for q in (a, b) if q not in sentetik] or [(a[j] + b[j]) / 2]
        kenar.append([s, olc, a, b])
    # aynı doğrultuda ardışık, farkı küçük kenarları birleştir
    i = 0
    while i < len(kenar) and len(kenar) > 3:
        e, f = kenar[i], kenar[(i + 1) % len(kenar)]
        if e[0] == f[0] != "D" and abs(sum(e[1]) / len(e[1]) - sum(f[1]) / len(f[1])) < BIRLES_TOL:
            kenar[i] = [e[0], e[1] + f[1], e[2], f[3]]; del kenar[(i + 1) % len(kenar)]
        else:
            i += 1
    for e in kenar:                         # CCW: +x giden yatayın dışı -y (min), +y giden düşeyin dışı +x (max)
        if e[0] == "H":
            e[1] = min(e[1]) if e[3][0] > e[2][0] else max(e[1])
        elif e[0] == "V":
            e[1] = max(e[1]) if e[3][1] > e[2][1] else min(e[1])

    def cizgi(e):
        if e[0] == "H": return (0, e[1]), (1, e[1])
        if e[0] == "V": return (e[1], 0), (e[1], 1)
        return e[2], e[3]
    Q = []
    for i in range(len(kenar)):
        e, f = kenar[i - 1], kenar[i]
        if e[0] == f[0] != "D":              # paralel, kademeli: dik bağlantı
            x = f[2]
            Q += [(x[0], e[1]), (x[0], f[1])] if e[0] == "H" else [(e[1], x[1]), (f[1], x[1])]
            continue
        k = _kesisim(*cizgi(e), *cizgi(f))
        Q.append(k if k else f[2])
    Q = [p for i, p in enumerate(Q) if math.dist(p, Q[i - 1]) > 0.5]
    q = Polygon(Q).simplify(0.5)
    if not q.is_valid or abs(q.area - Polygon(P).area) > 0.15 * Polygon(P).area:
        return _poly(P)
    return q


# ── 4. Boşluklar (eviye / ocak) ──
def _harf(metin: str) -> str:
    """Küçük harf, Türkçe işaretsiz. Harf sayısı değişmez: bulunan yer özgün metinde de aynı yerdir."""
    return "".join((c.replace("İ", "i").lower() or c)[0] for c in metin).translate(str.maketrans("ıçşöüğ", "icsoug"))


ONDEN = r"\bonden *[:=]? *(\d+(?:[.,]\d+)?)(?: *(cm|mm)\b)?(?: +iceri\w*)?"                       # bitmiş ön kenardan kesimin ön kenarına
KESIM_YERI = r"\bkenar +(\d+) ?[-–] ?(\d+) +(soldan|sagdan) +(\d+) +(?:dolap +(\d+)(?: +(sola|saga) +(\d+))?|ortasi\w*)"
# virgülden sonra gelse de aynı eviyenin / ocağın devamı olan sözler
KESIM_EKI = r"(?:[öo]nden|arkadan|alttan|[üu]stten|yer[ \t]*\d|kenar[ \t]+\d)"
_KESIM = re.compile(r"(eviye|lavabo|ocak)\s*[:=]?\s*((?:[^\n,;]|(?<=\d),(?=\d)|[,;](?=[ \t]*" + KESIM_EKI + r"))*)", re.I)
onden_mm = lambda m: float(m[1].replace(",", ".")) * (10 if m[2] == "cm" else 1)


def not_bosluklari(metin: str):
    """Ölçü notundan sırayla eviye/ocak tanımları: [{'tur','w','h','r','ad'}]. Satırda anlaşılmayan söz kalırsa 'fazla'da döner:
    yanlış yerden kesmektense sorulur."""
    from .katalog import KATALOG
    out = []; metin = _adsiz(metin)
    for m in _KESIM.finditer(metin or ""):
        tur, kalan = m.group(1).lower(), m.group(2)
        if re.match(r"yok\b", kalan, re.I):
            continue
        x = _harf(kalan).replace("\t", " ")
        def al(kalip):                            # bulunan söz okunmuş sayılır, geriye yalnız anlaşılmayanlar kalır
            nonlocal x
            g = re.search(kalip, x)
            if g: x = x[:g.start()] + " " * (g.end() - g.start()) + x[g.end():]
            return g
        on, kn = al(ONDEN), al(KESIM_YERI)
        y = None if kn else al(r"\byer *(\d+) *([-–+]) *(\d+)")
        olc, r, mon = al(r"(\d{3,4}) *[x×*] *(\d{3,4})(?: *mm\b)?"), al(r"\br *(\d+(?:[.,]\d+)?)(?: *mm\b)?"), al(r"\b(alttan|ustten)\b")
        w, h, yc = (float(olc[1]), float(olc[2]), float((r[1] if r else "10").replace(",", "."))) if olc else (None, None, 10.0)
        if not olc:                               # ölçü yerine katalogdaki model adı
            ad = re.sub(r"[^a-z0-9]+", "_", x).strip("_"); es = next((k for k in KATALOG if ad and (ad.startswith(k) or k.startswith(ad))), None)
            if es:
                w, h, yc = KATALOG[es]; al(r"[^a-z0-9]*".join(es.split("_")) if ad.startswith(es) else r"\S.*\S|\S")
            elif not kn:
                out.append({"tur": tur, "w": None, "h": None, "r": 10, "ad": kalan.strip()}); continue
        while al(r"\b(?:mm|montaj\w*|takil\w*|otur\w*|kesim\w*|olcu\w*|kose\w*|yaricap\w*)\b"): pass
        t = {"tur": tur, "montaj": mon[1] if mon else None, "yer": None, "w": w, "h": h, "r": yc, "ad": kalan.strip(), "onden": onden_mm(on) if on else None,
             "fazla": " ".join(k for k in "".join(c if v != " " else " " for c, v in zip(kalan, x)).split() if re.search(r"\w", k))}
        if kn:                                    # kağıttaki gibi: dolabın başlangıcı ve eni, boşluk dolabın ortasında; ya da doğrudan boşluğun ortası
            dolap = float(kn[5] or 0); sol = kn[3] == "soldan"
            orta = float(kn[4]) + dolap / 2 + float(kn[7] or 0) * (0 if not kn[6] else 1 if (kn[6] == "saga") == sol else -1)
            t |= {"kenar": (kn[1], kn[2], sol, orta), "dolap": dolap, "yer": (f"{kn[1]}-{kn[2]} ", kn[3] + " ", f"{orta:.0f}")}
        elif y:
            t["yer"] = (y[1], "+" if y[2] == "+" else "-", y[3])
        out.append(t)
    return out


def sahipsiz_onden(metin: str) -> list[str]:
    """Hiçbir eviye / ocak satırına bağlı olmayan 'önden 50' yazıları."""
    metin = _adsiz(metin); x, dolu = _harf(metin or "").replace("\t", " "), [m.span() for m in _KESIM.finditer(metin or "")]
    return [metin[m.start():m.end()] for m in re.finditer(ONDEN, x) if not any(a <= m.start() < b for a, b in dolu)]


def yuvarlak_dikdortgen(cx, cy, w, h, r, aci=0.0):
    g = box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r).buffer(r, quad_segs=4) if r > 0 \
        else box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return affinity.rotate(g, aci, origin=(cx, cy))


def referans_yuvalari(refs: list[dict], tezgah: Polygon):
    """Aynı kenardaki ardışık referans çiftleri -> boşluk yuvası (merkez, kenar yönü, genişlik)."""
    refs = [r for r in refs if not r.get("grup")]     # çok noktalı girinti eviye/ocak yeri göstermez
    yuvalar = []
    kullanilan = set()
    for i, r1 in enumerate(refs):
        for j in range(i + 1, len(refs)):
            r2 = refs[j]
            if i in kullanilan or j in kullanilan:
                continue
            a, b = r1["ayak"], r2["ayak"]
            d = math.dist(a, b)
            ka = r1["kenar"]; yon = math.atan2(ka[1][1] - ka[0][1], ka[1][0] - ka[0][0])
            yon2 = math.atan2(b[1] - a[1], b[0] - a[0])
            if 300 < d < 1500 and _aci((math.cos(yon), math.sin(yon)), (math.cos(yon2), math.sin(yon2))) < 3:
                kullanilan |= {i, j}
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                # kenara dik doğrultuda tezgah derinliği
                nx, ny = -math.sin(yon), math.cos(yon)
                ic = tezgah.intersection(LineString([(mx - nx * 3000, my - ny * 3000), (mx + nx * 3000, my + ny * 3000)]))
                parca = min(getattr(ic, "geoms", [ic]), key=lambda g: g.distance(Point(mx, my)))
                c = parca.centroid
                yuvalar.append({"merkez": (c.x, c.y), "aci": math.degrees(yon) % 180, "genislik": d,
                                "derinlik": parca.length, "refler": (r1["no"], r2["no"])})
    return yuvalar


def is_adi(metin: str) -> str:
    """Nottaki 'İş adı: ...'; satır boşsa boş (alttaki satır ad sayılmaz)."""
    m = re.search(r"^[ \t]*(?:iş|is)[ \t]*ad[ıi][ \t]*[:=][ \t]*(\S[^\n]*)", metin or "", re.I | re.M)
    return m.group(1).strip() if m else ""


# ── 5. Kenar türleri ve paylar (iki projeden: İntema + Esma Hanım) ──
# Alınlı (45° gönye, çizimde kırmızı "45" katmanı) ön kenar: ölçünün ON_TASMA mm dışına taşar.
# Duvar kenarı: montaj payı kadar içeri çekilir; payı kenar uzadıkça artar (≈ 2 mm + 1 mm / 1,3 m).
UZUN_PARCA = r"\buzun\s*parca\s*[:=]?\s*(?:(\d{2,3}(?:[.,]\d+)?)\s*cm\b|(\d{3,4})(?:\s*mm)?\b(?![.,]\d))"      # birimsizse mm
VARSAYILAN_AYAR = {"acik_uc": None, "uzatma": [], "dik_uc": [], "duvar_payi": None, "kalinlik_dus": 0.0, "kesik_sol": [], "kesik_alt": [], "pencere_sol": [], "davlumbaz_sol": None, "kenar_alin": [], "ayak": [], "ek_tezgah": [], "cila": [], "duvar_cizgi": [], "ek_parca": [], "parca_adi": "", "panel_var": [], "panel_kal": None, "ic_kose": 0.0, "pencere_gonye": False, "panel_mm": 0, "davlumbaz": None, "davlumbaz_eksik": False, "davlumbaz_kay": 0.0, "davlumbaz_ust": 500.0, "tas": "", "kalinlik_mm": None, "eviye_montaj": None, "panel_yok": [], "pencere": [], "kesik": [], "panel_h": {}, "panel_not_hatasi": [], "panel_boy": {}, "kenar_tasma": [], "serit_mm": None, "ek_serit": [], "uzun_parca": None, "tasma_hatasi": [], "arka_belli": False, "tasma_belli": False, "alin_kenar": None, "alin_mm": 40, "gonye_payi": 2, "cita_mm": 40, "on_tasma": 10, "plaka": None}


# 'taşma 4-7: 0' kenarın tamamı, 'taşma 5-6: -4/-2' ilk sayı 5, ikinci sayı 6 ucunda. Ardından gelen sayı atlanmaz, satır okunamadı sayılır.
_TS = r"([-–+]?\d+(?:[.,]\d+)?)(?:[ \t]*(mm|cm)\b)?"
KENAR_TASMA = r"tasma[ \t]*(\d+)[ \t]*[-–][ \t]*(\d+)[ \t]*[:=][ \t]*" + _TS + r"(?:[ \t]*/[ \t]*" + _TS + r")?(?![ \t]*[/;&,+x×*]?[ \t]*[-–+]?\d)"


def tasma_oku(m) -> tuple:
    """KENAR_TASMA eşleşmesi: (nokta, nokta, mm ya da (mm, mm))."""
    s = lambda v, b: float(v.replace("–", "-").replace(",", ".")) * (10 if b == "cm" else 1)
    if m[5] is None: return m[1], m[2], s(m[3], m[4])
    u = s(m[3], m[4] or m[6]), s(m[5], m[6] or m[4]); return m[1], m[2], u[0] if u[0] == u[1] else u


def montaj_payi(uzunluk: float) -> float:
    return round(2 + uzunluk / 1300)


def _sade(metin: str) -> str:
    t = (metin or "").replace("İ", "i").lower().translate(str.maketrans("ıçşöüğ", "icsoug"))
    t = re.sub(r"(?<=\d)[ \t]+ve[ \t]+(?=\d)", ", ", t)                              # '3-4 ve 24-26', '8 ve 9'
    return re.sub(r"(?<=\d)[ \t]*[;/&][ \t]*(?=\d+[ \t]*[-–][ \t]*\d)", ", ", t)      # '3-4 / 24-26'


def kalibi_temizle(metin: str) -> tuple[str, list, list]:
    """Not kalıbını ayıkla: '#' sonrası açıklamadır; '___' kalan satır boştur.
    Döner: (temiz metin, boş bırakılan satırlar, yarım doldurulmuş satırlar)."""
    temiz, bos, yarim = [], [], []
    for satir in (metin or "").splitlines():
        s = satir.split("#", 1)[0].rstrip()
        if "__" in s:
            (yarim if re.search(r"\d", s) else bos).append(s.strip()); continue
        if s.strip() or not satir.strip():
            temiz.append(s)
    return "\n".join(temiz).strip(), bos, yarim


def not_noktalari(metin: str) -> tuple[set, set]:
    """Notta elle belirtilen (işaret, kenar) noktaları: 'işaret noktaları: 10, 11, 13' / 'kenar noktaları: 10-11'."""
    t = _sade(metin); out = []
    for ad in ("isaret", "kenar"):
        s = set()
        for m in re.finditer(ad + r"\s*nokta\w*\s*[:=]\s*([0-9\-–, ]+)", t):
            for a, b in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", m.group(1)):
                s |= {str(i) for i in range(int(a), int(b or a) + 1)}
        out.append(s)
    return out[0], out[1]


YAN = r"(?:sol|sag|ust|alt)\b"
KERTIK = r"kertik\b(?! (?:sol|sag) (?:ust|alt) \d)"            # kenar adı olarak 'kertik'; ölçüsü yazılan kertik ayrı bilgidir


def cila_oku(x: str) -> dict | None:
    """'sol 281 ust sagdan 320' -> {'sol': (281, None), 'ust': (320, 'sagdan')}; sayısız yazılan kenarın tamamı cilalıdır.
    Üst kenar iki uçtan da yazılabilir: 'ust soldan 120 ust sagdan 150' -> 'ust' ve 'ust_sag'.
    Yan kenarda sayı üstten aşağı, üst kenarda soldan (ya da 'sağdan') ölçülür. Okunamazsa None."""
    out, i = {}, 0
    for g in re.finditer(r"[ ,]*(sol|sag|ust|alt|kertik)\b(?: (soldan|sagdan)\b)?(?: (\d+(?:[.,]\d+)?)(?: ?mm\b)?)?", x):
        if g[1] == "ust" and "ust" in out and "ust_sag" not in out and g[2] and g[3] and out["ust"][0] and g[2] != out["ust"][1] and g.start() == i:
            iki = {out["ust"][1]: out["ust"], g[2]: (float(g[3].replace(",", ".")), g[2])}; out["ust"], out["ust_sag"] = iki["soldan"], iki["sagdan"]; i = g.end(); continue
        if g.start() != i or g[1] in out or (g[2] and (g[1] in ("sol", "sag", "kertik") or not g[3])) or (g[3] and g[1] == "kertik"): return None
        out[g[1]] = (float(g[3].replace(",", ".")) if g[3] else None, (g[2] or "soldan") if g[3] and g[1] in ("ust", "alt") else None); i = g.end()
    return out if out and not x[i:].strip(" ,") else None


def ek_parca_oku(x: str, asil: str = "") -> dict | None:
    """'ek parça 2 adet 954x110-93 45: alt cila: üst delik 126x67 r5 soldan 50 alttan 200 kertik sağ üst 900x367 köşe sol alt 68x207 ad: pencere sol'
    x: sadeleştirilmiş satır; asil: yazıldığı hali (ad oradan alınır). Okunamazsa None."""
    S, X = r"(\d+(?:[.,]\d+)?)", r" ?[x×*] ?"; s = lambda v: float(v.replace(",", "."))
    ad = re.search(r"\bad ?[:=] ?(.*)$", x); govde = x[:ad.start()].rstrip(" ,") if ad else x
    g = re.match(r"ek parca ?[:=]? ?(?:(\d+) ?adet )?" + S + X + S + r"(?: ?[-–] ?" + S + r")?(?= |$)", govde)
    if not g: return None
    d = {"adet": int(g[1] or 1), "w": s(g[2]), "h": s(g[3]), "h2": s(g[4]) if g[4] else None, "gonye": [], "cila": {}, "delik": [], "kose": [], "ad": "", "duvar": False}
    if ad: a = re.search(r"\bad\s*[:=]\s*(.*)$", asil or x, re.I); d["ad"] = (a or ad).group(1).strip()[:40]
    i = g.end()
    while govde[i:].strip(" ,"):
        r = govde[i:]
        if k := re.match(r"[ ,]*45 ?(?:derece)? ?[:=]? ?((?:(?:" + YAN + "|" + KERTIK + r")[ ,]*)+)", r): d["gonye"] = [y for y in ("alt", "ust", "sol", "sag", "kertik") if y in re.findall(r"\w+", k[1])]
        elif k := re.match(r"[ ,]*duvara\b", r): d["duvar"] = True
        elif k := re.match(r"[ ,]*cila ?[:=]? ?((?:(?:sol\b|sag\b|ust\b|alt\b|" + KERTIK + r")(?: (?:soldan|sagdan)\b)?(?: \d+(?:[.,]\d+)?(?: ?mm\b)?)?[ ,]*)+)", r):
            if (c := cila_oku(k[1])) is None: return None
            d["cila"] = c
        elif k := re.match(r"[ ,]*delik " + S + X + S + r"(?: r ?" + S + r")? soldan " + S + " alttan " + S + r"(?= |,|$)", r): d["delik"].append((s(k[1]), s(k[2]), s(k[3]) if k[3] else 0.0, s(k[4]), s(k[5])))
        elif k := re.match(r"[ ,]*(kertik|kose) (sol|sag) (ust|alt) " + S + X + S + r"(?= |,|$)", r): d["kose"].append((k[1], k[2], k[3], s(k[4]), s(k[5])))
        elif k := re.match(r"[ ,]*oyuk (?:(ust|alt) soldan|(sol|sag) alttan) " + S + " " + S + X + S + r"(?= |,|$)", r): d["kose"].append(("oyuk", k[1] or k[2], s(k[3]), s(k[4]), s(k[5])))
        else: return None
        i += k.end()
    return d


def _adsiz(metin: str) -> str:
    """Ek parçanın adı serbest yazıdır ('eviye altı'); öteki satırların okunmasını karıştırmasın."""
    metin = re.sub(r"^[ \t]*par[çc]a[ \t]*ad[ıi][ \t]*[:=][^\n]*$", "", metin or "", flags=re.I | re.M)
    return re.sub(r"^([ \t]*ek[ \t]*par[çc]a[^\n]*?)\bad[ \t]*[:=][^\n]*$", r"\1", metin, flags=re.I | re.M)


def bosluk_belirtilmis(metin: str) -> tuple[bool, bool]:
    """(eviye/lavabo, ocak) notta anıldı mı; 'eviye yok' / 'boşluk yok' da belirtilmiş sayılır."""
    t = _sade(_adsiz(metin)); yok = bool(re.search(r"bosluk\s*yok", t))
    return yok or bool(re.search(r"eviye|lavabo", t)), yok or "ocak" in t


YUKSEKLIK = r"(?<!yan )panel\w*[ \t]*(?:\d+[ \t]*[-–][ \t]*\d+[ \t]*[:=]?[ \t]*)?yukseklik?\w*[^\n]*"      # panel yüksekliği satırı


def _panel_notlari(t: str) -> tuple[list, list, list, list, dict]:
    """'panel yok: 3-4, 24-26' -> panelsiz duvarlar; 'pencere: 14-19' -> iki nokta arası boşluk;
    'pencere 1200 yer 15-17' / 'pencere 1200 yer 15+400' -> eni ve ortası verilen boşluk.
    'pencere 643 yer 14+220 tezgahtan 285' -> pencere tezgahtan 285 mm yukarıda başlar, altında panel kalır;
    'priz 122x63 yer 18+217 tezgahtan 158' -> alt kenarı tezgahtan 158 mm yukarıda delik;
    'panel yüksekliği 6-8: 120 cm' -> yalnız bu duvarın panel yüksekliği."""
    A = r"(\d+)[ \t]*[-–][ \t]*(\d+)"; LISTE = r"((?:\d+[ \t]*[-–][ \t]*\d+[ \t,]*)+)(?![\dx×*+])"
    yok, pen, hata, kesik, yuk = [], [], [], [], {}
    TEZ = r"tezgah(?:tan|dan)[ \t]*[:=]?[ \t]*(\d+(?:[.,]\d+)?)[ \t]*(cm|mm)?"
    mm = lambda v, b: float(v.replace(",", ".")) * (10 if b == "cm" else 1)
    for m in re.finditer(r"(?<!yan )(?<!yan)panel\w*[ \t]*yok([^\n]*)", t):
        l = re.match(r"[ \t]*[:=]?[ \t]*" + LISTE, m.group(1))
        if l: yok += re.findall(A, l.group(1))
        else: hata.append("Notta 'panel yok' var ama hangi duvar olduğu okunamadı; 'panel yok: 3-4' gibi yazın")
    for m in re.finditer(r"pencere\w*([^\n]*)", t):
        k = m.group(1)
        if re.match(r"[ \t]*[:=]?[ \t]*yok", k): continue
        z = re.search(TEZ, k)
        if z or re.match(r"[ \t]*[:=]?[ \t]*\d+[ \t]*[x×*]", k):       # altında panel kalan pencere
            g = z and re.fullmatch(r"[ \t]*[:=]?[ \t]*(?:(\d{3,4})[ \t]*(?:[x×*][ \t]*(\d{2,4}))?[ \t]*(?:mm)?[ \t]*yer[ \t]*)?(\d+)[ \t]*([-–+])[ \t]*(\d+)[ \t,]*", k[:z.start()])
            if not g or (g.group(4) == "+" and not g.group(1)) or re.search(r"\d", k[z.end():]):
                hata.append(f"Notta 'pencere{k.rstrip()}' okunamadı; 'pencere 643 yer 14+220 tezgahtan 285' gibi yazın (285: tezgahtan pencerenin altına mm)"); continue
            kesik.append(("pencere", g.group(1) and float(g.group(1)), g.group(2) and float(g.group(2)), g.group(3), "+" if g.group(4) == "+" else "-", g.group(5), mm(*z.groups())))
            continue
        e = re.match(r"[ \t]*[:=]?[ \t]*(\d{3,4})[ \t]*(?:mm)?[ \t]*yer[ \t]*(\d+)[ \t]*([-–+])[ \t]*(\d+)", k)
        l = re.match(r"[ \t]*[:=]?[ \t]*" + LISTE, k)
        if e: pen.append((float(e.group(1)), e.group(2), "+" if e.group(3) == "+" else "-", e.group(4)))
        elif l: pen += [(None, a, "-", b) for a, b in re.findall(A, l.group(1))]
        else: hata.append("Notta pencere var ama yeri okunamadı; 'pencere: 14-19' ya da 'pencere 1200 yer 15+400' gibi yazın")
    for m in re.finditer(r"\bpriz\w*([^\n]*)", t):
        k = m.group(1)
        if re.match(r"[ \t]*[:=]?[ \t]*(?:deli\w*[ \t]*)?yok", k): continue
        g = re.fullmatch(r"(?:[ \t]*deli\w*)?[ \t]*[:=]?[ \t]*(\d{2,3})[ \t]*[x×*][ \t]*(\d{2,3})[ \t]*(?:mm)?[ \t]*yer[ \t]*(\d+)[ \t]*([-–+])[ \t]*(\d+)[ \t,]*" + TEZ + r"[ \t.]*", k)
        if g: kesik.append(("priz", float(g.group(1)), float(g.group(2)), g.group(3), "+" if g.group(4) == "+" else "-", g.group(5), mm(g.group(6), g.group(7))))
        else: hata.append(f"Notta 'priz{k.rstrip()}' okunamadı; her delik için ayrı satıra 'priz 122x63 yer 18+217 tezgahtan 158' gibi yazın (158: tezgahtan deliğin altına mm)")
    for m in re.finditer(YUKSEKLIK, t):
        g = re.match(r"panel\w*[ \t]*(?:yukseklik\w*|yuksekligi)?[ \t]*[:=]?[ \t]*" + A + r"[ \t]*(?:yukseklik\w*|yuksekligi)?[ \t]*[:=]?[ \t]*(\d+(?:[.,]\d+)?)[ \t]*(cm|mm)\b", m.group(0))
        if g: yuk[(g.group(1), g.group(2))] = mm(g.group(3), g.group(4))
        else: hata.append(f"Notta '{m.group(0).strip()}' okunamadı; bütün duvarlar için 'tezgah arası 60 cm', tek duvar için 'panel yüksekliği 6-8: 120 cm' yazın")
    return yok, pen, hata, kesik, yuk


def _kagit_notlari(t: str, metin: str = "") -> tuple[str, dict, list]:
    """Ölçü kağıdındaki gibi yazılan satırlar (soldan / üstten ölçü, eğik panel, kenar başına alın). Döner: (kalan metin, ayar, hatalar)."""
    S, B, A = r"(\d+(?:[.,]\d+)?)", r"[ \t]*(cm|mm)?", r"(\d+)[ \t]*[-–][ \t]*(\d+)"
    mm = lambda v, b=None: float(v.replace(",", ".")) * (10 if b == "cm" else 1)
    ay = {k: [] for k in ("dik_uc", "kesik_sol", "kesik_alt", "pencere_sol", "kenar_alin", "ayak", "ek_tezgah", "cila", "duvar_cizgi", "ek_parca", "panel_var")}; ay["panel_ucu"] = {}
    kalan, hata = [], []
    ORNEK = (("duvar pay", "duvar payı 5 mm"), ("kalinlik dus", "kalınlık düş 3,8 cm"), ("kertik", "kertik 45x315 duvar 9-12 soldan 0"),
             ("ayak", "ayak 9-11: 595x909"), ("ek tezgah", "ek tezgah 600x435 alın ön sol"), ("cila", "cila duvar 15-19 sol üst 212"),
             ("duvar cizgi", "duvar çizgisi 13-14"), ("uc dik", "uç dik: 16-17"), ("panel var", "panel var: 22-23"), ("panel kalinlig", "panel kalınlığı 20 mm"),
             ("ic kose", "iç köşe r5"), ("pencere kenar", "pencere kenarı 45"))
    asil = (metin or t).splitlines(); asil = asil if len(asil) == len(t.splitlines()) else t.splitlines()
    for satir, yazilan in zip(t.splitlines(), asil):
        x = re.sub(r"[ \t]+", " ", satir).strip(" .")
        def m(k): return re.fullmatch(k, x)
        if g := m(r"duvar pay\w* ?[:=]? ?" + S + B): ay["duvar_payi"] = mm(*g.groups())
        elif g := m(r"kalinlik dus\w* ?[:=]? ?" + S + B): ay["kalinlik_dus"] = mm(*g.groups())
        elif g := m(r"uc dik ?[:=]? ?" + A): ay["dik_uc"].append(g.groups())
        elif g := m(r"duvar cizgi\w* ?[:=]? ?" + A): ay["duvar_cizgi"].append(g.groups())
        elif g := m(r"alin " + A + r" ?[:=] ?" + S + B): ay["kenar_alin"].append((g[1], g[2], mm(g[3], g[4])))
        elif g := m(r"ayak (?:" + A + r" ?[:=]? ?)?" + S + " ?[x×*] ?" + S): ay["ayak"].append((g[1], g[2], mm(g[3]), mm(g[4])))
        elif g := m(r"priz (\d) ?'? ?l[iu] duvar " + A + " soldan " + S + B + " ustten " + S + B):
            ay["kesik_sol"].append(("priz", int(g[1]), None, g[2], g[3], mm(g[4], g[5]), mm(g[6], g[7])))
        elif g := m(r"priz " + S + " ?[x×*] ?" + S + " duvar " + A + " soldan " + S + B + " ustten " + S + B):
            ay["kesik_sol"].append(("priz", mm(g[1]), mm(g[2]), g[3], g[4], mm(g[5], g[6]), mm(g[7], g[8])))
        elif g := m(r"priz (\d) ?'? ?l[iu] duvar " + A + " soldan " + S + B + " tezgahtan " + S + B):
            ay["kesik_alt"].append(("priz", int(g[1]), None, g[2], g[3], mm(g[4], g[5]), mm(g[6], g[7])))
        elif g := m(r"(priz|pencere) " + S + " ?[x×*] ?" + S + " duvar " + A + " soldan " + S + B + " tezgahtan " + S + B):
            ay["kesik_alt"].append((g[1], mm(g[2]), mm(g[3]), g[4], g[5], mm(g[6], g[7]), mm(g[8], g[9])))
        elif g := m(r"pencere " + S + " duvar " + A + " soldan " + S + B + "(?: tezgahtan " + S + B + ")?"):
            if g[6]: ay["kesik_alt"].append(("pencere", mm(g[1]), None, g[2], g[3], mm(g[4], g[5]), mm(g[6], g[7])))
            else: ay["pencere_sol"].append((mm(g[1]), g[2], g[3], mm(g[4], g[5])))
        elif g := m(r"davlumbaz " + S + "(?: ?[x×*] ?" + S + ")? duvar " + A + " soldan " + S + B):
            ay["davlumbaz_sol"] = (mm(g[1]), mm(g[2] or "200"), g[3], g[4], mm(g[5], g[6]))
        elif g := m(r"kertik " + S + " ?[x×*] ?" + S + " duvar " + A + " soldan " + S + B):
            ay["kesik_sol"].append(("kertik", mm(g[1]), mm(g[2]), g[3], g[4], mm(g[5], g[6]), 0.0))
        elif g := m(r"ek tezgah " + S + "(?: ?/ ?" + S + ")? ?[x×*] ?" + S + r"(?: alin((?: (?:on|arka|sol|sag))+))?"):
            ay["ek_tezgah"].append((mm(g[1]), mm(g[2] or g[1]), mm(g[3]), set((g[4] or "").split())))
        elif (g := m(r"cila duvar " + A + r" ([a-z].*)")) and (c := cila_oku(g[3])): ay["cila"].append((g[1], g[2], c))
        elif g := m(r"panel\w* var ?[:=]? ?(\d+ ?[-–] ?\d+(?: ?, ?\d+ ?[-–] ?\d+)*)"): ay["panel_var"] += re.findall(r"(\d+) ?[-–] ?(\d+)", g[1])
        elif g := m(r"panel\w* kalinlig\w* ?[:=]? ?" + S + B): ay["panel_kal"] = mm(*g.groups())
        elif re.match(r"parca adi ?[:=] ?\S", x): ay["parca_adi"] = re.split(r"[:=]", yazilan, maxsplit=1)[1].split("#")[0].strip()[:30]
        elif g := m(r"ic kose\w* ?[:=]? ?r ?" + S + r"(?: ?mm)?"): ay["ic_kose"] = mm(g[1])
        elif m(r"pencere kenar\w* ?[:=]? ?(?:45|gonye\w*)(?: ?derece)?"): ay["pencere_gonye"] = True
        elif (e := ek_parca_oku(x, yazilan)) and (len(e["gonye"]) + len(e["cila"]) + len(e["delik"]) + len(e["kose"]) or e["ad"] or e["h2"] or e["duvar"]): ay["ek_parca"].append(e)
        elif re.match(r"ek parca.*(?:\b(?:45|cila|delik|kertik|kose|oyuk|ad|duvara)\b)", x): hata.append(f"Notta '{x}' okunamadı; 'ek parça 954x110-93 45: alt cila: üst ad: pencere sol' ya da 'ek parça 2357x1065 delik 881x491 r5 soldan 738 alttan 85' gibi yazın")
        elif g := m(r"panel\w* yukseklik?\w* " + A + r" ?[:=]? ?" + S + " ?[-–] ?" + S + " ?(cm|mm)"):
            ay["panel_ucu"][(g[1], g[2])] = (mm(g[3], g[5]), mm(g[4], g[5]))
        elif o := next((o for k, o in ORNEK if x.startswith(k)), None) or ("priz 4'lü duvar 8-12 soldan 2350 üstten 340" if re.match(r"priz.*\bduvar\b", x) else None) \
                or ("pencere 643 duvar 8-12 soldan 1200 tezgahtan 285" if re.match(r"pencere.*\bduvar\b", x) else None) \
                or ("davlumbaz 700 duvar 8-12 soldan 900" if re.match(r"davlumbaz.*\bduvar\b", x) else None) \
                or ("alın 17-18: 155 mm" if re.match(r"alin \d+ ?[-–] ?\d+", x) else None):
            hata.append(f"Notta '{x}' okunamadı; '{o}' gibi yazın")
        else: kalan.append(satir)
    return "\n".join(kalan), ay, hata


def not_ayarlari(metin: str) -> dict:
    ay = dict(VARSAYILAN_AYAR)
    t, kagit, kagit_hata = _kagit_notlari(_sade(metin), metin)
    ucu = kagit.pop("panel_ucu"); ay.update(kagit)
    if re.search(r"alin\s*yok|alinsiz", t):
        ay["alin_kenar"] = set()
    m = re.search(r"alin\s*kenar\w*\s*[:=]\s*([0-9\-–, ]+)", t)
    if m:
        ciftler = set()
        for parca in re.split(r"[,\s]+", m.group(1).strip()):
            r = re.match(r"(\d+)\s*[-–]\s*(\d+)$", parca)
            if r:
                a, b = int(r.group(1)), int(r.group(2))
                if b > a:                         # 23-26: 23-24, 24-25, 25-26
                    ciftler |= {(str(i), str(i + 1)) for i in range(a, b)}
                else:                             # 6-1: tek kenar (son noktadan ilk noktaya kapanış)
                    ciftler.add((str(a), str(b)))
        ay["alin_kenar"] = {tuple(sorted(c)) for c in ciftler}
    m = re.search(r"alin\s*(?:yuksekli\w*)?\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    ay["alin_belli"] = bool(m)
    if m: ay["alin_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1)
    m = re.search(r"(?:arka\s*)?cita\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    if m: ay["cita_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1)
    if re.search(r"(cita|arka)\s*yok", t): ay["cita_mm"] = 0
    m = re.search(r"tezgah\s*arasi\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    if m:                                     # duvar paneli varsa arka çıta kesilmez
        ay["panel_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1); ay["cita_mm"] = 0
    ay["arka_belli"] = bool(re.search(r"cita|arka\s*yok|tezgah\s*arasi", t))
    m = re.search(r"davlumbaz\s*(\d{3,4})(?:\s*[x×*]\s*(\d{2,4}))?\s*yer\s*(\d+)\s*([-–+])\s*(\d+)", t)
    ay["davlumbaz_eksik"] = "davlumbaz" in t and not m and not ay["davlumbaz_sol"] and not re.search(r"davlumbaz\s*[:=]?\s*yok", t)
    if m: ay["davlumbaz"] = (float(m.group(1)), float(m.group(2) or 200), m.group(3), m.group(3) if m.group(4) == "+" else m.group(5))
    if m and m.group(4) == "+": ay["davlumbaz_kay"] = float(m.group(5))
    u = re.search(r"davlumbaz\s*ustu\s*[:=]?\s*(?:(\d+(?:[.,]\d+)?)\s*(cm|mm)|yok)", t)
    if u: ay["davlumbaz_ust"] = float(u.group(1).replace(",", ".")) * (10 if u.group(2) == "cm" else 1) if u.group(1) else 0.0
    u = re.search(r"\btas\b(?:\s*adi)?[ \t]*[:=]?[ \t]*([^\n]*?)(\d+(?:[.,]\d+)?)[ \t]*(cm|mm)", t)
    h = re.search(r"\bta[şs]\b(?:\s*ad[ıi])?[ \t]*[:=]?[ \t]*([^\n]+)", _adsiz(metin), re.I)
    if u: ay["tas"] = (h or u).group(1).strip(); ay["kalinlik_mm"] = float(u.group(2).replace(",", ".")) * (10 if u.group(3) == "cm" else 1)
    ay["eviye_montaj"] = "alttan" if "alttan" in t else "ustten" if "ustten" in t else None
    ay["panel_yok"], ay["pencere"], ay["panel_not_hatasi"], ay["kesik"], ay["panel_h"] = _panel_notlari(t)
    ay["panel_not_hatasi"] = kagit_hata + ay["panel_not_hatasi"]
    ay["panel_h"] = {k: v - ay["kalinlik_dus"] for k, v in ay["panel_h"].items()}      # kağıtta dolap üstünden ölçülmüş: tezgah kalınlığı düşer
    ay["panel_h"].update({k: tuple(h - ay["kalinlik_dus"] for h in v) for k, v in ucu.items()})
    if ay["panel_mm"]: ay["panel_mm"] -= ay["kalinlik_dus"]
    if re.search(r"acik\s*uc\w*\s*[:=]?\s*yok", t): ay["acik_uc"] = set()
    m = re.search(r"acik\s*uc\w*\s*[:=]\s*([0-9\-–, ]+)", t)
    if m:
        ay["acik_uc"] = {c for a, b in re.findall(r"(\d+)\s*[-–]\s*(\d+)", m.group(1))
                         for c in ([(a, b)] if int(b) < int(a) else [(str(i), str(i + 1)) for i in range(int(a), int(b))])}      # 22-1: son noktadan ilk noktaya
    ay["uzatma"] = [(a, b, float(u)) for a, b, u in re.findall(r"uzat\w*\s*[:=]?\s*(\d+)\s*[-–]\s*(\d+)\s*[:=]?\s*(\d+)", t)]
    A = r"(\d+)[ \t]*[-–][ \t]*(\d+)"
    ay["panel_boy"] = {(a, b): [float(x) for x in re.findall(r"\d+", l)]
                       for a, b, l in re.findall(r"(?<!yan )panel\w*[ \t]*" + A + r"[ \t]*[:=][ \t]*(\d+(?:[ \t]*\+[ \t]*\d+)*)", t)}
    for m in re.finditer(r"(?<!yan )panel\w*[ \t]*[:=]?[ \t]*\d[^\n]*", t):
        if not re.match(r"panel\w*[ \t]*" + A + r"[ \t]*[:=][ \t]*\d", m.group(0)) and not re.match(YUKSEKLIK, m.group(0)):
            ay["panel_not_hatasi"].append(f"Notta '{m.group(0).strip()}' okunamadı; 'panel 3-4: 700' ya da 'panel 5-12: 613+2874' gibi yazın")
    ay["kenar_tasma"] = [tasma_oku(m) for m in re.finditer(KENAR_TASMA, t)]
    if len(re.findall(r"tasma[ \t]*\d+[ \t]*[-–][ \t]*\d+", t)) != len(ay["kenar_tasma"]):
        ay["tasma_hatasi"] = ["Notta kenara özel taşma okunamadı; 'taşma 4-7: 0', iki ucu farklıysa 'taşma 5-6: -4/-2' gibi yazın"]
    m = re.search(r"alin\s*serid\w*\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)", t)
    if m: ay["serit_mm"] = float(m.group(1).replace(",", ".")) * (10 if m.group(2) == "cm" else 1)
    ay["ek_serit"] = [(int(n or 1), float(u), float(e.replace(",", "."))) for n, u, e in
                       re.findall(r"(?:serit|ek\s*parca)\s*[:=]?\s*(?:(\d+)\s*adet\s*)?(\d{2,4})\s*[x×*]\s*(\d+(?:[.,]\d+)?)", t)]
    for m in re.finditer(r"ek[ \t]*parca[^\n]*", t):
        if not re.match(r"ek[ \t]*parca[ \t]*[:=]?[ \t]*(\d+[ \t]*adet[ \t]*)?\d{2,4}[ \t]*[x×*][ \t]*\d", m.group(0)):
            ay["panel_not_hatasi"].append(f"Notta '{m.group(0).strip()}' okunamadı; 'ek parça 880x70' ya da 'ek parça 2 adet 880x70' gibi yazın")
    m = re.search(UZUN_PARCA, t)
    if m: ay["uzun_parca"] = float(m.group(1).replace(",", ".")) * 10 if m.group(1) else float(m.group(2))
    m = re.search(r"on\s*tasma\s*(\d+)(?!\d|[ \t]*[-–][ \t]*\d)", t)
    if m: ay["on_tasma"] = float(m.group(1)); ay["tasma_belli"] = True
    m = re.search(r"plaka\s*(\d{3,4})\s*[x×*]\s*(\d{3,4})", t)
    if m: ay["plaka"] = (float(m.group(1)), float(m.group(2)))
    return ay


def kenar_turleri(poly: Polygon, P: list[tuple], N: list[str], alin: set | None):
    """Son konturun her kenarını, üzerine düşen ham ölçü çiftlerine göre 'alin' / 'duvar' sayar."""
    pts = list(poly.exterior.coords)[:-1]
    ciftler = [(P[i], P[(i + 1) % len(P)], tuple(sorted((N[i], N[(i + 1) % len(N)])))) for i in range(len(P))]
    turler = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        L = math.dist(a, b)
        tur = "duvar"
        if alin and L > 1:
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            for p, q, ad in ciftler:
                if ad not in alin:
                    continue
                dp = abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux); dq = abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux)
                tp = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy; tq = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                if dp < 60 and dq < 60 and max(tp, tq) > 0 and min(tp, tq) < L:
                    tur = "alin"; break
        turler.append(tur)
    return turler


def kenar_otele(poly: Polygon, turler: list[str], on_tasma: float) -> Polygon:
    """Alın kenarlarını dışa, duvar kenarlarını içe kaydırır (köşeler yeni çizgilerin kesişimi)."""
    if not poly.exterior.is_ccw:
        raise ValueError("CCW bekleniyor")
    pts = list(poly.exterior.coords)[:-1]; n = len(pts)
    cizgi = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]; L = math.dist(a, b)
        d = on_tasma if turler[i] == "alin" else -montaj_payi(L)
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L          # CCW için dış normal
        cizgi.append(((a[0] + nx * d, a[1] + ny * d), (b[0] + nx * d, b[1] + ny * d)))
    yeni = []
    for i in range(n):
        k = _kesisim(*cizgi[i - 1], *cizgi[i])
        yeni.append(k if k and math.dist(k, pts[i]) < 200 else cizgi[i][0])
    q = Polygon(yeni)
    return q if q.is_valid else poly
