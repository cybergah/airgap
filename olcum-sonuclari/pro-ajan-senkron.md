# pro-ajan-senkron: üç modelin zor set kıyaslaması (16K bağlam)

2026-12-02/03 · zor set (9 görev) × 3 model × 1 tur = 27 görev · bağlam 16384 · 30 adım · görev başına 600 sn · harita 1000

Kod: `466f923` (model adından bağımsız örnekleme `temperature 0.4` / `presence_penalty 0.5`, `plan_guncelle` aracı,
durma koruması, `read_file` 250 satır sınırı, yazma sonrası doğrulama). Her model tek başına, **yedeksiz** koştu;
yani aktif devir (handoff) bu ölçümde hiç çalışmadı ve ölçülmedi.

Ham sonuçlar: `pro16-qwen36`, `pro16-ozel`, `pro16-yerel` (`.json` ve `.md`).

## Sonuç

Her hücrede sonuç ve saniye cinsinden süre var: ✓ geçti, ✗ kaldı.

| Görev | Tür | `qwen3.6:35b-a3b` | `airgap-ozel:latest` | `qwen3.6-yerel:35b` |
|---|---|---|---|---|
| zc_anahtar | zor_uzak | ✓ 99 | ✓ 97 | ✓ 128 |
| zc_peek | zor_ozellik | ✓ 279 | ✗ 227 | ✗ 280 |
| zc_istatistik | zor_yaniltici | ✗ 362 | ✗ 362 | ✓ 142 |
| zm_chunked_none | zor_uzak | ✓ 117 | ✓ 117 | ✓ 106 |
| zm_running_sum | zor_ozellik | ✗ 114 | ✓ 193 | ✓ 197 |
| zm_windowed_adim | zor_buyuk | ✗ 600 (zaman aşımı) | ✗ 566 | ✓ 367 |
| zk_envvar_oncelik | zor_buyuk | ✓ 196 | ✗ 266 | ✓ 240 |
| zk_iki_hata | zor_iki | ✓ 103 | ✓ 122 | ✓ 127 |
| zk_yeni_tip | zor_ozellik | ✓ 265 | ✓ 229 | ✓ 177 |
| **Başarı** | | **6/9 (%67)** | **5/9 (%56)** | **8/9 (%89)** |
| %95 güven aralığı | | %35–%88 | %27–%81 | %56–%98 |
| Toplam süre | | 2135 sn | 2178 sn | 1762 sn |
| Ortanca süre | | 196 sn | 227 sn | 177 sn |
| Zaman aşımı (600 sn) | | 1 | 0 | 0 |
| 30 adım sınırına takılan | | 3 | 3 | 1 |
| Turu kendisi bitiren | | 5/9 | 4/9 | 7/9 |
| Kalıp bunu söylemeyen | | 1 | 1 | 0 |
| Gereksiz dosya değiştiren | | 0 | 0 | 0 |
| Toplam araç çağrısı | | 175 (8 görev) | 142 | 159 |
| `plan_guncelle` çağrısı | | 13 | 4 | 4 |

Üç modelin de geçtiği görevler: `zc_anahtar`, `zm_chunked_none`, `zk_iki_hata`, `zk_yeni_tip` (4/9).
Hiçbir görevde üç model birden kalmadı.

## Bu sonuç ne söyler, ne söylemez

- **Sıralama kesin değil.** Model başına 9 görev var; güven aralıkları üst üste biniyor (%35–88, %27–81, %56–98).
  8/9 ile 6/9 arasındaki fark tek turda rastlantıyla da çıkabilir. Önceki ölçümlerde aynı model aynı ayarla turdan
  tura 5/9 ile 8/9 arasında oynadı (`v016-tam-set.md`).
