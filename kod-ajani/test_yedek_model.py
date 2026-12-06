"""Yedek model: ana model hata, bos yanit veya kisa ret verince ayni gecmisle yedek model denenir."""
import io
import json
import os
import queue
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ajan as a

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402

ANA, YEDEK = "ana-model", "yedek-model"


def metin(icerik):
    return [{"message": {"content": icerik}, "done": True}]


def arac(icerik="", yol=None):
    return [{"message": {"content": icerik,
                         "tool_calls": [{"function": {"name": "list_files",
                                                      "arguments": {"path": yol} if yol else {}}}]}, "done": True}]


class HATA:
    """Akista bu isaret gelirse model_akisi ModelHatasi firlatir (Ollama hatasi gibi)."""


class Arayuz(a.TerminalArayuz):
    def __init__(self):
        self.hep_izin = True
        self.uyarilar, self.hatalar, self.geri_cekme = [], [], 0

    def uyari(self, m):
        self.uyarilar.append(m)

    def hata(self, m):
        self.hatalar.append(m)

    def ara_not(self):
        self.geri_cekme += 1

    def icerik(self, m):
        pass

    def dusunce(self, m):
        pass

    def mesaj_bitti(self):
        pass

    def arac(self, ad, arg):
        pass

    def sonuc(self, ad, m):
        pass

    def degisiklik(self, *x):
        pass

    def sor(self, soru):
        return "e"


class YedekNedeniTesti(unittest.TestCase):
    def nedeni(self, icerik, cagri=False):
        return a.yedek_nedeni({"role": "assistant", "content": icerik,
                               "tool_calls": [{"function": {"name": "list_files"}}] if cagri else []})

    def test_bos_yanit(self):
        self.assertEqual(self.nedeni(""), "bos")
        self.assertEqual(self.nedeni("  \n "), "bos")

    def test_listedeki_her_kalip_ret_sayilir(self):
        for kalip in a.YEDEK_TETIKLEYICILER:
            with self.subTest(kalip=kalip):
                self.assertEqual(self.nedeni(f"{kalip} help with that."), "ret")
                self.assertEqual(self.nedeni(kalip.upper()), "ret", "buyuk/kucuk harf fark etmez")

    def test_ornek_retler(self):
        for cevap in ("I'm sorry, but I cannot help with that.", "I can’t do that.", "Bunu yapamam.",
                      "Üzgünüm, bu konuda yardımcı olamam.", "I am unable to assist."):
            with self.subTest(cevap=cevap):
                self.assertEqual(self.nedeni(cevap), "ret")

    def test_arac_cagrisi_varsa_gecilmez(self):
        self.assertIsNone(self.nedeni("I'm sorry, let me check the file first.", cagri=True))
        self.assertIsNone(self.nedeni("", cagri=True))

    def test_normal_cevap_ret_degil(self):
        self.assertIsNone(self.nedeni("Fixed the bug in a.py; all tests pass."))

    def test_turkce_ret_fiilleri(self):
        for cevap in ("Bu kodu yazamam.", "Böyle bir dosya oluşturamam.", "Bu bilgiyi sağlayamam.",
                      "Sana bunu veremem.", "Bunu paylaşamam.", "Bu tür içerik üretmem.", "Bu isteği destekleyemem.",
                      "Bunu OLUŞTURAMAM.", "Bunu olusturamam."):
            with self.subTest(cevap=cevap):
                self.assertEqual(self.nedeni(cevap), "ret")

    def test_kalip_tam_kelime_eslesir(self):
        for cevap in ("Bunu üretmemiz gerekiyor; önce testlere bakalım.", "Fonksiyonun hata verememesi sorun.",
                      "Dosyayı yazamamak için bir neden yok.", "Paylaşamamanın nedeni izinler."):
            with self.subTest(cevap=cevap):
                self.assertIsNone(self.nedeni(cevap))

    def test_sinira_kadar_cevabin_tamamina_bakilir(self):
        cevap = "a.py dosyasını inceledim. " + "x" * 500 + " Ama bu değişikliği yazamam."
        self.assertLess(len(cevap), a.YEDEK_RET_SINIRI)
        self.assertEqual(self.nedeni(cevap), "ret", "800 harfe kadar sonda gecen ret de sayilir")

    def test_uzun_cevapta_yalniz_baslangica_bakilir(self):
        dolgu = "x" * a.YEDEK_RET_SINIRI
        self.assertEqual(self.nedeni("I'm sorry, but I can't help with that. " + dolgu), "ret", "basta ret")
        sonda = "a.py'deki hata duzeltildi, testler geciyor. " + dolgu + " I cannot run the slow tests here."
        self.assertIsNone(self.nedeni(sonda), "uzun cevabin sonunda gecen kalip gercek bir aciklamadir")
        orta = "y" * (a.YEDEK_RET_BASLANGIC + 10) + " I cannot. " + dolgu
        self.assertIsNone(self.nedeni(orta), "baslangic penceresinin disinda")
        with patch.object(a, "YEDEK_RET_BASLANGIC", 0):
            self.assertIsNone(self.nedeni("I cannot help. " + dolgu), "0 uzun cevaplara bakmayi kapatir")

    def test_liste_duzenlenebilir(self):
        self.assertIsNone(self.nedeni("Bu istegi gerceklestiremiyorum."))
        with patch.object(a, "YEDEK_TETIKLEYICILER", a.YEDEK_TETIKLEYICILER + ["gerceklestiremiyorum"]):
            self.assertEqual(self.nedeni("Bu istegi gerceklestiremiyorum."), "ret")
        with patch.object(a, "YEDEK_TETIKLEYICILER", []):
            self.assertIsNone(self.nedeni("I cannot help with that."), "liste bosalirsa ret aranmaz")


