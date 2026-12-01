// Egitim verisi disa aktarma dugmesinin durumu (src/egitim.ts).
//   cd kod-ajani/masaustu/arayuz && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const kaynak = readFileSync(new URL("../src/egitim.ts", import.meta.url), "utf8");
const js = ts.transpileModule(kaynak, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const { AKTARIM_BOS, aktarimOlayi, aktarimMesgul } = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("sunucu olaylari durumu ilerletir", () => {
  let d = { durum: "secim" };
  d = aktarimOlayi(d, { tur: "egitim_aktarim", durum: "calisiyor" });
  assert.deepEqual(d, { durum: "calisiyor" });
  d = aktarimOlayi(d, { tur: "egitim_aktarim", durum: "bitti", aktarilan: 7, metin: "7 tur dışa aktarıldı" });
  assert.deepEqual(d, { durum: "bitti", metin: "7 tur dışa aktarıldı", aktarilan: 7 });
  assert.deepEqual(aktarimOlayi(d, { durum: "hata", metin: "yazılamadı" }), { durum: "hata", metin: "yazılamadı" });
  assert.deepEqual(aktarimOlayi({ durum: "secim" }, { durum: "iptal" }), { durum: "iptal" });
});

test("bilinmeyen durum degistirmez; eksik alanlar cokmez", () => {
  assert.equal(aktarimOlayi(AKTARIM_BOS, { durum: "baska" }), AKTARIM_BOS);
  assert.deepEqual(aktarimOlayi(AKTARIM_BOS, { durum: "bitti" }), { durum: "bitti", metin: "", aktarilan: undefined });
  assert.deepEqual(aktarimOlayi(AKTARIM_BOS, { durum: "bitti", aktarilan: "7" }).aktarilan, undefined);
});

test("pencere acikken ve yazarken dugme kapali", () => {
  assert.equal(aktarimMesgul({ durum: "secim" }), true);
  assert.equal(aktarimMesgul({ durum: "calisiyor" }), true);
  for (const durum of ["bos", "iptal"]) assert.equal(aktarimMesgul({ durum }), false);
  assert.equal(aktarimMesgul({ durum: "bitti", metin: "" }), false);
  assert.equal(aktarimMesgul({ durum: "hata", metin: "" }), false);
});
