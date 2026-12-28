// Eviye ve ocak: "+ Eviye" → çizimde istenen yere bırak → ölçüyü seç → sürükleyip düzelt. Yer nota 'kenar 2-5 soldan 1160 ortası' diye yazılır.
// Kesim ölçüsü tahmin edilmez: seçilene kadar yer kesik çizgiyle durur ve eksik sayılır. Uzunluklar mm.
const BS_OLCU = {eviye: [[760, 440, 15], [840, 480, 17.5], [710, 390, 17.5]], ocak: [[560, 490, 5], [564, 494, 5]]};
const BS_TASLAK = {eviye: [600, 400], ocak: [560, 490]};      // ölçü seçilmeden farenin altında görünen kutu
const BS_KENAR = 40;                                          // motorun kuralı: kesim taş kenarına en az 40 mm
const bsMi = t => t === "eviye" || t === "ocak";
const bsOnler = () => IS.d.kenarlar.filter(e => e.on && e.sec && !e.basamak);
const bsBoy = e => Math.hypot(e.sag[0] - e.sol[0], e.sag[1] - e.sol[1]);
const bsMm = ([x, y]) => { const {s, W, h} = IS.kadraj; return [(x - W / 2) / s + IS.gor.x, (h / 2 - y) / s + IS.gor.y] };
const bsOrta = l => { const x = l.map(p => p[0]), y = l.map(p => p[1]); return [(Math.min(...x) + Math.max(...x)) / 2, (Math.min(...y) + Math.max(...y)) / 2] };
const bsYon = e => { const L = bsBoy(e) || 1, d = [(e.sag[0] - e.sol[0]) / L, (e.sag[1] - e.sol[1]) / L], k = Math.hypot(e.b[0] - e.a[0], e.b[1] - e.a[1]) || 1; return {d, n: [-(e.b[1] - e.a[1]) / k, (e.b[0] - e.a[0]) / k]} };      // d: soldan sağa, n: önden arkaya
// Bir noktanın önündeki kenar: dik izi kenarın kendi parçasına düşen en yakın ön kenar. 'Soldan' ölçüsünün uzatılmış çizgisine (sol–sag)
// bakılmaz: o çizgi kademeli tezgahta öbür kenarın önünden de geçer ve kesim yanlış kenara bağlanır.
function bsOnKenar(m) {
  let en = null, u = 1e9, yedek = null, y = 1e9;
  bsOnler().forEach(e => {
    const L = Math.hypot(e.b[0] - e.a[0], e.b[1] - e.a[1]) || 1, d = [(e.b[0] - e.a[0]) / L, (e.b[1] - e.a[1]) / L], t = (m[0] - e.a[0]) * d[0] + (m[1] - e.a[1]) * d[1], ic = (m[1] - e.a[1]) * d[0] - (m[0] - e.a[0]) * d[1];
    if (t >= 0 && t <= L && ic > -150 && Math.abs(ic) < u) { u = Math.abs(ic); en = e }
    const v = isUzak(m, e.a, e.b); if (v < y) { y = v; yedek = e }
  });
  return u <= 1000 ? en : y <= 1000 ? yedek : null
}
const bsIz = (e, p) => { const {d} = bsYon(e); return (p[0] - e.sol[0]) * d[0] + (p[1] - e.sol[1]) * d[1] };

