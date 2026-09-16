# WhatsApp Sohbet Arşivi

WhatsApp sohbet yedeklerinizi (ZIP veya klasör) tarayıp modern, tamamen bağımsız bir web arayüzüne dönüştüren Python tabanlı araç. Harici bağımlılık gerektirmez — sadece Python 3.x standart kütüphanesi ile çalışır.

## Özellikler

- **Otomatik Yedek Tarama** — `newdata/` klasörüne ZIP veya klasör koyun, script gerisini halleder
- **Artan Senkronizasyon (Incremental Sync)** — Yeni veriler mevcut sohbetlerle birleştirilir, eski mesajlar korunur
- **Medya Desteği** — Fotoğraf, video, ses, sticker, belge dosyalarını kopyalar ve görüntüler
- **Tema Desteği** — Koyu/aydınlık mod, tercih localStorage'da saklanır
- **Arama** — Tek sohbet içi arama + tüm sohbetler arası global arama
- **Sayfalama** — Büyük sohbetler otomatik olarak sayfalara bölünür (yeni mesajlar üstte)
- **Medya Galerisi** — Tüm medyayı ızgara görünümünde tarayın
- **Modal Görüntüleyici** — Tam ekran fotoğraf/video/ ses oynatıcı, thumbnail şeridi, sol-sağ gezinme
- **Tarih Ayırıcıları** — Yapışkan tarih göstergeleri
- **Responsive Tasarım** — Masaüstü ve mobil uyumlu
- **Derin Bağlantı (Deep Link)** — Belirli bir mesaja URL ile doğrudan erişim (`?msg=msg-1-42`)
- **Otomatik Yedekleme** — Her çalıştırmada önceki `index.html` yedeklenir (maksimum 5 yedek)

## Kurulum

Python 3.7+ yeterlidir. Harici paket gerekmez.

```bash
# Depoyu klonlayın veya dosyaları kopyalayın
cd ./WhatsAppSync
```

## Kullanım

### 1. Yedeklerinizi Hazırlayın

WhatsApp yedek ZIP'lerinizi veya klasörlerinizi `newdata/` dizinine koyun:

```
wp/
  newdata/
    Sohbet_Adi1.zip
    Sohbet_Adi2.zip
    ...
```

Her ZIP/klasör şu formatta olmalıdır:

- `.txt` sohbet dosyası (WhatsApp formatında)
- Medya dosyaları (aynı dizinde): `IMG-YYYYMMDD-WA####.jpg`, `VID-YYYYMMDD-WA####.mp4`, vb.

### 2. Scripti Çalıştırın

```bash
python sync.py
```

### 3. Sonuçları Açın

`synceddata/index.html` dosyasını tarayıcıda açın. Tüm sohbetler ve medyaya buradan erişebilirsiniz.

## Çıktı Yapısı

```
synceddata/
  index.html                    # Ana sayfa — sohbet kartları
  search_index.json             # Global arama indeksi
  backups/                      # Otomatik yedekler (maks. 5)
  html/
    {slug}.html                 # Her sohbet için bağımsız HTML sayfası
  json/
    {slug}.json                 # Ayrıştırılmış mesaj verisi (senkronizasyon için)
  media/
    {Sohbet Adı}/               # Kopyalanan medya dosyaları
```

## Web Arayüzü Özellikleri

### Sohbet Sayfası

- **Mesaj Balonları** — Gönderilen mesajlar (sağ, yeşil), alınan mesajlar (sol, beyaz)
- **Medya Görüntüleme** — Fotoğraf, video, ses, sticker, belge desteği
- **Tarih Ayırıcıları** — Gün bazında yapışkan göstergeler
- **Sistem Mesajları** — Şifreleme uyarıları, katılımcı değişiklikleri
- **Boş Mesajlar** — Tek seferlik medya veya silinmiş mesajlar (yarı saydam)

### Arama

- **Sohbet İçi Arama** — Mesaj balonlarında eşleşmeleri vurgular
- **Global Arama** — Tüm sohbetlerde eş zamanlı arama, sonuçlar sohbet adına göre gruplandırılır
- **Çapraz Navigasyon** — Başka bir sohbetin sonucuna tıklandığında o sayfaya gidilir

### Medya

- **Medya Galerisi** — Sağ alt köşedeki FAB butonu ile tüm medyayı ızgara görünümünde tarayın
- **Modal Görüntüleyici** — Tam ekran, sol-sağ gezinme, thumbnail şeridi, "Mesaja git" butonu
- **Video Küçük Resimleri** — Otomatik olarak canvas ile üretilir

