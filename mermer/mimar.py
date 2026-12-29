"""Mimar motoru: temizlenmiş Leica noktalarından tezgah konturu, ön/duvar kenarları ve kesim parçaları.

Beş gerçek işin (İntema, Zeyden, Lavinia, Onur, Marmaris) mimar finaliyle karşılaştırılarak çıkarılan kurallar:
 1. Ana kenarlar: kontur yalnız uzun yatay/düşey ölçü koşularından kurulur; köşe pahları (lazer köşeye giremez)
    komşu iki kenarın kesişimine uzatılır. Aynı yönde kayan iki koşu arasında gerçek basamak bırakılır.
 2. Kenar eğimi: kenar eksene zorlanmaz, en çok ölçü uzunluğunun oturduğu doğruya konur. Kısa duvar da
    noktaları tek doğrudaysa 5 dereceye kadar eğik kalır (Alpesin).
 3. Ön kenar: Disto ölçüsü ön iç köşede başlar ve biter; o köşeden iki yana, ilk dış köşeye kadar ön (alın) kenardır.
 4. Köşe: L'de köşeyi kısa kol, U'da orta kol alır; ek, köşeyi alan kolun ön çizgisinin uzantısıdır.
 5. Çapraz ek: ön iç köşenin karşısında duvarda da iç köşe varsa ve aradaki mesafe düz ekten kısaysa ek ikisini birleştirir.
 6. Plakadan uzun kol: uzun parça plakadan yaklaşık 15 cm kısa tutulur ve boşlukları içerir.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import split

ANA_MIN = 150.0        # mm: bundan kısa koşu ana kenar sayılmaz
EKSEN_TOL = 12.0       # derece
BASAMAK_MIN = 30.0     # mm: aynı yöndeki iki koşu arası fark bundan küçükse tek kenardır
KAPANIS_TOL = 3.0      # derece: ölçülmemiş kapanış çizgisi ancak eksene bu kadar yakınsa kenar sayılır
UYUM_ON, UYUM = 5.0, 10.0   # mm: noktanın kenar doğrusuna uyma payı (ön kenarda uçtaki sapan nokta sayılmaz)
EGIM_MAX = 2.5         # derece: daha eğik kısa kenar düzlenir
DUVAR_EGIM_MAX = 5.0   # derece: noktaları tek doğruda olan kısa duvar buraya kadar ölçüldüğü gibi eğik kalır (Alpesin 4-5: 3,4°)
DUVAR_UYUM = 3.0       # mm: "tek doğruda" payı; lazerin kendi hatası 1-2 mm
KOSE_UYARI = 350.0     # mm: bundan uzun pah köşeye çevrilirse uyarılır
CAPRAZ_ORAN = 0.8
UZUN_PAY = 150.0       # mm
BOSLUK_PAY = 100.0


@dataclass
class Kenar:
    sinif: str                     # "H" | "V" (ölçünün ana eksenine göre)
    yon: int                       # +1 / -1
    p: tuple                       # doğru üzerinde nokta
    d: tuple                       # birim yön (gidiş yönünde)
    adlar: list = field(default_factory=list)
    on: bool = False               # ön (oda tarafı) kenar
    basamak: bool = False          # iki koşu arasındaki kısa bağlantı


@dataclass
class Kontur:
    kenarlar: list
    poly: Polygon
    uyarilar: list
    on_bulundu: bool               # ön kenarlar ölçüden otomatik bulundu mu


def _kes(p, d, q, e):
    c = d[0] * e[1] - d[1] * e[0]
    if abs(c) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / c
    return (p[0] + t * d[0], p[1] + t * d[1])


def _uzaklik(p, d, q):             # işaretli: gidiş yönünün soluna +
    return d[0] * (q[1] - p[1]) - d[1] * (q[0] - p[0])


def geri_donusleri_at(P, N):
    """Aynı çizgi üzerinde geri dönen ölçüm (operatör geri gelmiş) ve iğne gibi çıkıntılar: uç nokta atılır."""
    P, N, atilan = list(P), list(N), []
    i = 0
    while i < len(P) and len(P) > 4:
        a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
        u, v = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        if lu > 1 and lv > 1:
            aci = math.degrees(math.acos(max(-1, min(1, (u[0] * v[0] + u[1] * v[1]) / (lu * lv)))))
            if aci < 15 and min(lu, lv) > 60:
                atilan.append(N[i]); del P[i]; del N[i]; i = max(0, i - 2); continue
        i += 1
    return P, N, atilan


UC_MIN, UC_MAX = 100.0, 400.0   # mm: ön kenarın dışında ölçülen uç yüzünün boyu


def uc_olcusu(P, N):
    """Tezgahın dayandığı boy dolabının yanı çoğu zaman ön kenarın dışında ölçülür (gizea 2: 4-5, 3: 4-5, 4: 23-24).
    Bu iki nokta tezgahın köşesi değil, ucun çizgisidir: uç duvara dik, odaya en yakın değil tezgaha en yakın noktadan geçer.
    İki nokta, tezgahın içinde aynı çizgi üstüne taşınır. Döner: (P, N, [(ad, ad), ...])."""
    P, N, bulunan = list(P), list(N), []
    for _ in range(2):                                   # iki gidiş yönünde de aranır
        i = 0
        while i < len(P) and len(P) > 6:
            n = len(P); ix = [(i + k) % n for k in range(6)]
            a0, a, b, c, e, e1 = (P[k] for k in ix); i += 1
            lf, lg, lw = math.dist(a0, a), math.dist(b, c), math.dist(e, e1)
            if lf < 300 or lw < 300 or not UC_MIN <= lg <= UC_MAX:
                continue
            f = ((a[0] - a0[0]) / lf, (a[1] - a0[1]) / lf); w = ((e[0] - e1[0]) / lw, (e[1] - e1[1]) / lw)
            if f[0] * w[0] + f[1] * w[1] < math.cos(math.radians(EKSEN_TOL)):
                continue                                  # karşıdaki koşu ön kenara paralel duvar değil
            if abs(((c[0] - b[0]) * w[0] + (c[1] - b[1]) * w[1]) / lg) > math.sin(math.radians(EKSEN_TOL)):
                continue                                  # b-c duvara dik değil
            s = 1 if _uzaklik(a, f, e) > 0 else -1
            ic = [s * _uzaklik(a, f, q) for q in (b, c)]; ileri = [(q[0] - a[0]) * f[0] + (q[1] - a[1]) * f[1] for q in (b, c)]
            if not 300 < s * _uzaklik(a, f, e) < 1200 or max(ic) > 10 or min(ic) > -60 or not all(-10 < v < 300 for v in ileri):
                continue
            q0 = b if ic[0] > ic[1] else c; dik = (-w[1], w[0])
            u, v = _kes(q0, dik, a, f), _kes(q0, dik, e, w)
            L = math.dist(u, v); t = ((v[0] - u[0]) / L, (v[1] - u[1]) / L)
            g1, g2 = max(60, 0.3 * math.dist(u, a)), max(60, 0.3 * math.dist(v, e))
            if L - g1 - g2 < ANA_MIN:
                continue
            P[ix[2]] = (u[0] + t[0] * g1, u[1] + t[1] * g1); P[ix[3]] = (v[0] - t[0] * g2, v[1] - t[1] * g2)
            bulunan.append((N[ix[2]], N[ix[3]]))
        P, N = P[::-1], N[::-1]
    return P, N, bulunan


def _dogru(kosu, eks, on, sol_ic, dik=False):
    """Koşunun doğrusu: mimar gibi koşunun ilk ve son noktasından geçer; doğruya uymayan uç nokta atlanır."""
    uyum = UYUM_ON if on else UYUM
    parcalar = [(a, b) for a, b in kosu["seg"]]
    noktalar = list(dict.fromkeys(q for s in parcalar for q in s))
    en = None
    for i in range(len(noktalar)):
        for j in range(i + 1, len(noktalar)):
            L = math.dist(noktalar[i], noktalar[j])
            if L < 60:
                continue
            d = ((noktalar[j][0] - noktalar[i][0]) / L, (noktalar[j][1] - noktalar[i][1]) / L)
            uyan = sum(math.dist(a, b) for a, b in parcalar
                       if abs(_uzaklik(noktalar[i], d, a)) < uyum and abs(_uzaklik(noktalar[i], d, b)) < uyum)
            if en is None or uyan > en[0] + 1 or (uyan > en[0] - 1 and L > en[1]):
                en = (uyan, L, noktalar[i], d)
    _, _, p, d = en
    if d[0] * eks[0] + d[1] * eks[1] < 0:
        d = (-d[0], -d[1])
    sapma = math.degrees(math.asin(max(-1, min(1, eks[0] * d[1] - eks[1] * d[0]))))
    boy = sum(math.dist(a, b) for a, b in parcalar)
    # eğik duvar düzlenirse taş bir ucunda duvarın içine girer; noktaları dağınıksa (İntema 33-35) eğim ölçü değil köşe pahıdır
    egik_duvar = not on and abs(sapma) <= DUVAR_EGIM_MAX and all(abs(_uzaklik(p, d, q)) <= DUVAR_UYUM for q in noktalar)
    duz = dik or (abs(sapma) > EGIM_MAX and boy < 900 and not egik_duvar)
    if duz:
        d = eks
    if duz:                                          # dışa doğru (iç taraf solda ise dış sağdadır) en uçtaki nokta
        w = [_uzaklik(p, d, q) for q in noktalar]
        k = (max(w) if dik else min(w)) if sol_ic else (min(w) if dik else max(w))     # 'uç dik' notu: içteki nokta
        p = (p[0] - d[1] * k, p[1] + d[0] * k)
    return p, d


def kontur_kur(P: list, N: list, teta: float, kapali: bool = False, dik_uc=()) -> Kontur | None:
    """Temiz (işaretsiz) noktalardan kontur. Kurulamıyorsa None (eski yöntem kullanılır)."""
    n = len(P)
    if n < 4:
        return None
    alan = sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n))
    ters = alan < 0
    if ters:                                         # saat yönünün tersine çevir: iç taraf hep solda
        P, N = P[::-1], N[::-1]
    son_ilk = n - 1                                  # kapanış parçası P[n-1] -> P[0]
    t = math.radians(teta); ex, ey = (math.cos(t), math.sin(t)), (-math.sin(t), math.cos(t))

    def sinif(a, b, tol):
        L = math.dist(a, b)
        if L < 1: return None
        x = ((b[0] - a[0]) * ex[0] + (b[1] - a[1]) * ex[1]) / L; y = ((b[0] - a[0]) * ey[0] + (b[1] - a[1]) * ey[1]) / L
        s = math.sin(math.radians(tol))
        if abs(y) < s: return ("H", 1 if x > 0 else -1)
        if abs(x) < s: return ("V", 1 if y > 0 else -1)
        return None

    kosular = []
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        c = sinif(a, b, KAPANIS_TOL if i == son_ilk and not kapali else EKSEN_TOL)
        if kosular and c and kosular[-1]["c"] == c and kosular[-1]["son"] == i:
            k = kosular[-1]; k["seg"].append((a, b)); k["ad"].append(N[(i + 1) % n]); k["son"] = i + 1
        elif c:
            kosular.append({"c": c, "seg": [(a, b)], "ad": [N[i], N[(i + 1) % n]], "bas": i, "son": i + 1})
    if len(kosular) > 1 and kosular[0]["c"] == kosular[-1]["c"] and kosular[0]["bas"] == 0 and kosular[-1]["son"] == n:
        s = kosular.pop(); kosular[0] = {"c": s["c"], "seg": s["seg"] + kosular[0]["seg"], "ad": s["ad"] + kosular[0]["ad"][1:],
                                         "bas": s["bas"], "son": kosular[0]["son"]}
    boy = lambda k: sum(math.dist(a, b) for a, b in k["seg"])
    kosular = [k for k in kosular if boy(k) >= ANA_MIN]
    if len(kosular) < 3:
        return None

    # aynı yönde, farkı küçük ardışık koşular tek kenardır
    dis = lambda k, q: (q[0] * ey[0] + q[1] * ey[1]) if k["c"][0] == "H" else (q[0] * ex[0] + q[1] * ex[1])
    def duzey(k):
        return sum(math.dist(a, b) * (dis(k, a) + dis(k, b)) / 2 for a, b in k["seg"]) / boy(k)
    i = 0
    while i < len(kosular) and len(kosular) > 3:
        k, m = kosular[i], kosular[(i + 1) % len(kosular)]
        if k is not m and k["c"] == m["c"] and min(abs(duzey(k) - duzey(m)), abs(dis(k, k["seg"][-1][1]) - dis(m, m["seg"][0][0]))) < BASAMAK_MIN:
            k["seg"] += m["seg"]; k["ad"] += [x for x in m["ad"] if x not in k["ad"]]; k["son"] = m["son"]
            del kosular[(i + 1) % len(kosular)]
            i = max(0, i - 1)
        else:
            i += 1
    m = len(kosular)

    # ön kenarlar: kapanış parçasının iki yanındaki koşulardan dış köşeye kadar
    onde = [False] * m
    son_i = max(range(m), key=lambda j: kosular[j]["son"] if kosular[j]["son"] <= n else -1)
    ilk_i = (son_i + 1) % m
    donus = lambda a, b: 0 if a["c"][0] == b["c"][0] else (
        1 if (a["c"][0] == "H") == (a["c"][1] == b["c"][1]) else -1)      # +1 dış köşe (sola dönüş), -1 iç köşe
    on_bulundu = not kapali and donus(kosular[son_i], kosular[ilk_i]) == -1
    if on_bulundu:
        for bas, adim in ((ilk_i, 1), (son_i, -1)):
            j = bas
            for _ in range(m):
                onde[j] = True
                s = (j + adim) % m
                a, b = (kosular[j], kosular[s]) if adim == 1 else (kosular[s], kosular[j])
                if onde[s] or donus(a, b) == 1 or (a["c"][0] == b["c"][0] and a["c"][1] != b["c"][1]):
                    break
                j = s

    if not on_bulundu and not kapali:                # ölçü ön kenarın ortasında başlayıp bitmiş: kapanış çizgisi ön kenarın kendisi
        bas = next((j for j, k in enumerate(kosular) if k["son"] == n or k["bas"] > k["son"]), None)
        if bas is not None:
            aday, ic = {bas}, 0
            for adim in (1, -1):
                j = bas
                while len(aday) < m:
                    s = (j + adim) % m; a, b = (kosular[j], kosular[s]) if adim == 1 else (kosular[s], kosular[j])
                    if s in aday or donus(a, b) != -1:
                        break
                    aday.add(s); ic += 1; j = s
            if ic:
                on_bulundu = True; onde = [j in aday for j in range(m)]

    kenarlar, uyarilar = [], []
    eksen = lambda k: ((ex if k["c"][0] == "H" else ey)[0] * k["c"][1], (ex if k["c"][0] == "H" else ey)[1] * k["c"][1])
    uzunlar = {j: _dogru(k, eksen(k), onde[j], True)[1] for j, k in enumerate(kosular) if boy(k) >= 900}
    egik = any(abs(eksen(kosular[j])[0] * u[1] - eksen(kosular[j])[1] * u[0]) > math.sin(math.radians(2)) for j, u in uzunlar.items())
    for j, k in enumerate(kosular):
        eks = eksen(k); dik = any(x in k["ad"] and y in k["ad"] for x, y in dik_uc)
        if boy(k) < 900:                             # kolları dik olmayan mutfak: kısa kenar ortak eksene değil, uzun duvarlara göre dik/paralel
            ref = []
            for i2, u in uzunlar.items():
                komsu = i2 in (j - 1 if j else m - 1, (j + 1) % m)
                if komsu and kosular[i2]["c"][0] != k["c"][0] and not (dik and onde[i2]):
                    ref.append((-u[1], u[0]))
                elif kosular[i2]["c"][0] == k["c"][0] and not dik:
                    ref.append(u)
            ref = [v if v[0] * eks[0] + v[1] * eks[1] > 0 else (-v[0], -v[1]) for v in ref]
            if ref and (dik or egik):
                q0, q1 = k["seg"][0][0], k["seg"][-1][1]; L0 = math.dist(q0, q1) or 1.0
                eks = max(ref, key=lambda v: (v[0] * (q1[0] - q0[0]) + v[1] * (q1[1] - q0[1])) / L0)
        p, d = _dogru(k, eks, onde[j], True, dik)
        kenarlar.append(Kenar(k["c"][0], k["c"][1], p, d, k["ad"], onde[j]))
    tum = []
    for j in range(m):                               # paralel komşular arasına dik bağlantı
        k, s = kosular[j], kosular[(j + 1) % m]; e, f = kenarlar[j], kenarlar[(j + 1) % m]
        tum.append(e)
        ara_i = range(k["son"], s["bas"] + (n if s["bas"] < k["son"] else 0) + 1)
        ara = [P[q % n] for q in ara_i]
        if e.sinif == f.sinif:
            boyu = lambda q: q[0] * e.d[0] + q[1] * e.d[1]
            ic = ara[1:-1]
            if e.yon == f.yon:                       # basamak: aradaki noktaların ortası
                v = sum(map(boyu, ic)) / len(ic) if ic else (boyu(ara[0]) + boyu(ara[-1])) / 2
            else:                                    # uç kapağı: en uçtaki nokta
                v = max(map(boyu, ara))
            q0 = (e.p[0] + e.d[0] * (v - boyu(e.p)), e.p[1] + e.d[1] * (v - boyu(e.p)))
            sol = _uzaklik(e.p, e.d, f.p) > 0
            dd = (-e.d[1], e.d[0]) if sol else (e.d[1], -e.d[0])
            sf = "V" if e.sinif == "H" else "H"
            tum.append(Kenar(sf, 1, q0, dd, [N[q % n] for q in ara_i], e.on and f.on, basamak=e.yon == f.yon))
        elif len(ara) >= 2:
            L = math.dist(ara[0], ara[-1])
            if L > KOSE_UYARI and not (j == son_i):
                uyarilar.append(f"Nokta {N[k['son'] % n]}–{N[s['bas'] % n]} arası {L:.0f} mm köşe ölçülmemiş; iki kenar uzatılıp köşe dik kabul edildi")
    pts = kose_noktalari(tum)
    if pts is None:
        return None
    poly = Polygon(pts)
    if not poly.is_valid or not poly.exterior.is_ccw or poly.area < 1e5:
        return None
    return Kontur(tum, poly, uyarilar, on_bulundu)


def kaymis(kenarlar, otele=None):
    """Payları uygulanmış kenar doğruları: (nokta, yön). Pay tek sayıysa kenar paralel kayar; (baş, son) ikilisiyse iki ucu ayrı kayar, kenar eğilir."""
    o = otele or [0.0] * len(kenarlar); out = [((k.p[0] + k.d[1] * v, k.p[1] - k.d[0] * v), k.d) if not isinstance(v, tuple) else None for k, v in zip(kenarlar, o)]
    if None in out:
        ham = kose_noktalari(kenarlar)
        for i, (k, v) in enumerate(zip(kenarlar, o)):
            if out[i] is None:
                a, b = ((q[0] + k.d[1] * u, q[1] - k.d[0] * u) for q, u in zip((ham[i], ham[(i + 1) % len(ham)]), v)); L = math.dist(a, b)
                out[i] = (a, ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1 else k.d)
    return out


def sirada(e: Kenar, nok: dict, a: str, b: str) -> bool:
    """Kenarın gidiş yönünde a noktası b'den önce mi geliyor."""
    return a not in nok or b not in nok or (nok[b][0] - nok[a][0]) * e.d[0] + (nok[b][1] - nok[a][1]) * e.d[1] >= 0


