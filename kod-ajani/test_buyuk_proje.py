"""Buyuk proje hafizasi: otomatik baglam sikistirma ve sembol haritasi (C/C++, JS/TS duzenli ifade yolu, Python)."""
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import ajan as a


def okuma(yol, metin):
    """Ajanin gecmisindeki bir read_file adimi: cagri + sonuc."""
    return [{"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "read_file", "arguments": {"path": yol}}}]},
            {"role": "tool", "tool_name": "read_file", "content": metin}]


def dosya(n, satir=60):
    return "\n".join(f"{i}: satir {i} " + "x" * 40 for i in range(1, satir + 1)) + f"\n# dosya {n} sonu"


class SikistirmaEsigiTesti(unittest.TestCase):
    def test_esik_baglamin_yuzde_75i(self):
        self.assertEqual(a.SIKISTIRMA_ESIGI, 0.75)
        araclar = len(a.json.dumps(a.ollama_araclari(), ensure_ascii=False))
        self.assertEqual(a.sigdirma_butcesi(32768, 3.0), int(32768 * 0.75 * 3.0) - araclar)

    def test_esigin_altinda_hicbir_sey_degismez(self):
        m = [{"role": "system", "content": "s"}, {"role": "user", "content": "gorev"}, *okuma("a.py", dosya(1))]
        once = a.json.dumps(m)
        self.assertIsNone(a.gecmisi_sigdir(m, 0, a.mesajlar_boyutu(m) + 1))
        self.assertEqual(a.json.dumps(m), once)


class SikistirmaTesti(unittest.TestCase):
    def gecmis(self, adim=10):
        m = [{"role": "system", "content": "sistem"},
             {"role": "user", "content": "Ana talimat: testleri bozma. " + "ayrinti " * 300}]
        for i in range(adim):
            m += okuma(f"pkg/m{i}.py", dosya(i))
        return m

    def test_eski_ciktilar_ozetlenir_kullanici_ve_son_mesajlar_korunur(self):
        m = self.gecmis()
        talimat = m[1]["content"]
        son = [dict(x) for x in m[-a.KORUNAN_SON_MESAJ:]]
        s = a.gecmisi_sigdir(m, 0, a.mesajlar_boyutu(m) // 2)
        self.assertGreater(s["cikti"], 0)
        self.assertGreater(s["harf"], 0)
        self.assertEqual(m[1]["content"], talimat, "kullanicinin ana talimati aynen kalir")
        self.assertEqual(m[-a.KORUNAN_SON_MESAJ:], son, "son adimlar aynen kalir")
        self.assertLess(a.mesajlar_boyutu(m), a.mesajlar_boyutu(self.gecmis()) // 2, "korunan son adimlar disinda bol yer acildi")

    def test_ozet_hangi_cagri_oldugunu_ve_bas_son_satirlari_soyler(self):
        m = self.gecmis()
        a.gecmisi_sigdir(m, 0, a.mesajlar_boyutu(m) // 2)
        ozet = m[3]["content"]
        self.assertTrue(ozet.startswith(a.SIKISTIRMA_ISARETI))
        self.assertIn("read_file(path=pkg/m0.py)", ozet)
        self.assertIn("61 lines", ozet)
        self.assertIn("1: satir 1", ozet)
        self.assertIn("# dosya 0 sonu", ozet, "son satirlar (hata / test ozeti) korunur")
        self.assertIn("Call the tool again", ozet)
        self.assertLess(len(ozet), 600)

    def test_komut_ciktisi_ozeti_komutu_gosterir(self):
        cikti = "\n".join(f"test_{i} ... ok" for i in range(200)) + "\nFAILED (failures=1)"
        ozet = a.arac_ciktisi_ozeti(cikti, {"function": {"name": "run_command", "arguments": {"command": "pytest -q"}}})
        self.assertIn("run_command(command=pytest -q)", ozet)
        self.assertIn("FAILED (failures=1)", ozet)

    def test_cagrisi_bilinmeyen_cikti_arac_adini_kullanir(self):
        self.assertIn("search_text()", a.arac_ciktisi_ozeti("a\n" * 300, None, "search_text"))

    def test_kucuk_ciktilar_ve_ozetler_yeniden_islenmez(self):
        m = self.gecmis()
        m.insert(4, {"role": "tool", "tool_name": "list_files", "content": "a.py\nb.py"})
        a.gecmisi_sigdir(m, 0, a.mesajlar_boyutu(m) // 2)
        self.assertEqual(m[4]["content"], "a.py\nb.py")
        ozetler = {i: x["content"] for i, x in enumerate(m) if (x.get("content") or "").startswith(a.SIKISTIRMA_ISARETI)}
        self.assertTrue(ozetler)
        m += okuma("yeni.py", dosya(99)) * 4
        s = a.gecmisi_sigdir(m, 0, 1000)  # yeniden asildi: eski ozetler oldugu gibi kalir, yeni eskiyenler ozetlenir
        self.assertEqual({i: m[i]["content"] for i in ozetler}, ozetler)
        self.assertGreater(s["cikti"], 0)

    def test_once_eski_dusunceler_sonra_ciktilar(self):
        m = self.gecmis(4)
        m[2]["thinking"] = "d" * 4000
        m[-2]["thinking"] = "son dusunce"
        with patch.object(a, "KIRPMA_ORANI", 1.0):
            s = a.gecmisi_sigdir(m, 0, a.mesajlar_boyutu(m) - 1000)
        self.assertEqual(s["dusunce"], 1)
        self.assertEqual(s["cikti"], 0, "dusunce silmek yetti: ciktilara dokunulmaz")
        self.assertEqual(m[-2]["thinking"], "son dusunce")

    def test_uzun_duzenleme_cagrilari_kisaltilir_ve_sayilir(self):
        m = [{"role": "user", "content": "yaz"}]
        for i in range(8):
            m += [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "write_file", "arguments": {
                "path": f"f{i}.py", "content": "y" * 3000}}}]}, {"role": "tool", "tool_name": "write_file", "content": "ok"}]
        s = a.gecmisi_sigdir(m, 0, 6000)
        self.assertGreater(s["cagri"], 0)
        self.assertEqual(m[1]["tool_calls"][0]["function"]["arguments"]["path"], "f0.py")


class Arayuz(a.TerminalArayuz):
    def __init__(self):
        self.hep_izin = True
        self.uyarilar = []

    def uyari(self, m):
        self.uyarilar.append(m)

    def hata(self, m):
        self.uyarilar.append("HATA " + m)

    def __getattr__(self, ad):  # akis olaylari (icerik, dusunce, mesaj_bitti ...) yok sayilir
        return lambda *x, **k: None


class AjanSikistirmaNotuTesti(unittest.TestCase):
    def setUp(self):
        self.g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.g, ignore_errors=True)
        p = patch.dict(os.environ, {"KOD_AJANI_VERI": str(self.g / "veri")})
        p.start()
        self.addCleanup(p.stop)
        (self.g / "proje").mkdir()
        self.arayuz = Arayuz()
        self.ajan = a.Ajan(self.g / "proje", "model", baglam=8192, arayuz=self.arayuz, harita_butce=0)
        self.ajan.dusun = False

    def cevap(self, *a_, **k):
        yield {"message": {"content": "Tamam, bitti."}, "done": True}

    def test_esik_asilinca_tek_satir_not_dusulur(self):
        for i in range(12):
            self.ajan.mesajlar += okuma(f"m{i}.py", dosya(i))
        self.ajan.mesajlar.append({"role": "assistant", "content": "onceki cevap"})
        with patch.object(a, "model_akisi", self.cevap):
            self.assertTrue(self.ajan.tur("simdi ozetle"))
        notlar = [u for u in self.arayuz.uyarilar if "sıkıştırıldı" in u or "compacted" in u]
        self.assertEqual(len(notlar), 1, self.arayuz.uyarilar)
        self.assertNotIn("\n", notlar[0])
        self.assertIn("75", notlar[0])
        self.assertTrue(any(m.get("content", "").startswith(a.SIKISTIRMA_ISARETI) for m in self.ajan.mesajlar))

    def test_esigin_altinda_not_yok(self):
        self.ajan.mesajlar += okuma("m.py", "kisa")
        with patch.object(a, "model_akisi", self.cevap):
            self.assertTrue(self.ajan.tur("bak"))
        self.assertFalse([u for u in self.arayuz.uyarilar if "sıkıştırıldı" in u or "compacted" in u])


