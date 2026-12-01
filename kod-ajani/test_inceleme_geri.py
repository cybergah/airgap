"""Faz 3: dosya bazinda geri alma / yeniden uygulama, degisiklik incelemesi ve mesaja geri donme."""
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


class GeciciProje(unittest.TestCase):
    def setUp(self):
        self.gecici = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.gecici, ignore_errors=True)
        self.kok = self.gecici / "proje"
        self.kok.mkdir()
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(self.gecici / "veri")})
        ortam.start()
        self.addCleanup(ortam.stop)

    def yaz(self, ad, icerik: bytes):
        yol = self.kok / ad
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(icerik)

    def oku(self, ad):
        return (self.kok / ad).read_bytes()


class DosyaGeriAlmaTesti(GeciciProje):
    def setUp(self):
        super().setUp()
        self.g = a.GeriAlma(self.kok)
        self.yaz("a.py", b"eski\n")
        self.yaz("b.py", b"b eski\n")
        self.yaz("sil.py", b"silinecek\n")
        self.nokta = self.g.nokta_al("tur oncesi")
        self.yaz("a.py", b"yeni\n")
        self.yaz("b.py", b"b yeni\n")
        (self.kok / "sil.py").unlink()
        self.yaz("alt/ek.py", b"eklendi\n")

    def test_tek_dosya_geri_alinir_digerleri_kalir(self):
        guvenlik, fark = self.g.dosyayi_dondur(self.nokta, "a.py")
        self.assertEqual(fark, {"durum": "M", "yol": "a.py"})
        self.assertEqual(self.oku("a.py"), b"eski\n")
        self.assertEqual(self.oku("b.py"), b"b yeni\n", "diger dosyaya dokunulmaz")
        self.assertTrue((self.kok / "alt/ek.py").exists())
        self.assertRegex(guvenlik, r"^[0-9a-f]{40}$")

    def test_yeniden_uygula_guvenlik_kaydiyla(self):
        guvenlik, _ = self.g.dosyayi_dondur(self.nokta, "a.py")
        guvenlik2, fark = self.g.dosyayi_dondur(guvenlik, "a.py")
        self.assertEqual(self.oku("a.py"), b"yeni\n", "yeniden uygulandi")
        self.assertEqual(fark["durum"], "M")
        self.assertNotEqual(guvenlik2, guvenlik)
        guvenlik3, _ = self.g.dosyayi_dondur(self.nokta, "a.py")
        self.assertEqual(self.oku("a.py"), b"eski\n", "tekrar geri alinabilir")
        self.g.dosyayi_dondur(guvenlik3, "a.py")
        self.assertEqual(self.oku("a.py"), b"yeni\n")

    def test_eklenen_dosya_silinir_ve_geri_gelir(self):
        guvenlik, fark = self.g.dosyayi_dondur(self.nokta, "alt/ek.py")
        self.assertEqual(fark["durum"], "A")
        self.assertFalse((self.kok / "alt").exists(), "bos kalan klasor de silinir")
        _, fark2 = self.g.dosyayi_dondur(guvenlik, "alt/ek.py")
        self.assertEqual(fark2["durum"], "D", "guvenlik kaydina gore dosya silinmis gorunur")
        self.assertEqual(self.oku("alt/ek.py"), b"eklendi\n")

    def test_silinen_dosya_geri_gelir_ve_yeniden_silinir(self):
        guvenlik, fark = self.g.dosyayi_dondur(self.nokta, "sil.py")
        self.assertEqual(fark["durum"], "D")
        self.assertEqual(self.oku("sil.py"), b"silinecek\n")
        self.g.dosyayi_dondur(guvenlik, "sil.py")
        self.assertFalse((self.kok / "sil.py").exists())

    def test_degismemis_git_ve_proje_disi_yol_reddedilir(self):
        (self.kok / ".git").mkdir()
        (self.kok / ".git" / "config").write_bytes(b"[core]\n")
        self.yaz("degismedi.py", b"x\n")
        nokta = self.g.nokta_al("ikinci")
        for yol in ("degismedi.py", ".git/config", "../disari.txt", "yok.py", "a.py"):
            with self.subTest(yol=yol), self.assertRaises(a.GeriAlmaHatasi):
                self.g.dosyayi_dondur(nokta, yol)
        self.assertTrue((self.kok / ".git" / "config").exists(), "kullanicinin .git'ine dokunulmaz")


