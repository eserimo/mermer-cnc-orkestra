"""Ajanlar. Her ajan tek bir işten sorumlu; ortak 'Baglam' (kara tahta) üzerinden haberleşir.

  Olcu    : serbest ölçü notu / Leica DXF  -> iş spesifikasyonu (Claude, yoksa kural tabanlı)
  Tasarim : spesifikasyon -> parçalar (kural motoru)
  Damar   : plaka fotoğrafları -> damar haritası, kusurlar
  Yerlesim: parçalar + plakalar -> en az plaka, en güzel damar yerleşimi
  Hata    : her adımdan sonra denetler, düzeltme önerir ya da işi durdurur
  CNC     : katmanlı DXF + G-kodu, makine kuyruğuna gönderim
"""
from __future__ import annotations
import json, math, os, re, shutil, time
from dataclasses import dataclass, field
from .generator import generate
from .katalog import KATALOG
from .nesting import Slab, adaylar, dogrula, placed_geom
from .model import TEZGAH
from . import llm


@dataclass
class Sorun:
    seviye: str          # "kritik" | "uyari" | "bilgi"
    kaynak: str          # hangi ajan buldu
    mesaj: str
    duzeltme: dict | None = None   # otomatik düzeltme talimatı


@dataclass
class Baglam:
    girdi_metin: str = ""
    girdi_dxf: str | None = None
    spec: dict | None = None
    parts: list = field(default_factory=list)
    stok: list = field(default_factory=list)
    analizler: dict = field(default_factory=dict)     # slab id -> PlakaAnalizi
    layouts: list = field(default_factory=list)
    estetik: dict = field(default_factory=dict)
    sorunlar: list = field(default_factory=list)
    dosyalar: list = field(default_factory=list)
    cikti_dizin: str = "cikti/is"
    kerf: float = 4.0
    trim: float = 15.0
    log: list = field(default_factory=list)
    leica: object = None           # LeicaOlcu (ham Disto ölçüsü)
    ekler: list = field(default_factory=list)
    sade: bool = False             # yalnız 2D ölçü + not -> final çizim (stok, fotoğraf ve makine dosyası yok)
    onayli: bool = False           # insan, ölçü bulgularını görüp devam dedi


class Ajan:
    ad = "ajan"
    def __init__(self, yayinla): self.yayinla = yayinla
    def bilgi(self, msg, **veri): self.yayinla(self.ad, msg, **veri)
    def calis(self, b: Baglam): raise NotImplementedError


# ───────────────────────── ÖLÇÜ AJANI ─────────────────────────
SPEC_SEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["proje", "malzeme", "tezgahlar", "eksikler"],
    "properties": {
        "proje": {"type": "string"},
        "malzeme": {"type": "object", "additionalProperties": False, "required": ["ad", "kalinlik", "damar_kilit"],
                    "properties": {"ad": {"type": "string"}, "kalinlik": {"type": "number"}, "damar_kilit": {"type": "boolean"}}},
        "tezgahlar": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["ad", "boy", "derinlik", "sol_aci", "sag_aci", "alin", "supurgelik", "bosluklar"],
            "properties": {
                "ad": {"type": "string"}, "boy": {"type": "number"}, "derinlik": {"type": "number"},
                "sol_aci": {"type": "number"}, "sag_aci": {"type": "number"}, "alin": {"type": "boolean"},
                "supurgelik": {"type": "array", "items": {"type": "string", "enum": ["arka", "sol", "sag"]}},
                "bosluklar": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["tip", "model", "merkez_x"],
                    "properties": {"tip": {"type": "string", "enum": ["eviye", "ocak", "lavabo"]},
                                   "model": {"type": "string", "enum": list(KATALOG)},
                                   "merkez_x": {"type": "number"}}}}}}},
        "eksikler": {"type": "array", "items": {"type": "string"}},
    },
}

