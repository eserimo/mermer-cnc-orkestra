// İşaretleme ekranı: çizimde kenara tıklanır, seçim sunucuda not satırına çevrilir. Tek kaynak nottur (#metin);
// her seçimden sonra çizim notun motordaki karşılığıyla yeniden çizilir. Uzunluklar içeride hep mm.
const IS = {d: null, b64: null, sec: null, form: null, uc: {}, birim: "cm", gecmis: [], sira: 0, hata: "", bekle: null, taslak: {}, gor: {z: 1}};
IS.izgara = true;
try { IS.birim = localStorage.getItem("mermer_birim") === "mm" ? "mm" : "cm"; IS.izgara = localStorage.getItem("mermer_izgara") !== "yok" } catch (e) {}

// ── sayılar ──
const isYaz = mm => mm == null || Number.isNaN(mm) ? "" : String(Math.round((IS.birim === "cm" ? mm / 10 : mm) * 100) / 100).replace(".", ",");
const isOku = s => { s = String(s).trim().replace(",", "."); if (!s) return null; return /^-?\d+(\.\d+)?$/.test(s) ? Math.round(+s * (IS.birim === "cm" ? 10 : 1) * 100) / 100 : NaN };
const isKisa = mm => String(IS.birim === "cm" ? Math.round(mm) / 10 : Math.round(mm)).replace(".", ",");      // çizimdeki uzunluklar: tam mm
const isBirimli = mm => isKisa(mm) + " " + IS.birim;
const isKenar = ad => IS.d.kenarlar.find(e => e.ad === ad && e.sec);
const AD = {eviye: "Eviye", ocak: "Ocak", priz: "Priz", pencere: "Pencere", kertik: "Kertik", davlumbaz: "Davlumbaz", ek_parca: "Ek parça", ek_tezgah: "Ek tezgah"};

// ── sunucu ──
// Seçimler sırayla işlenir: her biri bir öncekinin yazdığı notun üstüne yazar. Yanıt, fare basılıyken ekranı değiştirmez (tıklama kaybolmasın).
let isKuyruk = Promise.resolve(), isBasili = null;
addEventListener("pointerdown", () => { let bit; isBasili = new Promise(r => bit = r); isBasili.bit = bit }, true);
["pointerup", "pointercancel", "blur"].forEach(t => addEventListener(t, () => { if (isBasili) { const b = isBasili; isBasili = null; setTimeout(b.bit, 20) } }, true));
// panelin cilası tek satırdır: sırası gelince o anki satırın üstüne yazılır, az önce yazılan ölçü kaybolmasın
const isCila = (ad, ek, ...f) => isGonder(() => ({is: "kenar", kenar: ad, alan: "cila", deger: {...((isKenar(ad) || {satir: {}}).satir.cila || {}), ...ek}}), f.map(x => "k:" + x));
const isBekle = async () => { await IS.acilis; await isKuyruk };
const isGonder = (islem, alanlar = []) => { const yazilan = alanlar.map(f => [f, IS.taslak[f]]); return isKuyruk = isKuyruk.then(() => isIstek(typeof islem === "function" ? islem() : islem, yazilan)) };
async function isIstek(islem, yazilan) {
  if (!IS.b64) return false;
  let hata = "";
  try {
    for (let i = 0; ; i++) {
      const b64 = IS.b64, eski = $("metin").value, d = await api("/api/isaret", {dxf_b64: b64, metin: eski, islem});
      if (isBasili) await isBasili;
      if (b64 !== IS.b64) return false;                     // bu arada başka çizim seçildi
      if ($("metin").value !== eski && i < 5) continue;      // bu arada not elle değişti: yeni notla baştan
      if (islem && d.metin !== eski) { IS.gecmis.push(eski); IS.bilgi = false; $("metin").value = d.metin }
      IS.d = d; break
    }
  } catch (e) { hata = e.message; if (isBasili) await isBasili }
  IS.hata = hata;
  if (hata) {
    if (islem && IS.d) { isUyar(hata); return false }        // yazılanlar formda kalsın
    if (!IS.d) { $("iskart").classList.add("gizli"); $("hata1").textContent = hata; return false }
  } else {
    yazilan.forEach(([f, y]) => { if (IS.taslak[f] === y) delete IS.taslak[f] });
    if (IS.sec && IS.sec.t === "kenar" && !isKenar(IS.sec.ad)) { IS.sec = null; IS.form = null }
  }
  isCiz(); return !hata
}
const isAc = dosya => IS.acilis = isAcil(dosya);
async function isAcil(dosya) {
  const b = await dosyaB64(dosya), gecti = () => $("dxf").files[0] !== dosya; if (gecti()) return;
  if (b !== IS.b64) {                                       // açık iş kaydedilmeden bırakılmaz
    await isKuyruk; const oldu = await kyKaydet(); if (gecti()) return;
    if (!oldu) { $("dxf").value = ""; $("hata1").textContent = "Açık iş kaydedilemediği için yeni çizim açılmadı."; return }
  }
  // not bir çizime aittir: başka çizim açılınca eski işin satırları yeni tezgaha uygulanmasın ('Geri al' ile döner)
  const eski = $("metin").value, baska = !!IS.notun && IS.notun !== b && !!eski.trim(), onceki = b !== IS.b64 && KY.no;
  if (b !== IS.b64) kyBirak();
  if (baska) $("metin").value = "";
  await isYukle(b, dosya.name, baska ? [eski] : []);
  if (IS.b64 !== b) return;
  if (IS.d) { IS.notun = b; if (!KY.no) await kyYeni() }
  else if (onceki) await kyDon(onceki);
  else if (baska && !$("metin").value) $("metin").value = eski      // açılamayan dosya notu götürmesin
}
function isYukle(b, ad, gecmis = []) {
  Object.assign(IS, {koy: null, tasi: null, adim: null, b64: b, ad, d: null, sec: null, form: null, uc: {}, gecmis, hata: "", taslak: {}, tasma: null, arka: null, bilgi: gecmis.length > 0, gor: {z: 1}, tut: null}); $("hata1").textContent = "";
  isBayat(); $("iskart").classList.remove("gizli"); return isGonder()
}
function isSec(sec, form = null) { IS.koy = null; isGoster(sec); IS.sec = sec; IS.form = form; IS.hata = ""; IS.taslak = {}; isCiz() }

