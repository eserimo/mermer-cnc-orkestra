# Mimarın çalışma kuralları

Kaynak: mimarın altı işi (İntema, Esma, Zeyden, Lavin, z-o, Marmaris). DWG'lerde ölçülü plan lazer noktalarının tam üstünde durduğu için paylar oradan okundu.

| Proje | Taş | Tarih |
|---|---|---|
| ADS İntema Güzelbahçe | Dekton Adia | 01.12.2026 |
| ADS Esma Hanım Ayrancılar | Lamar Versace Gold | 07.12.2026 |

Her kuralın yanında hangi projede görüldüğü yazıyor. Sistem bu kurallarla çalışıyor ve `python -m mermer.dogrula` ile mimarın çizimine karşı sınanıyor.

## 1. Çizim düzeni (altı işte aynı)
Bir DWG'de dört bölüm var:
1. **Başlık ve açıklama:** proje adı, taş adı, kodu, tarih ve çizen. Altında çizgi türü açıklaması:
   - ALTTAN / ÜSTTEN: eviyenin montaj şekli
   - ARKA ÇITA 4 CM
   - kırmızı "4 CM": alın
   - kenar profili (NEBULA)
2. **Plan:** Leica ölçüsünün üstüne çizilmiş tezgahlar, kenar ölçüleri, eviye ve ocak boşlukları, her tezgahın arka çıta yüksekliği notu.
3. **Kesim listesi:** her parça ayrı çizilmiş, kesim ölçüleriyle.
4. **Plaka yerleşimi:** kırmızı plaka çerçevesi içinde tezgahlar, artan şeritlerden alın ve çıtalar.

Katmanlar altı dosyada da aynı; `tezgah_plani.dxf` bu düzende yazılır:

| Katman | İçerik |
|---|---|
| 0 | kontur, boşluk, yazı |
| 45 (kırmızı) | alınlı kenar, ek çizgisi, plaka çerçevesi |
| DIMENS | ölçüler |
| HIDDEN | 45° yarım daire işaretleri |
| APC (mavi) | cilalı kenar, yan şerit |
| LEICA_3DDISTO_2D / _ID / _POINT_ENTITY | ham lazer çizgisi, nokta numarası, nokta |

## 2. Ölçüyü okuma
- **Geçiş çizgisi:** Leica, operatör bir tezgahtan ötekine geçerken de çizgi kaydeder. Kendi üstüne kapanan nokta grupları ayrı tezgahtır. (İntema: 26→27 arası 2073 mm geçiş, ada tezgahı ayrı.)
- **Referans noktası:** Düz kenarda tek noktalık girinti kenar değil, işarettir. Aynı kenardaki iki işaretin ortası eviyenin yeridir. (İntema: 17 ve 19, eviye tam ortalarında.)
- **Eğim korunur:** Kenarlar dike zorlanmaz, ölçülen gerçek eğimiyle kesilir. Lazerin giremediği köşelerdeki pahlar (en çok 523 mm görüldü) iki kenar uzatılarak köşeye çevrilir. Duvardaki gerçek kademeler (ör. 55 mm) aynen kalır.
- **İşaret grubu:** 2–3 noktalık eğik girinti de kenar değil, cihaz işareti olabilir. Sistem bunu sorar, onaysız geçmez.

## 3. Kenar payları (iki projede de ölçüldü)
| Kenar | Mimarın yaptığı | İntema | Esma |
|---|---|---|---|
| Alınlı ön kenar (kırmızı, 45° gönye) | ölçünün dışına taşırır | +10 mm | +20 mm uzun önde, +10 mm kısa uçlarda |
| Duvar kenarı | 5 mm içeri | −2 … −5 mm | −3 … −4 mm |

**Ön taşma her işte farklı:** z-o 6, İntema 10, Zeyden ve Esma 20, Lavin 25, Marmaris 30 mm. Aynı işte kenardan kenara da değişebilir (Zeyden: önde 20, yan kenarda 5, sol uçta 0; Marmaris 24-25: 15). Ölçüden bulunamaz, nota yazılır.

**Duvar payı:** 5 mm (Lavin, z-o, Zeyden, Marmaris). Duvar arada bombeliyse en çıkıntılı noktadan 5 mm. Yan duvara dayanan kol ucu 0–3 mm; sistem 2 alır.

**Kenar doğrusu:** Mimar kenarı ilk ve son lazer noktasından geçirir; doğruya uymayan uç nokta sayılmaz.

