"""İşaretleme ekranı: çizimde tıklanan kenar <-> not satırı.

Tek kaynak nottur. `durum` notu motora okutur ve ekranda gösterilecek her şeyi döner; `uygula` ekranda yapılan seçimi
nota satır olarak yazar ve yeni notu döner. Elle yazılmış, burada tanınmayan satırlara dokunulmaz."""
from __future__ import annotations
import math, re
from shapely.geometry import LineString, Point, Polygon
from . import leica, leica_kural as K, mimar as M, parca

S, SI, B = r"(\d+(?:[.,]\d+)?)", r"(\d+)", r"(?: ?(cm|mm))?"
A = r"(\d+) ?[-–] ?(\d+)"
LISTE = r"(\d+(?: ?[-–] ?\d+)?(?: ?, ?\d+(?: ?[-–] ?\d+)?)*)"
X = r" ?[x×*] ?"
_mm = lambda v, b=None: float(v.replace(",", ".").replace("–", "-")) * (10 if b == "cm" else 1)


# ───────────────────────── satır oku / yaz ─────────────────────────
def _yalin(satir: str) -> str:
    return re.sub(r"[ \t]+", " ", K._sade(satir.split("#", 1)[0])).strip(" .")


def _govde(satir: str) -> str:
    return satir.split("#", 1)[0].strip()


def _cift(l: str) -> list:
    return [(a, b or a) for a, b in re.findall(r"(\d+)(?: ?[-–] ?(\d+))?", l)]


def satir_oku(satir: str) -> dict | None:
    """Bir not satırını alanlarına ayırır; tanınmıyorsa None. Uzunluklar mm."""
    x = _yalin(satir)
    if not x or "__" in x:
        return None
    m = lambda k: re.fullmatch(k, x); onden = None
    if re.match(r"(?:eviye|lavabo|ocak)\b", x):                # 'önden 50' satırın neresinde yazılmışsa oradan alınır
        x = re.sub(r" ?[,;] ?(?=" + K.KESIM_EKI + ")", " ", x)
        if g := re.search(K.ONDEN, x): onden = K.onden_mm(g); x = re.sub(" +", " ", x[:g.start()] + " " + x[g.end():]).strip()
    if g := m(r"acik uc\w* ?[:=]? ?yok"): return {"tur": "uclar", "liste": []}
    if g := m(r"acik uc\w* ?[:=] ?" + LISTE): return {"tur": "uclar", "liste": _cift(g[1])}
    if g := m(r"alin kenar\w* ?[:=] ?" + LISTE): return {"tur": "alin_kenar", "liste": _cift(g[1])}
    if g := m(r"panel\w* ?yok ?[:=]? ?" + LISTE): return {"tur": "panel_yok", "liste": _cift(g[1])}
    if g := m(r"panel\w* ?var ?[:=]? ?" + LISTE): return {"tur": "panel_var", "liste": _cift(g[1])}
    if g := m(r"isaret nokta\w* ?[:=] ?" + LISTE): return {"tur": "isaret", "liste": _cift(g[1])}
    if g := m(r"kenar nokta\w* ?[:=] ?" + LISTE): return {"tur": "kenar_nokta", "liste": _cift(g[1])}
    if g := m(K.KENAR_TASMA): a, b, v = K.tasma_oku(g); return {"tur": "tasma", "k": (a, b), "mm": v}      # iki ucu farklıysa (a ucu, b ucu)
    if g := m(r"alin " + A + r" ?[:=] ?" + S + B): return {"tur": "kenar_alin", "k": (g[1], g[2]), "mm": _mm(g[3], g[4])}
    if g := m(r"ayak " + A + r" ?[:=]? ?" + S + X + S): return {"tur": "ayak", "k": (g[1], g[2]), "w": _mm(g[3]), "h": _mm(g[4])}
    if g := m(r"uzat\w* ?[:=]? ?" + A + r" ?[:=]? ?" + SI): return {"tur": "uzat", "k": (g[1], g[2]), "mm": _mm(g[3])}
    if g := m(r"duvar cizgi\w* ?[:=]? ?" + A): return {"tur": "duvar_cizgi", "k": (g[1], g[2])}
    if g := m(r"uc dik ?[:=]? ?" + A): return {"tur": "dik", "k": (g[1], g[2])}
    if g := m(r"panel\w* yukseklik?\w* " + A + r" ?[:=]? ?" + S + " ?[-–] ?" + S + " ?(cm|mm)"):
        return {"tur": "panel_h", "k": (g[1], g[2]), "sol": _mm(g[3], g[5]), "sag": _mm(g[4], g[5])}
    if g := m(r"panel\w* yukseklik?\w* " + A + r" ?[:=]? ?" + S + " ?(cm|mm)"):
        return {"tur": "panel_h", "k": (g[1], g[2]), "sol": _mm(g[3], g[4]), "sag": _mm(g[3], g[4])}
    if g := m(r"panel\w* " + A + r" ?[:=] ?(\d+(?: ?\+ ?\d+)*)"):
        return {"tur": "panel_boy", "k": (g[1], g[2]), "boylar": [float(v) for v in re.findall(r"\d+", g[3])]}
    if g := m(r"priz (\d) ?'? ?l[iu] duvar " + A + " soldan " + S + B + " (ustten|tezgahtan) " + S + B):
        return {"tur": "priz", "adet": int(g[1]), "k": (g[2], g[3]), "sol": _mm(g[4], g[5]), "neden": g[6], "dik": _mm(g[7], g[8])}
    if g := m(r"priz " + S + X + S + " duvar " + A + " soldan " + S + B + " (ustten|tezgahtan) " + S + B):
        return {"tur": "priz", "w": _mm(g[1]), "h": _mm(g[2]), "k": (g[3], g[4]), "sol": _mm(g[5], g[6]), "neden": g[7], "dik": _mm(g[8], g[9])}
    if g := m(r"kertik " + S + X + S + " duvar " + A + " soldan " + S + B):
        return {"tur": "kertik", "w": _mm(g[1]), "h": _mm(g[2]), "k": (g[3], g[4]), "sol": _mm(g[5], g[6])}
    if g := m(r"pencere " + S + "(?:" + X + S + ")? duvar " + A + " soldan " + S + B + "(?: tezgahtan " + S + B + ")?"):
        if g[2] and not g[7]: return None
        return {"tur": "pencere", "w": _mm(g[1]), "h": g[2] and _mm(g[2]), "k": (g[3], g[4]), "sol": _mm(g[5], g[6]), "alt": g[7] and _mm(g[7], g[8])}
    if g := m(r"davlumbaz " + S + "(?:" + X + S + ")? duvar " + A + " soldan " + S + B):
        return {"tur": "davlumbaz", "w": _mm(g[1]), "h": g[2] and _mm(g[2]), "k": (g[3], g[4]), "sol": _mm(g[5], g[6])}
    if (g := m(r"cila duvar " + A + r" ([a-z].*)")) and (c := K.cila_oku(g[3])): return {"tur": "cila", "k": (g[1], g[2]), **_cila_ac(c)}
    if g := m(r"(eviye|lavabo|ocak) ?[:=]? ?yok"): return {"tur": "ocak_yok" if g[1] == "ocak" else "eviye_yok"}
    kes = r"(eviye|lavabo|ocak) ?[:=]?(?: ?(\d{3,4})" + X + r"(\d{3,4}))?(?: r ?" + S + ")?(?: (alttan|ustten))?"
    ort = lambda g: {"tur": "ocak" if g[1] == "ocak" else "eviye", "w": g[2] and _mm(g[2]), "h": g[3] and _mm(g[3]), "r": g[4] and _mm(g[4]), "montaj": g[5], "onden": onden}
    if g := m(kes + " kenar " + A + " (soldan|sagdan) " + SI + r" (?:dolap (\d+)(?: (sola|saga) (\d+))?|ortasi)"):
        return {**ort(g), "k": (g[6], g[7]), "yan": g[8], "bas": _mm(g[9]), "dolap": g[10] and _mm(g[10]), "kay": (_mm(g[12]) * (1 if g[11] == "saga" else -1)) if g[12] else 0.0}
    if (g := m(kes + r" yer (\d+) ?([-–+]) ?(\d+)(?: (alttan|ustten))?")) and g[2]:
        d = ort(g); d["montaj"] = d["montaj"] or g[9]
        return {**d, "yer": g[6] + ("+" if g[7] == "+" else "-") + g[8]}
    if g := m(r"ek tezgah " + S + "(?: ?/ ?" + S + ")?" + X + S + r"(?: alin((?: (?:on|arka|sol|sag))+))?"):
        return {"tur": "ek_tezgah", "w": _mm(g[1]), "w2": g[2] and _mm(g[2]), "h": _mm(g[3]), "alin": (g[4] or "").split()}
    if e := K.ek_parca_oku(x, satir.split("#", 1)[0]):
        return {"tur": "ek_parca", "adet": e["adet"], "w": e["w"], "h": e["h"], "h2": e["h2"], "gonye": e["gonye"], "duvar": e["duvar"], "cila": {y: b for y, b in e["cila"].items()}, "ad": e["ad"],
                "delik": [dict(zip(("w", "h", "r", "sol", "alt"), q)) for q in e["delik"]], "kose": [dict(zip(("tur", "yan", "yer" if q[0] == "oyuk" else "dik", "w", "h"), q)) for q in e["kose"]]}
    return None


