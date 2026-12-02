"""pro-ajan-senkron: model adindan bagimsiz ornekleme, aktif ve temiz yedek devri, plan araci, durma korumasi,
buyuk dosya okuma ve yazma sonrasi dogrulama."""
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

from test_yedek_model import ANA, YEDEK, Arayuz, metin  # noqa: E402


def cagri(ad, **arg):
    return [{"message": {"content": "", "tool_calls": [{"function": {"name": ad, "arguments": arg}}]}, "done": True}]


class AjanTesti(unittest.TestCase):
    yedek = YEDEK

    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        ortam = patch.dict(os.environ, {"KOD_AJANI_VERI": str(g / "v")})
        ortam.start()
        self.addCleanup(ortam.stop)
        self.kok = g / "p"
        self.kok.mkdir()
        (self.kok / "a.py").write_bytes(b"x = 1\n")
        (self.kok / "b.py").write_bytes(b"y = 2\n")
        self.ajan = a.Ajan(self.kok, ANA, otomatik=True, arayuz=Arayuz(), yedek_model=self.yedek, harita_butce=0)
        self.ajan.dusun = False
        yetenek = patch.object(a, "model_yetenekleri", lambda m: ["tools"])
        yetenek.start()
        self.addCleanup(yetenek.stop)

    def akis(self, cevaplar: dict):
        siralar = {m: iter(c) for m, c in cevaplar.items()}
        self.cagrilar = []

        def model_akisi(model, mesajlar, baglam, dusun=False, araclar=True, **ek):
            self.cagrilar.append({"model": model, "mesajlar": json.loads(json.dumps(mesajlar)), "ek": ek})
            yield from next(siralar[model])
        return patch.object(a, "model_akisi", model_akisi)

    def modeller(self):
        return [c["model"] for c in self.cagrilar]

    def roller(self, mesajlar):
        return [(m["role"], m.get("tool_name") or (m.get("content") or "")[:40]) for m in mesajlar[1:]]