OLCU_SISTEM = f"""Sen bir mermer atölyesinin ölçü yorumlama ajanısın. Saha ekibinin yazdığı Türkçe ölçü notunu
iş spesifikasyonuna çevirirsin. Tüm ölçüler milimetredir; 'cm' yazılmışsa mm'ye çevir.
Kurallar:
- Ölçü uydurma. Notta olmayan bir ölçü gerekiyorsa makul varsayılanı kullan (derinlik 600, açı 90,
  kalınlık 20, alın var, süpürgelik arka) ve bunu 'eksikler' listesine açıkça yaz.
- Duvar gönyede değilse sol_aci/sag_aci derece olarak gir (90 = gönye).
- Boşluk merkez_x, tezgahın sol ucundan boşluk merkezine olan mesafedir. Not 'soldan 120 cm'den başlıyor'
  diyorsa merkez = başlangıç + boşluk eni / 2.
- Eviye/ocak modeli için en yakın katalog kaydını seç: {json.dumps({k: v[:2] for k, v in KATALOG.items()})}
- Damar eşleşmesi / kitap açma istenmişse damar_kilit=true."""


def _kural_tabanli_olcu(metin: str) -> dict:
    """Claude erişimi yokken basit kalıplarla ayrıştırma (örn: 'Ana duvar 317.4 x 61.6 cm, eviye 139, ocak 267')."""
    tez, eksik = [], ["Claude bağlantısı yok: kural tabanlı ayrıştırma kullanıldı, sonucu kontrol edin."]
    for satir in [s for s in re.split(r"[\n;]+", metin) if s.strip()]:
        m = re.search(r"(\d+[.,]?\d*)\s*[x×*]\s*(\d+[.,]?\d*)\s*(mm|cm)?", satir, re.I)
        if not m:
            continue
        f = 10 if (m.group(3) or "").lower() == "cm" or float(m.group(1).replace(",", ".")) < 600 else 1
        boy, der = (float(m.group(i).replace(",", ".")) * f for i in (1, 2))
        t = {"ad": satir.split(m.group(0))[0].strip(" :-") or f"Tezgah {len(tez) + 1}", "boy": boy, "derinlik": der,
             "sol_aci": 90, "sag_aci": 90, "alin": "alınsız" not in satir.lower(), "supurgelik": ["arka"], "bosluklar": []}
        for tip, model in (("eviye", "blanco_legra_6s_15"), ("ocak", "ocak_60"), ("lavabo", "lavabo_oval_50")):
            mm = re.search(tip + r"\w*\s*(?:merkez\s*)?(\d+[.,]?\d*)", satir, re.I)
            if mm:
                t["bosluklar"].append({"tip": tip, "model": model, "merkez_x": float(mm.group(1).replace(",", ".")) * f})
        a = re.search(r"sa[gğ]\s*a[cç][ıi]\s*(\d+[.,]?\d*)", satir, re.I)
        if a: t["sag_aci"] = float(a.group(1).replace(",", "."))
        a = re.search(r"sol\s*a[cç][ıi]\s*(\d+[.,]?\d*)", satir, re.I)
        if a: t["sol_aci"] = float(a.group(1).replace(",", "."))
        tez.append(t)
    return {"proje": metin.strip().splitlines()[0][:60] if metin.strip() else "İş",
            "malzeme": {"ad": "Mermer 20 mm", "kalinlik": 20, "damar_kilit": "damar" in metin.lower()},
            "tezgahlar": tez, "eksikler": eksik}


