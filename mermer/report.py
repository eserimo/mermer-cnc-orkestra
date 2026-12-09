"""İş raporu: plaka yerleşimleri (SVG), kesim listesi, verim, artıklar ve 3B önizleme."""
from __future__ import annotations
import html, json
from .nesting import SlabLayout, placed_geom
from .model import Part, TEZGAH

RENKLER = {"tezgah": "#c9b79c", "alin": "#8fa9c4", "supurgelik": "#a7c4a0", "yan_panel": "#d4a5a5", "diger": "#bbb"}


def _path(poly):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in poly.exterior.coords) + "Z"


def slab_svg(lay: SlabLayout) -> str:
    s = lay.slab
    o = [f'<svg viewBox="-20 -20 {s.w + 40} {s.h + 40}" class="slab"><g transform="translate(0,{s.h}) scale(1,-1)">',
         f'<rect x="0" y="0" width="{s.w}" height="{s.h}" class="plaka"/>']
    for r in lay.artiklar():
        o.append(f'<rect x="{r[0]}" y="{r[1]}" width="{r[2]}" height="{r[3]}" class="artik"/>')
    for k in s.kusurlar:
        o.append(f'<rect x="{k[0]}" y="{k[1]}" width="{k[2]}" height="{k[3]}" class="kusur"/>')
    etiket = []
    for pl in lay.placements:
        out, cuts = placed_geom(pl)
        d = _path(out) + "".join(_path(c) for c in cuts)
        o.append(f'<path d="{d}" fill="{RENKLER.get(pl.part.tip)}" fill-rule="evenodd" class="parca"><title>{pl.part.id} '
                 f'{pl.part.w:.0f}×{pl.part.h:.0f} mm</title></path>')
        b = out.bounds; cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        fs = max(14, min(70, min(b[2] - b[0], b[3] - b[1]) * 0.6, (b[2] - b[0]) / max(4, len(pl.part.id)) * 1.4))
        dik = (b[3] - b[1]) > (b[2] - b[0]) * 2
        rot = f' transform="rotate(-90 {cx:.0f} {s.h - cy:.0f})"' if dik else ""
        etiket.append(f'<text x="{cx:.0f}" y="{s.h - cy:.0f}" font-size="{fs:.0f}"{rot}>{html.escape(pl.part.id)}</text>')
    o.append("</g>")
    o += etiket
    o.append("</svg>")
    return "".join(o)


def _3d_data(parts: list[Part]):
    """Tezgah parçalarını yan yana dizip 3B görünüm için veriye çevir."""
    out, x, y, satir_h = [], 0.0, 0.0, 0.0
    for p in sorted((p for p in parts if p.tip == TEZGAH), key=lambda p: -p.outline.area):
        if x > 0 and x + p.w > 3600:          # satır kaydır
            x, y, satir_h = 0.0, y + satir_h + 250, 0.0
        out.append({"id": p.id, "x": x, "y": y, "outline": list(p.outline.exterior.coords),
                    "cuts": [list(c.exterior.coords) for c in p.cutouts], "t": p.kalinlik})
        x += p.w + 200; satir_h = max(satir_h, p.h)
    return out