// ── çizim ──
const isBayat = () => { $("bayat").classList.toggle("gizli", !IS.b64 || !!IS.calisan && IS.calisan.b64 === IS.b64 && IS.calisan.metin.trim() === $("metin").value.trim()); kyDegisti() };   // alttaki sonuç hâlâ bu çizim ve nottan mı?
function isCiz() {
  isBayat(); if (!IS.d) return;
  $("isbirim").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.b === IS.birim));
  $("isgeri").disabled = !IS.gecmis.length; $("bsekle").querySelectorAll("button").forEach(b => b.classList.toggle("on", !!IS.koy && IS.koy.tur === b.dataset.tur));
  isCizim(); isForm()
}
let P = null;                                               // mm → ekran dönüşümü
function isCizim() {
  const d = IS.d, kap = $("iscizim"), W = kap.clientWidth; if (!W) return;
  const hep = [...d.noktalar.map(n => [n.x, n.y]), ...d.kontur.flat()], xs = hep.map(p => p[0]), ys = hep.map(p => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), pad = W < 520 ? 62 : 72, H = Math.max(340, Math.min(600, innerHeight * .68));
  const s0 = Math.min((W - 2 * pad) / (x1 - x0), (H - 2 * pad) / (y1 - y0)), h = Math.max(280, (y1 - y0) * s0 + 2 * pad), g = IS.gor, s = s0 * g.z;
  const sinir = (v, orta, boy) => { const pay = boy / 2 / s0 * (1 - 1 / g.z); return Math.max(orta - pay, Math.min(orta + pay, v ?? orta)) };      // çizim görüntüden çıkamaz
  g.x = sinir(g.x, (x0 + x1) / 2, W); g.y = sinir(g.y, (y0 + y1) / 2, h); IS.kadraj = {s, W, h};
  P = (x, y) => [W / 2 + (x - g.x) * s, h / 2 - (y - g.y) * s];
  const odak = isAnahtar(document.activeElement);
  const nok = l => l.map(([x, y]) => P(x, y).map(v => v.toFixed(1)).join(",")).join(" "), o = [];
  o.push(`<svg viewBox="0 0 ${W} ${h.toFixed(0)}" width="${W}" height="${h.toFixed(0)}" role="group" aria-label="Lazer çizimi">`);
  if (IS.izgara) o.push(isIzgara(x0, y0, x1, y1));
  d.kontur.forEach(k => o.push(`<polygon points="${nok(k)}" class="tas"/>`));
  d.cizgiler.forEach(c => o.push(`<polyline points="${nok(c)}" class="ham"/>`));
  d.bekleyen.forEach(b => { const [cx, cy] = isOrta(b.yol); o.push(`<g class="kesim bekler${bsAcik(b.yazi)}" ${b.yazi == null ? "" : `data-oge="${esc(b.yazi)}" tabindex="0" role="button" aria-label="${AD[b.tur]}, ölçüsü seçilmedi"`}><polygon points="${nok(b.yol)}" class="bek"/><text x="${cx}" y="${cy - 14}" class="kes-ad bek-ad">${AD[b.tur].toLocaleUpperCase("tr")}: ÖLÇÜ?</text>${isMerkez(cx, cy)}</g>`) });
  d.kesimler.forEach(k => { const [cx, cy] = isOrta(k.yol); o.push(`<g class="kesim${bsAcik(k.yazi)}" ${k.yazi == null ? "" : `data-oge="${esc(k.yazi)}" tabindex="0" role="button" aria-label="${AD[k.tur]}: taşımak için sürükleyin, düzeltmek için tıklayın"`}><polygon points="${nok(k.yol)}"/><text x="${cx}" y="${cy - 14}" class="kes-ad">${AD[k.tur].toLocaleUpperCase("tr")}</text>${isMerkez(cx, cy)}</g>`) });
  // duvar panelleri ve üzerindekiler: duvarın dış tarafında şerit
  d.kenarlar.filter(e => e.panel && !e.panel.yok).forEach(e => { const n = isDis(e), [a, b] = [P(...e.a), P(...e.b)]; o.push(`<line x1="${a[0] + n[0] * 7}" y1="${a[1] + n[1] * 7}" x2="${b[0] + n[0] * 7}" y2="${b[1] + n[1] * 7}" class="panel"/>`) });
  d.delikler.forEach(k => { const [p, q] = [P(...k.p), P(...k.q)], n = isDis({a: k.q, b: k.p}); o.push(`<line x1="${p[0] + n[0] * 7}" y1="${p[1] + n[1] * 7}" x2="${q[0] + n[0] * 7}" y2="${q[1] + n[1] * 7}" class="delik ${k.tur}"><title>${AD[k.tur]}</title></line>`) });
  d.kenarlar.forEach(e => {
    const [a, b] = [P(...e.a), P(...e.b)], secili = IS.sec && IS.sec.t === "kenar" && e.sec && IS.sec.ad === e.ad || IS.koy && IS.koy.secim.has(e.ad), L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const c = !e.sec ? "olu" : e.on ? "on" : e.uc && !d.uclar_belli ? "soru" : "duvar", k = `x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}"`, n = isDis(e), aci = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, don = aci > 90 ? aci - 180 : aci < -89.9 ? aci + 180 : aci;
    const [ga, gb] = isKirp(a, b) || [a, b], m = isBosYer(ga, gb, n), yazi = L > 44 || secili ? `<text x="${m[0]}" y="${m[1]}" class="boy" transform="rotate(${don.toFixed(1)} ${m[0]} ${m[1]})">${isKisa(e.u)}</text>` : "";
    o.push(e.sec ? `<g class="ken ${c}${secili ? " secili" : ""}" data-kenar="${e.ad}" tabindex="0" role="button" aria-label="Kenar ${e.ad}, ${isTur(e)}, ${isBirimli(e.u)}"><line ${k} class="hat"/>${yazi}</g>` : `<line ${k} class="hat olu"/>${yazi}`)
  });
  o.push(isOnArka());
  // nokta numaraları: en yakın kenarın dışına, birbirine binmeden
  const dolu = [];
  d.noktalar.forEach(nk => {
    const p = P(nk.x, nk.y), e = isYakin(p), n = e ? isDis(e) : [0, -1], t = [-n[1], n[0]], ara = e ? (P(...e.a)[0] - p[0]) * n[0] + (P(...e.a)[1] - p[1]) * n[1] : 0, pan = (e && e.panel && !e.panel.yok ? 8 : 0) + (ara > 2 && ara < 24 ? ara : 0);      // yakınlaşınca numara kesim çizgisinin altında kalmasın
    const aday = [[13 + pan, 0], [13 + pan, 13], [13 + pan, -13], [26 + pan, 0], [26 + pan, 13], [26 + pan, -13], [-13, 0]].map(([u, v]) => [p[0] + n[0] * u + t[0] * v, p[1] + n[1] * u + t[1] * v]);
    const bos = q => Math.min(99, ...dolu.map(r => Math.max(Math.abs(q[0] - r[0]) / 17, Math.abs(q[1] - r[1]) / 12))), y = aday.find(q => bos(q) >= 1) || aday.reduce((x, q) => bos(q) > bos(x) ? q : x);
    dolu.push(y); const secili = IS.sec && IS.sec.t === "nokta" && IS.sec.ad === nk.ad;
    o.push(`<g class="nok${nk.isaret || nk.supheli ? " isaret" : ""}${secili ? " secili" : ""}" data-nokta="${esc(nk.ad)}" tabindex="0" role="button" aria-label="Nokta ${esc(nk.ad)}"><circle cx="${p[0]}" cy="${p[1]}" r="${nk.isaret || nk.supheli ? 4 : 2.6}" class="n"/><text x="${y[0]}" y="${y[1]}">${esc(nk.ad)}</text></g>`)
  });
  kap.innerHTML = o.join("") + '<g id="isyon"></g><g id="ishayalet"></g></svg>'; isYon(); isHayalet();
  $("isizgara").classList.toggle("on", IS.izgara); $("isizgara").setAttribute("aria-pressed", IS.izgara); isYonerge();
  kap.classList.toggle("yakin", g.z > 1); $("isuzak").disabled = $("issigdir").disabled = g.z <= 1; $("isyakin").disabled = g.z >= ENYAKIN;
  if (odak) { const k = isBulunan(odak); if (k) { IS.odakta = true; k.focus({preventScroll: true}); IS.odakta = false } }
  isUzer()
}
function isBosYer(a, b, n) {                                 // kenar boyunun yazılacağı yer: ortası, orada eviye / ocak varsa kenar boyunca ilk boş yer
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], kes = [...[...IS.d.kesimler, ...IS.d.bekleyen].map(k => k.yol.map(q => P(...q))), ...bsSeritler()];
  const yer = t => [a[0] + d[0] * L * t - n[0] * 14, a[1] + d[1] * L * t - n[1] * 14], dolu = q => kes.some(k => [-20, 0, 20].some(u => [-7, 0, 7].some(v => isIcinde([q[0] + d[0] * u + n[0] * v, q[1] + d[1] * u + n[1] * v], k))));
  return [.5, .4, .6, .3, .7, .2, .8, .12, .88].map(yer).find(q => !dolu(q)) || yer(.5)
}
// Arkadaki ölçekli ızgara: çizimin sol alt köşesinden başlar, aralığı yakınlaştırmaya göre değişir; üstte ve solda uzunluk yazar
const IZGARA = [[10, 50], [20, 100], [100, 500], [200, 1000], [1000, 5000]];
const isAralik = s => IZGARA.find(([a]) => a * s >= 9) || IZGARA[IZGARA.length - 1];
function isIzgara(x0, y0, x1, y1) {
  const {s, W, h} = IS.kadraj, [ince, kalin] = isAralik(s), [ox, oy] = P(x0, y0), yol = [[], []], yazi = [];
  for (let i = Math.ceil(-ox / s / ince); ox + i * ince * s <= W; i++) { const x = (ox + i * ince * s).toFixed(1), k = i * ince % kalin === 0; yol[+k].push(`M${x} 0V${h.toFixed(0)}`); if (k && i >= 0 && i * ince <= x1 - x0 + 1) yazi.push(`<text x="${x}" y="9">${isKisa(i * ince)}</text>`) }
  for (let i = Math.ceil((oy - h) / s / ince); oy - i * ince * s >= 0; i++) { const y = oy - i * ince * s, k = i * ince % kalin === 0; yol[+k].push(`M0 ${y.toFixed(1)}H${W}`); if (k && y > 20 && i >= 0 && i * ince <= y1 - y0 + 1) yazi.push(`<text x="4" y="${y.toFixed(1)}" class="sola">${isKisa(i * ince)}</text>`) }
  return `<g class="izgara" aria-hidden="true"><path d="${yol[0].join("")}" class="ince"/><path d="${yol[1].join("")}" class="kalin"/>${yazi.join("")}</g>`
}
const isMerkez = (x, y) => `<path d="M${x - 8} ${y}H${x + 8}M${x} ${y - 8}V${y + 8}" class="merkez"/><circle cx="${x}" cy="${y}" r="3" class="merkez"/>`;
// Neresi ön, neresi arka: kenarın dışına yazılır. Ön kenar henüz bilinmiyorsa hiçbir kenara "arka" denmez.
const isOnBelli = () => IS.d.kenarlar.some(e => e.on && e.sec && !e.basamak);
const isTaraf = e => e.uc0 || e.uc && e.u < 700 ? null :      // kısa uçlar yandır
   e.on ? ["ÖN", "odaya bakan taraf"] : ["ARKA", "duvar tarafı"];