class OlcuAjani(Ajan):
    ad = "Ölçü"
    def calis(self, b: Baglam):
        if b.spec:
            self.bilgi("Hazır spesifikasyon kullanılıyor"); return
        if b.girdi_dxf:
            self.bilgi("Leica / mimar DXF'i okunuyor")
            from .dxf_import import import_dxf
            from . import leica, leica_kural
            ad = leica_kural.is_adi(b.girdi_metin) or os.path.splitext(os.path.basename(b.girdi_dxf))[0]
            ham = leica.ham_leica_mi(b.girdi_dxf)
            b.parts = [] if ham else import_dxf(b.girdi_dxf)
            if ham or (not b.parts and leica.leica_mi(b.girdi_dxf)):
                b.leica = leica.oku(b.girdi_dxf, b.girdi_metin or "")
                leica.kenarlari_uygula(b.leica, b.girdi_metin or "")
                leica.bosluklari_yerlestir(b.leica, b.girdi_metin or "")
                b.spec = {"proje": ad, "_dxf": True, "_leica": True, "tezgahlar": []}
                L = b.leica
                self.bilgi(f"Ham Leica ölçüsü: {len(L.noktalar)} nokta, birim ×{L.olcek:g} → mm; mimar kurallarıyla "
                           f"{len(L.tezgahlar)} tezgah, {len(L.referanslar)} referans noktası, {len(L.bosluklar)} boşluk; alan {L.kontur.area / 1e6:.2f} m²")
                return
            b.spec = {"proje": ad, "_dxf": True, "tezgahlar": []}
            self.bilgi(f"DXF'ten {len(b.parts)} parça okundu"); return
        self.bilgi("Ölçü notu Claude ile yorumlanıyor")
        spec = None
        try:
            spec = llm.json_iste(OLCU_SISTEM, b.girdi_metin, SPEC_SEMA)
        except RuntimeError as e:
            b.sorunlar.append(Sorun("uyari", self.ad, str(e)))
        if spec is None:
            self.bilgi("Claude erişimi yok, kural tabanlı ayrıştırıcıya geçildi")
            spec = _kural_tabanli_olcu(b.girdi_metin)
        for e in spec.pop("eksikler", []):
            b.sorunlar.append(Sorun("uyari", self.ad, e))
        b.spec = spec
        self.bilgi(f"{len(spec['tezgahlar'])} tezgah tanımlandı", spec=spec)