// ── kesimin çizimdeki yeri (motorla aynı kural: 'önden' yazılmışsa o; yoksa ocak ve üstten eviye ortada, öbürü önden en çok 105 mm) ──
function bsKutu(tur, e, x, v, yon) {
  const ek = bsYon(e), {d, n} = yon || ek, [w, h] = v.w > 0 && v.h > 0 ? [v.w, v.h] : BS_TASLAK[tur], p = [e.sol[0] + ek.d[0] * x, e.sol[1] + ek.d[1] * x], ic = [p[0] + ek.n[0] * 50, p[1] + ek.n[1] * 50];
  const tas = IS.d.kontur.find(k => isIcinde(ic, k)); if (!tas) return null;
  let on = -1e9, arka = 1e9;
  tas.forEach((a, i) => {
    const b = tas[(i + 1) % tas.length], u = [b[0] - a[0], b[1] - a[1]], c = n[0] * u[1] - n[1] * u[0]; if (Math.abs(c) < 1e-9) return;
    const t = ((a[0] - ic[0]) * u[1] - (a[1] - ic[1]) * u[0]) / c, s = ((a[0] - ic[0]) * n[1] - (a[1] - ic[1]) * n[0]) / c; if (s < 0 || s > 1) return;
    if (t <= 0) on = Math.max(on, t); else arka = Math.min(arka, t)
  });
  if (on < -450) on = -50 - (e.pay || 0);                      // köşe: kenarın hizasında taş bitmiyor; dolabın önü bu kenarın uzantısıdır
  else if (!yon) {                                            // kesim, tam önündeki kenara paraleldir; ölçü başka kenardan verilmiş olsa da
    const c = [ic[0] + n[0] * on, ic[1] + n[1] * on], o = bsOnler().find(k => k !== e && isUzak(c, k.a, k.b) < 2 && bsYon(k).d[0] * d[0] + bsYon(k).d[1] * d[1] > Math.cos(Math.PI / 18));
    if (o && isUzak(c, e.a, e.b) >= 2) return bsKutu(tur, e, x, v, bsYon(o))
  }
  const orta = (arka - on - h) / 2, onden = v.onden ?? (tur === "ocak" || v.montaj === "ustten" ? orta : Math.min(orta, 105)), bas = on + onden;
  const yol = [[-w / 2, bas], [w / 2, bas], [w / 2, bas + h], [-w / 2, bas + h]].map(([a, b]) => [ic[0] + d[0] * a + n[0] * b, ic[1] + d[1] * a + n[1] * b]);
  return {yol, tas, onden, on: [ic[0] + n[0] * on, ic[1] + n[1] * on]}
}
// Kesimin dört yanından ve merkezinden, taşın bitmiş kenarına kadar olan uzunluklar (mm). Merkez hizasında ölçülür.
const BS_YAN = [["sol", "Sol"], ["sag", "Sağ"], ["on", "Ön"], ["arka", "Arka"]];
function bsMesafe(k) {
  const [p0, p1, , p3] = k.yol, w = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]), h = Math.hypot(p3[0] - p0[0], p3[1] - p0[1]), d = [(p1[0] - p0[0]) / w, (p1[1] - p0[1]) / w], n = [(p3[0] - p0[0]) / h, (p3[1] - p0[1]) / h], c = [(p1[0] + p3[0]) / 2, (p1[1] + p3[1]) / 2];
  const isin = v => k.tas.reduce((en, a, i) => {
    const b = k.tas[(i + 1) % k.tas.length], u = [b[0] - a[0], b[1] - a[1]], z = v[0] * u[1] - v[1] * u[0]; if (Math.abs(z) < 1e-9) return en;
    const t = ((a[0] - c[0]) * u[1] - (a[1] - c[1]) * u[0]) / z, s = ((a[0] - c[0]) * v[1] - (a[1] - c[1]) * v[0]) / z; return t > 0 && s >= 0 && s <= 1 ? Math.min(en, t) : en }, 1e9);
  const yan = (v, yari, uz = isin(v)) => ({kenardan: uz - yari, merkezden: uz, p: [c[0] + v[0] * yari, c[1] + v[1] * yari], q: [c[0] + v[0] * uz, c[1] + v[1] * uz]});
  return {sol: yan([-d[0], -d[1]], w / 2), sag: yan(d, w / 2), on: yan([-n[0], -n[1]], h / 2, k.onden + h / 2), arka: yan(n, h / 2)}      // ön: köşede taş kenarı yoktur, 'önden' ölçüsü geçerlidir
}
function bsMesafeCiz(m) {
  const kes = [...IS.d.kesimler, ...IS.d.bekleyen].map(k => k.yol.map(q => P(...q)));
  return BS_YAN.map(([y]) => {
    const {kenardan, p, q} = m[y]; if (!(kenardan > 0) || kenardan > 1e8) return "";
    const a = P(...p), b = P(...q), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], yazi = isKisa(kenardan), sigar = L > Math.abs(d[0]) * (yazi.length * 7 + 8) + Math.abs(d[1]) * 16;
    const yer = [.5, .35, .65, .2, .8].map(t => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]), z = yer.find(r => !kes.some(k => isIcinde(r, k))) || yer[0], t = sigar ? z : [yer[0][0] + Math.abs(d[1]) * 22, yer[0][1] - Math.abs(d[0]) * 14];      // dar aralıkta yazı çizginin yanına çıkar
    return `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" class="mesafe"/>${[a, b].map(r => `<path d="M${r[0] - d[1] * 5} ${r[1] + d[0] * 5}L${r[0] + d[1] * 5} ${r[1] - d[0] * 5}" class="mesafe"/>`).join("")}<text x="${t[0]}" y="${t[1]}" class="mesafeyazi">${yazi}</text>`
  }).join("")
}
const bsAcikKutu = () => { const f = IS.form, e = f && f.basit && !IS.koy && bsTam(f) && f.kenar && isKenar(f.kenar); return e && f.v.x != null ? bsKutu(f.tur, e, f.v.x, f.v) : null };
function bsSeritler() {                                       // kenar boyunun yazısı mesafe çizgilerine binmesin
  const k = bsAcikKutu(); if (!k) return [];
  return Object.values(bsMesafe(k)).filter(m => m.kenardan > 0 && m.kenardan < 1e8).map(m => { const a = P(...m.p), b = P(...m.q), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, u = [-(b[1] - a[1]) / L * 9, (b[0] - a[0]) / L * 9]; return [[a[0] + u[0], a[1] + u[1]], [b[0] + u[0], b[1] + u[1]], [b[0] - u[0], b[1] - u[1]], [a[0] - u[0], a[1] - u[1]]] })
}
function bsMesafeTablo() {
  const k = bsAcikKutu(); if (!k) return "";
  const m = bsMesafe(k), sat = (ad, a) => `<tr><th scope="row">${ad}</th>${BS_YAN.map(([y]) => `<td>${m[y][a] < 1e8 ? isKisa(m[y][a]) : "–"}</td>`).join("")}</tr>`;
  return isBolum(`Taşın kenarlarına uzaklık (${IS.birim})`, `<table class="mestab"><tr><td></td>${BS_YAN.map(([, ad]) => `<th scope="col">${ad}</th>`).join("")}</tr>${sat("Kesimden", "kenardan")}${sat("Merkezden", "merkezden")}</table><p class="mut">Taşın bitmiş kenarına kadar. Aşağıdaki "Soldan / Sağdan" ise lazer ölçüsünden alınır; aradaki fark duvar payı ve taşmadır.</p>`)
}
const bsMesafeYazi = yazi => { const f = bsFormu(yazi), e = f && bsTam(f) && f.kenar && isKenar(f.kenar), k = e && f.v.x != null && bsKutu(f.tur, e, f.v.x, f.v), m = k && bsMesafe(k); return m ? BS_YAN.map(([y, ad]) => `${ad.toLocaleLowerCase("tr")} ${isKisa(m[y].kenardan)}`).join(", ") + " " + IS.birim : "" };
function bsSigar(k, yazi) {                                   // kenara ve öbür kesimlere 40 mm'den yakın olamaz
  if (!k) return false;
  const uzak = (A, B) => Math.min(...A.flatMap(p => B.map((b, i) => isUzak(p, b, B[(i + 1) % B.length]))), ...B.flatMap(p => A.map((a, i) => isUzak(p, a, A[(i + 1) % A.length]))));
  if (!k.yol.every(p => isIcinde(p, k.tas)) || uzak(k.yol, k.tas) < BS_KENAR - .5) return false;
  const ayri = o => !o.yol.some(p => isIcinde(p, k.yol)) && !k.yol.some(p => isIcinde(p, o.yol));
  return IS.d.kesimler.every(o => o.yazi === yazi || ayri(o) && uzak(k.yol, o.yol) >= BS_KENAR - .5) && IS.d.bekleyen.every(o => o.yazi === yazi || ayri(o))
}
function bsNerede(m, w) {                                     // m (mm) noktasındaki yer: önündeki kenar ve o kenardaki ölçü
  const en = bsOnKenar(m); if (!en) return null;
  const L = bsBoy(en), adim = IS.birim === "cm" ? 10 : 5, x = Math.round(bsIz(en, m) / adim) * adim;
  return {e: en, x: Math.max(Math.min(w / 2, L / 2), Math.min(Math.max(L - w / 2, L / 2), x))}
}