def _cila_ac(c: dict) -> dict:
    """Panelin cilalı kenarları, ekrandaki alanlar: sol / sağ (boy 0: tamamı), üst (boy ve ölçünün başladığı uç; tam: baştan sona), kertik kenarları."""
    b = lambda y: c[y][0] or 0.0 if y in c else 0.0
    return {"sol": "sol" in c, "sag": "sag" in c, "sol_boy": b("sol"), "sag_boy": b("sag"), "ust": 0.0 if "ust" in c and c["ust"][1] == "sagdan" else b("ust"), "ust_sag": b("ust_sag") or (b("ust") if "ust" in c and c["ust"][1] == "sagdan" else 0.0),
            "ust_tam": "ust" in c and not c["ust"][0], "alt": "alt" in c, "kertik": "kertik" in c}


def _cila_yaz(c: dict) -> str:
    """{'sol': (281, None), 'ust': (320, 'sagdan')} -> ' sol 281 üst sağdan 320'"""
    return "".join(f" {_YAZ[y]}" + (" sağdan" if c[y][1] == "sagdan" else " soldan" if y == "ust" and "ust_sag" in c else "") + (f" {_s(c[y][0])}" if c[y][0] else "") for y in ("sol", "sag", "ust", "ust_sag", "alt", "kertik") if y in c)


def _s(v: float, ondalik=1) -> str:
    v = round(float(v), ondalik)
    return str(int(v)) if v == int(v) else str(v).replace(".", ",")


_cm = lambda v: _s(v / 10, 2)
_li = lambda l: ", ".join(a if a == b else f"{a}-{b}" for a, b in l)
_YAZ = {"on": "ön", "arka": "arka", "sol": "sol", "sag": "sağ", "ust": "üst", "ust_sag": "üst", "alt": "alt", "kertik": "kertik", "kose": "köşe"}


def satir_yaz(d: dict) -> str:
    """satir_oku'nun tersi: motorun anladığı not satırı."""
    t = d["tur"]; k = "{}-{}".format(*d["k"]) if d.get("k") else ""
    if t == "uclar": return "açık uç: " + _li(d["liste"]) if d["liste"] else "açık uç yok"
    if t == "alin_kenar": return "alın kenarları: " + _li(d["liste"]) if d["liste"] else "alın yok"
    if t == "panel_yok": return "panel yok: " + _li(d["liste"])
    if t == "panel_var": return "panel var: " + _li(d["liste"])
    if t == "isaret": return "işaret noktaları: " + _li(d["liste"])
    if t == "kenar_nokta": return "kenar noktaları: " + _li(d["liste"])
    if t == "tasma": return f"taşma {k}: " + ("/".join(map(_s, d["mm"])) if isinstance(d["mm"], tuple) else _s(d["mm"]))
    if t == "kenar_alin": return f"alın {k}: {_s(d['mm'])} mm"
    if t == "ayak": return f"ayak {k}: {_s(d['w'])}x{_s(d['h'])}"
    if t == "uzat": return f"uzat {k}: {_s(d['mm'], 0)}"
    if t == "dik": return f"uç dik: {k}"
    if t == "duvar_cizgi": return f"duvar çizgisi {k}"
    if t == "panel_h": return f"panel yüksekliği {k}: {_cm(d['sol'])}" + (f"-{_cm(d['sag'])}" if d["sag"] != d["sol"] else "") + " cm"
    if t == "panel_boy": return f"panel {k}: " + "+".join(_s(v, 0) for v in d["boylar"])
    if t == "priz":
        ne = f"{d['adet']}'li" if d.get("adet") in (1, 2, 5, 7, 8) else f"{d['adet']}'lü" if d.get("adet") in (3, 4) else f"{d['adet']}'lı" if d.get("adet") else f"{_s(d['w'])}x{_s(d['h'])}"
        return f"priz {ne} duvar {k} soldan {_s(d['sol'])} {'üstten' if d['neden'] == 'ustten' else 'tezgahtan'} {_s(d['dik'])}"
    if t == "kertik": return f"kertik {_s(d['w'])}x{_s(d['h'])} duvar {k} soldan {_s(d['sol'])}"
    if t == "pencere":
        return f"pencere {_s(d['w'])}" + (f"x{_s(d['h'])}" if d.get("h") else "") + f" duvar {k} soldan {_s(d['sol'])}" + (f" tezgahtan {_s(d['alt'])}" if d.get("alt") else "")
    if t == "davlumbaz": return f"davlumbaz {_s(d['w'])}" + (f"x{_s(d['h'])}" if d.get("h") else "") + f" duvar {k} soldan {_s(d['sol'])}"
    if t == "cila":
        c = {y: (d.get(y + "_boy") or None, None) for y in ("sol", "sag") if d.get(y)}
        if d.get("ust_tam"): c["ust"] = (None, None)
        elif d.get("ust") and d.get("ust_sag"): c["ust"], c["ust_sag"] = (d["ust"], "soldan"), (d["ust_sag"], "sagdan")
        elif d.get("ust") or d.get("ust_sag"): c["ust"] = (d["ust"], "soldan") if d.get("ust") else (d["ust_sag"], "sagdan")
        return f"cila duvar {k}" + _cila_yaz(c | {y: (None, None) for y in ("alt", "kertik") if d.get(y)})
    if t in ("eviye_yok", "ocak_yok"): return t[:-4] + " yok"
    if t in ("eviye", "ocak"):
        bas = t + (f" {_s(d['w'], 0)}x{_s(d['h'], 0)}" if d.get("w") else "") + (f" r{_s(d['r'])}" if d.get("r") is not None else "")
        mon = {"alttan": " alttan", "ustten": " üstten"}.get(d.get("montaj"), "")
        onu = f" önden {_s(d['onden'])}" if d.get("onden") is not None else ""
        if d.get("yer"): return f"{bas} yer {d['yer']}{mon}{onu}"
        yan = "soldan" if d["yan"] == "soldan" else "sağdan"
        son = f"dolap {_s(d['dolap'], 0)}" + (f" {'sağa' if d['kay'] > 0 else 'sola'} {_s(abs(d['kay']), 0)}" if d.get("kay") else "") if d.get("dolap") else "ortası"
        return f"{bas}{mon} kenar {k} {yan} {_s(d['bas'], 0)} {son}{onu}"
    if t == "ek_tezgah":
        return f"ek tezgah {_s(d['w'])}" + (f"/{_s(d['w2'])}" if d.get("w2") else "") + f"x{_s(d['h'])}" + (" alın " + " ".join(_YAZ[a] for a in d["alin"]) if d.get("alin") else "")
    if t == "ek_parca":
        return "ek parça " + (f"{d['adet']} adet " if d.get("adet", 1) > 1 else "") + f"{_s(d['w'])}x{_s(d['h'])}" + (f"-{_s(d['h2'])}" if d.get("h2") else "") + (" duvara" if d.get("duvar") else "") + (" 45: " + ", ".join(_YAZ[y] for y in d["gonye"]) if d.get("gonye") else "") \
            + (" cila:" + _cila_yaz(d["cila"]) if d.get("cila") else "") + "".join(f" delik {_s(q['w'])}x{_s(q['h'])}" + (f" r{_s(q['r'])}" if q.get("r") else "") + f" soldan {_s(q['sol'])} alttan {_s(q['alt'])}" for q in d.get("delik") or ()) \
            + "".join((f" oyuk {_YAZ[q['yan']]} {'soldan' if q['yan'] in ('ust', 'alt') else 'alttan'} {_s(q['yer'])}" if q["tur"] == "oyuk" else f" {_YAZ[q['tur']]} {_YAZ[q['yan']]} {_YAZ[q['dik']]}") + f" {_s(q['w'])}x{_s(q['h'])}" for q in d.get("kose") or ()) + (f" ad: {d['ad']}" if d.get("ad") else "")
    raise ValueError(f"bilinmeyen satır türü: {t}")