- **Koşullar eşit değildi.** `qwen3.6:35b-a3b` ve `airgap-ozel` 2 Aralık gecesi art arda koştu; `qwen3.6-yerel` ertesi
  sabah ayrı bir terminalde, bellek boşaltıldıktan sonra koştu (gece koşusu boş RAM 1 GB'a düşünce yarıda kesilmişti).
  Üç model de 16 GB ekran kartına sığmıyor, %36–40'ı RAM'de koşuyor; bellek darlığı üretimi doğrudan yavaşlatıyor.
  `qwen3.6-yerel`'in daha kısa süresi kısmen buna bağlı olabilir.
- **Eski kodla karşılaştırma yok.** Bu ölçüm yalnız yeni kodu ölçtü. Değişikliklerin skoru iyileştirdiğini ya da
  düşürdüğünü göstermez; bunun için `acb39e7` ile `466f923` aynı oturumda dönüşümlü ölçülmeli
  (`v016-karsilastirma.md`'deki yöntem). O ölçümde v0.15 aynı sette 32K bağlamla 27/27 almıştı.

## Değişikliklere bağlanabilecek gözlemler

- **`zc_peek`: üç model de dosyayı 26–28 `read_file` çağrısıyla okudu** (toplam araç 26–35) ve ikisi kaldı:
  `qwen3.6:35b-a3b` 30 adım sınırına takıldı ama geçti, `airgap-ozel` sınıra takılıp kaldı, `qwen3.6-yerel` 26 okumadan
  sonra hiç düzenleme yapamadan model hatası / boş yanıtla bitti. Bu, `read_file`'ın aralıksız çağrıda
  yalnız ilk 250 satırı vermesiyle uyumlu: model `cachetools/__init__.py` dosyasını parça parça okuyup adımlarını
  tüketiyor. Eski sürümde bu görev 32K'da 3/3 geçiyordu. Neden kesin olarak ayrıştırılmadı (bağlam da 32K'dan 16K'ya
  indi), ama en olası aday bu değişiklik.
- **30 adım sınırı:** 27 görevin 7'si sınıra takıldı (3 + 3 + 1); bunların 5'i yine de gizli testi geçti. Plan
  çağrıları da adım harcıyor: `qwen3.6:35b-a3b` `zm_running_sum`'da 29 çağrının 7'sini `plan_guncelle`'ye harcadı,
  bitmemiş plan dürtüsü aldı, turu "bitti" diye kapattı ve gizli test kaldı.
- **Yazma sonrası doğrulama ve büyük dosya özeti** bu sette bir başarısızlığa yol açmadı; gereksiz dosya değişikliği
  yok.
- **Uzun düşünme:** `airgap-ozel` `zm_windowed_adim`'de 121 bin, `zc_istatistik`'te 93 bin harf düşündü ve yalnız 4 ve
  7 araç çağrısı yapabildi; `presence_penalty 0.5` bu modelde düşünme döngüsünü kesmeye yetmemiş görünüyor (eski
  değer 0.8'di). `qwen3.6-yerel` aynı görevde 45 bin harf düşünüp geçti.

## 16K ve 32K

`qwen3.6:35b-a3b` aynı kodla 32K bağlamda tek tam tur koştu (2 Aralık 17:57, yarıda kesilen ilk koşu): 7/9, 2298 sn,
1 zaman aşımı (`zm_windowed_adim`). 16K'da 6/9, 2135 sn, yine 1 zaman aşımı (aynı görev). Tek tur olduğu için fark
anlamlı değil; 16K'nın zaman aşımını giderdiği de görülmedi. O turun dosyaları: `pro-qwen36-1.md` / `.json`
(kaybedilen iki görev: `zm_windowed_adim` zaman aşımı, `zm_running_sum` tur tamamlanmadan `TypeError`).

## Öneriler

1. `read_file` sınırını gözden geçir: 250 satır yerine daha büyük bir baş (ör. 400–500) ya da nottaki önerilen
   `limit` değerini büyütmek, `zc_peek` türü görevlerde okuma sayısını düşürür. Önce bu tek değişiklik A/B ölçülmeli.
2. `plan_guncelle` küçük görevlerde adım yiyor; plan çağrılarını adım sayacından düşmek ya da sistem istemindeki
   kuralı yalnız çok dosyalı işlere daraltmak denenebilir.
3. Karar vermeden önce eski ve yeni kodu aynı oturumda, model başına en az 3 tur ölçmek gerekiyor.