def pay_yeri(kenarlar, i, v, m) -> float:
    """i. kenarın m hizasındaki payı (mm)."""
    if not isinstance(v, tuple): return v
    ham = kose_noktalari(kenarlar); a, b, d = ham[i], ham[(i + 1) % len(ham)], kenarlar[i].d
    return v[0] + (v[1] - v[0]) * ((m[0] - a[0]) * d[0] + (m[1] - a[1]) * d[1]) / max(1.0, math.dist(a, b))


def kose_noktalari(kenarlar, otele=None):
    """Kenar doğrularının köşeleri: i. nokta = (i-1). kenar ile i. kenarın kesişimi. otele: dışa kayma (mm) listesi."""
    dg = kaymis(kenarlar, otele)
    pts = []
    for i in range(len(kenarlar)):
        q = _kes(*dg[i - 1], *dg[i])
        if q is None:
            return None
        pts.append(q)
    return pts


def kenari_bol(k: Kontur, ad: str, P: list, N: list):
    """Bir kenarı üzerindeki ölçü noktasında ikiye ayırır (kenarın yalnız bir kısmı alınlıysa)."""
    for i, e in enumerate(k.kenarlar):
        if ad in e.adlar[1:-1] and not e.basamak:
            q = P[N.index(ad)]
            j = e.adlar.index(ad)
            v = (q[0] - e.p[0]) * e.d[0] + (q[1] - e.p[1]) * e.d[1]
            q0 = (e.p[0] + e.d[0] * v, e.p[1] + e.d[1] * v)
            a = Kenar(e.sinif, e.yon, e.p, e.d, e.adlar[:j + 1], e.on)
            b = Kenar(e.sinif, e.yon, e.p, e.d, e.adlar[j:], e.on)
            ara = Kenar("V" if e.sinif == "H" else "H", 1, q0, (e.d[1], -e.d[0]), [ad], e.on, basamak=True)
            k.kenarlar[i:i + 1] = [a, ara, b]
            return True
    return False


