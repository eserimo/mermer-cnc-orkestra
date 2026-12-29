"""Leica 3D Disto ham ölçüsü (2D DXF) okuyucu.

Disto, tezgah şablonunu nokta nokta ölçüp ardışık çizgilerle verir. Birim çoğu zaman metredir.
Bu modül: birimi bulur, konturu (gerekirse) kapatır, nokta numaralarını korur ve
ölçü kalitesi bulgularını (açık kontur, sivri köşe, ince boğaz) çıkarır."""
from __future__ import annotations
import math
from dataclasses import dataclass, field
import ezdxf
from shapely.geometry import Polygon, Point
from shapely.validation import make_valid


@dataclass
class LeicaOlcu:
    kontur: Polygon                      # mm, kapalı
    noktalar: list[tuple]                # mm, ölçüm sırasıyla
    numaralar: list[str]                 # Disto nokta numaraları
    acik_bosluk: float = 0.0             # son-ilk nokta arası (mm), 0 = kapalı ölçülmüş
    olcek: float = 1000.0
    bulgular: list[tuple] = field(default_factory=list)   # (seviye, mesaj)
    tezgahlar: list = field(default_factory=list)         # mimar kurallarıyla ayrılmış tezgah konturları
    referanslar: list = field(default_factory=list)       # kenar sayılmayan işaret noktaları
    gecisler: list = field(default_factory=list)          # (nokta i, nokta j, uzunluk) tezgahlar arası geçiş
    bosluklar: list = field(default_factory=list)         # eviye/ocak kesimleri (Polygon, tanım)
    ham: list = field(default_factory=list)               # tezgah başına (noktalar, numaralar) referanssız ham ölçü
    kenarlar: list = field(default_factory=list)          # tezgah başına kenar türleri ('alin' / 'duvar')
    ayar: dict = field(default_factory=dict)
    konturlar: list = field(default_factory=list)         # tezgah başına mimar.Kontur (kurulamadıysa None)
    paylar: list = field(default_factory=list)            # tezgah başına kenar kayması (mm)
    kenar_adlari: list = field(default_factory=list)      # kenarlar ile aynı sırada, kenarın nokta numaraları
    kenar_ham: list = field(default_factory=list)         # kenarlar ile aynı sırada, kenarın paysız (lazerdeki) iki ucu
    sorular: list = field(default_factory=list)           # sahadan gereken bilgi: {soru, oneri (nota yazılacak satır)}
    teta: float = 0.0                                     # ölçünün ana eksen açısı (derece)
    bekleyen: list = field(default_factory=list)          # yeri belli, ölçüsü yazılmamış boşluklar: (tür, dolap yan çizgileri, orta)
    cizgiler: list = field(default_factory=list)          # dosyadaki ölçüm çizgileri (önizleme için, mm)
    engel: list = field(default_factory=list)             # notta anlaşılmayan söz: düzeltilmeden, onayla da geçilmez


def leica_mi(path: str) -> bool:
    doc = ezdxf.readfile(path)
    return any(l.dxf.name.lower().startswith("leica_3ddisto") for l in doc.layers)


def ham_leica_mi(path: str) -> bool:
    """Ham Disto ölçüsü: Leica katmanları var ve çizgilerin hepsi Leica katmanında (mimar çizimi değil)."""
    doc = ezdxf.readfile(path)
    if not any(l.dxf.name.lower().startswith("leica_3ddisto") for l in doc.layers):
        return False
    cizgi = [e for e in doc.modelspace() if e.dxftype() in ("LINE", "LWPOLYLINE", "ARC", "POLYLINE")]
    return bool(cizgi) and all("leica" in e.dxf.layer.lower() for e in cizgi)


def oku(path: str, metin: str = "") -> LeicaOlcu:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    cizgiler = [e for e in msp if e.dxftype() == "LINE" and "2d" in e.dxf.layer.lower()]
    if not cizgiler:
        cizgiler = [e for e in msp if e.dxftype() == "LINE"]
    if not cizgiler:
        raise ValueError("Leica dosyasında çizgi yok")
    # Birim: $INSUNITS yoksa boyutlardan tahmin (tezgah < 100 birim ise metre)
    xs = [v for e in cizgiler for v in (e.dxf.start.x, e.dxf.end.x)]
    ys = [v for e in cizgiler for v in (e.dxf.start.y, e.dxf.end.y)]
    boyut = max(max(xs) - min(xs), max(ys) - min(ys))
    birim = doc.header.get("$INSUNITS", 0)
    olcek = {4: 1.0, 5: 10.0, 6: 1000.0}.get(birim) or (1000.0 if boyut < 100 else 10.0 if boyut < 1000 else 1.0)

    # Çizgileri uç uca zincirle (Disto sırası korunur)
    pts = [(cizgiler[0].dxf.start.x, cizgiler[0].dxf.start.y)]
    for e in cizgiler:
        a, b = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if math.dist(a, pts[-1]) > 1e-6:
            pts.append(a)
        pts.append(b)
    pts = [(x * olcek, y * olcek) for x, y in pts]
    # Nokta numaraları (TEXT, ID katmanı) en yakın noktaya eşlenir
    etiketler = [(e.dxf.text, (e.dxf.insert.x * olcek, e.dxf.insert.y * olcek)) for e in msp
                 if e.dxftype() == "TEXT" and "id" in e.dxf.layer.lower()]
    numara = []
    for i, p in enumerate(pts):
        yakin = min(etiketler, key=lambda t: math.dist(t[1], p), default=None)
        numara.append(yakin[0] if yakin and math.dist(yakin[1], p) < 5 else str(i + 1))

    bulgular = []
    bosluk = math.dist(pts[0], pts[-1])
    if bosluk < 2:
        pts = pts[:-1]; numara = numara[:-1]; bosluk = 0.0
    tezgahlar, referanslar, gecisler, ham, teta, konturlar = _mimar_kurallari(pts, numara, bulgular, bosluk, metin)
    from shapely.ops import unary_union
    from shapely.geometry.polygon import orient
    tezgahlar = [orient(t) for t in tezgahlar]
    kontur = unary_union(tezgahlar) if len(tezgahlar) > 1 else tezgahlar[0]
    L = LeicaOlcu(kontur, pts, numara, bosluk, olcek, bulgular, tezgahlar, referanslar, gecisler, ham=ham,
                     teta=teta, konturlar=konturlar,
                     cizgiler=[tuple((p.x * olcek, p.y * olcek) for p in (e.dxf.start, e.dxf.end)) for e in cizgiler])
    _isaret_sorulari(L, metin)
    return L


def _isaret_sorulari(L, metin):
    """İşaret sayılan gruplar ve konturun uzağında kalan noktalar için onay sorusu (özdenetim)."""
    from . import leica_kural as K
    isaret, kenar_no = K.not_noktalari(metin)
    ns = [r["no"] for r in L.referanslar if r.get("grup") and r["no"] not in isaret]
    for (P, N), ko in zip(L.ham, L.konturlar):
        if ko is None: continue
        hat = lambda n, p: any(n in e.adlar and abs((p[0] - e.p[0]) * e.d[1] - (p[1] - e.p[1]) * e.d[0]) < 30 for e in ko.kenarlar)   # kenarının uzantısında
        uzak = [(n, ko.poly.exterior.distance(Point(p))) for p, n in zip(P, N) if not hat(n, p)]
        uzak = [(n, d) for n, d in uzak if d > 75]
        if uzak:
            L.bulgular.append(("kritik", "Nokta " + ", ".join(f"{n} ({d:.0f} mm)" for n, d in uzak) + " bulunan tezgah kenarından uzakta; "
                               "işaretse nota 'işaret noktaları: ...' yazın, kenarsa planı elle kontrol edin"))
            ns += [n for n, _ in uzak if n not in isaret]
    if ns:
        L.sorular.append({"soru": f"Nokta {', '.join(ns)} tezgah kenarı değil, işaret mi? (gerçek oyuksa 'kenar noktaları: ...' yazın)",
                          "oneri": ISARET_ONERI + ', '.join(ns)})


def _mimar_kurallari(pts, numara, bulgular, bosluk, metin=""):
    from shapely import affinity
    from . import leica_kural as K, mimar as M
    runs, gecisler = K.tezgahlara_ayir(pts)
    gecisler = [(numara[i], numara[j], e) for i, j, e in gecisler]
    for a, b_, e in gecisler:
        bulgular.append(("uyari", f"Nokta {a}→{b_} arası {e:.0f} mm çizgi tezgah kenarı değil, geçiş sayıldı "
                                  f"(ölçü {len(runs)} ayrı tezgaha ayrıldı)"))
    isaret, kenar_no = K.not_noktalari(metin); aciklar = []; dik_uc = K.not_ayarlari(metin)["dik_uc"]
    tezgahlar, referanslar, ham, konturlar = [], [], [], []
    for k, run in enumerate(runs, 1):
        P = [pts[i] for i in run]; N = [numara[i] for i in run]
        kap = math.dist(P[0], P[-1])
        olculmus = bosluk == 0 and run[0] == 0 and run[-1] == len(pts) - 1   # kapanış çizgisi ölçüde var
        if kap > 2 and not olculmus:
            acik = (N[-1], N[0], kap)
        else:
            acik = None
        P, N, uclar = M.uc_olcusu(P, N)
        for x, y in uclar:
            bulgular.append(("bilgi", f"Nokta {x}-{y}: tezgahın dayandığı yüz ön kenarın dışından ölçülmüş; tezgah ucu bu çizgide, duvara dik kuruldu"))
        P, N, atilan = M.geri_donusleri_at(P, N)
        if atilan:
            bulgular.append(("bilgi", f"Nokta {', '.join(atilan)}: ölçüm aynı çizgide geri dönmüş, tekrar noktası atıldı"))
        P, N, refs = K.referanslari_ayikla(P, N, isaret, kenar_no)
        aciklar.append(acik)
        ham.append((P, N))
        grup = [r["no"] for r in refs if r.get("grup")]
        if grup:
            ns = ", ".join(grup); onayli = set(grup) <= isaret
            bulgular.append(("bilgi" if onayli else "kritik",
                             f"Nokta {ns}: düz kenardan içeri giren eğik girinti — kenar değil, işaret sayıldı"
                             + (" (notta belirtilmiş)" if onayli else f". Doğruysa nota 'işaret noktaları: {ns}', gerçek oyuksa 'kenar noktaları: {ns}' yazın")))
        for r in refs:
            r["tezgah"] = k - 1
            if r.get("grup"):
                continue
            bulgular.append(("bilgi", f"Nokta {r['no']}: düz kenarda {r['derinlik']} mm tek nokta girinti — kenar değil, "
                                      f"referans işareti sayıldı (eviye/dolap ekseni olabilir)"))
        referanslar += refs
    # Çok noktalı işaretin uzun çapraz çizgileri ana ekseni kaydırır (Zeyden: 3°); o zaman eksen temiz noktalardan bulunur.
    # Diğer işlerde eksen bilerek ham ölçüden alınır: İntema'da ek yeri seçimi buna duyarlı.
    grup_var = any(r.get("grup") for r in referanslar)
    teta = K.baskin_aci([p for P, _ in ham for p in P] if grup_var else pts)
    for k, (P, N) in enumerate(ham, 1):
        ko = M.kontur_kur(P, N, K.baskin_aci(P), kapali=aciklar[k - 1] is None, dik_uc=dik_uc)
        konturlar.append(ko)
        if aciklar[k - 1]:
            a, b_, kap = aciklar[k - 1]
            if ko:
                bulgular.append(("bilgi", f"Tezgah {k}: nokta {a}–{b_} arası {kap:.0f} mm ölçülmemiş; komşu kenarlar uzatılıp köşe bulundu"))
            else:
                bulgular.append(("kritik" if len(runs) == 1 and kap > 300 else "uyari",
                                 f"Tezgah {k}: nokta {a}–{b_} arası {kap:.0f} mm ölçülmemiş; düz kenarla kapatıldı, teyit edin"))
        if ko:
            bulgular += [("uyari", f"Tezgah {k}: {u}") for u in ko.uyarilar]
            tezgahlar.append(ko.poly)
            continue
        dondur = [affinity.rotate(Point(p), -teta, origin=(0, 0)).coords[0] for p in P]
        duz = K.diklestir(dondur)
        c = list(duz.exterior.coords)
        egik = [math.dist(a, b) for a, b in zip(c, c[1:]) if K._sinif(a, b) == "D" and math.dist(a, b) >= K.PAH_MAX]
        if egik:
            bulgular.append(("kritik", f"Tezgah {k}: {len(egik)} uzun eğik kenar kaldı (en uzunu {max(egik):.0f} mm) — "
                                       f"ölçüde kenar olmayan nokta olabilir, planı kontrol edin"))
        poly = affinity.rotate(duz, teta, origin=(0, 0))
        tezgahlar.append(poly)
        _kalite(poly, P, N, k if len(ham) > 1 else None, bulgular)
    return tezgahlar, referanslar, gecisler, ham, teta, konturlar


