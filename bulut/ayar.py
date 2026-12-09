"""Bulut sunucusu ayarları (ortam değişkenleri).

MERMER_BULUT_VERI      veri klasörü (veritabanı, iş dosyaları, plaka fotoğrafları). Varsayılan: <repo>/bulut_veri
MERMER_GUVENLI_CEREZ   1 (varsayılan): oturum çerezi yalnız HTTPS'te gider. Yerelde http ile denerken 0 yapın.
"""
from __future__ import annotations
import os
from dataclasses import dataclass

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Ayar:
    veri: str
    guvenli_cerez: bool = True
    oturum_gun: int = 14
    max_yukleme: int = 25 * 1024 * 1024     # bayt: DXF / fotoğraf yüklemesi üst sınırı (base64 dahil)

    @property
    def db_yolu(self): return os.path.join(self.veri, "mermer.db")
    @property
    def isler_dizini(self): return os.path.join(self.veri, "isler")
    @property
    def plakalar_dizini(self): return os.path.join(self.veri, "plakalar")

    @classmethod
    def ortamdan(cls) -> "Ayar":
        return cls(veri=os.environ.get("MERMER_BULUT_VERI", os.path.join(KOK, "bulut_veri")),
                   guvenli_cerez=os.environ.get("MERMER_GUVENLI_CEREZ", "1") != "0")