class IncelemeTesti(GeciciProje):
    def test_iki_kayit_arasindaki_farklar(self):
        g = a.GeriAlma(self.kok)
        self.yaz("a.py", b"bir\niki\nuc\n")
        self.yaz(".env", b"ANAHTAR=eski\n")
        self.yaz("sil.py", b"x\n")
        once = g.nokta_al("once")
        self.yaz("a.py", b"bir\nIKI\nuc\n")
        self.yaz(".env", b"ANAHTAR=yeni\n")
        self.yaz("resim.bin", b"\x00\x01\x02")
        (self.kok / "sil.py").unlink()
        son = g.nokta_al("son")
        self.yaz("a.py", b"sonradan\n")  # sonraki degisiklik incelemeyi etkilemez
        farklar = {d["yol"]: d for d in g.inceleme(once, son)}
        self.assertEqual(set(farklar), {"a.py", ".env", "resim.bin", "sil.py"})
        self.assertEqual(farklar["a.py"]["durum"], "M")
        self.assertTrue(farklar["a.py"]["fark"].startswith("@@"), "git basliklari atilir: panel farki boyle cozer")
        self.assertIn("-iki\n+IKI", farklar["a.py"]["fark"])
        self.assertEqual(farklar[".env"], {"durum": "M", "yol": ".env", "fark": "", "gizli": True}, "gizli icerik gonderilmez")
        self.assertTrue(farklar["resim.bin"]["ikili"])
        self.assertEqual(farklar["sil.py"]["durum"], "D")
        self.assertIn("-x", farklar["sil.py"]["fark"])

    def test_buyuk_fark_kesilir_utf8_olmayan_cokmez(self):
        g = a.GeriAlma(self.kok)
        self.yaz("b.txt", b"")
        self.yaz("eski.txt", "a\n".encode("cp1254"))
        once = g.nokta_al("once")
        self.yaz("b.txt", b"satir\n" * 1000)
        self.yaz("eski.txt", "çalış\n".encode("cp1254"))
        son = g.nokta_al("son")
        farklar = {d["yol"]: d for d in g.inceleme(once, son, fark_siniri=100)}
        self.assertTrue(farklar["b.txt"]["kesildi"])
        self.assertLessEqual(len(farklar["b.txt"]["fark"]), 100)
        json.dumps(farklar, ensure_ascii=False).encode("utf-8")  # stdout'a yazilabilir olmali


class AjanKurulum(GeciciProje):
    """Ajan ve sahte tur yardimcilari (test icermez)."""

    def setUp(self):
        super().setUp()
        self.ajan = a.Ajan(self.kok, "sahte", arayuz=a.JsonArayuz(io.StringIO()))
        self.yaz("a.py", b"0\n")

    def sahte_tur(self, icerik: bytes):
        def tur(istek):
            self.ajan.mesajlar.append({"role": "user", "content": istek})
            self.yaz("a.py", icerik)
            self.ajan.mesajlar.append({"role": "assistant", "content": "tamam"})
            return True
        return patch.object(self.ajan, "tur", tur)

    def turlar(self, n=3):
        """Her tur a.py'ye sirayla 1, 2, 3... yazar (sayac cagrilar arasinda surer: her tur gercek degisiklik)."""
        noktalar = []
        bas = getattr(self, "_sayac", 0)
        self._sayac = bas + n
        for i in range(bas + 1, bas + n + 1):
            with self.sahte_tur(f"{i}\n".encode()):
                _, nokta, dosyalar = self.ajan.tur_noktali(f"istek {i}")
            self.assertEqual(dosyalar, [{"durum": "M", "yol": "a.py"}])
            noktalar.append(nokta)
        return noktalar