# ───────────────────────── nota yaz ─────────────────────────
SIRA = ["is_adi", "parca_adi", "isaret", "kenar_nokta", "duvar_cizgi", "duvar_payi", "on_tasma", "alin_kenar", "uclar", "dik", "tasma", "kenar_alin", "serit", "tas",
        "eviye_yok", "eviye", "ocak_yok", "ocak", "arka", "kalinlik_dus", "plaka", "uzun_parca", "ic_kose", "uzat", "panel_kal", "panel_yok", "panel_var", "panel_h", "panel_boy", "cila",
        "priz", "pencere", "pencere_gonye", "kertik", "davlumbaz", "ayak", "ek_tezgah", "ek_parca"]
_N, _BR = r"\d+(?:[.,]\d+)?", r"(?:cm|mm)"
_L = r"\d+(?:\s*[-–]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-–]\s*\d+)?)*"
# notta bir kez geçen bilgiler: satırın içinde başka sözlerle birlikte de yazılmış olabilir
TEKIL = {"is_adi": r"^\s*is\s*adi\s*[:=].*$", "parca_adi": r"^\s*parca\s*adi\s*[:=].*$",
         "on_tasma": rf"\bon\s*tasma\s*{_N}(?!\d|\s*[-–]\s*\d)(?:\s*{_BR}\b)?",
         "duvar_payi": rf"\bduvar\s+pay\w*\s*[:=]?\s*{_N}(?:\s*{_BR}\b)?",
         "kalinlik_dus": rf"\bkalinlik\s+dus\w*\s*[:=]?\s*{_N}(?:\s*{_BR}\b)?",
         "serit": rf"\balin\s*serid\w*\s*{_N}\s*{_BR}\b",
         "tas": rf"\btas\b(?:\s*adi)?\s*[:=]?[^\n,;]*?{_N}\s*{_BR}\b",
         "arka": rf"\b(?:arka\s*)?cita\s*(?:{_N}\s*{_BR}\b|yok\b)|\barka\s*yok\b|\btezgah\s*arasi\s*{_N}\s*{_BR}\b",
         "plaka": r"\bplaka\s*\d{3,4}\s*[x×*]\s*\d{3,4}", "uzun_parca": K.UZUN_PARCA,
         "eviye_yok": r"\b(?:eviye|lavabo)\s*[:=]?\s*yok\b", "ocak_yok": r"\bocak\s*[:=]?\s*yok\b",
         "uclar": rf"\bacik\s*uc\w*\s*[:=]?\s*(?:yok\b|{_L})", "alin_kenar": rf"\balin\s*kenar\w*\s*[:=]\s*{_L}|\balin\s*yok\b|\balinsiz\b",
         "panel_yok": rf"\bpanel\w*\s*yok\s*[:=]?\s*{_L}",
         "panel_var": rf"\bpanel\w*\s*var\s*[:=]?\s*{_L}", "panel_kal": rf"\bpanel\w*\s*kalinlig\w*\s*[:=]?\s*{_N}(?:\s*{_BR}\b)?",
         "ic_kose": rf"\bic\s*kose\w*\s*[:=]?\s*r\s*{_N}(?:\s*mm\b)?", "pencere_gonye": r"\bpencere\s*kenar\w*\s*[:=]?\s*(?:45|gonye\w*)(?:\s*derece\b)?",
         "isaret": rf"\bisaret\s*nokta\w*\s*[:=]\s*{_L}", "kenar_nokta": rf"\bkenar\s*nokta\w*\s*[:=]\s*{_L}"}
# kalıbın doldurulmamış ('___') satırları: aynı bilgi yazılınca yerine geçilir
BOS = (("is adi", "is_adi"), ("eviye", "eviye"), ("ocak", "ocak"), ("isaret nokta", "isaret"), ("acik uc", "uclar"), ("on tasma", "on_tasma"), ("tas:", "tas"),
       ("alin serid", "serit"), ("tezgah arasi", "arka"), ("plaka", "plaka"), ("uzun parca", "uzun_parca"), ("davlumbaz", "davlumbaz"), ("panel yok", "panel_yok"), ("panel var", "panel_var"), ("panel kalinligi", "panel_kal"), ("ic kose", "ic_kose"), ("panel yuksekligi", "panel_h"),
       ("panel", "panel_boy"), ("pencere", "pencere"), ("priz", "priz"), ("kalinlik dus", "kalinlik_dus"), ("duvar pay", "duvar_payi"), ("tasma", "tasma"),
       ("uzat", "uzat"), ("ek parca", "ek_parca"))


def _duz(s: str) -> str:
    """_sade'nin harf sayısını değiştirmeyen hali (bulunan yer özgün satırda da aynı yerdir)."""
    return K._harf(s)


def _tur(satir: str) -> str | None:
    d = satir_oku(satir)
    if d: return d["tur"]
    x = _duz(satir.split("#", 1)[0])
    if "__" in x:
        return next((t for b, t in BOS if x.strip().startswith(b)), None)
    return next((t for t, k in TEKIL.items() if re.search(k, x)), None)


def _satir_ekle(satirlar: list[str], tur: str, yeni: str) -> None:
    for i, s in enumerate(satirlar):
        if "__" in s.split("#", 1)[0] and satir_oku(s) is None and _tur(s) in (tur, {"eviye_yok": "eviye", "ocak_yok": "ocak"}.get(tur)):
            satirlar[i] = yeni; return
    sira = lambda t: SIRA.index(t) if t in SIRA else None
    r = sira(tur); once = [i for i, s in enumerate(satirlar) if (q := sira(_tur(s))) is not None and q <= r]
    if once: satirlar.insert(once[-1] + 1, yeni); return
    sonra = [i for i, s in enumerate(satirlar) if (q := sira(_tur(s))) is not None]
    satirlar.insert(sonra[0] if sonra else len(satirlar), yeni)


def tekil_yaz(metin: str, tur: str, yeni: str | None) -> str:
    """Notta bir kez geçen bilgiyi değiştirir (yeni=None: siler). Başka sözlerle aynı satırdaysa yalnız o sözler değişir."""
    satirlar, kondu = [], yeni is None
    for s in metin.splitlines():
        govde, *yorum = s.split("#", 1); x = _duz(govde)
        yer = [] if "__" in govde else [m.span() for m in re.finditer(TEKIL[tur], x)]
        if not yer:
            satirlar.append(s); continue
        for a, b in reversed(yer):
            koy = "" if kondu or (a, b) != yer[0] else yeni
            govde = govde[:a] + koy + govde[b:]
        kondu = True
        govde = re.sub(r"^[\s,;.]+|[\s,;]+$", "", re.sub(r"([,;])(?:\s*[,;])+", r"\1", govde))
        if govde: satirlar.append(govde + ("   #" + yorum[0] if yorum else ""))
    if not kondu:
        _satir_ekle(satirlar, tur, yeni)
    return "\n".join(satirlar)