CPP = '''#include <vector>
#define MAX(a, b) ((a) > (b) ? (a) : (b))
namespace geo {
// class Sahte { yorumdaki tanim sayilmaz
class Shape : public Base {
public:
    Shape(int w);
    virtual ~Shape() = default;
    virtual double area() const = 0;
    static Shape* make(const std::string& s = "x;{",
                       int n = 2);
    bool operator==(const Shape& o) const;
private:
    int w_;
    std::vector<int> v_ = {1, 2};
};
enum class Color { Red, Green };
template <typename T>
T clamp(T v, T lo, T hi) {
    struct Ic { int a; };
    if (v < lo) { return lo; }
    return v;
}
Shape::Shape(int w) : w_(w) {
}
}  // namespace geo
extern "C" {
int c_api(void);
}
int main(int argc, char** argv) {
    DO_SOMETHING(x);
    return 0;
}
'''


class CSembolTesti(unittest.TestCase):
    def tanimlar(self, ad="a.cpp", metin=CPP):
        # yapici sinifla ayni adi tasir: imzasi "Ad(" ile basliyorsa anahtari "Ad()"
        return {t["ad"] + ("()" if t["imza"].startswith(t["ad"] + "(") else ""): t
                for t in a.dosya_tanimlari(ad, metin)}

    def test_cpp_siniflar_metotlar_fonksiyonlar(self):
        t = self.tanimlar()
        self.assertEqual(sorted(t), sorted(["MAX", "geo", "Shape", "Shape()", "~Shape", "area", "make", "operator==",
                                            "Color", "clamp", "Shape::Shape()", "c_api", "main"]))
        self.assertEqual(t["Shape()"]["imza"], "Shape(int w)", "sinif ici yapici bildirimi")
        self.assertEqual(t["area"]["imza"], "virtual double area() const = 0")
        self.assertEqual(t["clamp"]["imza"], "template <typename T> T clamp(T v, T lo, T hi)")
        self.assertEqual(t["Shape::Shape()"]["imza"], "Shape::Shape(int w)", "baslatma listesi imzaya girmez")
        self.assertEqual(t["MAX"]["imza"], "#define MAX(a, b)")
        self.assertEqual(t["Shape"]["imza"], "class Shape : public Base")

    def test_satir_numaralari_ve_sinif_baglari(self):
        t = self.tanimlar()
        self.assertEqual(t["Shape"]["satir"], 5)
        self.assertEqual(t["make"]["satir"], 10)
        self.assertEqual(t["main"]["satir"], 30)
        self.assertIs(t["area"]["ust"], t["Shape"])
        self.assertIs(t["Shape"]["ust"], t["geo"])
        self.assertEqual(t["area"]["derinlik"], 2)

    def test_cok_satirli_imza_tek_satir_dize_sabiti_gizlenir(self):
        imza = self.tanimlar()["make"]["imza"]
        self.assertEqual(imza, "static Shape* make(const std::string& s = …, int n = 2)")

    def test_yorum_dize_ve_govde_ici_tanim_sayilmaz(self):
        t = self.tanimlar()
        for ad in ("Sahte", "Ic", "DO_SOMETHING", "w_", "v_"):
            self.assertNotIn(ad, t)

    def test_baslik_dosyasi_prototipleri(self):
        h = ("#ifndef A_H\n#define A_H\ntypedef struct Node { int v; } Node;\nint add(int a, int b);\n"
             "void list_push(List *l,\n               int v);\nint counter = 0;\nextern int g_count;\n#endif\n")
        t = self.tanimlar("a.h", h)
        self.assertEqual(sorted(t), ["Node", "add", "list_push"])
        self.assertEqual(t["list_push"]["imza"], "void list_push(List *l, int v)")
        self.assertEqual(t["list_push"]["satir"], 5)

    def test_bozuk_dosya_cokmez(self):
        for metin in ("}}}} int f(", "{" * 5000, "class A { void f(", '"acik dize', "/* acik yorum", 'R"x(ham'):
            with self.subTest(metin=metin[:10]):
                self.assertIsInstance(a.dosya_tanimlari("a.cpp", metin), list)

    def test_buyuk_dosya_hizli(self):
        parca = "namespace n%d {\nclass K%d {\npublic:\n    int f(int a) const;\n};\nint K%d::f(int a) const {\n" \
                "    for (int i = 0; i < a; ++i) { a += i; }\n    return a;\n}\n}\n"
        metin = "".join(parca % (i, i, i) for i in range(3000))
        bas = time.time()
        self.assertEqual(len(a.dosya_tanimlari("b.cpp", metin)), 12000)
        self.assertLess(time.time() - bas, 5)