class AjanNoktaTesti(AjanKurulum):
    def test_tur_siniri_ve_bitis_kaydi_tutulur(self):
        n1, n2 = self.turlar(2)
        self.assertEqual(self.ajan.tur_sinirlari, {n1: 1, n2: 3})
        self.assertRegex(self.ajan.tur_sonu, r"^[0-9a-f]{40}$")
        farklar = self.ajan.noktalar.inceleme(n2, self.ajan.tur_sonu)
        self.assertEqual([(d["yol"], d["fark"].splitlines()[1:]) for d in farklar], [("a.py", ["-1", "+2"])])

    def test_degisiklik_olmayan_turda_bitis_kaydi_yok(self):
        def tur(istek):
            self.ajan.mesajlar.append({"role": "user", "content": istek})
            return True
        with patch.object(self.ajan, "tur", tur):
            _, nokta, dosyalar = self.ajan.tur_noktali("sadece soru")
        self.assertEqual(dosyalar, [])
        self.assertIsNone(self.ajan.tur_sonu)
        self.assertIn(nokta, self.ajan.tur_sinirlari, "degisiklik yoksa da o mesaja donulebilir")

    def test_noktaya_don_sohbeti_ve_dosyalari_geri_getirir(self):
        n1, n2, n3 = self.turlar(3)
        guvenlik, dosyalar = self.ajan.noktaya_don(n2)
        self.assertEqual(self.oku("a.py"), b"1\n", "ikinci istekten onceki dosya")
        self.assertEqual([m["content"] for m in self.ajan.mesajlar[1:]], ["istek 1", "tamam"])
        self.assertEqual(self.ajan.tur_sinirlari, {n1: 1}, "geri donulen ve sonraki turlar silinir")
        self.assertEqual(dosyalar, [{"durum": "M", "yol": "a.py"}])
        a.GeriAlma(self.kok).geri_al(guvenlik)
        self.assertEqual(self.oku("a.py"), b"3\n", "guvenlik kaydiyla dosyalar geri gelebilir")
        with self.assertRaises(a.GeriAlmaHatasi):
            self.ajan.noktaya_don(n3)

    def test_bilinmeyen_noktaya_donulmez(self):
        self.turlar(1)
        oncesi = list(self.ajan.mesajlar)
        with self.assertRaises(a.GeriAlmaHatasi):
            self.ajan.noktaya_don("f" * 40)
        self.assertEqual(self.ajan.mesajlar, oncesi)
        self.assertEqual(self.oku("a.py"), b"1\n")

    def test_basarisiz_ve_silinen_turda_sinir_gecerli(self):
        n1 = self.turlar(1)[0]

        def bozuk(istek):  # tur hata verip kendi mesajlarini gecmisten siler
            return False
        with patch.object(self.ajan, "tur", bozuk):
            _, n2, _ = self.ajan.tur_noktali("bozuk")
        n3 = self.turlar(1)[0]
        self.assertEqual(self.ajan.tur_sinirlari[n2], self.ajan.tur_sinirlari[n3])
        self.ajan.noktaya_don(n2)
        self.assertEqual(len(self.ajan.mesajlar), 3, "istek 1 ve cevabi kalir")
        self.assertIn(n1, self.ajan.tur_sinirlari)

    def test_sinirlar_sohbet_dosyasiyla_kalir_yeni_sohbette_silinir(self):
        n1, n2 = self.turlar(2)
        self.ajan.sohbet_kaydet()
        yeni = a.Ajan(self.kok, "sahte", arayuz=a.JsonArayuz(io.StringIO()))
        self.assertEqual(yeni.sohbet_yukle(), 4)
        self.assertEqual(yeni.tur_sinirlari, {n1: 1, n2: 3})
        yeni.noktaya_don(n2)
        self.assertEqual([m["content"] for m in yeni.mesajlar[1:]], ["istek 1", "tamam"])
        yeni.sifirla()
        self.assertEqual(yeni.tur_sinirlari, {})

    def test_bozuk_sinir_kaydi_yok_sayilir(self):
        self.ajan.sohbet_dosyasi.parent.mkdir(parents=True, exist_ok=True)
        self.ajan.sohbet_dosyasi.write_text(json.dumps({"surum": 1, "mesajlar": [{"role": "user", "content": "x"}],
                                                        "turlar": {"a" * 40: 1, "zz": 1, "b" * 40: 99, "c" * 40: "1"}}),
                                            encoding="utf-8")
        self.assertEqual(self.ajan.sohbet_yukle(), 1)
        self.assertEqual(self.ajan.tur_sinirlari, {"a" * 40: 1})

    def test_dosya_geri_al_modele_not_duser(self):
        n1 = self.turlar(1)[0]
        guvenlik, fark = self.ajan.dosya_geri_al(n1, "a.py")
        self.assertEqual(self.oku("a.py"), b"0\n")
        self.assertIn("restored a.py", self.ajan.mesajlar[-1]["content"])
        self.ajan.dosya_geri_al(guvenlik, "a.py")
        self.assertEqual(self.oku("a.py"), b"1\n")