let bsUyariT = 0;                                             // çizim üstündeki işin uyarısı çizimin üstünde çıkar, sayfa kaymaz
function bsUyar(m) { const ip = $("isipucu"); ip.textContent = m; ip.classList.add("dolu", "uyari"); clearTimeout(bsUyariT); bsUyariT = setTimeout(() => { bsUyariT = 0; ip.classList.remove("uyari"); if (IS.d) isUzer() }, 3000) }

// ── yerleştirme ──
function bsKoy(tur) {
  IS.sec = IS.form = null; IS.hata = ""; IS.taslak = {};
  IS.koy = {tur, adim: tur && bsOnler().length ? "yer" : "on", secim: new Set(tur ? [] : bsOnler().map(e => e.ad)), yer: null}; isCiz(); $("iscizim").scrollIntoView({block: "nearest"})      // dar ekranda çizim yukarıda kalmış olabilir
}
function bsBirak() { IS.koy = null; isCiz() }
async function bsTikla(p, k) {
  const y = IS.koy;
  if (y.adim === "on") {
    let en = k; if (!en) { let m = 24; IS.d.kenarlar.forEach(e => { if (!e.sec || e.basamak) return; const u = isUzak(p, P(...e.a), P(...e.b)); if (u < m) { m = u; en = e } }) }
    if (!en) return;
    y.secim.has(en.ad) ? y.secim.delete(en.ad) : y.secim.add(en.ad); IS.hata = ""; return isCiz()
  }
  const yer = k ? {e: k, x: Math.round(bsIz(k, [(k.a[0] + k.b[0]) / 2, (k.a[1] + k.b[1]) / 2]))} : bsNerede(bsMm(p), BS_TASLAK[y.tur][0]);
  if (!yer) return bsUyar("Tezgahın üstünde bir yere tıklayın");
  if (!bsSigar(bsKutu(y.tur, yer.e, yer.x, {}))) return bsUyar("Buraya sığmıyor: kenara ya da başka bir kesime çok yakın");
  IS.koy = null; IS.hata = "";
  IS.form = {basit: true, tur: y.tur, kenar: yer.e.ad, yazi: null, eski: null, v: {w: null, h: null, r: null, montaj: null, onden: null, x: yer.x}, tasindi: true};
  isCiz(); return bsKaydet()
}
async function bsDevam() {
  const y = IS.koy; if (!y.secim.size) return;
  if (await isGonder({is: "uclar", secim: Object.fromEntries(IS.d.kenarlar.filter(e => e.sec && !e.basamak && (e.on || e.uc || y.secim.has(e.ad))).map(e => [e.ad, y.secim.has(e.ad)]))}) && IS.koy === y) { if (y.tur) y.adim = "yer"; else IS.koy = null; isCiz() }
}

