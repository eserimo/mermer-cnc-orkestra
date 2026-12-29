# Mermer AI — ölçüden CNC'ye otomatik iş akışı

Amaç: mermer atölyesinde mimarın yaptığı işi (ölçüyü çizime çevirmek, parçaları plakaya yerleştirmek,
CNC'ye dosya hazırlamak) otomatikleştirmek ve plakadan en yüksek verimi almak.

**Uygulamayı ilk kez mi kullanıyorsunuz?** Ekran görüntülü kılavuz: [Mermer AI nasıl çalışır? (PDF, 8 sayfa)](docs/Mermer_AI_kilavuzu.pdf). Hangi kutuya ne yazılacağı, örneklerle: [Nereye ne yazılır? (PDF, 6 sayfa)](docs/Mermer_AI_nereye_ne_yazilir.pdf)

## Kurulum

```bash
python3 -m venv .venv
.venv/bin/pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m pytest -q          # testler
.venv/bin/python mermer_ai.py          # masaüstü uygulaması (yalnız sunucu: --sunucu, port 8765)
```

DWG indirmek için ücretsiz [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) bir kez kurulur (Mac, Windows, Linux);
kurulu değilse yalnız DXF verilir. Yeri farklıysa `MERMER_ODA` ile yazılır. LibreDWG yalnız `mermer.dogrula` komutu için gerekir.
Claude ile ölçü notu yorumlama isteğe bağlıdır: `ant auth login` ya da `ANTHROPIC_API_KEY`; yoksa kural tabanlı ayrıştırıcı çalışır.

## Akış

```
 SAHA                     YAPAY ZEKA KATMANI              KURAL MOTORU (deterministik)        ATÖLYE
 ─────                    ──────────────────              ────────────────────────────        ──────
 Leica 3D Disto DXF ─┐                                    generator.py                         Köprü testere
 Ölçü notu / WhatsApp├─► LLM: serbest ölçüyü  ──► JSON ─► • tezgah + gönye dışı duvar açısı ─► (giyotin kesim)
 Fotoğraf / kroki   ─┘   iş spesifikasyonuna    spec     • eviye/ocak boşlukları (katalog)    CNC router /
                         çevirir, eksikleri            • alın, süpürgelik, yan panel         waterjet
 Mimarın eski DXF'i ───► dxf_import.py ──────────────► • ek yeri (boşluklardan uzak)        (boşluklar)
                                                       nesting.py
                         İnsan onayı (usta/mimar  ◄──  • plaka + artık stok + kusurlar   ──► plaka_X.dxf
                         raporu kontrol eder)          • testere payı, damar kilidi          plaka_X.nc
                                                       • doğrulama (çakışma/taşma)           kesim_listesi.csv
                                                                                             rapor.html (3B)
```

**Temel ilke:** Yapay zeka ölçü *uydurmaz*. LLM sadece serbest girdiyi yapılandırılmış JSON'a çevirir ve
eksik bilgiyi sorar; tüm geometri ve kesim dosyaları test edilmiş deterministik kodla üretilir ve
üretime gitmeden önce `dogrula()` ile kontrol edilir.

## Şu an çalışan prototip

| Modül | Ne yapar |
|---|---|
| `mermer/dxf_import.py` | Mimarın / Leica'nın DXF'ini okur, kapalı konturları parçalara, iç konturları eviye/ocak boşluğuna çevirir, tipini sınıflar |
| `mermer/generator.py` | Ölçü JSON'undan parça üretir: gönye dışı duvar, katalogdan boşluk, alın/süpürgelik, 3200 mm üstü otomatik ek yeri |
| `mermer/nesting.py` | Giyotin yerleşim (köprü testere ile kesilebilir), 4 sıralama stratejisi dener, artık stoğu önce kullanır, plakadaki kusurlardan kaçar, damar kilidi |
| `mermer/cnc.py` | Plaka başına katmanlı DXF (PLAKA, KESIM_DIS, KESIM_IC, ETIKET, KUSUR) + genel ISO G-kodu |
| `mermer/report.py` | Verim, kesim listesi, plaka çizimleri ve döndürülebilir 3B önizleme içeren HTML rapor |

```bash
.venv/bin/python -m mermer.cli dxf examples/ads_esma_hanim_ayrancilar.dxf --plaka 3400x2000 --cikti cikti/esma_hanim
.venv/bin/python -m mermer.cli spec examples/esma_hanim_olcu.json --cikti cikti/olcuden_uretim
.venv/bin/python -m pytest -q test_mermer.py
```

## Masaüstü uygulaması (ajan orkestrası)

Ekran şu an yalnızca **2D lazer çizimi (DXF) + notlar → final çizim (DXF)** akışını gösterir. Plaka stoğu, plaka fotoğrafı,
G-kodu ve makine kuyruğu bu akışta kullanılmaz (`Baglam.sade=True`); kodları ileride açılabilsin diye durur.
Plaka ölçüsü nota yazılır (`plaka 3200x1600`, kullanılabilir net alan), yazılmazsa 3200×1600 alınır ve uyarı verilir.

```bash
.venv/bin/python mermer_ai.py            # masaüstü penceresi
.venv/bin/python mermer_ai.py --sunucu   # pencere yok; bu bilgisayarda tarayıcıdan http://127.0.0.1:8765
MERMER_AG=1 .venv/bin/python mermer_ai.py --sunucu   # aynı Wi-Fi'deki telefon ve bilgisayarlardan da
```

`MERMER_AG=1` ile açılınca "Telefondan" diye bir adres yazar; sonundaki 8 harflik anahtarla birlikte bir kez açılması yeter. Anahtarı
bilmeyen giremez. Telefon yalnız çizim hazırlar; stok, ayar ve CNC'ye gönderme bu bilgisayarda kalır. Anahtarı değiştirmek için
`veri/ag_anahtari.txt` silinir. Bağlantı şifreli değildir (http), yalnız güvendiğiniz Wi-Fi'de açın.

| Ajan | Görev | Yapay zeka |
|---|---|---|
| Ölçü | Serbest ölçü notu / Leica DXF → iş spesifikasyonu, eksikleri listeler | Claude (yapılandırılmış JSON); bağlantı yoksa kural tabanlı ayrıştırıcı |
| Tasarım | Tezgah, gönye dışı duvar, eviye/ocak, alın, süpürgelik, ek yeri | Deterministik kural motoru |
| Damar | Plaka fotoğrafı → perspektif düzeltme, damar haritası, damar yönü, kusur tespiti | OpenCV görüntü işleme |
| Yerleşim | ~100 aday yerleşimi dener: en az plaka, sonra en güzel damar, sonra en büyük artık | Arama + estetik puan |
| Hata Kontrol | Her adımdan sonra denetler; düzeltebileceğini ilgili ajana geri yollar, düzeltemezse insan onayına durdurur | Kurallar + Claude ikinci göz |
| CNC | Katmanlı DXF + G-kodu, makinenin sıcak klasörüne iş paketi, artıkları stoğa ekler | — |

Claude için: `ant auth login` (ya da `ANTHROPIC_API_KEY`). Model `claude-opus-5-5`, ret durumunda sunucu taraflı yedek model açık.

### İşaretleme ekranı

Not elle yazılmak zorunda değildir. Lazer çizimi seçilince ekranda açılır; kenara ya da noktaya tıklanır, seçim nota satır olarak yazılır:

1. **Beş adımda** sorulur: Tezgah (uçlar, ön taşma) → Eviye ve ocak → Duvarlar → Taş ve ekler → Kontrol. Cevabı notta olan adım atlanır; istenen adıma her an dönülür, çizime tıklamak her adımda çalışır.
   Çizimde tıklaması zor kısa kenarlar **Tezgah** adımında listelenir. Bir kol tek plakaya sığmıyorsa **Taş ve ekler** adımı nasıl bölüneceğini gösterir; ek yeri **Uzun parça boyu** ile değiştirilir.
   **Kontrol** adımı final çizime gidecek bütün değerleri listeler. Yazılmayan bilginin yerine alınan değer turuncu görünür (duvar payı 5 mm, alın şeridi 40 mm, plaka 3200x1600 gibi). Eksik ya da hata varken buradan final çizime geçilmez.
2. **Yeşil** kenar duvara dayanır (içeri), **pembe** kenar açıktadır (dışarı, alınlı), **turuncu kesik** uç henüz seçilmemiştir.
3. **+ Eviye / + Ocak:** düğmeye basılır, çizimde yerine tıklanır, ölçüsü seçilir. Sürükleyerek ya da "Soldan / Sağdan" ölçüsü yazılarak düzeltilir. Kesim önündeki kenara paralel açılır; taş kenarına ya da başka kesime 40 mm'den yakın yere konmaz. Hazır ölçüler yalnız kolaylıktır, modelin kağıdındaki kesim ölçüsü esastır. Yer, dolabın başı ve eniyle ya da lazer noktasıyla da yazılabilir. **"Önden"** boşsa derinliği kural belirler (ocak ve üstten eviye ortada, alttan eviye önden 105 mm); yazılırsa taşın bitmiş ön kenarından kesime o kadar kalır (notta `önden 50`). Yarımadada iki yan da açıktır: ön, notta adı geçen kenardır.
   Yeşil kenara tıklanınca panel, priz, pencere, kertik, davlumbaz ve cilalı kenar eklenir. **Duvarlar** adımı köşe dönüşlerini de listeler, her panelin boyunu ve 45° ucunu yazar. Seçili kenarda SOL ve SAĞ yazar; "soldan" ölçüsü o uçtan başlar.
   Dolaba ya da duvara dayanan yan kenarda **Pay → İçeri** seçilince arkadan ve önden ayrı yazılır (atölyede arkadan 4, önden 2 mm); öteki kenarlarda "İki ucu farklı" düğmesiyle.
   Lazerin ölçmediği parça (ada, pencere çevresi, yan panel) **Taş ve ekler** adımında **+ Ek parça** ile çizilir: boyu, eni, 45° ve cilalı kenarları, deliği, köşe kesiği, kenar oyuğu ve adı seçilir; küçük çizimi yanında görünür.
4. Ölçüler cm ya da mm girilir (sağ üstteki düğme); nota motorun birimiyle yazılır. Yanlış seçim "Geri al" ile döner.
5. Tekerlek (dokunmatik yüzeyde iki parmak) ya da `+` / `−` yakınlaştırır, sürüklemek kaydırır, "Sığdır" çizimin tamamına döner. Fare neyin üstündeyse adı çizimin üstünde yazar ve o yer kalınlaşır; tıklama onu seçer. Yarım kalmış eviye, priz gibi bir form çizime ya da "+ Eviye"ye basınca silinmez.

Tek kaynak nottur (`mermer/isaret.py`): çizim her seçimden sonra notun motordaki gerçek karşılığıyla yeniden çizilir, elle yazılan satırlara dokunulmaz.
Başka bir çizim açılınca önceki işin notu kaldırılır. Çizim ya da not değiştiyse alttaki eski sonucun üstünde uyarı çıkar.

## Ham Leica 3D Disto ölçüsü

Disto'nun 2D DXF'i (metre, nokta numaralı tek kontur) doğrudan okunur: birim mm'ye çevrilir, açık kontur
kapatılıp işaretlenir, sivri köşe / ince boğaz bulunur, plakadan büyük L/U tezgah içbükey köşelerden en kısa
ek boyuyla bölünür ve `tezgah_plani.dxf` mimarın katman düzeninde (0, 45, DIMENS, LEICA_*) lazer noktalarının üstüne çizilir.
Final çizimin yanındaki **DWG indir** ikisini tek dosyada verir (`mermer/dwg.py`): solda ölçülü plan, sağda plakalara dizilmiş final, AutoCAD 2018 biçiminde.

### İş kütüphanesi

Lazer çizimi seçilince iş açılır; not her değişiklikten sonra kendiliğinden kaydedilir (`app/kayit.py`, `veri/kayitlar/`). Sayfa yenilenince son iş
kaldığı yerden gelir, eskiler sağ üstteki **İş kütüphanesi**'nden açılır: her işin küçük resmi, tarihleri ve final durumu görünür, adla aranır. Hazırlanmış final çizimi iş açılınca
yeniden indirilebilir; not sonradan değiştiyse "Final eski" yazar.
Aynı iş iki ekranda açıksa biri öbürünün üstüne yazmaz, sorar. Silinen iş yok edilmez, `veri/silinen/` klasörüne taşınır. `veri/` depoya girmez; yedeğini siz alın.

## Mimar kuralları ve doğrulama

Tüm kurallar, kanıtları ve sınama sonuçları: [MIMAR_KURALLARI.md](MIMAR_KURALLARI.md).


`mermer/leica_kural.py`: mimarın DWG'si ile karşılaştırılarak çıkarılan kurallar:
1. **Geçiş çizgisi:** Kendi üzerine kapanan alt döngüler ayrı tezgahtır; aradaki uzun çizgi operatörün geçişidir.
2. **Referans noktası:** Düz kenarda tek noktalık V girinti kenar değil, işarettir.
3. **Kenarlar:** Pahlar köşeye çevrilir, kenarlar ölçülen gerçek eğimiyle çizilir; ön kenarlar ve ek yerleri `mermer/mimar.py` ile bulunur.
4. **Boşluklar:** Eviye/ocak ölçüsü nottan (`eviye 684x384 r10`) gelir, yeri iki referans noktasının ortasıdır.

`python -m mermer.dogrula <leica.dxf> <mimar.dwg>` sistemin çizimini mimarınkiyle Leica nokta numaraları
üzerinden hizalayıp karşılaştırır (örtüşme %, en büyük sapma, boşluk konumu, görsel). Bu komut DWG için LibreDWG ister; `python -m mermer.dwgoku <dosya.dwg>` ek program olmadan okur.

`final_cizim.dxf` (`mermer/final.py`) mimarın düzeninde tek kesim çizimidir. `python -m mermer.final_dogrula` örnek işleri
mimarın final parçalarıyla karşılaştırır.

El yazısı ölçü kağıdı da nota aktarılabilir (soldan/üstten priz, iki ucu farklı panel, `kalınlık düş`, duvar payı, ayak, ek tezgah):
örnekler `examples/gizea/`, satırların listesi [MIMAR_KURALLARI.md](MIMAR_KURALLARI.md). Eviye/ocak kesim ölçüsü yazılmamışsa delik açılmaz, yeri kesik çizgiyle gösterilir ve onay istenir.

## Yol haritası

1. **Atölye verisini topla (1. hafta):** gerçek plaka ölçüleri, makine markası/modeli ve kullandığı CAM yazılımı,
   testere ve freze çapları, standart alın/süpürgelik/ek kuralları, eviye-ocak kataloğu, 5–10 eski iş (ölçü + mimar DXF'i).
2. **Kural motorunu eski işlerle doğrula:** her eski ölçüden üretilen çizim mimarınkiyle karşılaştırılır; fark kalmayana kadar kurallar eklenir
   (L köşe birleşimi, 45° gönye, damlalık kanalı, ankastre lavabo, pah/profil tipi).
3. **LLM girdi katmanı:** Leica DXF + saha notu + fotoğraf → spec JSON; eksik ölçüyü ustaya sorar.
4. **Makine entegrasyonu:** makinenin post-processor'una uygun G-kodu veya doğrudan CAM'in içe aldığı DXF katman düzeni.
5. **Plaka stoğu ve gerçek görüntü:** her plakanın fotoğrafı ile damar/kusur haritası, damar eşleştirme (bookmatch),
   artık parça envanteri; blok → plaka kesim planlaması için 3B blok modeli.
6. **Gerçek şekilli nesting:** L ve açılı parçalar için dikdörtgen yerine gerçek kontur yerleşimi (waterjet/CNC ile kesilen işler için).
