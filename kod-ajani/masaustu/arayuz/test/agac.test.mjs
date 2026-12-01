// Dosya agaci yardimcilarini (src/agac.ts) tarayicisiz dener. TypeScript, projedeki typescript paketiyle
// bellekte JavaScript'e cevrilir; Node 20'de de calisir (tip silme gerekmez).
//   cd kod-ajani/masaustu/arayuz && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const kaynak = readFileSync(new URL("../src/agac.ts", import.meta.url), "utf8");
const js = ts.transpileModule(kaynak, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const { agacKur, satirlar, filtrele, ustKlasorler, anmaMetni, mesajaEkle } = await import(
  "data:text/javascript;base64," + Buffer.from(js).toString("base64")
);

const LISTE = ["README.md", "src/app.py", "src/alt/b.py", "src/a.py", "test_x.py", "docs/kilavuz.md", "src/alt/c10.py", "src/alt/c9.py"];

test("agac: once klasorler, sonra dosyalar; ikisi de ada gore (sayilar dogal sirada)", () => {
  const agac = agacKur(LISTE);
  assert.deepEqual(agac.map((d) => d.ad), ["docs", "src", "README.md", "test_x.py"]);
  const src = agac.find((d) => d.ad === "src");
  assert.deepEqual(src.cocuklar.map((d) => d.ad), ["alt", "a.py", "app.py"]);
  assert.deepEqual(src.cocuklar[0].cocuklar.map((d) => d.ad), ["b.py", "c9.py", "c10.py"]);
  assert.equal(src.cocuklar[0].yol, "src/alt");
  assert.equal(src.cocuklar[0].cocuklar[0].yol, "src/alt/b.py");
});

test("agac: ters bolu, bas/son bolu ve tekrar eden yol tek dugum olur", () => {
  const agac = agacKur(["a\\b.py", "/a/b.py", "a/b.py/", ""]);
  assert.equal(agac.length, 1);
  assert.deepEqual(agac[0].cocuklar.map((d) => d.yol), ["a/b.py"]);
});

test("satirlar: yalniz acik klasorlerin icerigi, derinlikle", () => {
  const agac = agacKur(LISTE);
  assert.deepEqual(satirlar(agac, new Set()).map((s) => s.yol), ["docs", "src", "README.md", "test_x.py"]);
  const acik = satirlar(agac, new Set(["src", "src/alt"]));
  assert.deepEqual(acik.map((s) => `${s.derinlik}:${s.ad}`), [
    "0:docs", "0:src", "1:alt", "2:b.py", "2:c9.py", "2:c10.py", "1:a.py", "1:app.py", "0:README.md", "0:test_x.py",
  ]);
  assert.equal(acik.find((s) => s.yol === "src").acik, true);
  assert.equal(acik.find((s) => s.yol === "docs").acik, false);
  // ust klasor kapaliysa alt klasorun acik olmasi bir sey gostermez
  assert.equal(satirlar(agac, new Set(["src/alt"])).some((s) => s.yol === "src/alt/b.py"), false);
});

test("filtrele: buyuk/kucuk harf fark etmez, adinda gecenler once, sinirli", () => {
  assert.deepEqual(filtrele(LISTE, "APP"), ["src/app.py"]);
  assert.deepEqual(filtrele(LISTE, "alt"), ["src/alt/b.py", "src/alt/c10.py", "src/alt/c9.py"]);
  assert.deepEqual(filtrele(["x/kilavuz/a.py", "kilavuz.md"], "kilavuz"), ["kilavuz.md", "x/kilavuz/a.py"], "adinda gecen once");
  assert.deepEqual(filtrele(LISTE, "  "), []);
  assert.equal(filtrele(Array.from({ length: 500 }, (_, i) => `d${i}.py`), "d", 50).length, 50);
});

test("ustKlasorler: dosya acilinca agacta acilacak klasorler", () => {
  assert.deepEqual(ustKlasorler("a/b/c.py"), ["a", "a/b"]);
  assert.deepEqual(ustKlasorler("kok.py"), []);
});

test("anmaMetni: ajanin cozebildigi yol @ ile, digerleri ters tirnakla", () => {
  assert.equal(anmaMetni("src/app.py"), "@src/app.py");
  assert.equal(anmaMetni("belgeler/kılavuz.md"), "@belgeler/kılavuz.md", "Turkce harf");
  assert.equal(anmaMetni("bosluklu ad/x.py"), "`bosluklu ad/x.py`", "bosluk: @ cozulmez");
  assert.equal(anmaMetni("Makefile"), "`Makefile`", "uzantisiz: @ cozulmez");
});

test("mesajaEkle: araya tek bosluk, sona bosluk", () => {
  assert.equal(mesajaEkle("", "@a.py"), "@a.py ");
  assert.equal(mesajaEkle("bak", "@a.py"), "bak @a.py ");
  assert.equal(mesajaEkle("bak ", "@a.py"), "bak @a.py ");
  assert.equal(mesajaEkle("satir\n", "@a.py"), "satir\n@a.py ");
});