# ───────────────────────── çizimi oku ─────────────────────────
def _oku(yol: str, metin: str):
    temiz, _, yarim = K.kalibi_temizle(metin)
    L = leica.oku(yol, temiz)
    oto = {frozenset(c) for ko in L.konturlar if ko for e in ko.kenarlar if e.on and not e.basamak for c in zip(e.adlar, e.adlar[1:])}
    leica.kenarlari_uygula(L, temiz); leica.bosluklari_yerlestir(L, temiz)
    return L, temiz, yarim, oto


def _sirali(adlar, N) -> list[str]:
    """Kenarın nokta numaraları ölçüm sırasıyla (son noktadan ilk noktaya geçen kenarda 18, 19, 1)."""
    ix = sorted({N.index(a) for a in adlar if a in N and a.isdigit()})
    if len(ix) < 2: return [N[i] for i in ix]
    ara = [((ix[(j + 1) % len(ix)] - i) % len(N) or len(N), j) for j, i in enumerate(ix)]
    j = max(ara)[1] + 1
    return [N[i] for i in ix[j:] + ix[:j]]


def _parcala(sirali: list[str]) -> list[tuple]:
    """Açık uç / alın listesine yazılacak aralıklar: motor yalnız artan aralığı açar, dönüş ayrı çift yazılır."""
    out, bas = [], 0
    for i in range(1, len(sirali)):
        if int(sirali[i]) < int(sirali[i - 1]):
            if i - 1 > bas: out.append((sirali[bas], sirali[i - 1]))
            out.append((sirali[i - 1], sirali[i])); bas = i
    if len(sirali) - 1 > bas: out.append((sirali[bas], sirali[-1]))
    return out


def _icinde(k, adlar) -> bool:
    """Satırdaki iki nokta bu kenarı mı gösteriyor (motorun panel satırlarındaki kuralı)."""
    if k[0] in adlar and k[1] in adlar: return True
    i, j = int(k[0]), int(k[1])
    return sum(n.isdigit() and (i <= int(n) <= j if i <= j else (int(n) >= i or int(n) <= j)) for n in adlar) >= 2


def _pay_uclari(kenarlar, i, otomu, boy) -> list | None:
    """Yan kenarın [arka ucu, ön ucu] (0: kenarın başı, 1: sonu). Yan kenar: yalnız bir ucunda ön kenar var. Değilse None: uçlar sol / sağ diye sorulur."""
    e, n = kenarlar[i], len(kenarlar); once, sonra = kenarlar[i - 1], kenarlar[(i + 1) % n]
    if e.basamak or otomu(e): return None
    onde = otomu if any(map(otomu, kenarlar)) else lambda x: x.on and not e.on and (x.basamak or boy[kenarlar.index(x)] > boy[i])      # ön ölçüden bulunamadıysa uzun ön kenara bağlı kısa kenar
    return None if onde(once) == onde(sonra) else [1, 0] if onde(once) else [0, 1]


def _kenarlar(L, oto) -> list[dict]:
    out = []
    for k, ko in enumerate(L.konturlar):
        if ko is None: continue
        ham, pts, n, N = M.kose_noktalari(ko.kenarlar), M.kose_noktalari(ko.kenarlar, L.paylar[k]), len(ko.kenarlar), L.ham[k][1]
        for i, e in enumerate(ko.kenarlar):
            s = _sirali(e.adlar[1:-1] if e.basamak else e.adlar, N); a, b = pts[i], pts[(i + 1) % n]
            komsu = ko.kenarlar[i - 1].on or ko.kenarlar[(i + 1) % n].on
            otomu = lambda x: any(frozenset(c) in oto for c in zip(x.adlar, x.adlar[1:])); pay = L.paylar[k][i] if L.paylar[k] else 0.0
            out.append({"ad": f"{s[0]}-{s[-1]}" if len(s) > 1 else "", "adlar": s, "tezgah": k + 1, "a": a, "b": b, "u": math.dist(a, b),
                        "ham_u": math.dist(ham[i], ham[(i + 1) % n]), "on": bool(e.on), "basamak": e.basamak, "uc": not e.on and not e.basamak and komsu,
                        "oto": otomu(e), "uc0": not e.basamak and not otomu(e) and (otomu(ko.kenarlar[i - 1]) or otomu(ko.kenarlar[(i + 1) % n])), "pay": sum(pay) / 2 if isinstance(pay, tuple) else pay,
                        "pay_uc": _pay_uclari(ko.kenarlar, i, otomu, [math.dist(p, q) for p, q in zip(ham, ham[1:] + ham[:1])]), "ters": len(s) > 1 and not M.sirada(e, dict(zip(N, L.ham[k][0])), s[0], s[-1]),
                        "sec": len(s) > 1, "tam": (tm := _sirali(e.adlar, N)), "tad": f"{tm[0]}-{tm[-1]}" if len(tm) > 1 else ""})                 # basamakta yalnız kendi noktaları; ona sadece taşma yazılır
    return out


def _tasma_uclari(d, e, L) -> list:
    """Kenara özel pay, ekran için hep [kenarın başındaki, sonundaki] mm."""
    v = d["mm"] if isinstance(d["mm"], tuple) else (d["mm"],) * 2; P, N = L.ham[e["tezgah"] - 1]
    return list(v if M.sirada(M.Kenar("", 1, e["a"], (e["b"][0] - e["a"][0], e["b"][1] - e["a"][1])), dict(zip(N, P)), *d["k"]) else v[::-1])


PANELIN = ("panel_yok", "panel_h", "panel_boy", "cila")       # basamağa da (köşe dönüşü) yazılabilen panel bilgileri


def _bul(kenarlar, ad, basamak=False, panel=False) -> dict:
    e = next((e for e in kenarlar if e["ad"] == ad and e["sec"] and (basamak or panel or not e["basamak"])), None) or (panel and next((e for e in kenarlar if e["tad"] == ad and not e["on"]), None)) or None
    if e is None: raise ValueError(f"Çizimde {ad} kenarı yok")
    return e


def _sahibi(k, kenarlar) -> dict | None:
    """Satırdaki iki noktanın gösterdiği kenar."""
    l = [e for e in kenarlar if e["sec"]]
    return next((e for e in l if k[0] in e["adlar"] and k[1] in e["adlar"]), None) or next((e for e in l if not e["basamak"] and _icinde(k, e["adlar"])), None) \
        or next((e for e in kenarlar if e["basamak"] and k[0] in e["tam"] and k[1] in e["tam"]), None)


def _onu(g, t, kenarlar) -> dict:
    """Kesimin önündeki kenar ve ona uzaklığı (mm): motorun ölçtüğü kenar, ekran yeniden tahmin etmez."""
    l = [e for e in kenarlar if e["on"] and e["sec"] and not e["basamak"]]; p = Point(t["on_yeri"]) if t.get("on_yeri") else g
    if not l: return {"onden": None, "on_kenar": None}
    e = next((e for e in l if t.get("on_adlar") and set(e["adlar"]) <= set(t["on_adlar"])), None) or min(l, key=lambda e: LineString([e["a"], e["b"]]).distance(p))
    return {"onden": round(t["on_mm"] if t.get("on_mm") is not None else LineString([e["a"], e["b"]]).distance(g), 1), "on_kenar": e["ad"]}


def _tur_belli(ay) -> bool:
    return ay["alin_kenar"] is not None or ay["acik_uc"] is not None


