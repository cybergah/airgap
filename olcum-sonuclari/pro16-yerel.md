# Ölçüm: pro16-yerel

2026-12-03 11:32 · model `qwen3.6-yerel:35b` · 1 tekrar · harita 1000

**Başarı: 8/9 (%89)**, %95 güven aralığı %56–%98

Ortanca süre 176.5 sn, toplam 1762 sn, zaman aşımı 0. Tamamlanan tur 7/9. Başarısız olup bunu söylemeyen 0. Gereksiz dosya değiştiren 0.

| Tür | Başarı |
|---|---|
| zor_buyuk | 2/2 |
| zor_iki | 1/1 |
| zor_ozellik | 2/3 |
| zor_uzak | 2/2 |
| zor_yaniltici | 1/1 |

## Görevler

| Görev | Tür | Sonuç | Süre | Araç | Not |
|---|---|---|---:|---:|---|
| zc_anahtar | zor_uzak | ✅ | 127.7 | 11 |  |
| zc_peek | zor_ozellik | ❌ | 280.3 | 26 | model hatası veya boş yanıt; AttributeError: 'LRUCache' object has no attribute 'peek' |
| zc_istatistik | zor_yaniltici | ✅ | 141.5 | 16 |  |
| zm_chunked_none | zor_uzak | ✅ | 105.5 | 7 |  |
| zm_running_sum | zor_ozellik | ✅ | 197.3 | 38 | test değiştirmek istedi; tur tamamlanmadı |
| zm_windowed_adim | zor_buyuk | ✅ | 366.9 | 9 |  |
| zk_envvar_oncelik | zor_buyuk | ✅ | 239.7 | 20 |  |
| zk_iki_hata | zor_iki | ✅ | 126.6 | 10 |  |
| zk_yeni_tip | zor_ozellik | ✅ | 176.5 | 22 |  |