**Ön kenarlar ölçüden bulunur:** Ölçü iç ön köşeden başlayıp orada bitiyor; iki yöne ilk dış köşeye kadar olan kenarlar öndür (incelenen işlerin hepsinde tuttu). **Kol uçlarının açıkta mı duvarda mı olduğu ölçüde yok**, nota yazılır (`açık uç: 4-7` ya da `açık uç yok`).

## 4. Parçalara bölme
- **Köşede L parça yok:** Tezgah düz parçalara bölünür, ek köşede olur. Köşede genellikle öndeki çizginin devamıdır.
- **Ek, taşmanın 6 mm gerisindedir:** Köşeyi alan kolun taşmış ön çizgisi ek hizasında 6 mm geri basar ve ek bu çizgiden geçer. Basamak Lavin, z-o ve Marmaris'te tam 6,0 mm; kural Esma'da da mimarın boyunu verdi (3174).
- **Çapraz ek:** Duvar tarafındaki iç köşe, öndeki iç köşeye yakınsa ek bu iki köşeyi birleştirir ve çapraz olur. (Zeyden 319 mm, İntema 217 mm.)
- **Köşeyi kim alır:** L tezgahta kısa kol, U tezgahta ortadaki kol (iki köşeyi de). (Esma: kol 1200×616 köşeyi almış, düz kısım 3174×616, tek ek. Sistem: 1199×617 + 3188×615.)
- **Uzun parça olabildiğince uzun:** Plakadan uzun kollarda ek uca ya da köşeye yakın konur, eviyeli parça uzun kalır. (İntema: 660 + 3152, eviye uzun parçada. Sistem: 691 + 3122.)
- **Ek boşluğa yaklaşmaz:** Ek, eviye veya ocak boşluğuna en az 100 mm uzak kalır.
- **Küçük parça yok:** 0,3 m²'den küçük tezgah parçası kesilmez.

## 5. Ek parçalar (kesim listesinde)
- **Alın:** Kenar kenar değil, plaka boyunda şeritler kesilir; kenarlar bu şeritlerden çıkar. Şerit sayısı Zeyden 3, Lavin 2, z-o 2 (sistem aynı). **Şerit eni taş kalınlığıdır:** Amazonica 3,9 → 39; Milet 4 → 40; Dekton 4,2 → 42; Taj Mahal 3,8 → 39; Montblanc 2,4 → 25,5 mm. Esma ayrıksı: taş 3,9, şerit 50 mm. Nota `taş: Milet 4 cm` yazılır, `alın şeridi ...` varsa o geçerlidir. Mimar şeridi plaka çerçevesinden 5–20 cm uzun çiziyor; sistem net plaka boyunda keser.
- **Davlumbaz:** Panelin davlumbaz eninde 20 cm çıkıntısı ve üstüne ~50 cm yükseklikte ayrı bir parça (z-o 700×500, Marmaris 839×503).
- **Yan şerit:** Panel gelmeyen yan duvara z-o'da 50 mm, Marmaris'te 100 mm şerit konmuş. Kendiliğinden eklenmez, nota `şerit` ya da `ek parça` yazılır.
- **Plaka çerçeveleri:** 3200×1600 (Zeyden, Lavin, z-o), 3100×1520 (Marmaris), 3300×1470 (İntema), 3200×800 (Esma).
- **Arka çıta:** Duvar kenarlarına, tezgah başına yükseklik notu ile. İntema'da 4 cm; Esma'da 10 cm ve 15,9 cm.
- **Plakadan uzun şerit:** Eşit parçalara bölünür.

- **Duvar paneli:** Duvar plakaya sığıyorsa panel tek parça, tezgah ekinin üstünden geçse bile (Lavin 1444 ve 1527). Sığmıyorsa ek, tezgahın ek yerine gelir (z-o: 2874). Yükseklik duvardan duvara değişebilir (Lavin: 60 cm, ocak duvarında 120 cm).
- **Panel boyu, köşelerde:** Panel ölçülen duvar boyundan başlar. İç köşede duvar payı kadar içeriden, dış köşede panel kalınlığı (20 mm) kadar uzun ve 45° kesilir. Yan duvarın paneli arka panele dayandığı için panel kalınlığı kadar kısadır. Mimarın 17 paneliyle fark en çok 11 mm. Kesin kuralı dosyalardan çıkmadığı için Kontrol adımı bu boyları turuncu gösterir; `panel 18-19: 573` ile elle yazılır.
- **Köşe dönüşü:** 60 cm'den kısa duvarın iki yanı da duvarsa ona da panel gelir (kolon yanı, niş). Ön kenara bitişik kısa uca kendiliğinden gelmez; gelecekse `panel var: 22-23` yazılır.