class SunucuKomutTesti(AjanKurulum):
    """Masaustu/eklenti sunucu modunda yeni komutlar ve olaylar."""

    def sunucu(self, *komutlar):
        cikti = io.StringIO()
        self.ajan.arayuz = a.JsonArayuz(cikti)
        with patch.object(self.ajan, "sohbet_sil"):
            a.sunucu(self.ajan, io.StringIO("".join(json.dumps(k) + "\n" for k in komutlar)), sohbet_yukle=True)
        return [json.loads(s) for s in cikti.getvalue().splitlines()]

    def test_tur_bitti_bitis_kaydini_tasir(self):
        with self.sahte_tur(b"9\n"):
            olaylar = self.sunucu({"tur": "mesaj", "metin": "degistir"})
        [bitti] = [o for o in olaylar if o["tur"] == "tur_bitti"]
        self.assertRegex(bitti["son"], r"^[0-9a-f]{40}$")
        self.assertEqual(bitti["dosyalar"], [{"durum": "M", "yol": "a.py"}])

    def test_dosya_geri_al_ve_inceleme_ve_noktaya_don(self):
        n1, n2 = self.turlar(2)
        son = self.ajan.tur_sonu
        olaylar = self.sunucu(
            {"tur": "inceleme", "nokta": n2, "son": son},
            {"tur": "inceleme", "nokta": n1},  # son yok: oturum (simdiki durum)
            {"tur": "dosya_geri_al", "nokta": n2, "yol": "a.py"},
            {"tur": "dosya_geri_al", "nokta": n2, "yol": "a.py"},  # artik degismemis: hata olayi
            {"tur": "noktaya_don", "nokta": n1},
            {"tur": "noktaya_don", "nokta": "0" * 40},
        )
        turler = [o["tur"] for o in olaylar if o["tur"] != "hazir"]
        self.assertEqual(turler, ["inceleme", "inceleme", "dosya_geri_alindi", "hata", "dosya_geri_alinamadi",
                                  "noktaya_donuldu", "hata", "noktaya_donulemedi"])
        ince = [o for o in olaylar if o["tur"] == "inceleme"]
        self.assertEqual(ince[0]["dosyalar"][0]["yol"], "a.py")
        self.assertEqual(ince[0]["son"], son)
        self.assertRegex(ince[1]["son"], r"^[0-9a-f]{40}$")
        geri = next(o for o in olaylar if o["tur"] == "dosya_geri_alindi")
        self.assertEqual((geri["nokta"], geri["yol"], geri["durum"]), (n2, "a.py", "M"))
        donus = next(o for o in olaylar if o["tur"] == "noktaya_donuldu")
        self.assertEqual(donus["nokta"], n1)
        self.assertEqual(self.oku("a.py"), b"0\n")
        self.assertEqual(len(self.ajan.mesajlar), 1, "ilk mesajdan oncesi: yalniz sistem istemi")

    def test_gecersiz_komutlar_yok_sayilir(self):
        self.turlar(1)
        olaylar = self.sunucu({"tur": "dosya_geri_al", "nokta": "xyz", "yol": "a.py"},
                              {"tur": "dosya_geri_al", "nokta": "a" * 40, "yol": ""},
                              {"tur": "dosya_geri_al", "nokta": "a" * 40, "yol": ["a.py"]},
                              {"tur": "noktaya_don", "nokta": "../"},
                              {"tur": "inceleme", "nokta": 5})
        self.assertEqual([o["tur"] for o in olaylar], ["hazir"])


