"""Kayıtlı işler. Her iş veri/kayitlar/<no>/ klasöründedir: is.json (ad, not, son final) ve olcu.dxf (lazer çizimi).

İş, ekranda not yazıldıkça kendiliğinden kaydedilir. Silinen iş yok edilmez, veri/silinen/ altına taşınır."""
from __future__ import annotations
import base64, hashlib, json, os, re, secrets, shutil, threading, time

_KILIT = threading.RLock()


class Cakisma(ValueError):
    """Ekrandaki iş artık yazılamaz: başka bir ekranda değişmiş (tur 'eskidi') ya da silinmiş ('yok'). Üstüne yazılmaz."""
    def __init__(self, mesaj: str, tur: str):
        super().__init__(mesaj); self.tur = tur


def _yol(veri: str, no: str) -> str:
    y = os.path.join(veri, "kayitlar", str(no))
    if not re.fullmatch(r"K\d{8}-\d{6}-[a-z0-9]{4}", str(no)) or not os.path.isfile(os.path.join(y, "is.json")):
        raise Cakisma("Bu iş kayıtlarda yok; silinmiş olabilir", "yok")
    return y


def _oku(yol: str) -> dict:
    with open(os.path.join(yol, "is.json"), encoding="utf-8") as f: return json.load(f)


def _kaydet(yol: str, k: dict) -> None:
    gecici = os.path.join(yol, "is.json.yeni")                # yarıda kesilirse eski kayıt bozulmasın
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(k, f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(gecici, os.path.join(yol, "is.json"))


def is_ismi(metin: str, dxf_ad: str) -> str:
    """İşin görünen adı ve indirilen dosyaların adı: nottaki 'İş adı', yoksa lazer dosyasının adı ('... _2D' eki olmadan)."""
    from mermer.leica_kural import is_adi, kalibi_temizle
    return is_adi(kalibi_temizle(metin or "")[0]) or re.sub(r"[ _\-]*2d$", "", os.path.splitext(os.path.basename(dxf_ad or ""))[0], flags=re.I) or "Adsız iş"


def _ozet(veri: str, no: str, k: dict) -> dict:
    s = k.get("son"); d = [f for f in (s or {}).get("dosyalar", []) if os.path.isfile(os.path.join(veri, f))]
    return {"no": no, "ad": is_ismi(k["metin"], k["dxf_ad"]), "dxf_ad": k["dxf_ad"], "surum": k["surum"], "acildi": k.get("acildi", k["degisti"]), "degisti": k["degisti"],
            "son": {"is": s["is"], "zaman": s["zaman"], "dosyalar": d, "eski": s["metin"].strip() != k["metin"].strip()} if d else None}


def yaz(veri: str, v: dict) -> dict:
    """Yeni iş (dxf_b64 ile) açar ya da var olanın notunu yazar (no ve ekrandaki surum ile).
    ekran ve sira: aynı ekrandan geç gelen eski bir yazma, yenisinin üstüne geçmesin."""
    metin = str(v.get("metin") or ""); simdi = time.time(); ekran, sira = str(v.get("ekran") or ""), int(v.get("sira") or 0)
    with _KILIT:
        if v.get("no"):
            no = v["no"]; yol = _yol(veri, no); k = _oku(yol)
            if ekran and ekran == k.get("ekran"):
                if sira <= k.get("sira", 0): return _ozet(veri, no, k)
            elif v.get("surum") != k["surum"]:
                raise Cakisma("Bu iş başka bir ekranda değişti; buradaki son değişiklik kaydedilmedi", "eskidi")
            if metin != k["metin"]: k.update(metin=metin, surum=k["surum"] + 1, degisti=simdi, ekran=ekran, sira=sira); _kaydet(yol, k)
            return _ozet(veri, no, k)
        if not v.get("dxf_b64"): raise ValueError("Önce 2D lazer çizimini (DXF) seçin")
        ham = base64.b64decode(v["dxf_b64"]); no = time.strftime("K%Y%m%d-%H%M%S-") + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(4))
        yol = os.path.join(veri, "kayitlar", no); os.makedirs(yol)
        with open(os.path.join(yol, "olcu.dxf"), "wb") as f: f.write(ham)
        k = {"dxf_ad": os.path.basename(str(v.get("dxf_ad") or "olcu.dxf")), "iz": hashlib.sha256(ham).hexdigest()[:20], "metin": metin, "surum": 1, "ekran": ekran, "sira": sira, "acildi": simdi, "degisti": simdi, "son": None}
        _kaydet(yol, k); return _ozet(veri, no, k)