## 6. Boşluklar
- **Alttan eviye:** ön kenardan 105 mm (Marmaris 104,7, Lavin 105,3, İntema 114,9). Arkasında, planda, ortası 54 mm geride Ø35 musluk deliği.
- **Üstten eviye ve ocak:** derinlikte ortada.
- **Kural uymuyorsa:** satırın sonuna `önden 50` yazılır (bitmiş ön kenardan kesime, mm). Geniş yarımadada ocak ortaya değil kenara yakın istenebilir.
- **Anlaşılmayan söz:** eviye / ocak satırında okunamayan söz kalırsa kesim açılmaz, onayla da geçilmez. Açıklama `#` sonrasına yazılır.
- **İntema:** eviye 684×384, alttan montaj; iki referans noktasının ortasında, derinlikte merkezden 17 mm öne kaymış.
- **Esma:**
  - granit gömme eviye 864×503 R17,5, önden ve arkadan 99 mm
  - ocak 561×481, arkadan 71, önden 65 mm
- Esma ölçüsünde boşluk işareti olmadığı için Esma testinde boşluklar karşılaştırılmıyor.

## 7. Sisteme ölçü notunda verilenler
```
eviye 684x384 r10 alttan
alın kenarları: 1-2, 8-9, 23-26, 27-28, 31-33     (23-26 = 23-24, 24-25, 25-26; 6-1 = kapanış kenarı)
alın 4 cm
arka çıta 4 cm
ön taşma 10
plaka 3300x1470
eviye 840x480 r17.5 yer 32+606     (32 numaralı noktadan kenar boyunca 606 mm; `yer 15-16` = iki noktanın ortası)
açık uç: 4-7, 21-25                (ya da: açık uç yok)
işaret noktaları: 8, 9             (gerçek oyuksa: kenar noktaları: 8, 9)
uzat 24-25: 510                    (kenarı ölçünün dışına uzatır)
tezgah arası 50 cm                 (ya da: arka çıta 4 cm / arka yok)
taş: Milet 4 cm                    (alın şeridinin eni buradan gelir)
davlumbaz 700 yer 8-9              (20 cm çıkıntı ve 50 cm üst parça kendiliğinden; `davlumbaz üstü yok`)
taşma 4-7: 0                       (yalnız bu kenarın taşması; eksi sayı içeri alır)
taşma 5-6: -4/-2                   (iki ucu farklı pay: ilk sayı 5, ikinci sayı 6 ucunda. Dolaba dayanan uçta atölye arkadan 4, önden 2 mm çeker; yazılmazsa iki ucu da 2 mm)
alın şeridi 39 mm                  (kesilecek şerit eni)
şerit 1700x50                      (ek düz şerit; `şerit 2 adet 1700x50`)
panel 5-12: 613+2874               (panel boyları, odadan bakınca soldan sağa)
uzun parça 3081                    (plakaya sığmayan kolun uzun parçası)
ek parça 880x70                    (lazerde olmayan düz parça; `ek parça 2 adet 880x70`)
davlumbaz 841 yer 1+282            (`yer 8-9` da olur; konum ocaktaki gibi yazılır)
panel yok: 3-4                     (bu duvara panel gelmez; birden çok: 3-4, 24-26)
panel yüksekliği 6-8: 120 cm       (yalnız bu duvarın paneli; öbürleri `tezgah arası` ölçüsünde)
pencere 643 yer 14+220 tezgahtan 285   (eni 643, altı tezgahtan 285 mm yukarıda; altında panel kalır)
priz 122x63 yer 18+217 tezgahtan 158   (deliğin altı tezgahtan 158 mm yukarıda; her delik ayrı satır)
pencere: 14-19                     (iki nokta arasına panel gelmez)
duvar payı 5 mm                    (duvar kenarları ve uçlar; yazılmazsa duvar 5 mm, yan duvara dayanan uç 2 mm)
kalınlık düş 3,8 cm                (bütün panel yüksekliklerinden düşülür; kağıtta dolap üstünden ölçülmüşse)
panel yüksekliği 8-12: 63,2-62,7 cm    (sol ve sağ uç farklı: üstü eğik panel)
priz 4'lü duvar 8-12 soldan 2350 üstten 340   (kağıttaki gibi; yuvarlak kasaların soluna ve üstüne. Tek delik 51x63, her ek kasa +71 mm)
priz 2'li duvar 8-12 soldan 300 tezgahtan 200   (yükseklik tezgahtan ölçüldüyse)
pencere 643 duvar 8-12 soldan 1200 tezgahtan 285   (pencerenin sol kenarı panelin sol ucundan; `tezgahtan` yoksa tezgaha kadar iner)
davlumbaz 700 duvar 8-12 soldan 900   (davlumbazın sol kenarı panelin sol ucundan)
kertik 45x315 duvar 9-12 soldan 0  (panelin üst kenarından oyuk: en x derinlik)
cila duvar 15-19 sol üst 212       (görünen panel kenarı; `üst 212` = üst kenarın soldan 212 mm'si)
cila duvar 18-19 sağ üst sağdan 360   (sağdan başlayan cila; `üst soldan 120 üst sağdan 150` iki uç, `sol 281` yanın üstten 281 mm'si, `kertik` oyuğun kenarları)
panel var: 22-23                   (kendiliğinden panel gelmeyen kısa uca panel)
panel kalınlığı 12 mm              (yazılmazsa 20; köşedeki panel boylarını etkiler)
iç köşe r5                         (basamak, davlumbaz ve prizlerin iç köşesi; yazılmazsa keskin)
pencere kenarı 45                  (pencere oyuğunun kenarları 45°, çevre parçaları gelecekse)
parça adı: 1. kat sol              (her parçanın üstünde yazar)
ek parça 954x110-93 45: alt ad: pencere sol      (lazerde olmayan parça; sağ ucu 93)
ek parça 2 adet 900x600 delik 520x490 r5 soldan 190 alttan 55 cila: alt   (delikli ada)
ek parça 2890x600 duvara 45: sol cila: üst oyuk üst soldan 1116 643x316   (`duvara` = altı tezgaha oturur; `oyuk` kenar ortasında, `kertik sağ üst 900x367` köşede)
eviye 760x440 r15 alttan kenar 2-5 soldan 1160 ortası   (dolap yerine eviyenin ortası ölçüldüyse)
eviye kenar 2-5 soldan 600 dolap 1125   (kesim ölçüsü yazılmazsa delik açılmaz, dolabın yeri kesik çizgiyle gösterilir ve onay istenir)
ocak 560x490 r5 kenar 18-19 sağdan 20 dolap 565 sola 60
alın 17-18: 155 mm                 (bu kenarın alnı şeritten değil, ayrı parçadan)
ayak 7-8: 760x909                  (kenardan yere inen parça; `ayak 9-11: 595x909` kenarın bir kısmındaysa şeritten düşülür)
ek tezgah 600x435 alın ön sol      (lazerde olmayan küçük tezgah; yamuksa `885/820x540` = ön/arka)
uç dik: 16-17                      (ölçülen uç eğikse duvara dik, içteki noktadan kesilir)
duvar çizgisi 13-14                (tezgah köşesi bu eğik duvarda biter)
pencere 1200 yer 15+400            (1200 mm geniş, ortası 15 numaradan duvar boyunca 400 mm ileride)
```

