"""SQLite veritabanı: kullanıcılar, oturumlar, plaka stoğu, işler, iş olayları, atölye cihazları."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager

SEMA = """
CREATE TABLE IF NOT EXISTS kullanicilar(
  id INTEGER PRIMARY KEY, eposta TEXT UNIQUE NOT NULL, ad TEXT NOT NULL, sifre TEXT NOT NULL,
  rol TEXT NOT NULL CHECK (rol IN ('yonetici','usta','izleyici')), onayli INTEGER NOT NULL DEFAULT 0,
  olusturma TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS oturumlar(
  token TEXT PRIMARY KEY, kullanici_id INTEGER NOT NULL REFERENCES kullanicilar(id) ON DELETE CASCADE,
  bitis REAL NOT NULL);
CREATE TABLE IF NOT EXISTS plakalar(
  id TEXT PRIMARY KEY, w REAL NOT NULL, h REAL NOT NULL, artik INTEGER NOT NULL DEFAULT 0,
  kusurlar TEXT NOT NULL DEFAULT '[]', foto TEXT, kaynak TEXT);
CREATE TABLE IF NOT EXISTS isler(
  id TEXT PRIMARY KEY, kullanici_id INTEGER REFERENCES kullanicilar(id) ON DELETE SET NULL,
  olusturma TEXT NOT NULL, durum TEXT NOT NULL, girdi TEXT NOT NULL, sonuc TEXT, onceki TEXT,
  gonderim TEXT, gonderim_mesaj TEXT, gonderim_zaman TEXT);
CREATE TABLE IF NOT EXISTS olaylar(
  is_id TEXT NOT NULL REFERENCES isler(id) ON DELETE CASCADE, n INTEGER NOT NULL,
  t TEXT NOT NULL, ajan TEXT NOT NULL, mesaj TEXT NOT NULL, PRIMARY KEY (is_id, n));
CREATE TABLE IF NOT EXISTS cihazlar(
  id INTEGER PRIMARY KEY, ad TEXT NOT NULL, token TEXT UNIQUE NOT NULL, son_gorulme TEXT, olusturma TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS isler_durum ON isler(durum);
CREATE INDEX IF NOT EXISTS isler_gonderim ON isler(gonderim);
"""


class DB:
    def __init__(self, yol: str):
        self.yol = yol
        with self.baglan() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SEMA)

    @contextmanager
    def baglan(self):
        c = sqlite3.connect(self.yol, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def bir(self, sql, *a) -> dict | None:
        with self.baglan() as c:
            r = c.execute(sql, a).fetchone()
            return dict(r) if r else None

    def hepsi(self, sql, *a) -> list[dict]:
        with self.baglan() as c:
            return [dict(r) for r in c.execute(sql, a).fetchall()]

    def yaz(self, sql, *a) -> int:
        """Döner: eklenen satırın id'si (INSERT) ya da etkilenen satır sayısı."""
        with self.baglan() as c:
            cur = c.execute(sql, a)
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