EK_BASAMAK = 6.0      # ek, köşeyi alan kolun taşmış ön çizgisinin 6 mm gerisinden geçer (Lavin, z-o, Marmaris: hep 6,0)


def ic_koseler(k: Kontur, on: bool):
    """İç köşeler (i: köşenin kenar sırası): on=True ön tarafta, False duvarda."""
    out = []
    for i in range(len(k.kenarlar)):
        a, b = k.kenarlar[i - 1], k.kenarlar[i]
        if a.basamak or b.basamak:
            continue
        if a.d[0] * b.d[1] - a.d[1] * b.d[0] < -0.5 and a.on == b.on == on:
            out.append(i)
    return out


def _kol_boyu(poly, d):
    v = [q[0] * d[0] + q[1] * d[1] for q in poly.exterior.coords]
    return max(v) - min(v)


def koseden_bol(k: Kontur, otele: list, poly: Polygon):
    """Ön iç köşelerden ekler. Döner: (parçalar, ek çizgileri). poly: payları uygulanmış, boşluksuz kontur."""
    pay, dogru = kose_noktalari(k.kenarlar, otele), kaymis(k.kenarlar, otele)
    on, duvar = ic_koseler(k, True), ic_koseler(k, False)
    m = len(k.kenarlar)
    # U: iki iç köşenin ortak kenarı (orta kol) her iki köşeyi alır
    orta = None
    if len(on) == 2:
        for a, b in (on, on[::-1]):
            j = a
            while j != b and k.kenarlar[j].on:
                if (j + 1) % m == b:
                    orta = k.kenarlar[a]
                j = (j + 1) % m
    ekler = []
    for i in on:
        e, f = k.kenarlar[i - 1], k.kenarlar[i]
        R1 = pay[i]
        if orta is not None and (abs(e.d[0] * orta.d[0] + e.d[1] * orta.d[1]) > 0.9):
            alan_kenar, diger, di = e, f, i
        elif orta is not None:
            alan_kenar, diger, di = f, e, i - 1
        elif _kol_boyu(poly, e.d) <= _kol_boyu(poly, f.d):
            alan_kenar, diger, di = e, f, i
        else:
            alan_kenar, diger, di = f, e, i - 1
        # köşeyi alan kolun ön çizgisi, köşeden duvara doğru uzatılır
        (p, d), diger_dogru = dogru[(i - 1 if alan_kenar is e else i) % m], dogru[di % m]
        yon = d if alan_kenar is e else (-d[0], -d[1])
        Q = _kes((p[0] - d[1] * EK_BASAMAK, p[1] + d[0] * EK_BASAMAK), yon, *diger_dogru)
        uzak = (Q[0] + yon[0] * 5000, Q[1] + yon[1] * 5000)
        ic = LineString([(Q[0] + yon[0], Q[1] + yon[1]), uzak]).intersection(poly)
        if ic.is_empty:
            continue
        ilk = min(getattr(ic, "geoms", [ic]), key=lambda g: g.distance(Point(Q)))
        duz = ilk.length
        W = min((pay[j] for j in duvar), key=lambda q: math.dist(q, R1), default=None)
        if W and math.dist(W, R1) < CAPRAZ_ORAN * duz and poly.buffer(1).contains(LineString([R1, W])):
            L = math.dist(W, R1); u = ((W[0] - R1[0]) / L, (W[1] - R1[1]) / L)
            cizgi = [(R1[0] - u[0] * 2, R1[1] - u[1] * 2), (W[0] + u[0] * 2, W[1] + u[1] * 2)]
            goster = LineString([R1, W])
        else:
            son = (Q[0] + yon[0] * (duz + 5), Q[1] + yon[1] * (duz + 5))
            dis = (R1[0] - (Q[0] - R1[0]) * 0.2 - yon[0], R1[1] - (Q[1] - R1[1]) * 0.2 - yon[1])
            cizgi = [dis, R1, Q, son] if math.dist(R1, Q) > 0.5 else [(Q[0] - yon[0] * 5, Q[1] - yon[1] * 5), son]
            goster = LineString([Q, (Q[0] + yon[0] * duz, Q[1] + yon[1] * duz)])
        ekler.append((LineString(cizgi), goster))
    parcalar = [poly]
    for c, _ in ekler:
        yeni = []
        for p in parcalar:
            yeni += [g for g in split(p, c).geoms if g.area > 2000] if c.intersects(p) else [p]
        parcalar = yeni
    return parcalar, [g for _, g in ekler]


