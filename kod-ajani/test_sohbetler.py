"""Faz 4: proje basina birden cok sohbet (masaustu + ajan hafizasi) ve "yeniden dene"."""
import argparse
import io
import json
import os
import queue
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import ajan as a

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402


class AjanSohbetDosyasiTesti(unittest.TestCase):
    def setUp(self):
        self.g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.g, ignore_errors=True)
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(self.g / "veri")})
        ortam.start()
        self.addCleanup(ortam.stop)
        self.kok = self.g / "proje"
        self.kok.mkdir()

    def ajan(self, sohbet=None):
        k = a.Ajan(self.kok, "sahte", arayuz=a.JsonArayuz(io.StringIO()))
        k.sohbet_id = sohbet
        return k

    def test_sohbet_basina_ayri_dosya(self):
        tek, s1, s2 = a.sohbet_yolu(self.kok), a.sohbet_yolu(self.kok, "s1"), a.sohbet_yolu(self.kok, "s2")
        self.assertEqual(len({tek, s1, s2}), 3)
        self.assertEqual(s1.parent, s2.parent)
        self.assertEqual(s1.parent.name, tek.stem, "proje klasoru eski tek dosyayla ayni kimlikte")
        k1 = self.ajan("s1")
        k1.mesajlar.append({"role": "user", "content": "birinci sohbet"})
        k1.sohbet_kaydet()
        self.assertTrue(s1.exists())
        self.assertEqual(self.ajan("s2").sohbet_yukle(), 0, "diger sohbet bos")
        k = self.ajan("s1")
        self.assertEqual(k.sohbet_yukle(), 1)
        self.assertEqual(k.mesajlar[1]["content"], "birinci sohbet")

    def test_gecersiz_kimlik_reddedilir(self):
        for kotu in ("../x", "A", "", "a/b", "a" * 49, "-a"):
            with self.subTest(kimlik=kotu), self.assertRaises((ValueError, argparse.ArgumentTypeError)):
                if not kotu:
                    a._sohbet_kimligi(kotu)
                else:
                    a.sohbet_yolu(self.kok, kotu)
        self.assertEqual(a._sohbet_kimligi("20261201-140312-ab12cd"), "20261201-140312-ab12cd")

    def test_eski_tek_kayit_ilk_sohbete_devredilir(self):
        eski = self.ajan()  # eklenti / eski surum: proje basina tek dosya
        eski.mesajlar.append({"role": "user", "content": "eski sohbet"})
        eski.sohbet_kaydet()
        self.assertTrue(a.sohbet_yolu(self.kok).exists())
        yeni = self.ajan("s1")
        self.assertEqual(yeni.sohbet_yukle(), 1)
        self.assertEqual(yeni.mesajlar[1]["content"], "eski sohbet")
        self.assertFalse(a.sohbet_yolu(self.kok).exists(), "tasindi: ikinci sohbet onu bir daha almaz")
        self.assertTrue(a.sohbet_yolu(self.kok, "s1").exists())
        self.assertEqual(self.ajan("s2").sohbet_yukle(), 0)

    def test_eklenti_tek_dosyayla_calismaya_devam_eder(self):
        k = self.ajan()
        k.mesajlar.append({"role": "user", "content": "x"})
        k.sohbet_kaydet()
        self.assertEqual(self.ajan().sohbet_yukle(), 1)

    def test_komut_satiri_sohbet_kimligi(self):
        with patch.object(sys, "argv", ["ajan.py", "--dizin", str(self.kok), "--sunucu", "--sohbet-id", "s-1"]), \
                patch.object(a, "sunucu") as sunucu, patch.object(sys.stdout, "reconfigure", create=True), \
                patch.object(sys.stderr, "reconfigure", create=True), patch.object(sys.stdin, "reconfigure", create=True):
            a.main()
        self.assertEqual(sunucu.call_args[0][0].sohbet_id, "s-1")


class MasaustuSohbetTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.g = Path(g.name)
        for ad, deger in (("VERI", self.g / "veri"), ("AYAR_DOSYASI", self.g / "veri" / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(self.g / "ajanveri")})
        ortam.start()
        self.addCleanup(ortam.stop)
        self.kok = self.g / "proje"
        self.kok.mkdir()
        self.uyg = u.Uygulama()
        self.q = queue.Queue()
        self.uyg.dinleyiciler.append(self.q)
        self.ajana = patch.object(self.uyg, "ajana", return_value=True).start()
        self.addCleanup(patch.stopall)

    def gelenler(self):
        return [self.q.get_nowait() for _ in range(self.q.qsize())]

    def ac(self):
        self.uyg.klasor_ac(str(self.kok), yayinla=False)

    def konus(self, metin, nokta="1" * 40):
        """Bir tur: kullanici mesaji (panelden) ve tur sonu (ajandan)."""
        self.uyg.panel_mesaji({"tur": "mesaj", "metin": metin})
        self.uyg.ajan_olayi({"tur": "icerik", "metin": "yanit: " + metin})
        self.uyg.ajan_olayi({"tur": "tur_bitti", "basarili": True, "nokta": nokta, "dosyalar": []})

    def liste(self):
        return self.uyg.sohbetler_olayi()["liste"]

    def test_ilk_acilista_bos_bir_sohbet(self):
        self.ac()
        self.assertEqual(len(self.liste()), 1)
        self.assertEqual(self.liste()[0]["baslik"], "")
        self.assertRegex(self.uyg.sohbet, r"^\d{8}-\d{6}-[0-9a-f]{6}$")

    def test_eski_tek_gecmis_ilk_sohbet_olarak_tasinir(self):
        eski = u.gecmis_dosyasi(str(self.kok))
        eski.parent.mkdir(parents=True)
        eski.write_text(json.dumps([{"tur": "kullanici", "metin": "eski   sorum\nikinci satir"}, {"tur": "tur_bitti"}]), encoding="utf-8")
        self.ac()
        self.assertFalse(eski.exists())
        self.assertEqual([s["baslik"] for s in self.liste()], ["eski sorum ikinci satir"])
        self.assertEqual(self.uyg.gecmis[0], {"tur": "kullanici", "metin": "eski   sorum\nikinci satir"})

    def test_baslik_ilk_mesajdan_hemen(self):
        self.ac()
        self.uyg.panel_mesaji({"tur": "mesaj", "metin": "x" * 100})
        self.assertEqual(self.liste()[0]["baslik"], "x" * 59 + "…")
        self.assertIn("sohbetler", [o["tur"] for o in self.gelenler()], "liste panelde hemen tazelenir")

    def test_yeni_sohbet_eskisini_silmez_ve_gecis(self):
        self.ac()
        self.konus("birinci")
        ilk = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "yeni"})
        ikinci = self.uyg.sohbet
        self.assertNotEqual(ilk, ikinci)
        self.assertEqual(self.uyg.gecmis, [])
        self.assertEqual({s["id"] for s in self.liste()}, {ilk, ikinci})
        self.konus("ikinci")
        self.gelenler()
        self.uyg.panel_mesaji({"tur": "sohbet_ac", "id": ilk})
        self.assertEqual(self.uyg.sohbet, ilk)
        self.assertEqual(self.uyg.gecmis[0], {"tur": "kullanici", "metin": "birinci"})
        gelen = self.gelenler()
        self.assertEqual(gelen[0], {"tur": "temizle"})
        self.assertEqual(gelen[1]["aktif"], ilk)
        self.assertIn({"tur": "kullanici", "metin": "birinci"}, gelen, "panel o sohbeti bastan cizer")
        self.assertEqual(self.liste()[0]["id"], ikinci, "en son guncellenen ustte")

    def test_bos_sohbetten_yeni_acilmaz_ayrilinca_atilir(self):
        self.ac()
        self.konus("dolu")
        dolu = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "yeni"})
        bos = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "yeni"})
        self.assertEqual(self.uyg.sohbet, bos, "ikinci bos sohbet acilmaz")
        self.assertEqual(len(self.liste()), 2)
        self.uyg.panel_mesaji({"tur": "sohbet_ac", "id": dolu})
        self.assertEqual([s["id"] for s in self.liste()], [dolu], "bos sohbetten ayrilinca atilir")

    def test_ajan_sohbet_kimligiyle_baslar(self):
        self.ac()
        self.konus("x")
        patch.stopall()
        with patch.object(u.subprocess, "Popen") as ac, patch.object(u.threading, "Thread"):
            self.assertTrue(self.uyg.ajan_baslat())
        arg = ac.call_args[0][0]
        self.assertEqual(arg[arg.index("--sohbet-id") + 1], self.uyg.sohbet)
        self.assertIn("--sohbet-yukle", arg)

    def test_mesgulken_sohbet_degismez(self):
        self.ac()
        self.konus("bir")
        ilk = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "yeni"})
        self.uyg.mesgul = True
        self.uyg.panel_mesaji({"tur": "sohbet_ac", "id": ilk})
        self.assertNotEqual(self.uyg.sohbet, ilk)
        self.assertEqual(self.gelenler()[-1]["tur"], "uyari")
        self.uyg.panel_mesaji({"tur": "sohbet_ac", "id": "olmayan"})
        self.uyg.panel_mesaji({"tur": "sohbet_ac", "id": "../../x"})

    def test_yeniden_adlandirma(self):
        self.ac()
        self.konus("otomatik baslik")
        sid = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "sohbet_adlandir", "id": sid, "baslik": "  Benim   adim  "})
        self.assertEqual(self.liste()[0]["baslik"], "Benim adim")
        self.konus("sonraki mesaj baslik degistirmez", nokta="2" * 40)
        self.assertEqual(self.liste()[0]["baslik"], "Benim adim", "elle verilen ad korunur")
        self.uyg.panel_mesaji({"tur": "sohbet_adlandir", "id": sid, "baslik": "   "})
        self.uyg.panel_mesaji({"tur": "sohbet_adlandir", "id": sid, "baslik": "y" * 200})
        self.assertEqual(len(self.liste()[0]["baslik"]), 80)
        self.uyg.panel_mesaji({"tur": "sohbet_adlandir", "id": sid, "baslik": 5})

    def test_silme_panel_gecmisini_ve_ajan_hafizasini_siler(self):
        self.ac()
        self.konus("silinecek")
        silinecek = self.uyg.sohbet
        hafiza = a.sohbet_yolu(self.kok, silinecek)
        hafiza.parent.mkdir(parents=True, exist_ok=True)
        hafiza.write_text("{}", encoding="utf-8")
        self.uyg.panel_mesaji({"tur": "yeni"})
        self.konus("kalan", nokta="2" * 40)
        kalan = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "sohbet_sil", "id": silinecek})
        self.assertEqual([s["id"] for s in self.liste()], [kalan])
        self.assertFalse(u.sohbet_dosyasi(str(self.kok), silinecek).exists())
        self.assertFalse(hafiza.exists(), "ajanin o sohbetteki hafizasi da silinir")
        self.assertEqual(self.uyg.sohbet, kalan, "etkin sohbet degismez")

    def test_etkin_sohbet_silinince_en_yeniye_gecilir_son_sohbet_silinince_bos_acilir(self):
        self.ac()
        self.konus("eski")
        eski = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "yeni"})
        self.konus("yeni", nokta="2" * 40)
        etkin = self.uyg.sohbet
        self.uyg.panel_mesaji({"tur": "sohbet_sil", "id": etkin})
        self.assertEqual(self.uyg.sohbet, eski)
        self.assertEqual(self.uyg.gecmis[0]["metin"], "eski")
        self.uyg.panel_mesaji({"tur": "sohbet_sil", "id": eski})
        self.assertEqual(len(self.liste()), 1)
        self.assertNotIn(self.uyg.sohbet, (eski, etkin))
        self.assertEqual(self.uyg.gecmis, [])

    def test_calisirken_etkin_sohbet_silinmez(self):
        self.ac()
        self.konus("x")
        self.uyg.mesgul = True
        self.uyg.panel_mesaji({"tur": "sohbet_sil", "id": self.uyg.sohbet})
        self.assertEqual(len(self.liste()), 1)

    def test_kalicilik_uygulama_yeniden_acilinca(self):
        self.ac()
        self.konus("bir")
        self.uyg.panel_mesaji({"tur": "yeni"})
        self.konus("iki", nokta="2" * 40)
        ikinci = self.uyg.sohbet
        yeni = u.Uygulama()
        yeni.klasor_ac(str(self.kok), yayinla=False)
        self.assertEqual(yeni.sohbet, ikinci, "en son etkin sohbet acilir")
        self.assertEqual(len(yeni.sohbetler_olayi()["liste"]), 2)
        self.assertEqual(yeni.gecmis[-1]["tur"], "ayrac", "onceki oturum ayraci")

    def test_acilista_sohbet_listesi_gonderilir(self):
        self.ac()
        q = queue.Queue()
        self.uyg.panel_mesaji({"tur": "acildi", "_kuyruk": q})
        turler = [q.get_nowait()["tur"] for _ in range(q.qsize())]
        self.assertIn("sohbetler", turler)

    def test_kapatilan_surecin_gec_olaylari_atilir(self):
        self.ac()
        eski = MagicMock()
        eski.stdout = [json.dumps({"tur": "icerik", "metin": "eski sohbetten gec gelen"}).encode() + b"\n"]
        eski.wait.return_value = 0
        self.uyg.surec = None  # eski sohbetin sureci kapatildi
        self.uyg._oku(eski)
        self.assertEqual(self.uyg.gecmis, [])
        yeni = MagicMock()
        yeni.stdout = [json.dumps({"tur": "icerik", "metin": "guncel"}).encode() + b"\n"]
        yeni.wait.return_value = 0
        self.uyg.surec = yeni
        self.uyg._oku(yeni)
        self.assertEqual(self.uyg.gecmis[0], {"tur": "icerik", "metin": "guncel"})

    def test_yeniden_dene_noktaya_donup_ayni_mesaji_gonderir(self):
        self.ac()
        self.konus("ilk", nokta="1" * 40)
        self.konus("tekrar sorulacak", nokta="2" * 40)
        self.ajana.reset_mock()
        self.uyg.panel_mesaji({"tur": "yeniden_dene", "nokta": "2" * 40})
        self.ajana.assert_called_once_with({"tur": "noktaya_don", "nokta": "2" * 40})
        self.uyg.ajan_olayi({"tur": "noktaya_donuldu", "nokta": "2" * 40, "guvenlik": "9" * 40, "dosyalar": []})
        self.assertEqual(self.ajana.call_args[0][0], {"tur": "mesaj", "metin": "tekrar sorulacak", "baglam": None})
        turler = [o["tur"] for o in self.uyg.gecmis]
        self.assertEqual(turler[-1], "kullanici", "ayni mesaj yeniden; eski yanit silindi")
        self.assertNotIn("uyari", turler, "yeniden denemede geri donus uyarisi yazilmaz")
        self.assertEqual([o["metin"] for o in self.uyg.gecmis if o["tur"] == "kullanici"], ["ilk", "tekrar sorulacak"])
        self.assertIsNone(self.uyg.yeniden_nokta)

    def test_yeniden_dene_basarisizsa_bekleyen_temizlenir(self):
        self.ac()
        self.konus("x")
        self.uyg.panel_mesaji({"tur": "yeniden_dene", "nokta": "1" * 40})
        self.uyg.ajan_olayi({"tur": "noktaya_donulemedi", "nokta": "1" * 40})
        self.assertIsNone(self.uyg.yeniden_nokta)
        self.ajana.reset_mock()
        self.uyg.mesgul = True
        self.uyg.panel_mesaji({"tur": "yeniden_dene", "nokta": "1" * 40})
        self.ajana.assert_not_called()
        self.uyg.mesgul = False
        self.uyg.panel_mesaji({"tur": "yeniden_dene", "nokta": "bozuk"})
        self.ajana.assert_not_called()


if __name__ == "__main__":
    unittest.main()