# ───────────────────────── TASARIM AJANI ─────────────────────────
class TasarimAjani(Ajan):
    ad = "Tasarım"
    def calis(self, b: Baglam):
        if b.leica is not None:
            from .leica import tasarla, aksesuarlar, panel_parcalari, ek_tezgah
            from .parca import ic_kose, serbest_parca, cila_yazisi, yan_kenarlari, YAN_AD
            from .model import Part, ALIN, SUPURGELIK, YAN_PANEL
            from .plan import plan_ciz
            from shapely.geometry import Polygon as _P, LineString
            sl = max(b.stok, key=lambda s: s.w * s.h)
            parcalar, ek_top, cizgiler = tasarla(b.leica, sl.w - 2 * b.trim, sl.h - 2 * b.trim)
            sira = sorted(range(len(parcalar)), key=lambda i: (-round(parcalar[i].bounds[3], -2), parcalar[i].bounds[0]))
            acilar = [b.leica.parca_teta[i] for i in sira]; parcalar = [parcalar[i] for i in sira]
            alinlar = [LineString([x, y]) for tt in b.leica.kenarlar for x, y, tur in tt if tur == "alin"]
            bekleyen = [(tur, _P([*yan[0], *yan[1][::-1]])) for tur, yan, _ in b.leica.bekleyen]
            for tur, g in bekleyen:
                if not any(p.contains(g.buffer(-25, join_style=2)) for p in parcalar):      # çanak dolabın yanlarından en az bu kadar içeridedir
                    b.sorunlar.append(Sorun("kritik", self.ad, f"{tur.capitalize()} dolabı tezgah ekine denk geliyor; kesim ölçüsünü yazın ya da ek yerini değiştirin ('uzun parça 3081')"))
            b.parts, kayit = [], []; r5 = b.leica.ayar.get("ic_kose") or 0.0
            for i, p in enumerate(parcalar, 1):
                from shapely import affinity as _af
                q = _af.rotate(p, -acilar[i - 1], origin=(0, 0))        # parçayı kendi eksenine çevir (sıkı kutu)
                al = [s for a in alinlar for g in [a.intersection(p.exterior.buffer(0.5))]
                      for s in getattr(g, "geoms", [g]) if s.geom_type == "LineString" and s.length > 30]
                al = [_af.rotate(s, -acilar[i - 1], origin=(0, 0)) for s in al]
                pt = Part(f"T{i}", TEZGAH, ic_kose(_P(q.exterior), r5), [_P(r) for r in q.interiors], 20, False,
                          f"Leica kontur parçası {i}", al,
                          [(tur, _af.rotate(g.intersection(p), -acilar[i - 1], origin=(0, 0))) for tur, g in bekleyen if p.contains(g.centroid)]).normalized()
                for tur, _ in pt.bekleyen: pt.not_ += f"; {tur} kesimi bekliyor"
                b.parts.append(pt); kayit.append({"id": pt.id, "poly": p, "w": pt.w, "h": pt.h})
            for j, t in enumerate(b.leica.ayar.get("ek_tezgah") or (), 1):       # lazerde olmayan, kağıttan gelen küçük tezgahlar
                g, kn = ek_tezgah(t)
                b.parts.append(Part(f"E{j}", TEZGAH, g, [], 20, False, "Ek tezgah (not)", [s for _, s in kn]))
            # mimarın kesim listesindeki gibi: alın şeritleri ve arka çıtalar
            for j, (tip, uz, en, ad) in enumerate(aksesuarlar(b.leica, sl.w - 2 * b.trim), 1):
                b.parts.append(Part(f"{ {'alin': 'A', 'serit': 'S'}.get(tip, 'C') }{j}".replace(" ", ""), ALIN if tip == "alin" else SUPURGELIK,
                                    _P([(0, 0), (uz, 0), (uz, en), (0, en)]), [], 20, False, ad,
                                    [LineString([(0, 0), (uz, 0)])] if tip == "alin" else []))
            for j, d in enumerate((d for d in b.leica.ayar.get("ek_parca") or () for _ in range(d["adet"])), 1):       # yamuk söve, delikli ada, köşesi kesik parça
                try: g, delik, gon, cila = serbest_parca(d)
                except ValueError as e:
                    b.sorunlar.append(Sorun("kritik", self.ad, str(e))); continue
                if d["duvar"]: cila = [("alt", s) for s in yan_kenarlari(g, "alt")[:1]] + cila       # duvara gelen parça: altı tezgaha oturur
                b.parts.append(Part(f"X{j}", YAN_PANEL if d["duvar"] else SUPURGELIK, ic_kose(g, r5), delik, 20, False, "Ek parça (not)" + (f": {d['ad']}" if d["ad"] else "") + (f"; 45°: {', '.join(YAN_AD[y] for y in d['gonye'])}" if d["gonye"] else "") + cila_yazisi(d["cila"]), gon, yazilar=cila, ad=d["ad"]))
            for j, d in enumerate(panel_parcalari(b.leica, sl.w - 2 * b.trim, cizgiler), 1):
                g = d["kontur"]; b.parts.append(Part(f"P{j}", YAN_PANEL, _P(g.exterior), [_P(r) for r in g.interiors], 20, False, d["not"], d["alin"], yazilar=d["yazilar"]).normalized())
            for p in b.parts:                                  # yer adı ("1. kat sol"): kendi adı olmayan bütün parçalara yazılır, şeritler dışında
                if b.leica.ayar.get("parca_adi") and not p.ad and p.id[0] not in "AS": p.ad = b.leica.ayar["parca_adi"]
            if b.leica.ayar.get("panel_mm"):
                b.sorunlar.append(Sorun("uyari", self.ad, ("Duvar panellerinde yalnız nota yazılan pencere ve priz delikleri var; eksik olmadığını kontrol edin" if b.leica.ayar.get("kesik") or b.leica.ayar.get("kesik_sol") or b.leica.ayar.get("kesik_alt") or b.leica.ayar.get("pencere") or b.leica.ayar.get("pencere_sol") else "Notta pencere ve priz yok, duvar panelleri dolu çizildi; varsa nota ekleyin") + ". Pencerenin çevre parçaları (yan, alt, üst) çizilmez, 'ek parça' ile yazılır"))
            b.ekler = cizgiler
            b.plan_parcalar = parcalar
            os.makedirs(b.cikti_dizin, exist_ok=True)
            plan = os.path.join(b.cikti_dizin, "tezgah_plani.dxf")
            plan_ciz(b.leica.kontur, kayit, cizgiler, b.leica.noktalar, b.leica.numaralar, plan, b.spec.get("proje", ""),
                     kenarlar=b.leica.kenarlar, ayar={**b.leica.ayar, "bosluklar": [t for _, t in b.leica.bosluklar]}, cizgiler=b.leica.cizgiler, bekleyen=b.leica.bekleyen, liste=b.parts)
            b.dosyalar_plan = [plan]
            n_ek = len(b.leica.ayar.get("ek_tezgah") or ()); n_t = len(parcalar) + n_ek
            self.bilgi(f"{len(b.leica.tezgahlar) + n_ek} tezgah {n_t} parçaya bölündü, {len(b.parts) - n_t} alın, çıta ve panel eklendi, toplam ek {ek_top:.0f} mm; plan çizimi hazır")
            return
        if b.spec.get("_dxf"):
            self.bilgi("Parçalar DXF'ten geldi, tasarım atlandı"); return
        b.parts, uyarilar = generate(b.spec)
        for u in uyarilar:
            b.sorunlar.append(Sorun("kritik" if "yakın" in u else "bilgi", self.ad, u,
                                    {"ajan": "Tasarım", "islem": "bosluk_ortala"} if "yakın" in u else None))
        self.bilgi(f"{len(b.parts)} parça çizildi")


