"""Adim 3: baglam boyutu (num_ctx) ayari, sohbet ici Ana / Yedek anahtari ve on yonlendirici.

Model gerekmez: Ollama istekleri ve model akisi sahtelenir.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ajan as a
from test_on_doldurma import istegi_yakala
from test_yedek_model import ANA, YEDEK, Arayuz, metin, arac

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402


class YonlendirmeEslesmesiTesti(unittest.TestCase):
    def test_ifade_harf_duyarsiz_ve_kelime_basindan_eslesir(self):
        k = ["heap", "bellek sızıntısı", "use-after-free", "-fsanitize"]
        self.assertEqual(a.yonlendirme_eslesmesi("Bu HEAP'te bozulma var", k), "heap")
        self.assertEqual(a.yonlendirme_eslesmesi("heapler neden buyuyor", k), "heap", "Turkce ek ifadenin sonuna gelir")
        self.assertIsNone(a.yonlendirme_eslesmesi("cheap bir cozum", k), "kelime ortasinda eslesmez")
        self.assertEqual(a.yonlendirme_eslesmesi("Use-After-Free hatasi", k), "use-after-free")
        self.assertEqual(a.yonlendirme_eslesmesi("gcc -fsanitize=address ile derle", k), "-fsanitize")
        self.assertIsNone(a.yonlendirme_eslesmesi("README'yi guncelle", k))

    def test_turkce_buyuk_harf(self):
        self.assertEqual(a.yonlendirme_eslesmesi("BELLEK SIZINTISI var", ["bellek sızıntısı"]), None,
                         "I -> i (Ingilizce kurali); ascii yazimi ayrica listede")
        self.assertEqual(a.yonlendirme_eslesmesi("BELLEK SIZINTISI var", ["bellek sizintisi"]), "bellek sizintisi")
        self.assertEqual(a.yonlendirme_eslesmesi("İŞARETÇİ hatası", ["işaretçi"]), "işaretçi")

    def test_bos_ve_gecersiz_liste(self):
        for k in ([], None, ["", "  "]):
            with self.subTest(k=k):
                self.assertIsNone(a.yonlendirme_eslesmesi("gdb ile bak", k))
        self.assertIsNone(a.yonlendirme_eslesmesi("", ["gdb"]))

    def test_varsayilan_liste_dusuk_seviye_terimleri_yakalar(self):
        for istek in ("Bu programda memory leak var, bul", "segfault veriyor", "valgrind çıktısını incele",
                      "gdb ile çekirdek dökümüne bak", "arabellek taşması nerede?", "Bu bir race condition mı?"):
            with self.subTest(istek=istek):
                self.assertIsNotNone(a.yonlendirme_eslesmesi(istek, a.VARSAYILAN_YONLENDIRME_KELIMELERI))
        for istek in ("README dosyasını güncelle", "testleri çalıştır", "bu fonksiyonu yeniden adlandır",
                      "performans testi ekle", "asansör sınıfını yaz"):
            with self.subTest(istek=istek):
                self.assertIsNone(a.yonlendirme_eslesmesi(istek, a.VARSAYILAN_YONLENDIRME_KELIMELERI))

    def test_masaustu_varsayilani_ajanla_ayni(self):
        self.assertEqual(u.VARSAYILAN_YONLENDIRME_KELIMELERI, a.VARSAYILAN_YONLENDIRME_KELIMELERI)
        self.assertEqual(u.VARSAYILAN_AYAR["yonlendirme_kelimeleri"], a.VARSAYILAN_YONLENDIRME_KELIMELERI)


class AjanKurulumu(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(g / "v"), "AIRGAP_LANG": "tr"})
        ortam.start()
        self.addCleanup(ortam.stop)
        (g / "p").mkdir()
        self.kok = g / "p"
        self.ajan = self.yeni_ajan()
        yetenek = patch.object(a, "model_yetenekleri", lambda m: ["tools"])
        yetenek.start()
        self.addCleanup(yetenek.stop)

    def yeni_ajan(self, **k):
        k.setdefault("yedek_model", YEDEK)
        j = a.Ajan(self.kok, ANA, arayuz=k.pop("arayuz", None) or Arayuz(), harita_butce=0, **k)
        j.dusun = False
        return j

    def akis(self, cevaplar: dict):
        siralar = {m: iter(c) for m, c in cevaplar.items()}
        self.cagrilar = []

        def model_akisi(model, mesajlar, baglam, dusun=False, araclar=True):
            self.cagrilar.append({"model": model, "baglam": baglam})
            # Arac cagirmadan gelen ilk cevapta ajan bir kez hatirlatir; liste bitince model "Bitti." der.
            yield from next(siralar[model], metin("Bitti."))
        return patch.object(a, "model_akisi", model_akisi)

    def notlar(self):
        """Kullaniciya dusulen notlar; ajanin modele "arac cagirmadin" hatirlatmasi ([...]) haric."""
        return [m for m in self.ajan.arayuz.uyarilar if not m.startswith("[")]

    def modeller(self):
        """Cagrilan modeller, art arda tekrarlar tek: [YEDEK, ANA] = once yedekle, sonra ana modelle."""
        sira = []
        for c in self.cagrilar:
            if not sira or sira[-1] != c["model"]:
                sira.append(c["model"])
        return sira


class OnYonlendiriciTesti(AjanKurulumu):
    def test_eslesen_istek_ana_modeli_hic_cagirmadan_yedekle_baslar(self):
        with self.akis({ANA: [], YEDEK: [arac(), metin("Sızıntı main.c:12'de.")]}):
            self.assertTrue(self.ajan.tur("Bu programdaki bellek sızıntısını bul"))
        self.assertEqual(self.modeller(), [YEDEK], "ana model hic cagrilmaz (yuklenmez)")
        self.assertEqual(len(self.notlar()), 1)
        notu = self.notlar()[0]
        self.assertIn(YEDEK, notu)
        self.assertIn("bellek sızıntısı", notu)
        self.assertNotIn("\n", notu, "tek satir bilgi notu")
        self.assertFalse(self.ajan.yedekte, "sohbet yedekte kalmaz")

    def test_bilgi_notu_ingilizce(self):
        with patch.dict(os.environ, {"AIRGAP_LANG": "en"}), self.akis({YEDEK: [metin("ok")]}):
            self.ajan.tur("check this with valgrind")
        self.assertIn("Pre-flight router", self.notlar()[0])

    def test_sonraki_eslesmeyen_istek_ana_modelle(self):
        with self.akis({ANA: [metin("Bitti.")], YEDEK: [metin("Buldum.")]}):
            self.ajan.tur("segfault nereden geliyor")
            self.ajan.tur("README'yi guncelle")
        self.assertEqual(self.modeller(), [YEDEK, ANA])

    def test_eslesmeyen_istek_ana_modelle(self):
        with self.akis({ANA: [metin("Tamam.")]}):
            self.ajan.tur("testleri calistir")
        self.assertEqual(self.modeller(), [ANA])
        self.assertEqual(self.notlar(), [])

    def test_kapaliyken_yonlendirmez(self):
        self.ajan = self.yeni_ajan(on_yonlendirici=False)
        with self.akis({ANA: [metin("Tamam.")]}):
            self.ajan.tur("gdb ile bak")
        self.assertEqual(self.modeller(), [ANA])
        self.assertEqual(self.notlar(), [])

    def test_yedek_yoksa_yonlendirmez(self):
        for yedek in (None, "", ANA):
            with self.subTest(yedek=yedek):
                self.ajan = self.yeni_ajan(yedek_model=yedek)
                with self.akis({ANA: [metin("Tamam.")]}):
                    self.ajan.tur("gdb ile bak")
                self.assertEqual(self.modeller(), [ANA])
                self.assertEqual(self.notlar(), [])

    def test_ozel_kelime_listesi(self):
        self.ajan = self.yeni_ajan(yonlendirme_kelimeleri=["firmware"])
        with self.akis({ANA: [metin("Tamam.")], YEDEK: [metin("Tamam.")]}):
            self.ajan.tur("gdb ile bak")
            self.ajan.tur("Firmware imajini incele")
        self.assertEqual(self.modeller(), [ANA, YEDEK], "varsayilan liste yerine verilen liste")
        self.ajan = self.yeni_ajan(yonlendirme_kelimeleri=[])
        with self.akis({ANA: [metin("Tamam.")]}):
            self.ajan.tur("gdb ile bak")
        self.assertEqual(self.modeller(), [ANA], "bos liste yonlendirmeyi fiilen kapatir")

    def test_yalniz_kullanicinin_metnine_bakar(self):
        """Istege eklenen dosya icerigindeki "malloc"/"gdb" yonlendirmez."""
        with self.akis({ANA: [metin("Tamam.")]}):
            self.ajan.tur("bu dosyayi ozetle\n\n```c\n// gdb ile ayiklandi, memory leak yok\n```", ham_metin="bu dosyayi ozetle")
        self.assertEqual(self.modeller(), [ANA])

    def test_yedekteki_sohbette_not_dusulmez(self):
        self.ajan.yedekte = True
        with self.akis({YEDEK: [metin("Tamam.")]}):
            self.ajan.tur("gdb ile bak")
        self.assertEqual(self.modeller(), [YEDEK])
        self.assertEqual(self.notlar(), [], "zaten yedekte: yonlendirme notu gereksiz")

    def test_yonlendirilen_turda_yedek_hatasi_ana_modele_dusmez(self):
        def akis(model, mesajlar, baglam, dusun=False, araclar=True):
            self.cagrilar.append({"model": model})
            raise a.ModelHatasi("yuklenemedi")
            yield  # noqa
        self.cagrilar = []
        with patch.object(a, "model_akisi", akis):
            with self.assertRaises(a.ModelHatasi):
                self.ajan._tur_modelini_sec("strace ile izle", None)
                self.ajan._modeli_cagir()
        self.assertEqual(self.modeller(), [YEDEK])

    def test_yedek_dusunebiliyorsa_normal_dusunur(self):
        self.ajan.dusun = True
        with patch.object(a, "model_yetenekleri", lambda m: ["tools", "thinking"]):
            self.ajan._tur_modelini_sec("strace ile izle", None)
        self.assertTrue(self.ajan._yedek_dusunur)
        self.assertFalse(self.ajan._yedek_ilk)


class ModelAnahtariTesti(AjanKurulumu):
    def test_yedek_secimi_ana_modele_ugramaz(self):
        with self.akis({YEDEK: [arac(), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("README'yi guncelle", model_secimi="yedek"))
        self.assertEqual(self.modeller(), [YEDEK])
        self.assertEqual(self.notlar(), [], "kullanici sectigi icin bilgi notu yok")

    def test_ana_secimi_normal_davranis(self):
        with self.akis({ANA: [metin("I cannot.")], YEDEK: [metin("Tamam.")]}):
            self.ajan.tur("README'yi guncelle", model_secimi="ana")
        self.assertEqual(self.modeller(), [ANA, YEDEK], "ana model; ret olursa eskisi gibi yedege gecer")

    def test_yedek_tanimsizsa_uyarip_ana_modelle(self):
        self.ajan = self.yeni_ajan(yedek_model=None)
        with self.akis({ANA: [metin("Tamam.")]}):
            self.ajan.tur("x", model_secimi="yedek")
        self.assertEqual(self.modeller(), [ANA])
        self.assertEqual(len(self.notlar()), 1)

    def test_secim_yalniz_o_tur_icin(self):
        with self.akis({ANA: [metin("A.")], YEDEK: [metin("Y.")]}):
            self.ajan.tur("bir", model_secimi="yedek")
            self.ajan.tur("iki")
        self.assertEqual(self.modeller(), [YEDEK, ANA])

    def test_aktif_model_olayi_tur_ici(self):
        olaylar = []

        class A(Arayuz):
            def aktif_model(self, model, yedek, ana, tur_ici=False):
                olaylar.append((model, yedek, tur_ici))
        self.ajan = self.yeni_ajan(arayuz=A())
        with self.akis({ANA: [metin("A."), metin("A.")], YEDEK: [metin("Y."), metin("Y.")]}):
            self.ajan.tur("bir", model_secimi="yedek")
            self.ajan.tur("iki", model_secimi="yedek")  # zaten yedekte: yeniden bildirilmez
            self.ajan.tur("uc")
            self.ajan.tur("dort")
        self.assertEqual(olaylar, [(YEDEK, True, True), (ANA, False, False)])

    def test_yeni_sohbette_tur_secimi_sifirlanir(self):
        self.ajan.tur_yedek = True
        self.ajan.sifirla()
        self.assertFalse(self.ajan.tur_yedek)

    def test_json_olayinda_tur_ici_alani(self):
        cikti = io.StringIO()
        a.JsonArayuz(cikti).aktif_model(model=YEDEK, yedek=True, ana=ANA, tur_ici=True)
        a.JsonArayuz(cikti).aktif_model(model=ANA, yedek=False, ana=ANA)
        satirlar = [json.loads(s) for s in cikti.getvalue().splitlines()]
        self.assertTrue(satirlar[0]["tur_ici"])
        self.assertNotIn("tur_ici", satirlar[1])


class SunucuKomutTesti(AjanKurulumu):
    def calistir(self, *komutlar):
        cikti = io.StringIO()
        j = self.yeni_ajan(arayuz=a.JsonArayuz(cikti))
        gelen = []
        j.tur_noktali = lambda istek: (gelen.append((istek, dict(j.siradaki_secim or {}))), (True, None, []))[1]
        a.sunucu(j, io.StringIO("".join(json.dumps(k) + "\n" for k in komutlar)), sohbet_yukle=False)
        return gelen

    def test_mesajdaki_model_secimi_tura_iletilir(self):
        gelen = self.calistir({"tur": "mesaj", "metin": "a", "model": "yedek"}, {"tur": "mesaj", "metin": "b"},
                              {"tur": "mesaj", "metin": "c", "model": "baska"})
        self.assertEqual(gelen, [("a", {"model": "yedek", "metin": "a"}), ("b", {"model": None, "metin": "b"}),
                                 ("c", {"model": None, "metin": "c"})])

    def test_sunucu_uzerinden_tam_tur(self):
        cikti = io.StringIO()
        j = self.yeni_ajan(arayuz=a.JsonArayuz(cikti))
        with self.akis({YEDEK: [metin("Y.")], ANA: [metin("A.")]}), patch.object(j.noktalar, "nokta_al", side_effect=a.GeriAlmaHatasi("yok")):
            a.sunucu(j, io.StringIO('{"tur": "mesaj", "metin": "x", "model": "yedek"}\n'), sohbet_yukle=False)
        self.assertEqual(self.modeller(), [YEDEK])
        self.assertIsNone(j.siradaki_secim, "secim tur basinda tuketilir")


class BaglamBoyutuTesti(AjanKurulumu):
    def test_ajan_tum_model_cagrilarinda_baglami_gonderir(self):
        self.ajan = self.yeni_ajan(baglam=16384)
        with self.akis({ANA: [arac(), metin("Bitti.")], YEDEK: [metin("Y.")]}):
            self.ajan.tur("x")
            self.ajan.tur("gdb ile bak")
        self.assertEqual(self.modeller(), [ANA, YEDEK])
        self.assertEqual({c["baglam"] for c in self.cagrilar}, {16384}, "ana ve yedek ayni num_ctx")

    def test_ollama_govdesinde_num_ctx(self):
        for boyut in (8192, 16384, 32768):
            with self.subTest(boyut=boyut):
                govdeler, ac = istegi_yakala([{"message": {"content": "tamam"}, "done": True}])
                with patch.object(a.urllib.request, "urlopen", ac):
                    list(a.model_akisi("devstral-small-2:24b", [{"role": "user", "content": "x"}], boyut))
                self.assertEqual(govdeler[0]["options"]["num_ctx"], boyut)
                govdeler, ac = istegi_yakala([{"response": "tamam", "done": True}])
                with patch.object(a.urllib.request, "urlopen", ac):
                    list(a.model_akisi_ham("devstral-small-2:24b", [{"role": "user", "content": "x"}], boyut))
                self.assertEqual(govdeler[0]["options"]["num_ctx"], boyut)

    def test_secim_duzenleme_de_baglami_gonderir(self):
        self.ajan = self.yeni_ajan(baglam=8192)
        with self.akis({ANA: [metin("y = 2")]}):
            self.ajan.secim_duzenle("2 yap", "y = 1")
        self.assertEqual(self.cagrilar[0]["baglam"], 8192)

    def test_komut_satiri(self):
        yakalanan = {}

        class SahteAjan:
            def __init__(self, *arg, **k):
                yakalanan["arg"], yakalanan["k"] = arg, k

            def tur(self, istek):
                return True
        for ek, baglam, yon, kelimeler in (([], a.VARSAYILAN_BAGLAM, True, None),
                                           (["--baglam", "16384", "--on-yonlendiricisiz",
                                             "--yonlendirme-kelimeleri", '["gdb", " ", "heap"]'], 16384, False, ["gdb", "heap"]),
                                           (["--yonlendirme-kelimeleri", ""], a.VARSAYILAN_BAGLAM, True, None)):
            with self.subTest(ek=ek), patch.object(a, "Ajan", SahteAjan), \
                    patch.object(sys, "argv", ["ajan.py", "--dizin", str(self.kok), "--gorev", "x", *ek]):
                self.assertEqual(a.main(), 0)
                self.assertEqual(yakalanan["arg"][3], baglam)
                self.assertEqual(yakalanan["k"], {"on_yonlendirici": yon, "yonlendirme_kelimeleri": kelimeler,
                                                  "ornekleme": {"temperature": None, "presence_penalty": None}})

    def test_gecersiz_kelime_listesi_reddedilir(self):
        import argparse
        for deger in ("gdb", '{"a": 1}', "[1, 2]"):
            with self.subTest(deger=deger), self.assertRaises(argparse.ArgumentTypeError):
                a._kelime_listesi(deger)


class MasaustuTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.g = Path(g.name)
        for ad, deger in (("VERI", self.g), ("AYAR_DOSYASI", self.g / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        self.uyg = u.Uygulama()

    def argumanlar(self, **ayar):
        (self.g / "proje").mkdir(exist_ok=True)
        self.uyg.klasor, self.uyg.surec = str(self.g / "proje"), None
        self.uyg.ayar = {**self.uyg.ayar, **ayar}
        with patch.object(u.subprocess, "Popen") as ac, patch.object(u.threading, "Thread"):
            self.assertTrue(self.uyg.ajan_baslat())
        return ac.call_args[0][0]

    def test_varsayilanlar(self):
        self.assertEqual(u.VARSAYILAN_AYAR["baglam_boyutu"], 16384)
        self.assertTrue(u.VARSAYILAN_AYAR["on_yonlendirici"])
        self.assertEqual(u.BAGLAM_SECENEKLERI, (8192, 16384, 32768))
        self.assertNotIn("baglam", u.VARSAYILAN_AYAR)
        ayar = u.ayar_oku()
        self.assertEqual((ayar["baglam_boyutu"], ayar["on_yonlendirici"]), (16384, True))
        self.assertIn("valgrind", ayar["yonlendirme_kelimeleri"])

    def test_baglam_boyutu_ajana_num_ctx_olarak_gecer(self):
        for boyut in u.BAGLAM_SECENEKLERI:
            with self.subTest(boyut=boyut):
                arg = self.argumanlar(baglam_boyutu=boyut)
                self.assertEqual(arg[arg.index("--baglam") + 1], str(boyut))

    def test_yonlendirici_ayarlari_ajana_gecer(self):
        arg = self.argumanlar(on_yonlendirici=True, yonlendirme_kelimeleri=["gdb", "çekirdek modülü"])
        self.assertNotIn("--on-yonlendiricisiz", arg)
        self.assertEqual(json.loads(arg[arg.index("--yonlendirme-kelimeleri") + 1]), ["gdb", "çekirdek modülü"])
        arg = self.argumanlar(on_yonlendirici=False)
        self.assertIn("--on-yonlendiricisiz", arg)
        arg = self.argumanlar(yonlendirme_kelimeleri=[])
        self.assertEqual(arg[arg.index("--yonlendirme-kelimeleri") + 1], "[]", "bos liste: hicbir ifade yonlendirmez")

    def test_panelden_kaydedilir_ve_dogrulanir(self):
        with patch.object(self.uyg, "ajan_kapat"), patch.object(self.uyg, "yayinla"):
            self.uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {
                "baglam_boyutu": 32768, "on_yonlendirici": False, "yonlendirme_kelimeleri": [" gdb ", "", "gdb", 5, "heap"]}})
            self.assertEqual((self.uyg.ayar["baglam_boyutu"], self.uyg.ayar["on_yonlendirici"], self.uyg.ayar["yonlendirme_kelimeleri"]),
                             (32768, False, ["gdb", "heap"]))
            for kotu in (12345, "16384", True, 0):
                self.uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"baglam_boyutu": kotu, "on_yonlendirici": "evet"}})
                self.assertEqual((self.uyg.ayar["baglam_boyutu"], self.uyg.ayar["on_yonlendirici"]), (32768, False), kotu)
        kayit = json.loads((self.g / "ayarlar.json").read_text(encoding="utf-8"))
        self.assertEqual((kayit["baglam_boyutu"], kayit["yonlendirme_kelimeleri"]), (32768, ["gdb", "heap"]))

    def test_dosyada_elle_yazilan_baglam_korunur(self):
        (self.g / "ayarlar.json").write_text(json.dumps({"baglam_boyutu": 24576, "ayar_surumu": 3}), encoding="utf-8")
        self.uyg = u.Uygulama()
        self.assertEqual(self.uyg.ayar["baglam_boyutu"], 24576)
        with patch.object(self.uyg, "ajan_kapat"), patch.object(self.uyg, "yayinla"):
            self.uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"baglam_boyutu": 24576, "maks_adim": 30}})
        self.assertEqual(self.uyg.ayar["baglam_boyutu"], 24576, "panel mevcut degeri geri gonderebilir")
        for bozuk in ("cok", 100, None, True):
            with self.subTest(bozuk=bozuk):
                (self.g / "ayarlar.json").write_text(json.dumps({"baglam_boyutu": bozuk, "yonlendirme_kelimeleri": "gdb",
                                                                 "ayar_surumu": 3}), encoding="utf-8")
                ayar = u.ayar_oku()
                self.assertEqual(ayar["baglam_boyutu"], 16384)
                self.assertEqual(ayar["yonlendirme_kelimeleri"], u.VARSAYILAN_YONLENDIRME_KELIMELERI)

    def test_eski_dosya_guncellenip_yeni_alanlar_yazilir(self):
        (self.g / "ayarlar.json").write_text(json.dumps({"model": "devstral-small-2:24b", "baglam": 32768, "ayar_surumu": 2}),
                                             encoding="utf-8")
        u.ayar_oku()
        kayit = json.loads((self.g / "ayarlar.json").read_text(encoding="utf-8"))
        self.assertEqual((kayit["model"], kayit["baglam_boyutu"], kayit["ayar_surumu"]), ("devstral-small-2:24b", 32768, 4))
        self.assertNotIn("baglam", kayit)
        self.assertTrue(kayit["on_yonlendirici"])
        self.assertEqual(kayit["yonlendirme_kelimeleri"], u.VARSAYILAN_YONLENDIRME_KELIMELERI, "dosyada duzenlenebilsin")

    def test_mesajdaki_yedek_secimi_ajana_iletilir(self):
        with patch.object(self.uyg, "ajana", return_value=True) as ajana, patch.object(self.uyg, "yayinla"):
            self.uyg.panel_mesaji({"tur": "mesaj", "metin": "a", "model": "yedek"})
            self.assertEqual(ajana.call_args[0][0], {"tur": "mesaj", "metin": "a", "baglam": None, "model": "yedek"})
            for model in ("ana", None, "baska"):
                self.uyg.panel_mesaji({"tur": "mesaj", "metin": "b", "model": model})
                self.assertEqual(ajana.call_args[0][0], {"tur": "mesaj", "metin": "b", "baglam": None})

    def test_yeniden_denemede_yedek_secimi_korunur(self):
        nokta = "a" * 40
        (self.g / "proje").mkdir()
        self.uyg.klasor = str(self.g / "proje")
        self.uyg.gecmis = [{"tur": "kullanici", "metin": "tekrar"}, {"tur": "tur_bitti", "nokta": nokta}]
        with patch.object(self.uyg, "ajana", return_value=True) as ajana, patch.object(self.uyg, "yayinla"), \
                patch.object(self.uyg, "gecmis_kaydet"):
            self.uyg.panel_mesaji({"tur": "yeniden_dene", "nokta": nokta, "model": "yedek"})
            self.uyg.ajan_olayi({"tur": "noktaya_donuldu", "nokta": nokta, "dosyalar": []})
        self.assertEqual(ajana.call_args[0][0], {"tur": "mesaj", "metin": "tekrar", "baglam": None, "model": "yedek"})
        self.assertIsNone(self.uyg.yeniden_model)

    def test_model_olayi_yedek_modeli_tasir(self):
        import queue
        q = queue.Queue()
        self.uyg.panel_mesaji({"tur": "acildi", "_kuyruk": q})
        olaylar = []
        while not q.empty():
            olaylar.append(q.get())
        model = next(o for o in olaylar if o.get("tur") == "model")
        self.assertEqual(model["yedek_model"], u.VARSAYILAN_AYAR["yedek_model"])

    def test_tur_ici_aktif_model_panele_iletilir(self):
        with patch.object(self.uyg, "yayinla") as yayinla:
            self.uyg.ajan_olayi({"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA, "tur_ici": True})
            self.assertEqual(yayinla.call_args[0][0], {"tur": "aktif_model", "model": YEDEK, "yedek": True, "ana": ANA, "tur_ici": True})
            self.uyg.ajan_olayi({"tur": "aktif_model", "model": ANA, "yedek": False, "ana": ANA})
            self.assertNotIn("tur_ici", yayinla.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
