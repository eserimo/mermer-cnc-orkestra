// Eviye ve ocak: "+ Eviye" → çizimde istenen yere bırak → ölçüyü seç → sürükleyip düzelt. Yer nota 'kenar 2-5 soldan 1160 ortası' diye yazılır.
// Kesim ölçüsü tahmin edilmez: seçilene kadar yer kesik çizgiyle durur ve eksik sayılır. Uzunluklar mm.
const BS_OLCU = {eviye: [[760, 440, 15], [840, 480, 17.5], [710, 390, 17.5]], ocak: [[560, 490, 5]]};
const BS_TASLAK = {eviye: [600, 400], ocak: [560, 490]};      // ölçü seçilmeden farenin altında görünen kutu
const BS_KENAR = 40;                                          // motorun kuralı: kesim taş kenarına en az 40 mm
const bsMi = t => t === "eviye" || t === "ocak";
const bsOnler = () => IS.d.kenarlar.filter(e => e.on && e.sec && !e.basamak);
const bsBoy = e => Math.hypot(e.sag[0] - e.sol[0], e.sag[1] - e.sol[1]);
const bsMm = ([x, y]) => { const {s, W, h} = IS.kadraj; return [(x - W / 2) / s + IS.gor.x, (h / 2 - y) / s + IS.gor.y] };
const bsOrta = l => { const x = l.map(p => p[0]), y = l.map(p => p[1]); return [(Math.min(...x) + Math.max(...x)) / 2, (Math.min(...y) + Math.max(...y)) / 2] };
const bsYon = e => { const L = bsBoy(e) || 1, d = [(e.sag[0] - e.sol[0]) / L, (e.sag[1] - e.sol[1]) / L], k = Math.hypot(e.b[0] - e.a[0], e.b[1] - e.a[1]) || 1; return {d, n: [-(e.b[1] - e.a[1]) / k, (e.b[0] - e.a[0]) / k]} };      // d: soldan sağa, n: önden arkaya
const bsIz = (e, p) => { const {d} = bsYon(e); return (p[0] - e.sol[0]) * d[0] + (p[1] - e.sol[1]) * d[1] };

// ── kesimin çizimdeki yeri (motorla aynı kural: ocak ve üstten eviye ortada, öbürü önden en çok 105 mm) ──
function bsKutu(tur, e, x, v) {
  const {d, n} = bsYon(e), [w, h] = v.w > 0 && v.h > 0 ? [v.w, v.h] : BS_TASLAK[tur], p = [e.sol[0] + d[0] * x, e.sol[1] + d[1] * x], ic = [p[0] + n[0] * 50, p[1] + n[1] * 50];
  const tas = IS.d.kontur.find(k => isIcinde(ic, k)); if (!tas) return null;
  let on = -1e9, arka = 1e9;
  tas.forEach((a, i) => {
    const b = tas[(i + 1) % tas.length], u = [b[0] - a[0], b[1] - a[1]], c = n[0] * u[1] - n[1] * u[0]; if (Math.abs(c) < 1e-9) return;
    const t = ((a[0] - ic[0]) * u[1] - (a[1] - ic[1]) * u[0]) / c, s = ((a[0] - ic[0]) * n[1] - (a[1] - ic[1]) * n[0]) / c; if (s < 0 || s > 1) return;
    if (t <= 0) on = Math.max(on, t); else arka = Math.min(arka, t)
  });
  const orta = (arka - on - h) / 2, bas = on + (tur === "ocak" || v.montaj === "ustten" ? orta : Math.min(orta, 105));
  const yol = [[-w / 2, bas], [w / 2, bas], [w / 2, bas + h], [-w / 2, bas + h]].map(([a, b]) => [ic[0] + d[0] * a + n[0] * b, ic[1] + d[1] * a + n[1] * b]);
  return {yol, tas}
}
function bsSigar(k, yazi) {                                   // kenara ve öbür kesimlere 40 mm'den yakın olamaz
  if (!k) return false;
  const uzak = (A, B) => Math.min(...A.flatMap(p => B.map((b, i) => isUzak(p, b, B[(i + 1) % B.length]))), ...B.flatMap(p => A.map((a, i) => isUzak(p, a, A[(i + 1) % A.length]))));
  if (!k.yol.every(p => isIcinde(p, k.tas)) || uzak(k.yol, k.tas) < BS_KENAR - .5) return false;
  return IS.d.kesimler.every(o => o.yazi === yazi || !o.yol.some(p => isIcinde(p, k.yol)) && !k.yol.some(p => isIcinde(p, o.yol)) && uzak(k.yol, o.yol) >= BS_KENAR - .5)
}
function bsNerede(p, w, tek) {                                // farenin altındaki yer: en yakın ön kenar ve o kenardaki ölçü
  const m = bsMm(p); let en = null, u = 1e9;
  (tek ? [tek] : bsOnler()).forEach(e => { const v = isUzak(m, e.sol, e.sag); if (v < u) { u = v; en = e } });
  if (!en || !tek && u > 1000) return null;
  const L = bsBoy(en), adim = IS.birim === "cm" ? 10 : 5, x = Math.round(bsIz(en, m) / adim) * adim;
  return {e: en, x: Math.max(Math.min(w / 2, L / 2), Math.min(Math.max(L - w / 2, L / 2), x))}
}

