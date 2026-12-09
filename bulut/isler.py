"""İş kuyruğu: yüklenen ölçüler sıraya girer, tek bir işçi iş parçacığı orkestrayı sırayla çalıştırır.

İş durumu (orkestra):  sirada → calisiyor → onay_bekliyor | hazir | hata
Gönderim (atölye):     None → bekliyor (usta gönderdi) → alindi (atölye ajanı sıcak klasöre bıraktı) | hata
"""
from __future__ import annotations
import json, os, re, secrets, threading, time, traceback
from mermer.ajanlar import Baglam
from mermer.nesting import Slab
from mermer.orkestra import Orkestra
from mermer.report import _3d_data
from mermer import gorsel
from .db import DB

IS_ID = re.compile(r"^IS-\d{8}-\d{6}-[0-9a-f]{4}$")
DOSYA_ADI = re.compile(r"^[\w\-. ]{1,120}$")
CNC_UZANTI = (".dxf", ".nc")
BITMIS = ("onay_bekliyor", "hazir", "hata")


def yeni_is_id() -> str:
    return time.strftime("IS-%Y%m%d-%H%M%S-") + secrets.token_hex(2)


def guvenli_dosya_adi(ad: str, varsayilan="girdi.dxf") -> str:
    ad = re.sub(r"[^\w\-. ]", "_", os.path.basename(ad or varsayilan)).lstrip(".")[:100] or varsayilan
    return ad


def zaman():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def stok_nesneleri(db: DB, plakalar_dizini: str) -> list[Slab]:
    out = []
    for s in db.hepsi("SELECT * FROM plakalar ORDER BY id"):
        sl = Slab(s["id"], s["w"], s["h"], artik=bool(s["artik"]), kusurlar=[tuple(k) for k in json.loads(s["kusurlar"])])
        sl.foto = os.path.join(plakalar_dizini, s["foto"]) if s["foto"] else None
        out.append(sl)
    return out


def sonuc_ozeti(b: Baglam, ork: Orkestra, is_id: str) -> dict:
    """Arayüzün ve atölye ajanının ihtiyaç duyduğu her şey (JSON olarak saklanır)."""
    net = sum(p.alan_m2 for p in b.parts)
    brut = sum(l.slab.w * l.slab.h / 1e6 for l in b.layouts) or 1

    def foto_href(sid):
        ad = f"plaka_{sid}_foto.jpg"
        return f"/api/isler/{is_id}/dosya/{ad}" if os.path.exists(os.path.join(b.cikti_dizin, ad)) else None

    dosyalar = [os.path.basename(f) for f in b.dosyalar if os.path.dirname(os.path.abspath(f)) == os.path.abspath(b.cikti_dizin)]
    return {
        "proje": (b.spec or {}).get("proje", ""),
        "spec": b.spec if b.spec and not b.spec.get("_dxf") else None,
        "ozet": {"parca": len(b.parts), "plaka": len(b.layouts), "net": round(net, 2), "brut": round(brut, 2),
                 "verim": round(net / brut * 100, 1) if b.layouts else 0, "estetik": b.estetik.get("ortalama"),
                 "aday": b.estetik.get("aday_sayisi")},
        "sorunlar": [{"seviye": s.seviye, "kaynak": s.kaynak, "mesaj": s.mesaj} for s in b.sorunlar],
        "plakalar": [{"id": l.slab.id, "w": l.slab.w, "h": l.slab.h, "artik": l.slab.artik, "verim": round(l.verim * 100, 1),
                      "parca": len(l.placements), "svg": gorsel.plaka_svg(l, foto_href(l.slab.id)),
                      "artiklar": [f"{r[2]:.0f}×{r[3]:.0f}" for r in l.artiklar()]} for l in b.layouts],
        "parcalar": [{"id": p.id, "tip": p.tip, "w": round(p.w, 1), "h": round(p.h, 1), "bosluk": len(p.cutouts),
                      "m2": round(p.alan_m2, 3), "not": p.not_,
                      "damar": b.estetik.get("parca", {}).get(p.id, {}).get("puan")} for p in b.parts],
        "uc_boyut": _3d_data(b.parts),
        "plan": gorsel.plan_svg(b),
        "dosyalar": dosyalar,
        # gönderimde stok güncellemesi ve atölye manifesti için
        "kullanilan_plakalar": [l.slab.id for l in b.layouts],
        "yeni_artiklar": [{"id": f"ARTIK-{l.slab.id}-{i + 1}", "w": round(r[2]), "h": round(r[3])}
                          for l in b.layouts for i, r in enumerate(l.artiklar(min_kisa=300, min_alan_m2=0.25))],
        "manifest_plakalar": [{"id": l.slab.id, "olcu": [l.slab.w, l.slab.h], "parca": len(l.placements),
                               "dosya": f"plaka_{l.slab.id}.nc"} for l in b.layouts],
    }


class GonderimHatasi(Exception):
    pass


