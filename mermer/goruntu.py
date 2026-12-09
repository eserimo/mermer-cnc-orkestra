"""Plaka fotoğrafı analizi: damar haritası, damar yönü, kusur tespiti, estetik puan.

Fotoğraf -> (opsiyonel perspektif düzeltme) -> mm ölçeğine getirme (1 px = OLCEK mm)
-> damar maskesi (morfolojik black-hat/top-hat + adaptif eşik)
-> damar yönü (yapı tensörü) -> kusurlar (büyük, yuvarlak, koyu lekeler).
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import cv2

OLCEK = 5.0  # mm / piksel (3400 mm plaka -> 680 px)
KUSUR_KONTRAST = 55  # gri seviye: zeminden bu kadar koyu = kusur adayı


@dataclass
class PlakaAnalizi:
    w_mm: float
    h_mm: float
    goruntu: np.ndarray          # BGR, mm ölçeğinde, y aşağı (fotoğraf düzeni)
    damar: np.ndarray            # 0/1 float
    yon: np.ndarray              # radyan, damar akış yönü
    tutarlilik: np.ndarray       # 0..1 yön tutarlılığı
    kusurlar: list[tuple]        # (x, y, w, h) mm, plaka koordinatı (y yukarı)

    @property
    def damar_orani(self): return float(self.damar.mean())


def perspektif_duzelt(img, koseler=None):
    """4 köşe verilmezse en büyük dörtgen konturu plaka kabul eder."""
    if koseler is None:
        g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        ed = cv2.dilate(cv2.Canny(g, 40, 120), None, iterations=2)
        cs, _ = cv2.findContours(ed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cs:
            return img
        c = max(cs, key=cv2.contourArea)
        if cv2.contourArea(c) < 0.3 * img.shape[0] * img.shape[1]:
            return img                       # zaten kırpılmış fotoğraf
        ap = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(ap) != 4:
            return img
        koseler = ap.reshape(4, 2).astype(np.float32)
    k = np.array(koseler, np.float32)
    s, d = k.sum(1), np.diff(k, axis=1).ravel()
    sirali = np.array([k[s.argmin()], k[d.argmin()], k[s.argmax()], k[d.argmax()]], np.float32)  # sol-üst, sağ-üst, sağ-alt, sol-alt
    W = int(max(np.linalg.norm(sirali[0] - sirali[1]), np.linalg.norm(sirali[3] - sirali[2])))
    H = int(max(np.linalg.norm(sirali[0] - sirali[3]), np.linalg.norm(sirali[1] - sirali[2])))
    M = cv2.getPerspectiveTransform(sirali, np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32))
    return cv2.warpPerspective(img, M, (W, H))


def analiz_et(img_bgr, w_mm, h_mm, perspektif=True) -> PlakaAnalizi:
    if perspektif:
        img_bgr = perspektif_duzelt(img_bgr)
    W, H = int(round(w_mm / OLCEK)), int(round(h_mm / OLCEK))
    img = cv2.resize(img_bgr, (W, H), interpolation=cv2.INTER_AREA)
    gri = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gri = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gri)
    parlak = gri.mean() > 110                                   # açık zemin = koyu damar
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    vurgu = cv2.morphologyEx(gri, cv2.MORPH_BLACKHAT if parlak else cv2.MORPH_TOPHAT, ker)
    otsu, _ = cv2.threshold(vurgu, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    maske = (vurgu > max(otsu, 22)).astype(np.uint8) * 255
    maske = cv2.morphologyEx(maske, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))

    # Kusur: yerel arka plandan belirgin koyu VE damar gibi ince olmayan bölgeler.
    # Morfolojik açma (≈40 mm disk) ince damarları siler, leke / çatlak kümesi / delik kalır.
    ham = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    zemin = cv2.medianBlur(ham, 61)
    koyu = (cv2.subtract(zemin, ham) > KUSUR_KONTRAST).astype(np.uint8) * 255 if parlak else \
           (cv2.subtract(ham, zemin) > KUSUR_KONTRAST).astype(np.uint8) * 255
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(20 / OLCEK) + 1,) * 2)
    leke = cv2.morphologyEx(koyu, cv2.MORPH_OPEN, disk)
    kusurlar = []
    n, lab, st, _ = cv2.connectedComponentsWithStats(leke)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a * OLCEK ** 2 < 2500:            # < 25 cm² önemsiz
            continue
        pay = max(2, int(15 / OLCEK))        # 15 mm güvenlik payı
        x0, y0 = max(0, x - pay), max(0, y - pay)
        x1, y1 = min(W, x + w + pay), min(H, y + h + pay)
        kusurlar.append((x0 * OLCEK, h_mm - y1 * OLCEK, (x1 - x0) * OLCEK, (y1 - y0) * OLCEK))
        maske[lab == i] = 0

    # Yapı tensörü ile damar yönü ve tutarlılık
    f = cv2.GaussianBlur(gri.astype(np.float32), (0, 0), 1.5)
    gx, gy = cv2.Sobel(f, cv2.CV_32F, 1, 0), cv2.Sobel(f, cv2.CV_32F, 0, 1)
    sg = 6
    jxx, jyy, jxy = (cv2.GaussianBlur(v, (0, 0), sg) for v in (gx * gx, gy * gy, gx * gy))
    yon = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2       # gradyana dik = damar yönü
    tut = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / (jxx + jyy + 1e-6)
    return PlakaAnalizi(w_mm, h_mm, img, (maske > 0).astype(np.float32), yon, np.clip(tut, 0, 1), kusurlar)


def bolge_puani(an: PlakaAnalizi, poly, uzun_eksen_aci: float) -> dict:
    """Bir parçanın plakadaki yeri için estetik puan (0..1). poly plaka koordinatında (y yukarı)."""
    H = an.damar.shape[0]
    m = np.zeros_like(an.damar, np.uint8)
    pts = np.array([[x / OLCEK, H - y / OLCEK] for x, y in poly.exterior.coords], np.int32)
    cv2.fillPoly(m, [pts], 1)
    for r in poly.interiors:
        cv2.fillPoly(m, [np.array([[x / OLCEK, H - y / OLCEK] for x, y in r.coords], np.int32)], 0)
    sec = m > 0
    if sec.sum() < 10:
        return {"puan": 0.0, "yogunluk": 0.0, "akis": 0.0}
    yog = float(an.damar[sec].mean())
    # Dengeli görünüm: plakanın kendi ortalamasına yakın yoğunluk (boş ya da aşırı kalabalık bölge kötü).
    # Göreli olduğu için her mermer türünde (az damarlı Carrara, yoğun Calacatta...) çalışır.
    ref = max(an.damar_orani, 1e-3)
    yog_p = float(np.clip(1 - abs(yog - ref) / ref, 0, 1))
    # damar parçanın uzun kenarı boyunca akıyorsa daha şık
    akis = float((an.tutarlilik[sec] * np.abs(np.cos(an.yon[sec] - uzun_eksen_aci))).mean() / (an.tutarlilik[sec].mean() + 1e-6))
    return {"puan": round(0.55 * yog_p + 0.45 * akis, 3), "yogunluk": round(yog, 3), "akis": round(akis, 3)}


def sentetik_mermer(w_mm, h_mm, tohum=1, kusur_sayisi=1, damar_aci=0.35) -> np.ndarray:
    """Demo için gerçekçi beyaz mermer fotoğrafı üretir (gerçek fotoğraf yoksa)."""
    rng = np.random.default_rng(tohum)
    W, H = int(w_mm / 2), int(h_mm / 2)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def gurultu(olcek):
        k = rng.random((max(2, H // olcek), max(2, W // olcek))).astype(np.float32)
        return cv2.resize(k, (W, H), interpolation=cv2.INTER_CUBIC)
    turb = sum(gurultu(s) * (s / 160) for s in (160, 80, 40, 20, 10))
    faz = (xx * np.cos(damar_aci) + yy * np.sin(damar_aci)) / 95 + turb * 4.2
    damar = np.abs(np.sin(faz * np.pi)) ** 0.18
    ince = np.abs(np.sin((faz * 2.7 + gurultu(30) * 3) * np.pi)) ** 0.08
    ton = 0.94 - 0.42 * (1 - damar) - 0.12 * (1 - ince) + (gurultu(60) - 0.5) * 0.06
    img = np.stack([ton * 236, ton * 238, ton * 241], -1)
    for _ in range(kusur_sayisi):
        cx, cy, r = rng.integers(W // 5, 4 * W // 5), rng.integers(H // 5, 4 * H // 5), rng.integers(28, 45)
        cv2.circle(img, (int(cx), int(cy)), int(r), (70, 72, 78), -1)
        cv2.circle(img, (int(cx + r * .4), int(cy - r * .3)), int(r * .6), (55, 58, 62), -1)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    return np.clip(img, 0, 255).astype(np.uint8)