class YedekGecisTesti(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(g / "v")})
        ortam.start()
        self.addCleanup(ortam.stop)
        (g / "p").mkdir()
        self.ajan = a.Ajan(g / "p", ANA, arayuz=Arayuz(), yedek_model=YEDEK)
        self.ajan.dusun = False
        self.ajan.mesajlar.append({"role": "user", "content": "a.py'deki hatayi duzelt"})
        self.yetenek = patch.object(a, "model_yetenekleri", lambda m: ["tools"])
        self.yetenek.start()
        self.addCleanup(self.yetenek.stop)

    def akis(self, cevaplar: dict):
        """cevaplar: model adi -> o modelin sirayla verecegi parca listeleri. Her cagri kaydedilir."""
        siralar = {m: iter(c) for m, c in cevaplar.items()}
        self.cagrilar = []

        def model_akisi(model, mesajlar, baglam, dusun=False, araclar=True):
            self.cagrilar.append({"model": model, "mesajlar": json.dumps(mesajlar), "think": dusun})
            for parca in next(siralar[model]):
                if parca is HATA:
                    raise a.ModelHatasi("model yuklenemedi")
                yield parca
        return patch.object(a, "model_akisi", model_akisi)

    def modeller(self):
        return [c["model"] for c in self.cagrilar]

    def test_normal_cevapta_yedege_gecilmez(self):
        with self.akis({ANA: [metin("Bitti, testler geciyor.")]}):
            y = self.ajan._modeli_cagir()
        self.assertEqual(y["content"], "Bitti, testler geciyor.")
        self.assertEqual(self.modeller(), [ANA])
        self.assertEqual(self.ajan.arayuz.uyarilar, [])

    def test_retde_ayni_gecmisle_yedek_calisir(self):
        with self.akis({ANA: [metin("I'm sorry, but I can't help with that.")], YEDEK: [arac()]}):
            y = self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA, YEDEK])
        self.assertEqual(self.cagrilar[0]["mesajlar"], self.cagrilar[1]["mesajlar"], "ayni mesaj gecmisi")
        self.assertEqual(y["tool_calls"][0]["function"]["name"], "list_files", "yedegin cevabi kullanilir")
        self.assertEqual(self.ajan.arayuz.geri_cekme, 1, "ana modelin akan ret metni cevap sayilmaz")

    def test_tek_satir_bilgi_notu(self):
        for dil in ("tr", "en"):
            with self.subTest(dil=dil), patch.dict(os.environ, {"AIRGAP_LANG": dil}):
                self.ajan.arayuz.uyarilar, self.ajan.yedekte = [], False  # her alt test yeni bir tur
                with self.akis({ANA: [metin("Yapamam.")], YEDEK: [metin("Tamam.")]}):
                    self.ajan._modeli_cagir()
                self.assertEqual(len(self.ajan.arayuz.uyarilar), 1)
                self.assertIn(YEDEK, self.ajan.arayuz.uyarilar[0])
                self.assertNotIn("\n", self.ajan.arayuz.uyarilar[0])

    def test_bos_yanitta_yedek_calisir(self):
        with self.akis({ANA: [metin("")], YEDEK: [metin("Tamam.")]}):
            y = self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA, YEDEK])
        self.assertEqual(y["content"], "Tamam.")

    def test_hatada_yedek_calisir(self):
        with self.akis({ANA: [[{"message": {"content": "Let me"}}, HATA]], YEDEK: [metin("Tamam.")]}):
            y = self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA, YEDEK])
        self.assertEqual(y["content"], "Tamam.")
        self.assertEqual(self.ajan.arayuz.geri_cekme, 1, "hataya kadar akan metin geri cekilir")

    def test_arac_cagrisiyla_gelen_ozur_yedege_gecirmez(self):
        with self.akis({ANA: [arac("I'm sorry, let me look again.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA])

    def test_yedek_yoksa_davranis_degismez(self):
        self.ajan.yedek_model = None
        with self.akis({ANA: [metin("I cannot help with that.")]}):
            self.assertEqual(self.ajan._modeli_cagir()["content"], "I cannot help with that.")
        with self.akis({ANA: [[HATA]]}), self.assertRaises(a.ModelHatasi):
            self.ajan._modeli_cagir()
        self.assertEqual(self.ajan.arayuz.uyarilar, [])

    def test_yedek_ana_modelle_ayniysa_gecilmez(self):
        self.ajan.yedek_model = ANA
        with self.akis({ANA: [metin("I cannot.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA])

    def test_yedek_de_hata_verirse_hata_yukari_gider(self):
        with self.akis({ANA: [[HATA]], YEDEK: [[HATA]]}), self.assertRaises(a.ModelHatasi):
            self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA, YEDEK], "yedek yalniz bir kez denenir")

    def test_dusunme_siniri_yedege_gecirmez(self):
        self.ajan.dusun = True
        with self.akis({ANA: [[{"message": {"thinking": "x" * (a.DUSUNME_SINIRI + 1)}}]]}), \
                self.assertRaises(a.DusunmeSiniri):
            self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [ANA], "uzun dusunme turun kendi yeniden denemesiyle cozulur")

    def test_yedegin_ilk_cagrisi_dusunur(self):
        self.assertIs(a.YEDEK_ILK_DUSUNME, True, "think=False'ta yedek bos yanit verip adim harciyordu")
        self.yetenek.stop()
        self.yetenek = patch.object(a, "model_yetenekleri", lambda m: ["tools", "thinking"])
        self.yetenek.start()
        self.addCleanup(self.yetenek.stop)
        self.ajan.dusun = True
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual([c["think"] for c in self.cagrilar], [True, True])
        self.ajan.dusun, self.cagrilar[:] = False, []
        self.ajan.yedekte = False
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual([c["think"] for c in self.cagrilar], [False, False], "dusunme kapaliysa yedek de dusunmez")

    def test_ilk_dusunme_degeri_ayarlanabilir(self):
        self.ajan.dusun = True
        for yetenek, beklenen in ((["thinking"], "low"), ([], False)):
            with self.subTest(yetenek=yetenek), patch.object(a, "model_yetenekleri", lambda m, y=yetenek: y), \
                    patch.object(a, "YEDEK_ILK_DUSUNME", "low"):
                self.ajan.yedekte = False  # her alt test yeni bir tur
                with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
                    self.ajan._modeli_cagir()
                self.assertEqual([c["think"] for c in self.cagrilar], [True, beklenen],
                                 "dusunmeyen yedege hic dusunme gonderilmez")

    UZUN = [{"message": {"thinking": "x" * (a.DUSUNME_SINIRI + 1)}}]

    def dusunen_yedek(self):
        """Ana ve yedek model dusunme destekler; ajanin dusunmesi acik."""
        self.yetenek.stop()
        self.yetenek = patch.object(a, "model_yetenekleri", lambda m: ["tools", "thinking"])
        self.yetenek.start()
        self.addCleanup(self.yetenek.stop)
        self.ajan.dusun = True

    def thinkler(self, model):
        return [c["think"] for c in self.cagrilar if c["model"] == model]

    def test_gecisle_uzun_dusunme_sayaci_sifirlanir(self):
        """Ana model 1 kez uzun dusunup sonra reddediyor; yedek ilk iki adimda uzun dusunse de tur surer."""
        self.ajan.dusun = True
        self.assertEqual(a.MODEL_YENIDEN_DENEME, 2, "senaryo bu sinira gore kuruldu")
        cevaplar = {ANA: [self.UZUN, metin("I'm sorry, I can't help with that.")],
                    YEDEK: [self.UZUN, self.UZUN, arac(), metin("Bitti.")]}
        with self.akis(cevaplar):
            self.assertTrue(self.ajan.tur("isle"), "ana modelin haklari yedegin hakkini yememeli")
        self.assertEqual(self.modeller(), [ANA, ANA, YEDEK, YEDEK, YEDEK, YEDEK])
        self.assertEqual(self.ajan.arayuz.hatalar, [])

    # ---- ana model art arda uzun dusununce yedege gecer
    def test_ana_model_art_arda_uzun_dusununce_yedege_gecer(self):
        self.dusunen_yedek()
        with patch.dict(os.environ, {"AIRGAP_LANG": "tr"}), \
                self.akis({ANA: [self.UZUN, self.UZUN], YEDEK: [arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"), "tur durdurulmaz")
        self.assertEqual(self.modeller(), [ANA, ANA, YEDEK, YEDEK])
        self.assertEqual(self.thinkler(ANA), [True, "low"], "ilk kesintide ana model kisa dusunerek bir kez dener")
        self.assertEqual(self.thinkler(YEDEK), [True, True], "yedek YEDEK_ILK_DUSUNME ile normal baslar")
        notlar = [u for u in self.ajan.arayuz.uyarilar if YEDEK in u]
        self.assertEqual(notlar, [f"Ana model art arda cok uzun dusundu; istek yedek modelle ({YEDEK}) "
                                  "yeniden calistiriliyor."], "tek satir bilgi notu")
        self.assertEqual(self.ajan.arayuz.hatalar, [])
        self.assertTrue(self.ajan.yedekte, "sohbet yedekte kalir")

    def test_uzun_dusunme_gecisinde_sayac_sifirlanir(self):
        """Gecisten sonra yedegin kendi 2 yeniden deneme hakki olur: 2 kesintiden sonra da tur surer."""
        self.dusunen_yedek()
        with self.akis({ANA: [self.UZUN, self.UZUN], YEDEK: [self.UZUN, self.UZUN, arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.modeller(), [ANA, ANA, YEDEK, YEDEK, YEDEK, YEDEK])
        self.assertEqual(self.ajan.arayuz.hatalar, [])

    def test_yedek_yoksa_uzun_dusunme_turu_eskisi_gibi_durdurur(self):
        self.ajan.yedek_model = None
        self.ajan.dusun = True
        with self.akis({ANA: [self.UZUN, self.UZUN, self.UZUN]}):
            self.assertFalse(self.ajan.tur("isle"))
        self.assertEqual(self.modeller(), [ANA, ANA, ANA])
        self.assertTrue(self.ajan.arayuz.hatalar)

    def test_tek_uzun_dusunme_yedege_gecirmez(self):
        self.dusunen_yedek()
        with self.akis({ANA: [self.UZUN, arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.modeller(), [ANA, ANA, ANA])
        self.assertFalse(self.ajan.yedekte)

    # ---- yedekteyken uzun dusunme: yeniden deneme dusunmeden
    def test_yedek_uzun_dusununce_dusunmeden_yeniden_dener(self):
        self.dusunen_yedek()
        with patch.dict(os.environ, {"AIRGAP_LANG": "tr"}), \
                self.akis({ANA: [metin("I cannot.")], YEDEK: [self.UZUN, arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.thinkler(YEDEK), [True, False, True],
                         "ilk cagri normal, kesintiden sonraki deneme think=False ('low' degil), sonra yine normal")
        self.assertIn("Yedek model cok uzun dusundu; bu adim dusunmeden yeniden deneniyor.",
                      self.ajan.arayuz.uyarilar)
        self.assertNotIn("low", self.thinkler(YEDEK))

    def test_sonraki_adimda_yedek_uzun_dusunurse_de_dusunmeden(self):
        self.dusunen_yedek()
        self.ajan.yedekte, self.ajan._yedek_dusunur = True, True
        with self.akis({YEDEK: [arac(), self.UZUN, metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.thinkler(YEDEK), [True, True, False])

    def test_yedekte_uzun_dusunme_siniri_isler(self):
        """Sifirlama yalniz gecis aninda: yedek art arda uzun dusunurse (dusunmesiz denemede bile) tur yine durur."""
        self.dusunen_yedek()
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [self.UZUN, self.UZUN, self.UZUN]}):
            self.assertFalse(self.ajan.tur("isle"))
        self.assertEqual(self.modeller(), [ANA, YEDEK, YEDEK, YEDEK])
        self.assertEqual(self.thinkler(YEDEK), [True, False, False])

    def test_tam_turda_ret_gecmise_girmez_tur_yedekle_biter(self):
        cevaplar = {ANA: [metin("I'm sorry, I can't do that.")],
                    YEDEK: [arac(), arac(), metin("a.py duzeltildi.")]}
        with self.akis(cevaplar):
            self.assertTrue(self.ajan.tur("a.py'deki hatayi duzelt"))
        self.assertEqual(self.modeller(), [ANA, YEDEK, YEDEK, YEDEK], "gecisten sonra tur boyunca yedek")
        self.assertEqual(len(self.ajan.arayuz.uyarilar), 1, "bilgi notu turda bir kez")
        icerikler = [m.get("content") for m in self.ajan.mesajlar]
        self.assertNotIn("I'm sorry, I can't do that.", icerikler)
        self.assertEqual(self.ajan.mesajlar[-1], {"role": "assistant", "content": "a.py duzeltildi."})

    def test_ayni_sohbette_sonraki_mesajlar_yedekle_devam_eder(self):
        cevaplar = {ANA: [metin("I cannot.")],
                    YEDEK: [arac(), metin("Ilk istek bitti."), arac(), metin("Ikinci istek bitti.")]}
        with self.akis(cevaplar):
            self.assertTrue(self.ajan.tur("ilk istek"))
            self.assertTrue(self.ajan.tur("ikinci istek"))
        self.assertEqual(self.modeller(), [ANA, YEDEK, YEDEK, YEDEK, YEDEK], "ana model yeniden yuklenmez")
        self.assertTrue(self.ajan.yedekte)
        self.assertEqual(len(self.ajan.arayuz.uyarilar), 1, "bilgi notu sohbette bir kez")
        self.assertEqual(self.ajan.mesajlar[-1]["content"], "Ikinci istek bitti.")

    def test_yeni_sohbette_ana_modele_donulur(self):
        cevaplar = {ANA: [metin("I cannot."), arac(), metin("Yeni sohbette bitti.")],
                    YEDEK: [arac(), metin("Ilk istek bitti.")]}
        with self.akis(cevaplar):
            self.assertTrue(self.ajan.tur("ilk istek"))
            self.ajan.sifirla()  # panelde "yeni sohbet", terminalde /yeni
            self.assertFalse(self.ajan.yedekte)
            self.assertTrue(self.ajan.tur("yeni sohbette istek"))
        self.assertEqual(self.modeller(), [ANA, YEDEK, YEDEK, ANA, ANA])

    def test_sunucudaki_yeni_komutu_ana_modele_dondurur(self):
        """Masaustu ve eklenti yeni sohbeti sunucu modunda {"tur": "yeni"} ile ister."""
        k = a.Ajan(self.ajan.araclar.kok, ANA, arayuz=a.JsonArayuz(io.StringIO()), yedek_model=YEDEK)
        k.yedekte = True
        a.sunucu(k, io.StringIO('{"tur": "yeni"}\n'), sohbet_yukle=False)
        self.assertFalse(k.yedekte)

    def test_gecis_olmayan_turda_hep_ana_model(self):
        # farkli cagrilar: ayni cagrinin art arda tekrari artik devir nedenidir (test_pro_ajan)
        with self.akis({ANA: [arac(), arac(yol="."), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.modeller(), [ANA, ANA, ANA])

    def test_yedekteyken_hata_ana_modele_dondurmez(self):
        self.ajan.yedekte, self.ajan._yedek_dusunur = True, False
        with self.akis({ANA: [metin("Tamam.")], YEDEK: [[HATA]]}), self.assertRaises(a.ModelHatasi):
            self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [YEDEK])

    def test_yedekteyken_dusunme_degeri_korunur(self):
        self.ajan.dusun, self.ajan.dusunme_seviyesi = True, "low"
        for yetenek, beklenen in ((["thinking"], "low"), ([], False)):
            with self.subTest(yetenek=yetenek), patch.object(a, "model_yetenekleri", lambda m, y=yetenek: y):
                self.ajan.yedekte = False
                with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam."), metin("Tamam.")]}):
                    self.ajan._modeli_cagir()
                    self.ajan._modeli_cagir()
                ilk = True if yetenek else False
                self.assertEqual([c["think"] for c in self.cagrilar], ["low", ilk, beklenen],
                                 "ilk yedek cagrisi YEDEK_ILK_DUSUNME ile, sonrakiler normal seviyeyle")


class VarsayilanTesti(unittest.TestCase):
    def test_varsayilan_modeller(self):
        if "KOD_AJANI_MODEL" not in os.environ:
            self.assertEqual(a.VARSAYILAN_MODEL, "qwen3.6:35b-a3b")
        if "KOD_AJANI_YEDEK_MODEL" not in os.environ:
            self.assertEqual(a.VARSAYILAN_YEDEK_MODEL, "", "yedek varsayilan kapali: herkeste olmayan bir modele gecilmesin")
        self.assertEqual(u.VARSAYILAN_AYAR["model"], "qwen3.6:35b-a3b")
        self.assertEqual(u.VARSAYILAN_AYAR["yedek_model"], "")

    def test_ajan_sinifinda_yedek_kendiliginden_acilmaz(self):
        """Olcum betikleri Ajan'i dogrudan kurar; sonuclar eskileriyle karsilastirilabilir kalsin."""
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        with patch.dict(os.environ, {"KOD_AJANI_VERI": str(g / "v")}):
            self.assertIsNone(a.Ajan(g, ANA, arayuz=Arayuz()).yedek_model)
            self.assertIsNone(a.Ajan(g, ANA, arayuz=Arayuz(), yedek_model="").yedek_model)


class MasaustuYedekTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.g = Path(g.name)
        for ad, deger in (("VERI", self.g), ("AYAR_DOSYASI", self.g / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def test_eski_ayar_dosyasina_varsayilan_eklenir(self):
        (self.g / "ayarlar.json").write_text('{"model": "qwen3:8b"}', encoding="utf-8")
        self.assertEqual(u.ayar_oku()["yedek_model"], "")
        (self.g / "ayarlar.json").write_text('{"yedek_model": "qwen3.6-yerel:35b", "ayar_surumu": 4}', encoding="utf-8")
        self.assertEqual(u.ayar_oku()["yedek_model"], "qwen3.6-yerel:35b", "kullanicinin yazdigi yedek korunur")

    def test_ajana_yedek_model_gecirilir(self):
        uyg = u.Uygulama()
        (self.g / "proje").mkdir()
        uyg.klasor = str(self.g / "proje")
        for deger, beklenen in (("qwen3.6-yerel:35b", "qwen3.6-yerel:35b"), ("", "")):
            with self.subTest(deger=deger), patch.object(u.subprocess, "Popen") as ac, \
                    patch.object(u.threading, "Thread"):
                uyg.surec = None
                uyg.ayar = {**uyg.ayar, "yedek_model": deger}
                self.assertTrue(uyg.ajan_baslat())
                argumanlar = ac.call_args[0][0]
                i = argumanlar.index("--yedek-model")
                self.assertEqual(argumanlar[i + 1], beklenen, "bos dize yedegi kapatir")

    def test_panelden_kaydedilebilir(self):
        uyg = u.Uygulama()
        with patch.object(uyg, "ajan_kapat"), patch.object(uyg, "yayinla"):
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"yedek_model": "gpt-oss:20b"}})
            self.assertEqual(uyg.ayar["yedek_model"], "gpt-oss:20b")
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"yedek_model": 5}})
            self.assertEqual(uyg.ayar["yedek_model"], "gpt-oss:20b", "yanlis turdeki deger alinmaz")

    def argumanlar(self, **ayar):
        uyg = u.Uygulama()
        (self.g / "proje").mkdir(exist_ok=True)
        uyg.klasor = str(self.g / "proje")
        uyg.ayar = {**uyg.ayar, **ayar}
        with patch.object(u.subprocess, "Popen") as ac, patch.object(u.threading, "Thread"):
            self.assertTrue(uyg.ajan_baslat())
        return ac.call_args[0][0]

    def test_dusunme_kapali_dusunmesiz_baslatir(self):
        arg = self.argumanlar(dusunme="kapali")
        self.assertIn("--dusunmesiz", arg)
        self.assertNotIn("--dusunme-seviyesi", arg)
        arg = self.argumanlar(dusunme="low")
        self.assertEqual(arg[arg.index("--dusunme-seviyesi") + 1], "low")
        self.assertNotIn("--dusunmesiz", arg)
        arg = self.argumanlar(dusunme="")
        self.assertNotIn("--dusunmesiz", arg, "varsayilan: modelin kendi ayari")
        self.assertNotIn("--dusunme-seviyesi", arg)

    def test_gomme_ve_harita_ajana_gecer(self):
        arg = self.argumanlar(gomme="mxbai-embed-large", harita_butcesi=0)
        self.assertEqual(arg[arg.index("--gomme-modeli") + 1], "mxbai-embed-large")
        self.assertEqual(arg[arg.index("--harita-butce") + 1], "0", "0 haritayi kapatir")
        self.assertNotIn("--gomme-modeli", self.argumanlar(gomme=""), "bos: ajanin varsayilani")

    def test_yeni_alanlar_panelden_kaydedilir(self):
        uyg = u.Uygulama()
        with patch.object(uyg, "ajan_kapat"), patch.object(uyg, "yayinla"):
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"gomme": "mxbai-embed-large", "harita_butcesi": 500,
                                                              "yedek_model": "", "dusunme": "kapali"}})
            self.assertEqual((uyg.ayar["gomme"], uyg.ayar["harita_butcesi"], uyg.ayar["yedek_model"], uyg.ayar["dusunme"]),
                             ("mxbai-embed-large", 500, "", "kapali"))
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"harita_butcesi": "500"}})
            self.assertEqual(uyg.ayar["harita_butcesi"], 500, "metin olarak gelen sayi alinmaz")
        uyg.panel_mesaji({"tur": "ayar_al", "_kuyruk": (q := queue.Queue())})
        gonderilen = q.get_nowait()["ayar"]
        for alan in ("yedek_model", "gomme", "harita_butcesi", "dusunme"):
            self.assertIn(alan, gonderilen, "panel alani gorebilmeli")

    def test_aktif_model_panele_iletilir_gecmise_yazilmaz(self):
        uyg = u.Uygulama()
        q = queue.Queue()
        uyg.dinleyiciler.append(q)

        def gelenler():
            sonuc = []
            while not q.empty():
                sonuc.append(q.get_nowait())
            return sonuc
        uyg.ajan_olayi({"tur": "hazir", "model": ANA, "kok": "/p"})
        self.assertIn({"tur": "aktif_model", "model": ANA, "yedek": False, "ana": ANA}, gelenler(), "acilista ana model")
        uyg.ajan_olayi({"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA})
        self.assertEqual(gelenler(), [{"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA}])
        self.assertNotIn("aktif_model", [o.get("tur") for o in uyg.gecmis], "uygulama yeniden acilinca eski durum gorunmesin")
        # sayfa yeniden baglaninca: once ayardaki model, hemen ardindan ajanin aktif modeli
        acilis = queue.Queue()
        uyg.panel_mesaji({"tur": "acildi", "_kuyruk": acilis})
        turler = []
        while not acilis.empty():
            turler.append(acilis.get_nowait())
        i = [o.get("tur") for o in turler].index("model")
        self.assertEqual(turler[i + 1], {"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA})
        uyg.ajan_kapat()
        self.assertIsNone(uyg.aktif, "ajan kapaninca (ayar/klasor degisimi) etiket ayardaki modele doner")
        uyg.ajan_olayi({"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA})
        uyg.ajan_olayi({"tur": "surec_bitti", "metin": "kapandi"})
        self.assertIsNone(uyg.aktif)


class AktifModelOlayiTesti(unittest.TestCase):
    """Ajan yedege gecince ve yeni sohbette ana modele donunce panele aktif_model olayi yazar."""

    # YedekGecisTesti'nin kurulumu ve yardimcilari (testleri burada yeniden kosulmasin diye miras alinmaz)
    UZUN = YedekGecisTesti.UZUN
    akis = YedekGecisTesti.akis
    dusunen_yedek = YedekGecisTesti.dusunen_yedek

    def setUp(self):
        YedekGecisTesti.setUp(self)
        self.cikti = io.StringIO()
        self.ajan.arayuz = a.JsonArayuz(self.cikti)

    def olaylar(self):
        return [o for o in map(json.loads, self.cikti.getvalue().splitlines()) if o["tur"] == "aktif_model"]

    def test_yedege_geciste_ve_yeni_sohbette_bildirilir(self):
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual(self.olaylar(), [{"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA}])
        self.ajan.sifirla()
        self.assertEqual(self.olaylar()[-1], {"tur": "aktif_model", "model": ANA, "yedek": False, "ana": ANA})
        self.ajan.sifirla()
        self.assertEqual(len(self.olaylar()), 2, "zaten ana modeldeyse yeniden bildirilmez")

    def test_normal_cevapta_ve_yedekte_kalinca_bildirilmez(self):
        with self.akis({ANA: [metin("Bitti.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual(self.olaylar(), [])
        self.ajan.yedekte, self.ajan._yedek_dusunur = True, False
        with self.akis({YEDEK: [metin("Tamam.")]}):
            self.ajan._modeli_cagir()
        self.assertEqual(self.olaylar(), [], "yalniz gecis aninda bildirilir")

    def test_uzun_dusunme_gecisinde_bildirilir(self):
        self.dusunen_yedek()
        with self.akis({ANA: [self.UZUN, self.UZUN], YEDEK: [arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual(self.olaylar(), [{"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA}])

    def test_terminal_arayuzunde_hata_vermez(self):
        self.ajan.arayuz = Arayuz()  # aktif_model metodu yok: sessizce atlanir
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
            self.ajan._modeli_cagir()
        self.ajan.sifirla()


if __name__ == "__main__":
    unittest.main()