TS = '''export interface Props { a: number }
export class Store<T> extends Base {
  private items: T[] = [];
  constructor(private readonly name: string) { super(); }
  async load(id: string): Promise<T | null> {
    if (id) {
    }
    return null;
  }
  get size(): number { return 0; }
  static create<T>(n: string): Store<T> {
    return new Store(n);
  }
}
export const useThing = (a: number): Thing => {
  return a;
};
'''


class JsTsDuzenliIfadeTesti(unittest.TestCase):
    """tree-sitter kurulu degilken (Airgap.exe) JS/TS duzenli ifadeyle okunur."""

    def test_metot_bicimleri(self):
        with patch.object(a, "_ts_ayristiricilar", {}):
            t = {x["ad"]: x for x in a.dosya_tanimlari("s.ts", TS)}
        self.assertEqual(sorted(t), sorted(["Props", "Store", "constructor", "load", "size", "create", "useThing"]))
        self.assertEqual(t["create"]["imza"], "static create<T>(n: string): Store<T>")
        self.assertEqual(t["size"]["imza"], "get size(): number", "tek satirlik govde imzaya girmez")
        self.assertIs(t["load"]["ust"], t["Store"], "metot sinifina bagli")
        self.assertNotIn("if", t)


class PythonImzaTesti(unittest.TestCase):
    def test_donus_tipi_ve_argumanlar(self):
        t = a.dosya_tanimlari("p.py", "class A:\n    def f(self, x: int, *, y: str = 'a') -> list[int]:\n        pass\n")
        self.assertEqual(t[1]["imza"], "def f(self, x: int, *, y: str='a') -> list[int]")