// ── var olanı aç, taşı, kaydet ──
function bsFormu(yazi) {
  const o = IS.d.ogeler.find(x => x.yazi === yazi && bsMi(x.tur)); if (!o) return null;
  const c = [...IS.d.kesimler, ...IS.d.bekleyen].find(k => k.yazi === yazi), m = c && bsOrta(c.yol); let e = o.kenar && isKenar(o.kenar), x = null; const duvar = !!e && !e.on;
  if ((!e || duvar) && m) e = c.on_kenar && isKenar(c.on_kenar) || bsOnKenar(m);      // ön kenarı motor söyler: yarımadada iki yan da açıktır, tahmin edilmez
  if (e && o.kenar && !duvar && o.bas != null) { const L = bsBoy(e), t = o.bas + (o.dolap || 0) / 2; x = (o.yan === "soldan" ? t : L - t) + (o.kay || 0) }
  else if (e && m) x = bsIz(e, m);
  return {basit: true, tur: o.tur, kenar: e ? e.ad : null, yazi, eski: o, montajsiz: !!o.w && !o.montaj, tasindi: duvar && x != null, v: {w: o.w || null, h: o.h || null, r: o.r ?? null, montaj: o.montaj || null, onden: o.onden ?? null, x: x == null ? null : Math.round(x)}}
}
function bsAc(yazi) { const f = bsFormu(yazi); if (!f) return; IS.koy = null; IS.sec = null; IS.hata = ""; IS.taslak = {}; IS.form = f; isCiz() }
const bsTam = f => f.v.w > 0 && f.v.h > 0 && (f.tur === "ocak" || !!f.v.montaj || f.montajsiz);
// Ölçü seçildi ama kaydedilemiyor (alttan / üstten seçilmedi ya da en-boydan biri yok): kart sessizce kapanıp ölçü silinmesin
const bsYarim = f => !!f && !!f.basit && !bsTam(f) && (f.v.w > 0 || f.v.h > 0);
const bsNeEksik = f => f.v.w > 0 && f.v.h > 0 ? 'Seçtiğiniz ölçü silinmesin: önce "Alttan" ya da "Üstten"i seçin' : "Ölçünün hem enini hem boyunu yazın";
function bsEskidi() { const f = IS.form; if (f && f.basit && f.yazi != null && IS.d && !IS.d.ogeler.some(o => o.yazi === f.yazi)) { IS.form = null; isCiz() } }      // satırı notta elle değiştirildi
let bsSira = Promise.resolve();                               // art arda değişiklikler bir öncekinin yazdığı satırı değiştirir
const bsKaydet = () => { const f = IS.form; return bsSira = bsSira.then(() => bsYaz(f)).catch(e => isUyar(e.message)) };
async function bsYaz(f) {
  const v = f.v, t = f.eski, o = {tur: f.tur, kenar: f.kenar, montaj: v.montaj, onden: v.onden, ...(bsTam(f) ? {w: v.w, h: v.h, r: v.r} : {})};
  if (t && !f.tasindi) Object.assign(o, t.yer ? {yer: t.yer, kenar: null} : {yan: t.yan, bas: t.bas, dolap: t.dolap, kay: t.kay});      // yalnız ölçü değişti: kağıttaki yer yazısı kalsın
  else if (v.x != null) Object.assign(o, {yan: "soldan", bas: Math.round(v.x), dolap: null});
  else if (f.yer) { if (!bsTam(f)) return false; Object.assign(o, {yer: f.yer, kenar: null}) }
  const once = new Set(IS.d.ogeler.map(x => x.yazi));
  if (!await isGonder(f.yazi != null ? {is: "degistir", yazi: f.yazi, oge: o} : {is: "ekle", oge: o})) return false;
  const yeni = IS.d.ogeler.find(x => x.tur === f.tur && !once.has(x.yazi)); if (yeni) f.yazi = yeni.yazi;
  const y = bsFormu(f.yazi); if (y) { f.eski = y.eski; f.kenar = y.kenar || f.kenar; f.tasindi = false; if (v.x == null) v.x = y.v.x }
  if (IS.form === f) isCiz(); return true
}
async function bsAlan(a, n) {
  const f = IS.form, v = f.v, L = f.kenar && isKenar(f.kenar) ? bsBoy(isKenar(f.kenar)) : 0; delete IS.taslak["b:" + a];
  if (n == null && a === "onden") { v.onden = null; isForm(); isHayalet(); return f.yazi != null || bsTam(f) ? bsKaydet() : undefined }      // boş: yer kurala döner
  if (n == null && (a === "r" || !bsTam(f) && a !== "sol" && a !== "sag")) { v[a] = null; isForm(); return a === "r" && bsTam(f) ? bsKaydet() : undefined }
  if (n == null || n < 0 || !n && a !== "r" && a !== "onden" && a !== "sol" && a !== "sag") { isForm(); return isUyar("Ölçüyü yazın") }
  if (a === "sol" || a === "sag") {
    const x = a === "sol" ? n : L - n; if (x < 0 || x > L) { isForm(); return isUyar(`Bu kenar ${isBirimli(L)}; ölçü daha kısa olmalı`) }
    v.x = x; f.tasindi = true
  } else { v[a] = n; if (a !== "r" && a !== "onden" && !(v.w > 0 && v.h > 0)) return isForm() }
  isForm(); isHayalet(); if (f.yazi != null || bsTam(f)) return bsKaydet()
}
function bsYap(a) {
  const f = IS.form;
  switch (a.y) {
    case "bs-koy": return bsKoy(a.tur);
    case "bs-vaz": return bsBirak();
    case "bs-devam": return bsDevam();
    case "bs-olcu": Object.assign(f.v, {w: a.o[0], h: a.o[1], r: a.o[2]}); IS.taslak = {}; break;
    case "bs-montaj": f.v.montaj = a.v; break;
    case "bs-sonra": Object.assign(f.v, {w: null, h: null, r: null, montaj: null}); IS.taslak = {}; IS.form = null; IS.hata = ""; return isCiz();
    case "bs-kapat": if (bsYarim(f)) return isUyar(bsNeEksik(f)); IS.form = null; IS.hata = ""; return isCiz();
    case "bs-sil": IS.form = null; return f.yazi != null ? bsSira = bsSira.then(() => isGonder({is: "sil", yazi: f.yazi})) : isCiz();
    case "bs-kagit": return isDuzelt(f.yazi, true)
  }
  IS.hata = ""; isForm(); isHayalet(); if (bsTam(f) || f.yazi != null && f.tur === "ocak") return bsKaydet()
}