class MasaustuNoktaTesti(unittest.TestCase):
    """Uygulama: mesaja geri donulunce panel gecmisi de o mesajdan oncesine kisalir."""

    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        for ad, deger in (("VERI", Path(g.name)), ("AYAR_DOSYASI", Path(g.name) / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        self.uyg = u.Uygulama()
        self.uyg.klasor = g.name
        self.q = queue.Queue()
        self.uyg.dinleyiciler.append(self.q)
        n1, n2 = "1" * 40, "2" * 40
        self.n1, self.n2 = n1, n2
        self.uyg.gecmis = [
            {"tur": "kullanici", "metin": "ilk"}, {"tur": "icerik", "metin": "a"},
            {"tur": "tur_bitti", "basarili": True, "nokta": n1, "dosyalar": []},
            {"tur": "kullanici", "metin": "ikinci istek"}, {"tur": "icerik", "metin": "b"},
            {"tur": "tur_bitti", "basarili": True, "nokta": n2, "dosyalar": [{"durum": "M", "yol": "a.py"}]},
            {"tur": "kullanici", "metin": "ucuncu"}, {"tur": "tur_bitti", "basarili": True, "nokta": "3" * 40, "dosyalar": []},
        ]

    def gelenler(self):
        return [self.q.get_nowait() for _ in range(self.q.qsize())]

    def test_geri_donuste_gecmis_kisalir_ve_mesaj_kutuya_doner(self):
        self.uyg.ajan_olayi({"tur": "noktaya_donuldu", "nokta": self.n2, "guvenlik": "9" * 40,
                             "dosyalar": [{"durum": "M", "yol": "a.py"}]})
        self.assertEqual([o["tur"] for o in self.uyg.gecmis], ["kullanici", "icerik", "tur_bitti", "uyari"])
        gelen = [o for o in self.gelenler() if o["tur"] != "sohbetler"]  # kayit sohbet listesini de tazeler
        self.assertEqual(gelen[0], {"tur": "temizle"})
        self.assertEqual(gelen[1:5], self.uyg.gecmis, "panel kisalan gecmisi bastan cizer")
        self.assertEqual(gelen[-1], {"tur": "geri_donuldu", "metin": "ikinci istek"})
        self.assertTrue(u.sohbet_dosyasi(self.uyg.klasor, self.uyg.sohbet).exists(), "etkin sohbetin dosyasina kaydedilir")

    def test_inceleme_gecmise_yazilmaz(self):
        self.uyg.ajan_olayi({"tur": "inceleme", "nokta": self.n1, "son": self.n2, "dosyalar": []})
        self.assertEqual(len(self.uyg.gecmis), 8)
        self.assertEqual(self.gelenler()[0]["tur"], "inceleme")

    def test_mesgulken_geri_donulmez_gecersiz_nokta_yok_sayilir(self):
        with patch.object(self.uyg, "ajana") as ajana:
            self.uyg.mesgul = True
            self.uyg.panel_mesaji({"tur": "noktaya_don", "nokta": self.n2})
            self.uyg.panel_mesaji({"tur": "dosya_geri_al", "nokta": self.n2, "yol": "a.py"})
            ajana.assert_not_called()
            self.uyg.mesgul = False
            self.uyg.panel_mesaji({"tur": "noktaya_don", "nokta": "bozuk"})
            ajana.assert_not_called()
            self.uyg.panel_mesaji({"tur": "noktaya_don", "nokta": self.n2})
            self.uyg.panel_mesaji({"tur": "dosya_geri_al", "nokta": self.n2, "yol": "a.py"})
            self.uyg.panel_mesaji({"tur": "inceleme", "nokta": self.n1, "son": self.n2})
            self.uyg.panel_mesaji({"tur": "inceleme", "nokta": self.n1})
        self.assertEqual([c.args[0] for c in ajana.call_args_list], [
            {"tur": "noktaya_don", "nokta": self.n2},
            {"tur": "dosya_geri_al", "nokta": self.n2, "yol": "a.py"},
            {"tur": "inceleme", "nokta": self.n1, "son": self.n2},
            {"tur": "inceleme", "nokta": self.n1, "son": None},
        ])


if __name__ == "__main__":
    unittest.main()