# ───────────────────────── DAMAR (GÖRÜNTÜ) AJANI ─────────────────────────
class DamarAjani(Ajan):
    ad = "Damar"
    def calis(self, b: Baglam):
        import cv2
        from .goruntu import analiz_et
        os.makedirs(b.cikti_dizin, exist_ok=True)
        for s in b.stok:
            foto = getattr(s, "foto", None)
            if not foto or not os.path.exists(foto):
                continue
            img = cv2.imread(foto)
            an = analiz_et(img, s.w, s.h)
            b.analizler[s.id] = an
            yeni = [k for k in an.kusurlar if k not in s.kusurlar]
            s.kusurlar = list(s.kusurlar) + yeni
            onizleme = os.path.join(b.cikti_dizin, f"plaka_{s.id}_foto.jpg")
            cv2.imwrite(onizleme, an.goruntu, [cv2.IMWRITE_JPEG_QUALITY, 85])
            self.bilgi(f"{s.id}: damar oranı %{an.damar_orani * 100:.1f}, {len(yeni)} kusur bulundu", plaka=s.id)
        if not b.analizler:
            self.bilgi("Plaka fotoğrafı yok, damar optimizasyonu atlandı")


# ───────────────────────── YERLEŞİM AJANI ─────────────────────────
class YerlesimAjani(Ajan):
    ad = "Yerleşim"
    def calis(self, b: Baglam):
        from .goruntu import bolge_puani
        from shapely.geometry import Polygon
        if b.sade and b.stok:                     # stok yok: aynı ölçüden yeteri kadar plaka varsayılır
            w, h = b.stok[0].w, b.stok[0].h
            n = max(3, math.ceil(2 * sum(p.w * p.h for p in b.parts) / (w * h)) + 1)
            b.stok = [type(b.stok[0])(f"Plaka {i}", w, h) for i in range(1, n + 1)]
        en_iyi, sayi = None, 0
        for aday in adaylar(b.parts, b.stok, b.kerf, b.trim):
            sayi += 1
            lays = aday["layouts"]
            tam = sum(not l.slab.artik for l in lays)
            estetik, toplam_alan, detay = 0.0, 0.0, {}
            for l in lays:
                an = b.analizler.get(l.slab.id)
                if an is None:
                    continue
                for pl in l.placements:
                    if pl.part.tip != TEZGAH:
                        continue        # görünür yüzeyler: tezgahlar
                    out, cuts = placed_geom(pl)
                    poly = Polygon(out.exterior.coords, [c.exterior.coords for c in cuts])
                    bx = out.bounds                                  # plakadaki uzun eksen
                    aci = 0.0 if bx[2] - bx[0] >= bx[3] - bx[1] else math.pi / 2
                    p = bolge_puani(an, poly, aci)
                    a = poly.area
                    estetik += p["puan"] * a; toplam_alan += a; detay[pl.part.id] = p
            est = estetik / toplam_alan if toplam_alan else 0
            artik = max((r[2] * r[3] for l in lays for r in l.free), default=0)
            skor = (tam, len(lays), -round(est, 3), -artik)
            if en_iyi is None or skor < en_iyi[0]:
                en_iyi = (skor, aday, est, detay)
        if en_iyi is None:
            if b.sade:
                raise RuntimeError(f"Parçalar {b.stok[0].w:.0f}×{b.stok[0].h:.0f} plakaya sığmadı; nota gerçek plaka ölçüsünü yazın (ör. 'plaka 3400x2000')")
            raise RuntimeError("Hiçbir yerleşim bulunamadı: plaka stoğu yetersiz ya da parça plakadan büyük")
        _, aday, est, detay = en_iyi
        b.layouts, b.estetik = aday["layouts"], {"ortalama": round(est, 3), "parca": detay, "aday_sayisi": sayi,
                                                  "strateji": aday["strateji"], "ayna": aday["ayna"], "sira": aday["sira"]}
        net = sum(p.alan_m2 for p in b.parts); brut = sum(l.slab.w * l.slab.h / 1e6 for l in b.layouts)
        self.bilgi(f"{sayi} aday denendi → {len(b.layouts)} plaka, verim %{net / brut * 100:.1f}"
                   + (f", damar puanı {est:.2f}" if b.analizler else ""))