let bsUyariT = 0;                                             // çizim üstündeki işin uyarısı çizimin üstünde çıkar, sayfa kaymaz
function bsUyar(m) { const ip = $("isipucu"); ip.textContent = m; ip.classList.add("dolu", "uyari"); clearTimeout(bsUyariT); bsUyariT = setTimeout(() => { bsUyariT = 0; ip.classList.remove("uyari"); if (IS.d) isUzer() }, 3000) }

// ── yerleştirme ──
function bsKoy(tur) {
  IS.sec = IS.form = null; IS.hata = ""; IS.taslak = {};
  IS.koy = {tur, adim: bsOnler().length ? "yer" : "on", secim: new Set(), yer: null}; isCiz()
}
function bsBirak() { IS.koy = null; isCiz() }
async function bsTikla(p, k) {
  const y = IS.koy;
  if (y.adim === "on") {
    let en = k; if (!en) { let m = 24; IS.d.kenarlar.forEach(e => { if (!e.sec || e.basamak) return; const u = isUzak(p, P(...e.a), P(...e.b)); if (u < m) { m = u; en = e } }) }
    if (!en) return;
    y.secim.has(en.ad) ? y.secim.delete(en.ad) : y.secim.add(en.ad); IS.hata = ""; return isCiz()
  }
  const yer = k ? {e: k, x: Math.round(bsBoy(k) / 2)} : bsNerede(p, BS_TASLAK[y.tur][0]);
  if (!yer) return bsUyar("Tezgahın üstünde bir yere tıklayın");
  if (!bsSigar(bsKutu(y.tur, yer.e, yer.x, {}))) return bsUyar("Buraya sığmıyor: kenara ya da başka bir kesime çok yakın");
  IS.koy = null; IS.hata = "";
  IS.form = {basit: true, tur: y.tur, kenar: yer.e.ad, yazi: null, eski: null, v: {w: null, h: null, r: null, montaj: null, x: yer.x}, tasindi: true};
  isCiz(); return bsKaydet()
}
async function bsDevam() {
  const y = IS.koy; if (!y.secim.size) return;
  if (await isGonder({is: "uclar", secim: Object.fromEntries([...y.secim].map(a => [a, true]))}) && IS.koy === y) { y.adim = "yer"; isCiz() }
}

