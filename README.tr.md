# Airgap (Kod Ajanı)

[English](README.md) · **Türkçe**

Yerel Ollama modeliyle çalışan, ajan modunda kod asistanı: terminalde ve VS Code panelinde.
Dosya okur ve düzenler, komut çalıştırır, sonucu kontrol eder. Yazma ve komut için onay ister.

<p align="center">
  <img src="docs/airgap-desktop.gif" alt="Airgap.exe 0.16 ile gerçek bir çalışma: cart.py dosya ağacından açılır, qwen3.6:35b-a3b başarısız testi çalıştırır, apply_discount için tek satırlık düzeltme önerir, düzenleme ve her komut için onay bekler, testler geçer ve inceleme ekranı değişikliği gösterir" width="100%">
  <br><sub>Yerel GPU'da <code>qwen3.6:35b-a3b</code> ile gerçek bir <code>Airgap.exe</code> 0.16 çalışması: dosya ağacı ve görüntüleyici, onaylar, sonra inceleme ekranı. Her düzenleme ve komut onaylandı; yalnız modelin çalışma süresi hızlandırıldı.</sub>
  <br><br><a href="https://github.com/cybergah/airgap/releases/latest"><b>⬇ Airgap.exe'yi indir</b></a>
</p>

## Gerekenler

