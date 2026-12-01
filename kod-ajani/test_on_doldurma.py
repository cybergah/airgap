"""Tekrar cezasi (presence_penalty) ve on doldurma tedbiri (sistem istemi kurali).

On doldurmanin /api/chat'e assistant mesaji olarak eklenmesi olculup reddedildi (ajan.ON_DOLDURMA_KURALI yorumuna
bakin); bu testler tedbirin istem kurali olarak uygulandigini ve model istegine prefill eklenmedigini dogrular.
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

sys.path.insert(0, str(Path(__file__).resolve().parent / "masaustu"))
import uygulama as u  # noqa: E402


class SahteYanit(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *x):
        return False


def istegi_yakala(parcalar):
    """model_akisi'nin Ollama'ya gonderdigi govdeleri toplayan sahte urlopen."""
    govdeler = []

    def ac(istek, timeout=None):
        govdeler.append(json.loads(istek.data))
        return SahteYanit(b"".join(json.dumps(p).encode() + b"\n" for p in parcalar))
    return govdeler, ac


class TekrarCezasiTesti(unittest.TestCase):
    def test_qwen36_ailesi_presence_penalty_08(self):
        for model in ("qwen3.6:35b-a3b", "qwen3.6-yerel:35b", "Qwen3.6:latest"):
            with self.subTest(model=model):
                self.assertEqual(a.ornekleme_ayarlari(model)["presence_penalty"], 0.8)

    def test_diger_modellere_eklenmez(self):
        for model in ("gpt-oss:20b", "qwen2.5:14b", "devstral-small-2:24b"):
            with self.subTest(model=model):
                self.assertNotIn("presence_penalty", a.ornekleme_ayarlari(model))

    def test_ortam_degiskeniyle_kapatilinca_eklenmez(self):
        with patch.object(a, "MODELE_GORE_ORNEKLE", False):
            self.assertNotIn("presence_penalty", a.ornekleme_ayarlari("qwen3.6:35b-a3b"))

    def test_ollama_istegindeki_seceneklere_girer(self):
        govdeler, ac = istegi_yakala([{"message": {"content": "tamam"}, "done": True}])
        with patch.object(a.urllib.request, "urlopen", ac):
            list(a.model_akisi("qwen3.6:35b-a3b", [{"role": "user", "content": "x"}], 32768, dusun=True))
        secenek = govdeler[0]["options"]
        self.assertEqual(secenek["presence_penalty"], 0.8)
        self.assertEqual(secenek["num_ctx"], 32768)

    def test_ham_yolda_da_gecerli(self):
        govdeler, ac = istegi_yakala([{"response": "tamam", "done": True}])
        with patch.object(a.urllib.request, "urlopen", ac):
            list(a.model_akisi_ham("qwen3.6:35b-a3b", [{"role": "user", "content": "x"}], 32768))
        self.assertEqual(govdeler[0]["options"]["presence_penalty"], 0.8)

    def test_ornek_ayarlar_paylasilmaz(self):
        """Donen sozluk degistirilse de sabit tablo bozulmaz."""
        a.ornekleme_ayarlari("qwen3.6:35b-a3b")["presence_penalty"] = 5
        self.assertEqual(a.MODEL_ORNEKLEME["qwen3.6"]["presence_penalty"], 0.8)


class OnDoldurmaKuraliTesti(unittest.TestCase):
    def setUp(self):
        self.g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.g, ignore_errors=True)
        p = patch.dict(os.environ, {"KOD_AJANI_VERI": str(self.g / "veri")})
        p.start()
        self.addCleanup(p.stop)
        self.proje = self.g / "proje"
        self.proje.mkdir()

    def ajan(self, **k):
        return a.Ajan(self.proje, "qwen3.6:35b-a3b", arayuz=a.TerminalArayuz(), **k)

    def test_varsayilan_acik_kural_sistem_isteminde(self):
        ajan = self.ajan()
        self.assertTrue(ajan.on_doldurma)
        sistem = ajan.mesajlar[0]["content"]
        self.assertIn("Think briefly and decisively", sistem)
        self.assertTrue(sistem.endswith(a.ON_DOLDURMA_KURALI.strip()) or a.ON_DOLDURMA_KURALI in sistem)

    def test_kapali_iken_kural_yok_istem_eskisiyle_ayni(self):
        kapali = self.ajan(on_doldurma=False).mesajlar[0]["content"]
        acik = self.ajan().mesajlar[0]["content"]
        self.assertNotIn("Think briefly", kapali)
        self.assertEqual(acik.replace(a.ON_DOLDURMA_KURALI, ""), kapali, "tek fark kural satiri")

    def test_kural_kurallar_listesinde_proje_notlarindan_once(self):
        (self.proje / "AGENTS.md").write_text("Run pytest.\n", encoding="utf-8")
        sistem = self.ajan().mesajlar[0]["content"]
        kural = sistem.index("Think briefly")
        self.assertGreater(kural, sistem.index("Always reply to the user in the language"))
        self.assertLess(kural, sistem.index("Run pytest."))

    def test_yeni_sohbette_ve_her_turda_korunur(self):
        ajan = self.ajan()
        ajan.sifirla()
        self.assertIn(a.ON_DOLDURMA_KURALI, ajan.sistem_temel, "harita eklenirken temel istem kullanilir")

    def test_model_istegine_prefill_eklenmez(self):
        """Olculdu: /api/chat'te assistant prefill'i dusunmeyi kapatip </think> sizdirdi; istek kullanici mesajiyla biter."""
        ajan = self.ajan()
        ajan.dusun = True
        govdeler, ac = istegi_yakala([{"message": {"content": "", "tool_calls": []}, "done": True}])
        ajan.mesajlar.append({"role": "user", "content": "fix the bug"})
        with patch.object(a.urllib.request, "urlopen", ac):
            ajan._akisi_oku(ajan.model, True)
        mesajlar = govdeler[0]["messages"]
        self.assertEqual(mesajlar[-1]["role"], "user")
        self.assertFalse(any(m["role"] == "assistant" for m in mesajlar))
        self.assertNotIn("<think>", json.dumps(mesajlar))
        self.assertTrue(govdeler[0]["think"])
        self.assertIn("tools", govdeler[0], "araclar istekte kalir")

    def test_komut_satiri_bayragi(self):
        yakalanan = {}

        class SahteAjan:
            def __init__(self, *arg, **k):
                yakalanan["arg"] = arg

            def tur(self, istek):
                return True
        for bayrak, beklenen in (([], True), (["--on-doldurmasiz"], False)):
            with self.subTest(bayrak=bayrak), patch.object(a, "Ajan", SahteAjan), \
                    patch.object(sys, "argv", ["ajan.py", "--dizin", str(self.proje), "--gorev", "x", *bayrak]):
                self.assertEqual(a.main(), 0)
                self.assertIs(yakalanan["arg"][-1], beklenen)


class MasaustuOnDoldurmaTesti(unittest.TestCase):
    def setUp(self):
        g = tempfile.TemporaryDirectory()
        self.addCleanup(g.cleanup)
        self.g = Path(g.name)
        for ad, deger in (("VERI", self.g), ("AYAR_DOSYASI", self.g / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def argumanlar(self, **ayar):
        uyg = u.Uygulama()
        (self.g / "proje").mkdir(exist_ok=True)
        uyg.klasor = str(self.g / "proje")
        uyg.ayar = {**uyg.ayar, **ayar}
        with patch.object(u.subprocess, "Popen") as ac, patch.object(u.threading, "Thread"):
            self.assertTrue(uyg.ajan_baslat())
        return ac.call_args[0][0]

    def test_varsayilan_acik(self):
        self.assertIs(u.VARSAYILAN_AYAR["on_doldurma"], True)
        self.assertNotIn("--on-doldurmasiz", self.argumanlar())

    def test_kapatilinca_ajana_bayrak_gecer(self):
        self.assertIn("--on-doldurmasiz", self.argumanlar(on_doldurma=False))

    def test_eski_ayar_dosyasinda_acik_gelir(self):
        (self.g / "ayarlar.json").write_text('{"model": "qwen3:8b", "ayar_surumu": 2}', encoding="utf-8")
        self.assertIs(u.ayar_oku()["on_doldurma"], True)

    def test_panelden_kaydedilir_yanlis_tur_alinmaz(self):
        uyg = u.Uygulama()
        with patch.object(uyg, "ajan_kapat"), patch.object(uyg, "yayinla"):
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"on_doldurma": False}})
            self.assertIs(uyg.ayar["on_doldurma"], False)
            uyg.panel_mesaji({"tur": "ayar_kaydet", "ayar": {"on_doldurma": "evet"}})
            self.assertIs(uyg.ayar["on_doldurma"], False)
        self.assertIs(json.loads((self.g / "ayarlar.json").read_text(encoding="utf-8"))["on_doldurma"], False)


if __name__ == "__main__":
    unittest.main()
