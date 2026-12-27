"""Ekrandaki yerleştirme (app/bosluk.js) motorla aynı yeri göstermeli. node kurulu değilse atlanır."""
import glob, json, math, os, shutil, subprocess
import pytest
from mermer import isaret as I, leica

DOSYALAR = [f for f in sorted(glob.glob("examples/**/*2d*.dxf", recursive=True)) if leica.ham_leica_mi(f)]
UCLAR = {"esma_ana_tezgah_2d.dxf": "alın kenarları: 1-2, 6-1"}         # ön kenarı ölçüden bulunamayan tek örnek
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node kurulu değil")
SAHNE = """
const fs = require("fs"), vm = require("vm");
const bos = new Proxy(function () {}, {get: (t, k) => k === Symbol.toPrimitive ? () => "" : k === Symbol.iterator ? [][Symbol.iterator] : bos, apply: () => bos, set: () => true});
const yazi = m => { global.uyari.push(m) }; global.uyari = [];
Object.assign(global, {$: () => bos, document: bos, localStorage: bos, addEventListener: () => {}, esc: String, api: null, bos});
const g = JSON.parse(fs.readFileSync(0, "utf8"));
vm.runInThisContext(fs.readFileSync("app/isaret.js", "utf8") + "\\n" + fs.readFileSync("app/bosluk.js", "utf8") + "\\n" + fs.readFileSync("app/adim.js", "utf8") + "\\n" + fs.readFileSync("app/kayit.js", "utf8") + "\\n" + g.kod.replace(/^/, "global.__s = (async g => {") + "})", {filename: "ekran.js"});
global.__s(g).then(s => console.log(JSON.stringify(s)));
"""


def ekran(kod, **veri):
    r = subprocess.run(["node", "-e", SAHNE], input=json.dumps({"kod": kod, **veri}), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


@pytest.mark.parametrize("yol", DOSYALAR)
def test_tiklanan_yerin_onundeki_kenar(yol):
    """Tezgahın her yerinde: kutu, dik izi üstüne düşen en yakın ön kenara bağlanır ve ona paraleldir."""
    d = I.durum(yol, UCLAR.get(os.path.basename(yol), ""))
    s = ekran("""
      IS.d = g.d; let n = 0; const yanlis = [], p = g.d.kontur.flat(), X = p.map(q => q[0]), Y = p.map(q => q[1]);
      for (let x = Math.min(...X); x < Math.max(...X); x += 60) for (let y = Math.min(...Y); y < Math.max(...Y); y += 60) {
        if (!g.d.kontur.some(k => isIcinde([x, y], k))) continue;
        const r = bsNerede([x, y], 600), k = r && bsKutu("eviye", r.e, r.x, {}); if (!k || !bsSigar(k)) continue; n++;
        const on = [(k.yol[0][0] + k.yol[1][0]) / 2, (k.yol[0][1] + k.yol[1][1]) / 2], q = bsYon(r.e), ort = bsOrta(k.yol);
        // kutunun tam önünde aynı yönde bir ön kenar varsa ona paralel olmalı (iç köşede dik kenar da değer, o sayılmaz); kutu tıklanan yerin yakınında olmalı
        const en = bsOnler().map(e => [isUzak([on[0] - q.n[0] * 105, on[1] - q.n[1] * 105], e.a, e.b), e]).sort((a, b) => a[0] - b[0])[0], u = [k.yol[1][0] - k.yol[0][0], k.yol[1][1] - k.yol[0][1]], z = bsYon(en[1]).d;
        const sap = en[0] < 5 ? Math.abs(u[0] * z[1] - u[1] * z[0]) / Math.hypot(...u) : 0, uz = Math.hypot(ort[0] - x, ort[1] - y); if (sap > .002 && sap < .2 || uz > 650) yanlis.push([x, y, r.e.ad, en[1].ad, sap, uz])
      }
      return {n, yanlis}""", d=d)
    assert s["n"] > 50 and not s["yanlis"], s["yanlis"][:5]


@pytest.mark.parametrize("yol", DOSYALAR)
def test_onizleme_motorla_ayni(yol):
    """Ekranda gösterilen kutu ile motorun açtığı kesim aynı yerde."""
    uc = UCLAR.get(os.path.basename(yol), "açık uç yok"); bos, l = I.durum(yol, uc), []
    for e in [e for e in bos["kenarlar"] if e["on"] and e["sec"] and not e["basamak"]]:
        boy = math.dist(e["sol"], e["sag"])
        for oran in (.1, .25, .5, .75, .9):
            for tur, w, h, montaj in (("eviye", 500, 390, "alttan"), ("eviye", 500, 390, "ustten"), ("ocak", 560, 490, None)):
                x = round(boy * oran); oge = {"tur": tur, "kenar": e["ad"], "yan": "soldan", "bas": x, "w": w, "h": h, "r": 0, "montaj": montaj}
                d = I.durum(yol, I.uygula(yol, uc, {"is": "ekle", "oge": oge}))
                if not d["kesimler"]: continue
                l.append({"t": tur, "ad": e["ad"], "x": x, "v": {"w": w, "h": h, "montaj": montaj}, "motor": d["kesimler"][0]["yol"]})
    assert l
    for i, k in zip(l, ekran('IS.d = g.d; return g.l.map(i => { const k = bsKutu(i.t, isKenar(i.ad), i.x, i.v); return k && k.yol })', d=bos, l=l)):
        assert k and max(min(math.dist(a, b) for b in i["motor"]) for a in k) < 1.5, (i, k)


def test_yarim_olcu_ve_form_silinmez():
    """Ölçü seçilip alttan / üstten seçilmeden kart kapanmaz; yarım kalmış form '+ Eviye' ile silinmez."""
    s = ekran("""
      const f = v => ({basit: true, tur: "eviye", yazi: "x", v}); const o = {};
      o.montajsiz = bsYarim(f({w: 710, h: 390, montaj: null})); o.tek = bsYarim(f({w: 710, h: null, montaj: "alttan"})); o.tam = bsYarim(f({w: 710, h: 390, montaj: "alttan"})); o.bos = bsYarim(f({w: null, h: null, montaj: null}));
      o.ocak = bsYarim({...f({w: 560, h: 490}), tur: "ocak"});
      IS.form = {tur: "priz", kirli: true, v: {}}; o.priz = isYarimForm(); IS.form = null; o.formsuz = isYarimForm();
      IS.form = f({w: 710, h: 390, montaj: null}); bsYap({y: "bs-kapat"}); o.kapanmadi = !!IS.form && IS.form.v.w === 710; return o""")
    assert s == {"montajsiz": True, "tek": True, "tam": False, "bos": False, "ocak": False, "priz": True, "formsuz": False, "kapanmadi": True}