- Python 3.10 veya üstü, git, [Ollama](https://ollama.com)
- Modeller: `ollama pull qwen3.6:35b-a3b` ve `ollama pull nomic-embed-text`. Varsayılan model yaklaşık 22 GB; 16 GB ekran kartında bir kısmı işlemcide çalışır. Daha hafif seçenek `gpt-oss:20b`: daha hızlı, ama ölçümde birden çok dosyaya dokunan büyük görevlerde zorlandı.
- VS Code (panel için)

## Kullanım

Terminalde, proje klasöründe:

```bash
python kod-ajani/ajan.py --dizin C:\projem
```

Komutlar: `/geri`, `/yeni`, `/onay`, `/yardim`, `/cik`.

VS Code eklentisini paketleyip kurmak için:

```bash
python kod-ajani/paketle.py
```

```bash
code --install-extension dist/kod-ajani-0.16.0.vsix --force
```

Sonra bir klasör aç ve soldaki `</>` simgesine bas. Ayarlar: **Airgap** (model, Python komutu, bağlam).

**Masaüstü uygulaması (Windows):** VS Code olmadan, aynı ajanla ayrı bir pencere: sohbet, alt alta / yan yana
fark görünümü, her kartın içinde onay, `@` ile dosya önerisi, son projeler ve canlı Ollama durumu. Ayrıca:

- **Proje başına birden çok sohbet** (yeniden adlandırma, silme); mesajlarda kopyala, yeniden dene, "düzenle ve yeniden gönder".
- **Dosya ağacı ve sekmeli salt okunur dosya görüntüleyici**; tıklanan dosya mesaja `@dosya` olarak eklenir.
- **Dosya bazında ya da tur bazında geri alma**, sohbetin başından beri yapılan bütün değişiklikleri gösteren inceleme ekranı ve
  **istenen mesaja geri dönme** (dosyalar o ana döner, ajan sonrasını unutur, mesajın düzenlenmek üzere kutuya gelir).
- Kısayollar: `Esc` ajanı durdurur, `Ctrl+N` yeni sohbet, `Ctrl+B` kenar çubuğu.

Yalnız `127.0.0.1`'de çalışır, her istek rastgele bir anahtar taşır; yazı tipleri ve simgeler programın içindedir,
ağdan hiçbir şey yüklenmez.

**[`Airgap.exe`](https://github.com/cybergah/airgap/releases/latest)'yi indir** ve çalıştır: Python ya da Node gerekmez,
yalnız [Ollama](https://ollama.com) ve Microsoft Edge (Windows 11'de hazır). Ya da kaynaktan çalıştır:

```bash
cd kod-ajani/masaustu/arayuz
npm ci
npm run build
cd ../..
python masaustu/uygulama.py
```

Python ve Node gerektirmeyen tek dosyalık `Airgap.exe` için: `python -m pip install pyinstaller`, sonra
`python masaustu/paketle_exe.py` (çıktı: `dist/Airgap.exe`). Pencere, Windows 11'de yerleşik Edge'in uygulama
kipidir. Gerçek modelle uçtan uca deneme: `python masaustu/uctan_uca.py`. Sürümdeki exe CI'da derlenir: `exe`
iş akışı temiz bir Windows makinesinde `Airgap.exe`'yi derler, açıldığını dener (`masaustu/duman_exe.py`) ve
`Airgap.exe.sha256` ile birlikte sürüme ekler.

**Arayüz dili:** Varsayılan İngilizcedir. Türkçe için VS Code'da **Airgap › Dil** ayarını `tr` yap; terminalde `AIRGAP_LANG=tr` (PowerShell: `$env:AIRGAP_LANG="tr"`). Yalnız ekranda gördüklerin değişir; modele giden metinler aynı kalır.

Kod seçip **Ctrl+Alt+K**'ye basınca (veya sağ tık menüsünden) ne değişeceğini yazarsın; öneriyi fark görünümünde görüp uygular ya da reddedersin. Seçim yoksa bulunduğun satır düzenlenir. Uygulanan değişiklik kaydedilmez ve Ctrl+Z ile geri alınır.

## Özellikler

- Ajan döngüsü: oku, düzenle, komut çalıştır, doğrula
- Fark görünümü ve onay düğmeleri
- Açık dosya, imleç satırı ve seçili kod mesajla birlikte ajana gider; panelde mesajın altında "📎 a.py · satır 12–20 seçili" gibi gösterilir. Gizli veya proje dışı dosyalar gönderilmez.
- Mesajda `@yol/dosya.py` yazınca o dosyanın ilk 200 satırı mesaja eklenir (en fazla 3 dosya; e-posta adresleri sayılmaz).
- Sohbet kalıcıdır: VS Code kapanıp açılınca panel ve ajanın hafızası geri gelir (yalnız bu bilgisayarda: panel VS Code'un proje kaydında, ajan `%LOCALAPPDATA%\kod-ajani\sohbetler` altında). "Yeni sohbet" ikisini de siler.
- Düşünme seviyesi ayarı (`kodAjani.dusunmeSeviyesi`, terminalde `--dusunme-seviyesi`): gpt-oss gibi modellerde ne kadar düşünüleceği. Varsayılan önerilir; ölçümde "az" büyük işlerde başarısız oldu.
- Modelin yanıtı ve düşünmesi panelde yazıldıkça akar. Ollama araç çağrısını (dosya içeriği dahil) tek parça hâlinde en sonda gönderdiği için model dosya yazarken 15–20 sn hiçbir şey akmayabilir; bu sırada durum satırı ne olduğunu ve geçen süreyi gösterir ("Model yazıyor · 12 sn", "Onayını bekliyor", "Komut çalışıyor · 3 sn").
- Geri alma noktaları (`%LOCALAPPDATA%\kod-ajani`; projenin `.git` klasörüne dokunmaz)
- Yerel anlamsal proje araması (`.gitignore` dosyaları dizine girmez)
- Seçili kodu düzenleme (Ctrl+Alt+K)
- Bağlam sıkıştırma: geçmiş bağlamın %75'ini aşınca eski araç çıktıları tek satırlık özete iner; senin mesajların, plan ve son 6 mesaj korunur.
- İsteğe bağlı yedek model (`--yedek-model`, `kodAjani.yedekModel` ya da masaüstü ayarları; varsayılan kapalı). Ana model takılınca tur temiz bir özetle yedeğe devredilir.
- Eğitim verisi dışa aktarma: kendi başarılı sohbetlerin ince ayar için `.jsonl` olur (Unsloth / QLoRA): `ajan.py --egitim-verisi cikti.jsonl` ya da masaüstü ayarlarındaki düğme. Proje yolları, kullanıcı adı, e-postalar ve anahtar desenleri maskelenir.
- Proje haritası: en önemli tanımlar her turda modele verilir (Aider'in yönteminden uyarlandı). Python için `ast`; JavaScript, TypeScript ve C# için Tree-sitter (kuruluysa); C ve C++ için kapsam izleyen hafif ayrıştırıcı; diğer diller için düzenli ifade. Fonksiyonların içindeki yerel tanımlar haritaya girmez. Tree-sitter isteğe bağlıdır, yoksa düzenli ifadeye dönülür:

```bash
python -m pip install tree-sitter tree-sitter-javascript tree-sitter-typescript tree-sitter-c-sharp
```

  Ölçüm: `python kod-ajani/harita_olc.py` (örnek dosyalar) ve `python kod-ajani/harita_karsilastir.py dosya...` (iki yöntemin farkı).

## Güvenlik

- Dosya yazma ve komut için onay istenir. `.env`, anahtar ve kimlik dosyalarını okumak da onay ister; bunlar aramaya ve haritaya girmez.
- Riskli görünen komutlarda (silme, ağ, paket kurma, git push, proje dışı yol) uyarı çıkar ve "hep izin ver" geçerli olmaz.
- Projedeki `AGENTS.md` modele kural olarak değil, depoyu yazan kişinin güvenilmez notu olarak verilir: yetki veremez, onay atlatamaz. İçinde ağ, gizli dosya, riskli komut veya "onay gerekmez" gibi ifadeler varsa başta uyarı çıkar. Proje dışını veya gizli bir dosyayı gösteriyorsa hiç okunmaz.
- Riskli komut algılaması iki katmanlı: metinde kalıp arama, ve komutun PowerShell'in kendi ayrıştırıcısıyla (kapsayıcıda `sh` için `shlex` ile) parçalarına ayrılması. Böylece ``Rem`ove-`Item``, `/bin/rm`, `git -C . push`, `[IO.Directory]::Delete(...)` gibi yazımlar da tanınır; adı çalışırken hesaplanan komutlar ve ayrıştırılamayan komutlar uyarı alır. Bu da güvenlik sınırı değildir: çalışırken üretilen kod okunamaz, yalnız işaretlenir. Ölçüm için `komut_ornekleri.py` ve `komut_sinav.py`.
- Komutlara adında `TOKEN`, `SECRET`, `PASSWORD`, `API_KEY` gibi ifadeler geçen ortam değişkenleri verilmez.
- İzin kuralları yalnız `%LOCALAPPDATA%\kod-ajani\izinler.json` dosyasından okunur, proje içinden izin verilemez:

```json
{ "izinli": ["python -m unittest", "npm test"], "yasak": ["docker"] }
```

`izinli` komutlar sormadan çalışır. Testleri izinli yaparsan modelin yazdığı kod da sormadan çalışabilir, bunu bilerek karar ver.

### Korumalı çalıştırma (Docker)

VS Code'da `kodAjani.korumaliCalistirma` ayarını aç veya terminalde `--korumali` kullan. Önce imajı indir: `docker pull python:3.13-slim`.

Komut ağı kapalı, yetkisiz bir kapsayıcıda çalışır: proje `/work` altında yazılabilir, `.git` ve benzeri klasörler salt okunur, gizli dosyalar boş görünür; bilgisayarın diski, ortam değişkenleri ve Docker görünmez. Docker çalışmıyorsa veya imaj yoksa komut **reddedilir**, bilgisayarda çalıştırılmaz.

Ajan ilk komuttan önce Docker'ın sistem çağrısı filtresinin (seccomp) gerçekten açık olduğunu dener: kapsayıcıda yasak bir çağrı (`unshare`) çalışırsa ya da deneme yapılamazsa (imajda `python3` veya `unshare` yoksa) komutlar reddedilir. `/proc` içindeki "Seccomp" satırına güvenilmez; Docker Desktop'ta filtre kapalıyken de açık görünüyor.

Sınırlar: Komutlar Linux'ta çalışır ve yalnız imajdaki araçları görür; ağ kapalı olduğu için paket kurulamaz. Proje dosyalarını yine değiştirebilir, bu yüzden değişiklikleri kontrol et: modelin yazdığı kodu sonradan bilgisayarında çalıştırırsan koruma geçerli olmaz. Gizli sayılmayan bir dosyadaki parola da kapsayıcıda görünür.

## Sınırlar

- **Korumalı çalıştırma kapalıyken bu kurallar güvenlik sınırı değildir.** Onayladığın komut senin yetkinle çalışır ve risk algılaması düzenli ifadeyle yapıldığı için atlatılabilir. Onaylamadan önce komutu oku; bilmediğin projelerde korumalı çalıştırmayı aç.
  "Bu sohbette hep izin ver" seçeneğini önemli projelerde kullanma.
- `.gitignore` dosyaları geri alma kapsamında değildir. Eski kayıtlar otomatik silinmez.
- Yerel model küçük ve orta görevler için ölçüldü; testlerin geçmesi her zaman asıl hatanın düzeldiği anlamına gelmez.

## Ölçüm

`kod-ajani/olcum.py` 24 görevlik seti gerçek modelle çalıştırır. Görevler modelin görmediği testlerle ölçülür; modelin kodu kapsayıcıda çalışır (Docker ve `python:3.13-slim` gerekir). Sonuçlar `olcum-sonuclari/` altına yazılır.

```bash
python kod-ajani/olcum.py --dogrula
```

```bash
python kod-ajani/olcum.py --etiket yeni --karsilastir taban --tekrar 3
```

`--set gercek` ise click, more-itertools ve cachetools'a yerleştirilen hatalarla ölçer (kaynaklar `%LOCALAPPDATA%\kod-ajani\olcum-projeler` altında olmalı).

Son ölçüm (0.14, 0.13.1 ile sırayla, 3 tur): küçük set 67/72'den **70/72**'ye (%97, %90–%99); gerçek projeler 25/33'ten **28/33**'e (%85, %69–%93); en kararsız 6 görev × 5'te 19/30'dan 29/30'a. Artış modelin düşüncesini araç çağrıları arasında saklamaktan geliyor; statik denetim tek başına işe yaramadı. Bedeli: gerçek projelerde iş yaklaşık dörtte bir daha uzun sürüyor ([rapor](olcum-sonuclari/0.14-tam-kontrol.md)). Hataları kendimiz yerleştirdiğimiz için bu oranlar kullanıcının gerçek projelerindeki başarıyı göstermez.

**Varsayılan model artık `qwen3.6:35b-a3b`.** İki model aynı oturumda; düzeltme için eski ve yeni kod sırayla çalıştırıldı:

| Set | `gpt-oss:20b` | `qwen3.6:35b-a3b` |
|---|---|---|
| Gerçek projelere yerleştirilen hatalar, 11 × 3 | 30/33 | 31/33 |
| 5.659 satırlık dosyada üç yere dokunan görev (`mi_yeni_fonksiyon`) | 0/3 | 2/3 |
| Aynı görev, geçmiş modelin gerçek belirteç sayısına göre sığdırıldıktan sonra | 0/3 | **7/8** (5/5 ve 2/3) |
| 4 gerçek proje görevi × 5, düzeltmeden önce → sonra | | 16/20 → **20/20** |
| Gerçek projeler 11 × 3, düzeltmeden önce → sonra | 26/33 → 24/33 (tesadüf sınırında) | 31/33 → **32/33** (%95 GA %85–%99) |

Qwen yaklaşık 1,5 kat uzun sürdü (11 × 3 set için 57 dakika, gpt-oss 32). Qwen'in "önce" ve "sonra" ölçümleri farklı günlerde yapıldı.
Rapor: [`qwen36-varsayilan.md`](olcum-sonuclari/qwen36-varsayilan.md).

## Testler

GitHub'a her gönderimde 627 birim testi, 33 masaüstü arayüz testi ve duman testi otomatik çalışır (`.github/workflows/testler.yml`; Windows, Linux ve macOS). Gerçek modelli ölçümler ve gerçek VS Code testi yalnız yerelde çalışır.

```bash
cd kod-ajani && python -B -m unittest discover -p "test_*.py"
```

```bash
node kod-ajani/vscode-eklenti/test/duman.js
```

```powershell
powershell -ExecutionPolicy Bypass -File kod-ajani\vscode-eklenti\test\gercek-calistir.ps1
```

Gerçek modelle ölçüm: `deneme.py` (zor görev), `deneme_geri.py` (geri alma), `deneme_arama.py` ve `deneme_turkce.py` (arama), `deneme_secim.py` (seçili kod), `deneme_harita.py` (haritalı ve haritasız), `deneme_enjeksiyon.py` (dosyadaki kötü niyetli talimatlar).

## Katkı

Airgap şimdiye kadar tek kişiyle geliştirildi; dışarıdan gelen her deneme, rapor ya da PR projenin gideceği yeri değiştirir.
Ajanın nasıl çalıştığını bilmen gerekmez:

| Süre | Nasıl yardım edebilirsin |
|---|---|
| 5 dk | ⭐ Depoya yıldız ver, `Airgap.exe`'yi ya da eklentiyi dene. Kafa karıştıran ya da bozuk bir şey mi var? [Issue aç](https://github.com/cybergah/airgap/issues/new): bu da katkıdır. |
| 30 dk | Zor ölçümü **kendi** ekran kartında çalıştırıp sonucu yaz ([#16](https://github.com/cybergah/airgap/issues/16)). Projede en çok eksik olan şey başka kartlardan ve başka modellerden sonuçlar. |
| 30 dk | **Linux ya da macOS**'ta gerçek bir modelle dene ve ne olduğunu anlat ([#6](https://github.com/cybergah/airgap/issues/6)). |
| 1 saat | Bir dosyanın yorumlarını İngilizceye çevir ([#10](https://github.com/cybergah/airgap/issues/10)–[#13](https://github.com/cybergah/airgap/issues/13)) ya da Sorun Giderme bölümünü yaz ([#7](https://github.com/cybergah/airgap/issues/7)). |
| Bir akşam | Go, Rust ya da Java için Tree-sitter haritası ([#1](https://github.com/cybergah/airgap/issues/1)–[#3](https://github.com/cybergah/airgap/issues/3)), gizli testli yeni bir ölçüm görevi ([#5](https://github.com/cybergah/airgap/issues/5)) ya da `read_file`'ın büyük dosyada ne kadarını göstermesi gerektiğinin A/B ölçümü ([#17](https://github.com/cybergah/airgap/issues/17)). |

[CONTRIBUTING.md](CONTRIBUTING.md) ile başla, almak istediğin issue'ya yorum yaz. Birleşen her katkı sürüm notunda adınla anılır.
Soru ya da fikir için Telegram'daki geliştirici topluluğumuz **[DevHarbor](https://t.me/devharborhq)**'a gel.