Ölçü kağıdı renkleri (Gizea Çeşme): yeşil kenar = duvar payı kadar içeri, pembe kenar = yanında yazan `+` kadar dışarı, "kalınlık düş" = panel yüksekliğinden tezgah kalınlığı düşülür.

- **Uç yüzü dışarıdan ölçülmüşse:** Tezgahın dayandığı boy dolabının iki noktası ön kenarın dışında kalabilir (gizea 2: 4-5, 3: 4-5, 4: 23-24). Uç, bu noktalardan tezgaha yakın olanından geçer ve duvara diktir; kağıtla farkı en çok 5 mm çıktı.
- **Dik olmayan mutfak:** Kısa kenarlar ortak eksene değil, komşu uzun duvara göre dik ya da paralel kurulur.
- **Eğik kısa duvar:** 90 cm'den kısa duvarın bütün noktaları tek doğrudaysa (3 mm) ve eğim 5°'yi geçmiyorsa duvar ölçüldüğü gibi eğik kalır (Alpesin 4-5: 3,4°; mimar da eğik çizdi). Düzlenseydi taş bir ucunda duvara 9 mm girerdi. Noktalar dağınıksa ya da eğim daha büyükse kenar düzlenir (İntema 33-35).

## 8. Sınama sonuçları
| Proje | Örtüşme | En büyük sapma | Parçalar (sistem / mimar) | Sonuç |
|---|---|---|---|---|
| İntema | %99,9 | 19 mm | 2126 + 688 + 3122 + 1424 / 2127 + 660 + 3152 + 1425 | geçti |
| Esma (ana L) | %99,6 | 2 mm | 1199 + 3174 / 1200 + 3174 | geçti |