def write_report(path, baslik, parts, layouts: list[SlabLayout], uyarilar=(), kaynak=""):
    toplam_parca = sum(p.alan_m2 for p in parts)
    toplam_plaka = sum(l.slab.w * l.slab.h / 1e6 for l in layouts)
    rows = "".join(
        f"<tr><td>{p.id}</td><td>{p.tip}</td><td>{p.w:.1f}</td><td>{p.h:.1f}</td><td>{p.kalinlik:.0f}</td>"
        f"<td>{len(p.cutouts) or ''}</td><td>{p.alan_m2:.3f}</td><td>{html.escape(p.not_)}</td></tr>" for p in parts)
    slabs = "".join(
        f'<section class="kart"><h3>Plaka {l.slab.id} — {l.slab.w:.0f}×{l.slab.h:.0f} mm'
        f'{" (artık stok)" if l.slab.artik else ""}</h3><p class="meta">{len(l.placements)} parça · verim '
        f'<b>%{l.verim * 100:.1f}</b> · yeniden kullanılabilir artık: '
        f'{", ".join(f"{r[2]:.0f}×{r[3]:.0f}" for r in l.artiklar()) or "yok"}</p>{slab_svg(l)}</section>'
        for l in layouts)
    uy = "".join(f"<li>{html.escape(u)}</li>" for u in uyarilar)
    data3d = json.dumps(_3d_data(parts))
    doc = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>{html.escape(baslik)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{{--bg:#f7f5f1;--ink:#24221f;--mut:#6d675f;--line:#ddd6cc;--acc:#8a5a2b}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1d1c1a;--ink:#ece8e1;--mut:#a39c92;--line:#3a3733;--acc:#d9a46c}}}}
body{{margin:0;font:15px/1.5 system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--ink)}}
main{{max-width:1100px;margin:0 auto;padding:32px 20px 80px}}
h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:18px;margin:36px 0 12px}} h3{{font-size:15px;margin:0 0 4px}}
.mut,.meta{{color:var(--mut);font-size:13px;margin:0 0 10px}}
.kpi{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:20px 0}}
.kpi div{{border:1px solid var(--line);border-radius:10px;padding:12px 14px}}
.kpi b{{display:block;font-size:24px;font-variant-numeric:tabular-nums}} .kpi span{{color:var(--mut);font-size:12px}}
.kart{{border:1px solid var(--line);border-radius:12px;padding:14px;margin:14px 0}}
svg.slab{{width:100%;height:auto;display:block}}
.plaka{{fill:none;stroke:var(--mut);stroke-width:6}} .parca{{stroke:#3b3530;stroke-width:3}}
.artik{{fill:none;stroke:#2e8b57;stroke-width:4;stroke-dasharray:24 14}} .kusur{{fill:#d33;opacity:.5}}
svg text{{fill:#1d1b18;text-anchor:middle;dominant-baseline:central;font-weight:600}}
table{{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}} th{{color:var(--mut);font-weight:500}}
.uyari{{background:rgba(217,164,108,.15);border-left:3px solid var(--acc);padding:8px 14px;border-radius:6px}}
canvas{{width:100%;height:420px;border:1px solid var(--line);border-radius:12px;cursor:grab;touch-action:none}}
</style></head><body><main>
<h1>{html.escape(baslik)}</h1><p class="mut">{html.escape(kaynak)}</p>
<div class="kpi"><div><b>{len(parts)}</b><span>parça</span></div><div><b>{len(layouts)}</b><span>plaka</span></div>
<div><b>{toplam_parca:.2f} m²</b><span>net parça alanı</span></div><div><b>{toplam_plaka:.2f} m²</b><span>kullanılan plaka</span></div>
<div><b>%{toplam_parca / toplam_plaka * 100:.1f}</b><span>toplam verim</span></div></div>
{f'<div class="uyari"><b>Kural motoru uyarıları</b><ul>{uy}</ul></div>' if uy else ''}
<h2>3B önizleme (tezgahlar)</h2><p class="mut">Sürükleyerek döndür, tekerlek ile yakınlaştır.</p><canvas id="c3"></canvas>
<h2>Plaka yerleşimi</h2><p class="mut">Giyotin yerleşim (köprü testere ile kesilebilir). Yeşil kesikli: yeniden kullanılabilir artık.</p>{slabs}
<h2>Kesim listesi</h2><table><tr><th>Kod</th><th>Tip</th><th>En (mm)</th><th>Boy (mm)</th><th>Kal.</th><th>Boşluk</th><th>m²</th><th>Not</th></tr>{rows}</table>
</main><script>
const P={data3d};
const cv=document.getElementById('c3'),cx=cv.getContext('2d');let yaw=-0.6,pitch=0.75,zoom=1;
function draw(){{const r=devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;cv.width=W*r;cv.height=H*r;cx.setTransform(r,0,0,r,0,0);
 cx.clearRect(0,0,W,H);if(!P.length)return;let mx=0,my=0;P.forEach(p=>p.outline.forEach(([x,y])=>{{mx=Math.max(mx,x+p.x);my=Math.max(my,y+p.y)}}));
 const s=zoom*Math.min(W/(mx*1.15),H/(my*1.15)),cxm=mx/2,cym=my/2;
 const pr=(x,y,z)=>{{const X=x-cxm,Y=y-cym,c=Math.cos(yaw),si=Math.sin(yaw);const x1=X*c-Y*si,y1=X*si+Y*c;
  const cp=Math.cos(pitch),sp=Math.sin(pitch);return [W/2+x1*s,H/2+(y1*cp-z*sp)*s,y1*sp+z*cp]}};
 const faces=[];const dark=matchMedia('(prefers-color-scheme:dark)').matches;
 P.forEach(p=>{{const T=p.t*3;const rings=[p.outline,...p.cuts];
  rings.forEach((ring,ri)=>{{for(let i=0;i<ring.length-1;i++){{const [a,b]=[ring[i],ring[i+1]];
   const q=[pr(a[0]+p.x,a[1]+p.y,0),pr(b[0]+p.x,b[1]+p.y,0),pr(b[0]+p.x,b[1]+p.y,T),pr(a[0]+p.x,a[1]+p.y,T)];
   faces.push({{q,d:q.reduce((s,v)=>s+v[2],0)/4,c:ri?'#8d7f6c':'#a8977f'}})}}}});
  faces.push({{top:rings.map(r=>r.map(([x,y])=>pr(x+p.x,y+p.y,T))),d:-1e9,id:p.id}})}});
 faces.sort((a,b)=>b.d-a.d);
 faces.filter(f=>!f.top).forEach(f=>{{cx.beginPath();f.q.forEach((v,i)=>i?cx.lineTo(v[0],v[1]):cx.moveTo(v[0],v[1]));cx.closePath();cx.fillStyle=f.c;cx.fill();cx.strokeStyle='#5a4f42';cx.lineWidth=.5;cx.stroke()}});
 faces.filter(f=>f.top).forEach(f=>{{cx.beginPath();f.top.forEach(r=>r.forEach((v,i)=>i?cx.lineTo(v[0],v[1]):cx.moveTo(v[0],v[1])));
  const g=cx.createLinearGradient(0,0,W,H);g.addColorStop(0,'#efe9df');g.addColorStop(1,'#cfc3b0');cx.fillStyle=g;cx.fill('evenodd');cx.strokeStyle='#5a4f42';cx.lineWidth=1;cx.stroke();
  const c=f.top[0].reduce((a,v)=>[a[0]+v[0]/f.top[0].length,a[1]+v[1]/f.top[0].length],[0,0]);cx.fillStyle='#3b3530';cx.font='600 12px system-ui';cx.textAlign='center';cx.fillText(f.id,c[0],c[1])}});
}}
let drag=null;cv.onpointerdown=e=>{{drag=[e.clientX,e.clientY];cv.setPointerCapture(e.pointerId)}};
cv.onpointermove=e=>{{if(!drag)return;yaw+=(e.clientX-drag[0])*0.008;pitch=Math.max(0.05,Math.min(1.5,pitch+(e.clientY-drag[1])*0.006));drag=[e.clientX,e.clientY];draw()}};
cv.onpointerup=()=>drag=null;cv.onwheel=e=>{{e.preventDefault();zoom*=e.deltaY<0?1.1:0.9;draw()}};addEventListener('resize',draw);draw();
</script></body></html>"""
    open(path, "w").write(doc)