function isOnArka() {
  if (!isOnBelli()) return "";
  const kon = IS.d.kontur.map(k => k.map(q => P(...q))), {W, h} = IS.kadraj;
  const konan = [];                                          // yazılar birbirine binmesin: uzun kenar önce yazar
  return IS.d.kenarlar.filter(e => e.sec && !e.basamak && isTaraf(e)).sort((a, b) => b.u - a.u).map(e => {
    const [a, b] = [P(...e.a), P(...e.b)], g = isKirp(a, b); if (!g) return "";
    const [p, q] = g, L = Math.hypot(q[0] - p[0], q[1] - p[1]), n = isDis(e), [ad, alt] = isTaraf(e), uzun = L > 230, ara = e.on ? 50 : 40; if (L < 70) return "";
    const d = [(q[0] - p[0]) / L, (q[1] - p[1]) / L], nok = m => (uzun ? [-85, -57, -28, 0, 28, 57, 85] : [-20, 0, 20]).map(u => [m[0] + d[0] * u, m[1] + d[1] * u]), bos = m => nok(m).every(r => !konan.some(k => Math.hypot(k[0] - r[0], k[1] - r[1]) < 30) && r[0] > 4 && r[0] < W - 4 && r[1] > 4 && r[1] < h - 4 && !kon.some(k => isIcinde(r, k)) && IS.d.kenarlar.every(x => x === e || isUzak(r, P(...x.a), P(...x.b)) > 14));
    const m = [.5, .35, .65, .2, .8].map(t => [p[0] + (q[0] - p[0]) * t + n[0] * ara, p[1] + (q[1] - p[1]) * t + n[1] * ara]).find(bos); if (!m) return ""; konan.push(...nok(m));
    const aci = Math.atan2(d[1], d[0]) * 180 / Math.PI, don = aci > 90 ? aci - 180 : aci < -89.9 ? aci + 180 : aci;
    return `<text x="${m[0]}" y="${m[1]}" class="taraf ${e.on ? "t-on" : "t-arka"}" transform="rotate(${don.toFixed(1)} ${m[0]} ${m[1]})">${ad}${uzun ? `<tspan class="t-alt"> · ${alt}</tspan>` : ""}</text>`
  }).join("")
}
function isYonerge() {
  const y = isOnBelli() ? `<b class="t-on">ÖN</b> önünde durduğunuz, odaya bakan taraf. <b class="t-arka">ARKA</b> duvara dayanan taraf. Sol ve sağ, tezgahın önünde dururken.`
    : `<b class="t-yok">Ön taraf henüz belli değil.</b> Önünde durulan kenarları çizimde gösterin; ön ve arka sonra çizimde yazar. ${IS.koy ? "" : isDug({y: "onsec"}, "Ön tarafı göster")}`;
  if (IS.yonerge !== y) $("isyonerge").innerHTML = IS.yonerge = y
}
const bsAcik = y => y != null && IS.form && IS.form.basit && IS.form.yazi === y ? " secili" : "";
const isOrta = l => { const p = l.map(q => P(...q)), x = p.map(q => q[0]), y = p.map(q => q[1]); return [(Math.min(...x) + Math.max(...x)) / 2, (Math.min(...y) + Math.max(...y)) / 2] };
const isDis = e => { const dx = e.b[0] - e.a[0], dy = e.b[1] - e.a[1], L = Math.hypot(dx, dy) || 1; return [dy / L, dx / L] };      // dış normal, ekran yönünde (y aşağı)
const isTur = e => e.basamak ? "basamak" : e.on ? "açıkta (alınlı)" : e.uc && !IS.d.uclar_belli ? "uç, henüz seçilmedi" : "duvara dayanıyor";
const isUzak = (p, a, b) => { const L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 || 1, t = Math.max(0, Math.min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L)); return Math.hypot(p[0] - a[0] - t * (b[0] - a[0]), p[1] - a[1] - t * (b[1] - a[1])) };
function isYakin(p) {
  let en = null, m = 1e9;
  IS.d.kenarlar.forEach(e => { const u = isUzak(p, P(...e.a), P(...e.b)); if (u < m) { m = u; en = e } });
  return en
}
const isTasan = (e, n) => { const a = P(...e.a), s = P(...e.sol); return (a[0] - s[0]) * n[0] + (a[1] - s[1]) * n[1] };       // ölçü dolap hizasından alınır, çizgi taşan kenarda gösterilir
function isYon() {                                          // seçili kenarda sol / sağ: ölçüler buradan başlar
  const e = IS.sec && IS.sec.t === "kenar" && isKenar(IS.sec.ad); if (!e || e.basamak) return;
  const n = isDis(e), [s, g] = [P(...e.sol), P(...e.sag)], kay = 30 + isTasan(e, n), y = ([x, y]) => [x + n[0] * kay, y + n[1] * kay], [a, b] = [y(s), y(g)];
  $("isyon").innerHTML = `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" class="yon"/>` + [[s, a, "SOL"], [g, b, "SAĞ"]].map(([p, q, t]) => `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" class="yon"/><text x="${q[0]}" y="${q[1]}" class="yonad">${t}</text>`).join("")
}
function isHayalet() {                                      // yazılan yer, kaydetmeden önce çizimde görünür
  if (IS.koy || IS.form && IS.form.basit) return bsHayalet();
  const g = $("ishayalet"), f = IS.form; if (!g) return; g.innerHTML = "";
  const e = f && f.kenar && isKenar(f.kenar); if (!e) return;
  const v = f.v, ev = f.tur === "eviye" || f.tur === "ocak"; if (ev && v.mod === "yer") return;
  let bas = ev ? v.bas : v.sol, w = ev ? (v.mod === "dolap" ? v.dolap : v.w || 600) : v.adet ? 60 + 71 * (v.adet - 1) : v.w;
  if (!(bas >= 0) || !(w > 0)) return;
  if (ev && v.mod === "orta") bas -= w / 2;
  const [s, t] = ev && v.yan === "sagdan" ? [e.sag, e.sol] : [e.sol, e.sag], L = Math.hypot(t[0] - s[0], t[1] - s[1]) || 1, n = isDis(e), z = isTasan(e, n), yer = x => { const p = P(s[0] + (t[0] - s[0]) * x / L, s[1] + (t[1] - s[1]) * x / L); return [p[0] + n[0] * z, p[1] + n[1] * z] }, a = yer(bas), b = yer(bas + w);
  g.innerHTML = `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" class="hayalet${bas + w > L + 30 ? " tasti" : ""}"/>`
}

// ── görünüm: yakınlaştırma, kaydırma, neyin seçileceği ──
const ENYAKIN = 16;
const isAnahtar = el => { const k = el && el.closest && el.closest("#iscizim [data-kenar],#iscizim [data-nokta],#iscizim [data-oge]"); return k ? {...k.dataset} : null };
const isBulunan = v => { const [a, d] = Object.entries(v)[0]; return [...$("iscizim").querySelectorAll(`[data-${a}]`)].find(k => k.dataset[a] === d) };
function isKirp(a, b, pay = 12) {                           // çizginin görünen parçası; hiç görünmüyorsa null
  const {W, h} = IS.kadraj, dx = b[0] - a[0], dy = b[1] - a[1]; let t0 = 0, t1 = 1;
  for (const [p, q] of [[-dx, a[0] - pay], [dx, W - pay - a[0]], [-dy, a[1] - pay], [dy, h - pay - a[1]]]) { if (!p) { if (q < 0) return null } else if (p < 0) t0 = Math.max(t0, q / p); else t1 = Math.min(t1, q / p) }
  return t0 > t1 ? null : [t0, t1].map(t => [a[0] + dx * t, a[1] + dy * t])
}
function isYaklas(kat, p) {                                 // p (ekran noktası) yerinde kalır; verilmezse görünen seçili kenar, yoksa orta
  const g = IS.gor, {s, W, h} = IS.kadraj, y = Math.min(ENYAKIN, g.z * kat), z = y < 1.03 ? 1 : y, e = !p && IS.sec && IS.sec.t === "kenar" && isKenar(IS.sec.ad), k = e && isKirp(P(...e.a), P(...e.b)), t = 1 / s - g.z / (s * z);
  if (z === g.z) return;
  p = p || (k ? [(k[0][0] + k[1][0]) / 2, (k[0][1] + k[1][1]) / 2] : [W / 2, h / 2]);
  g.x += (p[0] - W / 2) * t; g.y -= (p[1] - h / 2) * t; g.z = z; isCizim()
}
function isGoster(sec) {                                    // listeden seçilen ya da klavyeyle gelinen yer görüntü dışındaysa ortala
  if (!sec || !IS.d || !P || IS.gor.z <= 1) return;
  const e = sec.t === "kenar" ? isKenar(sec.ad) : IS.d.noktalar.find(n => n.ad === sec.ad); if (!e) return;
  const [a, b] = sec.t === "kenar" ? [e.a, e.b] : [[e.x, e.y], [e.x, e.y]]; if (isKirp(P(...a), P(...b))) return;
  IS.gor.x = (a[0] + b[0]) / 2; IS.gor.y = (a[1] + b[1]) / 2; return true
}
const isIcinde = (p, l) => l.reduce((ic, a, i) => { const b = l[(i || l.length) - 1]; return (a[1] > p[1]) !== (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] ? !ic : ic }, false);
function isBul(p) {                                         // bu noktada tıklanınca ne seçilir: nokta (tam üstünde), en yakın kenar, eviye / ocak
  let en = null, m = 12, nk = null, r = 1e9;
  IS.d.kenarlar.forEach(e => { if (!e.sec) return; const u = isUzak(p, P(...e.a), P(...e.b)); if (u < m) { m = u; en = e } });
  const boy = en ? Math.hypot(P(...en.b)[0] - P(...en.a)[0], P(...en.b)[1] - P(...en.a)[1]) : 1e9;      // sıradan nokta az gerekir: kenarı kapatmasın, yakınlaşınca kolay seçilsin
  IS.d.noktalar.forEach(n => { const q = P(n.x, n.y), u = Math.hypot(p[0] - q[0], p[1] - q[1]); if (u < r && u <= (n.isaret || n.supheli ? 9 : Math.min(6, 3 + IS.gor.z, boy / 8))) { r = u; nk = n } });
  if (nk) return {nokta: nk.ad};
  const k = m > 5 && [...IS.d.kesimler, ...IS.d.bekleyen].find(k => k.yazi != null && isIcinde(p, k.yol.map(q => P(...q))));
  return k ? {oge: k.yazi} : en ? {kenar: en.ad} : null
}
const isYer = ev => { const r = $("iscizim").firstElementChild.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top] };
function isUzer() {                                         // tıklanacak yeri önceden göster
  $("iscizim").classList.toggle("koyuyor", !!IS.koy); if (IS.koy) return bsUzer(); if (IS.tasi && IS.tasi.basladi) return;
  const kap = $("iscizim"), v = IS.fare && IS.d && !IS.kaydi ? isBul(isYer(IS.fare)) : null, k = v && isBulunan(v);
  kap.querySelectorAll(".uzer").forEach(x => x !== k && x.classList.remove("uzer")); if (k) k.classList.add("uzer");
  kap.classList.toggle("uzerinde", !!k); if (bsUyariT) return; $("isipucu").classList.toggle("dolu", !!k);
  $("isipucu").textContent = k ? k.getAttribute("aria-label") : IS.gor.z > 1 ? "Sürükleyip kaydırın" : "Tekerlekle ya da + ile yakınlaştırın"
}