// ── var olanı aç, taşı, kaydet ──
function bsFormu(yazi) {
  const o = IS.d.ogeler.find(x => x.yazi === yazi && bsMi(x.tur)); if (!o) return null;
  const c = [...IS.d.kesimler, ...IS.d.bekleyen].find(k => k.yazi === yazi), m = c && bsOrta(c.yol); let e = o.kenar && isKenar(o.kenar), x = null;
  if (!e && m) { let u = 1e9; bsOnler().forEach(k => { const v = isUzak(m, k.sol, k.sag); if (v < u) { u = v; e = k } }) }
  if (e && o.kenar && o.bas != null) { const L = bsBoy(e), t = o.bas + (o.dolap || 0) / 2; x = (o.yan === "soldan" ? t : L - t) + (o.kay || 0) }
  else if (e && m) x = bsIz(e, m);
  return {basit: true, tur: o.tur, kenar: e ? e.ad : null, yazi, eski: o, montajsiz: !!o.w && !o.montaj, tasindi: false, v: {w: o.w || null, h: o.h || null, r: o.r ?? null, montaj: o.montaj || null, x: x == null ? null : Math.round(x)}}
}
function bsAc(yazi) { const f = bsFormu(yazi); if (!f) return; IS.koy = null; IS.sec = null; IS.hata = ""; IS.taslak = {}; IS.form = f; isCiz() }
const bsTam = f => f.v.w > 0 && f.v.h > 0 && (f.tur === "ocak" || !!f.v.montaj || f.montajsiz);
let bsSira = Promise.resolve();                               // art arda değişiklikler bir öncekinin yazdığı satırı değiştirir
const bsKaydet = () => { const f = IS.form; return bsSira = bsSira.then(() => bsYaz(f)).catch(e => isUyar(e.message)) };
async function bsYaz(f) {
  const v = f.v, t = f.eski, o = {tur: f.tur, kenar: f.kenar, montaj: v.montaj, ...(bsTam(f) ? {w: v.w, h: v.h, r: v.r} : {})};
  if (t && !f.tasindi) Object.assign(o, t.yer ? {yer: t.yer, kenar: null} : {yan: t.yan, bas: t.bas, dolap: t.dolap, kay: t.kay});      // yalnız ölçü değişti: kağıttaki yer yazısı kalsın
  else if (v.x != null) Object.assign(o, {yan: "soldan", bas: Math.round(v.x), dolap: null});
  else if (f.yer) { if (!bsTam(f)) return false; Object.assign(o, {yer: f.yer, kenar: null}) }
  const once = new Set(IS.d.ogeler.map(x => x.yazi));
  if (!await isGonder(f.yazi != null ? {is: "degistir", yazi: f.yazi, oge: o} : {is: "ekle", oge: o})) return false;
  const yeni = IS.d.ogeler.find(x => x.tur === f.tur && !once.has(x.yazi)); if (yeni) f.yazi = yeni.yazi;
  const y = bsFormu(f.yazi); if (y) { f.eski = y.eski; f.kenar = y.kenar; f.tasindi = false; if (v.x == null) v.x = y.v.x }
  if (IS.form === f) isCiz(); return true
}
async function bsAlan(a, n) {
  const f = IS.form, v = f.v, L = f.kenar && isKenar(f.kenar) ? bsBoy(isKenar(f.kenar)) : 0; delete IS.taslak["b:" + a];
  if (n == null || n < 0) { isForm(); return isUyar("Ölçüyü yazın") }
  if (a === "sol" || a === "sag") {
    const x = a === "sol" ? n : L - n; if (x < 0 || x > L) { isForm(); return isUyar(`Bu kenar ${isBirimli(L)}; ölçü daha kısa olmalı`) }
    v.x = x; f.tasindi = true
  } else { v[a] = n; if (a !== "r" && !(v.w > 0 && v.h > 0)) return isForm() }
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
    case "bs-kapat": IS.form = null; IS.hata = ""; return isCiz();
    case "bs-sil": IS.form = null; return f.yazi != null ? bsSira = bsSira.then(() => isGonder({is: "sil", yazi: f.yazi})) : isCiz();
    case "bs-kagit": return isDuzelt(f.yazi, true)
  }
  IS.hata = ""; isForm(); isHayalet(); if (bsTam(f) || f.yazi != null && f.tur === "ocak") return bsKaydet()
}