// ── sağdaki kart ──
function bsKoyKart() {
  const y = IS.koy, ad = AD[y.tur];
  return `<div class="isbas"><div><b>${ad ? ad + " ekle" : "Odaya bakan kenarlar"}</b><small>${!ad ? "Çizimde seçin" : y.adim === "on" ? "Önce tezgahın önü" : "Yerini seçin"}</small></div>${isDug({y: "bs-vaz"}, "Vazgeç")}</div>` + (y.adim === "on"
    ? `<p>${ad ? "Odaya bakan kenar bulunamadı. " : ""}Çizimde <b>önünde durulan ve açıkta kalan bütün kenarlara</b> tıklayın.</p><p class="mut">Seçilen: ${y.secim.size ? [...y.secim].map(esc).join(", ") : "yok"}. Seçmediğiniz kenarlar duvara dayanıyor sayılır.</p><div class="ekle">${isDug({y: "bs-devam"}, "Devam", false, `data-ana="1" ${y.secim.size ? "" : "disabled"}`)}</div>`
    : `<p>Çizimde ${ad.toLocaleLowerCase("tr")} nereye gelecekse oraya tıklayın. Yeri sonra sürükleyerek ya da ölçü yazarak düzeltebilirsiniz.</p>`)
}
function bsKart() {
  const f = IS.form, v = f.v, ev = f.tur === "eviye", e = f.kenar && isKenar(f.kenar), L = e ? bsBoy(e) : 0, ad = AD[f.tur], o = [];
  const al = (a, yazi, mm, not, ornek) => isAlan("b:" + a, yazi, mm, {not, ornek}), kural = e && v.x != null && bsKutu(f.tur, e, v.x, {...v, onden: null});
  o.push(`<div class="isbas"><div><b>${ad}</b><small>Değişiklikler kendiliğinden kaydedilir</small></div>${isDug({y: "bs-kapat"}, "Tamam", false, 'data-ana="1"')}</div>`);
  if (!bsTam(f)) o.push(`<div class="eksik"><p>${v.w > 0 && v.h > 0 ? "<b>Alttan mı, üstten mi?</b> Seçilmeden kesim açılmaz." : `<b>${ad} kaç ölçü?</b> Seçilmeden kesim açılmaz. Modelin kağıdındaki kesim ölçüsüyle aynı olmalı.`}</p>${bsYarim(f) ? isDug({y: "bs-sonra"}, "Ölçüyü sonra seçeceğim") : ""}</div>`);
  else if (e && v.x != null && !bsSigar(bsKutu(f.tur, e, v.x, v), f.yazi)) o.push(`<div class="sorun kritik">Bu ölçü buraya sığmıyor: kenara ya da başka bir kesime ${isBirimli(BS_KENAR)}'den yakın. Taşıyın ya da ölçüyü küçültün.</div>`);
  else if (!e) { const h = IS.d.hatalar.find(h => h.startsWith(ad)); if (h) o.push(`<div class="sorun kritik">${esc(h)}</div>`) }      // kesim açılamadı: çizimde yeri yok, nedeni kartta dursun
  o.push(isBolum("Kesim ölçüsü", isSeg("Hazır ölçüler", BS_OLCU[f.tur].map(k => isDug({y: "bs-olcu", o: k}, `${isYaz(k[0])} × ${isYaz(k[1])}`, v.w === k[0] && v.h === k[1]))) + al("w", "En", v.w, "sağdan sola") + al("h", "Boy", v.h, "önden arkaya") +
    (ev ? isSeg("Montaj", [["alttan", "Alttan takılır"], ["ustten", "Üstten oturur"]].map(([d, y]) => isDug({y: "bs-montaj", v: d}, y, v.montaj === d))) : "")));
  o.push(bsMesafeTablo());
  const kagit = f.yazi == null ? "" : `<div class="ekle">${isDug({y: "bs-kagit"}, IS.d.yerler.length ? "Dolaba ya da lazer noktasına göre yaz" : "Dolaba göre yaz")}</div>`;
  if (e && v.x != null) o.push(isBolum("Yeri", `<p class="mut">Çizimde sürükleyin ya da ${ad.toLocaleLowerCase("tr")} ortasına kadar olan ölçüyü yazın.</p>` + al("sol", "Soldan", v.x) + al("sag", "Sağdan", Math.round(L - v.x)) +
    al("onden", "Önden", v.onden, `taşın ${e.ad} kenarından kesime${kural && bsTam(f) ? `; boşsa ${isBirimli(kural.onden)}` : ""}`, kural && bsTam(f) ? isYaz(Math.round(kural.onden)) : "") + kagit));
  else if (kagit) o.push(isBolum("Yeri", al("onden", "Önden", v.onden, "taşın ön kenarından kesime; boşsa uygulama yerleştirir") + kagit));
  o.push(isGizli("Diğer", isAlan("b:r", "Köşe yarıçapı", v.r, {ornek: isYaz(10)})));
  o.push(`<div class="ekle">${isDug({y: "bs-sil"}, (ev ? "Eviyeyi" : "Ocağı") + " sil")}</div>`);
  return o.join("")
}

