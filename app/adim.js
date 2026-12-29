// Adım adım akış: sağdaki panel her seferinde tek konuyu sorar. Sıra her işte aynıdır; cevabı notta olan adım atlanır.
// Adımlar yalnız görünümdür: bilgi yine nottadır, çizime tıklamak ve adım değiştirmek her an serbesttir.
const ADIM = ["Tezgah", "Eviye ve ocak", "Duvarlar", "Taş ve ekler", "Kontrol"], KONTROL = 4;
const ADIM_KONU = {isaret: 0, uclar: 0, on_tasma: 0, eviye: 1, ocak: 1, kesim: 1, arka: 2};
const adEksik = i => IS.d.eksik.filter(x => (ADIM_KONU[x.konu] ?? 0) === i);
const adEkler = () => IS.d.ogeler.filter(x => x.tur === "ek_parca" || x.tur === "ek_tezgah");
const adUclar = () => IS.d.kenarlar.filter(e => e.uc0 && e.sec);
const adNottan = () => { const g = IS.d.genel, dolu = [g.on_tasma != null, true, !!g.arka, !!(g.kalinlik || g.serit || adEkler().length)]; dolu.forEach((v, i) => { if (v && !adEksik(i).length) IS.goruldu.add(i) }) };      // notta cevabı olan adımlar
const adSonraki = i => { for (let k = i + 1; k < KONTROL; k++) if (adEksik(k).length || !IS.goruldu.has(k)) return k; return KONTROL };
function adBasla() { IS.goruldu = new Set(); adNottan(); IS.adim = adSonraki(-1) }

// ── üstteki adım çubuğu ──
function adCubuk() {
  const n = $("isadim"), odak = n.contains(document.activeElement) ? document.activeElement.dataset.i : null;
  n.innerHTML = ADIM.map((ad, i) => {
    const e = i < KONTROL && adEksik(i).length, bitti = i < KONTROL && !e && IS.goruldu.has(i), su = i === IS.adim;
    return `<button type="button" data-i="${i}" data-yap='${JSON.stringify({y: "adim", i})}' class="${su ? "su " : ""}${bitti ? "bitti" : e && IS.goruldu.has(i) ? "eksikli" : ""}" ${su ? 'aria-current="step"' : ""} aria-label="${i + 1}. adım: ${ad}${bitti ? ", tamam" : e ? `, ${e} eksik` : ""}"><i>${bitti ? "✓" : i + 1}</i><span>${ad}</span></button>`
  }).join("");
  if (odak != null) n.querySelector(`[data-i="${odak}"]`).focus()
}
async function adGit(i) {
  if (isYarimForm()) return; await isBekle(); if (!IS.d) return;
  if (Object.keys(IS.taslak).length) return isUyar(IS.hata || "Son yazdığınız ölçü kaydedilmedi: yanındaki kutuyu da doldurun ya da yazdığınızı silin");
  if (i !== IS.adim) IS.goruldu.add(IS.adim); IS.adim = i; isSec(null);
  const b = $("isform").querySelector(".adbas"); if (!b) return; b.focus({preventScroll: true});
  const r = b.getBoundingClientRect(), ust = document.querySelector("header").getBoundingClientRect().bottom; if (r.top < ust || r.top > innerHeight - 120) b.scrollIntoView({block: "start"})
}

