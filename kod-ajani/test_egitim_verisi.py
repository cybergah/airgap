"""Adim 4: egitim verisi disa aktarimi (egitim_verisi.py), gizlilik filtresi, CLI ve masaustu baglantisi."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import ajan as a
import egitim_verisi as e
from test_yedek_model import Arayuz, arac, metin

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402


def kullanici(icerik):
    return {"role": "user", "content": icerik}


def cagri(ad="read_file", **arg):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": ad, "arguments": arg or {"path": "a.py"}}}]}


def sonuc(icerik="1\tx = 1", ad="read_file"):
    return {"role": "tool", "content": icerik, "tool_name": ad}


def cevap(icerik="a.py'deki hatayi duzelttim; testler geciyor."):
    return {"role": "assistant", "content": icerik}


def iyi_tur(istek="a.py'deki hatayi duzelt"):
    return [kullanici(istek), cagri(path="a.py"), sonuc(),
            cagri("edit_file", path="a.py", old_text="x = 1", new_text="x = 2"), sonuc("a.py duzenlendi", "edit_file"),
            cagri("run_command", command="python -m pytest"), sonuc("1 passed\n[cikis kodu: 0]", "run_command"),
            cevap()]


class TurSecimiTesti(unittest.TestCase):
    def test_basarili_tur_secilir(self):
        self.assertIsNone(e.tur_incele(iyi_tur()))

    def test_eleme_nedenleri(self):
        durumlar = {
            "arac_yok": [kullanici("merhaba"), cevap("Merhaba!")],
            "yarim": iyi_tur()[:-1],
            "reddedildi": [kullanici("x"), cagri("write_file", path="a.py", content="y"),
                           sonuc(a.REDDEDILDI, "write_file"), cevap("Tamam, yazmadim.")],
            "durduruldu": [kullanici("x"), cagri("run_command", command="sleep 99"),
                           sonuc("Durduruldu", "run_command"), cevap("Durdu.")],
            "hata_ile_bitti": [kullanici("x"), cagri(path="yok.py"), sonuc("HATA: dosya yok"), cevap("Dosya yok.")],
            "ajan_notu": [kullanici("x"), cagri(), sonuc(), cevap("kod: ```x```"), kullanici(a.KOD_UYGULANMADI_NOTU),
                          cagri("edit_file", path="a.py", old_text="a", new_text="b"), sonuc("ok", "edit_file"), cevap()],
            "sikistirilmis": [kullanici("x"), cagri(), sonuc(a.SIKISTIRMA_ISARETI + "read_file(path=a.py) output...]"), cevap()],
        }
        for neden, tur in durumlar.items():
            with self.subTest(neden=neden):
                self.assertEqual(e.tur_incele(tur), neden)
        kisa = [kullanici("x"), cagri("write_file", path="a.py", content="abc ...[kisaltildi]"), sonuc("ok", "write_file"), cevap()]
        self.assertEqual(e.tur_incele(kisa), "sikistirilmis", "kisaltilmis arguman")

    def test_hata_ortada_kaldiysa_tur_gecerli(self):
        tur = [kullanici("x"), cagri(path="yok.py"), sonuc("HATA: dosya yok"), cagri(path="a.py"), sonuc(), cevap()]
        self.assertIsNone(e.tur_incele(tur), "hatadan kurtulmak da ogretici")

    def test_gecersiz_cagrilar(self):
        bozuklar = [
            [kullanici("x"), cagri("sil_hepsini", path="."), sonuc(ad="sil_hepsini"), cevap()],  # bilinmeyen arac
            [kullanici("x"), cagri("edit_file", path="a.py"), sonuc(ad="edit_file"), cevap()],  # zorunlu arguman eksik
            [kullanici("x"), cagri(path="a.py", renk="mavi"), sonuc(), cevap()],  # semada olmayan arguman
            [kullanici("x"), cagri(path=5), sonuc(), cevap()],  # yanlis tur
            [kullanici("x"), cagri(path="a.py"), cevap()],  # sonuc yok
            [kullanici("x"), cagri(path="a.py"), sonuc(ad="list_files"), cevap()],  # sonuc baska araca ait
            [kullanici("x"), sonuc(), cevap()],  # cagrisiz sonuc
            [kullanici("x"), {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file", "arguments": "{bozuk"}}]},
             sonuc(), cevap()],
        ]
        for i, tur in enumerate(bozuklar):
            with self.subTest(i=i):
                self.assertEqual(e.tur_incele(tur), "gecersiz_cagri")

    def test_json_dize_argumanlar_kabul(self):
        tur = [kullanici("x"), {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "read_file", "arguments": '{"path": "a.py"}'}}]}, sonuc(), cevap()]
        self.assertIsNone(e.tur_incele(tur))

    def test_read_file_takma_adlari_semaya_cevrilir(self):
        tur = [kullanici("x"), cagri(path="a.py", line_start=10, line_end=19), sonuc(), cevap()]
        self.assertIsNone(e.tur_incele(tur))
        kayit = e.tur_kaydi(tur, e.Maskeleyici(kullanici=""), "s", None)
        self.assertEqual(kayit["messages"][2]["tool_calls"][0]["function"]["arguments"], {"path": "a.py", "offset": 10, "limit": 10})
        self.assertEqual(e._read_file_semaya({"path": "a", "line": 5}), {"path": "a", "offset": 5})

    def test_turlara_ayirma(self):
        mesajlar = [*iyi_tur("bir"), kullanici("[Note: the user restored a.py to an earlier state. Read it again before relying on it.]"),
                    kullanici("iki"), cagri(), sonuc(), kullanici(a.BUTCE_NOTU.format(kullanilan=5, toplam=8)), cevap()]
        turlar = e.turlara_ayir(mesajlar)
        self.assertEqual([t[0]["content"] for t in turlar], ["bir", "iki"])
        self.assertEqual(turlar[0][-1], cevap(), "turlar arasi not atilir")
        self.assertEqual(e.tur_incele(turlar[1]), "ajan_notu", "butce notu tur icinde kalir")

    def test_tum_ajan_notlari_taninir(self):
        for not_ in (a.YARIM_CAGRI_NOTU, a.UZUN_DUSUNME_NOTU, a.TEKRAR_NOTU, a.HATA_TEKRAR_NOTU, a.BOZUK_CAGRI_NOTU,
                     a.BOS_YANIT_NOTU, a.SON_ADIMLAR_NOTU.format(kalan=3), "[Automatic check] You said you were done"):
            with self.subTest(not_=not_[:30]):
                self.assertTrue(e._ajan_notu(not_))
        self.assertFalse(e._ajan_notu("Bu dosyadaki hatayi duzelt"))


class KayitBicimiTesti(unittest.TestCase):
    def test_standart_sohbet_bicimi(self):
        tur = iyi_tur()
        tur[1] = {**tur[1], "content": "<think>plan</think>Okuyorum.", "thinking": "gizli dusunce"}
        kayit = e.tur_kaydi(tur, e.Maskeleyici(kullanici=""), e.sade_sistem_istemi(), a.ollama_araclari())
        m = kayit["messages"]
        self.assertEqual([x["role"] for x in m], ["system", "user", "assistant", "tool", "assistant", "tool", "assistant", "tool", "assistant"])
        self.assertEqual(m[2]["content"], "Okuyorum.", "dusunce etiketi temizlenir")
        self.assertNotIn("thinking", m[2])
        self.assertEqual(m[2]["tool_calls"], [{"type": "function", "function": {"name": "read_file", "arguments": {"path": "a.py"}}}])
        self.assertEqual((m[3]["name"], m[3]["content"]), ("read_file", "1\tx = 1"))
        self.assertNotIn("tool_calls", m[-1])
        self.assertEqual([t["function"]["name"] for t in kayit["tools"]], [t["function"]["name"] for t in a.ollama_araclari()])
        self.assertNotIn("tools", e.tur_kaydi(tur, e.Maskeleyici(kullanici=""), "s", None))
        json.dumps(kayit)  # serilestirilebilir

    def test_sistem_istemi_sadelestirilir(self):
        s = e.sade_sistem_istemi()
        self.assertTrue(s.startswith("You are a coding agent"))
        for olmayan in ("Project root:", "Operating system:", "{", a.ON_DOLDURMA_KURALI.strip()[:40] or "\x00"):
            self.assertNotIn(olmayan, s)
        self.assertNotIn("\n\n\n", s)
        self.assertLess(len(s), len(a.SISTEM_ISTEMI))


class MaskelemeTesti(unittest.TestCase):
    def m(self, metin, **k):
        k.setdefault("kullanici", "delil")
        return e.Maskeleyici(**k).metin(metin)

    def test_ev_klasoru_yollari(self):
        for girdi, beklenen in (
                (r"File C:\Users\delil\proje\a.py, line 3", r"File C:\Users\user\proje\a.py, line 3"),
                ("C:/Users/Delil/AppData/x", "C:/Users/user/AppData/x"),
                (r'{"path": "C:\\Users\\delil\\x.py"}', r'{"path": "C:\\Users\\user\\x.py"}'),
                ("cd /home/ayse/kod && ls", "cd /home/user/kod && ls"),
                ("/Users/mehmet/Desktop", "/Users/user/Desktop"),
                (r"C:\Users\Public\x", r"C:\Users\Public\x")):
            with self.subTest(girdi=girdi):
                self.assertEqual(self.m(girdi, kullanici=""), beklenen)

    def test_proje_koku(self):
        kok = r"D:\isler\GizliMusteri\proje"
        mk = e.Maskeleyici([kok], kullanici="")
        self.assertEqual(mk.metin(r"Traceback: d:\isler\gizlimusteri\proje\src\a.py"), r"Traceback: C:\project\src\a.py")
        self.assertEqual(mk.metin("D:/isler/GizliMusteri/proje/a.py"), r"C:\project/a.py")
        self.assertEqual(mk.metin(r"D:\isler\GizliMusteri\proje2\a.py"), r"D:\isler\GizliMusteri\proje2\a.py", "baska klasor")
        self.assertEqual(e.Maskeleyici(["/srv/musteri/app"], kullanici="").metin("cd /srv/musteri/app/x"), "cd /project/x")
        self.assertEqual(mk.sayac, 2)

    def test_ev_icindeki_proje_kok_olarak_maskelenir(self):
        self.assertEqual(self.m(r"C:\Users\delil\Cybergah\airgap\x.py", proje_kokleri=[r"C:\Users\delil\Cybergah\airgap"]),
                         r"C:\project\x.py")

    def test_kullanici_adi_ve_eposta(self):
        self.assertEqual(self.m("Author: delil <delil.k@ornek.com.tr>"), "Author: user <user@example.com>")
        self.assertEqual(self.m("modeli delillendir"), "modeli delillendir", "kelime icinde degil")
        self.assertEqual(e.Maskeleyici(kullanici="ab").metin("ab cd"), "ab cd", "cok kisa ad maskelenmez")

    def test_gizli_bilgi_desenleri(self):
        # Sahte anahtarlar calisma aninda birlestirilir: kaynakta duz metin olarak durmazlar, boylece GitHub'in
        # gizli bilgi taramasi (push protection) test verisini gercek sir sanip push'u engellemez.
        harf = "abcdefghijklmnopqrstuvwxyz"
        ornekler = {
            "OPENAI_API_KEY=" + "sk-" + "proj-" + harf[:16] + "1234": "sk-proj",
            "export GITHUB_TOKEN=" + "ghp" + "_" + harf + "0123": "ghp_",
            "3\tDB_PASSWORD=cokgizli123": "cokgizli",
            "aws_key = '" + "AK" + "IA" + harf[:16].upper() + "'": "AKIA",
            '{"api_key": "abcd1234efgh"}': "abcd1234",
            "password = \"hunter22\"": "hunter22",
            "Authorization: Bearer " + harf: "abcdefghijklmnop",
            "token " + ".".join(["ey" + "J" + harf[:12], "ey" + "J" + harf[12:24], harf[:16]]): "eyJ",
            "postgres://admin:S3cretPass@db:5432/x": "S3cretPass",
            "AI" + "za" + "Sy" + "A1234567890" + harf[:22]: "AIza",
            "hf" + "_" + harf + harf[:8].upper(): "hf_",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nabc\n-----END RSA PRIVATE KEY-----": "MIIEow",
        }
        for girdi, sizan in ornekler.items():
            with self.subTest(girdi=girdi[:30]):
                cikti = self.m(girdi)
                self.assertNotIn(sizan, cikti)
                self.assertIn(e.MASKE, cikti)

    def test_kod_bozulmaz(self):
        for kod in ("password = input('Parola: ')", "api_key = os.environ['API_KEY']", "def get_token(self):",
                    "TOKEN_URL = $env:URL", "if not token:\n    raise ValueError", "API_KEY=\n"):
            with self.subTest(kod=kod):
                self.assertEqual(self.m(kod), kod)

    def test_argumanlar_ozyinelemeli(self):
        mk = e.Maskeleyici(kullanici="delil")
        self.assertEqual(mk.deger({"command": "type C:\\Users\\delil\\.env", "n": 3, "l": ["delil", None]}),
                         {"command": "type C:\\Users\\user\\.env", "n": 3, "l": ["user", None]})


class DisaAktarmaTesti(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        self.g = g
        self.taban = g / "veri" / "kod-ajani"
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(g / "veri"), "KOD_AJANI_MASAUSTU_VERI": str(g / "masaustu"),
                                        "AIRGAP_LANG": "tr"})
        ortam.start()
        self.addCleanup(ortam.stop)

    def yaz(self, goreli, mesajlar):
        f = self.taban / "sohbetler" / goreli
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"surum": 1, "mesajlar": mesajlar, "turlar": {}}), encoding="utf-8")

    def satirlar(self, yol):
        return [json.loads(s) for s in Path(yol).read_text(encoding="utf-8").splitlines()]

    def test_uctan_uca(self):
        proje = self.g / "Musteri Projesi"
        proje.mkdir()
        kimlik = e.proje_kimligi(proje)
        yollu = iyi_tur("hatayi duzelt")
        yollu[2] = sonuc(f"1\t# {proje}\\a.py")
        self.yaz(f"{kimlik}/s1.json", [*yollu, kullanici("merhaba"), cevap("Merhaba!")])  # masaustu
        self.yaz("eklenti.json", [*iyi_tur("hatayi duzelt"), *iyi_tur("baska is")])  # eklenti; ilk tur tekrar
        (self.taban / "sohbetler" / "bozuk.json").write_text("{bozuk", encoding="utf-8")
        cikti = self.g / "cikti" / "egitim.jsonl"
        ozet = e.disa_aktar(cikti, proje_kokleri=[str(proje)], kullanici="")
        self.assertEqual((ozet["dosya"], ozet["tur"], ozet["aktarilan"]), (2, 4, 3))
        self.assertEqual(ozet["elenen"], {"arac_yok": 1}, "ayni tur iki kez yazilmaz ama ilk kayit sayilir")
        satirlar = self.satirlar(cikti)
        self.assertEqual(len(satirlar), 3)
        self.assertTrue(all(s["messages"][0]["role"] == "system" and "tools" in s for s in satirlar))
        tum = json.dumps(satirlar, ensure_ascii=False)
        self.assertNotIn("Musteri Projesi", tum)
        self.assertIn("C:\\\\project\\\\a.py" if os.name == "nt" else "/project", tum)
        self.assertGreaterEqual(ozet["maskelenen"], 1)
        self.assertFalse((cikti.parent / "egitim.jsonl.tmp").exists())

    def test_tekrar_satiri(self):
        self.yaz("a.json", [*iyi_tur(), *iyi_tur()])
        ozet = e.disa_aktar(self.g / "c.jsonl", kullanici="")
        self.assertEqual((ozet["aktarilan"], ozet["elenen"]), (1, {"tekrar": 1}))

    def test_masaustu_klasorleri_kendiliginden_maskelenir(self):
        proje = self.g / "OzelProje"
        proje.mkdir()
        (self.g / "masaustu").mkdir()
        (self.g / "masaustu" / "ayarlar.json").write_text(json.dumps({"son_klasorler": [str(proje)]}), encoding="utf-8")
        tur = iyi_tur()
        tur[2] = sonuc(f"{proje}")
        self.yaz("x.json", tur)
        e.disa_aktar(self.g / "c.jsonl", kullanici="")
        self.assertNotIn("OzelProje", (self.g / "c.jsonl").read_text(encoding="utf-8"))

    def test_sohbet_yoksa_bos_dosya(self):
        ozet = e.disa_aktar(self.g / "bos.jsonl")
        self.assertEqual((ozet["dosya"], ozet["aktarilan"]), (0, 0))
        self.assertEqual((self.g / "bos.jsonl").read_text(encoding="utf-8"), "")
        self.assertIn("0 tur", e.ozet_metni(ozet))

    def test_gercek_ajan_kaydi_aktarilir(self):
        """Ajanin kendi sohbet_kaydet ciktisi: bicim degisirse bu test yakalar."""
        proje = self.g / "p"
        proje.mkdir()
        (proje / "a.py").write_text("x = 1\n", encoding="utf-8")
        j = a.Ajan(proje, "model", arayuz=Arayuz(), harita_butce=0)
        j.dusun = False
        j.sohbet_id = "s" + "0" * 15
        cevaplar = iter([arac(), metin("Proje tek dosya: a.py.")])

        def akis(model, mesajlar, baglam, dusun=False, araclar=True):
            yield from next(cevaplar)
        with patch.object(a, "model_akisi", akis), patch.object(a, "model_yetenekleri", lambda m: ["tools"]):
            self.assertTrue(j.tur("projede hangi dosyalar var?"))
        j.sohbet_kaydet()
        ozet = e.disa_aktar(self.g / "c.jsonl", proje_kokleri=[str(proje)], kullanici="")
        self.assertEqual(ozet["aktarilan"], 1, ozet)
        m = self.satirlar(self.g / "c.jsonl")[0]["messages"]
        self.assertEqual([x["role"] for x in m], ["system", "user", "assistant", "tool", "assistant"])
        self.assertEqual(m[2]["tool_calls"][0]["function"]["name"], "list_files")
        self.assertIn("a.py", m[3]["content"])


class KomutSatiriTesti(DisaAktarmaTesti):
    def test_egitim_verisi_modulu(self):
        self.yaz("a.json", iyi_tur())
        cikti = io.StringIO()
        with redirect_stdout(cikti):
            self.assertEqual(e.main([str(self.g / "c.jsonl"), "--araclarsiz", "--proje", str(self.g)]), 0)
        self.assertIn("1 tur dışa aktarıldı", cikti.getvalue())
        self.assertNotIn("tools", self.satirlar(self.g / "c.jsonl")[0])

    def test_ajan_bayragi(self):
        self.yaz("a.json", iyi_tur())
        ham = io.BytesIO()
        cikti = io.TextIOWrapper(ham, encoding="utf-8")  # main() akislari yeniden yapilandirir
        with patch.object(sys, "argv", ["ajan.py", "--egitim-verisi", str(self.g / "c.jsonl")]),                 patch.object(sys, "stdout", cikti), patch.object(sys, "stderr", io.TextIOWrapper(io.BytesIO())),                 patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO())):
            self.assertEqual(a.main(), 0)
            cikti.flush()
        self.assertEqual(len(self.satirlar(self.g / "c.jsonl")), 1)
        self.assertIn("1 tur", ham.getvalue().decode("utf-8"))

    def test_varsayilan_dosya_adi(self):
        self.assertRegex(e.varsayilan_ad(), r"^airgap-egitim-\d{8}-\d{4}\.jsonl$")


class MasaustuAktarimTesti(DisaAktarmaTesti):
    def kur(self):
        uyg = u.Uygulama()
        olaylar = []
        uyg.yayinla = lambda o, kaydet=True: olaylar.append(o)

        class Esli:  # is parcacigini hemen calistir
            def __init__(self, target, daemon=None):
                self.target = target

            def start(self):
                self.target()
        return uyg, olaylar, patch.object(u.threading, "Thread", Esli)

    def test_secilen_dosyaya_aktarir_ve_bildirir(self):
        self.yaz("a.json", iyi_tur())
        uyg, olaylar, esli = self.kur()
        with esli:
            uyg.egitim_verisi_aktar(str(self.g / "c.jsonl"))
        self.assertEqual([o["durum"] for o in olaylar], ["calisiyor", "bitti"])
        self.assertEqual(olaylar[-1]["aktarilan"], 1)
        self.assertIn("c.jsonl", olaylar[-1]["metin"])
        self.assertTrue((self.g / "c.jsonl").exists())

    def test_iptal_ve_hata(self):
        uyg, olaylar, esli = self.kur()
        with esli:
            uyg.egitim_verisi_aktar("")  # kaydetme penceresi kapatildi
            with patch.object(e, "disa_aktar", side_effect=OSError("disk dolu")):
                uyg.egitim_verisi_aktar(str(self.g / "c.jsonl"))
        self.assertEqual([o["durum"] for o in olaylar], ["iptal", "calisiyor", "hata"])
        self.assertIn("disk dolu", olaylar[-1]["metin"])

    def test_panel_mesaji_kaydetme_penceresini_acar(self):
        uyg = u.Uygulama()
        with patch.object(uyg, "egitim_verisi_aktar") as aktar:
            uyg.panel_mesaji({"tur": "egitim_aktar"})
        aktar.assert_called_once_with()

    def test_exe_modulu_icerir(self):
        kaynak = (Path(u.__file__).parent / "paketle_exe.py").read_text(encoding="utf-8")
        self.assertIn('"--hidden-import", "egitim_verisi"', kaynak)


if __name__ == "__main__":
    unittest.main()