function bsCubuk() {                                         // dar ekranda kart çizimin altında kalır: sıradaki adım çizimin üstünde de durur
  const y = IS.koy, f = IS.form && IS.form.basit ? IS.form : null, o = [];
  if (y) { if (y.adim === "on") o.push(isDug({y: "bs-devam"}, "Devam", false, `data-ana="1" ${y.secim.size ? "" : "disabled"}`)); o.push(isDug({y: "bs-vaz"}, "Vazgeç")) }
  else if (f && !(f.v.w > 0 && f.v.h > 0)) o.push(`<span>${AD[f.tur]} ölçüsü (${IS.birim}):</span>`, ...BS_OLCU[f.tur].map(k => isDug({y: "bs-olcu", o: k}, `${isYaz(k[0])} × ${isYaz(k[1])}`)));
  else if (f && !bsTam(f)) o.push("<span>Montaj:</span>", isDug({y: "bs-montaj", v: "alttan"}, "Alttan"), isDug({y: "bs-montaj", v: "ustten"}, "Üstten"));
  else if (f) o.push(isDug({y: "bs-kapat"}, "Tamam", false, 'data-ana="1"'), isDug({y: "bs-sil"}, "Sil"));
  $("bscubuk").innerHTML = o.join("")
}

// ── çizimdeki taslak ve ölçüler ──
function bsHayalet() {
  const g = $("ishayalet"), y = IS.koy, f = IS.form; if (!g) return; g.innerHTML = "";
  const tur = y ? y.tur : f.tur, e = y ? y.yer && y.yer.e : f.kenar && isKenar(f.kenar), x = y ? y.yer && y.yer.x : f.v.x, v = y ? {} : f.v; if (!e || x == null) return;
  const k = bsKutu(tur, e, x, v), cizili = !y && f.yazi != null && !(IS.tasi && IS.tasi.basladi) && [...IS.d.kesimler, ...IS.d.bekleyen].some(o => o.yazi === f.yazi), o = [];
  if (k && !cizili) { const [cx, cy] = isOrta(k.yol); o.push(`<polygon points="${k.yol.map(q => P(...q).map(t => t.toFixed(1)).join(",")).join(" ")}" class="koyulan${bsSigar(k, f && f.yazi) ? "" : " olmaz"}"/><text x="${cx}" y="${cy - 14}" class="kes-ad">${AD[tur].toLocaleUpperCase("tr")}</text>`) }
  const {d} = bsYon(e), n = isDis(e), kay = 32 + isTasan(e, n), L = bsBoy(e), q = t => { const p = P(e.sol[0] + d[0] * t, e.sol[1] + d[1] * t); return [p[0] + n[0] * kay, p[1] + n[1] * kay] }, A = q(0), B = q(x), C = q(L);
  const cz = (a, b, yazi) => { const aci = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, don = aci > 90 ? aci - 180 : aci < -89.9 ? aci + 180 : aci, m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; o.push(`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" class="olcu"/>` + (Math.hypot(b[0] - a[0], b[1] - a[1]) > 34 ? `<text x="${m[0]}" y="${m[1]}" class="olcuyazi" transform="rotate(${don.toFixed(1)} ${m[0]} ${m[1]})">${yazi}</text>` : "")) };
  cz(A, B, isKisa(x)); cz(B, C, isKisa(L - x));
  if (k) { const [cx, cy] = isOrta(k.yol); o.push(`<line x1="${cx}" y1="${cy}" x2="${B[0]}" y2="${B[1]}" class="merkezhat"/>${cizili ? "" : isMerkez(cx, cy)}`) }      // dıştaki ölçü merkeze kadardır
  if (k && !y && bsTam(f)) o.push(bsMesafeCiz(bsMesafe(k)));
  [A, B, C].forEach(t => o.push(`<circle cx="${t[0]}" cy="${t[1]}" r="3" class="olcuuc"/>`));
  g.innerHTML = o.join("")
}
function bsUzer() {                                           // yerleştirirken fare hareketi
  const y = IS.koy, kap = $("iscizim"), ip = bsUyariT ? {} : $("isipucu"); if (!bsUyariT) ip.classList.add("dolu");
  kap.querySelectorAll(".uzer").forEach(x => x.classList.remove("uzer"));
  if (y.adim === "on") {
    ip.textContent = "Odaya bakan ve açıkta kalan bütün kenarlara tıklayın, sonra Devam"; const v = IS.fare && isBul(isYer(IS.fare)), k = v && v.kenar && isBulunan(v); if (k) k.classList.add("uzer"); return
  }
  if (IS.fare) y.yer = bsNerede(bsMm(isYer(IS.fare)), BS_TASLAK[y.tur][0]);
  ip.textContent = `${AD[y.tur]} nereye? Tıklayıp bırakın (Esc: vazgeç)`; bsHayalet()
}