def kenarlari_uygula(L: LeicaOlcu, metin: str) -> list[tuple]:
    """Ölçü notundaki alın kenarlarına göre payları uygular (alın dışa, duvar içe)."""
    from . import leica_kural as K
    from shapely.ops import unary_union
    ay = K.not_ayarlari(metin); L.ayar = ay
    bul = []
    if any(L.konturlar):
        return _kenarlari_uygula_yeni(L, ay)
    if ay["alin_kenar"] is None:
        bul.append(("kritik", "Notta alın kenarları yok; ön taşma ve alın parçaları eklenmedi. "
                              "Nota 'alın kenarları: 23-26, 1-2' ya da 'alın yok' yazın"))
    L.kenarlar = []
    for k, (t, (P, N)) in enumerate(zip(L.tezgahlar, L.ham)):
        tur = K.kenar_turleri(t, P, N, ay["alin_kenar"])
        yeni = K.kenar_otele(t, tur, ay["on_tasma"])
        L.tezgahlar[k] = yeni
        pts = list(yeni.exterior.coords)[:-1]
        L.kenarlar.append([(a, b, tr) for a, b, tr in zip(pts, pts[1:] + pts[:1], tur)])
    n_alin = sum(e[2] == "alin" for tt in L.kenarlar for e in tt)
    if ay["alin_kenar"] is not None:
        bul.append(("bilgi", f"{n_alin} alın kenarı {ay['on_tasma']:g} mm dışa taşırıldı, duvar kenarları montaj payı "
                             f"(2–5 mm) kadar içeri çekildi"))
    L.kontur = unary_union(L.tezgahlar) if len(L.tezgahlar) > 1 else L.tezgahlar[0]
    L.bulgular += bul
    return bul


DUVAR_PAYI, UC_PAYI, EVIYE_ON = 5.0, 2.0, 105.0     # mimarın lazer noktaları üstündeki planlarından okundu (mm)


def serit_eni(ay) -> float:
    """Alın şeridinin eni: notta yazan; yoksa taş kalınlığı; o da yoksa 40 mm."""
    return ay.get("serit_mm") or (not ay.get("alin_belli") and ay.get("kalinlik_mm")) or (ay.get("alin_mm", 40) + (ay.get("gonye_payi", 2) if ay.get("alin_belli") else 0))


def _duvar_payi(kenarlar, i, nok, pay=None):
    """Duvar kenarı 5 mm içeri; duvar arada içeri bombe yapıyorsa en çıkıntılı noktadan 5 mm.
    Kolun yan duvara dayanan ucu 2 mm içeri."""
    e = kenarlar[i]
    if pay is None and (kenarlar[i - 1].on or kenarlar[(i + 1) % len(kenarlar)].on):
        return UC_PAYI
    ic = [-((nok[n][0] - e.p[0]) * e.d[1] - (nok[n][1] - e.p[1]) * e.d[0]) for n in e.adlar if n in nok]
    return (DUVAR_PAYI if pay is None else pay) + max([v for v in ic if v <= 5.0] + [0.0])      # daha büyüğü bombe değil, ayrı ölçülmüş nokta (z-o 15–17)


def _duvar_cizgisi(ko, nok, a, b, bul):
    """Notta 'duvar çizgisi 13-14': köşeyi eğik kesen kısa duvar; tezgah köşesi bu çizgide biter."""
    from . import mimar as M
    if a not in nok or b not in nok:
        bul.append(("kritik", f"Notta 'duvar çizgisi {a}-{b}' için yazılan nokta ölçüde yok")); return
    p, q = nok[a], nok[b]; u = math.dist(p, q); d = ((q[0] - p[0]) / u, (q[1] - p[1]) / u); m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    kose = M.kose_noktalari(ko.kenarlar); i = min(range(len(kose)), key=lambda i: math.dist(kose[i], m))
    e, f = ko.kenarlar[i - 1], ko.kenarlar[i]
    if d[0] * (e.d[0] + f.d[0]) + d[1] * (e.d[1] + f.d[1]) < 0: d = (-d[0], -d[1])
    if math.dist(kose[i], m) > 500 or e.d[0] * d[1] - e.d[1] * d[0] <= 0 or d[0] * f.d[1] - d[1] * f.d[0] <= 0:
        bul.append(("kritik", f"Notta 'duvar çizgisi {a}-{b}' bir tezgah köşesini kesmiyor")); return
    ko.kenarlar.insert(i, M.Kenar("D", 1, p, d, [a, b]))
    bul.append(("bilgi", f"Tezgah köşesi {a}-{b} duvarına göre eğik kesildi (not)"))


def _kenar_yeri(L, a, b, soldan, mm):
    """Ön kenarda, tezgahın o hizadaki ucundan ölçülen yer (kağıttaki 'soldan 120'): (tezgah sırası, kenar, nokta) ya da None."""
    from . import mimar as M
    from shapely.geometry import LineString
    for k, ko in enumerate(L.konturlar):
        if ko is None: continue
        e = next((e for e in ko.kenarlar if a in e.adlar and b in e.adlar and not e.basamak), None)
        if e is None: continue
        ham = M.kose_noktalari(ko.kenarlar); i = ko.kenarlar.index(e); p, q = ham[i], ham[(i + 1) % len(ham)]
        n = (-e.d[1] * 3, e.d[0] * 3); o = ((p[0] + q[0]) / 2 + n[0], (p[1] + q[1]) / 2 + n[1])
        kes = Polygon(ham).buffer(0).intersection(LineString([(o[0] - e.d[0] * 9000, o[1] - e.d[1] * 9000), (o[0] + e.d[0] * 9000, o[1] + e.d[1] * 9000)]))
        s = min(getattr(kes, "geoms", [kes]), key=lambda g: g.distance(Point(o)))
        v = sorted((c[0] - e.p[0]) * e.d[0] + (c[1] - e.p[1]) * e.d[1] for c in (s.coords[0], s.coords[-1]))
        t = v[0] + mm if soldan else v[1] - mm           # iç taraf solda: odadan bakanın sağı kenarın gidiş yönüdür
        return k, e, (e.p[0] + e.d[0] * t, e.p[1] + e.d[1] * t), p, q
    return None


def _kenar_adi(e):
    ad = sorted((int(x) for x in e.adlar if x.isdigit()))
    return f"{ad[0]}-{ad[-1]}" if len(ad) > 1 else (e.adlar[0] if e.adlar else "?")


def _not_noktalarini_denetle(L, ay):
    """Notta geçen nokta numarası ölçüde yoksa sessizce yutulmaz, iş durur."""
    var = set(L.numaralar); bul = []
    def bak(ad, ns):
        yok = sorted({n for n in ns if n not in var}, key=lambda n: int(n) if n.isdigit() else 0)
        if yok:
            bul.append(("kritik", f"Notta '{ad}' için yazılan nokta ölçüde yok: {', '.join(yok)}"))
    bak("açık uç", [n for c in ay["acik_uc"] or () for n in c])
    bak("alın kenarları", [n for c in ay["alin_kenar"] or () for n in c])
    bak("uzat", [n for a, b, _ in ay["uzatma"] for n in (a, b)])
    bak("uç dik", [n for c in ay["dik_uc"] for n in c]); bak("ayak", [n for c in ay["ayak"] for n in c[:2] if n])
    for a, b, _ in ay["kenar_alin"]:
        if not any(ko and any(a in e.adlar and b in e.adlar for e in ko.kenarlar) for ko in L.konturlar):
            bul.append(("kritik", f"Notta 'alın {a}-{b}' bir tezgah kenarına denk gelmiyor"))
    for a, b, _ in ay["uzatma"]:
        if a in var and b in var and not any(ko and any(a in e.adlar and b in e.adlar and not e.basamak for e in ko.kenarlar) for ko in L.konturlar):
            bul.append(("kritik", f"Notta 'uzat {a}-{b}': bu iki nokta aynı kenarda değil, uzatma yapılamadı"))
    if ay["davlumbaz"] or ay["davlumbaz_sol"]:
        bak("davlumbaz", (ay["davlumbaz"] or ay["davlumbaz_sol"])[2:4])
        if not ay["panel_mm"]:
            bul.append(("kritik", "Davlumbaz çıkıntısı için tezgah arası panel yüksekliği de gerekli (ör. 'tezgah arası 60 cm')"))
    elif ay["davlumbaz_eksik"]:
        bul.append(("kritik", "Notta davlumbaz var ama ölçüsü ya da yeri okunamadı; 'davlumbaz 700x197 yer 8-9' gibi yazın ya da 'davlumbaz yok' yazın"))
    return bul


def _panel_denetle(L, ay):
    """Panel, pencere ve davlumbaz notunu tasarımdan önce dener; hata varsa iş onayda durur."""
    if ay["panel_not_hatasi"]:
        return [("kritik", m) for m in ay["panel_not_hatasi"]]
    if not ay["panel_mm"]:
        if ay["panel_yok"] or ay["panel_var"] or ay["pencere"] or ay["panel_boy"] or ay["kesik"] or ay["kesik_sol"] or ay["kesik_alt"] or ay["pencere_sol"] or ay["panel_h"]:
            return [("kritik", "Notta panel, pencere ya da priz satırı var ama genel panel yüksekliği yok; 'tezgah arası 60 cm' gibi yazın")]
        return []
    eksik = sorted({n for c in ay["panel_yok"] + ay["panel_var"] for n in c} | {n for c in ay["panel_boy"] for n in c} | {n for c in ay["panel_h"] for n in c} | {n for k in ay["kesik_sol"] + ay["kesik_alt"] for n in k[3:5]} | {n for k in ay["pencere_sol"] for n in k[1:3]} | {n for c in ay["cila"] for n in c[:2]} | {n for w, a, tip, b in ay["pencere"] + [(k[1], *k[3:6]) for k in ay["kesik"]] for n in ((a, b) if tip == "-" else (a,))}, key=int)
    eksik = [n for n in eksik if n not in set(L.numaralar)]
    if eksik:
        return [("kritik", f"Notta panel/pencere/priz için yazılan nokta ölçüde yok: {', '.join(eksik)}")]
    dv = ay["davlumbaz"] or ay["davlumbaz_sol"]
    if dv and not set(dv[2:4]) <= set(L.numaralar):
        return []                                   # nokta hatası zaten bildirildi
    try:
        paneller(L, 1e9)
    except ValueError as e:
        return [("kritik", str(e))]
    kal = ay["panel_kal"] or PANEL_KAL; dl = [w for w in _duvarlar(L) if not w["yok"]]
    d = [f"{w['ad']} ({sum(w.get('boylar') or ()) or w['u'] + kal * (w['sol45'] + w['sag45']):.0f} mm)" for w in dl]; dayali = [w["ad"] for w in dl if w["dayali"] and not w.get("boylar")]
    bul = [("bilgi", f"Duvar {', '.join(dayali)}: panel yanındaki arka panele dayanır, {kal:g} mm kısa çizildi")] if dayali else []
    return bul + [("uyari", "Panel çıkacak duvarlar: " + (", ".join(d) or "yok") + ". Panel gelmeyen duvar varsa 'panel yok: 3-4', "
             "pencere varsa 'pencere 1200 yer 15+400 tezgahtan 285' (altında panel kalmıyorsa 'pencere: 14-19') yazın")]