class KarisikProjeHaritasiTesti(unittest.TestCase):
    def test_harita_imzalari_gosterir_butceye_sigar(self):
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g, ignore_errors=True)
        dosyalar = {
            "src/geo.cpp": CPP,
            "src/geo.h": "int add(int a, int b);\nclass Shape;\n",
            "web/store.ts": TS + "\nimport { add } from './x';\nuseThing(1); Store.create('a');\n",
            "app/main.py": "from geo import Shape\n\nclass Uygulama:\n    def calistir(self, yol: str) -> int:\n"
                           "        return add(1, 2) + Shape(1).area()\n",
        }
        for yol, metin in dosyalar.items():
            (g / yol).parent.mkdir(parents=True, exist_ok=True)
            (g / yol).write_text(metin, encoding="utf-8")
        with patch.object(a, "_ts_ayristiricilar", {}):
            harita = a.proje_haritasi(g, sorted(dosyalar), "Shape area calistir", 4000)
        self.assertLessEqual(len(harita), 4000)
        for beklenen in ("src/geo.cpp:", "virtual double area() const = 0", "class Shape : public Base",
                         "def calistir(self, yol: str) -> int", "class Uygulama", "web/store.ts:"):
            self.assertIn(beklenen, harita)
        satir = next(s for s in harita.splitlines() if "area()" in s)
        self.assertRegex(satir, r"^\s+9: ", "satir numarasi ve girinti (sinifin altinda)")
        kucuk = a.proje_haritasi(g, sorted(dosyalar), "Shape", 300)
        self.assertLessEqual(len(kucuk), 300)
        self.assertIn("Shape", kucuk)


if __name__ == "__main__":
    unittest.main()
