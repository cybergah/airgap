// Panel durumu (src/durum.ts): tur sonu kartlari, dosya bazinda geri alma ve mesaja geri donme kaydi.
//   cd kod-ajani/masaustu/arayuz && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const kaynak = readFileSync(new URL("../src/durum.ts", import.meta.url), "utf8");
const js = ts.transpileModule(kaynak, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const { indirge, BASLANGIC, tekilDurum } = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

const N1 = "1".repeat(40), N2 = "2".repeat(40), S2 = "b".repeat(40), G1 = "c".repeat(40), G2 = "d".repeat(40);
const uygula = (...olaylar) => olaylar.reduce((d, o) => indirge(d, o), BASLANGIC);
const kartlar = (d) => d.ogeler.filter((o) => o.k === "geri");
const mesajlar = (d) => d.ogeler.filter((o) => o.k === "kullanici");

const IKI_TUR = [
  { tur: "kullanici", metin: "ilk" },
  { tur: "icerik", metin: "tamam" },
  { tur: "tur_bitti", basarili: true, nokta: N1, dosyalar: [] },
  { tur: "kullanici", metin: "ikinci" },
  { tur: "tur_bitti", basarili: true, nokta: N2, son: S2, dosyalar: [{ durum: "M", yol: "a.py" }, { durum: "A", yol: "yeni.py" }] },
];

test("tur sonu: kullanici mesaji o turun geri donus kaydini alir", () => {
  const d = uygula(...IKI_TUR);
  assert.deepEqual(mesajlar(d).map((m) => [m.metin, m.nokta]), [["ilk", N1], ["ikinci", N2]]);
});

test("tur sonu: kaydi olmayan ya da bozuk kayitli tur mesaja nokta vermez", () => {
  const d = uygula({ tur: "kullanici", metin: "x" }, { tur: "tur_bitti", basarili: false, nokta: null, dosyalar: [] },
    { tur: "kullanici", metin: "y" }, { tur: "tur_bitti", basarili: true, nokta: "bozuk", dosyalar: [] });
  assert.deepEqual(mesajlar(d).map((m) => m.nokta), [undefined, undefined]);
});

test("tur sonu: onceki mesajin kaydi sonraki turda ezilmez", () => {
  const d = uygula({ tur: "kullanici", metin: "x" }, { tur: "tur_bitti", nokta: N1, dosyalar: [] },
    { tur: "tur_bitti", nokta: N2, dosyalar: [] });
  assert.equal(mesajlar(d)[0].nokta, N1);
});

test("tur kartı: degisen dosyalar, inceleme icin bitis kaydi", () => {
  const [kart] = kartlar(uygula(...IKI_TUR));
  assert.equal(kart.tip, "tur");
  assert.equal(kart.nokta, N2);
  assert.equal(kart.son, S2);
  assert.deepEqual(tekilDurum(kart, "a.py"), { sonraki: N2, ters: false }, "baslangicta kartin kendi kaydi");
  const eski = kartlar(uygula(IKI_TUR[3], { ...IKI_TUR[4], son: undefined }))[0];
  assert.equal(eski.son, undefined, "eski kayitta bitis yok: gozden gecir dugmesi cikmaz");
});

test("dosya bazinda: geri al -> yeniden uygula -> geri al, her adim donen guvenlik kaydiyla", () => {
  let d = uygula(...IKI_TUR);
  d = indirge(d, { tur: "dosya_geri_alindi", nokta: N2, yol: "a.py", guvenlik: G1, durum: "M" });
  let kart = kartlar(d)[0];
  assert.deepEqual(tekilDurum(kart, "a.py"), { sonraki: G1, ters: true });
  assert.deepEqual(tekilDurum(kart, "yeni.py"), { sonraki: N2, ters: false }, "diger dosya etkilenmez");
  d = indirge(d, { tur: "dosya_geri_alindi", nokta: G1, yol: "a.py", guvenlik: G2, durum: "M" });
  kart = kartlar(d)[0];
  assert.deepEqual(tekilDurum(kart, "a.py"), { sonraki: G2, ters: false }, "yeniden uygulandi");
  const ayni = indirge(d, { tur: "dosya_geri_alindi", nokta: G1, yol: "a.py", guvenlik: "e".repeat(40) });
  assert.equal(ayni, d, "eski kayitla gelen olay (yanlis kart) durumu degistirmez");
});

test("dosya bazinda: ayni dosya iki turda degistiyse istegi yapan (kaydi eslesen) kart guncellenir", () => {
  let d = uygula(...IKI_TUR, { tur: "kullanici", metin: "ucuncu" },
    { tur: "tur_bitti", nokta: "3".repeat(40), dosyalar: [{ durum: "M", yol: "a.py" }] });
  d = indirge(d, { tur: "dosya_geri_alindi", nokta: N2, yol: "a.py", guvenlik: G1 });
  const [ilk, son] = kartlar(d);
  assert.equal(tekilDurum(ilk, "a.py").ters, true);
  assert.equal(tekilDurum(son, "a.py").ters, false);
});

test("tur geri alma karti: dosya bazinda ilk islem yeniden uygulamadir", () => {
  let d = uygula(...IKI_TUR, { tur: "geri_alindi", nokta: N2, guvenlik: G1, dosyalar: [{ durum: "M", yol: "a.py" }] });
  const [turKarti, geriKarti] = kartlar(d);
  assert.equal(turKarti.bitti, true);
  assert.equal(geriKarti.tip, "geri");
  assert.deepEqual(tekilDurum(geriKarti, "a.py"), { sonraki: G1, ters: false });
  d = indirge(d, { tur: "dosya_geri_alindi", nokta: G1, yol: "a.py", guvenlik: G2 });
  assert.deepEqual(tekilDurum(kartlar(d)[1], "a.py"), { sonraki: G2, ters: true });
});

test("temizle (mesaja geri donulunce panel bastan cizer) her seyi sifirlar", () => {
  const d = indirge(uygula(...IKI_TUR), { tur: "temizle" });
  assert.deepEqual(d.ogeler, []);
  assert.equal(d.mesgul, false);
});

// ---- Faz 4: yeniden dene
const { sonYanit, turDosyaDegistirdi } = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));