// ── form parçaları ──
const isDug = (yap, yazi, on, ek = "") => `<button type="button" data-yap='${esc(JSON.stringify(yap)).replace(/'/g, "&#39;")}' class="${on ? "on" : ""}" aria-pressed="${!!on}" ${ek}>${yazi}</button>`;
const isSeg = (ad, l) => `<div class="seg" role="group" aria-label="${ad}">${l.join("")}</div>`;
const isAlan = (f, ad, mm, ek = {}) => `<label class="a"><span>${ad}${ek.not ? `<small>${ek.not}</small>` : ""}</span><span class="g"><input data-f="${f}" inputmode="decimal" autocomplete="off" value="${ek.yazi != null ? esc(ek.yazi) : isYaz(mm)}" placeholder="${ek.ornek || ""}"><i>${ek.birimsiz ? "" : IS.birim}</i></span></label>`;
const isBolum = (ad, ic) => `<section><h3>${ad}</h3>${ic}</section>`;
const isGizli = (ad, ic, acik) => `<details ${acik ? "open" : ""} data-ac="${ad}"><summary>${ad}</summary>${ic}</details>`;
function isOgeYazi(o) {
  const b = v => isYaz(v), k = o.w ? `${b(o.w)}×${b(o.h)}` : "ölçüsü bekleniyor";
  if (o.tur === "eviye" || o.tur === "ocak") return `${AD[o.tur]} ${k}${o.montaj ? (o.montaj === "alttan" ? ", alttan" : ", üstten") : ""} · ` + (o.yer ? `lazer noktası ${o.yer}` : `${o.yan === "soldan" ? "soldan" : "sağdan"} ${b(o.bas)}` + (o.dolap ? `, dolap ${b(o.dolap)}${o.kay ? `, ${b(Math.abs(o.kay))} ${o.kay > 0 ? "sağa" : "sola"}` : ""}` : " (ortası)")) + (o.onden != null ? `, önden ${b(o.onden)}` : "");
  if (o.tur === "priz") return `Priz ${o.adet ? o.adet + " kutulu" : k} · soldan ${b(o.sol)}, ${o.neden === "ustten" ? "üstten" : "tezgahtan"} ${b(o.dik)}`;
  if (o.tur === "pencere") return `Pencere ${b(o.w)}${o.h ? "×" + b(o.h) : ""} · soldan ${b(o.sol)}, ${o.alt ? "tezgahtan " + b(o.alt) : "tezgaha kadar"}`;
  if (o.tur === "kertik") return `Kertik ${k} · soldan ${b(o.sol)}`;
  if (o.tur === "davlumbaz") return `Davlumbaz ${b(o.w)} · soldan ${b(o.sol)}`;
  if (o.tur === "ek_parca") return `Ek parça ${o.adet > 1 ? o.adet + " adet " : ""}${k}${o.h2 ? "/" + b(o.h2) : ""}` + [o.ad && esc(o.ad), o.delik && o.delik.length && o.delik.length + " delik", o.kose && o.kose.length && (o.kose.every(q => q.tur === "oyuk") ? "kenarı oyuk" : "köşesi kesik"), o.gonye && o.gonye.length && "45° " + o.gonye.map(y => YAN_AD[y]).join(", "), o.cila && Object.keys(o.cila).length && "cila " + Object.keys(o.cila).map(y => YAN_AD[y]).join(", ")].filter(Boolean).map((x, i) => (i ? ", " : " · ") + x).join("");
  if (o.tur === "ek_tezgah") return `Ek tezgah ${b(o.w)}${o.w2 ? "/" + b(o.w2) : ""}×${b(o.h)}`;
  return esc(o.yazi)
}
const YAN_AD = {alt: "alt", ust: "üst", ust_sag: "üst (sağdan)", sol: "sol", sag: "sağ", kertik: "oyuk"}, YANLAR = [["alt", "Alt"], ["ust", "Üst"], ["sol", "Sol"], ["sag", "Sağ"]];
const isListe = l => l.map(o => `<div class="oge"><span>${isOgeYazi(o)}</span>${AD[o.tur] ? isDug({y: "duzelt", s: o.yazi}, "Düzelt", false, 'aria-label="' + AD[o.tur] + ' düzelt"') : ""}${isDug({y: "sil", s: o.yazi}, "Sil")}</div>`).join("");
function isUcSor(adlar) {                                   // uçlar birlikte cevaplanır; hepsi seçilince nota yazılır
  return `<p class="mut">Duvara ya da dolaba dayanan uç düz, açıkta kalan uç alınlı kesilir.</p>` + adlar.map(ad => { const e = isKenar(ad); return `<div class="uc"><button type="button" class="link" data-yap='${JSON.stringify({y: "kenar", ad})}'>Kenar ${ad} <small>${isBirimli(e.u)}</small></button>${isSeg("Kenar " + ad, [isDug({y: "uc", ad, v: false}, "Duvar / dolap", IS.uc[ad] === false), isDug({y: "uc", ad, v: true}, "Açıkta", IS.uc[ad] === true)])}</div>` }).join("")
}

