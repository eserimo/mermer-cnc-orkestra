# Mimarın çalışma kuralları

Kaynak: mimarın iki gerçek projesi. İkisi de aynı kişinin elinden çıkmış ve AutoCAD 2022 ile çizilmiş.

| Proje | Taş | Tarih |
|---|---|---|
| ADS İntema Güzelbahçe | Dekton Adia | 01.12.2026 |
| ADS Esma Hanım Ayrancılar | Lamar Versace Gold | 07.12.2026 |

Her kuralın yanında hangi projede görüldüğü yazıyor. Sistem bu kurallarla çalışıyor ve `python -m mermer.dogrula` ile mimarın çizimine karşı sınanıyor.

## 1. Çizim düzeni (iki projede aynı)
Bir DWG'de dört bölüm var:
1. **Başlık ve açıklama:** proje adı, taş adı, kodu, tarih ve çizen. Altında çizgi türü açıklaması:
   - ALTTAN / ÜSTTEN: eviyenin montaj şekli
   - ARKA ÇITA 4 CM
   - kırmızı "4 CM": alın
   - kenar profili (NEBULA)
2. **Plan:** Leica ölçüsünün üstüne çizilmiş tezgahlar, kenar ölçüleri, eviye ve ocak boşlukları, her tezgahın arka çıta yüksekliği notu.
3. **Kesim listesi:** her parça ayrı çizilmiş, kesim ölçüleriyle.
4. **Plaka yerleşimi:** kırmızı plaka çerçevesi içinde tezgahlar, artan şeritlerden alın ve çıtalar.

## 2. Ölçüyü okuma
- **Geçiş çizgisi:** Leica, operatör bir tezgahtan ötekine geçerken de çizgi kaydeder. Kendi üstüne kapanan nokta grupları ayrı tezgahtır. (İntema: 26→27 arası 2073 mm geçiş, ada tezgahı ayrı.)
- **Referans noktası:** Düz kenarda tek noktalık girinti kenar değil, işarettir. Aynı kenardaki iki işaretin ortası eviyenin yeridir. (İntema: 17 ve 19, eviye tam ortalarında.)
- **Diklik:** Pahlar ve küçük sapmalar düzeltilir, köşeler dik yapılır. Kenar, gerçek ölçü noktalarının dışa doğru en uçtakine oturur. (İntema: ada ucundaki 7° eğik kenar en dıştaki noktadan düzlenmiş.)

## 3. Kenar payları (iki projede de ölçüldü)
| Kenar | Mimarın yaptığı | İntema | Esma |
|---|---|---|---|
| Alınlı ön kenar (kırmızı, 45° gönye) | ölçünün dışına taşırır | +10 mm | +20 mm uzun önde, +10 mm kısa uçlarda |
| Duvar kenarı | montaj payı kadar içeri çeker | −2 … −5 mm | −3 … −4 mm |

Montaj payı kenar uzadıkça artıyor; sistem bunu 2 mm + her 1,3 m için 1 mm olarak hesaplıyor (iki projede de en fazla 1 mm hata).

**Hangi kenarın alınlı olduğu ölçüde yazmıyor.** Mimar bunu sahadan biliyor; sistemde ölçü notuna yazılması gerekiyor (bkz. 7).

## 4. Parçalara bölme
- **Köşede L parça yok:** Tezgah düz parçalara bölünür, ek köşede ve kenara dik olur.
- **Kol köşeyi alır:** Kesim içbükey köşeden geçer. (Esma: kol 1200×616 köşeyi almış, düz kısım 3174×616, tek ek. Sistem: 1199×617 + 3168×617.)
- **Uzun parça olabildiğince uzun:** Plakadan uzun kollarda ek uca ya da köşeye yakın konur, eviyeli parça uzun kalır. (İntema: 660 + 3152, eviye uzun parçada. Sistem: 1003 + 3250.)
- **Ek boşluğa yaklaşmaz:** Ek, eviye veya ocak boşluğuna en az 100 mm uzak kalır.
- **Küçük parça yok:** 0,3 m²'den küçük tezgah parçası kesilmez.

## 5. Ek parçalar (kesim listesinde)
- **Alın:** Her alınlı kenara, kenar boyunda şerit. Yüksekliği İntema'da 4 cm, Esma'da 5 cm. Şerit eni İntema'da 42 mm (4 cm + 2 mm gönye payı), Esma'da 50 mm.
- **Arka çıta:** Duvar kenarlarına, tezgah başına yükseklik notu ile. İntema'da 4 cm; Esma'da 10 cm ve 15,9 cm.
- **Plakadan uzun şerit:** Eşit parçalara bölünür.

## 6. Boşluklar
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
```

## 8. Sınama sonuçları
| Proje | Örtüşme | En büyük sapma | Parçalar (sistem / mimar) | Sonuç |
|---|---|---|---|---|
| İntema | %97,7 | 24 mm | 2033 + 1003 + 3250 + 1424 / 2127 + 660 + 3152 + 1425 | geçti |
| Esma (ana L) | %99,6 | 7 mm | 1199 + 3168 / 1200 + 3174 | geçti |

Geçme şartı: en az %97 örtüşme ve en fazla 25 mm sapma.

## 9. Henüz anlaşılmayanlar
- **Çizimdeki "alt" ve "i51.9 / i52.3" işaretleri:** Muhtemelen alt yüz ve açı işaretleri.
- **Ön taşma farkı:** Esma'da bazı kenarlarda 20 mm, bazılarında 10 mm; seçim mantığı iki örnekten çıkmıyor.
- **Arka çıta kapsamı:** Mimarın çok kısa duvar kenarlarına çıta koyup koymadığı. Sistem 200 mm'den uzun her duvar kenarına koyuyor.
- **Ölçü dışı parçalar:** Tezgah arası duvar panelleri, yan paneller ve İntema'daki büyük ada Leica ölçüsünde yok. Sistem bunları henüz üretmiyor.
- **İntema ek yeri seçimi:** Mimarın köşe parçasını neden 660 mm seçtiği; sistem 1003 mm buluyor.
