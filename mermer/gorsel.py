"""Arayüzde gösterilen SVG çizimleri (plaka yerleşimi, Leica tezgah planı).
Masaüstü sunucusu (app/sunucu.py) ve bulut sunucusu (bulut/) ortak kullanır."""
from __future__ import annotations
import html
from shapely.geometry import Polygon
from .nesting import placed_geom
from .report import RENKLER, _path

PLAN_RENKLERI = ["#c9b79c", "#b9a88c", "#d6c6ab", "#a99a80", "#cdbb9f", "#bfae92"]


def plaka_svg(l, foto_href: str | None = None) -> str:
    """Plaka yerleşimi. foto_href verilirse plaka fotoğrafı altta gösterilir."""
    s = l.slab
    o = [f'<svg viewBox="-20 -20 {s.w + 40} {s.h + 40}" class="slab">']
    if foto_href:
        o.append(f'<image href="{html.escape(foto_href)}" x="0" y="0" width="{s.w}" height="{s.h}" preserveAspectRatio="none"/>')
    o.append(f'<g transform="translate(0,{s.h}) scale(1,-1)"><rect x="0" y="0" width="{s.w}" height="{s.h}" class="plaka"/>')
    for k in s.kusurlar:
        o.append(f'<rect x="{k[0]}" y="{k[1]}" width="{k[2]}" height="{k[3]}" class="kusur"/>')
    for r in l.artiklar():
        o.append(f'<rect x="{r[0]}" y="{r[1]}" width="{r[2]}" height="{r[3]}" class="artik"/>')
    et = []
    for pl in l.placements:
        out, cuts = placed_geom(pl)
        d = _path(out) + "".join(_path(c) for c in cuts)
        pid = html.escape(pl.part.id)
        o.append(f'<path d="{d}" style="--c:{RENKLER.get(pl.part.tip)}" fill-rule="evenodd" class="parca"><title>{pid} {pl.part.w:.0f}×{pl.part.h:.0f}</title></path>')
        b = out.bounds; cx, cy = (b[0] + b[2]) / 2, s.h - (b[1] + b[3]) / 2
        fs = max(14, min(70, min(b[2] - b[0], b[3] - b[1]) * 0.6, (b[2] - b[0]) / max(4, len(pl.part.id)) * 1.4))
        rot = f' transform="rotate(-90 {cx:.0f} {cy:.0f})"' if (b[3] - b[1]) > (b[2] - b[0]) * 2 else ""
        et.append(f'<text x="{cx:.0f}" y="{cy:.0f}" font-size="{fs:.0f}"{rot}>{pid}</text>')
    o.append("</g>" + "".join(et) + "</svg>")
    return "".join(o)


def tam_path(g) -> str:
    return "".join(_path(p) + "".join(_path(Polygon(r)) for r in p.interiors) for p in getattr(g, "geoms", [g]))


def plan_svg(b) -> str | None:
    """Ham Leica ölçüsünden çıkan tezgah planı (parçalar, ek yerleri, Disto nokta numaraları)."""
    L = b.leica
    if L is None or not b.parts:
        return None
    x0, y0, x1, y1 = L.kontur.bounds
    pad = 250
    parcalar = getattr(b, "plan_parcalar", [])
    o = [f'<svg viewBox="{x0 - pad} {-y1 - pad} {x1 - x0 + 2 * pad} {y1 - y0 + 2 * pad}" class="slab plan"><g transform="scale(1,-1)">']
    for i, poly in enumerate(parcalar):
        o.append(f'<path d="{tam_path(poly)}" fill-rule="evenodd" class="parca" style="--c:{PLAN_RENKLERI[i % 6]}"/>')
    o.append(f'<path d="{tam_path(L.kontur)}" fill="none" stroke="#2b2520" stroke-width="8"/>')
    for g in b.ekler:
        (a, c), (d, e) = list(g.coords)[0], list(g.coords)[-1]
        o.append(f'<line x1="{a}" y1="{c}" x2="{d}" y2="{e}" class="ek"/>')
    for (x, y) in L.noktalar:
        o.append(f'<circle cx="{x}" cy="{y}" r="14" class="nokta"/>')
    o.append("</g>")
    for (x, y), n in zip(L.noktalar, L.numaralar):
        o.append(f'<text x="{x + 22}" y="{-y - 18}" font-size="46" class="nno">{html.escape(str(n))}</text>')
    for i, poly in enumerate(parcalar):
        c = poly.representative_point(); p = b.parts[i]
        o.append(f'<text x="{c.x:.0f}" y="{-c.y:.0f}" font-size="70">{html.escape(p.id)}</text>'
                 f'<text x="{c.x:.0f}" y="{-c.y + 80:.0f}" font-size="46" class="alt">{p.w:.0f}×{p.h:.0f}</text>')
    o.append("</svg>")
    return "".join(o)