### Tema

- Koyu mod (WhatsApp koyu tema renkleri)
- Aydınlık mod
- Sistem tercihini otomatik algılama
- Tercih localStorage'da saklanır

### Sayfalama

- 3000 mesaj eşiği ile otomatik sayfalama
- Gün sınırında bölünme (küçük sayfa oluşmasını önler)
- Sayfalar ters sıralı (en yenisi üstte)
- Sayfa durumu URL parametresinde saklanır (`?page=N`)

## Senkronizasyon Davranışı

### Artan Senkronizasyon

Her çalıştırmada:

1. **Mevcut sohbetler yüklenir** — `json/` dizininden (tercih) veya mevcut HTML'den (yedek)
2. **Yeni verilerle birleştirilir** — Mesajlar `(tarih, gönderen, içerik[0:80])` anahtarına göre tekrarlanır
3. **Sonuç kaydedilir** — Güncellenmiş JSON ve HTML üretilir

### Korunan Sohbetler

- `newdata/`'da olmayan ancak `synceddata/`'da bulunan sohbetler **korunur**
- Eski sohbetler silinmez, her zaman çıkışa dahil edilir

### Yedekleme

Her çalıştırmada önceki `index.html` otomatik olarak `backups/` dizinine kopyalanır (zaman damgalı). En fazla 5 yedek saklanır.

## Sohbet Dosyası Formatı

WhatsApp tarafından dışa aktarılan `.txt` dosyaları şu formatta olmalıdır:

```
DD.MM.YYYY HH:MM - Gönderen: Mesaj içeriği
DD.MM.YYYY HH:MM - IMG-20231107-WA0004.jpg (dosya eklendi)
DD.MM.YYYY HH:MM - Mesajlar ve aramalar uçtan uca şifrelidir.
```

- **Tarih formatı:** `DD.MM.YYYY HH:MM` (Türkçe)
- **Çok satırlı mesajlar:** Kalıp uymayan satırlar önceki mesaja eklenir
- **Dosya ekleri:** Medya dosyaları aynı dizinde bulunmalıdır

## Mesaj Tipleri

| Tip        | Algılama                                                            |
| ---------- | ------------------------------------------------------------------- |
| `text`     | Varsayılan — medya içermeyen mesajlar                               |
| `image`    | `IMG-*.jpg`, `.jpeg`, `.png`, `.gif`                                |
| `video`    | `VID-*.mp4`, `.mov`                                                 |
| `audio`    | `AUD-*`, `PTT-*` ön ekleri; `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav` |
| `sticker`  | `STK-*.webp`                                                        |
| `document` | `DOC-*` ön eki; `.pdf`, `.docx`, `.xlsx`, `.vcf`                    |
| `empty`    | Boş içerik (tek seferlik medya, silinmiş mesajlar)                  |
| `system`   | Sistem mesajları (şifreleme uyarıları)                              |

## Slug Sistemi

Sohbet adları dosya adlarına dönüştürülürken:

1. Unicode NFKD normalizasyonu
2. Özel karakterler `_` ile değiştirilir
3. Emoji karakterleri korunur (Unicode aralıkları: `U+1F300-1F1FF`, `U+2600-27BF`)
4. Boş veya özel karakter içeren slug'lar için MD5 hash eklenir
5. Maksimum 80 karakter

Örnekler:

- `Ahmet ile WhatsApp Sohbeti` → `Ahmet_ile_WhatsApp_Sohbeti`
- `Hüseyin ile WhatsApp Sohbeti` → `Hu_seyin_ile_WhatsApp_Sohbeti_e5a1`
- `🌚 ile WhatsApp Sohbeti` → `🌚_ile_WhatsApp_Sohbeti_e806`

## Gereksinimler

- Python 3.7+
- Harici bağımlılık yok (sadece standart kütüphane)

## Notlar

- **Kullanıcı kimliği:** "Ozan" olarak sabitlenmiştir — "Ozan" tarafından gönderilen mesajlar sağda (yeşil) gösterilir
- **Dosya yolları:** Windows uyumlu, Unicode karakterleri destekler
- **Bellek:** Büyük sohbetler (50.000+ mesaj) için optimize edilmiştir, sayfalama ile bellek kullanımı kontrol altında tutulur
