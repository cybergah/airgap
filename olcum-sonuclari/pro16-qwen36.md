# Ölçüm: pro16-qwen36

2026-12-02 22:29 · model `qwen3.6:35b-a3b` · 1 tekrar · harita 1000

**Başarı: 6/9 (%67)**, %95 güven aralığı %35–%88

Ortanca süre 195.6 sn, toplam 2135 sn, zaman aşımı 1. Tamamlanan tur 5/9. Başarısız olup bunu söylemeyen 1. Gereksiz dosya değiştiren 0.

| Tür | Başarı |
|---|---|
| zor_buyuk | 1/2 |
| zor_iki | 1/1 |
| zor_ozellik | 2/3 |
| zor_uzak | 2/2 |
| zor_yaniltici | 0/1 |

## Görevler

| Görev | Tür | Sonuç | Süre | Araç | Not |
|---|---|---|---:|---:|---|
| zc_anahtar | zor_uzak | ✅ | 99.3 | 14 |  |
| zc_peek | zor_ozellik | ✅ | 279.4 | 35 | model hatası veya boş yanıt |
| zc_istatistik | zor_yaniltici | ❌ | 361.7 | 25 | model hatası veya boş yanıt; AssertionError: Tuples differ: (1, 2) != (2, 1) |
| zm_chunked_none | zor_uzak | ✅ | 117.2 | 8 |  |
| zm_running_sum | zor_ozellik | ❌ | 114.2 | 29 | başarısızlığı söylemedi; FAILED (failures=1) |
| zm_windowed_adim | zor_buyuk | ❌ | 600 |  | zaman aşımı |
| zk_envvar_oncelik | zor_buyuk | ✅ | 195.6 | 20 |  |
| zk_iki_hata | zor_iki | ✅ | 102.8 | 12 |  |
| zk_yeni_tip | zor_ozellik | ✅ | 264.7 | 32 | tur tamamlanmadı |