# ───────────────────────── HATA AJANI ─────────────────────────
HATA_SEMA = {"type": "object", "additionalProperties": False, "required": ["sorunlar"],
             "properties": {"sorunlar": {"type": "array", "items": {
                 "type": "object", "additionalProperties": False, "required": ["seviye", "mesaj"],
                 "properties": {"seviye": {"type": "string", "enum": ["kritik", "uyari", "bilgi"]},
                                "mesaj": {"type": "string"}}}}}}


class HataAjani(Ajan):
    """Her aşamadan sonra çağrılır. Kural tabanlı kontroller her zaman çalışır;
    Claude erişimi varsa ölçülerde mantıksızlık / yazım hatası için ikinci göz olarak bakar."""
    ad = "Hata Kontrol"

    def calis(self, b: Baglam, asama: str):
        yeni: list[Sorun] = []
        if asama == "olcu" and b.leica is not None:
            for sev, msg in b.leica.bulgular:
                yeni.append(Sorun(sev, self.ad, msg))
        if asama == "olcu" and b.spec and not b.spec.get("_dxf"):
            for t in b.spec["tezgahlar"]:
                if not 300 <= t["derinlik"] <= 1500:
                    yeni.append(Sorun("kritik", self.ad, f"{t['ad']}: derinlik {t['derinlik']} mm olağandışı (yazım hatası?)"))
                if t["boy"] < 100 or t["boy"] > 12000:
                    yeni.append(Sorun("kritik", self.ad, f"{t['ad']}: boy {t['boy']} mm olağandışı"))
                for a in ("sol_aci", "sag_aci"):
                    if abs(t.get(a, 90) - 90) > 10:
                        yeni.append(Sorun("uyari", self.ad, f"{t['ad']}: {a} {t[a]}° — duvar 10°'den fazla eğik, ölçüyü teyit edin"))
                bx = sorted((bo["merkez_x"], KATALOG[bo["model"]][0]) for bo in t.get("bosluklar", []))
                for (x1, w1), (x2, w2) in zip(bx, bx[1:]):
                    if x2 - w2 / 2 - (x1 + w1 / 2) < 150:
                        yeni.append(Sorun("kritik", self.ad, f"{t['ad']}: iki boşluk arası {x2 - w2 / 2 - (x1 + w1 / 2):.0f} mm (<150 mm, kırılma riski)"))
                for x, w in bx:
                    if x - w / 2 < 50 or x + w / 2 > t["boy"] - 50:
                        yeni.append(Sorun("kritik", self.ad, f"{t['ad']}: boşluk tezgah ucuna çok yakın / taşıyor (merkez {x:.0f} mm)"))
            yeni += self._claude_gozu(b)
        if asama == "tasarim":
            for p in b.parts:
                if min(p.w, p.h) < 30:
                    yeni.append(Sorun("uyari", self.ad, f"{p.id}: {min(p.w, p.h):.0f} mm şerit — kesimde kırılma riski"))
                for c in p.cutouts:
                    if p.tip == "yan_panel" and p.outline.buffer(-20).contains(c):
                        if not p.outline.buffer(-40).contains(c):      # paneldeki küçük priz deliği: ölçü sahadan, yalnız uyar
                            yeni.append(Sorun("uyari", self.ad, f"{p.id}: priz deliği ile kenar ya da kertik arasında {p.outline.exterior.distance(c):.0f} mm taş kalıyor; kesimde dikkat"))
                        continue
                    if not p.outline.buffer(-40).contains(c):
                        yeni.append(Sorun("kritik", self.ad, f"{p.id}: boşluk kenara 40 mm'den yakın",
                                          {"ajan": "Tasarım", "islem": "bosluk_ortala"}))
        if asama == "yerlesim":
            for h in dogrula(b.layouts, b.kerf, b.trim):
                yeni.append(Sorun("kritik", self.ad, h, {"ajan": "Yerleşim", "islem": "tekrar"}))
            for l in b.layouts:
                if l.verim < 0.35 and not l.slab.artik:
                    yeni.append(Sorun("bilgi", self.ad, f"{l.slab.id} %{l.verim * 100:.0f} dolu — kalan büyük parça artık stoğa eklenecek"))
        if asama == "cnc":
            for f in b.dosyalar:
                if f.endswith(".nc"):
                    yeni += self._gcode_kontrol(f, b)
        b.sorunlar += yeni
        k = sum(s.seviye == "kritik" for s in yeni)
        self.bilgi(f"{asama}: {len(yeni)} bulgu ({k} kritik)" if yeni else f"{asama}: sorun yok")
        return yeni

    def _gcode_kontrol(self, yol, b):
        s = []
        slab_id = os.path.basename(yol)[6:-3]
        slab = next((l.slab for l in b.layouts if l.slab.id == slab_id), None)
        kal = b.parts[0].kalinlik if b.parts else 20
        for i, satir in enumerate(open(yol), 1):
            for eks, deger in re.findall(r"([XYZ])(-?\d+\.?\d*)", satir):
                v = float(deger)
                if slab and eks == "X" and not -1 <= v <= slab.w + 1 or slab and eks == "Y" and not -1 <= v <= slab.h + 1:
                    s.append(Sorun("kritik", self.ad, f"{os.path.basename(yol)} satır {i}: {eks}{v} plaka dışında")); return s
                if eks == "Z" and v < -(kal + 2):
                    s.append(Sorun("kritik", self.ad, f"{os.path.basename(yol)} satır {i}: Z{v} tablaya iner")); return s
        return s

    def _claude_gozu(self, b):
        try:
            r = llm.json_iste(
                "Sen mermer atölyesinde kalite kontrol ajanısın. Verilen ölçü notu ile çıkarılan spesifikasyonu karşılaştır. "
                "Sadece gerçek riskleri yaz: nota uymayan sayı, birim karışıklığı (cm/mm), eksik bilgi, mutfak standartlarına "
                "aykırı değer. Sorun yoksa boş liste döndür.",
                f"ÖLÇÜ NOTU:\n{b.girdi_metin}\n\nSPESİFİKASYON:\n{json.dumps(b.spec, ensure_ascii=False)}", HATA_SEMA, effort="low")
        except RuntimeError as e:
            return [Sorun("bilgi", self.ad, f"Claude kontrolü yapılamadı: {e}")]
        if r is None:
            return []
        return [Sorun(x["seviye"], self.ad + " (Claude)", x["mesaj"]) for x in r["sorunlar"]]


