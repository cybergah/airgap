// Ayarlar penceresindeki "Egitim verisi olarak disa aktar" durumu. Saf yardimcilar (test/model.test.mjs).

export type Aktarim =
  | { durum: "bos" | "secim" | "calisiyor" | "iptal" }
  | { durum: "bitti" | "hata"; metin: string; aktarilan?: number };

export const AKTARIM_BOS: Aktarim = { durum: "bos" };

/** Sunucudan gelen "egitim_aktarim" olayi -> durum; tanimsiz durum degistirmez. */
export function aktarimOlayi(onceki: Aktarim, o: Record<string, unknown>): Aktarim {
  switch (o.durum) {
    case "calisiyor":
    case "iptal":
      return { durum: o.durum };
    case "bitti":
      return { durum: "bitti", metin: String(o.metin ?? ""), aktarilan: typeof o.aktarilan === "number" ? o.aktarilan : undefined };
    case "hata":
      return { durum: "hata", metin: String(o.metin ?? "") };
    default:
      return onceki;
  }
}

/** Dugme kapali mi: kaydetme penceresi acikken ya da yazarken ikinci kez baslatilmasin. */
export function aktarimMesgul(a: Aktarim): boolean {
  return a.durum === "secim" || a.durum === "calisiyor";
}
