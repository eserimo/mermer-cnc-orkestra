"""Geçmiş işlerle doğrulama: her Leica ölçüsü için sistemin çizimini mimarın son DWG/DXF'iyle karşılaştırır.

Kullanım:  python -m mermer.dogrula <leica.dxf> <mimar.dwg|dxf> [cikti_klasoru]
Ölçü notu (eviye/ocak) <leica>_not.txt dosyasından okunur.
Klasör modu: python -m mermer.dogrula --klasor examples/mimar_isleri
   (her alt klasörde bir *_2d.dxf (Leica) ve bir mimar .dwg/.dxf beklenir)
"""
from __future__ import annotations
import json, os, sys
import ezdxf
from .leica import oku, bosluklari_yerlestir, kenarlari_uygula, tasarla
from . import leica_kural as K
from .karsilastir import karsilastir, cizim, _numarali_noktalar

HEDEF_ORTUSME = 97.0      # %: mimarla aynı taş alanı
HEDEF_HAUSDORFF = 25.0    # mm: en kötü kenar sapması


def tek_is(leica_dxf: str, mimar: str, cikti: str | None = None, plaka=(3270, 1440), metin: str = ""):
    if mimar.lower().endswith(".dwg"):
        from .dwg import dxfe_cevir
        mimar = dxfe_cevir(mimar)
    if not metin:
        yan = os.path.join(os.path.dirname(leica_dxf), os.path.splitext(os.path.basename(leica_dxf))[0] + "_not.txt")
        metin = open(yan, encoding="utf-8").read() if os.path.exists(yan) else ""
    o = oku(leica_dxf, metin)
    kenarlari_uygula(o, metin)
    bosluklari_yerlestir(o, metin)
    pl = K.not_ayarlari(metin)["plaka"]
    if pl:
        plaka = (pl[0] - 30, pl[1] - 30)
    parcalar, _, _ = tasarla(o, *plaka)
    nok = _numarali_noktalar(ezdxf.readfile(leica_dxf).modelspace(), o.olcek)
    rapor, geo = karsilastir(leica_dxf, mimar, parcalar, nok)
    a = rapor["alan"]
    rapor["gecti"] = a["ortusme_yuzde"] >= HEDEF_ORTUSME and rapor["hausdorff_mm"] <= HEDEF_HAUSDORFF
    if cikti:
        os.makedirs(cikti, exist_ok=True)
        ad = os.path.splitext(os.path.basename(leica_dxf))[0]
        cizim(geo, os.path.join(cikti, f"{ad}_karsilastirma.png"), f"{ad}: mimar (yeşil) / sistem (kırmızı)")
        json.dump(rapor, open(os.path.join(cikti, f"{ad}_karsilastirma.json"), "w"), ensure_ascii=False, indent=1)
    return rapor


def main(argv):
    if argv and argv[0] == "--klasor":
        kok = argv[1]; sonuc = []
        for d in sorted(os.listdir(kok)):
            yol = os.path.join(kok, d)
            if not os.path.isdir(yol): continue
            fs = os.listdir(yol)
            leica = next((f for f in fs if f.lower().endswith("_2d.dxf")), None)
            mimar = next((f for f in fs if f.lower().endswith(".dwg")), None) or \
                next((f for f in fs if f.lower().endswith(".dxf") and f != leica), None)
            if leica and mimar:
                r = tek_is(os.path.join(yol, leica), os.path.join(yol, mimar), os.path.join(yol, "dogrulama"))
                sonuc.append((d, r)); print(f"{d:30} örtüşme %{r['alan']['ortusme_yuzde']:5}  sapma {r['hausdorff_mm']:5} mm  {'GEÇTİ' if r['gecti'] else 'KALDI'}")
        print(f"\n{sum(r['gecti'] for _, r in sonuc)}/{len(sonuc)} iş mimarla uyumlu")
        return
    r = tek_is(argv[0], argv[1], argv[2] if len(argv) > 2 else "cikti/dogrulama")
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