def gonderime_al(db: DB, is_id: str, kullanici_ad: str = "") -> None:
    """İşi atölye kuyruğuna alır: kullanılan plakalar stoktan düşer, yeniden kullanılabilir artıklar eklenir.
    Hepsi tek işlemde (transaction) yapılır; plaka başka bir işte kullanılmışsa reddedilir."""
    with db.baglan() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT durum, gonderim, sonuc FROM isler WHERE id=?", (is_id,)).fetchone()
        if not r or r["durum"] != "hazir":
            raise GonderimHatasi("Yalnız hata kontrolünden geçmiş (hazır) işler gönderilebilir")
        if r["gonderim"] in ("bekliyor", "alindi"):
            raise GonderimHatasi("Bu iş zaten atölyeye gönderildi")
        s = json.loads(r["sonuc"])
        eksik = [p for p in s["kullanilan_plakalar"]
                 if not c.execute("SELECT 1 FROM plakalar WHERE id=?", (p,)).fetchone()]
        if eksik:
            raise GonderimHatasi(f"Plaka stokta yok (başka bir işte kullanılmış olabilir): {', '.join(eksik)}. İşi yeniden çalıştırın.")
        for p in s["kullanilan_plakalar"]:
            c.execute("DELETE FROM plakalar WHERE id=?", (p,))
        for a in s["yeni_artiklar"]:
            aid, k = a["id"], 2
            while c.execute("SELECT 1 FROM plakalar WHERE id=?", (aid,)).fetchone():
                aid = f"{a['id']}-{k}"; k += 1
            c.execute("INSERT INTO plakalar(id,w,h,artik,kusurlar,kaynak) VALUES(?,?,?,1,'[]',?)",
                      (aid, a["w"], a["h"], f"{is_id} / {a['id'].split('-')[1]}"))
        c.execute("UPDATE isler SET gonderim='bekliyor', gonderim_mesaj=?, gonderim_zaman=? WHERE id=?",
                  (f"{kullanici_ad} gönderdi".strip(), zaman(), is_id))


class Isci:
    """Tek iş parçacığı: hesaplama ağır (yerleşim adayları, görüntü işleme), işler sırayla çalışır."""

    def __init__(self, db: DB, isler_dizini: str, plakalar_dizini: str):
        self.db, self.isler_dizini, self.plakalar_dizini = db, isler_dizini, plakalar_dizini
        self._uyandir = threading.Event()
        self._dur = threading.Event()
        self._is: threading.Thread | None = None
        # sunucu çalışırken kapandıysa yarım kalan işler yeniden sıraya
        db.yaz("UPDATE isler SET durum='sirada' WHERE durum='calisiyor'")

    def baslat(self):
        if self._is is None:
            self._is = threading.Thread(target=self._dongu, name="mermer-isci", daemon=True)
            self._is.start()

    def durdur(self):
        self._dur.set(); self._uyandir.set()

    def haber_ver(self):
        self._uyandir.set()

    def _dongu(self):
        while not self._dur.is_set():
            r = self.db.bir("SELECT id FROM isler WHERE durum='sirada' ORDER BY olusturma, id LIMIT 1")
            if not r:
                self._uyandir.wait(5); self._uyandir.clear(); continue
            try:
                self.calistir(r["id"])
            except Exception as e:      # işçi asla ölmemeli
                traceback.print_exc()
                self.db.yaz("UPDATE isler SET durum='hata', sonuc=? WHERE id=?",
                            json.dumps({"sorunlar": [{"seviye": "kritik", "kaynak": "Sunucu", "mesaj": f"{type(e).__name__}: {e}"}]}), r["id"])

    def calistir(self, is_id: str):
        r = self.db.bir("SELECT girdi FROM isler WHERE id=?", is_id)
        g = json.loads(r["girdi"])
        self.db.yaz("UPDATE isler SET durum='calisiyor' WHERE id=?", is_id)
        self.db.yaz("DELETE FROM olaylar WHERE is_id=?", is_id)
        dizin = os.path.join(self.isler_dizini, is_id)
        os.makedirs(dizin, exist_ok=True)
        b = Baglam(girdi_metin=g.get("metin", ""), cikti_dizin=dizin,
                   stok=stok_nesneleri(self.db, self.plakalar_dizini), onayli=bool(g.get("onayli")))
        if g.get("spec"):
            b.spec = g["spec"]
        if g.get("dxf"):
            b.girdi_dxf = os.path.join(dizin, g["dxf"])

        def olay(o):
            self.db.yaz("INSERT OR REPLACE INTO olaylar(is_id,n,t,ajan,mesaj) VALUES(?,?,?,?,?)",
                        is_id, o["n"], o["t"], o["ajan"], o["mesaj"])

        ork = Orkestra(dinleyici=olay)
        if not b.stok:
            ork._yayinla("Orkestra", "Plaka stoğu boş: önce Stok sayfasından plaka ekleyin", durum="hata")
            ork.durum = "hata"
            from mermer.ajanlar import Sorun
            b.sorunlar.append(Sorun("kritik", "Orkestra", "Plaka stoğu boş"))
        else:
            ork.calistir(b)          # kuyruğa gönderim burada değil: atölye ajanı yapar
        sonuc = sonuc_ozeti(b, ork, is_id)
        self.db.yaz("UPDATE isler SET durum=?, sonuc=? WHERE id=?", ork.durum, json.dumps(sonuc, ensure_ascii=False), is_id)
        if ork.durum == "hazir" and g.get("otomatik_gonder"):
            try:
                gonderime_al(self.db, is_id, "otomatik")
                olay({"n": len(ork.olaylar), "t": time.strftime("%H:%M:%S"), "ajan": "CNC",
                      "mesaj": "Hata kontrolü temiz: iş atölye kuyruğuna otomatik alındı"})
            except GonderimHatasi as e:
                olay({"n": len(ork.olaylar), "t": time.strftime("%H:%M:%S"), "ajan": "CNC", "mesaj": f"Otomatik gönderilemedi: {e}"})
