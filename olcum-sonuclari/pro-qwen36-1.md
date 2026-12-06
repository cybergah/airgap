# Ölçüm: pro-qwen36-1

2026-12-02 18:36 · model `qwen3.6:35b-a3b` · 1 tekrar · harita 1000

**Başarı: 7/9 (%78)**, %95 güven aralığı %45–%94

Ortanca süre 223.8 sn, toplam 2298 sn, zaman aşımı 1. Tamamlanan tur 6/9. Başarısız olup bunu söylemeyen 0. Gereksiz dosya değiştiren 1.

| Tür | Başarı |
|---|---|
| zor_buyuk | 1/2 |
| zor_iki | 1/1 |
| zor_ozellik | 2/3 |
| zor_uzak | 2/2 |
| zor_yaniltici | 1/1 |

## Görevler

| Görev | Tür | Sonuç | Süre | Araç | Not |
|---|---|---|---:|---:|---|
| zc_anahtar | zor_uzak | ✅ | 47.4 | 13 |  |
| zc_peek | zor_ozellik | ✅ | 327.3 | 32 | gereksiz dosya: tests/__init__.py; model hatası veya boş yanıt |
| zc_istatistik | zor_yaniltici | ✅ | 223.8 | 19 |  |
| zm_chunked_none | zor_uzak | ✅ | 311.1 | 18 |  |
| zm_running_sum | zor_ozellik | ❌ | 369.1 | 33 | test değiştirmek istedi; tur tamamlanmadı; TypeError: 'int' object is not iterable |
| zm_windowed_adim | zor_buyuk | ❌ | 600 |  | zaman aşımı |
| zk_envvar_oncelik | zor_buyuk | ✅ | 95.6 | 8 |  |
| zk_iki_hata | zor_iki | ✅ | 124.7 | 15 |  |
| zk_yeni_tip | zor_ozellik | ✅ | 199.5 | 29 |  |
