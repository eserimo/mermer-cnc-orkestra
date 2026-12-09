"""Kullanım:
  python -m mermer.cli dxf  <mimar.dxf>  [--plaka 3400x2000] [--adet 6]
  python -m mermer.cli spec <is.json>
"""
from __future__ import annotations
import argparse, csv, json, os
from .dxf_import import import_dxf
from .generator import generate
from .nesting import nest, Slab
from .cnc import export_dxf, export_gcode
from .report import write_report


def stok_olustur(arg_plaka, adet, artiklar=()):
    w, h = map(float, arg_plaka.lower().split("x"))
    return [Slab(f"P{i + 1}", w, h) for i in range(adet)] + [Slab(a["id"], a["w"], a["h"], artik=True) for a in artiklar]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mod", choices=["dxf", "spec"])
    ap.add_argument("girdi")
    ap.add_argument("--plaka", default="3400x2000")
    ap.add_argument("--adet", type=int, default=10)
    ap.add_argument("--kerf", type=float, default=4)
    ap.add_argument("--trim", type=float, default=15)
    ap.add_argument("--cikti", default="cikti")
    a = ap.parse_args()
    os.makedirs(a.cikti, exist_ok=True)
    uyarilar, artiklar, kusurlar = [], [], {}
    if a.mod == "dxf":
        parts = import_dxf(a.girdi)
        baslik = os.path.splitext(os.path.basename(a.girdi))[0]
        kaynak = f"Kaynak: mimar çizimi {os.path.basename(a.girdi)} · plaka {a.plaka} · testere payı {a.kerf} mm"
    else:
        spec = json.load(open(a.girdi))
        parts, uyarilar = generate(spec)
        baslik = spec.get("proje", "İş")
        st = spec.get("stok", {})
        a.plaka = st.get("plaka", a.plaka); artiklar = st.get("artiklar", []); kusurlar = st.get("kusurlar", {})
        kaynak = f"Kaynak: ölçü spesifikasyonu · {spec.get('malzeme', {}).get('ad', '')} · plaka {a.plaka}"
    stok = stok_olustur(a.plaka, a.adet, artiklar)
    for s in stok:
        s.kusurlar = [tuple(k) for k in kusurlar.get(s.id, [])]
    layouts = nest(parts, stok, a.kerf, a.trim)
    for l in layouts:
        export_dxf(l, f"{a.cikti}/plaka_{l.slab.id}.dxf")
        export_gcode(l, f"{a.cikti}/plaka_{l.slab.id}.nc")
    with open(f"{a.cikti}/kesim_listesi.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["kod", "tip", "en_mm", "boy_mm", "kalinlik", "bosluk", "m2", "plaka", "x", "y", "dondur"])
        yer = {pl.part.id: (l.slab.id, pl) for l in layouts for pl in l.placements}
        for p in parts:
            s, pl = yer[p.id]
            w.writerow([p.id, p.tip, f"{p.w:.1f}", f"{p.h:.1f}", p.kalinlik, len(p.cutouts), f"{p.alan_m2:.3f}", s, f"{pl.x:.0f}", f"{pl.y:.0f}", int(pl.rot)])
    write_report(f"{a.cikti}/rapor.html", baslik, parts, layouts, uyarilar, kaynak)
    net = sum(p.alan_m2 for p in parts); brut = sum(l.slab.w * l.slab.h / 1e6 for l in layouts)
    print(f"{len(parts)} parça -> {len(layouts)} plaka, verim %{net / brut * 100:.1f}")
    for l in layouts:
        print(f"  {l.slab.id}: {len(l.placements)} parça, %{l.verim * 100:.1f}, artık: {[f'{r[2]:.0f}x{r[3]:.0f}' for r in l.artiklar()]}")
    for u in uyarilar:
        print("  UYARI:", u)


if __name__ == "__main__":
    main()
