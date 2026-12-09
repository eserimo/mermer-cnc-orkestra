# Mermer AI — ölçüden CNC'ye otomatik iş akışı

Amaç: mermer atölyesinde mimarın yaptığı işi (ölçüyü çizime çevirmek, parçaları plakaya yerleştirmek,
CNC'ye dosya hazırlamak) otomatikleştirmek ve plakadan en yüksek verimi almak.

## Kurulum

```bash
python3 -m venv .venv
.venv/bin/pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m pytest -q          # testler
.venv/bin/python mermer_ai.py          # masaüstü uygulaması (yalnız sunucu: --sunucu, port 8765)
```

DWG okumak için LibreDWG (`brew install libredwg`), DWG yazmak için ODA File Converter gerekir.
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

```bash
.venv/bin/python mermer_ai.py            # masaüstü penceresi
.venv/bin/python mermer_ai.py --sunucu   # pencere yok; atölyedeki başka bilgisayarlardan tarayıcıyla
```

| Ajan | Görev | Yapay zeka |
|---|---|---|
| Ölçü | Serbest ölçü notu / Leica DXF → iş spesifikasyonu, eksikleri listeler | Claude (yapılandırılmış JSON); bağlantı yoksa kural tabanlı ayrıştırıcı |
| Tasarım | Tezgah, gönye dışı duvar, eviye/ocak, alın, süpürgelik, ek yeri | Deterministik kural motoru |
| Damar | Plaka fotoğrafı → perspektif düzeltme, damar haritası, damar yönü, kusur tespiti | OpenCV görüntü işleme |
| Yerleşim | ~100 aday yerleşimi dener: en az plaka, sonra en güzel damar, sonra en büyük artık | Arama + estetik puan |
| Hata Kontrol | Her adımdan sonra denetler; düzeltebileceğini ilgili ajana geri yollar, düzeltemezse insan onayına durdurur | Kurallar + Claude ikinci göz |
| CNC | Katmanlı DXF + G-kodu, makinenin sıcak klasörüne iş paketi, artıkları stoğa ekler | — |

Claude için: `ant auth login` (ya da `ANTHROPIC_API_KEY`). Model `claude-opus-5-5`, ret durumunda sunucu taraflı yedek model açık.

## Web / telefon erişimi (bulut sunucusu + atölye ajanı)

```
 Telefon (tarayıcı) ──HTTPS──► Bulut sunucusu (bulut/)              Atölye PC (atolye_ajani.py)
  giriş, ölçü yükle             iş kuyruğu → orkestra → sonuç  ◄──── dışarı bağlanır, onaylı işi
  sonucu gör, onayla, gönder    kullanıcılar, plaka stoğu             makinenin sıcak klasörüne bırakır
```

- Ölçü notu ya da DXF yüklenince iş sıraya girer ve ajanlar kendiliğinden çalışır; ilerleme telefonda canlı görünür.
- Usta "Atölyeye gönder" deyince kullanılan plakalar stoktan düşer, artıklar stoğa eklenir.
- Atölye ajanı işi alıp DXF + G-kodu + `is.json`'u sıcak klasöre bırakır. **Kesimi yine tezgah başında usta başlatır**; site makineyi uzaktan çalıştırmaz.
- Atölyenin ağında port açmak gerekmez: ajan yalnız dışarı (HTTPS) bağlanır.

**Giriş ve roller:** İlk kaydolan kullanıcı yönetici olur. Sonraki kayıtlar yönetici onaylayana kadar giriş yapamaz.
Roller: `yonetici` (kullanıcı onayı, atölye cihazları), `usta` (iş yükler, onaylar, gönderir, stok), `izleyici` (yalnız görür).
Şifreler scrypt ile, oturum ve cihaz anahtarları SHA-256 özetiyle saklanır; hatalı girişler sınırlanır.

```bash
# yerelde deneme (http olduğu için güvenli çerez kapalı)
MERMER_GUVENLI_CEREZ=0 .venv/bin/uvicorn bulut.sunucu:uygulama --factory --port 8000
# sunucuda (HTTPS önündeki ters vekilden gelir)
docker build -t mermer-ai . && docker run -d -p 8000:8000 -v mermer-veri:/veri mermer-ai
```

Atölye bilgisayarında (yalnız Python gerekir, ek paket yok). Anahtarı web'de **Yönetim → Atölye bilgisayarları**'ndan alın:

```bash
python atolye_ajani.py --sunucu https://mermer.ornek.com --anahtar <ANAHTAR> --klasor "D:/CNC/Kuyruk"
```

Bulut sunucusunun verileri (`MERMER_BULUT_VERI`, varsayılan `bulut_veri/`): SQLite veritabanı, iş dosyaları, plaka fotoğrafları. Düzenli yedekleyin.

## Ham Leica 3D Disto ölçüsü

Disto'nun 2D DXF'i (metre, nokta numaralı tek kontur) doğrudan okunur: birim mm'ye çevrilir, açık kontur
kapatılıp işaretlenir, sivri köşe / ince boğaz bulunur, plakadan büyük L/U tezgah içbükey köşelerden en kısa
ek boyuyla bölünür ve `tezgah_plani.dxf` (kontur, parçalar, ek yerleri, kenar ölçüleri, nokta no.) çizilir.
ODA File Converter kuruluysa aynı plan DWG olarak da yazılır.

## Mimar kuralları ve doğrulama

Tüm kurallar, kanıtları ve sınama sonuçları: [MIMAR_KURALLARI.md](MIMAR_KURALLARI.md).


`mermer/leica_kural.py`: mimarın DWG'si ile karşılaştırılarak çıkarılan kurallar:
1. **Geçiş çizgisi:** Kendi üzerine kapanan alt döngüler ayrı tezgahtır; aradaki uzun çizgi operatörün geçişidir.
2. **Referans noktası:** Düz kenarda tek noktalık V girinti kenar değil, işarettir.
3. **Diklik:** Pahlar köşeye çevrilir, kenarlar eksene ve ölçü noktalarının ortalamasına oturur.
4. **Boşluklar:** Eviye/ocak ölçüsü nottan (`eviye 684x384 r10`) gelir, yeri iki referans noktasının ortasıdır.

`python -m mermer.dogrula <leica.dxf> <mimar.dwg>` sistemin çizimini mimarınkiyle Leica nokta numaraları
üzerinden hizalayıp karşılaştırır (örtüşme %, en büyük sapma, boşluk konumu, görsel). DWG okumak için LibreDWG gerekir.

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
