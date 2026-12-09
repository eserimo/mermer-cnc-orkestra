"""Atölye ajanı: atölyedeki bilgisayarda çalışır, buluttaki Mermer AI sunucusundan onaylı işleri alıp
makinenin CAM yazılımının izlediği sıcak klasöre bırakır.

- Yalnız dışarı bağlanır (HTTPS): atölyenin ağında port açmak gerekmez.
- Sadece Python standart kütüphanesi kullanır; ek kurulum gerekmez.
- Kesimi başlatmaz: iş klasöre düşer, makineyi tezgah başındaki usta onaylar (iş güvenliği).

Kullanım:
  python atolye_ajani.py --sunucu https://mermer.ornek.com --anahtar <CİHAZ ANAHTARI> --klasor "D:/CNC/Kuyruk"
Ya da ortam değişkenleri: MERMER_SUNUCU, MERMER_CIHAZ_ANAHTAR, MERMER_SICAK_KLASOR
Cihaz anahtarını web arayüzünde Yönetim → Atölye cihazları'ndan alın.
"""
from __future__ import annotations
import argparse, json, os, re, shutil, sys, time, urllib.error, urllib.request

IS_ID = re.compile(r"^IS-\d{8}-\d{6}-[0-9a-f]{4}$")
DOSYA = re.compile(r"^[\w\-. ]{1,120}\.(dxf|nc)$", re.I)


class SunucuHatasi(Exception):
    pass


def urllib_istek(sunucu: str, anahtar: str, zaman_asimi=60):
    """(yöntem, yol, gövde) -> (durum kodu, bayt). Testlerde yerine başka bir taşıyıcı verilebilir."""
    def istek(yontem, yol, govde=None):
        veri = json.dumps(govde).encode() if govde is not None else None
        r = urllib.request.Request(sunucu.rstrip("/") + yol, data=veri, method=yontem,
                                   headers={"Authorization": f"Bearer {anahtar}", "Content-Type": "application/json",
                                            "User-Agent": "mermer-atolye-ajani/1"})
        try:
            with urllib.request.urlopen(r, timeout=zaman_asimi) as y:
                return y.status, y.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    return istek


class AtolyeAjani:
    def __init__(self, istek, sicak_klasor: str, yazdir=print):
        self.istek, self.klasor, self.yazdir = istek, sicak_klasor, yazdir
        os.makedirs(self.klasor, exist_ok=True)

    def _json(self, yontem, yol, govde=None):
        kod, b = self.istek(yontem, yol, govde)
        if kod == 401:
            raise SunucuHatasi("Cihaz anahtarı geçersiz (Yönetim → Atölye cihazları'ndan yeni anahtar alın)")
        if kod >= 400:
            raise SunucuHatasi(f"Sunucu {kod}: {b[:200].decode(errors='replace')}")
        return json.loads(b)

    def bir_tur(self) -> int:
        """Bekleyen işleri indirir. Döner: sıcak klasöre bırakılan iş sayısı."""
        sayi = 0
        for i in self._json("GET", "/api/ajan/isler"):
            is_id = i["is"]
            if not IS_ID.match(is_id):
                continue
            try:
                self._indir(is_id, i)
                self._json("POST", f"/api/ajan/isler/{is_id}/durum",
                           {"durum": "alindi", "mesaj": f"sıcak klasöre bırakıldı ({len(i['dosyalar'])} dosya)"})
                self.yazdir(f"{time.strftime('%H:%M:%S')}  {is_id} → {os.path.join(self.klasor, is_id)}")
                sayi += 1
            except SunucuHatasi:
                raise
            except Exception as e:
                self.yazdir(f"{is_id}: HATA {e}")
                self._json("POST", f"/api/ajan/isler/{is_id}/durum", {"durum": "hata", "mesaj": str(e)[:400]})
        return sayi

    def _indir(self, is_id, i):
        hedef = os.path.join(self.klasor, is_id)
        if os.path.isdir(hedef):          # daha önce bırakılmış (durum bildirimi yarıda kalmış olabilir)
            return
        gecici = os.path.join(self.klasor, f".{is_id}.indiriliyor")
        shutil.rmtree(gecici, ignore_errors=True)
        os.makedirs(gecici)
        try:
            for ad in i["dosyalar"]:
                if not DOSYA.match(ad):
                    raise ValueError(f"beklenmeyen dosya adı: {ad!r}")
                kod, b = self.istek("GET", f"/api/ajan/isler/{is_id}/dosya/{urllib.request.quote(ad)}")
                if kod != 200:
                    raise ValueError(f"{ad} indirilemedi ({kod})")
                with open(os.path.join(gecici, ad), "wb") as f:
                    f.write(b)
            with open(os.path.join(gecici, "is.json"), "w", encoding="utf-8") as f:
                json.dump(i["manifest"], f, ensure_ascii=False, indent=2)
            os.replace(gecici, hedef)     # CAM yazılımı yarım klasör görmesin: tek adımda yerine koy
        except Exception:
            shutil.rmtree(gecici, ignore_errors=True)
            raise


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mermer AI atölye ajanı")
    ap.add_argument("--sunucu", default=os.environ.get("MERMER_SUNUCU"))
    ap.add_argument("--anahtar", default=os.environ.get("MERMER_CIHAZ_ANAHTAR"))
    ap.add_argument("--klasor", default=os.environ.get("MERMER_SICAK_KLASOR"))
    ap.add_argument("--aralik", type=float, default=10, help="sorgulama aralığı (saniye)")
    ap.add_argument("--bir-kez", action="store_true", help="bir kez kontrol et ve çık")
    a = ap.parse_args(argv)
    if not (a.sunucu and a.anahtar and a.klasor):
        ap.error("--sunucu, --anahtar ve --klasor gerekli (ya da MERMER_* ortam değişkenleri)")
    if not a.sunucu.startswith("https://") and not re.match(r"^http://(localhost|127\.0\.0\.1)(:\d+)?", a.sunucu):
        ap.error("Sunucu adresi https:// ile başlamalı (anahtar şifresiz gönderilmesin)")
    ajan = AtolyeAjani(urllib_istek(a.sunucu, a.anahtar), a.klasor)
    print(f"Atölye ajanı çalışıyor: {a.sunucu} → {a.klasor}", flush=True)
    bekle = a.aralik
    while True:
        try:
            ajan.bir_tur()
            bekle = a.aralik
        except SunucuHatasi as e:
            print("HATA:", e, flush=True)
            if "anahtar" in str(e):
                return 2
            bekle = min(bekle * 2, 300)
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            print("Bağlantı yok, tekrar denenecek:", e, flush=True)
            bekle = min(bekle * 2, 300)        # internet kesintisinde sunucuyu yormadan bekle
        if a.bir_kez:
            return 0
        time.sleep(bekle)


if __name__ == "__main__":
    sys.exit(main())