def durum(yol: str, metin: str) -> dict:
    """Ekranda gösterilecek her şey: kenarlar ve üzerlerindeki bilgiler, boşluklar, eksikler, hatalar."""
    L, temiz, yarim, oto = _oku(yol, metin); ay = L.ayar
    kenarlar = _kenarlar(L, oto); satirlar = metin.splitlines()
    # duvarlar ve panel bilgileri
    duvar, delikler = {}, []
    try:
        hepsi = leica._duvarlar(L, True); dv = [w for w in hepsi if not (w["yok"] and w["secmeli"])]
    except ValueError:
        dv = None
    if dv is not None and ay.get("panel_mm"):
        duvar = {(round(w["kenar"][0][0]), round(w["kenar"][0][1])): w for w in hepsi}; kal = ay.get("panel_kal") or leica.PANEL_KAL
        try:
            pen = leica._pencereler(L, dv); kes = leica._kesikler(L, dv, pen); di, dvy = leica._davlumbaz_yeri(L, dv)
        except ValueError:
            pen, kes, di, dvy = {}, {}, None, None
        yer = lambda d, x: (d["b"][0] + (d["a"][0] - d["b"][0]) * x / d["u"], d["b"][1] + (d["a"][1] - d["b"][1]) * x / d["u"])   # soldan x: odadan bakınca sol, kenarın sonudur
        for i, l in pen.items(): delikler += [{"tur": "pencere", "p": yer(dv[i], p), "q": yer(dv[i], q)} for p, q in l]
        for i, l in kes.items(): delikler += [{"tur": t, "p": yer(dv[i], max(0, g.bounds[0])), "q": yer(dv[i], min(dv[i]["u"], g.bounds[2]))} for t, _, g in l]
        if di is not None:
            w = (ay["davlumbaz"] or ay["davlumbaz_sol"])[0]; delikler.append({"tur": "davlumbaz", "p": yer(dv[di], dvy - w / 2), "q": yer(dv[di], dvy + w / 2)})
    for e in kenarlar:
        d = duvar.get((round(e["a"][0]), round(e["a"][1])))
        e["duvar"] = not e["on"] and (bool(d) or e["sec"] and not e["basamak"] and e["u"] >= 600)
        e["panel"] = None if not d or not e["duvar"] else {"yok": d["yok"], "h": d["h"], "uc": list(d.get("uc") or ()), "boylar": d.get("boylar") or [], "u": d["u"] + kal * (d["sol45"] + d["sag45"]),
                                                          "kisa": d["kisa"], "kisa_uc": d["secmeli"], "sol45": d["sol45"], "sag45": d["sag45"], "dayali": d["dayali"]}
        # 'soldan' ölçüsünün başladığı ve bittiği yer
        if e["on"] and e["sec"] and not e["basamak"]:
            sol, sag = (leica._kenar_yeri(L, e["adlar"][0], e["adlar"][1], y, 0) for y in (True, False))
            e["sol"], e["sag"] = (sol[2], sag[2]) if sol and sag else (e["a"], e["b"])
        else:
            e["sol"], e["sag"] = e["b"], e["a"]
        e["satir"] = {}
    ogeler, elle, cizgi = [], [], []
    for s in satirlar:
        d = satir_oku(s)
        if d is None:
            if (g := _govde(s)) and "__" not in g and _tur(s) not in TEKIL: elle.append({"yazi": g})
            continue
        if d["tur"] == "duvar_cizgi": cizgi.append({"k": d["k"], "yazi": _govde(s)}); continue
        if d.get("k"):
            e = _sahibi(d["k"], kenarlar)
            d["kenar"] = e["ad"] or e["tad"] if e else None
            if e and d["tur"] in ("tasma", "kenar_alin", "ayak", "uzat", "dik", "panel_h", "panel_boy", "cila"): e["satir"][d["tur"]] = d if d["tur"] != "tasma" else {**d, "mm": _tasma_uclari(d, e, L)}
        if d["tur"] in ("eviye", "ocak", "priz", "pencere", "kertik", "davlumbaz", "ek_tezgah", "ek_parca") or (d.get("k") and not d["kenar"]):
            ogeler.append({**d, "yazi": _govde(s)})
    ev, oc = K.bosluk_belirtilmis(temiz); isaret, kenar_no = K.not_noktalari(temiz)
    supheli = [n for q in L.sorular if q["oneri"].startswith(leica.ISARET_ONERI) for n in q["oneri"][len(leica.ISARET_ONERI):].split(", ")]
    uclar = [e["ad"] for e in kenarlar if e["uc"] and e["sec"]]
    on_yok = [e for ko in L.konturlar if ko and not ko.on_bulundu for e in ko.kenarlar]
    eksik = []
    if supheli: eksik.append({"konu": "isaret", "noktalar": supheli})
    if not _tur_belli(ay) and (uclar or on_yok): eksik.append({"konu": "uclar", "kenarlar": uclar, "on_yok": bool(on_yok)})
    if not ay["tasma_belli"]: eksik.append({"konu": "on_tasma"})
    if not ev: eksik.append({"konu": "eviye"})
    if not oc: eksik.append({"konu": "ocak"})
    if not ay["arka_belli"]: eksik.append({"konu": "arka"})
    eksik += [{"konu": "kesim", "tur": o["tur"], "yazi": o["yazi"]} for o in ogeler if o["tur"] in ("eviye", "ocak") and not o.get("w")]
    sorulan = tuple(q["soru"] for q in L.sorular)
    hata = [f"Yarım kalmış satır: {s}" for s in yarim]
    for sev, msg in L.bulgular:
        if sev != "kritik" or msg.startswith(sorulan + ("Notta eviye/ocak bilgisi yok",)) or "geçmiyor; varsa" in msg or "kesim ölçüsü notta yok" in msg \
                or (supheli and "'işaret noktaları:" in msg) or (not (ev and oc) and "notta eviye/ocak yok" in msg): continue
        if cizgi and "kontur bozuldu" in msg:
            msg = f"Eğik duvar {', '.join('-'.join(c['k']) for c in cizgi)} tezgahla birleşmiyor. Yanındaki kenar oraya kadar taşıyorsa o kenara tıklayıp payını \"Dışarı +\" ile yazın"
        if msg not in hata: hata.append(msg)
    kesim = [{"tur": t["tur"], "yol": list(g.exterior.coords), **_onu(g, t, kenarlar), "yazi": next((o["yazi"] for o in ogeler if o["tur"] in ("eviye", "ocak") and _yalin(o["yazi"]).endswith(_yalin(t["ad"]))), None)} for g, t in L.bosluklar]
    olcusuz = [o for o in ogeler if o["tur"] in ("eviye", "ocak") and not o.get("w")]      # motor bekleyenleri not sırasıyla ekler
    bek = [{"tur": t, "yol": [*y[0], *y[1][::-1]], "yazi": olcusuz[i]["yazi"] if len(olcusuz) == len(L.bekleyen) and olcusuz[i]["tur"] == t else None} for i, (t, y, _) in enumerate(L.bekleyen)]
    yerler = leica._isaret_cifti(L) + [f"{y['refler'][0]}-{y['refler'][1]}" for k, t in enumerate(L.tezgahlar)
                                       for y in K.referans_yuvalari([r for r in L.referanslar if r["tezgah"] == k], Polygon(max(getattr(t, "geoms", [t]), key=lambda g: g.area).exterior))]
    panel = ay["panel_mm"] + ay["kalinlik_dus"] if ay["panel_mm"] else 0
    pw, ph = ay["plaka"] or (3200.0, 1600.0); kollar = leica.uzun_kollar(L, pw - 10, ph - 10)      # orkestra.py ile aynı: yazılmazsa 3200×1600, her yandan 5 mm pay
    return _yuvarla({
        "metin": metin, "kenarlar": kenarlar, "kesimler": kesim, "bekleyen": bek, "delikler": delikler, "ogeler": ogeler, "elle": elle, "eksik": eksik, "hatalar": hata,
        "yerler": yerler, "uclar_belli": _tur_belli(ay), "cizgiler": L.cizgiler, "duvar_cizgileri": cizgi, "uzun_kollar": kollar,
        "kontur": [list(Polygon(max(getattr(t, "geoms", [t]), key=lambda g: g.area).exterior).exterior.coords) for t in L.tezgahlar],
        "noktalar": [{"ad": n, "x": x, "y": y, "isaret": n in isaret or any(r["no"] == n for r in L.referanslar), "nota": n in isaret, "supheli": n in supheli} for (x, y), n in zip(L.noktalar, L.numaralar)],
        "genel": {"is_adi": K.is_adi(temiz), "on_tasma": ay["on_tasma"] if ay["tasma_belli"] else None, "duvar_payi": ay["duvar_payi"], "tas": re.sub(r"\s*\d+(?:[.,]\d+)?\s*(?:cm|mm)\s*$", "", ay["tas"] or ""), "kalinlik": ay["kalinlik_mm"],
                  "serit": ay["serit_mm"], "serit_son": leica.serit_eni(ay), "arka": None if not ay["arka_belli"] else {"tur": "panel", "mm": panel} if panel else {"tur": "cita", "mm": ay["cita_mm"]} if ay["cita_mm"] else {"tur": "yok", "mm": 0},
                  "kalinlik_dus": ay["kalinlik_dus"], "plaka": list(ay["plaka"]) if ay["plaka"] else None, "uzun_parca": ay.get("uzun_parca"), "ic_kose": ay.get("ic_kose") or None, "panel_kal": ay.get("panel_kal"), "panel_kal_son": ay.get("panel_kal") or leica.PANEL_KAL, "pencere_gonye": bool(ay.get("pencere_gonye")), "parca_adi": ay.get("parca_adi") or "",
                  "eviye": "yok" if re.search(TEKIL["eviye_yok"], K._sade(temiz)) else "var" if ev else None, "ocak": "yok" if re.search(TEKIL["ocak_yok"], K._sade(temiz)) else "var" if oc else None}})