// ── sürükleme ──
function bsTut(ev) {                                          // true: bu basış kesimi tutuyor, çizimi kaydırmıyor
  if (IS.koy || ev.button || IS.form && IS.form.kirli) return false;
  const v = isBul(isYer(ev)); if (!v || v.oge == null || bsYarim(IS.form) && IS.form.yazi !== v.oge) return false;
  const f = IS.form && IS.form.basit && IS.form.yazi === v.oge ? IS.form : bsFormu(v.oge); if (!f || !f.kenar || f.v.x == null) return false;
  IS.tasi = {f, p: isYer(ev), x: f.v.x, kenar: f.kenar, basladi: false}; return true
}
function bsTasi(ev) {
  const t = IS.tasi, p = isYer(ev), f = t.f;
  if (!t.basladi) {
    if (Math.hypot(p[0] - t.p[0], p[1] - t.p[1]) < 5) return;
    t.basladi = IS.kaydi = true; $("iscizim").setPointerCapture(ev.pointerId); IS.sec = null; IS.hata = ""; IS.form = f; $("iscizim").classList.add("tasiniyor"); isCiz();
    const k = bsKutu(f.tur, isKenar(f.kenar), t.x, f.v), o = k ? bsOrta(k.yol) : bsMm(t.p), b = bsMm(t.p); t.pay = [o[0] - b[0], o[1] - b[1]]            // tuttuğu yerden sürüklesin, ortasına sıçramasın
  }
  const m = bsMm(p), r = bsNerede([m[0] + t.pay[0], m[1] + t.pay[1]], f.v.w || BS_TASLAK[f.tur][0]); if (!r) return;
  f.kenar = r.e.ad; f.v.x = r.x; const L = bsBoy(r.e); bsHayalet();
  $("isipucu").textContent = `Soldan ${isBirimli(f.v.x)}, sağdan ${isBirimli(L - f.v.x)}`
}
function bsBitir(iptal) {
  const t = IS.tasi; IS.tasi = null; $("iscizim").classList.remove("tasiniyor"); if (!t || !t.basladi) return;
  const f = t.f, sigar = bsSigar(bsKutu(f.tur, isKenar(f.kenar), f.v.x, f.v), f.yazi);
  if (iptal || !sigar || f.v.x === t.x && f.kenar === t.kenar) { f.v.x = t.x; f.kenar = t.kenar; isCiz(); if (!iptal && !sigar) bsUyar("Oraya sığmıyor, eski yerine döndü"); return }
  f.tasindi = true; isForm(); bsHayalet(); return bsKaydet()
}
addEventListener("keydown", ev => { if (ev.key !== "Escape") return; if (IS.tasi) bsBitir(true); else if (IS.koy) bsBirak() });
$("bscubuk").addEventListener("click", ev => { const b = ev.target.closest("[data-yap]"); if (b) isYap(JSON.parse(b.dataset.yap)) });
$("bsekle").addEventListener("click", ev => { const b = ev.target.closest("[data-tur]"); if (b && IS.d && !isYarimForm()) IS.koy && IS.koy.tur === b.dataset.tur ? bsBirak() : bsKoy(b.dataset.tur) });