PANEL_KAL, DONUS = 20.0, 30.0          # panel kalınlığı (mimarın çizdiği iç çizgi 20 mm içeride); bundan dar basamağa parça girmez


def _duvarlar(L, hepsi=False):
    """Panel gelebilecek duvar kenarları ve 'panel yok' / 'panel var' notuna göre durumu.
    600 mm'den kısa duvar iki yanı da duvarsa panel alır: köşe dönüşü, kolon yanı (Alpesin 4-5, 5-8, 12-15; Lavin 8-10). Ön kenara
    komşu kısa uca mimar panel koymuyor (Lavin 22-23, z-o 26-29, Marmaris 20-21): yalnız not isterse; hepsi=True bunları da döner.
    Panelin iki ucu mimarın dört işinden: önde lazerdeki duvar ucu (taşın taşması değil); iç köşede tezgah gibi duvar payı kadar içeride; dış köşede
    panel kalınlığı kadar uzun ve 45°; sağ yan duvar arka panele dayandığı için panel kalınlığı kadar kısa (Alpesin 573, Lavin 1444, z-o 3487)."""
    ay = L.ayar; out = []; kal = ay.get("panel_kal") or PANEL_KAL
    adlar = L.kenar_adlari or [[()] * len(tt) for tt in L.kenarlar]
    for k, (tt, nn) in enumerate(zip(L.kenarlar, adlar), 1):
        for i, ((a, b, tur), ns) in enumerate(zip(tt, nn)):
            u = math.dist(a, b); onde = tt[i - 1][2] == "alin" or tt[(i + 1) % len(tt)][2] == "alin"
            if tur != "duvar" or u < DONUS: continue
            s = sorted({int(n) for n in ns if n.isdigit()})
            out.append({"k": k, "i": i, "a": a, "b": b, "u": u, "adlar": ns, "yok": u < 600 and onde, "secmeli": u < 600 and onde, "kisa": u < 600, "kenar": (a, b),
                        "ham": L.kenar_ham[k - 1][i] if L.kenar_ham else None, "sol45": False, "sag45": False, "dayali": False, "h": ay.get("panel_mm") or 0, "ad": f"{s[0]}-{s[-1]}" if len(s) > 1 else (str(s[0]) if s else "?")})
    def bul(x, y, tek=True):
        i, j = int(x), int(y); tam = [w for w in out if x in w["adlar"] and y in w["adlar"]]
        if tek and len(tam) == 1: return tam
        l = [w for w in out if sum(n.isdigit() and (i <= int(n) <= j if i <= j else (int(n) >= i or int(n) <= j)) for n in w["adlar"]) >= 2]
        uzun = [w for w in l if not w["kisa"]]
        return uzun if tek and len(uzun) == 1 else l
    liste = lambda: ", ".join(w["ad"] for w in out if not w["secmeli"])
    for x, y in ay.get("panel_var") or ():
        bulunan = bul(x, y)
        if len(bulunan) != 1:
            raise ValueError(f"Notta 'panel var: {x}-{y}' tek bir duvara denk gelmiyor. Duvarlar: {', '.join(w['ad'] for w in out)}")
        bulunan[0]["yok"] = False
    for x, y in ay.get("panel_yok") or ():
        bulunan = bul(x, y, False)
        if not bulunan:
            raise ValueError(f"Notta 'panel yok: {x}-{y}' bir duvara denk gelmiyor. Duvarlar: {liste()}")
        for w in bulunan: w["yok"], w["secmeli"] = True, False
    def istenen(x, y, ne):                                # boyu ya da yüksekliği yazılan kısa duvar da panel ister
        bulunan = bul(x, y)
        if len(bulunan) != 1:
            raise ValueError(f"Notta '{ne} {x}-{y}' tek bir duvara denk gelmiyor. Duvarlar: {liste()}")
        w = bulunan[0]
        if w["yok"] and not w["secmeli"]:
            raise ValueError(f"Notta {w['ad']} duvarı için hem {'panel boyu' if ne == 'panel' else 'panel yüksekliği'} hem 'panel yok' yazılmış")
        w["yok"] = False; return w
    boy_, yuk_ = [(istenen(x, y, "panel"), x, y, v) for (x, y), v in (ay.get("panel_boy") or {}).items()], [(istenen(x, y, "panel yüksekliği"), x, y, v) for (x, y), v in (ay.get("panel_h") or {}).items()]
    # köşeler (odadan bakınca kenarın sonu soldadır)
    yer = {(w["k"], w["i"]): w for w in out}; say = {k: len(tt) for k, tt in enumerate(L.kenarlar, 1)}
    yon = lambda w: (w["kenar"][1][0] - w["kenar"][0][0], w["kenar"][1][1] - w["kenar"][0][1])
    for w in out:
        w["solda"], w["sagda"] = yer.get((w["k"], (w["i"] + 1) % say[w["k"]])), yer.get((w["k"], (w["i"] - 1) % say[w["k"]]))
    def kose(w, o, solda):                                # 1: iç köşe, -1: dış köşe, 0: yanında panel yok ya da düz devam
        if o is None or w["yok"] or o["yok"]: return 0
        d, e = (yon(w), yon(o)) if solda else (yon(o), yon(w)); s = (d[0] * e[1] - d[1] * e[0]) / (math.hypot(*d) * math.hypot(*e))
        return 1 if s > 0.3 else -1 if s < -0.3 else 0
    for w in out:
        sol, sag = kose(w, w["solda"], True), kose(w, w["sagda"], False); w["sol45"], w["sag45"] = sol < 0, sag < 0
        w["dayali"] = not w["kisa"] and sol > 0 and not w["solda"]["kisa"] and not (sag > 0 and not w["sagda"]["kisa"])
        if not w["ham"]: continue
        (a, b), u = w["kenar"], w["u"]; d = ((b[0] - a[0]) / u, (b[1] - a[1]) / u); h0, h1 = ((q[0] - a[0]) * d[0] + (q[1] - a[1]) * d[1] for q in w["ham"])
        tt = L.kenarlar[w["k"] - 1]; bas, bit = 0.0, u     # duvar boyunca, kenarın gidiş yönünde: baş sağ uç, son sol uç
        if tt[w["i"] - 1][2] == "alin": bas = max(0.0, h0)
        elif sag < 0: bas = h0
        if tt[(w["i"] + 1) % len(tt)][2] == "alin": bit = min(u, h1)
        elif sol < 0: bit = h1
        elif w["dayali"]: bit = min(u, h1 - kal)
        if bit - bas > DONUS / 2: w["a"], w["b"], w["u"] = (a[0] + d[0] * bas, a[1] + d[1] * bas), (a[0] + d[0] * bit, a[1] + d[1] * bit), bit - bas
    for w, x, y, boylar in boy_:
        if sum(boylar) > w["u"] + 150:
            raise ValueError(f"Notta 'panel {x}-{y}' toplamı {sum(boylar):.0f} mm, duvar {w['u']:.0f} mm")
        w["boylar"] = boylar
    for w, x, y, h in yuk_:
        uc = h if isinstance(h, tuple) else (h, h)
        if not 50 <= min(uc) <= max(uc) <= 3000:
            raise ValueError(f"Notta 'panel yüksekliği {x}-{y}' {min(uc):.0f} mm; ölçü birimini kontrol edin (ör. 120 cm)")
        w["h"] = min(uc); w["uc"] = uc                     # iki ucu farklıysa üstü eğik panel
    for w in out:                                         # dönüş parçası komşusunun yüksekliğini alır
        if w["kisa"] and not w["yok"] and "uc" not in w and w["u"] < 200:
            h = [((o.get("uc") or (o["h"],) * 2)[1 if y == "solda" else 0]) for y in ("solda", "sagda") if (o := w[y]) and not o["yok"] and not (o["kisa"] and o["u"] < 200)]
            if h: w["h"] = min(h)
    return out if hepsi else [w for w in out if not (w["yok"] and w["secmeli"])]


