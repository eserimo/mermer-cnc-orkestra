"""Orkestra şefi: ajanları sırayla çalıştırır, her adımdan sonra Hata Ajanı'na denetletir,
otomatik düzeltilebilen sorunları ilgili ajana geri gönderir, düzeltilemeyenlerde insan onayı ister."""
from __future__ import annotations
import json, os, threading, time, traceback
from .ajanlar import (Baglam, Sorun, OlcuAjani, TasarimAjani, DamarAjani, YerlesimAjani, HataAjani, CncAjani)
from .katalog import KATALOG

MAX_DUZELTME = 2


class Orkestra:
    def __init__(self, dinleyici=None):
        self.olaylar: list[dict] = []
        self.kilit = threading.Lock()
        self.dinleyici = dinleyici
        self.durum = "bos"          # bos | calisiyor | onay_bekliyor | hazir | hata
        y = self._yayinla
        self.olcu, self.tasarim, self.damar = OlcuAjani(y), TasarimAjani(y), DamarAjani(y)
        self.yerlesim, self.hata, self.cnc = YerlesimAjani(y), HataAjani(y), CncAjani(y)

    def _yayinla(self, ajan, mesaj, **veri):
        o = {"n": len(self.olaylar), "t": time.strftime("%H:%M:%S"), "ajan": ajan, "mesaj": mesaj}
        o.update({k: v for k, v in veri.items() if k in ("plaka", "durum")})
        with self.kilit:
            self.olaylar.append(o)
        if self.dinleyici:
            self.dinleyici(o)

    def _kritik(self, sorunlar):
        return [s for s in sorunlar if s.seviye == "kritik"]

    def _duzelt(self, b: Baglam, sorunlar: list[Sorun]) -> bool:
        """Otomatik düzeltilebilecekleri düzelt; düzeltme yapıldıysa True."""
        yapildi = False
        for s in sorunlar:
            d = s.duzeltme or {}
            if d.get("islem") == "bosluk_ortala" and b.spec and not b.spec.get("_dxf"):
                for t in b.spec["tezgahlar"]:
                    for bo in t.get("bosluklar", []):
                        w = KATALOG[bo["model"]][0]
                        lo, hi = w / 2 + 60, t["boy"] - w / 2 - 60
                        if not lo <= bo["merkez_x"] <= hi:
                            eski = bo["merkez_x"]; bo["merkez_x"] = min(max(bo["merkez_x"], lo), hi)
                            self._yayinla("Orkestra", f"{t['ad']}: {bo['tip']} merkezi {eski:.0f} → {bo['merkez_x']:.0f} mm kaydırıldı (öneri, onay gerekir)")
                            b.sorunlar.append(Sorun("uyari", "Orkestra", f"{t['ad']}: {bo['tip']} {eski:.0f} → {bo['merkez_x']:.0f} mm otomatik kaydırıldı, sahada teyit edin"))
                            yapildi = True
            if d.get("islem") == "tekrar":
                b.trim += 2; yapildi = True   # yerleşimi biraz daha güvenli payla tekrar dene
        return yapildi

    def _sade_hazirla(self, b: Baglam, yarim=()) -> bool:
        """Stoksuz akış: girdi ham lazer ölçümü olmalı; plaka ölçüsü nottan gelir."""
        from .nesting import Slab
        if b.leica is None:
            self.durum = "hata"
            m = "Bu dosya ham lazer ölçümü değil: Leica 3D Disto'nun 2D DXF dosyasını yükleyin"
            b.sorunlar.append(Sorun("kritik", "Orkestra", m)); self._yayinla("Orkestra", m, durum="hata")
            return False
        b.leica.bulgular += [("kritik", f"Notta yarım kalan satır var: '{s}'. Tamamlayın ya da silin") for s in yarim]
        from .leica_kural import not_ayarlari
        p = not_ayarlari(b.girdi_metin or "")["plaka"]
        if p:
            p = tuple(v * 10 if max(p) < 1000 else v for v in p)         # 330x147 -> cm yazılmış
        else:
            p = (3200.0, 1600.0)
            b.leica.bulgular.append(("uyari", "Notta plaka ölçüsü yok, 3200×1600 mm alındı; uzun tezgahların ek yeri buna göre değişir"))
            b.leica.sorular.append({"soru": "Kullanılacak plakanın ölçüsü? Uzun tezgahların ek yeri buna göre değişir.", "oneri": "plaka 3200x1600", "zorunlu": False})
        b.stok = [Slab("Plaka 1", max(p), min(p))]; b.trim = 5.0      # nottaki plaka net alandır (mimar 3100'lük plakadan 3081 kesiyor)
        return True

    def calistir(self, b: Baglam, otomatik_gonder: str | None = None) -> Baglam:
        self.durum = "calisiyor"
        self._yayinla("Orkestra", "İş başladı", durum="calisiyor")
        try:
            if b.sade:
                self.cnc.ad = "Final çizim"
                from .leica_kural import kalibi_temizle
                b.girdi_metin, bos, yarim = kalibi_temizle(b.girdi_metin)
                b.sorunlar += [Sorun("uyari", "Notlar", "Boş bırakılan satırlar yok sayıldı: " + " · ".join(bos))] if bos else []
            self.olcu.calis(b)
            if b.sade and not self._sade_hazirla(b, yarim):
                return b
            if b.onayli:
                self._yayinla("Orkestra", "Ölçü bulguları insan tarafından görüldü ve onaylandı; devam ediliyor")
            engel = b.leica.engel if b.leica else []      # notta anlaşılmayan söz: yanlış yerden kesmemek için onay da geçirmez
            if self._kritik(self.hata.calis(b, "olcu")) and (not b.onayli or engel):
                self.durum = "onay_bekliyor"
                self._yayinla("Orkestra", "Notta anlaşılmayan söz var; düzeltilmeden final çizim hazırlanmaz" if engel else "Ölçüde kritik sorun var: insan onayı / düzeltme bekleniyor", durum=self.durum)
                return b
            for deneme in range(MAX_DUZELTME + 1):
                self.tasarim.calis(b)
                k = self._kritik(self.hata.calis(b, "tasarim") + [s for s in b.sorunlar if s.kaynak == "Tasarım"])
                if not k: break
                b.sorunlar = [s for s in b.sorunlar if s not in k]
                if deneme == MAX_DUZELTME or not self._duzelt(b, k):
                    self.durum = "onay_bekliyor"
                    b.sorunlar += k
                    self._yayinla("Orkestra", "Tasarım sorunu otomatik düzeltilemedi", durum=self.durum); return b
                self._yayinla("Orkestra", f"Düzeltme sonrası tasarım tekrar çalıştırılıyor ({deneme + 1}. deneme)")
            if not b.sade:
                self.damar.calis(b)
            for deneme in range(MAX_DUZELTME + 1):
                self.yerlesim.calis(b)
                k = self._kritik(self.hata.calis(b, "yerlesim"))
                if not k: break
                if deneme == MAX_DUZELTME or not self._duzelt(b, k):
                    self.durum = "onay_bekliyor"
                    self._yayinla("Orkestra", "Yerleşim doğrulanamadı", durum=self.durum); return b
            self.cnc.calis(b)
            if self._kritik(self.hata.calis(b, "cnc")):
                self.durum = "onay_bekliyor"
                self._yayinla("Orkestra", "Çizim denetimden geçmedi" if b.sade else "CNC dosyası denetimden geçmedi", durum=self.durum); return b
            self.durum = "hazir"
            bek = sorted({tur for p in b.parts for tur, _ in p.bekleyen})
            self._yayinla("Orkestra", (f"Çizim hazır; {' ve '.join(bek)} kesimi eksik, ölçüsünü yazmadan kesime göndermeyin" if bek else "Final çizim hazır") if b.sade else "Tüm ajanlar tamamladı: CNC'ye gönderilmeye hazır", durum=self.durum)
            if otomatik_gonder and not b.sade:
                hedef = CncAjani.kuyruga_gonder(b, otomatik_gonder, os.path.basename(b.cikti_dizin))
                self._yayinla("CNC", f"İş makine kuyruğuna bırakıldı: {hedef}")
        except Exception as e:
            self.durum = "hata"
            b.sorunlar.append(Sorun("kritik", "Orkestra", f"{type(e).__name__}: {e}"))
            self._yayinla("Orkestra", f"Hata: {e}", durum="hata")
            traceback.print_exc()
        return b