// ── formlar ──
function isForm() {
  if (IS.tutForm) { IS.tutForm = "bekler"; return }          // odak sıradaki kutuya geçmeden ya da basılan düğme bırakılmadan form yenilenmez
  const kap = $("isform"), odak = document.activeElement, f = odak && kap.contains(odak) && odak.dataset.f, dug = odak && kap.contains(odak) && odak.dataset.yap, sec = f && [odak.selectionStart, odak.selectionEnd], acik = [...kap.querySelectorAll("details[open]")].map(x => x.dataset.ac);
  const ic = IS.koy ? bsKoyKart() : IS.form && IS.form.basit ? bsKart() : !IS.sec ? (IS.form && !IS.form.kenar ? isOgeForm() : adForm()) : IS.sec.t === "kenar" ? isKenarForm(isKenar(IS.sec.ad)) : isNoktaForm(IS.d.noktalar.find(n => n.ad === IS.sec.ad));
  bsCubuk(); adCubuk();
  kap.innerHTML = `<div class="hata ${IS.hata ? "" : "gizli"}" id="ishata" role="alert">${esc(IS.hata)}</div>` + ic;
  kap.querySelectorAll("details").forEach(x => { if (acik.includes(x.dataset.ac)) x.open = true });
  Object.entries(IS.taslak).forEach(([k, v]) => { const y = kap.querySelector(`[data-f="${k}"]`); if (y) y.value = v });          // henüz kaydedilmemiş yazılar
  const y = f && kap.querySelector(`[data-f="${f}"]`); if (y) { y.focus(); if (f in IS.taslak || f.startsWith("o:")) y.setSelectionRange(...sec); else y.select() }
  const z = dug && [...kap.querySelectorAll("[data-yap]")].find(b => b.dataset.yap === dug); if (z) z.focus({preventScroll: true})      // klavyeyle gezen, düğmedeyken yerini kaybetmesin
}
const isBaslik = (ad, alt) => `<div class="isbas"><div><b>${ad}</b><small>${alt}</small></div>${IS.form ? "" : isDug({y: "genel"}, "Tamam", false, 'data-ana="1"')}</div>`;
function isNoktaForm(n) {
  const v = n.nota ? "isaret" : "oto", no = IS.d.noktalar.map(x => x.ad), i = no.indexOf(n.ad), var_ = (a, b) => IS.d.duvar_cizgileri.some(c => c.k.includes(a) && c.k.includes(b));
  const egik = [[no[i - 1], n.ad], [n.ad, no[i + 1]]].filter(([a, b]) => a && b);
  return isBaslik("Nokta " + esc(n.ad), n.isaret ? "İşaret sayılıyor, tezgah kenarına katılmıyor" : "Tezgah kenarının noktası") +
    `<p class="mut">Ustanın eviye, ocak ya da priz yeri için aldığı nokta "işaret"tir. Tezgahın gerçek köşesi ya da oyuğuysa "tezgah kenarı" seçin.</p>` +
    isSeg("Nokta türü", [isDug({y: "nokta", adlar: [n.ad], v: "oto"}, "Kendiliğinden", v === "oto"), isDug({y: "nokta", adlar: [n.ad], v: "isaret"}, "İşaret", v === "isaret"), isDug({y: "nokta", adlar: [n.ad], v: "kenar_nokta"}, "Tezgah kenarı", false)]) +
    isGizli("Köşede eğik duvar var", `<p class="mut">Tezgahın köşesini kısa, eğik bir duvar kesiyorsa o duvarın iki noktasını seçin; köşe bu çizgide biter.</p>` + isSeg("Eğik duvarın noktaları", egik.map(([a, b]) => isDug({y: "egik", k: [a, b], v: !var_(a, b)}, `${esc(a)}-${esc(b)}`, var_(a, b)))), egik.some(k => var_(...k)))
}
const isYerDug = t => IS.d.yerler.map(y => isDug({y: "yeni", tur: t, yer: y}, `İşaretli yere koy (${y})`)).join("");
// kenarın iki ucu: [ad, nerede, sıra] (sıra 0: kenarın başı, 1: sonu). Yan kenarda arka ve ön, ötekilerde çizimde yazan SOL ve SAĞ.
function isPayUc(e) {
  if (e.pay_uc) return [["Arkadan", "duvar tarafı", e.pay_uc[0]], ["Önden", "mutfak tarafı", e.pay_uc[1]]];
  const u = p => Math.hypot(e.sol[0] - p[0], e.sol[1] - p[1]), s = u(e.a) <= u(e.b) ? 0 : 1; return [["Sol uçta", "çizimdeki SOL", s], ["Sağ uçta", "çizimdeki SAĞ", 1 - s]]
}
function isPayYazi(e) {                                     // bu kenara özel pay, yazıyla
  const m = e.satir.tasma.mm, b = v => `${isYaz(Math.abs(v))} ${IS.birim}`, y = v => v < 0 ? "içeri" : "dışarı"; if (m[0] === m[1]) return `${b(m[0])} ${y(m[0])}`;
  const l = isPayUc(e).map(([ad, , i]) => [ad.toLocaleLowerCase("tr"), m[i]]), tek = m[0] * m[1] >= 0;
  return l.map(([ad, v]) => `${ad} ${b(v)}${tek ? "" : " " + y(v)}`).join(", ") + (tek ? " " + y(m[0] + m[1]) : "")
}
const isPayYon = e => IS.tasma || (e.satir.tasma ? (e.satir.tasma.mm[0] + e.satir.tasma.mm[1] < 0 ? "ic" : "dis") : "genel");
function isPayAlan(e, yon) {
  const m = e.satir.tasma && e.satir.tasma.mm, v = i => m && (m[0] + m[1] < 0) === (yon === "ic") ? (yon === "ic" ? -m[i] : m[i]) : null, ad = yon === "dis" ? "Dışarı" : "İçeri";
  if (e.basamak || !e.pay_uc && IS.cift !== e.ad && !(m && m[0] !== m[1])) return isAlan("k:tasma", ad, v(0), {not: "yalnız bu kenar"}) + (e.basamak ? "" : `<div class="ekle">${isDug({y: "cift"}, "İki ucu farklı")}</div>`);
  return isPayUc(e).map(([uc, yer, i]) => isAlan("k:pay_" + i, `${uc} ${ad.toLocaleLowerCase("tr")}`, v(i), {not: yer})).join("") + `<p class="mut">Tek kutuyu doldurursanız öbür uç da aynı olur.${IS.birim === "cm" ? " 4 mm için 0,4 yazın." : ""}</p>`
}
function isKenarForm(e) {
  const d = IS.d, g = d.genel, o = [isBaslik("Kenar " + e.ad, `${isTur(e)} · lazer ${isBirimli(e.ham_u)}, kesim ${isBirimli(e.u)}`)];
  if (IS.form) return o[0] + isOgeForm();
  if (!e.basamak) {
    const cevapsiz = d.uclar_belli ? [] : d.kenarlar.filter(x => x.uc && x.sec).map(x => x.ad);
    o.push(isBolum("Bu kenar nereye bakıyor?", cevapsiz.length ? isUcSor([...new Set([e.ad, ...cevapsiz])]) : isSeg("Kenar türü", [isDug({y: "tur", v: false}, "Duvara / dolaba", !e.on && (d.uclar_belli || !e.uc)), isDug({y: "tur", v: true}, "Açıkta (alınlı)", e.on)])))
  }
  const genel = e.on || e.basamak && e.pay > 0 ? `${isBirimli(g.on_tasma ?? 10)} dışarı` : g.duvar_payi != null ? `${isBirimli(g.duvar_payi)} içeri` : "kendiliğinden", yon = isPayYon(e);
  o.push(isBolum("Pay", isSeg("Pay", [isDug({y: "tasma", v: "genel"}, `Genel: ${genel}`, yon === "genel"), isDug({y: "tasma", v: "dis"}, "Dışarı +", yon === "dis"), isDug({y: "tasma", v: "ic"}, "İçeri −", yon === "ic")]) + (yon === "genel" ? "" : isPayAlan(e, yon))));
  if (e.basamak) return o.concat(isPanelBolum(e)).join("");
  const l = d.ogeler.filter(x => x.kenar === e.ad && AD[x.tur]), uzat = isAlan("k:uzat", "Ölçüden uzun yap", e.satir.uzat && e.satir.uzat.mm);
  if (e.on) {
    o.push(isBolum("Üzerindekiler", isListe(l) + `<div class="ekle">${isDug({y: "yeni", tur: "eviye"}, "+ Eviye")}${isDug({y: "yeni", tur: "ocak"}, "+ Ocak")}</div>`));
    const a = e.satir.ayak || {};
    o.push(isGizli("Nadir gerekenler", isAlan("k:kenar_alin", "Alın yüksekliği", e.satir.kenar_alin && e.satir.kenar_alin.mm, {not: "bu kenarda daha derinse"}) + isAlan("k:ayak_w", "Ayak eni", a.w, {not: "yere inen parça"}) + isAlan("k:ayak_h", "Ayak boyu", a.h) + uzat, e.satir.kenar_alin || e.satir.ayak || e.satir.uzat))
  } else {
    if (e.panel) {
      o.push(isPanelBolum(e));
      if (!e.panel.yok) o.push(isBolum("Paneldekiler", isListe(l) + `<div class="ekle">${["priz", "pencere", "kertik", "davlumbaz"].map(x => isDug({y: "yeni", tur: x}, "+ " + AD[x])).join("")}</div>`), isCilaBolum(e))
    } else if (e.duvar) o.push(`<p class="mut">Bu duvara panel gelecekse önce "Duvarlar" adımında "Panel"i seçin; priz ve pencere sonra buradan eklenir.</p>`);
    const c = e.satir.cila || {}, bolunur = d.uclar_belli && e.adlar.length > 2;
    o.push(isGizli("Nadir gerekenler", (e.uc ? isSeg("Uç", [isDug({y: "dik", v: false}, "Uç ölçüldüğü gibi", !e.satir.dik), isDug({y: "dik", v: true}, "Uç duvara dik", !!e.satir.dik)]) : "") + uzat +
      (bolunur ? `<div class="a"><span>Yalnız bir kısmı açıktaysa<small>hangi noktalar arası</small></span></div><div class="ekle"><select id="kbas" aria-label="Başlangıç noktası">${e.adlar.map(n => `<option>${n}</option>`).join("")}</select><select id="kson" aria-label="Bitiş noktası">${e.adlar.map((n, i) => `<option ${i === 1 ? "selected" : ""}>${n}</option>`).join("")}</select>${isDug({y: "kismi"}, "Bu kısım açıkta")}</div>` : ""), e.satir.dik || e.satir.uzat))
  }
  return o.join("")
}
// duvarın paneli: var / yok, yüksekliği, boyu. Basamakta köşe dönüşü parçasıdır.
const isPanelUcu = p => [p.sol45 && p.sag45 ? "iki ucu 45°" : p.sol45 ? "sol ucu 45°" : p.sag45 ? "sağ ucu 45°" : "", p.dayali && !p.boylar.length ? `yandaki panele dayanır, ${isBirimli(IS.d.genel.panel_kal_son)} kısa` : ""].filter(Boolean).join(", ");
function isPanelBolum(e) {
  const g = IS.d.genel, p = e.panel, h = e.satir.panel_h, bo = e.satir.panel_boy; if (!p) return "";
  return isBolum(e.basamak ? "Köşe dönüşü paneli" : "Duvar paneli", isSeg("Duvar paneli", [isDug({y: "panel", v: false}, "Panel var", !p.yok), isDug({y: "panel", v: true}, "Panel yok", p.yok)]) + (p.yok ? "" : (isPanelUcu(p) ? `<p class="mut">Boyu ${isBirimli(p.u)}: ${isPanelUcu(p)}.</p>` : "") +
    isAlan("k:h_sol", "Yükseklik, sol uç", h && h.sol, {ornek: isYaz(p.h + g.kalinlik_dus), not: g.kalinlik_dus ? `${isBirimli(g.kalinlik_dus)} düşülür` : "boşsa genel"}) + isAlan("k:h_sag", "Yükseklik, sağ uç", h && h.sag, {ornek: isYaz(h ? h.sol : p.h + g.kalinlik_dus)}) +
    isAlan("k:boylar", "Panel boyu", null, {yazi: bo ? bo.boylar.map(isYaz).join(" + ") : "", ornek: isKisa(p.u), not: "birden çoksa + ile, soldan"})))
}
function isCilaBolum(e) {                                    // çizimde 'i' ile yazılır; yanındaki sayı cilalı boydur
  const c = e.satir.cila || {}, bo = e.satir.panel_boy, oyuk = c.kertik || bo && bo.boylar.reduce((a, b) => a + b, 0) < e.panel.u - 150 || IS.d.ogeler.some(x => x.kenar === e.ad && (x.tur === "kertik" || x.tur === "pencere"));
  return isGizli("Cilalı kenarlar", `<p class="mut">Görünen kenarlar. Yazılan kenar final çizimde "i" ile işaretlenir.</p>` + isSeg("Cilalı kenarlar", [isDug({y: "cila", a: "sol"}, "Sol", c.sol), isDug({y: "cila", a: "sag"}, "Sağ", c.sag), isDug({y: "cila", a: "ust_tam"}, "Üstün tamamı", c.ust_tam), ...(oyuk ? [isDug({y: "cila", a: "kertik"}, "Oyuk kenarları", c.kertik)] : [])]) +
    (c.ust_tam ? "" : isAlan("k:cila_ust", "Üstte soldan", c.ust || null, {not: "yalnız bir kısmı cilalıysa"}) + isAlan("k:cila_ust_sag", "Üstte sağdan", c.ust_sag || null, {not: "yalnız bir kısmı cilalıysa"})) +
    (c.sol ? isAlan("k:cila_sol_boy", "Sol kenarda cilalı boy", c.sol_boy || null, {not: "üstten aşağı; boşsa tamamı"}) : "") + (c.sag ? isAlan("k:cila_sag_boy", "Sağ kenarda cilalı boy", c.sag_boy || null, {not: "üstten aşağı; boşsa tamamı"}) : ""), !!e.satir.cila)
}
// ek parça: dikdörtgen ya da yamuk; delik, kesik köşe, 45° ve cilalı kenarlar isteğe bağlı
function isParcaForm(v) {
  const D = (k, i, alan, l) => isSeg("Köşe", l.map(([d, y]) => isDug({y: "ekyaz", k, i, alan, d}, y, v[k][i][alan] === d))), N = (k, i, l) => l.map(([a, ad, not]) => isAlan(`o:${k}.${i}.${a}`, ad, v[k][i][a], {not})).join("");
  return isParcaCiz(v) + `<label class="a"><span>Adet</span><span class="g"><input data-f="o:adet" inputmode="numeric" value="${v.adet ?? 1}"><i></i></span></label>` + isAlan("o:w", "Boyu", v.w, {not: "soldan sağa"}) + isAlan("o:h", "Eni", v.h, {not: "alttan üste"}) + isAlan("o:h2", "Sağ uçtaki en", v.h2, {not: "farklıysa"}) +
    isAlan("o:ad", "Parçanın yeri", null, {yazi: v.ad || "", birimsiz: 1, not: "çizimde yazar, ör. pencere sol"}) +
    isSeg("Nereye gelecek", [isDug({y: "o", k: "duvar", d: false}, "Serbest parça", !v.duvar), isDug({y: "o", k: "duvar", d: true}, "Duvara, altı tezgaha oturur", !!v.duvar)]) +
    `<div class="a"><span>45° birleşen kenarlar</span></div>` + isSeg("45° kenarlar", [...YANLAR, ...(v.kose.length ? [["kertik", "Oyuk"]] : [])].map(([d, y]) => isDug({y: "ekgonye", d}, y, v.gonye.includes(d)))) +
    `<div class="a"><span>Cilalı kenarlar</span></div>` + isSeg("Cilalı kenarlar", [...YANLAR, ...(v.kose.length ? [["kertik", "Oyuk"]] : [])].map(([d, y]) => isDug({y: "ekcila", d}, y, !!v.cila[d]))) +
    Object.keys(v.cila).filter(k => k !== "kertik").map(k => isAlan(`o:cila.${k}.0`, `Cilalı boy, ${YAN_AD[k]}`, v.cila[k][0], {not: k === "sol" || k === "sag" ? "üstten aşağı; boşsa tamamı" : "boşsa tamamı"}) +
      (k === "ust" && !v.cila.ust_sag || k === "alt" ? isSeg("Nereden", [["soldan", "Soldan"], ["sagdan", "Sağdan"]].map(([d, y]) => isDug({y: "ekyaz", k: "cila", i: k, alan: 1, d}, y, (v.cila[k][1] || "soldan") === d))) : "")).join("") +
    v.delik.map((q, i) => `<div class="ekp"><div class="oge"><span><b>${i + 1}. delik</b></span>${isDug({y: "eksil", k: "delik", i}, "Sil")}</div>${N("delik", i, [["w", "Eni"], ["h", "Boyu"], ["r", "Köşe yarıçapı", "boşsa keskin"], ["sol", "Soldan", "parçanın sol kenarından"], ["alt", "Alttan", "parçanın alt kenarından"]])}</div>`).join("") +
    v.kose.map((q, i) => `<div class="ekp"><div class="oge"><span><b>${q.tur === "oyuk" ? "Kenar oyuğu" : "Köşe kesiği"}</b></span>${isDug({y: "eksil", k: "kose", i}, "Sil")}</div>${q.tur === "oyuk" ? D("kose", i, "yan", [["ust", "Üst kenar"], ["alt", "Alt kenar"], ["sol", "Sol kenar"], ["sag", "Sağ kenar"]]) + N("kose", i, [q.yan === "ust" || q.yan === "alt" ? ["yer", "Soldan", "oyuğun başladığı yer"] : ["yer", "Alttan", "oyuğun başladığı yer"]])
      : D("kose", i, "tur", [["kertik", "Dik oyuk"], ["kose", "Eğik (pah)"]]) + D("kose", i, "yan", [["sol", "Sol"], ["sag", "Sağ"]]) + D("kose", i, "dik", [["ust", "Üst"], ["alt", "Alt"]])}${N("kose", i, [["w", "Eni"], ["h", "Boyu"]])}</div>`).join("") +
    `<div class="ekle">${isDug({y: "eksatir", k: "delik"}, "+ Delik")}${isDug({y: "eksatir", k: "kose"}, "+ Köşe kesiği")}${isDug({y: "eksatir", k: "kose", oyuk: true}, "+ Kenar oyuğu")}</div>`
}
function isParcaCiz(v) {                                     // yazdıkça parçanın görünüşü
  const {w, h} = v, h2 = v.h2 || h; if (!(w > 0 && h > 0 && h2 > 0)) return '<div id="ekcizim"></div>';
  const H = Math.max(h, h2), s = Math.min(270 / w, 130 / H), x = a => (12 + a * s).toFixed(1), y = b => (12 + (H - b) * s).toFixed(1), n = q => q > 0 ? q : 0, kir = (yan, dik) => v.kose.find(q => q.yan === yan && q.dik === dik && q.w > 0 && q.h > 0 && q.w < w && q.h < Math.min(h, h2));
  const kos = (yan, dik) => { const q = kir(yan, dik), X = yan === "sol" ? 0 : w, Y = dik === "alt" ? 0 : yan === "sol" ? h : h2; if (!q) return [[X, Y]]; const i = [X + (yan === "sol" ? q.w : -q.w), Y], j = [X, Y + (dik === "alt" ? q.h : -q.h)], m = q.tur === "kertik" ? [[i[0], j[1]]] : []; return (yan === "sol") === (dik === "alt") ? [j, ...m, i] : [i, ...m, j] };
  const oy = yan => v.kose.filter(q => q.tur === "oyuk" && q.yan === yan && q.yer >= 0 && q.w > 0 && q.h > 0 && (yan === "ust" || yan === "alt" ? q.yer + q.w < w && q.h < Math.min(h, h2) : q.yer + q.h < (yan === "sol" ? h : h2) && q.w < w)).sort((a, b) => (yan === "alt" || yan === "sag" ? 1 : -1) * (a.yer - b.yer)).flatMap(({yer: k, w: a, h: b}) => { const t = g => h + (h2 - h) * g / w, d = Math.min(t(k), t(k + a)) - b;
    return yan === "alt" ? [[k, 0], [k, b], [k + a, b], [k + a, 0]] : yan === "sag" ? [[w, k], [w - a, k], [w - a, k + b], [w, k + b]] : yan === "ust" ? [[k + a, t(k + a)], [k + a, d], [k, d], [k, t(k)]] : [[0, k + b], [a, k + b], [a, k], [0, k]] });
  const yol = [...kos("sol", "alt"), ...oy("alt"), ...kos("sag", "alt"), ...oy("sag"), ...kos("sag", "ust"), ...oy("ust"), ...kos("sol", "ust"), ...oy("sol")].map(([a, b]) => x(a) + "," + y(b)).join(" "), U = {alt: [0, 0, w, 0], ust: [0, h, w, h2], sol: [0, 0, 0, h], sag: [w, 0, w, h2]};
  const cizgi = (l, c) => l.filter(k => U[k]).map(k => { const [a, b, e, f] = U[k]; return `<line x1="${x(a)}" y1="${y(b)}" x2="${x(e)}" y2="${y(f)}" class="${c}"/>` }).join("");
  return `<div id="ekcizim"><svg viewBox="0 0 ${(w * s + 24).toFixed(0)} ${(H * s + 24).toFixed(0)}" width="${(w * s + 24).toFixed(0)}" height="${(H * s + 24).toFixed(0)}" role="img" aria-label="Parçanın görünüşü"><polygon points="${yol}" class="tas"/>${v.delik.filter(q => q.w > 0 && q.h > 0).map(q => `<rect x="${x(n(q.sol))}" y="${y(n(q.alt) + q.h)}" width="${(q.w * s).toFixed(1)}" height="${(q.h * s).toFixed(1)}" rx="${(n(q.r) * s).toFixed(1)}" class="dlk"/>`).join("")}${cizgi(Object.keys(v.cila).filter(k => k !== "ust_sag"), "cil")}${cizgi(v.gonye, "gon")}</svg>${v.gonye.length || Object.keys(v.cila).length ? `<small>${v.gonye.length ? '<b class="gon">45°</b> ' : ""}${Object.keys(v.cila).length ? '<b class="cil">cilalı</b>' : ""}</small>` : ""}</div>`
}
function isOgeForm() {
  const f = IS.form, v = f.v, t = f.tur, ev = t === "eviye" || t === "ocak", A = (k, ad, ek) => isAlan("o:" + k, ad, v[k], ek), S = (k, ad, l) => isSeg(ad, l.map(([d, y]) => isDug({y: "o", k, d}, y, v[k] === d))), o = [];
  if (ev) {
    const mod = [["dolap", "Dolabından"], ["orta", "Ortasından"]]; if (IS.d.yerler.length || v.yer) mod.push(["yer", "Lazer noktasından"]);
    o.push(`<div class="a"><span>Yeri neresinden ölçülmüş?</span></div>` + S("mod", "Yer", f.kenar ? mod : mod.slice(2)));
    if (v.mod === "yer") o.push(`<label class="a"><span>Nokta<small>8-9: ortası, 32+606: 32'den 606 mm</small></span><span class="g"><input data-f="o:yer" value="${esc(v.yer || "")}" list="isyerler"><i></i></span></label><datalist id="isyerler">${IS.d.yerler.map(y => `<option value="${y}">`).join("")}</datalist>`);
    else o.push(S("yan", "Hangi uçtan", [["soldan", "Soldan"], ["sagdan", "Sağdan"]]) + (v.mod === "dolap" ? A("bas", "Dolabın başladığı yer", {not: "çizimdeki SOL / SAĞ ucundan"}) + A("dolap", "Dolabın eni") + A("kay", "Dolabın ortasından kaydır", {not: "gerekirse"}) + (v.kay ? S("kayYon", "Kaydırma yönü", [["sola", "Sola"], ["saga", "Sağa"]]) : "") : A("bas", AD[t] + " ortasının yeri", {not: "çizimdeki SOL / SAĞ ucundan"})));
    o.push(A("w", "Kesim eni", {not: "sağdan sola"}) + A("h", "Kesim boyu", {not: "önden arkaya"}) + A("onden", "Önden", {not: "taşın ön kenarından kesime; boşsa uygulama yerleştirir"}) + A("r", "Köşe yarıçapı", {ornek: isYaz(10)}) + (t === "eviye" ? S("montaj", "Montaj", [["alttan", "Alttan takılır"], ["ustten", "Üstten oturur"]]) : ""));
    if (v.mod !== "yer") o.push(`<p class="mut">Kesim ölçüsünü henüz bilmiyorsanız boş bırakın: yeri kesik çizgiyle gösterilir, sonra tamamlarsınız.</p>`)
  } else if (t === "priz") {
    o.push(`<div class="a"><span>Kaç kutulu?</span></div>` + isSeg("Priz sayısı", [1, 2, 3, 4].map(n => isDug({y: "o", k: "adet", d: n}, n, v.adet === n)).concat(isDug({y: "o", k: "adet", d: null}, "Özel", !v.adet))) + (v.adet ? "" : A("w", "Delik eni") + A("h", "Delik boyu")) + A("sol", "Soldan", {not: "panelin sol ucundan"}) +
      S("neden", "Yükseklik nereden", [["ustten", "Panelin üstünden"], ["tezgahtan", "Tezgahtan"]]) + A("dik", v.neden === "ustten" ? "Üstten" : "Tezgahtan"))
  } else if (t === "pencere") o.push(A("w", "Pencere eni") + A("sol", "Soldan", {not: "panelin sol ucundan"}) + A("alt", "Tezgahtan yüksekliği", {not: "boşsa tezgaha kadar iner"}) + A("h", "Pencere boyu", {not: "boşsa panelin üstüne kadar"}));
  else if (t === "kertik") o.push(`<p class="mut">Panelin üst kenarından aşağı açılan oyuk (kolon, dolap gibi).</p>` + A("w", "Eni") + A("h", "Derinliği", {not: "üstten aşağı"}) + A("sol", "Soldan"));
  else if (t === "davlumbaz") o.push(A("w", "Davlumbaz eni") + A("sol", "Soldan", {not: "panelin sol ucundan"}) + A("h", "Panelden yukarı çıkıntı", {ornek: isYaz(200)}));
  else if (t === "ek_parca") o.push(isParcaForm(v));
  else if (t === "ek_tezgah") o.push(A("w", "Ön boyu") + A("w2", "Arka boyu", {not: "farklıysa"}) + A("h", "Derinliği") + `<div class="a"><span>Alınlı kenarları</span></div>` + isSeg("Alınlı kenarlar", [["on", "Ön"], ["sol", "Sol"], ["sag", "Sağ"], ["arka", "Arka"]].map(([d, y]) => isDug({y: "alin", d}, y, v.alin.includes(d)))));
  return (f.kenar ? "" : isBaslik(AD[t], "")) + isBolum(f.yazi != null ? AD[t] + " düzelt" : AD[t] + " ekle", o.join("") + `<div class="ekle">${isDug({y: "kaydet"}, f.yazi != null ? "Kaydet" : "Ekle", false, 'data-ana="1"')}${isDug({y: "vazgec"}, "Vazgeç")}</div>`)
}
function isYeni(tur, yer) {
  const v = tur === "eviye" || tur === "ocak" ? {mod: yer ? "yer" : "dolap", yan: "soldan", yer: yer || null, montaj: null, kayYon: "sola"} : tur === "priz" ? {adet: 2, neden: "ustten"} : tur === "ek_tezgah" ? {alin: ["on"]} : tur === "ek_parca" ? {adet: 1, gonye: [], cila: {}, delik: [], kose: [], ad: ""} : {};
  return {tur, kenar: yer || tur.startsWith("ek_") ? null : IS.sec.ad, v}
}
function isDuzelt(yazi, kagit) {
  const o = IS.d.ogeler.find(x => x.yazi === yazi); if (!o) return; if (bsMi(o.tur) && !kagit) return bsAc(yazi);
  const v = JSON.parse(JSON.stringify(o)); if (o.tur === "eviye" || o.tur === "ocak") Object.assign(v, {mod: o.yer ? "yer" : "dolap", bas: o.dolap ? o.bas : null, kay: o.kay ? Math.abs(o.kay) : null, kayYon: o.kay > 0 ? "saga" : "sola"});
  isSec(o.kenar ? {t: "kenar", ad: o.kenar} : null, {tur: o.tur, kenar: o.kenar || null, yazi, v})
}
async function isKaydet() {
  const f = IS.form, o = {...f.v, tur: f.tur, kenar: f.kenar}; ["k", "yazi"].forEach(k => delete o[k]);
  if ([o, ...(o.delik || []), ...(o.kose || []), ...Object.values(o.tur === "ek_parca" ? o.cila : {})].some(l => Object.values(l).some(x => typeof x === "number" && Number.isNaN(x)))) return isUyar("Sayı okunamadı; yalnız rakam yazın (ör. 62,5)");
  if (f.tur === "eviye" || f.tur === "ocak") {
    if (o.mod !== "yer") o.yer = null; else o.yer = String(o.yer || "").replace(/\s|–/g, m => m === "–" ? "-" : "");
    if (o.mod === "dolap" && !o.dolap) return isUyar("Dolabın eni yazılmamış"); if (o.mod === "orta") o.dolap = null;
    if (f.tur === "eviye" && o.w && !o.montaj) return isUyar("Eviye alttan mı takılıyor, üstten mi oturuyor? Kesimin yerini etkiler.");
    o.kay = o.kay ? (o.kayYon === "saga" ? o.kay : -o.kay) : 0
  }
  if (await isGonder(f.yazi != null ? {is: "degistir", yazi: f.yazi, oge: o} : {is: "ekle", oge: o})) isFormBitti()
}
const isFormBitti = () => { if (IS.form && bsMi(IS.form.tur)) return isSec(null); IS.form = null; IS.hata = ""; isCiz() };      // eviye / ocak bitince adıma, duvardaki parça bitince o duvara dönülür
function isUyar(m) { IS.hata = m; const h = $("ishata"); h.textContent = m; h.classList.remove("gizli"); h.scrollIntoView({block: "nearest"}) }