def _kenarlari_uygula_yeni(L: LeicaOlcu, ay: dict) -> list[tuple]:
    """Ön kenarlar ölçüden bulunur; açık uçlar, uzatma ve alın istisnaları nottan gelir."""
    from . import leica_kural as K, mimar as M
    from shapely.ops import unary_union
    bul, sorular = [], []
    ek_alin = ay["acik_uc"] or set()
    bul += _not_noktalarini_denetle(L, ay); ozel = set()
    L.kenarlar = []; L.paylar = []; L.kenar_adlari = []; L.kenar_ham = []
    for k, ko in enumerate(L.konturlar):
        if ko is None:
            pts = list(L.tezgahlar[k].exterior.coords)[:-1]
            L.kenarlar.append([(a, b, "duvar") for a, b in zip(pts, pts[1:] + pts[:1])]); L.paylar.append(None); L.kenar_adlari.append([()] * len(pts)); L.kenar_ham.append([None] * len(pts))
            bul.append(("kritik", f"Tezgah {k + 1}: kenarlar ayrıştırılamadı, planı elle kontrol edin"))
            continue
        P, N = L.ham[k]
        secili = ay["alin_kenar"] if ay["alin_kenar"] is not None else ek_alin
        sirali = {tuple(sorted(c, key=int)) for c in secili}
        ciftler = lambda e: [tuple(sorted(c, key=lambda x: int(x) if x.isdigit() else 0)) for c in zip(e.adlar, e.adlar[1:])]
        # arada işaret sayılıp atılan nokta varsa (10, 12) çifti 10-11 ve 11-12 ile karşılanır
        secili_mi = lambda c: c in sirali or (all(x.isdigit() for x in c) and all((str(i), str(i + 1)) in sirali for i in range(int(c[0]), int(c[1]))))
        # kenarın yalnız bir ucu alınlıysa (ör. yarımada duvardan ayrıldıktan sonra) kenar o noktada ayrılır
        for ad in [x for e in list(ko.kenarlar) if not e.basamak and (ay["alin_kenar"] is None) and not e.on for x in e.adlar[1:-1]]:
            e = next((e for e in ko.kenarlar if ad in e.adlar[1:-1] and not e.basamak), None)
            if e is None:
                continue
            j = e.adlar.index(ad); c = ciftler(e)
            sol, sag = [secili_mi(x) for x in c[:j]], [secili_mi(x) for x in c[j:]]
            if sol and sag and sol[-1] != sag[0]:
                M.kenari_bol(ko, ad, P, N)
        for e in ko.kenarlar:
            var = any(secili_mi(c) for c in ciftler(e))
            if ay["alin_kenar"] is not None:
                e.on = var or (e.basamak and e.on)
            elif var:
                e.on = True
        for a, b, u in ay["uzatma"]:
            e = next((e for e in ko.kenarlar if a in e.adlar and b in e.adlar and not e.basamak), None)
            if e:
                e.p = (e.p[0] + e.d[1] * u, e.p[1] - e.d[0] * u)
                bul.append(("bilgi", f"Nokta {a}-{b} kenarı {u:.0f} mm dışa uzatıldı (not)"))
        for a, b in ay["duvar_cizgi"]:
            _duvar_cizgisi(ko, dict(zip(L.numaralar, L.noktalar)), a, b, bul)
        ham = M.kose_noktalari(ko.kenarlar); dp = ay["duvar_payi"]
        pay = [ay["on_tasma"] if e.on else -((DUVAR_PAYI if dp is None else dp) if e.basamak else _duvar_payi(ko.kenarlar, i, dict(zip(N, P)), dp)) for i, e in enumerate(ko.kenarlar)]
        for x, y_, v in ay["kenar_tasma"]:                    # kenara özel taşma (eksi: içeri)
            hedefler = [i for i, e in enumerate(ko.kenarlar) if x in e.adlar and y_ in e.adlar]
            if isinstance(v, tuple): hedefler = [i for i in hedefler if not ko.kenarlar[i].basamak] or hedefler
            for i in hedefler:
                pay[i] = v if not isinstance(v, tuple) or M.sirada(ko.kenarlar[i], dict(zip(N, P)), x, y_) else v[::-1]
            if hedefler: ozel.add((x, y_))
        pts = M.kose_noktalari(ko.kenarlar, pay)
        poly = Polygon(pts)
        if not poly.is_valid:
            bul.append(("kritik", f"Tezgah {k + 1}: paylar uygulanınca kontur bozuldu, planı kontrol edin")); poly = ko.poly; pay = [0.0] * len(pay); pts = ham
        L.tezgahlar[k] = poly; L.paylar.append(pay)
        L.kenarlar.append([(a, b, "alin" if e.on else "duvar") for a, b, e in zip(pts, pts[1:] + pts[:1], ko.kenarlar) if math.dist(a, b) > 1])
        L.kenar_adlari.append([tuple(e.adlar) for a, b, e in zip(pts, pts[1:] + pts[:1], ko.kenarlar) if math.dist(a, b) > 1])
        L.kenar_ham.append([(p, q) for a, b, p, q in zip(pts, pts[1:] + pts[:1], ham, ham[1:] + ham[:1]) if math.dist(a, b) > 1])
        if ay["alin_kenar"] is None and ay["acik_uc"] is None:
            if ko.on_bulundu:
                uc = [_kenar_adi(e) for i, e in enumerate(ko.kenarlar) if not e.on and not e.basamak
                      and (ko.kenarlar[i - 1].on or ko.kenarlar[(i + 1) % len(ko.kenarlar)].on)]
                sorular.append({"soru": f"Tezgah {k + 1}: {' ve '.join(uc)} uçları duvara mı dayanıyor? Açıkta kalan uç alınlı kesilir.", "oneri": "açık uç yok"})
                on = ", ".join(_kenar_adi(e) for e in ko.kenarlar if e.on and not e.basamak)
                bul.append(("bilgi", f"Tezgah {k + 1}: ön (alın) kenarlar ölçüden bulundu: {on}"))
            else:
                sorular.append({"soru": f"Tezgah {k + 1}: hangi kenarlar açıkta (alınlı)?", "oneri": "açık uç yok"})
    if not ay["arka_belli"]:
        sorular.append({"soru": "Duvar kenarına ne gelecek? (arka çıta 4 cm / tezgah arası 60 cm / arka yok)", "oneri": "arka çıta 4 cm"})
    if not ay["tasma_belli"] and any(ko and any(e.on for e in ko.kenarlar) for ko in L.konturlar):
        sorular.append({"soru": "Ön taşma kaç mm? (Eski işlerde 6, 10, 20, 25 ve 30 oldu; parça boyunu da etkiler.)", "oneri": "ön taşma 20"})
    bul += [("kritik", f"{s['soru']} Nota yazın, ör. '{s['oneri']}'") for s in sorular]
    bul += [("kritik", m) for m in ay["tasma_hatasi"]]
    for x, y_, pay_ in ay["kenar_tasma"]:
        if (x, y_) not in ozel:
            bul.append(("kritik", f"Notta 'taşma {x}-{y_}' bir kenara denk gelmiyor; aynı kenardaki iki noktayı yazın"))
        elif isinstance(pay_, tuple):
            bul.append(("bilgi", f"Kenar {x}-{y_} iki ucunda farklı: " + ", ".join(f"nokta {n} ucunda {abs(v):g} mm {'içeri' if v < 0 else 'dışarı'}" for n, v in zip((x, y_), pay_)) + " (not)"))
    n_alin = sum(e[2] == "alin" for tt in L.kenarlar for e in tt)
    dp = ay["duvar_payi"]
    bul.append(("bilgi", f"{n_alin} alın kenarı {ay['on_tasma']:g} mm dışa taşırıldı, " + ("duvar kenarları 5 mm, yan duvara dayanan uçlar 2 mm içeri çekildi" if dp is None else f"duvar kenarları ve uçlar {dp:g} mm içeri çekildi (not)")))
    if dp is not None and dp < 2:
        bul.append(("uyari", f"Notta duvar payı {dp:g} mm; lazerin kendi hatası 1–2 mm, tezgah duvara sıkışabilir. {dp:g} cm ise {dp * 10:g} mm yazın"))
    L.kontur = unary_union(L.tezgahlar) if len(L.tezgahlar) > 1 else L.tezgahlar[0]
    bul += _panel_denetle(L, ay)
    L.bulgular += bul; L.sorular += sorular
    return bul


KERF = 4.0


def ek_tezgah(t):
    """Lazerde olmayan küçük tezgah (kağıttan): (kontur, [(ad, alınlı kenar)]). Önü altta; ön ve arka boyu farklıysa iki yana eşit açılır."""
    on, arka, h, kenar = t; f = (on - arka) / 2; x = min(0.0, f)
    p = [(-x, 0), (on - x, 0), (on - f - x, h), (f - x, h)]
    yan = {"on": ("ön", p[0], p[1]), "sag": ("sağ", p[1], p[2]), "arka": ("arka", p[2], p[3]), "sol": ("sol", p[3], p[0])}
    from shapely.geometry import LineString
    return Polygon(p), [(yan[k][0], LineString(yan[k][1:])) for k in ("on", "sag", "arka", "sol") if k in kenar]


def aksesuarlar(L: LeicaOlcu, max_boy: float):
    """Alın şeritleri (alın kenarları) ve arka çıtalar (duvar kenarları): [(tip, uzunluk, en, açıklama)]."""
    out, alin, onde = [], [], []
    ay = L.ayar or {}
    def ad_(k, i):
        try: s = sorted(int(n) for n in L.kenar_adlari[k - 1][i] if n.isdigit())
        except IndexError: s = []
        return f"{s[0]}-{s[-1]}" if len(s) > 1 else f"kenar {i + 1}"
    for k, kenarlar in enumerate(L.kenarlar, 1):
        for i, (a, b, tur) in enumerate(kenarlar):
            u = math.dist(a, b); ns = L.kenar_adlari[k - 1][i] if L.kenar_adlari else ()
            if tur == "alin":
                ozel = next((v for x, y, v in ay.get("kenar_alin") or () if x in ns and y in ns), None)
                if ozel:                                     # bu kenarın alnı derin: şeritten değil, kendi parçasından
                    onde.append(("alin", u, ozel, f"Alın {ad_(k, i)}, {ozel:.0f} mm yüksek (45° gönye)")); continue
                for x, y, w, h in ay.get("ayak") or ():
                    if x in ns and y in ns: u -= w            # ayağın geldiği kısma şerit gitmez
                if u > 30: alin.append((u, f"{ad_(k, i)} ({u:.0f})"))
                continue
            elif ay.get("cita_mm", 40) and u >= 200:
                en, tip, ad = ay.get("cita_mm", 40), "supurgelik", "arka çıta"
            else:
                continue
            adet = max(1, math.ceil(u / max_boy))
            for j in range(adet):
                out.append((tip, u / adet, en, f"Tezgah {k} kenar {i + 1} {ad}" + (f" {j + 1}/{adet}" if adet > 1 else "")))
    for j, t in enumerate(ay.get("ek_tezgah") or (), 1):
        alin += [(s.length, f"E{j} {ad} ({s.length:.0f})") for ad, s in ek_tezgah(t)[1]]
    onde += [("alin", w, h, "Ayak" + (f" {x}-{y}" if x else "") + " (üstü 45° gönye)") for x, y, w, h in ay.get("ayak") or ()]
    # Mimar alını kenar kenar değil plaka boyunda şerit keser; kenarlar bu şeritlerden çıkar. Eni taş kalınlığıdır.
    boy = max_boy; en = serit_eni(ay)
    is_ = []
    for u, ad in alin:
        n = max(1, math.ceil(u / boy)); is_ += [(u / n, ad + (f" {j + 1}/{n}" if n > 1 else "")) for j in range(n)]
    serit = []
    for u, ad in sorted(is_, reverse=True):
        s = next((s for s in serit if s[0] + u + KERF * len(s[1]) <= boy), None)
        if s: s[0] += u; s[1].append(ad)
        else: serit.append([u, [ad]])
    onde += [("alin", boy, en, "Alın şeridi (45° gönye): " + " + ".join(a)) for _, a in serit]
    onde += [("serit", u, e, "Düz şerit (not)" if e <= 100 else "Ek parça (not)") for n, u, e in ay.get("ek_serit") or () for _ in range(n)]
    return onde + out


def _kalite(poly, pts, numara, k, bulgular):
    on = f"Tezgah {k}, " if k else ""
    # Sivri köşeler (iç açı < 25°): kırılma riski
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1, v2 = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 < 1 or l2 < 1:
            continue
        aci = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))))
        ic = aci if poly.buffer(0.5).contains(Point(b[0] + (v1[0] / l1 + v2[0] / l2) * 2, b[1] + (v1[1] / l1 + v2[1] / l2) * 2)) else 360 - aci
        if ic < 25:
            bulgular.append(("kritik", f"{on}Nokta {numara[i]}: {ic:.0f}° sivri köşe — taş bu uçta kırılır (ölçü hatası ya da yanlış kapatma olabilir)"))

    # İnce boğazlar: 100 mm'den dar bölgeler
    ince = poly.difference(poly.buffer(-50, join_style=2).buffer(50, join_style=2))
    for g in getattr(ince, "geoms", [ince]):
        if g.area > 20000:
            c = g.centroid
            yakin = min(range(n), key=lambda i: math.dist(pts[i], (c.x, c.y)))
            bulgular.append(("kritik", f"{on}Nokta {numara[yakin]} çevresi: {g.area / 1e4:.0f} cm² alan 100 mm'den ince — kesilemez/kırılır"))