// ── sağdaki kart ──
function bsKoyKart() {
  const y = IS.koy, ad = AD[y.tur];
  return `<div class="isbas"><div><b>${ad} ekle</b><small>${y.adim === "on" ? "Önce tezgahın önü" : "Yerini seçin"}</small></div>${isDug({y: "bs-vaz"}, "Vazgeç")}</div>` + (y.adim === "on"
    ? `<p>Odaya bakan kenar bulunamadı. Çizimde <b>önünde durulan bütün kenarlara</b> tıklayın.</p><p class="mut">Seçilen: ${y.secim.size ? [...y.secim].map(esc).join(", ") : "yok"}. Seçmediğiniz kenarlar duvara dayanıyor sayılır.</p><div class="ekle">${isDug({y: "bs-devam"}, "Devam", false, `data-ana="1" ${y.secim.size ? "" : "disabled"}`)}</div>`
    : `<p>Çizimde ${ad.toLocaleLowerCase("tr")} nereye gelecekse oraya tıklayın. Yeri sonra sürükleyerek ya da ölçü yazarak düzeltebilirsiniz.</p>`)
}
function bsKart() {
  const f = IS.form, v = f.v, ev = f.tur === "eviye", e = f.kenar && isKenar(f.kenar), L = e ? bsBoy(e) : 0, ad = AD[f.tur], o = [];
  const al = (a, yazi, mm, not) => isAlan("b:" + a, yazi, mm, {not});
  o.push(`<div class="isbas"><div><b>${ad}</b><small>Değişiklikler kendiliğinden kaydedilir</small></div>${isDug({y: "bs-kapat"}, "Tamam", false, 'data-ana="1"')}</div>`);
  if (!bsTam(f)) o.push(`<div class="eksik"><p>${v.w > 0 && v.h > 0 ? "<b>Alttan mı, üstten mi?</b> Seçilmeden kesim açılmaz." : `<b>${ad} kaç ölçü?</b> Seçilmeden kesim açılmaz.`}</p></div>`);
  else if (e && v.x != null && !bsSigar(bsKutu(f.tur, e, v.x, v), f.yazi)) o.push(`<div class="sorun kritik">Bu ölçü buraya sığmıyor: kenara ya da başka bir kesime ${isBirimli(BS_KENAR)}'den yakın. Taşıyın ya da ölçüyü küçültün.</div>`);
  o.push(isBolum("Kesim ölçüsü", isSeg("Hazır ölçüler", BS_OLCU[f.tur].map(k => isDug({y: "bs-olcu", o: k}, `${isYaz(k[0])} × ${isYaz(k[1])}`, v.w === k[0] && v.h === k[1]))) + al("w", "En", v.w, "sağdan sola") + al("h", "Boy", v.h, "önden arkaya") +
    (ev ? isSeg("Montaj", [["alttan", "Alttan takılır"], ["ustten", "Üstten oturur"]].map(([d, y]) => isDug({y: "bs-montaj", v: d}, y, v.montaj === d))) : "")));
  if (e && v.x != null) o.push(isBolum("Yeri", `<p class="mut">Çizimde sürükleyin ya da ${ad.toLocaleLowerCase("tr")} ortasına kadar olan ölçüyü yazın.</p>` + al("sol", "Soldan", v.x) + al("sag", "Sağdan", Math.round(L - v.x))));
  o.push(isGizli("Diğer", isAlan("b:r", "Köşe yarıçapı", v.r, {ornek: isYaz(10)}) + (f.yazi != null ? `<div class="ekle">${isDug({y: "bs-kagit"}, "Yerini dolaba ya da lazer noktasına göre gir")}</div>` : "")));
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
  if (k && !cizili) { const [cx, cy] = isOrta(k.yol); o.push(`<polygon points="${k.yol.map(q => P(...q).map(t => t.toFixed(1)).join(",")).join(" ")}" class="koyulan${bsSigar(k, f && f.yazi) ? "" : " olmaz"}"/><text x="${cx}" y="${cy}" class="kes-ad">${AD[tur].toLocaleUpperCase("tr")}</text>`) }
  const {d} = bsYon(e), n = isDis(e), kay = 32 + isTasan(e, n), L = bsBoy(e), q = t => { const p = P(e.sol[0] + d[0] * t, e.sol[1] + d[1] * t); return [p[0] + n[0] * kay, p[1] + n[1] * kay] }, A = q(0), B = q(x), C = q(L);
  const cz = (a, b, yazi) => { const aci = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, don = aci > 90 ? aci - 180 : aci < -89.9 ? aci + 180 : aci, m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; o.push(`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" class="olcu"/>` + (Math.hypot(b[0] - a[0], b[1] - a[1]) > 34 ? `<text x="${m[0]}" y="${m[1]}" class="olcuyazi" transform="rotate(${don.toFixed(1)} ${m[0]} ${m[1]})">${yazi}</text>` : "")) };
  cz(A, B, isKisa(x)); cz(B, C, isKisa(L - x)); [A, B, C].forEach(t => o.push(`<circle cx="${t[0]}" cy="${t[1]}" r="3" class="olcuuc"/>`));
  g.innerHTML = o.join("")
}
function bsUzer() {                                           // yerleştirirken fare hareketi
  const y = IS.koy, kap = $("iscizim"), ip = bsUyariT ? {} : $("isipucu"); if (!bsUyariT) ip.classList.add("dolu");
  kap.querySelectorAll(".uzer").forEach(x => x.classList.remove("uzer"));
  if (y.adim === "on") {
    ip.textContent = "Odaya bakan bütün kenarlara tıklayın, sonra Devam"; const v = IS.fare && isBul(isYer(IS.fare)), k = v && v.kenar && isBulunan(v); if (k) k.classList.add("uzer"); return
  }
  if (IS.fare) y.yer = bsNerede(isYer(IS.fare), BS_TASLAK[y.tur][0]);
  ip.textContent = `${AD[y.tur]} nereye? Tıklayıp bırakın (Esc: vazgeç)`; bsHayalet()
}

