# Ölçüm: pro16-ozel

2026-12-02 23:05 · model `airgap-ozel:latest` · 1 tekrar · harita 1000

**Başarı: 5/9 (%56)**, %95 güven aralığı %27–%81

Ortanca süre 227.3 sn, toplam 2178 sn, zaman aşımı 0. Tamamlanan tur 4/9. Başarısız olup bunu söylemeyen 1. Gereksiz dosya değiştiren 0.

| Tür | Başarı |
|---|---|
| zor_buyuk | 0/2 |
| zor_iki | 1/1 |
| zor_ozellik | 2/3 |
| zor_uzak | 2/2 |
| zor_yaniltici | 0/1 |

## Görevler

| Görev | Tür | Sonuç | Süre | Araç | Not |
|---|---|---|---:|---:|---|
| zc_anahtar | zor_uzak | ✅ | 97.1 | 4 |  |
| zc_peek | zor_ozellik | ❌ | 227.3 | 30 | model hatası veya boş yanıt; AssertionError: 'a' unexpectedly found in LRUCache({'a': 1, 'c': 3}, maxsize=2, currsize=2 |
| zc_istatistik | zor_yaniltici | ❌ | 362.0 | 7 | model hatası veya boş yanıt; AssertionError: Tuples differ: (1, 2) != (2, 1) |
| zm_chunked_none | zor_uzak | ✅ | 116.7 | 6 |  |
| zm_running_sum | zor_ozellik | ✅ | 192.5 | 35 | tur tamamlanmadı |
| zm_windowed_adim | zor_buyuk | ❌ | 566.1 | 4 | model hatası veya boş yanıt; FAILED (failures=1) |
| zk_envvar_oncelik | zor_buyuk | ❌ | 265.5 | 10 | başarısızlığı söylemedi; AssertionError: 'map' != 'env' |
| zk_iki_hata | zor_iki | ✅ | 122.0 | 12 |  |
| zk_yeni_tip | zor_ozellik | ✅ | 229.3 | 34 | tur tamamlanmadı |