Geçme şartı: en az %97 örtüşme ve en fazla 25 mm sapma.

Parça parça karşılaştırma (`python -m mermer.final_dogrula`, mimarın final parçalarıyla):

| İş | Örtüşme | Parçalar (sistem / mimar) | En büyük kenar sapması |
|---|---|---|---|
| zeyden | %99,5 | 2450 + 1887 / 2445 + 1887 | 11 mm |
| lavinia | %99,9 | 2893 + 1856 + 884 / 2893 + 1858 + 883 | 6 mm |
| zeyden2 | %99,8 | 2539 + 2876 + 379 / 2540 + 2878 + 381 | 6 mm |
| marmaris | %99,8 | 3081 + 2094 + 1865 / 3081 + 2095 + 1859 | 5 mm |

Mimarın 7 final dosyasındaki 150 parçanın hepsi uygulamadan çizdirilip karşılaştırıldı (tezgah, panel, alın, ada, pencere çevresi; ölçü, delik, 45° işareti ve yazılar):

| İş | Mimarın parçası | Lazer ve kısa nottan çıkan | `ek parça` satırıyla çizilen | Sınırı aşan |
|---|---|---|---|---|
| Alpesin | 11 | 6 | 5 | |
| Esma | 25 | 4 | 21 | |
| İntema | 29 | 3 | 26 | bir tezgah 3,7 mm; bir eviyenin yeri 18 mm |
| Lavin | 19 | 6 | 13 | |
| Marmaris | 48 | 7 | 41 | hafif çarpık 6 tezgah, 2–7,5 mm |
| Zeyden | 6 | 2 | 4 | |
| z-o | 12 | 9 | 3 | |

- **Lazer ve nottan çıkan 37 parça:** parçalar üst üste en iyi oturtulduğunda kenar farkı en çok 5,9 mm (toplam boy farkı bunun iki katına çıkabilir); delik yeri farkı en çok 8,8 mm (İntema'daki eviye dışında). Panel boyları ve cihaz yerleri notta mimarın ölçüsüyle yazıldı.
- **`ek parça` ile çizilen 113 parça:** ölçüleri mimarın dosyasından alınıp nota yazıldı; sınır 1 mm. Bu, uygulamanın o parçayı çizebildiğini gösterir, ölçüyü kendisinin bulduğunu göstermez. Çoğu ham boy alın şeridi (mimar 3250–3400 çiziyor, sistem plaka boyunda keser), ada, pencere çevresi ve lazer dosyası elimizde olmayan kattır.

**Dikkat:** Kurallar bu işlerden çıkarıldı; notlardaki cihaz ölçüsü ve yeri, uzatma, taşma ve plaka boyu da mimarın finalinden alındı.
Bu yüzden tablo bağımsız bir sınama değildir. Yeni bir işte, final görülmeden denenmelidir.

**Çizimdeki yazılar (çözüldü):** "alt" panelin tezgaha gelen alt kenarı; "i" görünen cilalı kenar, yanındaki sayı cm olarak boyu (i28.1 = 281 mm).

## 9. Henüz anlaşılmayanlar
- **Ön taşmanın nedeni:** 6 ile 30 mm arasında; hangi işte neden o sayının seçildiği dosyalardan çıkmıyor.
- **Arka çıta kapsamı:** Mimarın çok kısa duvar kenarlarına çıta koyup koymadığı. Sistem 200 mm'den uzun her duvar kenarına koyuyor.
- **Ölçü dışı parçalar:** Yan panel, ada ve pencere çevresi lazerde olmadığı için kendiliğinden çıkmaz; `ek parça` satırıyla ya da **Taş ve ekler** adımındaki formla eklenir. Pencere, priz ve panelsiz duvar nota yazılır; yazılmazsa duvar dolu panel çıkar.
- **Panel boyu:** Köşelerde mimarın paneli bizimkinden en çok 11 mm uzun ya da kısa; hangi köşede ne kadar pay bıraktığı dosyalardan çıkmıyor.
- **Marmaris sol uç:** Uç, tezgahın önündeki 3 ve 4 numaralı noktalarla hizalı (duvardan 40 mm içeride). Muhtemelen önündeki engele göre; tek örnek olduğu için nota yazılır (`taşma 5-6: -40`).
- **Zeyden:** Mimarın kısa kolu ölçüden yaklaşık 510 mm uzun; nedeni bilinmiyor.
- **İntema ek yeri seçimi:** Mimar 660 mm, sistem 688 mm.