// ── olaylar ──
async function isYap(a) {
  if (a.y.startsWith("bs-")) return bsYap(a);
  const e = IS.sec && IS.sec.t === "kenar" && isKenar(IS.sec.ad), k = (alan, deger) => isGonder({is: "kenar", kenar: e.ad, alan, deger});
  if (a.y !== "tasma" && a.y !== "cift") IS.tasma = null; if (a.y !== "arka") IS.arka = null;
  switch (a.y) {
    case "genel": return isYarimForm() || isSec(null);
    case "adim": return adGit(a.i);
    case "onsec": return bsKoy(null);
    case "duvarpanel": return isGonder({is: "kenar", kenar: a.ad, alan: "panel_yok", deger: a.v});
    case "kenar": return isSec({t: "kenar", ad: a.ad});
    case "genelyaz": return isGonder({is: "genel", alan: a.alan, deger: a.v});
    case "nokta": return isGonder({is: "nokta", adlar: a.adlar, tur: a.v});
    case "geri": return $("isgeri").click();
    case "egik": return isGonder({is: "duvar_cizgi", k: a.k, deger: a.v});
    case "uc": {
      if (IS.d.uclar_belli) return isGonder({is: "uclar", secim: {[a.ad]: a.v}});
      IS.uc[a.ad] = a.v; const l = [...new Set([...(e ? [e.ad] : []), ...IS.d.kenarlar.filter(x => x.uc && x.sec).map(x => x.ad)])];
      if (l.every(x => IS.uc[x] != null)) { const secim = Object.fromEntries(l.map(x => [x, IS.uc[x]])); if (await isGonder({is: "uclar", secim})) IS.uc = {}; return }
      return isForm()
    }
    case "tur": return isGonder({is: "uclar", secim: {[e.ad]: a.v}});
    case "kismi": return isGonder({is: "kismi", kenar: e.ad, bas: $("kbas").value, son: $("kson").value});
    case "tasma": if (a.v === "genel") { IS.tasma = null; return e.satir.tasma ? k("tasma", null) : isForm() } IS.tasma = a.v; isForm(); return $("isform").querySelector('[data-f="k:tasma"],[data-f^="k:pay_"]').focus();
    case "cift": { IS.tasma = isPayYon(e); IS.cift = e.ad; isForm(); return $("isform").querySelector('[data-f^="k:pay_"]').focus() }
    case "panel": return k("panel_yok", a.v);
    case "dik": return k("dik", a.v || null);
    case "cila": return isCila(e.ad, {[a.a]: !(e.satir.cila || {})[a.a], ...(a.a === "ust_tam" ? {ust: 0, ust_sag: 0} : {})});
    case "ekgonye": { const l = IS.form.v.gonye; IS.form.kirli = true; IS.form.v.gonye = l.includes(a.d) ? l.filter(x => x !== a.d) : [...l, a.d]; return isForm() }
    case "ekcila": { const c = IS.form.v.cila; IS.form.kirli = true; if (a.d === "ust") delete c.ust_sag; if (c[a.d]) delete c[a.d]; else c[a.d] = [null, null]; return isForm() }
    case "eksatir": IS.form.kirli = true; IS.form.v[a.k].push(a.k === "delik" ? {} : a.oyuk ? {tur: "oyuk", yan: "ust"} : {tur: "kertik", yan: "sol", dik: "ust"}); isForm(); return $("isform").querySelector(`[data-f="o:${a.k}.${IS.form.v[a.k].length - 1}.${a.oyuk ? "yer" : "w"}"]`).focus();
    case "eksil": IS.form.kirli = true; IS.form.v[a.k].splice(a.i, 1); if (a.k === "kose" && !IS.form.v.kose.length) { delete IS.form.v.cila.kertik; IS.form.v.gonye = IS.form.v.gonye.filter(x => x !== "kertik") } return isForm();
    case "ekyaz": IS.form.kirli = true; IS.form.v[a.k][a.i][a.alan] = a.d; return isForm();
    case "arka": if (a.v === "yok") return isGonder({is: "genel", alan: "arka", deger: {tur: "yok"}}); IS.arka = a.v; isForm(); return $("isform").querySelector('[data-f="g:arka_mm"]').focus();
    case "yeni": if (bsMi(a.tur) && !a.yer) return bsKoy(a.tur);
      if (bsMi(a.tur)) { IS.sec = null; IS.hata = ""; IS.taslak = {}; IS.form = {basit: true, tur: a.tur, kenar: null, yazi: null, eski: null, yer: a.yer, v: {w: null, h: null, r: null, montaj: null, x: null}}; return isCiz() }
      IS.hata = ""; IS.form = isYeni(a.tur, a.yer); if (!IS.form.kenar) IS.sec = null; isCiz(); { const i = $("isform").querySelector("input"); if (i) i.focus() } return;
    case "duzelt": return isDuzelt(a.s);
    case "sil": return isGonder({is: "sil", yazi: a.s});
    case "vazgec": return isFormBitti();
    case "kaydet": return isKaydet();
    case "calistir": return $("calistir").click();
    case "o": IS.form.kirli = true; if (a.k === "mod" && IS.form.v.mod !== a.d) IS.form.v.bas = null; IS.form.v[a.k] = a.d;      // dolabın başı ile ortası ayrı ölçü: eskisi yeni soruya cevap sayılmasın
    isForm(); return isHayalet();
    case "alin": { const l = IS.form.v.alin; IS.form.v.alin = l.includes(a.d) ? l.filter(x => x !== a.d) : [...l, a.d]; return isForm() }
  }
}
async function isAlanYaz(f, ham) {
  const [y, a] = f.split(":"), v = isOku(ham), e = IS.sec && IS.sec.t === "kenar" && isKenar(IS.sec.ad), al = n => { const i = $("isform").querySelector(`[data-f="${n}"]`); return i ? isOku(i.value) : null };
  if (y === "o") return;                                    // ekleme formu 'Ekle' ile gider
  if (a !== "is_adi" && a !== "parca_adi" && a !== "tas_ad" && a !== "boylar" && Number.isNaN(v)) return isUyar("Sayı okunamadı; yalnız rakam yazın (ör. 62,5)");
  if (y === "b") return bsAlan(a, v);
  const g = (alan, deger, ...f) => isGonder({is: "genel", alan, deger}, f.map(x => "g:" + x)), k = (alan, deger, ...f) => isGonder({is: "kenar", kenar: e.ad, alan, deger}, f.map(x => "k:" + x));
  if (y === "g") {
    if (a === "is_adi" || a === "parca_adi") return g(a, ham, a);
    if (a === "tas_ad" || a === "tas_mm") { const ad = $("isform").querySelector('[data-f="g:tas_ad"]').value.trim(), mm = al("g:tas_mm"); return !ad && mm == null ? g("tas", null, "tas_ad", "tas_mm") : mm == null ? isUyar("Taşın kalınlığını da yazın; ikisi birlikte kaydedilir") : g("tas", {ad, mm}, "tas_ad", "tas_mm") }
    if (a === "arka_mm") { const t = IS.arka || IS.d.genel.arka.tur; if (v == null) return isUyar("Yüksekliği yazın"); if (await g("arka", {tur: t, mm: v}, a)) { IS.arka = null; isForm() } return }
    if (a === "plaka_w" || a === "plaka_h") { const w = al("g:plaka_w"), h = al("g:plaka_h"), f = ["plaka_w", "plaka_h"]; return w == null && h == null ? g("plaka", null, ...f) : w == null || h == null ? null : g("plaka", [w, h], ...f) }
    return g(a, v, a)
  }
  if (a === "tasma" || a.startsWith("pay_")) {
    const yon = isPayYon(e) === "ic" ? -1 : 1, [x, z] = a === "tasma" ? [v, v] : [al("k:pay_0"), al("k:pay_1")], bos = x == null && z == null;
    if (await k("tasma", bos ? null : [(x ?? z) * yon, (z ?? x) * yon], ...(a === "tasma" ? [a] : ["pay_0", "pay_1"]))) { IS.tasma = null; isForm() } return
  }
  if (a === "ayak_w" || a === "ayak_h") { const w = al("k:ayak_w"), h = al("k:ayak_h"), f = ["ayak_w", "ayak_h"]; return w == null && h == null ? k("ayak", null, ...f) : w == null || h == null ? null : k("ayak", {w, h}, ...f) }
  if (a === "h_sol" || a === "h_sag") { const sol = al("k:h_sol"), sag = al("k:h_sag"), f = ["h_sol", "h_sag"]; return sol == null && sag == null ? k("panel_h", null, ...f) : k("panel_h", {sol: sol ?? sag, sag: sag ?? sol}, ...f) }
  if (a === "boylar") { const l = ham.split("+").map(isOku).filter(x => x != null); return l.some(Number.isNaN) ? isUyar("Panel boylarını 61,3 + 287,4 gibi yazın") : k("panel_boy", l.length ? l : null, a) }
  if (a.startsWith("cila_")) return isCila(e.ad, {[a.slice(5)]: v}, a);
  return k(a, v, a)
}
$("isform").addEventListener("click", ev => { const b = ev.target.closest("[data-yap]"); if (b) isYap(JSON.parse(b.dataset.yap)) });
$("isform").addEventListener("change", async ev => {
  const f = ev.target.dataset.f; if (!f) return; if (!f.startsWith("b:")) return isAlanYaz(f, ev.target.value);
  IS.tutForm = true; isAlanYaz(f, ev.target.value);          // bu kart sunucuyu beklemeden yenilenir: Tab ile geçilen kutu kaybolmasın
  await (isBasili || new Promise(r => setTimeout(r))); const b = IS.tutForm === "bekler"; IS.tutForm = false; if (b) isForm()
});
$("isform").addEventListener("input", ev => {
  const f = ev.target.dataset.f; if (!f) return; if (!f.startsWith("o:")) IS.taslak[f] = ev.target.value;
  if (f.startsWith("o:")) { IS.form.kirli = true; const k = f.slice(2), vardi = !!IS.form.v.kay, [l, i, alan] = k.split("."); if (alan) IS.form.v[l][i][alan] = isOku(ev.target.value); else IS.form.v[k] = k === "yer" || k === "ad" ? ev.target.value : k === "adet" ? (parseInt(ev.target.value) || null) : isOku(ev.target.value); if (k === "kay" && vardi !== !!IS.form.v.kay) isForm(); const c = $("ekcizim"); if (c && IS.form.tur === "ek_parca") c.outerHTML = isParcaCiz(IS.form.v); isHayalet() }
});
$("isform").addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.matches("input")) { ev.preventDefault(); if (ev.target.dataset.f.startsWith("o:")) isKaydet(); else ev.target.blur() } });
// yarım kalmış form, çizime ya da "+ Eviye"ye basınca silinmez
function isYarimForm() {
  const f = IS.form; if (!f) return false;
  if (f.kirli) { isUyar(`Yazdıklarınız silinmesin: önce "${f.yazi != null ? "Kaydet" : "Ekle"}" ya da "Vazgeç"e basın.`); return true }
  if (bsYarim(f)) { bsUyar(bsNeEksik(f)); return true }
  return false
}
const isTikla = h => { if (IS.koy) { const k = h.closest("[data-kenar]"), e = k && isKenar(k.dataset.kenar); if (e && (IS.koy.adim === "on" || e.on)) bsTikla(null, e); return } if (isYarimForm()) return; const k = h.closest("[data-kenar]"), n = h.closest("[data-nokta]"), o = h.closest("[data-oge]"); IS.tasma = IS.arka = null; if (k) isSec({t: "kenar", ad: k.dataset.kenar}); else if (n) isSec({t: "nokta", ad: n.dataset.nokta}); else if (o) isDuzelt(o.dataset.oge); else if (!IS.form) isSec(null) };
{
  const c = $("iscizim"); let sayfa = -1e9, yakin = -1e9, olcek = 1;
  c.addEventListener("click", ev => {
    if (!ev.detail) return isTikla(ev.target);              // klavye ya da ekran okuyucu
    if (IS.kaydi) { IS.kaydi = false; return isUzer() }      // sürükleme tıklama sayılmaz
    if (IS.d && IS.koy) return bsTikla(isYer(ev));
    if (IS.d) { const v = isBul(isYer(ev)); isTikla(v ? isBulunan(v) : c) }
  });
  c.addEventListener("keydown", ev => {
    if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); isTikla(ev.target) }
    else if (!ev.ctrlKey && !ev.metaKey && "+=-0".includes(ev.key)) { ev.preventDefault(); isYaklas(ev.key === "-" ? 1 / 1.5 : ev.key === "0" ? 0 : 1.5) }
  });
  c.addEventListener("focusin", ev => { const v = !IS.odakta && ev.target.matches(":focus-visible") && isAnahtar(ev.target); if (v && isGoster(v.kenar ? {t: "kenar", ad: v.kenar} : v.nokta ? {t: "nokta", ad: v.nokta} : null)) isCizim() });
  c.addEventListener("pointerdown", ev => { if (ev.button > 1 || !IS.d) return; if (ev.button) ev.preventDefault(); IS.kaydi = false; IS.fare = ev.pointerType === "touch" ? null : ev; if (bsTut(ev)) return; IS.tut = {x: ev.clientX, y: ev.clientY, gx: IS.gor.x, gy: IS.gor.y} });
  c.addEventListener("pointermove", ev => {
    IS.fare = ev.pointerType === "touch" ? null : ev; const t = IS.tut; if (!IS.d) return;
    if (IS.tasi) { if (ev.buttons) return bsTasi(ev); bsBitir(true) }
    if (t && !ev.buttons) IS.tut = null;
    else if (t) {
      const dx = ev.clientX - t.x, dy = ev.clientY - t.y; if (!IS.kaydi && Math.hypot(dx, dy) < 6) return;
      if (!IS.kaydi) { IS.kaydi = true; c.setPointerCapture(ev.pointerId); c.classList.add("suruk") }
      IS.gor.x = t.gx - dx / IS.kadraj.s; IS.gor.y = t.gy + dy / IS.kadraj.s; return isCizim()
    }
    isUzer()
  });
  ["pointerup", "pointercancel"].forEach(t => c.addEventListener(t, () => { if (IS.tasi) bsBitir(t === "pointercancel"); IS.tut = null; c.classList.remove("suruk"); setTimeout(() => { if (!IS.tut) IS.kaydi = false }, 30) }));
  c.addEventListener("pointerleave", () => { IS.fare = null; if (IS.d) isUzer() });
  // tekerlek yakınlaştırır; sayfa kaydırılırken fare çizimin üstüne gelirse sayfa kaymayı sürdürür
  c.addEventListener("wheel", ev => {
    if (!IS.d) return;
    const kis = ev.ctrlKey || ev.metaKey, z = IS.gor.z, dy = ev.deltaY * (ev.deltaMode ? 16 : 1), ust = c.getBoundingClientRect().top < document.querySelector("header").getBoundingClientRect().bottom;
    if (!kis && ev.timeStamp - yakin > 300 && (ev.timeStamp - sayfa < 300 || z <= 1 && (dy > 0 || ust))) return;
    ev.preventDefault(); yakin = ev.timeStamp; if (dy) isYaklas(Math.exp(-Math.max(-80, Math.min(80, dy)) * (ev.ctrlKey ? .01 : .0025)), isYer(ev))
  }, {passive: false});
  addEventListener("wheel", ev => { if (!ev.defaultPrevented) sayfa = ev.timeStamp }, {passive: true});
  c.addEventListener("gesturestart", ev => { ev.preventDefault(); olcek = 1 });       // Safari'de iki parmakla açma
  c.addEventListener("gesturechange", ev => { ev.preventDefault(); if (IS.d) isYaklas(ev.scale / olcek, isYer(ev)); olcek = ev.scale });
  $("isyakin").onclick = () => isYaklas(1.5); $("isuzak").onclick = () => isYaklas(1 / 1.5); $("issigdir").onclick = () => isYaklas(0);
  $("isizgara").onclick = () => { IS.izgara = !IS.izgara; try { localStorage.setItem("mermer_izgara", IS.izgara ? "var" : "yok") } catch (e) {} if (IS.d) isCizim() };
  $("isyonerge").addEventListener("click", ev => { const b = ev.target.closest("[data-yap]"); if (b && IS.d && !isYarimForm()) isYap(JSON.parse(b.dataset.yap)) });
}
$("isbirim").addEventListener("click", ev => { const b = ev.target.closest("button"); if (!b) return; IS.birim = b.dataset.b; IS.taslak = {}; try { localStorage.setItem("mermer_birim", IS.birim) } catch (e) {} isCiz() });
$("isgeri").onclick = async () => { await isBekle(); if (!IS.gecmis.length) return; IS.taslak = {}; IS.bilgi = false; $("metin").value = IS.gecmis.pop(); IS.form = IS.koy = null; isGonder() };
$("metin").addEventListener("input", () => { IS.bilgi = false; isBayat(); clearTimeout(IS.bekle); IS.bekle = setTimeout(() => isGonder().then(() => { bsEskidi(); if (IS.d && IS.adim != null) { adNottan(); isForm() } }), 350) });
addEventListener("resize", () => { clearTimeout(IS.boyut); IS.boyut = setTimeout(() => IS.d && isCizim(), 120) });
