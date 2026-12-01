// Klavye kisayollari: hangi tus hangi eylem. Saf yardimci (test/yardimci.test.mjs).
//   Esc     calisan ajani durdurur (acik pencere ya da "@" listesi Esc'yi kendisi kullanmadiysa)
//   Ctrl+N  yeni sohbet
//   Ctrl+B  sol kenar cubugunu ac/kapa

export type Kisayol = "durdur" | "yeniSohbet" | "kenar" | null;

type Tus = { key: string; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; altKey: boolean; defaultPrevented: boolean };

export function kisayol(e: Tus, durum: { mesgul: boolean; pencereAcik: boolean }): Kisayol {
  if (e.defaultPrevented) return null; // "@" listesi, dosya filtresi ya da pencere Esc'yi zaten kullandi
  const kontrol = (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey;
  if (e.key === "Escape" && !kontrol && durum.mesgul && !durum.pencereAcik) return "durdur";
  if (kontrol && !durum.pencereAcik && e.key.toLowerCase() === "n") return "yeniSohbet";
  if (kontrol && !durum.pencereAcik && e.key.toLowerCase() === "b") return "kenar";
  return null;
}