// ── adımlar ──
function adForm() {
  if (IS.adim == null) adBasla();
  const i = IS.adim, d = IS.d, o = [];
  if (IS.bilgi) o.push(`<div class="eksik"><p>Başka bir çizim açıldı. Önceki iş notuyla birlikte kayıtlı işlerde duruyor.</p>${isDug({y: "geri"}, "Notunu buraya da getir")}</div>`);
  if (d.hatalar.length) o.push(`<section><h3>Düzeltilmesi gerekenler</h3>${d.hatalar.map(h => `<div class="sorun kritik">${esc(h)}</div>`).join("")}</section>`);
  o.push([adTezgah, adBosluk, adDuvar, adTas, adKontrol][i]());
  const e = i < KONTROL ? adEksik(i).length : 0, s = adSonraki(i);
  o.push(`<div class="adalt">${i ? isDug({y: "adim", i: i - 1}, "Geri") : ""}${i === KONTROL ? "" : e ? isDug({y: "adim", i: s}, "Şimdilik geç") + `<small>${e} eksik bilgi var; Kontrol adımında yeniden sorulur.</small>` : isDug({y: "adim", i: s}, "Devam: " + ADIM[s], false, 'data-ana="1"')}</div>`);
  return o.join("")
}
const adBas = (ad, alt) => `<div class="adbas" tabindex="-1"><b>${ad}</b><p>${alt}</p></div>`;
const adSor = ic => `<div class="eksik">${ic}</div>`;
function adFark(e) {                                         // bu kenara özel yazılanlar
  const s = e.satir, l = [];
  if (s.tasma) l.push(s.tasma.mm < 0 ? `${isBirimli(-s.tasma.mm)} içeri` : `${isBirimli(s.tasma.mm)} dışarı`);
  if (s.kenar_alin) l.push(`alın ${isBirimli(s.kenar_alin.mm)}`);
  if (s.ayak) l.push(`ayak ${isKisa(s.ayak.w)} × ${isBirimli(s.ayak.h)}`);
  if (s.uzat) l.push(`${isBirimli(s.uzat.mm)} boyunda`);
  if (s.dik) l.push("duvara dik uç");
  return l.join(", ")
}
const adFarklar = () => IS.d.kenarlar.filter(e => e.sec && adFark(e));
const adKucukler = () => IS.d.kenarlar.filter(e => e.sec && !e.uc0 && (e.basamak || e.u < 300));      // çizimde tıklaması zor kenarlar; uçların kendi satırı var
const adPay = v => v ? `${isBirimli(Math.abs(v))} ${v > 0 ? "dışarı" : "içeri"}` : "pay yok";

