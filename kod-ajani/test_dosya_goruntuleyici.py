"""Masaustu dosya agaci ve salt okunur goruntuleyici: liste, dosya okuma ve guvenlik sinirlari."""
import os
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402


class DosyaOkumaTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.dis = Path(g.name)
        self.kok = self.dis / "proje"
        (self.kok / "src").mkdir(parents=True)
        (self.kok / "src" / "a.py").write_bytes(b"x = 1\n")  # write_text Windows'ta \r\n yazar
        (self.dis / "disari.txt").write_text("gizli degil ama proje disi", encoding="utf-8")

    def oku(self, yol):
        return u.dosya_oku(str(self.kok), yol)

    def test_proje_dosyasi_okunur(self):
        self.assertEqual(self.oku("src/a.py"), {"icerik": "x = 1\n", "boyut": 6})
        self.assertEqual(self.oku("src\\a.py")["icerik"], "x = 1\n", "Windows ayraci")
        self.assertEqual(self.oku("./src/a.py")["icerik"], "x = 1\n")

    def test_bom_atilir_satir_sonu_korunur(self):
        (self.kok / "b.txt").write_bytes(b"\xef\xbb\xbfbir\r\niki\r\n")
        self.assertEqual(self.oku("b.txt")["icerik"], "bir\r\niki\r\n")

    def test_utf8_olmayan_metin_cokmez(self):
        (self.kok / "eski.txt").write_bytes("çalış".encode("cp1254"))
        self.assertIn("icerik", self.oku("eski.txt"))

    def test_proje_disina_cikilamaz(self):
        for yol in ("../disari.txt", "src/../../disari.txt", str(self.dis / "disari.txt"), "/etc/passwd"):
            with self.subTest(yol=yol):
                self.assertEqual(self.oku(yol), {"hata": "proje_disi"})

    def test_baglanti_ile_proje_disina_cikilamaz(self):
        try:
            os.symlink(self.dis / "disari.txt", self.kok / "baglanti.txt")
        except (OSError, NotImplementedError):
            self.skipTest("bu sistemde sembolik baglanti olusturulamiyor")
        self.assertEqual(self.oku("baglanti.txt"), {"hata": "proje_disi"})

    def test_gizli_dosyalar_ve_git_verilmez(self):
        (self.kok / ".git").mkdir()
        (self.kok / ".git" / "config").write_text("[remote]\nurl = https://kullanici:parola@x\n", encoding="utf-8")
        (self.kok / ".env").write_text("ANAHTAR=1", encoding="utf-8")
        (self.kok / "id_rsa").write_text("-----BEGIN", encoding="utf-8")
        for yol in (".env", "id_rsa", ".git/config"):
            with self.subTest(yol=yol):
                self.assertEqual(self.oku(yol), {"hata": "gizli"})
        if os.name == "nt":  # buyuk/kucuk harf ayrimi olmayan dosya sistemi
            self.assertEqual(self.oku(".GIT/config"), {"hata": "gizli"})
        (self.kok / ".env.example").write_text("ANAHTAR=", encoding="utf-8")
        self.assertIn("icerik", self.oku(".env.example"), "ornek dosya gizli sayilmaz")

    def test_olmayan_dosya_ve_klasor(self):
        self.assertEqual(self.oku("yok.py"), {"hata": "yok"})
        self.assertEqual(self.oku("src"), {"hata": "yok"}, "klasor dosya gibi acilmaz")

    def test_ikili_ve_buyuk_dosya_gonderilmez(self):
        (self.kok / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
        self.assertEqual(self.oku("resim.png")["hata"], "ikili")
        (self.kok / "buyuk.txt").write_text("x" * 50, encoding="utf-8")
        with patch.object(u, "GORUNTU_SINIRI", 10):
            self.assertEqual(self.oku("buyuk.txt"), {"hata": "buyuk", "boyut": 50})


class PanelDosyaKomutlariTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.g = Path(g.name)
        for ad, deger in (("VERI", self.g / "veri"), ("AYAR_DOSYASI", self.g / "veri" / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        self.kok = self.g / "proje"
        self.kok.mkdir()
        (self.kok / "a.py").write_bytes(b"print(1)\n")
        self.uyg = u.Uygulama()

    def komut(self, **m):
        q = queue.Queue()
        self.uyg.panel_mesaji({**m, "_kuyruk": q})
        return [q.get_nowait() for _ in range(q.qsize())]

    def test_dosya_oku_istegi_yapan_sayfaya_gider_gecmise_yazilmaz(self):
        self.uyg.klasor = str(self.kok)
        self.assertEqual(self.komut(tur="dosya_oku", yol="a.py"),
                         [{"tur": "dosya_icerik", "klasor": str(self.kok), "yol": "a.py", "icerik": "print(1)\n", "boyut": 9}])
        self.assertEqual(self.komut(tur="dosya_oku", yol="../x"),
                         [{"tur": "dosya_icerik", "klasor": str(self.kok), "yol": "../x", "hata": "proje_disi"}])
        self.assertEqual(self.uyg.gecmis, [])

    def test_klasor_yokken_dosya_okunmaz(self):
        self.uyg.klasor = None
        self.assertEqual(self.komut(tur="dosya_oku", yol="a.py"), [])

    def test_dosya_listesi_agac_icin_gereksiz_klasorleri_gizler(self):
        for yol in ("src/b.py", "dist/paket.js", "build/x.o", "__pycache__/a.pyc", "node_modules/m/i.js",
                    ".git/HEAD", ".venv/lib/x.py", "alt/__pycache__/c.pyc", ".github/ci.yml"):
            (self.kok / yol).parent.mkdir(parents=True, exist_ok=True)
            (self.kok / yol).write_text("x", encoding="utf-8")
        self.uyg.klasor = str(self.kok)
        [olay] = self.komut(tur="dosya_listesi")
        self.assertEqual(olay["liste"], ["a.py", "src/b.py"])
        self.assertIs(olay["kesildi"], False)

    def test_dosya_sil_siler_ve_tum_sayfalara_bildirir(self):
        self.uyg.klasor = str(self.kok)
        olaylar = []
        with patch.object(self.uyg, "yayinla", lambda o, kaydet=True: olaylar.append(o)), \
                patch.object(u, "cop_kutusuna", lambda h: (h.unlink(), True)[1]):
            self.komut(tur="dosya_sil", yol="a.py")
        self.assertEqual(olaylar, [{"tur": "dosya_silindi", "klasor": str(self.kok), "yol": "a.py", "klasor_mu": False}])
        self.assertFalse((self.kok / "a.py").exists())

    def test_alt_klasor_icindekilerle_silinir(self):
        (self.kok / "alt" / "ic").mkdir(parents=True)
        (self.kok / "alt" / "ic" / "b.py").write_text("x", encoding="utf-8")
        self.uyg.klasor = str(self.kok)
        olaylar = []
        with patch.object(self.uyg, "yayinla", lambda o, kaydet=True: olaylar.append(o)), \
                patch.object(u, "cop_kutusuna", lambda h: (u.shutil.rmtree(h), True)[1]):
            self.komut(tur="dosya_sil", yol="alt")
        self.assertEqual(olaylar, [{"tur": "dosya_silindi", "klasor": str(self.kok), "yol": "alt", "klasor_mu": True}])
        self.assertFalse((self.kok / "alt").exists())
        self.assertTrue((self.kok / "a.py").exists())

    def test_dosya_sil_sinirlari(self):
        (self.g / "disari.txt").write_text("x", encoding="utf-8")
        (self.kok / ".env").write_text("A=1", encoding="utf-8")
        (self.kok / ".git").mkdir()
        self.uyg.klasor = str(self.kok)
        olaylar = []
        with patch.object(self.uyg, "yayinla", lambda o, kaydet=True: olaylar.append(o)), \
                patch.object(u, "cop_kutusuna", lambda h: self.fail("silinmemeliydi")):
            for yol in ("../disari.txt", str(self.g / "disari.txt"), ".env", ".git", "yok.py", ".", ""):
                self.komut(tur="dosya_sil", yol=yol)
            self.uyg.mesgul = True
            self.komut(tur="dosya_sil", yol="a.py")
        self.assertEqual([o["tur"] for o in olaylar], ["uyari"] * 8)
        self.assertTrue(self.kok.exists() and (self.kok / ".git").exists() and(self.g / "disari.txt").exists() and (self.kok / ".env").exists() and (self.kok / "a.py").exists())

    def test_liste_sinirda_kesildi_bildirilir(self):
        for i in range(5):
            (self.kok / f"d{i}.py").write_text("x", encoding="utf-8")
        self.uyg.klasor = str(self.kok)
        with patch.object(u, "DOSYA_SINIRI", 3):
            [olay] = self.komut(tur="dosya_listesi")
        self.assertEqual(len(olay["liste"]), 3)
        self.assertIs(olay["kesildi"], True)


if __name__ == "__main__":
    unittest.main()