def _yuvarla(v):
    if isinstance(v, float): return round(v, 1)
    if isinstance(v, dict): return {k: _yuvarla(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_yuvarla(x) for x in v]
    return v


# ───────────────────────── ekrandaki seçimi uygula ─────────────────────────
def _sayi(v, ad, alt, ust, tam=False) -> float:
    try: v = float(v)
    except (TypeError, ValueError): raise ValueError(f"{ad} yazılmamış") from None
    if not math.isfinite(v) or not alt <= v <= ust: raise ValueError(f"{ad} {_s(v)} mm olamaz; birimi (cm / mm) kontrol edin")
    if tam and abs(v - round(v)) > 0.05: raise ValueError(f"{ad} tam milimetre olmalı")
    return round(v) if tam else round(v, 1)


GENEL = {"on_tasma": ("Ön taşma", 0, 400, True, lambda v: f"ön taşma {_s(v)}"), "duvar_payi": ("Duvar payı", 0, 50, False, lambda v: f"duvar payı {_s(v)} mm"),
         "kalinlik_dus": ("Düşülecek kalınlık", 1, 200, False, lambda v: f"kalınlık düş {_cm(v)} cm"), "serit": ("Alın şeridi eni", 5, 400, False, lambda v: f"alın şeridi {_s(v)} mm"),
         "uzun_parca": ("Uzun parça boyu", 300, 4000, True, lambda v: f"uzun parça {_s(v)}"),
         "ic_kose": ("İç köşe yarıçapı", 1, 50, False, lambda v: f"iç köşe r{_s(v)}"), "panel_kal": ("Panel kalınlığı", 4, 60, False, lambda v: f"panel kalınlığı {_s(v)} mm")}


def _genel(metin, alan, v):
    if alan == "is_adi":
        v = re.sub(r"[\n#]+|_{2,}", " ", str(v or "")).strip()[:80]
        return tekil_yaz(metin, alan, f"İş adı: {v}" if v else None)
    if alan == "parca_adi":
        v = re.sub(r"[\n#]+|_{2,}", " ", str(v or "")).strip()[:30]
        return tekil_yaz(metin, alan, f"parça adı: {v}" if v else None)
    if alan in ("eviye_yok", "ocak_yok"):
        if v:
            tur = alan[:-4]; metin = "\n".join(s for s in metin.splitlines() if (satir_oku(s) or {}).get("tur") != tur)
        return tekil_yaz(metin, alan, alan[:-4] + " yok" if v else None)
    if alan == "pencere_gonye": return tekil_yaz(metin, alan, "pencere kenarı 45" if v else None)
    if v is None: return tekil_yaz(metin, alan, None)
    if alan in GENEL:
        ad, alt, ust, tam, yaz = GENEL[alan]
        return tekil_yaz(metin, alan, yaz(_sayi(v, ad, alt, ust, tam)))
    if alan == "tas":
        ad = re.sub(r"[\n#,;]+|_{2,}", " ", str(v.get("ad") or "")).strip()[:60]
        return tekil_yaz(metin, alan, f"taş: {ad + ' ' if ad else ''}{_cm(_sayi(v.get('mm'), 'Taş kalınlığı', 5, 200))} cm")
    if alan == "arka":
        t = v["tur"]
        yeni = "arka yok" if t == "yok" else f"tezgah arası {_cm(_sayi(v.get('mm'), 'Panel yüksekliği', 100, 3000))} cm" if t == "panel" else f"arka çıta {_cm(_sayi(v.get('mm'), 'Arka çıta yüksekliği', 10, 400))} cm"
        if t != "panel": metin = tekil_yaz(metin, "kalinlik_dus", None)
        return tekil_yaz(metin, alan, yeni)
    if alan == "plaka":
        return tekil_yaz(metin, alan, f"plaka {_s(_sayi(v[0], 'Plaka boyu', 500, 4000, True))}x{_s(_sayi(v[1], 'Plaka eni', 300, 2500, True))}")
    raise ValueError(f"bilinmeyen alan: {alan}")


_adl = lambda e: e["tam"] if e["basamak"] else e["adlar"]


def _at(metin, e, turler) -> str:
    """Bu kenara yazılmış, verilen türdeki satırları siler."""
    return "\n".join(s for s in metin.splitlines() if not ((d := satir_oku(s)) and d["tur"] in turler and d.get("k") and _icinde(d["k"], _adl(e))))


def _listeden(metin, tur, e, ekle) -> str:
    """'panel yok: 3-4, 24-26' gibi listeye kenarı ekler ya da çıkarır."""
    l = [c for s in metin.splitlines() if (d := satir_oku(s)) and d["tur"] == tur for c in d["liste"] if not _icinde(c, _adl(e))]
    if ekle: l.append((_adl(e)[0], _adl(e)[-1]))
    return tekil_yaz(metin, tur, satir_yaz({"tur": tur, "liste": l}) if l else None)


def _uclar(metin, L, oto, kenarlar, secim: dict, aralik=None) -> str:
    """Kenarların duvara mı dayandığı, açıkta mı (alınlı) kaldığı. İlk cevapta bütün uçlar birlikte istenir."""
    ay = L.ayar
    for ad in secim: _bul(kenarlar, ad)
    if not _tur_belli(ay) and (cevapsiz := [e["ad"] for e in kenarlar if e["uc"] and e["sec"] and e["ad"] not in secim]):
        raise ValueError(f"Önce şu uçları da seçin: {', '.join(cevapsiz)}")
    son = lambda e: secim.get(e["ad"], e["on"])
    for e in kenarlar:                                        # türü değişen kenarın eski ölçüleri artık geçersiz
        if e["sec"] and not e["basamak"] and son(e) != e["on"]:
            metin = _at(metin, e, ("panel_h", "panel_boy", "priz", "pencere", "kertik", "davlumbaz", "cila", "tasma") if son(e) else ("tasma", "kenar_alin", "ayak", "eviye", "ocak"))
            if son(e): metin = _listeden(_listeden(metin, "panel_yok", e, False), "panel_var", e, False)
    if ay["alin_kenar"] is not None or any(ko and not ko.on_bulundu for ko in L.konturlar) or any(e["oto"] and e["sec"] and not e["basamak"] and not son(e) for e in kenarlar):
        l = [c for e in kenarlar if e["sec"] and not e["basamak"] and son(e) for c in _parcala(e["adlar"])] + ([aralik] if aralik else [])
        return tekil_yaz(tekil_yaz(metin, "uclar", None), "alin_kenar", satir_yaz({"tur": "alin_kenar", "liste": l}))
    l = [c for e in kenarlar if e["sec"] and not e["basamak"] and son(e) and not e["oto"] for c in _parcala(e["adlar"])] + ([aralik] if aralik else [])
    return tekil_yaz(metin, "uclar", satir_yaz({"tur": "uclar", "liste": l}))


def _oge(d: dict, kenarlar) -> dict:
    """Eklenen boşluk / delik / parça: alanları denetler."""
    t = d.get("tur"); o = {"tur": t}
    if t in ("eviye", "ocak", "priz", "pencere", "kertik", "davlumbaz") and not d.get("yer"):
        e = _bul(kenarlar, d.get("kenar")); o["k"] = (e["adlar"][0], e["adlar"][-1])
        if (t in ("eviye", "ocak")) != e["on"]:
            raise ValueError(f"{t.capitalize()} {'ön kenardan ölçülür' if t in ('eviye', 'ocak') else 'duvar kenarına konur'}; çizimde uygun kenarı seçin")
    boy = kenar_boy = e["u"] if "k" in o else 9000
    if t in ("eviye", "ocak"):
        ad = t.capitalize()
        if d.get("w") or d.get("h"): o["w"], o["h"] = _sayi(d.get("w"), f"{ad} kesim eni", 150, 1500, True), _sayi(d.get("h"), f"{ad} kesim boyu", 150, 900, True)
        if d.get("r") is not None: o["r"] = _sayi(d["r"], "Köşe yarıçapı", 0, 450)
        o["onden"] = _sayi(d["onden"], f"{ad} için önden", 0, 2500) if d.get("onden") is not None else None
        o["montaj"] = d.get("montaj") if t == "eviye" and d.get("montaj") in ("alttan", "ustten") else None
        if d.get("yer"):
            if not re.fullmatch(r"\d+[-+]\d+", str(d["yer"])): raise ValueError("Yer '8-9' ya da '32+606' gibi olmalı")
            if not o.get("w"): raise ValueError(f"{ad} kesim ölçüsü yazılmamış")
            return {**o, "yer": d["yer"]}
        o["yan"] = "sagdan" if d.get("yan") == "sagdan" else "soldan"
        o["dolap"] = _sayi(d["dolap"], "Dolap eni", 200, 2000, True) if d.get("dolap") else None
        o["bas"] = _sayi(d.get("bas"), "Dolabın başlangıcı" if o["dolap"] else f"{ad} ortasının yeri", 0, 9000, True)
        o["kay"] = _sayi(d["kay"], "Kaydırma", -1000, 1000, True) if d.get("kay") and o["dolap"] else 0.0
        return o
    if t in ("priz", "pencere", "kertik", "davlumbaz"): o["sol"] = _sayi(d.get("sol"), "Soldan ölçü", 0, boy)
    if t == "priz":
        if d.get("adet"): o["adet"] = int(_sayi(d["adet"], "Priz sayısı", 1, 9, True))
        else: o["w"], o["h"] = _sayi(d.get("w"), "Priz eni", 20, 600), _sayi(d.get("h"), "Priz boyu", 20, 300)
        o["neden"] = "tezgahtan" if d.get("neden") == "tezgahtan" else "ustten"; o["dik"] = _sayi(d.get("dik"), "Yükseklik ölçüsü", 0, 3000)
    elif t == "pencere":
        o["w"] = _sayi(d.get("w"), "Pencere eni", 100, kenar_boy + 30); o["alt"] = _sayi(d["alt"], "Tezgahtan yükseklik", 20, 3000) if d.get("alt") else None
        o["h"] = _sayi(d["h"], "Pencere boyu", 50, 3000) if d.get("h") else None
        if o["h"] and not o["alt"]: raise ValueError("Pencere boyu yazılınca tezgahtan yüksekliği de gerekir")
    elif t == "kertik": o["w"], o["h"] = _sayi(d.get("w"), "Kertik eni", 5, kenar_boy), _sayi(d.get("h"), "Kertik derinliği", 5, 3000)
    elif t == "davlumbaz": o["w"] = _sayi(d.get("w"), "Davlumbaz eni", 300, 2000); o["h"] = _sayi(d["h"], "Davlumbaz çıkıntısı", 20, 1500) if d.get("h") else None
    elif t == "ek_parca":
        o.update(adet=int(_sayi(d.get("adet") or 1, "Adet", 1, 50, True)), w=_sayi(d.get("w"), "Parça boyu", 10, 4000), h=_sayi(d.get("h"), "Parça eni", 5, 2500), h2=_sayi(d["h2"], "Sağ uçtaki en", 5, 2500) if d.get("h2") else None,
                 duvar=bool(d.get("duvar")), gonye=[y for y in ("alt", "ust", "sol", "sag", "kertik") if y in (d.get("gonye") or ())], ad=re.sub(r"[\n#]+|_{2,}", " ", str(d.get("ad") or "")).strip()[:40], cila={}, delik=[], kose=[])
        if o["h2"] == o["h"]: o["h2"] = None
        for y, (b, n) in (d.get("cila") or {}).items():
            if y in ("sol", "sag", "ust", "ust_sag", "alt", "kertik"): o["cila"][y] = (_sayi(b, "Cilalı boy", 1, 4000), n if n == "sagdan" else "soldan" if y in ("ust", "alt") else None) if b else (None, None)
        for q in d.get("delik") or (): o["delik"].append({"w": _sayi(q.get("w"), "Delik eni", 5, 3000), "h": _sayi(q.get("h"), "Delik boyu", 5, 2000), "r": _sayi(q["r"], "Delik köşe yarıçapı", 0, 400) if q.get("r") else 0.0,
                                                          "sol": _sayi(q.get("sol"), "Deliğin soldan yeri", 0, 4000), "alt": _sayi(q.get("alt"), "Deliğin alttan yeri", 0, 2500)})
        for q in d.get("kose") or ():
            if q.get("tur") == "oyuk":
                yan = q.get("yan") if q.get("yan") in parca.YANLAR else "ust"
                o["kose"].append({"tur": "oyuk", "yan": yan, "yer": _sayi(q.get("yer"), "Oyuğun soldan yeri" if yan in ("ust", "alt") else "Oyuğun alttan yeri", 0, 4000), "w": _sayi(q.get("w"), "Oyuğun eni", 1, 4000), "h": _sayi(q.get("h"), "Oyuğun boyu", 1, 2500)}); continue
            o["kose"].append({"tur": "kertik" if q.get("tur") == "kertik" else "kose", "yan": "sag" if q.get("yan") == "sag" else "sol", "dik": "alt" if q.get("dik") == "alt" else "ust",
                                                        "w": _sayi(q.get("w"), "Köşe kesiğinin eni", 1, 4000), "h": _sayi(q.get("h"), "Köşe kesiğinin boyu", 1, 2500)})
        parca.serbest_parca({**o, "delik": [tuple(q.values()) for q in o["delik"]], "kose": [tuple(q.values()) for q in o["kose"]]})      # sığmayan delik nota yazılmadan söylenir
    elif t == "ek_tezgah":
        o.update(w=_sayi(d.get("w"), "Ek tezgahın ön boyu", 50, 4000), w2=_sayi(d["w2"], "Ek tezgahın arka boyu", 50, 4000) if d.get("w2") else None,
                 h=_sayi(d.get("h"), "Ek tezgahın derinliği", 50, 2500), alin=[a for a in ("on", "arka", "sol", "sag") if a in (d.get("alin") or ())])
    else: raise ValueError(f"bilinmeyen parça: {t}")
    return o


def uygula(yol: str, metin: str, islem: dict) -> str:
    """Ekrandaki tek bir seçimi nota yazar, yeni notu döner."""
    ne = islem["is"]
    if ne == "genel": return _genel(metin, islem["alan"], islem.get("deger"))
    L, temiz, _, oto = _oku(yol, metin); kenarlar = _kenarlar(L, oto)
    if ne == "nokta":                                         # işaret noktası mı, gerçek kenar noktası mı
        for ad in islem["adlar"]:
            if ad not in L.numaralar: raise ValueError(f"Çizimde {ad} numaralı nokta yok")
        for tur in ("isaret", "kenar_nokta"):
            eski = K.not_noktalari(temiz)[tur == "kenar_nokta"]
            yeni = (eski | set(islem["adlar"])) if islem["tur"] == tur else eski - set(islem["adlar"])
            metin = tekil_yaz(metin, tur, satir_yaz({"tur": tur, "liste": [(n, n) for n in sorted(yeni, key=int)]}) if yeni else None)
        return metin
    if ne == "duvar_cizgi":                                   # köşeyi eğik kesen kısa duvar: iki ucu işaret sayılır, tezgah köşesi bu çizgide biter
        a, b = islem["k"]; no = L.numaralar
        if a not in no or b not in no or abs(no.index(a) - no.index(b)) != 1: raise ValueError("Eğik duvar için art arda ölçülmüş iki nokta gerekir")
        eski = {f"{a}-{b}", f"{b}-{a}"}
        satirlar = [s for s in metin.splitlines() if not ((d := satir_oku(s)) and d["tur"] == "duvar_cizgi" and "{}-{}".format(*d["k"]) in eski)]
        if not islem["deger"]: return "\n".join(satirlar)
        satirlar = uygula(yol, "\n".join(satirlar), {"is": "nokta", "adlar": [a, b], "tur": "isaret"}).splitlines()
        _satir_ekle(satirlar, "duvar_cizgi", satir_yaz({"tur": "duvar_cizgi", "k": (a, b)})); yeni = "\n".join(satirlar)
        if any(s == "kritik" and f"duvar çizgisi {a}-{b}'" in m for s, m in _oku(yol, yeni)[0].bulgular): raise ValueError(f"{a}-{b} çizgisi tezgahın bir köşesini kesmiyor")
        return yeni
    if ne == "uclar": return _uclar(metin, L, oto, kenarlar, {a: bool(v) for a, v in islem["secim"].items()})
    if ne == "kismi":                                         # duvarın yalnız bir kısmı açıkta: kenar o noktada ayrılır
        e = _bul(kenarlar, islem["kenar"]); i, j = sorted((e["adlar"].index(islem["bas"]), e["adlar"].index(islem["son"])))
        if i == j or j - i == len(e["adlar"]) - 1: raise ValueError("Kenarın bir kısmını göstermek için iki ayrı nokta seçin")
        p = _parcala(e["adlar"][i:j + 1])
        if len(p) != 1 or L.ayar["alin_kenar"] is not None: raise ValueError("Bu kenar ekrandan bölünemiyor; notu elle yazın")
        return _uclar(metin, L, oto, kenarlar, {a: bool(v) for a, v in (islem.get("secim") or {}).items() if a != e["ad"]} | ({} if _tur_belli(L.ayar) or not e["uc"] else {e["ad"]: False}), p[0])
    satirlar = metin.splitlines()
    def yeri():                                               # satır numarası bu arada kaymış olabilir: satır metniyle bulunur
        i = next((i for i, s in enumerate(satirlar) if _govde(s) == islem["yazi"]), None)
        if i is None: raise ValueError(f"Notta '{islem['yazi']}' satırı artık yok")
        return i
    if ne == "sil":
        del satirlar[yeri()]; return "\n".join(satirlar)
    if ne in ("ekle", "degistir"):
        o = _oge(islem["oge"], kenarlar); yeni = satir_yaz(o)
        if ne == "degistir":
            satirlar[yeri()] = yeni; return "\n".join(satirlar)
        if o["tur"] in ("eviye", "ocak"): satirlar = tekil_yaz(metin, o["tur"] + "_yok", None).splitlines()
        if o["tur"] == "davlumbaz": satirlar = [s for s in satirlar if (satir_oku(s) or {}).get("tur") != "davlumbaz"]
        _satir_ekle(satirlar, o["tur"], yeni); return "\n".join(satirlar)
    if ne == "kenar":
        alan, v = islem["alan"], islem.get("deger"); e = _bul(kenarlar, islem["kenar"], alan == "tasma", alan in PANELIN); k = (_adl(e)[0], _adl(e)[-1]) if alan in PANELIN else (e["adlar"][0], e["adlar"][-1])
        if alan == "panel_yok":
            if v: metin = _at(metin, e, ("panel_h", "panel_boy", "priz", "pencere", "kertik", "davlumbaz", "cila"))
            uc = next((w["secmeli"] or (w["kisa"] and not w["yok"] and any(_icinde(c, _adl(e)) for c in L.ayar["panel_var"])) for w in leica._duvarlar(L, True) if (round(w["kenar"][0][0]), round(w["kenar"][0][1])) == (round(e["a"][0]), round(e["a"][1]))), False)
            if uc: return _listeden(_listeden(metin, "panel_yok", e, False), "panel_var", e, not v)      # ön kenara komşu kısa uç: yazılmazsa panel almaz
            return _listeden(metin, "panel_yok", e, bool(v))
        metin = _at(metin, e, (alan,))
        if v is None or v is False: return metin
        d = {"tur": alan, "k": k}
        if alan == "tasma":                                       # tek sayı ya da [kenarın başındaki, sonundaki]
            u = [_sayi(x, "Taşma", -600, 600) for x in (v if isinstance(v, (list, tuple)) else [v])]
            if len(u) == 2 and u[0] != u[1] and e["basamak"]: raise ValueError("Bu kısa kenara tek pay yazılır")
            d["mm"] = u[0] if len(set(u)) == 1 else tuple(u[::-1] if e["ters"] else u)
        elif alan == "kenar_alin": d["mm"] = _sayi(v, "Alın yüksekliği", 10, 1500)
        elif alan == "uzat": d["mm"] = _sayi(v, "Uzatma", 1, 3000, True)
        elif alan == "ayak": d.update(w=_sayi(v.get("w"), "Ayak eni", 20, 2500), h=_sayi(v.get("h"), "Ayak boyu", 100, 2500))
        elif alan == "panel_h":
            sol = _sayi(v.get("sol"), "Soldaki yükseklik", 50, 3000); d.update(sol=sol, sag=_sayi(v["sag"], "Sağdaki yükseklik", 50, 3000) if v.get("sag") else sol)
        elif alan == "panel_boy":
            d["boylar"] = [_sayi(x, "Panel boyu", 20, 4000, True) for x in v]
            if not d["boylar"]: return metin
        elif alan == "cila":
            b = lambda y, ad: _sayi(v[y], ad, 1, 9000) if v.get(y) else 0
            d.update(sol=bool(v.get("sol")), sag=bool(v.get("sag")), sol_boy=b("sol_boy", "Sol kenarın cilalı boyu"), sag_boy=b("sag_boy", "Sağ kenarın cilalı boyu"), ust=0 if v.get("ust_tam") else b("ust", "Üstte soldan cila"),
                     ust_sag=0 if v.get("ust_tam") else b("ust_sag", "Üstte sağdan cila"), ust_tam=bool(v.get("ust_tam")), alt=bool(v.get("alt")), kertik=bool(v.get("kertik")))
            if not any(d[y] for y in ("sol", "sag", "ust", "ust_sag", "ust_tam", "alt", "kertik")): return metin
        elif alan != "dik": raise ValueError(f"bilinmeyen alan: {alan}")
        satirlar = metin.splitlines(); _satir_ekle(satirlar, alan, satir_yaz(d)); return "\n".join(satirlar)
    raise ValueError(f"bilinmeyen işlem: {ne}")