function adTezgah() {
  const d = IS.d, g = d.genel, E = Object.fromEntries(d.eksik.map(x => [x.konu, x])), o = [adBas("Tezgah", "Çizimde <b>pembe</b> kenarlar odaya bakar ve dışarı taşar, <b>yeşil</b> kenarlar duvara dayanır. Yanlış olan kenara tıklayıp düzeltin.")];
  if (E.isaret) o.push(adSor(`<p>Nokta <b>${E.isaret.noktalar.map(esc).join(", ")}</b>: tezgah kenarı mı, ustanın koyduğu işaret mi?</p>${isSeg("Şüpheli noktalar", [isDug({y: "nokta", adlar: E.isaret.noktalar, v: "isaret"}, "İşaret"), isDug({y: "nokta", adlar: E.isaret.noktalar, v: "kenar_nokta"}, "Tezgah kenarı")])}`));
  if (E.uclar && E.uclar.on_yok) o.push(adSor(`<p><b>Odaya bakan kenarlar bulunamadı.</b> Önünde durulan ve açıkta kalan kenarları çizimde siz gösterin.</p>${isDug({y: "onsec"}, "Kenarları çizimde seç")}`));      // uçlar da orada seçilir: yalnız uçlar cevaplanırsa ön kenarı bulunamayan parça duvarda sanılırdı
  else if (E.uclar) o.push(adSor(`<p><b>Tezgahın uçları nereye dayanıyor?</b></p>${isUcSor(E.uclar.kenarlar)}`));
  else if (adOnsuz().length) o.push(adSor(`<p><b>${adOnsuz().join(", ")}: odaya bakan kenar seçilmedi.</b> Bütün kenarları duvara dayanıyor sayılır; hiçbiri taşmaz ve alınlanmaz.</p>${isDug({y: "onsec"}, "Çizimde seç")}`));
  if (!E.uclar) {
    const l = adUclar();
    if (l.length) o.push(isBolum("Tezgahın uçları", l.map(e => adUcSatir(e, e.on)).join("")));
    if (adAcik()) o.push(isBolum("Odaya bakan ve açıkta kalan kenarlar", `<div class="oge"><span>${adAcik()}</span>${isDug({y: "onsec"}, "Çizimde seç")}</div>`))
  }
  const kucuk = adKucukler(), farkli = adFarklar().filter(e => !kucuk.includes(e)), tasma = isAlan("g:on_tasma", "Ön taşma", g.on_tasma, {not: "pembe kenarlar, dolaptan dışarı"});
  if (E.on_tasma) o.push(adSor(`<p><b>Tezgahın önü dolaptan ne kadar taşacak?</b></p>${tasma}`));
  o.push(isBolum("Paylar", (E.on_tasma ? "" : tasma) + isAlan("g:duvar_payi", "Duvar payı", g.duvar_payi, {not: "yeşil kenarlar, duvardan içeri", ornek: isYaz(5)}) +
    (farkli.length ? farkli.map(e => `<div class="oge"><span>Kenar ${e.ad}: ${adFark(e)}</span>${isDug({y: "kenar", ad: e.ad}, "Düzelt")}</div>`).join("") : "") + `<p class="mut">Bir kenar farklıysa çizimde ona tıklayıp kendi payını yazın.</p>`));
  if (kucuk.length) o.push(isBolum("Kısa kenarlar", `<p class="mut">Çizimde tıklaması zor olanlar. Payı farklıysa buradan yazın.</p>` + kucuk.map(e =>
    `<div class="oge"><span>Kenar ${e.ad}, ${isBirimli(e.u)}: ${adFark(e) || `${adPay(e.pay)} (genel)`}</span>${isDug({y: "kenar", ad: e.ad}, adFark(e) ? "Düzelt" : "Payını yaz", false, `aria-label="Kenar ${e.ad} payı"`)}</div>`).join("")));
  return o.join("")
}
const adOnsuz = () => { const k = IS.d.kenarlar.filter(e => e.sec && !e.basamak), t = [...new Set(k.map(e => e.tezgah))]; return t.filter(n => !k.some(e => e.tezgah === n && e.on)).map(n => t.length > 1 ? `${n}. parça (${k.filter(e => e.tezgah === n).map(e => e.ad).join(", ")})` : "Tezgah") };
const adAcik = () => IS.d.kenarlar.filter(e => e.on && e.sec && !e.basamak).map(e => e.ad).join(", ");
const adUcSatir = (e, v) => `<div class="uc"><button type="button" class="link" data-yap='${JSON.stringify({y: "kenar", ad: e.ad})}'>Kenar ${e.ad} <small>${isBirimli(e.u)}</small></button>${isSeg("Kenar " + e.ad, [isDug({y: "uc", ad: e.ad, v: false}, "Duvar / dolap", v === false), isDug({y: "uc", ad: e.ad, v: true}, "Açıkta", v === true)])}</div>`;

function adBosluk() {
  const d = IS.d, g = d.genel, o = [adBas("Eviye ve ocak", "Koymak için düğmeye basın, sonra çizimde yerine tıklayın. Taşımak için çizimde sürükleyin.")];
  ["eviye", "ocak"].forEach(t => {
    const l = d.ogeler.filter(x => x.tur === t), ad = AD[t], cog = {eviye: "Eviyeyi", ocak: "Ocağı"}[t];
    if (l.length) o.push(isBolum(ad, l.map(x => x.w ? "" : adSor(`<p><b>Kesim ölçüsü yok.</b> Yazılmadan delik açılmaz; ürünün kağıdındaki kesim ölçüsünü yazın.</p>${isDug({y: "duzelt", s: x.yazi}, "Ölçüyü yaz")}`)).join("") + isListe(l)));
    else if (g[t] === "yok") o.push(isBolum(ad, `<div class="oge"><span>Bu işte ${ad.toLocaleLowerCase("tr")} yok</span>${isDug({y: "genelyaz", alan: t + "_yok", v: false}, "Geri al")}</div>`));
    else if (!d.eksik.some(x => x.konu === t)) o.push(isBolum(ad, `<p class="mut">Notta elle yazılmış.</p>`));
    else o.push(adSor(`<p><b>${ad} nerede?</b></p>${isDug({y: "bs-koy", tur: t}, `+ ${cog} çizime koy`)}${isYerDug(t)}${isDug({y: "genelyaz", alan: t + "_yok", v: true}, `Bu işte ${ad.toLocaleLowerCase("tr")} yok`)}`))
  });
  return o.join("")
}