// ── sürükleme ──
function bsTut(ev) {                                          // true: bu basış kesimi tutuyor, çizimi kaydırmıyor
  if (IS.koy || ev.button || IS.form && IS.form.kirli) return false;
  const v = isBul(isYer(ev)); if (!v || v.oge == null) return false;
  const f = IS.form && IS.form.basit && IS.form.yazi === v.oge ? IS.form : bsFormu(v.oge); if (!f || !f.kenar || f.v.x == null) return false;
  IS.tasi = {f, p: isYer(ev), x: f.v.x, basladi: false}; return true
}
function bsTasi(ev) {
  const t = IS.tasi, p = isYer(ev), f = t.f;
  if (!t.basladi) {
    if (Math.hypot(p[0] - t.p[0], p[1] - t.p[1]) < 5) return;
    t.basladi = IS.kaydi = true; $("iscizim").setPointerCapture(ev.pointerId); IS.sec = null; IS.hata = ""; IS.form = f; $("iscizim").classList.add("tasiniyor"); isCiz();
    t.pay = t.x - bsIz(isKenar(f.kenar), bsMm(t.p))            // tuttuğu yerden sürüklesin, ortasına sıçramasın
  }
  const e = isKenar(f.kenar), [kx, ky] = bsYon(e).d, m = bsMm(p), w = f.v.w || BS_TASLAK[f.tur][0], L = bsBoy(e), adim = IS.birim === "cm" ? 10 : 5;
  const x = Math.round(((m[0] - e.sol[0]) * kx + (m[1] - e.sol[1]) * ky + t.pay) / adim) * adim;
  f.v.x = Math.max(Math.min(w / 2, L / 2), Math.min(Math.max(L - w / 2, L / 2), x)); bsHayalet();
  $("isipucu").textContent = `Soldan ${isBirimli(f.v.x)}, sağdan ${isBirimli(L - f.v.x)}`
}
function bsBitir(iptal) {
  const t = IS.tasi; IS.tasi = null; $("iscizim").classList.remove("tasiniyor"); if (!t || !t.basladi) return;
  const f = t.f, sigar = bsSigar(bsKutu(f.tur, isKenar(f.kenar), f.v.x, f.v), f.yazi);
  if (iptal || !sigar || f.v.x === t.x) { f.v.x = t.x; isCiz(); if (!iptal && !sigar) bsUyar("Oraya sığmıyor, eski yerine döndü"); return }
  f.tasindi = true; isForm(); bsHayalet(); return bsKaydet()
}
addEventListener("keydown", ev => { if (ev.key !== "Escape") return; if (IS.tasi) bsBitir(true); else if (IS.koy) bsBirak() });
$("bscubuk").addEventListener("click", ev => { const b = ev.target.closest("[data-yap]"); if (b) isYap(JSON.parse(b.dataset.yap)) });
$("bsekle").addEventListener("click", ev => { const b = ev.target.closest("[data-tur]"); if (b && IS.d) IS.koy && IS.koy.tur === b.dataset.tur ? bsBirak() : bsKoy(b.dataset.tur) });