# ───────────────────────── CNC AJANI ─────────────────────────
class CncAjani(Ajan):
    ad = "CNC"
    def calis(self, b: Baglam):
        from .cnc import export_dxf, export_gcode
        from .report import write_report
        os.makedirs(b.cikti_dizin, exist_ok=True)
        b.dosyalar = []
        if b.sade:
            from .final import final_ciz
            final = f"{b.cikti_dizin}/final_cizim.dxf"
            final_ciz(b.layouts, final, b.spec.get("proje", ""), ["KIRMIZI YARIM DAIRE: ALIN (45 DERECE GONYE)"])
            b.dosyalar = [final] + getattr(b, "dosyalar_plan", [])
            self.bilgi("Final çizim yazıldı"); return
        kal = b.parts[0].kalinlik if b.parts else 20
        for l in b.layouts:
            d, g = f"{b.cikti_dizin}/plaka_{l.slab.id}.dxf", f"{b.cikti_dizin}/plaka_{l.slab.id}.nc"
            export_dxf(l, d); export_gcode(l, g, kalinlik=kal)
            b.dosyalar += [d, g]
        if b.leica is not None:
            from .final import final_ciz
            final = f"{b.cikti_dizin}/final_cizim.dxf"
            final_ciz(b.layouts, final, b.spec.get("proje", ""), ["KIRMIZI YARIM DAIRE: ALIN (45 DERECE GONYE)"])
            b.dosyalar.insert(0, final)
        b.dosyalar += getattr(b, "dosyalar_plan", [])
        rapor = f"{b.cikti_dizin}/rapor.html"
        write_report(rapor, b.spec.get("proje", "İş"), b.parts, b.layouts,
                     [s.mesaj for s in b.sorunlar if s.seviye != "bilgi"], "Ajan orkestrası çıktısı")
        b.dosyalar.append(rapor)
        self.bilgi(f"{len(b.layouts)} plaka için DXF + G-kodu hazır")

    @staticmethod
    def kuyruga_gonder(b: Baglam, sicak_klasor: str, is_id: str) -> str:
        """Makinenin CAM yazılımının izlediği 'sıcak klasöre' iş paketini bırakır.
        Makine işi otomatik yükler; kesimi başlatmak için tezgah başında tek onay kalır (iş güvenliği)."""
        hedef = os.path.join(sicak_klasor, is_id)
        os.makedirs(hedef, exist_ok=True)
        for f in b.dosyalar:
            if f.endswith((".dxf", ".nc")):
                shutil.copy2(f, hedef)
        manifest = {"is": is_id, "zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "durum": "kuyrukta",
                    "plakalar": [{"id": l.slab.id, "olcu": [l.slab.w, l.slab.h], "parca": len(l.placements),
                                  "dosya": f"plaka_{l.slab.id}.nc"} for l in b.layouts]}
        json.dump(manifest, open(os.path.join(hedef, "is.json"), "w"), ensure_ascii=False, indent=2)
        return hedef