const adPanelli = () => { const a = IS.d.genel.arka; return !!a && a.tur === "panel" };
const adDuvarlar = () => IS.d.kenarlar.filter(e => e.duvar && e.panel);
const adDuvarAd = e => e.panel.kisa && !e.panel.kisa_uc && e.panel.u < 200 ? "Köşe dönüşü " + e.tad : "Duvar " + e.tad;
const adDuvarda = e => IS.d.ogeler.filter(x => x.kenar === e.ad && ["priz", "pencere", "kertik", "davlumbaz"].includes(x.tur));
function adDuvar() {
  const g = IS.d.genel, ar = g.arka ? g.arka.tur : null, s = IS.arka || ar, o = [adBas("Duvarlar", "Tezgahın arkasına, duvara ne geleceğini seçin.")];
  const ic = isSeg("Duvara ne gelecek", [isDug({y: "arka", v: "panel"}, "Panel", s === "panel"), isDug({y: "arka", v: "cita"}, "Arka çıta", s === "cita"), isDug({y: "arka", v: "yok"}, "Hiçbiri", s === "yok")]) +
    (s === "panel" ? isAlan("g:arka_mm", "Panel yüksekliği", ar === "panel" ? g.arka.mm : null, {not: "tezgah ile üst dolap arası"}) + (ar === "panel" ? isAlan("g:kalinlik_dus", "Taş kalınlığını düş", g.kalinlik_dus || null, {not: "yükseklik dolabın üstünden ölçüldüyse"}) : "") : s === "cita" ? isAlan("g:arka_mm", "Arka çıta yüksekliği", ar === "cita" ? g.arka.mm : null) : "");
  o.push(ar ? isBolum("Duvara ne gelecek?", ic) : adSor(`<p><b>Duvara ne gelecek?</b></p>${ic}`));
  if (adPanelli() && s === "panel") o.push(isBolum("Hangi duvarlara?", `<p class="mut">Panel gelmeyen duvarı kapatın. Prizi, penceresi, cilası ya da farklı ölçüsü olan duvarda "Priz, pencere, ölçü"ye basın.</p>` + adDuvarlar().map(e =>
    `<div class="duv"><div class="uc"><b>${adDuvarAd(e)} <small>${isBirimli(e.panel.u)}</small></b>${isSeg(adDuvarAd(e), [isDug({y: "duvarpanel", ad: e.tad, v: false}, "Panel", !e.panel.yok), isDug({y: "duvarpanel", ad: e.tad, v: true}, "Yok", e.panel.yok)])}</div>${e.panel.yok ? "" : (isPanelUcu(e.panel) ? `<small>${isPanelUcu(e.panel)}</small>` : "") + adDuvarda(e).map(x => `<small>${isOgeYazi(x)}</small>`).join("") + (e.sec ? isDug({y: "kenar", ad: e.ad}, e.basamak ? "Ölçü" : "Priz, pencere, ölçü") : "")}</div>`).join("")),
    isGizli("Panel köşeleri", isAlan("g:panel_kal", "Panel kalınlığı", g.panel_kal, {ornek: isYaz(g.panel_kal_son), not: "dış köşede paneller bu kadar uzar ve 45° birleşir"}) + (g.pencere_gonye || IS.d.delikler.some(x => x.tur === "pencere") ? `<div class="a"><span>Pencere kenarları</span></div>${isSeg("Pencere kenarları", [isDug({y: "genelyaz", alan: "pencere_gonye", v: false}, "Düz", !g.pencere_gonye), isDug({y: "genelyaz", alan: "pencere_gonye", v: true}, "45° (söve gelecek)", g.pencere_gonye)])}` : ""), g.panel_kal != null || g.pencere_gonye));
  return o.join("")
}

