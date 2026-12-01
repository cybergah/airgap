// Sohbet listesindeki tarih: bugunse saat, dunse "Dun", daha eskiyse gun ve ay (baska yilsa yil da).
// Saf yardimci (React yok): test/yardimci.test.mjs dener.

const AY = {
  tr: ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
};

const ikiHane = (n: number) => String(n).padStart(2, "0");
const gunBasi = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** saniye: Unix zamani (sunucu time.time()); simdi: milisaniye (Date.now()). */
export function sohbetZamani(saniye: number, simdi: number, dil: "tr" | "en"): string {
  if (!saniye || !Number.isFinite(saniye)) return "";
  const t = new Date(saniye * 1000);
  const n = new Date(simdi);
  const gunFarki = Math.round((gunBasi(n) - gunBasi(t)) / 86_400_000);
  if (gunFarki <= 0) return `${ikiHane(t.getHours())}:${ikiHane(t.getMinutes())}`;
  if (gunFarki === 1) return dil === "tr" ? "Dün" : "Yesterday";
  const ay = AY[dil][t.getMonth()];
  const yil = t.getFullYear() !== n.getFullYear() ? ` ${t.getFullYear()}` : "";
  return dil === "tr" ? `${t.getDate()} ${ay}${yil}` : `${ay} ${t.getDate()}${yil}`;
}
