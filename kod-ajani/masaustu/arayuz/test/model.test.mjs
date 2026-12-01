// Ana / Yedek anahtari, baglam boyutu secenekleri ve on yonlendirici ifadeleri (src/modelSecimi.ts).
//   cd kod-ajani/masaustu/arayuz && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const kaynak = readFileSync(new URL("../src/modelSecimi.ts", import.meta.url), "utf8");
const js = ts.transpileModule(kaynak, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const m = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("yedek secilince mesaj komutu model: yedek tasir; ana secilince eski komutla ayni", () => {
  assert.deepEqual(m.mesajKomutu("bellek sızıntısı", "yedek", "qwen3.6-yerel:35b"), { tur: "mesaj", metin: "bellek sızıntısı", model: "yedek" });
  assert.deepEqual(m.mesajKomutu("x", "ana", "qwen3.6-yerel:35b"), { tur: "mesaj", metin: "x" });
});

test("yedek model tanimli degilse secim etkisiz: istek ana modelle", () => {
  assert.equal(m.etkinSecim("yedek", ""), "ana");
  assert.equal(m.etkinSecim("yedek", "   "), "ana");
  assert.equal(m.etkinSecim("yedek", "qwen3.6-yerel:35b"), "yedek");
  assert.deepEqual(m.mesajKomutu("x", "yedek", ""), { tur: "mesaj", metin: "x" });
});

test("yeniden dene secimi korur", () => {
  const n = "a".repeat(40);
  assert.deepEqual(m.yenidenDeneKomutu(n, "yedek", "y"), { tur: "yeniden_dene", nokta: n, model: "yedek" });
  assert.deepEqual(m.yenidenDeneKomutu(n, "ana", "y"), { tur: "yeniden_dene", nokta: n });
  assert.deepEqual(m.yenidenDeneKomutu(n, "yedek", ""), { tur: "yeniden_dene", nokta: n });
});

test("kayitli secim: bozuk ya da yoksa ana", () => {
  assert.equal(m.secimCoz("yedek"), "yedek");
  for (const d of [null, "", "ana", "YEDEK", "baska"]) assert.equal(m.secimCoz(d), "ana");
});

test("baglam secenekleri 8192 / 16384 / 32768; elle yazilmis deger listede kalir", () => {
  assert.deepEqual([...m.BAGLAM_SECENEKLERI], [8192, 16384, 32768]);
  assert.deepEqual(m.baglamSecenekleri(16384), [8192, 16384, 32768]);
  assert.deepEqual(m.baglamSecenekleri(24576), [8192, 16384, 24576, 32768]);
  assert.deepEqual(m.baglamSecenekleri(NaN), [8192, 16384, 32768]);
  assert.deepEqual(m.baglamSecenekleri(0), [8192, 16384, 32768]);
});

test("yonlendirme ifadeleri: satir ya da virgulle, bos ve tekrarsiz", () => {
  assert.deepEqual(m.kelimeleriAyristir(" gdb \n\nheap, valgrind\ngdb\n  \nbellek sızıntısı"), ["gdb", "heap", "valgrind", "bellek sızıntısı"]);
  assert.deepEqual(m.kelimeleriAyristir(""), []);
  assert.equal(m.kelimeleriYaz(["gdb", "heap"]), "gdb\nheap");
  assert.equal(m.kelimeleriYaz(undefined), "");
  assert.deepEqual(m.kelimeleriAyristir(m.kelimeleriYaz(["a", "b c"])), ["a", "b c"]);
});