const adBolunur = () => IS.d.uzun_kollar.map(k => k.parcalar.map(isKisa).join(" + ") + " " + IS.birim).join("; ");
const adUzunTutmadi = () => { const v = IS.d.genel.uzun_parca; return v != null && IS.d.uzun_kollar.length && !IS.d.uzun_kollar.some(k => k.parcalar.some(p => Math.abs(p - v) < 1.5)) };
function adUzun() {                                          // plakaya sığmayan kolun eki nereye gelecek; hiçbir kol bölünmüyorsa sorulmaz
  const g = IS.d.genel, l = IS.d.uzun_kollar; if (!l.length && g.uzun_parca == null) return "";
  return isBolum("Uzun kolun eki", `<p class="mut">${l.length ? `${l.map(k => isBirimli(k.boy)).join(" ve ")} kol tek plakaya sığmıyor. Bölünüşü: <b>${adBolunur()}</b>` : "Hiçbir kol plakadan uzun değil; bu ölçü kullanılmaz."}</p>` +
    isAlan("g:uzun_parca", "Uzun parça boyu", g.uzun_parca, {not: "boşsa ek yerini uygulama seçer"}) + (adUzunTutmadi() ? `<div class="sorun uyari">Yazdığınız ${isBirimli(g.uzun_parca)} tutmadı: plaka boyu ya da eviye / ocak kesimi izin vermiyor.</div>` : ""))
}
function adTas() {
  const g = IS.d.genel;
  return adBas("Taş ve ekler", "Bilmediğinizi boş bırakabilirsiniz; uygulamanın aldığı değer Kontrol adımında yazar.") +
    isBolum("Taş", isAlan("g:tas_mm", "Taş kalınlığı", g.kalinlik) + isAlan("g:tas_ad", "Taşın adı", null, {yazi: g.tas, birimsiz: 1}) + isAlan("g:serit", "Alın şeridi eni", g.serit, {not: "boşsa taş kalınlığı"}) + isAlan("g:ic_kose", "İç köşe yarıçapı", g.ic_kose, {ornek: "keskin", not: "basamak, davlumbaz ve priz köşeleri"}) +
      isGizli("Plaka ölçüsü", isAlan("g:plaka_w", "Plaka boyu", g.plaka && g.plaka[0], {ornek: isYaz(3200)}) + isAlan("g:plaka_h", "Plaka eni", g.plaka && g.plaka[1], {ornek: isYaz(1600)}), !!g.plaka)) + adUzun() +
    isBolum("Lazerde olmayan parçalar", `<p class="mut">Ada, pencere çevresi, pencere altı gibi lazerle ölçülmemiş parça varsa ekleyin. Delikli, köşesi kesik, 45° birleşen parça da olur.</p>` + isListe(adEkler()) + `<div class="ekle">${isDug({y: "yeni", tur: "ek_parca"}, "+ Ek parça")}${isDug({y: "yeni", tur: "ek_tezgah"}, "+ Ek tezgah")}</div>`) +
    isBolum("İş", isAlan("g:is_adi", "İş adı", null, {yazi: g.is_adi, birimsiz: 1}) + isAlan("g:parca_adi", "Yer adı", null, {yazi: g.parca_adi, birimsiz: 1, not: "her parçanın üstünde yazar, ör. 1. kat sol"}))
}

