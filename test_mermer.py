import json
from mermer.dxf_import import import_dxf
from mermer.generator import generate
from mermer.nesting import nest, Slab, dogrula

def test_dxf_import():
    parts = import_dxf("examples/ads_esma_hanim_ayrancilar.dxf")
    assert len(parts) == 25
    t = max(parts, key=lambda p: p.outline.area)
    assert round(t.w) == 3174 and round(t.h) == 616 and len(t.cutouts) == 2
    ev = max(t.cutouts, key=lambda c: c.area).bounds
    assert round(ev[2] - ev[0]) == 864 and round(ev[3] - ev[1]) == 503
    lays = nest(parts, [Slab(f"P{i}", 3400, 2000) for i in range(5)], 4, 15)
    assert sum(len(l.placements) for l in lays) == 25
    assert dogrula(lays, 4, 15) == []

def test_spec():
    spec = json.load(open("examples/esma_hanim_olcu.json"))
    parts, uy = generate(spec)
    ids = {p.id for p in parts}
    assert {"T2A", "T2B"} <= ids                      # 3600 mm otomatik bölündü
    assert any("ek yeri" in u for u in uy)
    for p in parts:                                    # ek yeri eviyeyi kesmemeli
        for c in p.cutouts: assert p.outline.contains(c)
    assert sum(len(p.cutouts) for p in parts) == 3
    stok = [Slab("P1", 3400, 2000, kusurlar=[(2400, 1300, 250, 180)]), Slab("P2", 3400, 2000), Slab("P3", 3400, 2000),
            Slab("ARTIK-17", 1600, 800, artik=True)]
    lays = nest(parts, stok, 4, 15)
    assert dogrula(lays, 4, 15) == []
    assert sum(not l.slab.artik for l in lays) <= 2      # kusura rağmen en fazla 2 tam plaka

def test_artik_once_kullanilir():
    from mermer.model import Part
    from shapely.geometry import box
    parts = [Part("K1", "tezgah", box(0, 0, 1200, 600))]
    lays = nest(parts, [Slab("P1", 3400, 2000), Slab("ARTIK-17", 1600, 800, artik=True)], 4, 15)
    assert [l.slab.id for l in lays] == ["ARTIK-17"]  # tam plaka açılmadı

def test_damar_kilit_dondurmez():
    spec = json.load(open("examples/esma_hanim_olcu.json")); spec["malzeme"]["damar_kilit"] = True
    parts, _ = generate(spec)
    lays = nest(parts, [Slab(f"P{i}", 3400, 2000) for i in range(6)], 4, 15)
    assert not any(pl.rot for l in lays for pl in l.placements)