class OrneklemeTesti(AjanTesti):
    def test_ozel_deger_varsayilani_ezer_gecersiz_yok_sayilir(self):
        self.assertEqual(a.ornekleme_ayarlari("x", {"temperature": 0.1}), {"temperature": 0.1, "presence_penalty": 0.5})
        self.assertEqual(a.ornekleme_ayarlari("x", {"presence_penalty": 0, "temperature": 1}),
                         {"temperature": 1.0, "presence_penalty": 0.0})
        for bozuk in ({"temperature": 9}, {"temperature": "0.2"}, {"presence_penalty": -3}, {"temperature": True},
                      {"top_k": 5}, {"temperature": None}):
            with self.subTest(bozuk=bozuk):
                self.assertEqual(a.ornekleme_ayarlari("x", bozuk), {"temperature": 0.4, "presence_penalty": 0.5})

    def test_ajan_ozel_ornekleyi_her_cagriya_tasir(self):
        self.ajan.ornekleme = {"temperature": 0.2}
        with self.akis({ANA: [cagri("list_files"), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("isle"))
        self.assertEqual([c["ek"] for c in self.cagrilar], [{"ornekleme": {"temperature": 0.2}}] * 2)

    def test_varsayilanda_ek_arguman_gitmez(self):
        with self.akis({ANA: [cagri("list_files"), metin("Bitti.")]}):
            self.ajan.tur("isle")
        self.assertEqual([c["ek"] for c in self.cagrilar], [{}, {}])

    def test_komut_satiri_bayraklari(self):
        yakalanan = {}

        class SahteAjan:
            def __init__(self, *arg, **k):
                yakalanan.update(k)

            def tur(self, istek):
                return True
        with patch.object(a, "Ajan", SahteAjan), patch.object(
                sys, "argv", ["ajan.py", "--dizin", str(self.kok), "--gorev", "x", "--sicaklik", "0.7", "--tekrar-cezasi", "0"]):
            self.assertEqual(a.main(), 0)
        self.assertEqual(yakalanan["ornekleme"], {"temperature": 0.7, "presence_penalty": 0.0})

    def test_bos_bayrak_degeri_ajanda_yok_sayilir(self):
        k = a.Ajan(self.kok, ANA, arayuz=Arayuz(), ornekleme={"temperature": None, "presence_penalty": 0.9})
        self.assertEqual(k.ornekleme, {"presence_penalty": 0.9})

    def test_masaustu_varsayilani_ajanla_ayni(self):
        self.assertEqual((u.VARSAYILAN_AYAR["sicaklik"], u.VARSAYILAN_AYAR["tekrar_cezasi"]),
                         (a.VARSAYILAN_ORNEKLEME["temperature"], a.VARSAYILAN_ORNEKLEME["presence_penalty"]))
        self.assertEqual(u.ORNEKLEME_SINIRLARI["sicaklik"], a.ORNEKLEME_SINIRLARI["temperature"])
        self.assertEqual(u.ORNEKLEME_SINIRLARI["tekrar_cezasi"], a.ORNEKLEME_SINIRLARI["presence_penalty"])


class MasaustuOrneklemeTesti(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        self.g = g
        for ad, deger in (("VERI", g / "veri"), ("AYAR_DOSYASI", g / "veri" / "ayarlar.json")):
            p = patch.object(u, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        (g / "veri").mkdir()

    def yaz(self, **ayar):
        u.AYAR_DOSYASI.write_text(json.dumps({"ayar_surumu": u.VARSAYILAN_AYAR["ayar_surumu"], **ayar}), encoding="utf-8")

    def test_ayarlar_json_degeri_okunur(self):
        self.yaz(sicaklik=0.2, tekrar_cezasi=1)
        ayar = u.ayar_oku()
        self.assertEqual((ayar["sicaklik"], ayar["tekrar_cezasi"]), (0.2, 1.0))

    def test_bozuk_deger_varsayilana_doner(self):
        for sicaklik, ceza in (("sicak", 0.5), (5, 0.5), (0.4, -9), (True, None)):
            with self.subTest(sicaklik=sicaklik, ceza=ceza):
                self.yaz(sicaklik=sicaklik, tekrar_cezasi=ceza)
                ayar = u.ayar_oku()
                self.assertEqual((ayar["sicaklik"], ayar["tekrar_cezasi"]), (0.4, 0.5))

    def test_eski_dosyaya_yeni_alanlar_yazilir(self):
        u.AYAR_DOSYASI.write_text(json.dumps({"ayar_surumu": 3, "model": "m"}), encoding="utf-8")
        u.ayar_oku()
        kayit = json.loads(u.AYAR_DOSYASI.read_text(encoding="utf-8"))
        self.assertEqual((kayit["sicaklik"], kayit["tekrar_cezasi"], kayit["model"]), (0.4, 0.5, "m"))

    def test_ajan_bu_degerlerle_baslatilir(self):
        self.yaz(sicaklik=0.3, tekrar_cezasi=0.7)
        uyg = u.Uygulama()
        uyg.klasor = str(self.g)
        yakalanan = {}

        class SahteSurec:
            stdout = stderr = ()

            def __init__(self, arg, **k):
                yakalanan["arg"] = arg

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0
        with patch.object(u.subprocess, "Popen", SahteSurec):
            self.assertTrue(uyg.ajan_baslat())
        arg = yakalanan["arg"]
        self.assertEqual(arg[arg.index("--sicaklik") + 1], "0.3")
        self.assertEqual(arg[arg.index("--tekrar-cezasi") + 1], "0.7")


class DevirTesti(AjanTesti):
    def test_ayni_cagri_iki_kez_gelince_yedege_devredilir(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), cagri("read_file", path="a.py")],
                        YEDEK: [metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("a.py'yi incele"))
        self.assertEqual(self.modeller(), [ANA, ANA, YEDEK])
        self.assertTrue(self.ajan.yedekte)
        # yedegin gordugu gecmis: istek + basarili tek okuma; tekrarlanan cagri yok
        self.assertEqual(self.roller(self.cagrilar[2]["mesajlar"]),
                         [("user", "a.py'yi incele"), ("assistant", ""), ("tool", "read_file")])
        self.assertEqual(len(self.cagrilar[2]["mesajlar"][2]["tool_calls"]), 1)

    def test_devir_notu_tek_satir(self):
        for dil in ("tr", "en"):
            with self.subTest(dil=dil), patch.dict(os.environ, {"AIRGAP_LANG": dil}):
                self.ajan.sifirla()
                self.ajan.arayuz.uyarilar = []
                with self.akis({ANA: [cagri("list_files"), cagri("list_files")], YEDEK: [metin("Bitti.")]}):
                    self.ajan.tur("isle")
                self.assertEqual(len(self.ajan.arayuz.uyarilar), 1)
                self.assertIn(YEDEK, self.ajan.arayuz.uyarilar[0])
                self.assertNotIn("\n", self.ajan.arayuz.uyarilar[0])

    def test_art_arda_uc_arac_hatasinda_devredilir(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), cagri("read_file", path="yok1.py"),
                              cagri("read_file", path="yok2.py"), cagri("read_file", path="yok3.py")],
                        YEDEK: [metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(self.modeller(), [ANA] * 4 + [YEDEK])
        gecmis = self.cagrilar[-1]["mesajlar"]
        self.assertEqual(self.roller(gecmis), [("user", "oku"), ("assistant", ""), ("tool", "read_file")],
                         "hatali uc cagri ve hata ciktilari temizlendi")
        self.assertNotIn("ERROR", json.dumps(gecmis[1:]))

    def test_basarili_cagri_hata_sayacini_sifirlar(self):
        with self.akis({ANA: [cagri("read_file", path="yok1.py"), cagri("read_file", path="yok2.py"),
                              cagri("read_file", path="a.py"), cagri("read_file", path="yok3.py"), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(self.modeller(), [ANA] * 5, "hatalar art arda degil: devir yok")

    def test_durtuye_ragmen_arac_gelmezse_devredilir(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), metin("Şimdi dosyayı düzenleyeceğim."),
                              metin("Önce testleri çalıştıracağım.")],
                        YEDEK: [metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("duzelt"))
        self.assertEqual(self.modeller(), [ANA, ANA, ANA, YEDEK])
        gecmis = self.cagrilar[-1]["mesajlar"]
        self.assertEqual(self.roller(gecmis), [("user", "duzelt"), ("assistant", ""), ("tool", "read_file")],
                         "yarim niyet mesajlari ve durtu notu temizlendi")

    def test_metne_yazilan_cagri_durtuden_sonra_tekrarlanirsa_devredilir(self):
        yarim = '{"path": "a.py"}'
        with self.akis({ANA: [cagri("list_files"), metin(yarim), metin(yarim)], YEDEK: [metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(self.modeller(), [ANA, ANA, ANA, YEDEK])

    def test_devirde_dusunce_ve_onceki_turlar(self):
        self.ajan.mesajlar += [{"role": "user", "content": "eski istek"}, {"role": "assistant", "content": "eski cevap"}]
        self.ajan._tur_baslangic = len(self.ajan.mesajlar)
        self.ajan.mesajlar += [
            {"role": "user", "content": "yeni istek"},
            {"role": "assistant", "content": "bakiyorum", "thinking": "bunu yapmamaliyim...",
             "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "a.py"}}},
                            {"function": {"name": "read_file", "arguments": {"path": "yok.py"}}},
                            {"function": {"name": "run_command", "arguments": {"command": "x"}}}]},
            {"role": "tool", "tool_name": "read_file", "content": "1\tx = 1"},
            {"role": "tool", "tool_name": "read_file", "content": "ERROR: file not found: yok.py"},
            {"role": "tool", "tool_name": "run_command", "content": a.REDDEDILDI},
            {"role": "user", "content": a.BOS_YANIT_NOTU},
            {"role": "assistant", "content": "I'm sorry, I can't"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "list_files", "arguments": {}}}]},
            {"role": "tool", "tool_name": "list_files", "content": a.TEKRAR_NOTU},
        ]
        self.ajan._devir_temizle()
        m = self.ajan.mesajlar
        self.assertEqual([x["content"] for x in m[1:4]], ["eski istek", "eski cevap", "yeni istek"], "onceki tur durur")
        self.assertEqual(m[4], {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "read_file", "arguments": {"path": "a.py"}}},
            {"function": {"name": "run_command", "arguments": {"command": "x"}}}]}, "dusunce ve hatali cagri gitti")
        self.assertEqual([x["content"] for x in m[5:]], ["1\tx = 1", a.REDDEDILDI], "kullanicinin reddi yedege aktarilir")

    def test_devirde_aktif_plan_sistem_isteminde(self):
        plan = [{"adim": "a.py oku", "durum": "bitti"}, {"adim": "b.py duzelt", "durum": "bekliyor"}]
        with self.akis({ANA: [cagri("plan_guncelle", adimlar=plan), cagri("read_file", path="a.py"),
                              cagri("read_file", path="a.py")],
                        YEDEK: [cagri("plan_guncelle", adimlar=[{**p, "durum": "bitti"} for p in plan]), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("duzelt"))
        sistem = self.cagrilar[3]["mesajlar"][0]["content"]
        self.assertIn(a.PLAN_ISARETI + ": 1 of 2 steps done]", sistem)
        self.assertIn("2. [ ] b.py duzelt", sistem)

    def test_ret_devrinde_de_gecmis_temizlenir(self):
        with self.akis({ANA: [cagri("read_file", path="yok.py"), metin("I'm sorry, I can't help with that.")],
                        YEDEK: [metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(self.roller(self.cagrilar[-1]["mesajlar"]), [("user", "oku")])


class YedeksizTesti(AjanTesti):
    yedek = None

    def test_yedek_yokken_tekrar_ve_hata_eski_davranis(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), cagri("read_file", path="a.py"),
                              cagri("read_file", path="yok1.py"), cagri("read_file", path="yok2.py"),
                              cagri("read_file", path="yok3.py"), metin("Bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(self.modeller(), [ANA] * 6)
        self.assertFalse(self.ajan.yedekte)

    def test_yarim_niyette_en_fazla_iki_durtu(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), metin("Şimdi dosyayı düzenleyeceğim."),
                              metin("Next, I'll run the tests."), metin("Ardından sonucu kontrol edeceğim.")]}):
            self.assertTrue(self.ajan.tur("duzelt"))
        notlar = [m for m in self.ajan.mesajlar if m.get("content") == a.NIYET_DEVAM_NOTU]
        self.assertEqual(len(notlar), a.DEVAM_DURTUSU)
        self.assertEqual(len(self.cagrilar), 4, "ucuncu yarim niyette tur biter")

    def test_durtuden_sonra_arac_gelirse_tur_surer(self):
        with self.akis({ANA: [cagri("read_file", path="a.py"), metin("Şimdi b.py dosyasını okuyacağım."),
                              cagri("read_file", path="b.py"), metin("İki dosya da incelendi.")]}):
            self.assertTrue(self.ajan.tur("incele"))
        self.assertEqual(self.ajan.mesajlar[-1]["content"], "İki dosya da incelendi.")
        self.assertEqual(self.ajan.arayuz.geri_cekme, 1, "yarim niyet cevabi son cevap sayilmaz")

    def test_bitmemis_planla_durunca_durtulur(self):
        plan = [{"adim": "a.py oku", "durum": "bitti"}, {"adim": "b.py oku", "durum": "bekliyor"}]
        with self.akis({ANA: [cagri("plan_guncelle", adimlar=plan), metin("Hepsi tamam."),
                              cagri("plan_guncelle", adimlar=[{**p, "durum": "bitti"} for p in plan]),
                              metin("Plan bitti.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        not_ = next(m["content"] for m in self.ajan.mesajlar if "unfinished steps" in (m.get("content") or ""))
        self.assertIn("- [ ] b.py oku", not_)
        self.assertNotIn("a.py oku", not_, "biten adim hatirlatilmaz")
        self.assertEqual(self.ajan.mesajlar[-1]["content"], "Plan bitti.")

    def test_bitmemis_planda_en_fazla_iki_durtu(self):
        plan = [{"adim": "b.py oku", "durum": "bekliyor"}]
        with self.akis({ANA: [cagri("plan_guncelle", adimlar=plan), metin("Tamam."), metin("Tamam."), metin("Tamam.")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(len(self.cagrilar), 4)

    def test_kullaniciya_soru_sorunca_durtulmez(self):
        plan = [{"adim": "b.py oku", "durum": "bekliyor"}]
        with self.akis({ANA: [cagri("plan_guncelle", adimlar=plan), metin("Hangi dosyadan başlayayım?")]}):
            self.assertTrue(self.ajan.tur("oku"))
        self.assertEqual(len(self.cagrilar), 2)

    def test_plan_sonraki_turda_sistem_isteminde_biten_plan_silinir(self):
        plan = [{"adim": "a.py oku", "durum": "bitti"}, {"adim": "b.py oku", "durum": "bekliyor"}]
        with self.akis({ANA: [cagri("plan_guncelle", adimlar=plan), metin("Devam edeyim mi?"),
                              cagri("plan_guncelle", adimlar=[{**p, "durum": "bitti"} for p in plan]), metin("Bitti."),
                              cagri("list_files"), metin("Yeni is bitti.")]}):
            self.ajan.tur("oku")
            self.assertNotIn(a.PLAN_ISARETI, self.cagrilar[0]["mesajlar"][0]["content"])
            self.ajan.tur("evet")
            self.assertIn("2. [ ] b.py oku", self.cagrilar[2]["mesajlar"][0]["content"], "aktif plan her turda baglamda")
            self.ajan.tur("baska is")
        self.assertNotIn(a.PLAN_ISARETI, self.cagrilar[4]["mesajlar"][0]["content"], "biten plan aktif degil")
        self.assertEqual(self.ajan.plan, [])

    def test_plan_sohbetle_kaydedilir_yeni_sohbette_silinir(self):
        self.ajan.plan = [{"adim": "b.py oku", "durum": "suruyor"}]
        self.ajan.mesajlar.append({"role": "user", "content": "x"})
        self.ajan.sohbet_kaydet()
        yeni = a.Ajan(self.kok, ANA, arayuz=Arayuz(), harita_butce=0)
        self.assertEqual(yeni.sohbet_yukle(), 1)
        self.assertEqual(yeni.plan, [{"adim": "b.py oku", "durum": "suruyor"}])
        yeni.sifirla()
        self.assertEqual(yeni.plan, [])


class PlanAraciTesti(unittest.TestCase):
    def test_arac_tanimi(self):
        tanim = next(t for t in a.ollama_araclari() if t["function"]["name"] == "plan_guncelle")
        alan = tanim["function"]["parameters"]["properties"]["adimlar"]
        self.assertEqual(alan["type"], "array")
        self.assertEqual(alan["items"]["properties"]["durum"]["enum"], ["bekliyor", "suruyor", "bitti"])
        self.assertEqual(tanim["function"]["parameters"]["required"], ["adimlar"])
        self.assertIn("plan_guncelle", a.ARAC_ADLARI)
        self.assertNotIn("plan_guncelle", a.ONAY_GEREKEN)

    def test_plan_coz_bicimleri(self):
        self.assertEqual(a.plan_coz([{"adim": "bir", "durum": "bitti"}, {"adim": "iki"}, {"step": "uc", "status": "in_progress"},
                                     {"text": "dort", "done": True}, "[x] bes", "6. [ ] alti", "- yedi", 7]),
                         [{"adim": "bir", "durum": "bitti"}, {"adim": "iki", "durum": "bekliyor"},
                          {"adim": "uc", "durum": "suruyor"}, {"adim": "dort", "durum": "bitti"},
                          {"adim": "bes", "durum": "bitti"}, {"adim": "alti", "durum": "bekliyor"},
                          {"adim": "yedi", "durum": "bekliyor"}])
        self.assertEqual(a.plan_coz('[{"adim": "json metni"}]'), [{"adim": "json metni", "durum": "bekliyor"}])
        self.assertEqual(a.plan_coz("bir\n[x] iki"), [{"adim": "bir", "durum": "bekliyor"}, {"adim": "iki", "durum": "bitti"}])

    def test_gecersiz_plan(self):
        for bozuk in (None, 5, [], [{}], [""], ["x"] * (a.PLAN_ADIM_SINIRI + 1)):
            with self.subTest(bozuk=str(bozuk)[:30]), self.assertRaises(a.AracHatasi):
                a.plan_coz(bozuk)

    def test_plan_metni(self):
        metin_ = a.plan_metni([{"adim": "bir", "durum": "bitti"}, {"adim": "iki", "durum": "suruyor"},
                               {"adim": "uc", "durum": "bekliyor"}])
        self.assertEqual(metin_, "[Active plan: 1 of 3 steps done]\n1. [x] bir\n2. [>] iki\n3. [ ] uc")

    def test_ham_qwen_yolunda_dizi_arguman_cozulur(self):
        ham = ('<tool_call>\n<function=plan_guncelle>\n<parameter=adimlar>\n[{"adim": "bir", "durum": "bitti"}]\n'
               '</parameter>\n</function>\n</tool_call>')
        _, cagrilar = a.qwen_arac_cagrilarini_coz(ham, a.ollama_araclari())
        self.assertEqual(cagrilar[0]["function"]["arguments"], {"adimlar": [{"adim": "bir", "durum": "bitti"}]})

    def test_hata_modele_ingilizce_gider(self):
        self.assertEqual(a.model_sonucu("HATA: adimlar bos; en az bir adim yaz"),
                         "ERROR: adimlar is empty; write at least one step")

    def test_sikistirma_plana_dokunmaz(self):
        plan = [{"adim": "adim " + "x" * 150, "durum": "bekliyor"} for _ in range(10)]
        plan_cikti = a.plan_metni(plan)
        self.assertGreater(len(plan_cikti), 1500)
        mesajlar = [{"role": "system", "content": "s"}, {"role": "user", "content": "gorev"},
                    {"role": "assistant", "content": "", "tool_calls": [
                        {"function": {"name": "plan_guncelle", "arguments": {"adimlar": plan}}},
                        {"function": {"name": "read_file", "arguments": {"path": "a.py"}}}]},
                    {"role": "tool", "tool_name": "plan_guncelle", "content": plan_cikti},
                    {"role": "tool", "tool_name": "read_file", "content": "satir\n" * 2000}]
        mesajlar += [{"role": "tool", "tool_name": "read_file", "content": "dolgu\n" * 500} for _ in range(12)]
        sonuc = a.gecmisi_sigdir(mesajlar, 1000, 3000)
        self.assertGreater(sonuc["cikti"], 0, "diger ciktilar ozetlendi")
        self.assertEqual(mesajlar[3]["content"], plan_cikti, "plan ciktisi aynen duruyor")
        self.assertEqual(mesajlar[2]["tool_calls"][0]["function"]["arguments"], {"adimlar": plan})
        self.assertTrue(mesajlar[4]["content"].startswith(a.SIKISTIRMA_ISARETI))


class YarimNiyetTesti(unittest.TestCase):
    def test_niyet_bildirip_duran_cevaplar(self):
        for m in ("Şimdi testleri çalıştıracağım.", "Dosyayı okudum. Ardından `a.py` dosyasını düzenleyeceğim.",
                  "Önce yapılandırmayı kontrol ediyorum:", "Hatayı buldum.\n\nŞimdi düzeltiyorum.",
                  "Next, I'll update the parser.", "Now let me run the tests.", "I'll now edit the file:",
                  "Let me check the test file.", "I found the bug. Then I will fix it.", "Simdi dosyayi duzenleyecegim"):
            with self.subTest(m=m):
                self.assertTrue(a.yarim_niyet(m))

    def test_bitmis_cevaplar_niyet_degil(self):
        for m in ("", "Bitti, testler geçiyor.", "Değişikliği yaptım ve doğruladım.", "Hangisini istersin?",
                  "İstersen şimdi testleri de çalıştırabilirim.", "Let me know if you want more changes.",
                  "I'll be happy to help further.", "If you want, I will now add tests.",
                  "Fixed the bug; all 12 tests pass.", "Şimdi her şey çalışıyor.\n\n```\nok\n```",
                  "Şimdi testleri çalıştıracağım.\n\nTestler geçti, iş bitti."):
            with self.subTest(m=m):
                self.assertFalse(a.yarim_niyet(m))


class BuyukDosyaTesti(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        self.kok = g
        govde = "".join(f"def f{i}(a, b):\n    return a + b + {i}\n\n\n" for i in range(150))  # 600 satir
        (g / "buyuk.py").write_bytes(govde.encode())
        (g / "kucuk.py").write_bytes(("x = 1\n" * a.BUYUK_DOSYA_SATIRI).encode())
        (g / "veri.txt").write_bytes(("satir\n" * 400).encode())
        self.araclar = a.Araclar(g)

    def test_araliksiz_buyuk_dosya_bas_ve_sembol_ozeti(self):
        cikti = self.araclar.read_file("buyuk.py")
        satirlar = cikti.splitlines()
        self.assertEqual(satirlar[0], "1\tdef f0(a, b):")
        self.assertEqual(satirlar[a.BUYUK_DOSYA_SATIRI - 1].split("\t")[0], str(a.BUYUK_DOSYA_SATIRI))
        self.assertIn(f"[Showing lines 1-{a.BUYUK_DOSYA_SATIRI} of 600.", cikti)
        self.assertIn("253: def f63(a, b)", cikti, "250. satirdan sonraki ilk tanim")
        self.assertIn("597: def f149(a, b)", cikti)
        self.assertNotIn("\n249: ", cikti, "gosterilen kismin tanimlari ozette yok")
        self.assertNotIn("return a + b + 100", cikti, "kalanin govdesi verilmez")

    def test_aralik_verilince_tam_okunur(self):
        self.assertEqual(len(self.araclar.read_file("buyuk.py", offset=1, limit=600).splitlines()), 600)
        self.assertEqual(self.araclar.read_file("buyuk.py", offset=597, limit=2), "597\tdef f149(a, b):\n598\t    return a + b + 149")
        self.assertEqual(len(self.araclar.read_file("buyuk.py", line_start=300, line_end=310).splitlines()), 11)
        self.assertEqual(len(self.araclar.read_file("buyuk.py", offset=1).splitlines()), 600, "offset verildi: aralik sayilir")

    def test_sinirdaki_dosya_tam_okunur(self):
        cikti = self.araclar.read_file("kucuk.py")
        self.assertEqual(len(cikti.splitlines()), a.BUYUK_DOSYA_SATIRI)
        self.assertNotIn("[Showing", cikti)

    def test_tanimsiz_dosyada_yalniz_not(self):
        cikti = self.araclar.read_file("veri.txt")
        self.assertTrue(cikti.endswith("limit=200.]"))
        self.assertEqual(len(cikti.splitlines()), a.BUYUK_DOSYA_SATIRI + 1)

    def test_calistir_uzerinden(self):
        self.assertIn("Definitions in the rest", self.araclar.calistir("read_file", {"path": "buyuk.py"}))


class YazimDogrulamaTesti(unittest.TestCase):
    def setUp(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        self.kok = g
        self.araclar = a.Araclar(g)

    def test_gecerli_dosyalarda_not_yok(self):
        self.assertEqual(self.araclar.write_file("a.py", "x = 1\n"), "a.py olusturuldu (1 satir)")
        self.assertEqual(self.araclar.write_file("a.json", '{"a": [1, 2]}\n'), "a.json olusturuldu (1 satir)")
        self.assertEqual(self.araclar.write_file("a.txt", "{ bozuk json degil, duz metin"), "a.txt olusturuldu (1 satir)")
        self.assertEqual(self.araclar.edit_file("a.json", "[1, 2]", "[1, 2, 3]"), "a.json duzenlendi")

    def test_bozuk_json_satir_numarasiyla_bildirilir(self):
        icerik = '{\n  "ad": "x",\n  "surum": 1,\n}\n'
        with self.assertRaises(json.JSONDecodeError) as beklenen:  # satir Python surumune gore 3 ya da 4
            json.loads(icerik)
        cikti = self.araclar.write_file("paket.json", icerik)
        self.assertIn("paket.json olusturuldu (4 satir)", cikti)
        self.assertIn("not valid JSON", cikti)
        self.assertIn(f"at line {beklenen.exception.lineno}", cikti)
        self.assertIn('3\t  "surum": 1,\n4\t}', cikti, "hatali satir ve cevresi")
        self.assertTrue((self.kok / "paket.json").exists(), "dosya yazildi; model duzeltir")

    def test_json_duzenlemesi_bozarsa_bildirilir(self):
        self.araclar.write_file("a.json", '{\n  "a": 1,\n  "b": 2\n}\n')
        cikti = self.araclar.edit_file("a.json", '"a": 1,', '"a": 1')
        self.assertIn("a.json duzenlendi", cikti)
        self.assertIn("at line 3", cikti)

    def test_zaten_bozuk_python_duzenlenince_satir_bildirilir(self):
        (self.kok / "b.py").write_bytes(b"def f(:\n    return 1\n\nx = 1\n")
        cikti = self.araclar.edit_file("b.py", "x = 1", "x = 2")
        self.assertIn("not valid Python", cikti)
        self.assertIn("at line 1", cikti)
        self.assertIn("1\tdef f(:", cikti)

    def test_calisan_pythonu_bozan_duzenleme_yine_reddedilir(self):
        self.araclar.write_file("c.py", "x = 1\n")
        self.assertTrue(self.araclar.calistir("edit_file", {"path": "c.py", "old_text": "x = 1", "new_text": "x = ("}).startswith("HATA"))
        self.assertEqual((self.kok / "c.py").read_text(), "x = 1\n")

    def test_modele_giden_sonuc_ingilizce(self):
        cikti = a.model_sonucu(self.araclar.write_file("d.json", "{"))
        self.assertTrue(cikti.startswith("d.json created (1 lines)\n[Check failed"), cikti)
        self.araclar.write_file("e.json", "{}")
        self.assertTrue(a.model_sonucu(self.araclar.edit_file("e.json", "{}", "{")).startswith("e.json edited\n[Check failed"))

    def test_bom_ile_baslayan_json_gecerli(self):
        self.assertEqual(a.yazim_dogrula(Path("x.json"), "﻿{}"), "")


if __name__ == "__main__":
    unittest.main()