// ── kontrol: final çizime gidecek her değer; yazılmayanın yerine ne alındığı da görünür ──
const adCila = c => c ? "cilalı: " + [c.sol && "sol" + (c.sol_boy ? " " + isBirimli(c.sol_boy) : ""), c.sag && "sağ" + (c.sag_boy ? " " + isBirimli(c.sag_boy) : ""), c.ust_tam && "üst", c.ust && `üst soldan ${isBirimli(c.ust)}`, c.ust_sag && `üst sağdan ${isBirimli(c.ust_sag)}`, c.kertik && "oyuk kenarları"].filter(Boolean).join(", ") : "";
function adListe() {
  const d = IS.d, g = d.genel, V = (ad, mm, yerine, ek = "") => mm != null ? [ad, isBirimli(mm) + ek] : [ad, yerine, true], bol = [];
  const isaret = d.noktalar.filter(n => n.isaret).map(n => n.ad), uc = adUclar();
  bol.push([0, "Tezgah", [V("Ön taşma", g.on_tasma, `${isBirimli(10)} (yazılmadı)`), V("Duvar payı", g.duvar_payi, `${isBirimli(5)}, uçlarda ${isBirimli(2)} (yazılmadı)`),
    ["Açık kenarlar", adAcik() || "seçilmedi", !adAcik()], ...uc.map(e => ["Uç " + e.ad, e.on ? "açıkta, alınlı" : "duvarda, düz"]), ...(adAcik() ? adOnsuz().map(x => [x, "açık kenarı yok, her yanı duvar sayılıyor", true]) : []),
    ...adFarklar().map(e => ["Kenar " + e.ad, adFark(e)]), ...(isaret.length ? [["İşaret noktaları", isaret.join(", ")]] : []), ...d.duvar_cizgileri.map(c => ["Eğik duvar", c.k.join("-")])]]);
  bol.push([1, "Eviye ve ocak", ["eviye", "ocak"].flatMap(t => { const l = d.ogeler.filter(x => x.tur === t); return l.length ? l.flatMap(x => { const c = d.kesimler.find(k => k.yazi === x.yazi); return [[AD[t], isOgeYazi(x).slice(AD[t].length + 1), !x.w], ...(x.w && x.onden == null && c && c.onden != null ? [["– önden", `${isBirimli(c.onden)}, ${c.on_kenar} kenarından (yazılmadı)`, true]] : []), ...(c && bsMesafeYazi(x.yazi) ? [["– taş kenarına", bsMesafeYazi(x.yazi)]] : [])] }) : [[AD[t], g[t] === "yok" ? "yok" : g[t] ? "elle yazılmış" : "seçilmedi", !g[t]]] })]);
  const a = g.arka, du = [a ? a.tur === "yok" ? ["Duvara", "parça gelmiyor"] : [a.tur === "panel" ? "Panel yüksekliği" : "Arka çıta", isBirimli(a.mm) + (g.kalinlik_dus ? `, ${isBirimli(g.kalinlik_dus)} düşülür: ${isBirimli(a.mm - g.kalinlik_dus)}` : "")] : ["Duvara", "seçilmedi", true]];
  if (adPanelli()) adDuvarlar().forEach(e => { const h = e.satir.panel_h, b = e.satir.panel_boy;
    du.push([adDuvarAd(e), e.panel.yok ? "panel yok" + (e.panel.kisa_uc ? " (kısa uç, yazılmadı)" : "") : [(b ? b.boylar.map(isKisa).join(" + ") + " " + IS.birim : `boy çizimden (${isBirimli(e.panel.u)})`) + (h ? `, yükseklik ${h.sol === h.sag || h.sag == null ? isBirimli(h.sol) : `solda ${isKisa(h.sol)}, sağda ${isBirimli(h.sag)}`}` : ""), isPanelUcu(e.panel), adCila(e.satir.cila)].filter(Boolean).join(", "), e.panel.kisa_uc || !e.panel.yok && !b && (e.panel.sol45 || e.panel.sag45 || e.panel.dayali)]);      // köşe payı kuraldan gelir: yazılmadıysa bakılsın
    if (!e.panel.yok) adDuvarda(e).forEach(x => du.push(["– " + AD[x.tur], isOgeYazi(x).slice(AD[x.tur].length).replace(/^[ ·]+/, "")])) });
  if (adPanelli() && g.pencere_gonye) du.push(["Pencere kenarları", "45°"]);
  bol.push([2, "Duvarlar", du]);
  bol.push([3, "Taş ve ekler", [...(g.is_adi ? [["İş adı", esc(g.is_adi)]] : []), ...(g.tas ? [["Taş", esc(g.tas)]] : []), V("Taş kalınlığı", g.kalinlik, "yazılmadı"), V("Alın şeridi eni", g.serit, `${isBirimli(g.serit_son)} (yazılmadı)`), ["İç köşeler", g.ic_kose ? isBirimli(g.ic_kose) + " yarıçap" : "keskin"], g.plaka ? ["Plaka", `${isKisa(g.plaka[0])} × ${isBirimli(g.plaka[1])}`] : ["Plaka", `${isKisa(3200)} × ${isBirimli(1600)} (yazılmadı)`, true], ...(d.uzun_kollar.length ? [["Uzun kolun eki", adBolunur() + (g.uzun_parca == null ? " (yazılmadı)" : adUzunTutmadi() ? `, yazılan ${isBirimli(g.uzun_parca)} tutmadı` : ""), g.uzun_parca == null || adUzunTutmadi()]] : []), ...adEkler().map(x => [AD[x.tur], isOgeYazi(x).slice(AD[x.tur].length + 1)])]]);
  return bol
}
function adKontrol() {
  const d = IS.d, liste = adListe(), o = [adBas("Kontrol", "Bu değerleri elinizdeki ölçülerle karşılaştırın. Kenar boyları çizimin üstünde yazıyor." + (liste.some(([, , l]) => l.some(x => x[2])) ? " <b class=\"vars\">Turuncu</b> olanları siz yazmadınız." : ""))], sahipsiz = d.ogeler.filter(x => x.k && !x.kenar && !bsMi(x.tur));
  if (d.eksik.length) o.push(adSor(`<p><b>${d.eksik.length} eksik bilgi var</b></p>` + [0, 1, 2].filter(i => adEksik(i).length).map(i => isDug({y: "adim", i}, `${ADIM[i]}: tamamla`)).join("")));
  if (sahipsiz.length) o.push(isBolum("Kenarı bulunamayan satırlar", `<p class="mut">Bu satırlar çizimdeki hiçbir kenara uymuyor.</p>` + sahipsiz.map(x => `<div class="oge"><span>${esc(x.yazi)}</span>${isDug({y: "sil", s: x.yazi}, "Sil")}</div>`).join("")));
  liste.forEach(([i, ad, l]) => o.push(`<section class="kon"><div class="konbas"><h3>${ad}</h3>${isDug({y: "adim", i}, "Değiştir")}</div><dl>${l.map(([k, v, vars]) => `<div class="${vars ? "vars" : ""}"><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl></section>`));
  if (d.elle.length) o.push(isBolum("Elle yazılmış notlar", `<p class="mut">Uygulama bunları burada denetleyemez; karşılığını final çizimde kontrol edin. Yalnız nottan değiştirilir.</p>` + d.elle.map(x => `<div class="oge"><span>${esc(x.yazi)}</span></div>`).join("")));
  if (!d.eksik.length && !d.hatalar.length) o.push(`<div class="ekle">${isDug({y: "calistir"}, "Kontrol ettim, final çizimi hazırla", false, 'data-ana="1"')}</div>`);
  return o.join("")
}
$("isadim").addEventListener("click", ev => { const b = ev.target.closest("[data-yap]"); if (b && IS.d) isYap(JSON.parse(b.dataset.yap)) });