def listele(veri: str, dxf_b64: str | None = None) -> list[dict]:
    """Son değişen en üstte. dxf_b64 verilirse yalnız bu çizimle kaydedilmiş işler."""
    kok = os.path.join(veri, "kayitlar"); iz = hashlib.sha256(base64.b64decode(dxf_b64)).hexdigest()[:20] if dxf_b64 else None; out = []
    for no in os.listdir(kok) if os.path.isdir(kok) else ():
        try: k = _oku(_yol(veri, no)); o = _ozet(veri, no, k)
        except (ValueError, KeyError, OSError): continue      # bozuk bir kayıt listeyi kapatmasın
        if iz is None or k.get("iz") == iz: out.append(o)
    return sorted(out, key=lambda o: -o["degisti"])


_RESIM = {}                                                   # (klasör, no, sürüm) → küçük resim; not değişince sürüm de değişir


def _resim(veri: str, no: str, surum: int) -> dict | None:
    """Kütüphanedeki küçük resim ve ayrıntılar: taşın dış hattı, kesimler, ölçüler. Çizim okunamıyorsa None."""
    anahtar = (veri, no, surum)
    if anahtar not in _RESIM:
        from mermer import isaret
        try:
            yol = _yol(veri, no); d = isaret.durum(os.path.join(yol, "olcu.dxf"), _oku(yol)["metin"]); p = [q for k in d["kontur"] for q in k]
            say = lambda t: sum(o["tur"] == t for o in d["ogeler"])
            r = {"kontur": d["kontur"], "kesimler": [{"tur": k["tur"], "yol": k["yol"]} for k in d["kesimler"] + d["bekleyen"]], "eksik": len(d["eksik"]), "eviye": say("eviye"), "ocak": say("ocak"), "tas": d["genel"].get("tas"),
                 "en": round(max(x for x, _ in p) - min(x for x, _ in p)), "boy": round(max(y for _, y in p) - min(y for _, y in p))}
        except Exception:                                     # bir işin bozuk çizimi kütüphaneyi kapatmasın
            r = None
        for a in [a for a in _RESIM if a[:2] == anahtar[:2]]: _RESIM.pop(a, None)
        _RESIM[anahtar] = r
    return _RESIM[anahtar]


def kutuphane(veri: str) -> list[dict]:
    return [{**o, "resim": _resim(veri, o["no"], o["surum"])} for o in listele(veri)]


def ac(veri: str, no: str) -> dict:
    yol = _yol(veri, no); k = _oku(yol)
    with open(os.path.join(yol, "olcu.dxf"), "rb") as f: return {**_ozet(veri, no, k), "metin": k["metin"], "son_metin": (k.get("son") or {}).get("metin"), "dxf_b64": base64.b64encode(f.read()).decode()}


def bitti(veri: str, no: str, metin: str, is_id: str, dosyalar: list[str]) -> None:
    """Final çizim hazırlandı: hangi nottan çıktığıyla birlikte işe bağlanır."""
    with _KILIT:
        yol = _yol(veri, no); k = _oku(yol); k["son"] = {"is": is_id, "zaman": time.time(), "metin": metin, "dosyalar": dosyalar}; _kaydet(yol, k)


def sil(veri: str, no: str) -> None:
    with _KILIT:
        yol = _yol(veri, no); hedef = os.path.join(veri, "silinen"); os.makedirs(hedef, exist_ok=True); shutil.move(yol, os.path.join(hedef, f"{no}-{time.time_ns()}"))
