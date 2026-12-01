// Sohbet ici Ana / Yedek anahtari, baglam boyutu secenekleri ve on yonlendirici ifadeleri.
// Saf yardimcilar (test/model.test.mjs).

export type ModelSecimi = "ana" | "yedek";

/** Ayarlar penceresindeki num_ctx secenekleri (masaustu/uygulama.py BAGLAM_SECENEKLERI ile ayni). */
export const BAGLAM_SECENEKLERI = [8192, 16384, 32768] as const;

/** Secenekler; ayarlar.json'a elle baska bir deger yazildiysa o da listede kalir (kaydetmek onu silmesin). */
export function baglamSecenekleri(mevcut: number): number[] {
  const liste: number[] = [...BAGLAM_SECENEKLERI];
  if (Number.isInteger(mevcut) && mevcut > 0 && !liste.includes(mevcut)) liste.push(mevcut);
  return liste.sort((a, b) => a - b);
}

/** Anahtarin gercekten gecerli degeri: yedek model tanimli degilse her zaman "ana". */
export function etkinSecim(secim: ModelSecimi, yedekModel: string): ModelSecimi {
  return secim === "yedek" && yedekModel.trim() ? "yedek" : "ana";
}

/** Ajana giden mesaj komutu: "model" alani yalniz yedek secildiginde eklenir (ana: eski komutla ayni). */
export function mesajKomutu(metin: string, secim: ModelSecimi, yedekModel: string): { tur: "mesaj"; metin: string; model?: "yedek" } {
  return etkinSecim(secim, yedekModel) === "yedek" ? { tur: "mesaj", metin, model: "yedek" } : { tur: "mesaj", metin };
}

/** "Yeniden dene" komutu: secili model korunur. */
export function yenidenDeneKomutu(nokta: string, secim: ModelSecimi, yedekModel: string): { tur: "yeniden_dene"; nokta: string; model?: "yedek" } {
  return etkinSecim(secim, yedekModel) === "yedek" ? { tur: "yeniden_dene", nokta, model: "yedek" } : { tur: "yeniden_dene", nokta };
}

/** Ayarlar penceresindeki metin kutusu -> ifade listesi: satir ya da virgulle ayrilir, bos ve tekrarlar atilir. */
export function kelimeleriAyristir(metin: string): string[] {
  const liste: string[] = [];
  for (const parca of metin.split(/[\n,]/)) {
    const k = parca.trim();
    if (k && !liste.includes(k)) liste.push(k);
  }
  return liste;
}

/** Ifade listesi -> metin kutusu (satir basina bir ifade). */
export function kelimeleriYaz(liste: readonly string[] | undefined): string {
  return (liste ?? []).join("\n");
}

/** localStorage'daki secim; bozuk ya da yoksa "ana". */
export function secimCoz(deger: string | null): ModelSecimi {
  return deger === "yedek" ? "yedek" : "ana";
}
