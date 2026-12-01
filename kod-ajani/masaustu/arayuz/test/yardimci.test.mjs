// Sohbet listesindeki tarih (src/zaman.ts) ve klavye kisayollari (src/kisayol.ts).
//   cd kod-ajani/masaustu/arayuz && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

async function yukle(ad) {
  const kaynak = readFileSync(new URL(`../src/${ad}`, import.meta.url), "utf8");
  const js = ts.transpileModule(kaynak, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  return import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
}
const { sohbetZamani } = await yukle("zaman.ts");
const { kisayol } = await yukle("kisayol.ts");

// Yerel saatle kurulur: test her saat diliminde ayni sonucu verir.
const sn = (y, ay, g, s = 0, d = 0) => new Date(y, ay - 1, g, s, d).getTime() / 1000;
const SIMDI = new Date(2026, 11, 1, 14, 30).getTime(); // 1 Aralik 2026 14:30

test("sohbet zamani: bugun saat, dun, ayni yil gun-ay, baska yil yil da", () => {
  assert.equal(sohbetZamani(sn(2026, 12, 1, 9, 5), SIMDI, "tr"), "09:05");
  assert.equal(sohbetZamani(sn(2026, 12, 1, 0, 0), SIMDI, "en"), "00:00");
  assert.equal(sohbetZamani(sn(2026, 11, 30, 23, 59), SIMDI, "tr"), "Dün");
  assert.equal(sohbetZamani(sn(2026, 11, 30, 1), SIMDI, "en"), "Yesterday");
  assert.equal(sohbetZamani(sn(2026, 11, 28), SIMDI, "tr"), "28 Kas");
  assert.equal(sohbetZamani(sn(2026, 8, 3), SIMDI, "en"), "Aug 3");
  assert.equal(sohbetZamani(sn(2025, 2, 14), SIMDI, "tr"), "14 Şub 2025");
});

test("sohbet zamani: gecersiz ya da gelecekteki zaman cokmez", () => {
  assert.equal(sohbetZamani(0, SIMDI, "tr"), "");
  assert.equal(sohbetZamani(Number.NaN, SIMDI, "tr"), "");
  assert.equal(sohbetZamani(sn(2026, 12, 2, 10), SIMDI, "tr"), "10:00", "saat farki/ileri saat: bugun gibi");
});

const tus = (key, ek = {}) => ({ key, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, defaultPrevented: false, ...ek });
const BOSTA = { mesgul: false, pencereAcik: false };
const CALISIYOR = { mesgul: true, pencereAcik: false };

test("kisayol: Esc yalniz ajan calisirken ve pencere acik degilken durdurur", () => {
  assert.equal(kisayol(tus("Escape"), CALISIYOR), "durdur");
  assert.equal(kisayol(tus("Escape"), BOSTA), null);
  assert.equal(kisayol(tus("Escape"), { mesgul: true, pencereAcik: true }), null, "Esc once pencereyi kapatir");
  assert.equal(kisayol(tus("Escape", { defaultPrevented: true }), CALISIYOR), null, "@ listesi ya da filtre kullandi");
});

test("kisayol: Ctrl+N yeni sohbet, Ctrl+B kenar cubugu (buyuk harf ve Cmd de)", () => {
  assert.equal(kisayol(tus("n", { ctrlKey: true }), BOSTA), "yeniSohbet");
  assert.equal(kisayol(tus("N", { ctrlKey: true }), CALISIYOR), "yeniSohbet", "calisirken de (sorarak)");
  assert.equal(kisayol(tus("b", { ctrlKey: true }), BOSTA), "kenar");
  assert.equal(kisayol(tus("b", { metaKey: true }), BOSTA), "kenar");
});

test("kisayol: baska tus birlesimleri ve acik pencere bir sey yapmaz", () => {
  assert.equal(kisayol(tus("n"), BOSTA), null, "Ctrl olmadan yazi yazilir");
  assert.equal(kisayol(tus("n", { ctrlKey: true, shiftKey: true }), BOSTA), null);
  assert.equal(kisayol(tus("b", { ctrlKey: true, altKey: true }), BOSTA), null, "AltGr (Ctrl+Alt) ile yazilan karakterler");
  assert.equal(kisayol(tus("n", { ctrlKey: true }), { mesgul: false, pencereAcik: true }), null);
  assert.equal(kisayol(tus("Escape", { ctrlKey: true }), CALISIYOR), null);
});