def uzunu_bol(p: Polygon, bosluklar: list, W: float, H: float, teta: float, boy: float | None = None):
    """Plakaya sığmayan düz kolu böler: uzun parça plakadan ~15 cm kısa, boşlukların hepsi onda."""
    from shapely import affinity
    q = affinity.rotate(p, -teta, origin=(0, 0)); bs = [affinity.rotate(b, -teta, origin=(0, 0)) for b in bosluklar]
    x0, y0, x1, y1 = q.bounds
    uzun, kisa = max(W, H), min(W, H)
    if max(x1 - x0, y1 - y0) <= uzun and min(x1 - x0, y1 - y0) <= kisa:
        return [p], []
    yatay = x1 - x0 >= y1 - y0
    a, b = (x0, x1) if yatay else (y0, y1)
    L = b - a
    hedef = min(boy, uzun - 0.01) if boy else uzun - UZUN_PAY      # tam plaka boyu istenirse yuvarlama yüzünden bir daha bölünmesin
    if L <= uzun:
        raise ValueError(f"{x1 - x0:.0f}x{y1 - y0:.0f} mm parça plakaya sığmıyor")
    if not boy and L - hedef < 400:                              # çok kısa kalan parça bırakma
        hedef = L - 600
    ic = [g for g in bs if g.intersects(q)]
    araliklar = [((g.bounds[0], g.bounds[2]) if yatay else (g.bounds[1], g.bounds[3])) for g in ic]
    en = None
    for bas in (True, False):
        for kis in range(0, 1500, 50):
            v = a + hedef - kis if bas else b - hedef + kis
            if any(s - BOSLUK_PAY < v < t + BOSLUK_PAY for s, t in araliklar):
                continue
            icerik = sum(((s + t) / 2 < v) == bas for s, t in araliklar)
            skor = (-icerik, kis)
            if en is None or skor < en[0]:
                en = (skor, v)
            break
    if en is None:
        raise ValueError("Boşluklardan uzak ek yeri bulunamadı")
    v = en[1]
    c = LineString([(v, y0 - 10), (v, y1 + 10)] if yatay else [(x0 - 10, v), (x1 + 10, v)])
    geri = lambda g: affinity.rotate(g, teta, origin=(0, 0))
    ek = c.intersection(q)
    out, ekler = [], [geri(g) for g in getattr(ek, "geoms", [ek]) if g.length > 1]
    for g in split(q, c).geoms:
        ps, es = uzunu_bol(geri(g), bosluklar, W, H, teta)
        out += ps; ekler += es
    return out, ekler
