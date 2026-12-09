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

    def calistir(self, b: Baglam, otomatik_gonder: str | None = None) -> Baglam:
        self.durum = "calisiyor"
        self._yayinla("Orkestra", "İş başladı", durum="calisiyor")
        try:
            self.olcu.calis(b)
            if b.onayli:
                self._yayinla("Orkestra", "Ölçü bulguları insan tarafından görüldü ve onaylandı; devam ediliyor")
            if self._kritik(self.hata.calis(b, "olcu")) and not b.onayli:
                self.durum = "onay_bekliyor"
                self._yayinla("Orkestra", "Ölçüde kritik sorun var: insan onayı / düzeltme bekleniyor", durum=self.durum)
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
                self._yayinla("Orkestra", "CNC dosyası denetimden geçmedi", durum=self.durum); return b
            self.durum = "hazir"
            self._yayinla("Orkestra", "Tüm ajanlar tamamladı: CNC'ye gönderilmeye hazır", durum=self.durum)
            if otomatik_gonder:
                hedef = CncAjani.kuyruga_gonder(b, otomatik_gonder, os.path.basename(b.cikti_dizin))
                self._yayinla("CNC", f"İş makine kuyruğuna bırakıldı: {hedef}")
        except Exception as e:
            self.durum = "hata"
            b.sorunlar.append(Sorun("kritik", "Orkestra", f"{type(e).__name__}: {e}"))
            self._yayinla("Orkestra", f"Hata: {e}", durum="hata")
            traceback.print_exc()
        return b
