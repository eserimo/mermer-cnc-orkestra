"""Şifre özeti (scrypt), oturum / cihaz anahtarları ve giriş denemesi sınırlayıcı."""
from __future__ import annotations
import hashlib, hmac, os, secrets, threading, time

_N, _R, _P = 2 ** 14, 8, 1


def sifre_ozeti(sifre: str) -> str:
    tuz = os.urandom(16)
    h = hashlib.scrypt(sifre.encode(), salt=tuz, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${tuz.hex()}${h.hex()}"


def sifre_dogru(sifre: str, kayit: str) -> bool:
    try:
        _, tuz, h = kayit.split("$")
        yeni = hashlib.scrypt(sifre.encode(), salt=bytes.fromhex(tuz), n=_N, r=_R, p=_P, dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(yeni.hex(), h)


# Zamanlama ile e-posta tahminini zorlaştırmak için: kullanıcı yoksa da bir özet hesaplanır
SAHTE_OZET = sifre_ozeti(secrets.token_hex(8))


def yeni_anahtar() -> str:
    return secrets.token_urlsafe(32)


def anahtar_ozeti(anahtar: str) -> str:
    """Oturum ve cihaz anahtarları veritabanında yalnız SHA-256 özetiyle tutulur."""
    return hashlib.sha256(anahtar.encode()).hexdigest()


class Sinirlayici:
    """Belirli sürede çok sayıda başarısız denemeyi engeller (bellek içi, tek sunucu için)."""

    def __init__(self, sinir=8, sure=15 * 60):
        self.sinir, self.sure = sinir, sure
        self._k: dict[str, list[float]] = {}
        self._kilit = threading.Lock()

    def _temizle(self, anahtar, simdi):
        self._k[anahtar] = [t for t in self._k.get(anahtar, []) if simdi - t < self.sure]

    def engelli(self, anahtar: str) -> bool:
        with self._kilit:
            simdi = time.time(); self._temizle(anahtar, simdi)
            return len(self._k[anahtar]) >= self.sinir

    def basarisiz(self, anahtar: str):
        with self._kilit:
            simdi = time.time(); self._temizle(anahtar, simdi)
            self._k[anahtar].append(simdi)

    def sifirla(self, anahtar: str):
        with self._kilit:
            self._k.pop(anahtar, None)