test("yeniden dene: son ajan yaniti ve onu isteyen (kayitli) mesaj", () => {
  const d = uygula(...IKI_TUR.slice(0, 3), IKI_TUR[3], { tur: "icerik", metin: "ikinci yanit" }, IKI_TUR[4]);
  const son = sonYanit(d.ogeler);
  assert.equal(son.kullanici.metin, "ikinci");
  assert.equal(d.ogeler.find((o) => o.n === son.ajanN).metin, "ikinci yanit");
});

test("yeniden dene: yeni mesaj gonderildiyse ya da kayit yoksa yok", () => {
  const d = uygula(...IKI_TUR.slice(0, 3), { tur: "kullanici", metin: "yeni" });
  assert.equal(sonYanit(d.ogeler), null, "son yanittan sonra yeni tur basladi");
  const kayitsiz = uygula({ tur: "kullanici", metin: "x" }, { tur: "icerik", metin: "y" }, { tur: "tur_bitti", nokta: null, dosyalar: [] });
  assert.equal(sonYanit(kayitsiz.ogeler), null);
  assert.equal(sonYanit(BASLANGIC.ogeler), null);
});

test("yeniden dene: tur dosya degistirdiyse once sorulur, geri alinmissa sorulmaz", () => {
  const d = uygula(...IKI_TUR);
  assert.equal(turDosyaDegistirdi(d.ogeler, N2), true);
  assert.equal(turDosyaDegistirdi(d.ogeler, N1), false, "ilk turda dosya degismedi");
  const geri = indirge(d, { tur: "geri_alindi", nokta: N2, guvenlik: G1, dosyalar: [{ durum: "M", yol: "a.py" }] });
  assert.equal(turDosyaDegistirdi(geri.ogeler, N2), false);
});

test("plan_guncelle: arac satiri biten/toplam adim ozetini tasir", async () => {
  const d = uygula({ tur: "arac", ad: "plan_guncelle", arg: { adimlar: [
    { adim: "oku", durum: "bitti" }, { adim: "duzelt", durum: "suruyor" }, { step: "test", status: "done" }, "[x] ozet", "[ ] kalan"] } },
    { tur: "arac", ad: "plan_guncelle", arg: {} }, { tur: "arac", ad: "read_file", arg: { path: "a.py" } });
  assert.deepEqual(d.ogeler.map((o) => [o.ad, o.hedef]), [["plan_guncelle", "3/5"], ["plan_guncelle", ""], ["read_file", "a.py"]]);
});