def bosluklari_yerlestir(L: LeicaOlcu, metin: str) -> list[tuple]:
    """Ölçü notundaki eviye/ocak tanımlarını referans noktası çiftlerine sırayla yerleştirir."""
    from . import leica_kural as K
    bul = []
    tanimlar = K.not_bosluklari(metin)
    yuvalar = []
    for k, t in enumerate(L.tezgahlar):
        for y in K.referans_yuvalari([r for r in L.referanslar if r["tezgah"] == k], t):
            y["tezgah"] = k; yuvalar.append(y)
    yerli, tanimlar = [t for t in tanimlar if t.get("yer")], [t for t in tanimlar if not t.get("yer")]
    for y in K.sahipsiz_onden(metin):
        L.engel.append(f"'{y}' hangi kesim için? Eviye ya da ocak satırının sonuna yazın, ör. ocak 560x490 r5 yer 8-9 önden 50")
    def anlasildi(t):                                 # anlaşılmayan söz varken kesim açılmaz, onayla da geçilmez
        if t.get("fazla"): L.engel.append(f"{t['tur'].capitalize()}: '{t['fazla']}' anlaşılmadı, kesim açılmadı. Düzeltin ya da silin; açıklamaysa önüne # koyun")
        return not t.get("fazla")
    onu = lambda t: f", önden {t['onden']:g} mm" if t.get("onden") is not None else ""
    for t in yerli:
        if not anlasildi(t): continue
        s = _yere_koy(L, t)
        if s is None:
            L.sorular.append({"soru": f"{t['tur'].capitalize()} kesim ölçüsü? (" + (f"{t['dolap']:.0f} mm dolap, " if t["dolap"] else "") + "yeri belli)", "oneri": f"{t['tur']} 760x440 r15 " + t["ad"][t["ad"].lower().find("kenar"):]})
            bul.append(("kritik", f"{t['tur'].capitalize()} kesim ölçüsü notta yok" + (f" ({t['dolap']:.0f} mm dolap)" if t["dolap"] else "") + ": boşluk açılmadı, yeri planda kesik çizgiyle gösterildi")); continue
        if isinstance(s, str):
            bul.append(("kritik", s)); continue
        g, k = s
        L.tezgahlar[k] = L.tezgahlar[k].difference(g); L.bosluklar.append((g, t))
        bul.append(("bilgi", f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} R{t['r']:g}: {t['yer'][0]}{t['yer'][1]}{t['yer'][2]} yerine konuldu{onu(t)}"))
        yuvalar = [y for y in yuvalar if not Point(y["merkez"]).within(g)]
    for y, t in zip(yuvalar, tanimlar):
        if not anlasildi(t): continue
        if not t["w"]:
            bul.append(("kritik", f"{t['tur'].capitalize()} '{t['ad']}' ölçüsü bilinmiyor; nokta {y['refler'][0]}–{y['refler'][1]} arası boş bırakıldı"))
            continue
        tez = L.tezgahlar[y["tezgah"]]
        if t.get("onden") is not None:                # derinliği elle verilmiş: iki işaretin ortası, yazılan mesafede
            t["yer"] = (y["refler"][0], "-", y["refler"][1]); s = _yere_koy(L, t)
            if isinstance(s, str):
                bul.append(("kritik", s)); continue
            g = s[0]
        else:
            g = K.yuvarlak_dikdortgen(*y["merkez"], t["w"], t["h"], min(t["r"], t["h"] / 2 - 1), y["aci"])
        if not tez.buffer(-39.5 if t.get("onden") is not None else -40).contains(g):
            bul.append(("kritik", f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} nokta {y['refler'][0]}–{y['refler'][1]} arasına sığmıyor (kenara 40 mm'den yakın)"))
            continue
        L.tezgahlar[y["tezgah"]] = tez.difference(g)
        L.bosluklar.append((g, t))
        bul.append(("bilgi", f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} R{t['r']:g}: nokta {y['refler'][0]}–{y['refler'][1]} işaretlerinin ortasına yerleştirildi{onu(t)}"))
    for y in yuvalar[len(tanimlar):]:
        bul.append(("kritik", f"Nokta {y['refler'][0]}–{y['refler'][1]} arası {y['genislik']:.0f} mm işaretlenmiş ama notta eviye/ocak yok — boşluk açılmadı"))
    for t in tanimlar[len(yuvalar):]:
        if anlasildi(t): bul.append(("kritik", f"Notta {t['tur']} var ama ölçüde yeri işaretlenmemiş — yerini teyit edin"))
    eviye, ocak = K.bosluk_belirtilmis(metin)
    if not eviye and not ocak:
        cift = _isaret_cifti(L)
        L.sorular.append({"soru": "Eviye ve ocak ölçüsü ile yeri?" + (f" Ölçüde {' ve '.join(cift)} işaretli." if cift else ""),
                          "oneri": f"ocak 560x490 r5 yer {cift[0]}" if cift else "eviye 840x480 r17.5 yer 4+700"})
        bul.append(("kritik", "Notta eviye/ocak bilgisi yok, boşluk açılmadı. Ölçüsünü yazın ya da 'boşluk yok' yazın"))
    elif not (eviye and ocak):
        ad = "ocak" if eviye else "eviye"
        L.sorular.append({"soru": f"Notta {ad} geçmiyor. Yoksa '{ad} yok' yazın; varsa ölçüsünü ve yerini yazın.", "oneri": f"{ad} yok"})
        bul.append(("kritik", f"Notta {ad} geçmiyor; varsa ölçüsünü ve yerini, yoksa '{ad} yok' yazın"))
    from shapely.ops import unary_union
    L.kontur = unary_union(L.tezgahlar) if len(L.tezgahlar) > 1 else L.tezgahlar[0]
    bul += [("kritik", m) for m in L.engel]
    L.bulgular += bul
    return bul


ISARET_ONERI = "işaret noktaları: "


def sablon(L: LeicaOlcu) -> str:
    """Bu ölçünün nokta numaralarıyla doldurulacak not kalıbı. Tahminler yalnız '#' ipucu olarak yazılır, cevap sayılmaz."""
    from . import leica_kural as K
    grup = [n for s in L.sorular if s["oneri"].startswith(ISARET_ONERI) for n in s["oneri"][len(ISARET_ONERI):].split(", ")]
    if not L.kenarlar:
        kenarlari_uygula(L, "")
    on, uc, duvar, enuzun = [], [], [], 0.0
    for ko in L.konturlar:
        if ko is None: continue
        n = len(ko.kenarlar)
        for i, e in enumerate(ko.kenarlar):
            if e.basamak or len([x for x in e.adlar if x.isdigit()]) < 2: continue
            if e.on: on.append(_kenar_adi(e))
            elif ko.kenarlar[i - 1].on or ko.kenarlar[(i + 1) % n].on: uc.append(_kenar_adi(e))
    for tt in L.kenarlar:
        enuzun = max([enuzun] + [math.dist(a, b) for a, b, _ in tt])
    if any(L.konturlar):
        L.ayar = L.ayar or K.not_ayarlari("")
        duvar = [f"{d['ad']} ({d['u']:.0f} mm)" for d in _duvarlar(L)]
    yer = _isaret_cifti(L) + [f"{y['refler'][0]}-{y['refler'][1]}" for k, t in enumerate(L.tezgahlar, 1)
                               for y in K.referans_yuvalari([r for r in L.referanslar if r["tezgah"] == k], t)]
    ip = lambda bas, l: f"{bas}: {', '.join(l)}" if l else ""
    satir = [("İş adı: ", ""),
             ("eviye ___x___ r___ yer ___", ((ip("işaretli yer", yer) + " (eviye mi ocak mı, siz seçin)" if yer else "") or "yer 8-9 = iki nokta ortası, yer 32+606 = 32'den 606 mm") + "; sonuna alttan ya da üstten yazın; ön kenardan mesafesi belliyse 'önden 50' ekleyin"),
             ("ocak ___x___ r___ yer ___", "yoksa satırı 'ocak yok' yapın")]
    if grup:
        satir.append(("işaret noktaları: ___", f"şüpheli: {', '.join(grup)}; gerçek oyuksa 'kenar noktaları: ...' yazın"))
    satir += [("açık uç: ___", (ip("uçlar", uc) + "; " if uc else "") + "hepsi duvardaysa: yok"),
              ("ön taşma ___", ip("ön kenarlar", on)),
              ("taş: ___ cm", "taşın adı ve kalınlığı, ör. Milet 4 cm; alın şeridinin eni buradan gelir"),
              ("alın şeridi ___ mm", "boş kalırsa taş kalınlığı"),
              ("tezgah arası ___ cm", "ya da: arka çıta 4 cm / arka yok"),
              ("plaka ___x___", "boş kalırsa 3200x1600"),
              None,
              ("davlumbaz ___ yer ___", "davlumbazın eni, ör. 700 yer 8-9; 20 cm çıkıntı ve üst parça kendiliğinden eklenir"),
              ("panel yok: ___", ip("duvarlar", duvar)),
              ("panel yüksekliği ___: ___ cm", "yalnız bir duvarın yüksekliği farklıysa, ör. 6-8: 120 cm"),
              ("pencere ___ yer ___ tezgahtan ___", "pencere eni, ortasının yeri ve tezgahtan yüksekliği (mm), ör. 643 yer 14+220 tezgahtan 285"),
              ("pencere: ___", "altında da panel gelmeyen aralık, iki nokta"),
              ("priz ___x___ yer ___ tezgahtan ___", "her delik için ayrı satır, ör. 122x63 yer 18+217 tezgahtan 158"),
              ("panel ___: ___", "duvar ve panel boyları, ör. 5-12: 613+2874"),
              ("priz ___'li duvar ___ soldan ___ üstten ___", "ölçü kağıdındaki gibi panelin sol ve üst kenarından, ör. priz 4'lü duvar 8-12 soldan 2350 üstten 340"),
              ("panel yüksekliği ___: ___-___ cm", "panelin sol ve sağ ucu farklıysa, ör. 8-12: 63,2-62,7 cm"),
              ("kalınlık düş ___ cm", "panel yükseklikleri dolap üstünden ölçüldüyse tezgah kalınlığı düşülür, ör. 3,8 cm"),
              ("duvar payı ___ mm", "duvar kenarları ne kadar içeri; boş kalırsa 5 mm"),
              ("taşma ___: ___", "yalnız bir kenar farklıysa, ör. 4-7: 0"),
              ("uzat ___: ___", "ölçüden uzun yapılacak kenar"),
              ("ek parça ___x___", "lazerde olmayan düz parça, ör. pencere altı 880x70")]
    if enuzun > 3200:
        satir.append(("uzun parça ___", f"en uzun kenar {enuzun:.0f} mm, plakaya sığmayabilir"))
    out = []
    for s in satir:
        if s is None: out += ["", "# Yalnız işinizde varsa doldurun"]
        else: out.append(s[0] + (f"   # {s[1]}" if s[1] else ""))
    return "\n".join(out)


def _isaret_cifti(L):
    g = {}
    for r in L.referanslar:
        if r.get("grup"):
            g.setdefault((r["tezgah"], r["kenar"]), []).append(r["no"])
    return [f"{v[0]}-{v[-1]}" for v in g.values() if len(v) >= 2]


def _kol(poly, m, d):
    """m noktasından geçen, d yönüne dik kesitte tezgah parçası (en yakın)."""
    from shapely.geometry import LineString
    n = (-d[1], d[0])
    ic = poly.intersection(LineString([(m[0] - n[0] * 4000, m[1] - n[1] * 4000), (m[0] + n[0] * 4000, m[1] + n[1] * 4000)]))
    p = [g for g in getattr(ic, "geoms", [ic]) if g.length > 100]
    return min(p, key=lambda g: g.distance(Point(m))) if p else None


def _yere_koy(L: LeicaOlcu, t: dict):
    """Notta yeri verilen boşluk: 'yer 15-16' iki noktanın ortası, 'yer 4+700' 4 numaradan kenar boyunca 700 mm.
    Derinlikte notta 'önden 50' yazıyorsa o; yazmıyorsa mimar kuralı: ocak ve üstten eviye ortada, öbür eviye önden en çok 105 mm.
    Ön kenar: notta adı geçen kenar açıktaysa o (yarımadada iki yan da açıktır), duvardaysa karşısındaki açık kenar."""
    from . import leica_kural as K, mimar as M
    if t.get("kenar"):
        r = _kenar_yeri(L, *t["kenar"])
        if r is None:
            return f"{t['tur'].capitalize()}: {t['kenar'][0]}-{t['kenar'][1]} bir tezgah kenarı değil"
        k, e, m, p, q = r
        return _bosluk_koy(L, t, k, e, m, "{}{}{} mm".format(*t["yer"]), True)
    a, tip, b = t["yer"]
    nok = dict(zip(L.numaralar, L.noktalar))
    if a not in nok or (tip == "-" and b not in nok):
        return f"{t['tur'].capitalize()}: ölçüde {a}{tip}{b} noktası yok"
    if tip == "-":
        m = ((nok[a][0] + nok[b][0]) / 2, (nok[a][1] + nok[b][1]) / 2)
    en = None
    for k, ko in enumerate(L.konturlar):
        if ko is None: continue
        ham = M.kose_noktalari(ko.kenarlar)
        for i, e in enumerate(ko.kenarlar):
            if e.basamak: continue
            p, q = ham[i], ham[(i + 1) % len(ham)]
            u = math.dist(p, q)
            if tip == "+":
                if a not in e.adlar: continue
                skor = -u
            else:
                ab = (nok[b][0] - nok[a][0], nok[b][1] - nok[a][1]); lab = math.hypot(*ab) or 1
                if abs(ab[0] * e.d[0] + ab[1] * e.d[1]) / lab < 0.95: continue
                v = (m[0] - p[0]) * e.d[0] + (m[1] - p[1]) * e.d[1]
                if not 0 <= v <= u: continue
                skor = abs(M._uzaklik(e.p, e.d, m)) - (1 if e.on else 0)
            if en is None or skor < en[0]:
                en = (skor, k, e, p, q)
    if en is None:
        return f"{t['tur'].capitalize()}: {a}{tip}{b} için uygun kenar bulunamadı"
    _, k, e, p, q = en
    if tip == "+":
        va = (nok[a][0] - e.p[0]) * e.d[0] + (nok[a][1] - e.p[1]) * e.d[1]
        s = lambda c: (c[0] - e.p[0]) * e.d[0] + (c[1] - e.p[1]) * e.d[1]
        va = va + float(b) if abs(s(q) - va) >= abs(s(p) - va) else va - float(b)
        m = (e.p[0] + e.d[0] * va, e.p[1] + e.d[1] * va)
    return _bosluk_koy(L, t, k, e, m, f"{a}{tip}{b}", tip == "+")


def _onundeki(L, k, e, on):
    """Kesim, önünde durduğu kenara paralel açılır: ölçü başka bir ön kenardan ('sağdan 3078' tezgahın öbür ucundan) verilmiş
    olabilir ve o kenar birkaç derece dönük olabilir. Kesitin çıktığı ön kenarın yönü; başka kenar değilse e'nin yönü."""
    from shapely.geometry import LineString
    if not e.on: return e.d
    en = None
    for x, y, tur in L.kenarlar[k]:
        u = math.dist(x, y)
        if tur != "alin" or u < 100: continue
        d = ((y[0] - x[0]) / u, (y[1] - x[1]) / u); ara = d[0] * e.d[0] + d[1] * e.d[1]
        s = LineString([x, y]).distance(Point(on))
        if ara > math.cos(math.radians(10)) and s < 2 and (en is None or s < en[0]): en = (s, d)
    return en[1] if en and abs(en[1][0] * e.d[1] - en[1][1] * e.d[0]) > 1e-4 else e.d


def _bosluk_koy(L, t, k, e, m, yazi, kenarda, yon=None):
    from . import leica_kural as K, mimar as M
    tez = Polygon(L.tezgahlar[k].exterior)
    ic = (m[0] - e.d[1] * 50 if kenarda else m[0], m[1] + e.d[0] * 50 if kenarda else m[1]); d = yon or e.d
    kesit = _kol(tez, ic, d)
    if kesit is None:
        return f"{t['tur'].capitalize()}: {yazi} tezgahın dışında kalıyor"
    c0, c1 = kesit.coords[0], kesit.coords[-1]
    on_kenar = [M.LineString([x, y]) for x, y, tur in L.kenarlar[k] if tur == "alin"]
    uz = lambda c: min((l.distance(Point(c)) for l in on_kenar), default=0)
    on, arka = (c0, c1) if uz(c0) <= uz(c1) else (c1, c0)
    ileri = lambda c: (c[1] - m[1]) * e.d[0] - (c[0] - m[0]) * e.d[1]                       # kenardan içeri uzaklık
    if e.on and uz(arka) < 2: on, arka = sorted((c0, c1), key=ileri)                          # yarımada: iki yan da açık, ön adı geçen kenardır
    if kose := kenarda and e.on and min(ileri(c0), ileri(c1)) < -400:
        # köşe: kenarın hizasında taş bitmiyor, kesit öbür kol boyunca uzanıyor; dolabın önü yine bu kenarın uzantısıdır
        i = next(i for i, x in enumerate(L.konturlar[k].kenarlar) if x is e); pay = M.pay_yeri(L.konturlar[k].kenarlar, i, L.paylar[k][i], m) if L.paylar[k] else 0.0
        on, arka = (m[0] + e.d[1] * pay, m[1] - e.d[0] * pay), max(c0, c1, key=ileri)
    elif yon is None and (y := _onundeki(L, k, e, on)) is not e.d: return _bosluk_koy(L, t, k, e, m, yazi, kenarda, y)
    der = math.dist(on, arka); u = ((arka[0] - on[0]) / der, (arka[1] - on[1]) / der)
    if not t["w"]:                                    # ölçüsü yazılmamış: kesim açılmaz, dolabın iki yanı kesik çizgiyle gösterilir
        yan = [((on[0] + d[0] * s, on[1] + d[1] * s), (arka[0] + d[0] * s, arka[1] + d[1] * s)) for s in (-(t["dolap"] or 600) / 2, (t["dolap"] or 600) / 2)]      # dolap eni de yoksa 60 cm'lik yer gösterilir
        L.bekleyen.append((t["tur"], yan, ((on[0] + arka[0]) / 2, (on[1] + arka[1]) / 2))); return None
    orta = (der - t["h"]) / 2; once = t.get("onden")
    if once is None: once = orta if t["tur"] == "ocak" or t.get("montaj") == "ustten" else min(orta, EVIYE_ON)
    elif not kose and uz(on) > 2: return f"{t['tur'].capitalize()}: {yazi} önünde açık kenar yok, 'önden {once:g}' ölçülemedi"
    else: yazi += f", önden {once:g} mm"
    # ön kenar kesime tam paralel değilse 'önden' en yakın köşeden ölçülür: yazılan değer taşta kalan en dar yerdir
    sin = min((abs((l.coords[1][0] - l.coords[0][0]) * d[1] - (l.coords[1][1] - l.coords[0][1]) * d[0]) / l.length for l in on_kenar if l.length > 100 and l.distance(Point(on)) < 2), default=0.0)
    sin = 0.0 if kose or sin > math.sin(math.radians(10)) else sin; kos = math.sqrt(1 - sin * sin)
    if t.get("onden") is not None: once = (once + sin * t["w"] / 2) / kos
    t.update(on_mm=once * kos - sin * t["w"] / 2, on_yeri=on, on_adlar=e.adlar if kose else None); once += t["h"] / 2
    g = K.yuvarlak_dikdortgen(on[0] + u[0] * once, on[1] + u[1] * once, t["w"], t["h"], min(t["r"], t["h"] / 2 - 1),
                              math.degrees(math.atan2(d[1], d[0])))
    if not L.tezgahlar[k].buffer(-39.5 if t.get("onden") is not None else -40).contains(g):     # elle yazılan tam 40 mm geçerli
        return f"{t['tur'].capitalize()} {t['w']:.0f}×{t['h']:.0f} {yazi} yerine sığmıyor (kenara ya da başka boşluğa 40 mm'den yakın)"
    return g, k


def _panel_kes(u, max_boy, ekyeri, yasak=None):
    """Duvar panelinin kesim yerleri. Mimar kuralı: duvar plakaya sığıyorsa tek parça (Lavin 1444, 1527);
    sığmıyorsa ek, tezgahın ek yerine denk gelir (z-o 2874). Ek yeri yetmezse kalan eşit bölünür.
    yasak: (merkez, yarı genişlik) — ek davlumbazdan geçmesin."""
    if u <= max_boy:
        return [0.0, u]
    serbest = lambda c: yasak is None or abs(c - yasak[0]) >= yasak[1]
    aday = sorted(c for c in ekyeri if 100 < c < u - 100 and serbest(c)) + [u]
    kes = [0.0]
    while kes[-1] < u:
        x = kes[-1]; ileri = [c for c in aday if c > x + 1]
        sigan = [c for c in ileri if c - x <= max_boy]
        if sigan:
            kes.append(sigan[-1]); continue
        son = ileri[0]; n = math.ceil((son - x) / max_boy); c = x + (son - x) / n
        if not serbest(c):
            yer = [d for d in (yasak[0] - yasak[1], yasak[0] + yasak[1]) if x + 100 < d <= x + max_boy and son - d <= (n - 1) * max_boy]
            c = min(yer, key=lambda d: abs(d - c)) if yer else c
        kes.append(c)
    return kes


def _pencereler(L, duvarlar):
    """Nottaki tam boy pencereleri duvarlara oturt: {duvar sırası: [(baş, son), ...]} (odadan bakışta mm)."""
    out, yer = {}, []
    for w, a, tip, b in L.ayar.get("pencere") or ():
        yer.append((f"pencere {a}{tip}{b}", *_duvarda(L, duvarlar, "pencere", w, a, tip, b)))
    for w, a, b, sol in L.ayar.get("pencere_sol") or ():                 # duvarın sol ucundan ölçülen
        yer.append((f"pencere {a}-{b} soldan {sol:.0f}", *_soldan(duvarlar, "pencere", w, a, b, sol)))
    for yazi, i, x0, x1 in yer:
        if any(x0 < q and p < x1 for p, q in out.get(i, [])):
            raise ValueError(f"Notta '{yazi}' başka bir pencereyle çakışıyor")
        out.setdefault(i, []).append((x0, x1))
    return out


def _soldan(duvarlar, tur, w, a, b, sol):
    """'duvar 8-12 soldan 1200' ile verilen genişliğin duvarı ve aralığı (odadan bakışta): (duvar sırası, baş, son)."""
    yazi = f"{tur} {a}-{b} soldan {sol:.0f}"; i = next((i for i, d in enumerate(duvarlar) if a in d["adlar"] and b in d["adlar"]), None)
    if i is None or duvarlar[i]["yok"]:
        raise ValueError(f"Notta '{yazi}' panel gelen bir duvara denk gelmiyor. Duvarlar: {', '.join(d['ad'] for d in duvarlar)}")
    u = duvarlar[i]["u"]
    if sol + w > u + 30:
        raise ValueError(f"Notta '{yazi}' {duvarlar[i]['ad']} duvarına sığmıyor (duvar {u:.0f} mm, {tur} {sol:.0f}–{sol + w:.0f})")
    return i, sol, min(sol + w, u)


def _kesikler(L, duvarlar, pencere):
    """Altında panel kalan pencereler ve priz delikleri: {duvar sırası: [(tür, yazı, kutu)]}; kutu duvarın odadan görünüşünde (mm)."""
    from shapely.geometry import box
    out = {}
    alttan = [(tur, w, h, alt, f"{tur} {a}{tip}{b}", *_duvarda(L, duvarlar, tur, w, a, tip, b)) for tur, w, h, a, tip, b, alt in L.ayar.get("kesik") or ()]
    for tur, w, h, a, b, sol, alt in L.ayar.get("kesik_alt") or ():      # duvarın sol ucundan ve tezgahtan ölçülenler
        yazi = f"{tur} {a}-{b} soldan {sol:.0f}"
        if h is None and tur == "priz": w, h, sol, alt = _kasa(w, sol, alt)
        alttan.append((tur, w, h, alt, yazi, *_soldan(duvarlar, tur, w, a, b, sol)))
    for tur, w, h, alt, yazi, i, x0, x1 in alttan:
        H = duvarlar[i]["h"]
        if alt < 20:
            raise ValueError(f"Notta '{yazi}' tezgahtan {alt:.0f} mm yukarıda; altında panel kalmıyorsa satırı tezgahtan ölçüsüz yazın" if tur == "pencere"
                             else f"Notta '{yazi}' tezgaha çok yakın ({alt:.0f} mm)")
        ust = alt + h if h else H
        if tur == "pencere":                              # duvar ucunda ince dil bırakma
            d = duvarlar[i]; sol, sag = 30.0, d["u"] - 30
            if not w:                                     # iki nokta duvarın uç noktasıysa pencere duvar ucuna kadar
                nok = dict(zip(L.numaralar, L.noktalar)); v = [_konum(d, nok[n]) for n in d["adlar"] if n in nok]
                sol, sag = max(sol, min(v) + 1), min(sag, max(v) - 1)
            x0, x1 = -200.0 if x0 < sol else x0, d["u"] + 200 if x1 > sag else x1
        if alt > H - 20 or (tur == "priz" and ust > H - 20):
            raise ValueError(f"Notta '{yazi}' {duvarlar[i]['ad']} duvarındaki panele sığmıyor (panel {H:.0f} mm yüksek, {tur} tezgahtan {alt:.0f} mm yukarıda başlıyor)")
        k = box(x0, alt, x1, H + 1 if ust > H - 20 else ust)       # panelin üstüne varan pencere üstten açık kalır
        if any(k.distance(g) < 20 for _, _, g in out.get(i, [])) or any(x0 < q and p < x1 for p, q in pencere.get(i, [])):
            raise ValueError(f"Notta '{yazi}' başka bir pencere ya da priz ile çakışıyor")
        out.setdefault(i, []).append((tur, yazi, k))
    for tur, w, h, a, b, sol, ust in L.ayar.get("kesik_sol") or ():      # panelin sol ve üst kenarından ölçülenler
        aday = [i for i, d in enumerate(duvarlar) if a in d["adlar"] and b in d["adlar"]]; yazi = f"{tur} {a}-{b} soldan {sol:.0f}"
        if not aday or duvarlar[aday[0]]["yok"]:
            raise ValueError(f"Notta '{yazi}' panel gelen bir duvara denk gelmiyor. Duvarlar: {', '.join(d['ad'] for d in duvarlar)}")
        i = aday[0]
        if h is None:                                     # n'li priz: kağıtta yuvarlak kasanın dışına ölçülmüş
            w, h, sol, ust = _kasa(w, sol, ust)
        hu = _panel_ustu(duvarlar[i], sol + w / 2)
        k = box(sol if sol > 0 or tur != "kertik" else -1, hu - ust - h, sol + w, hu - ust + (50 if tur == "kertik" else 0))
        if k.bounds[1] < 20 or sol + w > (sum(duvarlar[i].get("boylar") or ()) or duvarlar[i]["u"]):
            raise ValueError(f"Notta '{yazi}' {duvarlar[i]['ad']} duvarındaki panele sığmıyor")
        if any(k.distance(g) < 15 for _, _, g in out.get(i, [])) or any(sol < q and p < sol + w for p, q in pencere.get(i, [])):
            raise ValueError(f"Notta '{yazi}' başka bir pencere, kertik ya da priz ile çakışıyor")
        out.setdefault(i, []).append((tur, yazi, k))
    return out


PRIZ, KASA, KASA_ARA = (51.0, 63.0), 60.0, 71.0      # mimar ikili prizi 122x63 kesiyor (Lavin): 51 + 71; kasa Ø60


def _kasa(n, yan, dik):
    """n'li prizin kesimi: (en, boy, yandan, dikeyden). Kağıtta yuvarlak kasanın dışına ölçülmüş."""
    return PRIZ[0] + KASA_ARA * (n - 1), PRIZ[1], yan + (KASA - PRIZ[0]) / 2, dik + (KASA - PRIZ[1]) / 2


def _panel_ustu(d, x):
    """Panelin x'teki yüksekliği (odadan bakışta soldan)."""
    l, r = d.get("uc") or (d["h"], d["h"]); u = sum(d.get("boylar") or ()) or d["u"]
    return l + (r - l) * x / u


def _duvarda(L, duvarlar, tur, w, a, tip, b):
    """Notta 'yer' ile verilen genişliğin duvarı ve duvardaki aralığı: (duvar sırası, baş, son)."""
    nok = dict(zip(L.numaralar, L.noktalar)); yazi = f"{tur} {a}{tip}{b}"
    if tip == "+":
        aday = [i for i, d in enumerate(duvarlar) if a in d["adlar"]]
        i = max(aday, key=lambda i: duvarlar[i]["u"], default=None)
    else:
        uz = lambda i: max(_nokta_kenar(nok[n], duvarlar[i]["a"], duvarlar[i]["b"]) for n in (a, b))
        i = min(range(len(duvarlar)), key=uz, default=None)
        if i is not None and uz(i) > 400: i = None
    if i is None:
        raise ValueError(f"Notta '{yazi}' bir duvara denk gelmiyor. Duvarlar: {', '.join(d['ad'] for d in duvarlar)}")
    d = duvarlar[i]
    if d["yok"]:
        raise ValueError(f"Notta '{yazi}' panel gelmeyecek denilen {d['ad']} duvarında")
    pa = _konum(d, nok[a])
    if tip == "+":
        m = pa + float(b) if d["u"] - pa >= pa else pa - float(b)
        x0, x1 = m - w / 2, m + w / 2
    else:
        x0, x1 = sorted((pa, _konum(d, nok[b])))
        if w: x0, x1 = (x0 + x1 - w) / 2, (x0 + x1 + w) / 2
    if x1 - x0 < (100 if tur == "pencere" else 30) or x0 < -30 or x1 > d["u"] + 30:
        raise ValueError(f"Notta '{yazi}' {d['ad']} duvarına sığmıyor (duvar {d['u']:.0f} mm, {tur} {x0:.0f}–{x1:.0f})")
    return i, max(x0, 0.0), min(x1, d["u"])


def _konum(d, m):
    """Noktanın duvar boyunca yeri; odadan bakınca soldan (mm)."""
    a, b, u = d["a"], d["b"], d["u"]
    return u - ((m[0] - a[0]) * (b[0] - a[0]) + (m[1] - a[1]) * (b[1] - a[1])) / u


def _kenarda_ilerle(L, a, mm):
    """a noktasından, üzerinde olduğu en uzun kenar boyunca (kenarın uzun tarafına) mm kadar ilerideki yer."""
    from . import mimar as M
    p0 = dict(zip(L.numaralar, L.noktalar))[a]; en = None
    for ko in L.konturlar:
        if ko is None: continue
        ham = M.kose_noktalari(ko.kenarlar)
        for i, e in enumerate(ko.kenarlar):
            p, q = ham[i], ham[(i + 1) % len(ham)]
            if a in e.adlar and not e.basamak and (en is None or math.dist(p, q) > en[0]):
                en = (math.dist(p, q), e.d, 1 if math.dist(q, p0) >= math.dist(p, p0) else -1)
    return en and (p0[0] + en[1][0] * en[2] * mm, p0[1] + en[1][1] * en[2] * mm)


def _davlumbaz_yeri(L, duvarlar):
    """Nottaki davlumbazın duvarı ve ortasının duvardaki yeri (odadan bakışta soldan); davlumbaz yoksa (None, None)."""
    ay = L.ayar or {}; dv = ay.get("davlumbaz"); nok = dict(zip(L.numaralar, L.noktalar))
    if not dv:
        if not ay.get("davlumbaz_sol"): return None, None
        w, _, a, b, sol = ay["davlumbaz_sol"]; i, x0, x1 = _soldan(duvarlar, "davlumbaz", w, a, b, sol)
        return i, x0 + w / 2
    if not duvarlar or dv[2] not in nok or dv[3] not in nok:
        raise ValueError(f"Davlumbaz için {dv[2]}-{dv[3]} yakınında duvar kenarı bulunamadı")
    dm = ((nok[dv[2]][0] + nok[dv[3]][0]) / 2, (nok[dv[2]][1] + nok[dv[3]][1]) / 2)
    if ay.get("davlumbaz_kay"):                           # 'yer 1+308': noktadan kenar boyunca, ocaktaki gibi
        dm = _kenarda_ilerle(L, dv[2], ay["davlumbaz_kay"])
        if dm is None:
            raise ValueError(f"Davlumbaz için {dv[2]} numaralı nokta bir tezgah kenarında değil")
    i = min(range(len(duvarlar)), key=lambda i: _nokta_kenar(dm, duvarlar[i]["a"], duvarlar[i]["b"]))
    if duvarlar[i]["yok"]:
        raise ValueError(f"Davlumbaz, panel gelmeyecek denilen {duvarlar[i]['ad']} duvarında")
    return i, _konum(duvarlar[i], dm)


def paneller(L: LeicaOlcu, max_boy: float, ekler=()):
    """Tezgah arası duvar panelleri: [(kontur, açıklama)]."""
    return [(p["kontur"], p["not"]) for p in panel_parcalari(L, max_boy, ekler)]


def panel_parcalari(L: LeicaOlcu, max_boy: float, ekler=()):
    """Tezgah arası duvar panelleri: [{kontur, not, alin (45° kenarlar), yazilar ('alt', 'i33.3')}]. Panelsiz duvar ve pencere nottan gelir;
    'tezgahtan' ölçüsü yazılmayan pencere tam yükseklikte boş kalır, yazılanın altında panel kalır. Priz delikleri de nottandır."""
    from shapely.geometry import box
    from shapely.affinity import translate
    from . import parca as P
    ay = L.ayar or {}; out = []
    if not ay.get("panel_mm"):
        return out
    dv = ay.get("davlumbaz") or ay.get("davlumbaz_sol"); kal, r5 = ay.get("panel_kal") or PANEL_KAL, ay.get("ic_kose") or 0.0
    duvarlar = _duvarlar(L); pencere = _pencereler(L, duvarlar); kesik = _kesikler(L, duvarlar, pencere)
    hedef, dv_yer = _davlumbaz_yeri(L, duvarlar)
    for x, y, _ in ay.get("cila") or ():
        if not any(x in d["adlar"] and y in d["adlar"] and not d["yok"] for d in duvarlar):
            raise ValueError(f"Notta 'cila duvar {x}-{y}' panel gelen bir duvara denk gelmiyor")
    for i, d in enumerate(duvarlar):
        if d["yok"]:
            continue
        h, kesikler = d["h"], list(kesik.get(i, []))
        v = dv_yer if i == hedef else None; bas, bit = -kal if d["sol45"] else 0.0, d["u"] + (kal if d["sag45"] else 0.0)
        ekyeri = [_konum(d, c) for e in ekler for c in (e.coords[0], e.coords[-1]) if _nokta_kenar(c, d["a"], d["b"]) < 20]
        ara, x = [], bas                                  # pencereler arasında kalan duvar kısımları
        for p, q in sorted(pencere.get(i, [])) + [(bit, bit)]:
            if p - x >= 30: ara.append((x, p))
            x = q
        parca = []
        if d.get("boylar"):                               # boylar nottan: soldan sağa
            if pencere.get(i):
                raise ValueError(f"{d['ad']} duvarı için panel boyları yazılmış; pencere satırını kaldırın")
            if max(d["boylar"]) > max_boy:
                raise ValueError(f"{d['ad']} duvarındaki {max(d['boylar']):.0f} mm panel plakaya sığmıyor")
            kes = _panel_kes(d["u"], max_boy, ekyeri, (v, dv[0] / 2 + 100) if v is not None else None)
            x = kes[1] - d["boylar"][0] if len(kes) > 2 and abs(kes[1] - d["boylar"][0]) < 50 else bas   # ek tezgah ekinde kalsın
            for w in d["boylar"]:
                parca.append((x, x + w)); x += w
            ara = []
        for x0, x1 in ara:
            yasak = (v - x0, dv[0] / 2 + 100) if v is not None else None
            kes = [x0 + c for c in _panel_kes(x1 - x0, max_boy, [c - x0 for c in ekyeri], yasak)]
            parca += list(zip(kes, kes[1:]))
        kondu, acilan = False, set(); acik = d.get("boylar") and sum(d["boylar"]) < d["u"] - 150      # yazılan boylar duvarı kapatmıyorsa arada pencere vardır
        cila = {k: v for x, y, c in ay.get("cila") or () if x in d["adlar"] and y in d["adlar"] for k, v in c.items()}      # aynı duvara birden çok satır yazılabilir
        for j, (x0, x1) in enumerate(parca, 1):
            p = Polygon([(0, 0), (x1 - x0, 0), (x1 - x0, _panel_ustu(d, x1)), (0, _panel_ustu(d, x0))]); ek = ""; taban = P._taban(p)
            if v is not None and x0 <= v - dv[0] / 2 and v + dv[0] / 2 <= x1:
                p = p.union(box(v - x0 - dv[0] / 2, h - 1, v - x0 + dv[0] / 2, h + dv[1])); ek = " + davlumbaz"; kondu = True
                if any(t == "pencere" and k.bounds[0] < v + dv[0] / 2 and v - dv[0] / 2 < k.bounds[2] for t, _, k in kesikler):
                    raise ValueError(f"Davlumbaz ile pencere {d['ad']} duvarında çakışıyor; yerlerini kontrol edin")
            gonye = []
            for t, yazi, k in kesikler:
                if k.bounds[0] >= x1 or k.bounds[2] <= x0: continue
                if t == "priz" and not (k.bounds[0] >= x0 + 20 and k.bounds[2] <= x1 - 20):
                    raise ValueError(f"Notta '{yazi}' panelin kenarına ya da ekine 20 mm'den yakın; yerini ya da panel boylarını değiştirin")
                acilan.add(yazi); k = translate(k, -x0, 0); p = p.difference(P.yuvarla_delik(k, r5) if t == "priz" else k)
                if p.geom_type != "Polygon":
                    raise ValueError(f"Notta '{yazi}' paneli ikiye bölüyor; yerini kontrol edin")
                if t == "pencere" and ay.get("pencere_gonye"): gonye.append(k)
                ek += "" if f" + {t}" in ek else f" + {t}"
            # cila: kenarın yazdığı parçaya düşen kısmı (ekli panelde sol uç ilk, sağ uç son parçadadır)
            c = _parca_cilasi(cila, x0, x1, parca[0][0], parca[-1][1]) if cila else {}
            if cila and "kertik" in cila:                     # tam boy pencerenin iki yanı da oyuk kenarıdır
                if j > 1 and (acik or x0 - parca[j - 2][1] > 1): c["sol"] = (None, None)
                if j < len(parca) and (acik or parca[j][0] - x1 > 1): c["sag"] = (None, None)
            ek += P.cila_yazisi(c)
            yazilar = [("alt", s) for s in P.yan_kenarlari(p, "alt", taban)[:1]] + P.cila_kenarlari(p, c, taban)
            alin = (P.yan_kenarlari(p, "sol", taban) if j == 1 and d["sol45"] else []) + (P.yan_kenarlari(p, "sag", taban) if j == len(parca) and d["sag45"] else [])
            alin += [s for s in P.yan_kenarlari(p, "kertik", taban) + [_ for r in p.interiors for _ in _kenarlar_ayri(r)] if any(k.exterior.distance(s.interpolate(0.5, normalized=True)) < 1 for k in gonye)]
            out.append({"kontur": P.ic_kose(p, r5), "not": f"Duvar {d['ad']} paneli{ek}" + (f" {j}/{len(parca)}" if len(parca) > 1 else ""), "alin": alin, "yazilar": yazilar})
        for _, yazi, _ in kesikler:
            if yazi not in acilan:
                raise ValueError(f"Notta '{yazi}' {d['ad']} duvarında panel olmayan yere denk geliyor")
        if kondu and ay.get("davlumbaz_ust"):             # davlumbazın arkasındaki üst parça (z-o 700×500, Marmaris 839×503)
            p = box(0, 0, dv[0], ay["davlumbaz_ust"]); out.append({"kontur": p, "not": "Davlumbaz üstü parçası", "alin": [], "yazilar": [("alt", s) for s in P.yan_kenarlari(p, "alt")]})
        if v is not None and not kondu:
            raise ValueError("Davlumbaz çıkıntısı panele yerleştirilemedi (pencereyle çakışıyor ya da panele sığmıyor); yerini ve ölçüsünü kontrol edin")
    return out


def _kenarlar_ayri(halka):
    from shapely.geometry import LineString
    c = list(halka.coords); return [LineString([a, b]) for a, b in zip(c, c[1:]) if math.dist(a, b) > 1]


def _parca_cilasi(cila: dict, x0: float, x1: float, bas: float, bit: float) -> dict:
    """Duvarın cila notundan bu panele düşen: yanlar yalnız uçtaki parçada, ölçülü üst kenar uçtan başlayarak."""
    c = {}
    for yan, (boy, nereden) in cila.items():
        if yan == "sol" and x0 > bas + 1 or yan == "sag" and x1 < bit - 1: continue
        if yan in ("ust", "ust_sag", "alt") and boy:
            kalan = boy - (x0 - bas) if nereden != "sagdan" else boy - (bit - x1)
            if kalan <= 1: continue
            c[yan] = (None, None) if kalan >= x1 - x0 - 1 else (kalan, nereden)
        else: c[yan] = (boy, nereden)
    return c


def _nokta_kenar(m, a, b):
    from shapely.geometry import LineString
    return LineString([a, b]).distance(Point(m))


def _kollar(L: LeicaOlcu, k: int, W: float, H: float):
    """Tezgahın düz kolları ve her kolun plakaya sığan parçaları: [(kol, parçalar, ekler)], köşe ekleri, boşluklar, eksen."""
    from . import mimar as M
    from .leica_kural import baskin_aci
    t0, teta = L.tezgahlar[k], baskin_aci(L.ham[k][0]); delik = [Polygon(r) for r in t0.interiors]
    ps, ek = M.koseden_bol(L.konturlar[k], L.paylar[k], Polygon(t0.exterior))
    out = []
    for p in ps:                                          # ek, kolun ön kenarına dik kesilir (Alpesin 3080, Marmaris 3081: 90,00°)
        t = _on_acisi(L, k, p, teta); qs, es = M.uzunu_bol(p, delik, W, H, t, (L.ayar or {}).get("uzun_parca")); out.append((p, qs, es, t if len(qs) > 1 else teta))
    return out, ek, delik, teta


def _on_acisi(L, k: int, p, teta: float) -> float:
    """Kolun en uzun ön kenarının açısı, ana eksene en yakın haliyle; ön kenarı yoksa ya da eğikse (>3°) ana eksen."""
    from shapely.geometry import LineString
    sinir = p.exterior.buffer(0.5); en = max(((LineString([a, b]).intersection(sinir).length, a, b) for a, b, tur in L.kenarlar[k] if tur == "alin"), default=(0,))
    if en[0] < 300: return teta
    f = (math.degrees(math.atan2(en[2][1] - en[1][1], en[2][0] - en[1][0])) - teta + 45) % 90 - 45
    return teta + f if abs(f) <= 3 else teta


def uzun_kollar(L: LeicaOlcu, W: float, H: float) -> list[dict]:
    """Tek parça çıkmayan kollar ve bölündükleri boylar (mm), uzun parça önde. Bölünemeyen tezgah atlanır: nedenini tasarla söyler."""
    from shapely import affinity
    def olcu(g, teta): x0, y0, x1, y1 = affinity.rotate(g, -teta, origin=(0, 0)).bounds; return x1 - x0, y1 - y0
    out = []
    for k in range(len(L.tezgahlar)):
        if not (k < len(L.konturlar) and L.konturlar[k] is not None and L.paylar and L.paylar[k]): continue
        try: kollar, _, _, _ = _kollar(L, k, W, H)
        except ValueError: continue
        for p, qs, _, t in kollar:
            if len(qs) < 2: continue
            o = olcu(p, t); i = int(o[1] > o[0]); out.append({"boy": o[i], "parcalar": sorted((olcu(q, t)[i] for q in qs), reverse=True)})      # hepsi kolun boyunca ölçülür: kısa ekin derinliği boyundan büyük olabilir
    return out


def tasarla(L: LeicaOlcu, W: float, H: float):
    """Her tezgahı plakaya sığacak şekilde böler. Döner: (parçalar, toplam ek, ek çizgisi parçaları)."""
    from .bolme import bol
    from shapely.geometry import LineString
    from shapely import affinity
    parcalar, toplam, segler = [], 0.0, []
    L.parca_teta = []                     # her parçanın kendi ekseni (sıkı kutu için)
    for k, t0 in enumerate(L.tezgahlar):
        ko = L.konturlar[k] if k < len(L.konturlar) else None
        if ko is not None and getattr(L, "paylar", None) and L.paylar[k]:
            kollar, ek, delik, teta = _kollar(L, k, W, H)
            for _, qs, es, t in kollar:
                for q in qs:
                    for d in delik:
                        q = q.difference(d)
                    parcalar.append(q); L.parca_teta.append(t)
                ek += es
            for e in ek:                       # ek çizgisi boşluğun üstünden geçmemeli
                if any(e.distance(d) < 40 for d in delik):
                    L.bulgular.append(("kritik", "Ek yeri eviye/ocak boşluğuna 40 mm'den yakın; boşluğun yerini kontrol edin"))
            toplam += sum(e.length for e in ek); segler += ek
            continue
        # tezgahın kendi ekseninde böl (kenarlar tam yatay/dikey olsun), sonra geri döndür
        teta = L.teta                     # diklik kuralının kullandığı eksen: kenarlar bu çerçevede tam yatay/dikey
        t = affinity.rotate(t0, -teta, origin=(0, 0))
        geri = lambda g: affinity.rotate(g, teta, origin=(0, 0))
        ps, ek, cz = bol(t, W, H, duz_tercih=True)
        parcalar += [geri(p) for p in ps]; toplam += ek; L.parca_teta += [teta] * len(ps)
        x0, y0, x1, y1 = t.bounds
        for eks, v, _ in cz:
            ln = LineString([(v, y0 - 10), (v, y1 + 10)] if eks == "x" else [(x0 - 10, v), (x1 + 10, v)])
            g = t.intersection(ln).difference(t.exterior.buffer(2))
            segler += [geri(s) for s in getattr(g, "geoms", [g]) if s.length > 1]
    return parcalar, toplam, segler
