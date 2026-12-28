// Kayıtlı işler: açık işin notu her değişiklikten sonra kendiliğinden kaydedilir (app/kayit.py), eski iş listeden kaldığı yerden açılır.
// KY.kayitli: sunucudaki not. KY.benzer: bu çizimle önceden kaydedilmiş işler (null: henüz sorulmadı).
const KY = {no: null, ad: "", surum: 0, kayitli: null, zaman: 0, son: null, sonMetin: null, benzer: null, cakisma: null, hata: "", liste: [], olaylar: [], dwg: false, sil: null, ara: "", ekran: Math.random().toString(36).slice(2), sira: 0, kuyruk: Promise.resolve(true), bekle: null, acan: false, hazir: false};
const kyZaman = t => new Date(t * 1000).toLocaleString("tr-TR", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"});
const kyHatirla = no => { try { no ? localStorage.setItem("mermer_is", no) : localStorage.removeItem("mermer_is") } catch (e) {} };
const kyBas = (id, h) => { const k = $(id); if (KY[id] !== h) { KY[id] = h; k.innerHTML = h } k.classList.toggle("gizli", !h) };

// ── kaydetme ──
function kyDegisti() {
  if (!KY.hazir || !IS.d || KY.cakisma) return;
  kySonCiz(); if (KY.no && $("metin").value === KY.kayitli) return;
  clearTimeout(KY.bekle); KY.bekle = setTimeout(kyKaydet, 500)
}
const kyKaydet = () => { clearTimeout(KY.bekle); return KY.kuyruk = KY.kuyruk.then(kyYaz, kyYaz) };
async function kyYaz() {                                     // true: kaybolacak bir şey yok
  const metin = $("metin").value, no = KY.no;
  if (KY.cakisma) return false;
  if (!IS.d || no && metin === KY.kayitli) return true;
  if (!no && (KY.benzer === null || KY.benzer.length && !metin.trim())) return true;      // kayıtlı iş mi açılacak, yeni iş mi: seçim bekleniyor
  const k = {metin, ekran: KY.ekran, sira: ++KY.sira};
  try { kyOzet(await api("/api/kayit/yaz", no ? {...k, no, surum: KY.surum} : {...k, dxf_b64: IS.b64, dxf_ad: IS.ad})); KY.kayitli = metin; KY.benzer = []; KY.hata = "" }
  catch (e) {
    if (e.tur) KY.cakisma = {tur: e.tur, mesaj: e.message};
    else { KY.hata = e.message; clearTimeout(KY.bekle); KY.bekle = setTimeout(kyKaydet, 3000) }
    kyCiz(); return false
  }
  kyHatirla(KY.no); kyHata(""); kyCiz(); return true
}
function kyOzet(r) { Object.assign(KY, {no: r.no, ad: r.ad, surum: r.surum, zaman: r.degisti, son: r.son}); KY.liste = [r, ...KY.liste.filter(i => i.no !== r.no)].sort((a, b) => b.degisti - a.degisti) }
const kyBirak = () => { clearTimeout(KY.bekle); Object.assign(KY, {no: null, ad: "", surum: 0, kayitli: null, son: null, sonMetin: null, benzer: null, cakisma: null, hata: ""}); kySonuc(); kyCiz() };
async function kyYeni() {                                    // yeni çizim açıldı: bu çizimle kayıtlı iş varsa önce o önerilir
  const b = IS.b64; let l = [];
  try { l = (await api("/api/kayit/liste", {dxf_b64: b})).isler } catch (e) {}
  if (b !== IS.b64 || KY.no) return;
  KY.benzer = l; kyCiz(); await kyKaydet()
}
addEventListener("pagehide", () => {
  if (KY.no && !KY.cakisma && $("metin").value !== KY.kayitli) fetch("/api/kayit/yaz", {method: "POST", keepalive: true, headers: {"Content-Type": "application/json"}, body: JSON.stringify({no: KY.no, surum: KY.surum, metin: $("metin").value, ekran: KY.ekran, sira: ++KY.sira})})
});

// ── açma, silme ──
function kyKoy(k) {
  kyOzet(k); Object.assign(KY, {sonMetin: k.son_metin, cakisma: null, hata: "", benzer: []}); clearTimeout(KY.bekle);
  $("dxf").value = ""; $("metin").value = k.metin; KY.kayitli = $("metin").value; IS.notun = k.dxf_b64; kyHatirla(k.no);
  const y = isYukle(k.dxf_b64, k.dxf_ad); kySonuc(); kyCiz(); return y
}
async function kyAc(no) {
  if (KY.acan || no === KY.no && !KY.cakisma) return;
  if (IS.d && isYarimForm()) { $("iskart").scrollIntoView({block: "start"}); return }
  if (KY.cakisma && KY.no !== no) return kyHata("Önce yukarıdaki uyarıda bir seçim yapın.");
  KY.acan = true; $("hata1").textContent = "";
  try {
    const k = await api("/api/kayit/ac", {no}); await isBekle();
    if (!KY.cakisma && !await kyKaydet()) return kyHata("Açık iş kaydedilemediği için öbürü açılmadı.");
    await (IS.acilis = kyKoy(k))
  } catch (e) { kyHata(e.message); if (no !== KY.no) await kyListe() } finally { KY.acan = false }
}
const kyDon = async no => { const h = $("hata1").textContent; try { await kyKoy(await api("/api/kayit/ac", {no})); $("hata1").textContent = h + ". Önceki işiniz açık kaldı." } catch (e) { kyHata(e.message) } };      // açılamayan dosyadan önceki işe
const kyHata = m => { kyBas("kyhata", m ? `<div class="hata">${esc(m)}</div>` : "") };
async function kySil(no) {
  KY.sil = null;
  try {
    if (no === KY.no) { await isBekle(); clearTimeout(KY.bekle); await KY.kuyruk }
    await api("/api/kayit/sil", {no}); if (no === KY.no) kyKapat()
  } catch (e) { kyHata(e.message) }
  await kyListe()
}
function kyKapat() {
  kyHatirla(null); clearTimeout(IS.bekle); $("dxf").value = ""; $("metin").value = ""; $("iskart").classList.add("gizli");
  Object.assign(IS, {b64: null, d: null, ad: "", sec: null, form: null, koy: null, tasi: null, tut: null, adim: null, notun: null, gecmis: [], taslak: {}, hata: "", bilgi: false}); kyBirak()
}
async function kyListe() { try { const r = await api("/api/kayit/liste", {}); KY.liste = r.isler; KY.dwg = r.dwg } catch (e) { kyHata("Kayıtlı işler okunamadı: " + e.message) } kyCiz() }

// ── ekran ──
const kyDug = (o, t, s = "") => `<button class="kucuk" data-ky="${esc(JSON.stringify(o))}"${s}>${t}</button>`;
const kyDurum = i => !i.son ? "final hazırlanmadı" : i.son.eski ? "final eski" : "final hazır";
function kyCiz() {
  const o = [];
  if (KY.cakisma) o.push(`<div class="sorun kritik" role="alert">${esc(KY.cakisma.mesaj)}.<div class="ekle">${kyDug({y: "ayri"}, "Buradakini ayrı iş olarak kaydet")}${KY.cakisma.tur === "eskidi" ? kyDug({y: "ac", no: KY.no}, "Öbür ekrandakini aç, buradakini bırak") : ""}</div></div>`);
  else if (KY.hata) o.push(`<div class="sorun kritik" role="alert">Kaydedilemedi: ${esc(KY.hata)}. Yeniden deneniyor, sayfayı kapatmayın.</div>`);
  if (KY.no) o.push(`<div class="kyacik"><b>${esc(KY.ad)}</b><small>${esc(IS.ad || "")}${KY.cakisma || KY.hata ? "" : ` · kaydedildi, ${kyZaman(KY.zaman)}`}</small></div>`);
  else if (KY.benzer && KY.benzer.length) o.push(`<div class="sorun uyari">Bu çizimle kaydedilmiş iş var.${KY.benzer.slice(0, 4).map(i => `<div class="kysatir"><span><b>${esc(i.ad)}</b><small>${kyZaman(i.degisti)} · ${kyDurum(i)}</small></span>${kyDug({y: "ac", no: i.no}, "Aç")}</div>`).join("")}<div class="ekle">${kyDug({y: "yeni"}, "Yeni iş olarak başla")}</div></div>`);
  kyBas("kyacik", o.join(""));
  $("kutac").textContent = `İş kütüphanesi (${KY.liste.length})`; if ($("kut").open) kyKutCiz()
}

// ── iş kütüphanesi: kayıtlı bütün işler, resim ve tarihleriyle; karta tıklayınca iş kaldığı yerden açılır ──
const kyTarih = t => new Date(t * 1000).toLocaleString("tr-TR", {day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit"});
const kyMetre = mm => (mm / 1000).toLocaleString("tr-TR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const KYSIRA = {degisti: (a, b) => b.degisti - a.degisti, acildi: (a, b) => b.acildi - a.acildi, ad: (a, b) => a.ad.localeCompare(b.ad, "tr", {numeric: true})};
async function kyKutAc() {
  KY.sil = null; const k = $("kut"); if (!k.open) k.showModal(); kyKutCiz();
  if (IS.d && !KY.cakisma) await kyKaydet();                   // açık işin son hali de resimde görünsün
  try { const r = await api("/api/kayit/liste", {resimli: true}); KY.liste = r.isler; KY.dwg = r.dwg; KY.resim = Object.fromEntries(r.isler.map(i => [i.no, i.resim])); KY.kuthata = "" } catch (e) { KY.kuthata = e.message }
  kyCiz()
}
function kyResim(r) {
  if (!r) return '<div class="kutbos">Çizim gösterilemiyor</div>';
  const p = r.kontur.flat(), x = p.map(q => q[0]), y = p.map(q => q[1]), x0 = Math.min(...x), y1 = Math.max(...y), w = Math.max(...x) - x0, h = y1 - Math.min(...y), b = Math.max(w / 200, h / 110), n = l => l.map(q => `${((q[0] - x0) / b).toFixed(1)},${((y1 - q[1]) / b).toFixed(1)}`).join(" ");
  return `<svg viewBox="-6 -6 ${(w / b + 12).toFixed(0)} ${(h / b + 12).toFixed(0)}" aria-hidden="true">${r.kontur.map(k => `<polygon points="${n(k)}" class="t"/>`).join("")}${r.kesimler.map(k => `<polygon points="${n(k.yol)}" class="k"/>`).join("")}</svg>`
}
function kyKart(i) {
  const r = (KY.resim || {})[i.no], bu = i.no === KY.no, say = (n, ad) => n ? (n > 1 ? `${n} ${ad}` : ad) : "", ic = r ? [say(r.eviye, "eviye"), say(r.ocak, "ocak")].filter(Boolean).join(", ") : "";
  const satir = [["Yüklendi", kyTarih(i.acildi)], ["Son değişiklik", kyTarih(i.degisti)], ["Dosya", esc(i.dxf_ad)], ...(r ? [["Kapladığı alan", `${kyMetre(r.en)} × ${kyMetre(r.boy)} m`], ["İçinde", ic || "eviye ve ocak yok"], ...(r.tas ? [["Taş", esc(r.tas)]] : [])] : [])];
  const dur = !i.son ? ["", "Final hazırlanmadı"] : i.son.eski ? ["uy", "Final eski, not değişti"] : ["ok", "Final hazır"];
  return `<article class="kutkart${bu ? " bu" : ""}"><button class="kutresim" data-ky="${esc(JSON.stringify({y: "ac", no: i.no}))}" aria-label="${esc(i.ad)} işini aç">${KY.resim ? kyResim(r) : ""}</button><div class="kutic"><h3>${esc(i.ad)}</h3><p class="kutdur"><span class="${dur[0]}">${dur[1]}</span>${r && r.eksik ? `<span class="uy">${r.eksik} eksik bilgi</span>` : ""}${bu ? '<span class="ok">Şu an açık</span>' : ""}</p><dl>${satir.map(([a, d]) => `<div><dt>${a}</dt><dd>${d}</dd></div>`).join("")}</dl></div><div class="kutalt">${i.no === KY.sil ? `<span>Bu iş silinsin mi?</span>${kyDug({y: "sil", no: i.no}, "Sil")}${kyDug({y: "silme"}, "Vazgeç")}` : `${kyDug({y: "ac", no: i.no}, bu ? "İşe dön" : "Aç", ' data-ana="1"')}${kyDug({y: "silsor", no: i.no}, "Sil", ` aria-label="${esc(i.ad)} işini sil"`)}`}</div></article>`
}
function kyKutCiz() {
  const ara = KY.ara.toLocaleLowerCase("tr").trim(), l = KY.liste.filter(i => !ara || (i.ad + " " + i.dxf_ad).toLocaleLowerCase("tr").includes(ara)).sort(KYSIRA[$("kysira").value] || KYSIRA.degisti);
  $("kutsay").textContent = ara ? `${l.length} / ${KY.liste.length} iş` : `${KY.liste.length} iş`;
  kyBas("kyliste", (KY.kuthata ? `<div class="sorun kritik">Kayıtlı işler okunamadı: ${esc(KY.kuthata)}</div>` : "") + (l.map(kyKart).join("") || `<p class="mut">${KY.liste.length ? "Bu adla iş yok." : "Henüz kayıtlı iş yok. Lazer çizimi seçtiğinizde iş buraya kendiliğinden eklenir."}</p>`))
}
$("kutac").onclick = kyKutAc; $("kutkapa").onclick = () => $("kut").close(); $("kysira").onchange = kyKutCiz;
$("kut").addEventListener("click", ev => { if (ev.target === $("kut")) $("kut").close() });      // dışına tıklayınca kapanır
document.addEventListener("click", ev => {
  const b = ev.target.closest("[data-ky]"); if (!b) return; const o = JSON.parse(b.dataset.ky); kyHata("");
  if (o.y === "ac") { $("kut").close(); kyAc(o.no) }
  else if (o.y === "yeni") { KY.benzer = []; kyKaydet() }
  else if (o.y === "ayri") { kyBirak(); KY.benzer = []; kyKaydet() }
  else if (o.y === "silsor") { KY.sil = o.no; kyCiz() }
  else if (o.y === "silme") { KY.sil = null; kyCiz() }
  else if (o.y === "sil") kySil(o.no);
  else if (o.y === "dwg") kyDwg(b, o)
});
$("kyara").addEventListener("input", ev => { KY.ara = ev.target.value; kyKutCiz() });

// ── final çizim dosyaları ──
const kyDosyaAdi = s => String(s || "").replace(/[\\/:*?"<>|\n\r\t]+/g, "-").trim() || "iş";
function kyIndir(dosyalar, is, ad, dwg) {
  const A = {"final_cizim.dxf": ["Final çizim (DXF)", "final çizim"], "tezgah_plani.dxf": ["Ölçülü çalışma çizimi (DXF)", "ölçülü çizim"]};
  const l = dosyalar.map(f => { const a = f.split("/").pop(), t = A[a]; return `<div><a href="/dosya/${encodeURI(f)}" download="${esc(t ? `${kyDosyaAdi(ad)} - ${t[1]}.dxf` : a)}">${esc(t ? t[0] : a)}</a></div>` });
  if (dosyalar.some(f => f.endsWith("/final_cizim.dxf"))) l.push(`<div class="kydwg">${kyDug({y: "dwg", is, ad: kyDosyaAdi(ad)}, "DWG indir", dwg ? "" : " disabled")}<small>${dwg ? "Ölçülü çizim ve final tek dosyada, AutoCAD 2018 biçiminde." : 'DWG için uygulamanın çalıştığı bilgisayara bir kez ücretsiz "ODA File Converter" programı kurulmalı (opendesign.com). Kurulana kadar DXF\'leri kullanın.'}</small><span class="hata"></span></div>`);
  return l.join("")
}
async function kyDwg(b, o) {
  const h = b.parentNode.querySelector(".hata"), yazi = b.textContent; h.textContent = ""; b.disabled = true; b.textContent = "Hazırlanıyor…";
  try { const r = await api("/api/dwg", {is: o.is}), a = document.createElement("a"); a.href = "/dosya/" + encodeURI(r.dosya); a.download = `${o.ad}.dwg`; document.body.append(a); a.click(); a.remove() }
  catch (e) { h.textContent = e.message } finally { b.disabled = false; b.textContent = yazi }
}
function kySonuc() {                                         // alttaki sonuç yalnız kendi işi açıkken görünür
  const bizim = !!son && (!son.kayit || son.kayit === KY.no); $("sonuc").classList.toggle("gizli", !bizim);
  if (bizim && son.kayit) IS.calisan = {b64: IS.b64, metin: son.metin};
  if (son && durum !== "calisiyor") {                        // günlük ve üstteki durum da başka işinki olmasın
    olaylar = bizim ? KY.olaylar : []; durum = bizim ? son.durum : "bos"; $("pill").textContent = DURUM[durum]; $("pill").className = "pill " + durum; boruCiz(); logCiz()
  }
  kySonCiz(); isBayat()
}
function kySonCiz() {                                        // sonraki açılışlarda: bu işin önceden hazırlanmış final çizimi
  const s = KY.son; if (!s || !KY.no || son && (!son.kayit || son.kayit === KY.no)) return kyBas("isson", "");
  const eski = KY.sonMetin != null && KY.sonMetin.trim() !== $("metin").value.trim();
  kyBas("isson", `<h2>Bu işin final çizimi</h2>${eski ? '<div class="sorun kritik">Not bundan sonra değişti. Kesime vermeyin, "Final çizimi hazırla"ya yeniden basın.</div>' : ""}<p class="mut" style="margin:0 0 6px">${kyZaman(s.zaman)} tarihinde hazırlandı.</p>${kyIndir(s.dosyalar, s.is, KY.ad, KY.dwg)}`)
}

// ── açılış ──
async function kyBasla() {
  KY.hazir = true; let no = null; try { no = localStorage.getItem("mermer_is") } catch (e) {}
  const [r] = await Promise.all([api("/api/olaylar?n=0").catch(() => ({olaylar: []})), kyListe()]);
  if (r.olaylar.length) { olaylar = r.olaylar; olayN = olaylar.length; durum = r.durum; $("pill").textContent = DURUM[durum]; $("pill").className = "pill " + durum; boruCiz(); logCiz(); if (durum === "calisiyor") izle(); else await sonucYukle() }
  no = no || son && son.kayit; if (IS.b64 || $("dxf").files[0]) return;      // bu arada çizim seçildi
  if (no && KY.liste.some(i => i.no === no)) await kyAc(no); else if (no) kyHatirla(null)
}
