import { useMemo, useRef } from "react";
import clsx from "clsx";
import { FileDiff, FileSearch, X } from "lucide-react";
import { useT } from "../dil";
import { Fark, farkCoz } from "./Fark";
import { DosyaSimgesi } from "./DosyaAgaci";

export type IncelemeDosyasi = { yol: string; durum: string; fark: string; gizli?: boolean; ikili?: boolean; kesildi?: boolean };
export type Inceleme = {
  kapsam: "tur" | "oturum";
  nokta: string;
  son?: string;
  yukleniyor: boolean;
  dosyalar?: IncelemeDosyasi[];
  hata?: string;
};

const DURUM_RENK: Record<string, string> = { A: "text-ekle", D: "text-sil", M: "text-uyari" };

/** Bir turdaki ya da sohbetteki butun dosya farklari tek ekranda: solda dosya listesi, sagda farklar. */
export function IncelemePaneli({ inceleme, kapat, ac }: { inceleme: Inceleme; kapat: () => void; ac: (yol: string) => void }) {
  const t = useT();
  const govde = useRef<HTMLDivElement>(null);
  const sayilar = useMemo(
    () =>
      (inceleme.dosyalar ?? []).map((d) => {
        const s = farkCoz(d.fark);
        return { eklenen: s.filter((x) => x.tur === "ekle").length, silinen: s.filter((x) => x.tur === "sil").length };
      }),
    [inceleme.dosyalar],
  );
  const toplamEk = sayilar.reduce((a, s) => a + s.eklenen, 0);
  const toplamSil = sayilar.reduce((a, s) => a + s.silinen, 0);
  const dosyalar = inceleme.dosyalar ?? [];
  const git = (i: number) => govde.current?.querySelector(`[data-dosya="${i}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });

  return (
    <section className="flex min-h-0 flex-1 flex-col" aria-label={t("incelemeBaslik")}>
      <div className="flex shrink-0 items-center gap-3 border-b border-kenar-2 bg-derin/70 px-4 py-2.5">
        <FileDiff size={16} className="text-vurgu" />
        <div className="min-w-0">
          <div className="text-[14px] font-semibold text-parlak">{t("incelemeBaslik")}</div>
          <div className="font-mono text-[11px] text-soluk">
            {t(inceleme.kapsam === "tur" ? "incelemeTur" : "incelemeOturum")}
            {inceleme.dosyalar && (
              <>
                {" · "}{t("dosyaSayisi", { n: dosyalar.length })}
                {" · "}<span className="text-ekle">+{toplamEk}</span> <span className="text-sil">−{toplamSil}</span>
              </>
            )}
          </div>
        </div>
        <span className="flex-1" />
        <button type="button" onClick={kapat} className="dugme" aria-label={t("kapat")}>
          <X size={14} />{t("kapat")}
        </button>
      </div>

      {inceleme.yukleniyor ? (
        <p className="p-6 font-mono text-[12.5px] text-soluk">{t("yukleniyor")}</p>
      ) : inceleme.hata ? (
        <p className="m-6 rounded-lg border border-sil/40 bg-sil/10 px-3 py-2 text-[13px] text-sil">{t("incelemeHata", { h: inceleme.hata })}</p>
      ) : !dosyalar.length ? (
        <p className="p-6 text-[13px] text-soluk">{t("incelemeYok")}</p>
      ) : (
        <div className="flex min-h-0 flex-1">
          <nav className="w-64 shrink-0 overflow-y-auto border-r border-kenar-2 bg-derin/40 p-2" aria-label={t("degisiklikler")}>
            {dosyalar.map((d, i) => (
              <button key={d.yol} type="button" onClick={() => git(i)} title={d.yol}
                className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-[12.5px] text-soluk transition hover:bg-yuzey/60 hover:text-metin">
                <span className={clsx("w-3 shrink-0 text-center font-mono text-[11px] font-bold", DURUM_RENK[d.durum] ?? "text-soluk")}>{d.durum}</span>
                <DosyaSimgesi ad={d.yol} size={13} className="shrink-0 opacity-70" />
                <span className="min-w-0 flex-1 truncate">{d.yol.split("/").pop()}</span>
                <span className="shrink-0 font-mono text-[10.5px]">
                  <span className="text-ekle">+{sayilar[i].eklenen}</span> <span className="text-sil">−{sayilar[i].silinen}</span>
                </span>
              </button>
            ))}
          </nav>
          <div ref={govde} className="min-w-0 flex-1 space-y-4 overflow-y-auto p-4">
            {dosyalar.map((d, i) => (
              <article key={d.yol} data-dosya={i} className="cam scroll-mt-4 overflow-hidden rounded-xl border border-kenar">
                <header className="flex items-center gap-2 border-b border-kenar-2 px-3 py-2">
                  <span className={clsx("font-mono text-[11px] font-bold", DURUM_RENK[d.durum] ?? "text-soluk")}>{d.durum}</span>
                  <span className="min-w-0 flex-1 truncate font-mono text-[12.5px] text-parlak" title={d.yol}>{d.yol}</span>
                  <span className="text-[11px] text-soluk">{t(d.durum === "A" ? "durumEklendi" : d.durum === "D" ? "durumSilindi" : "durumDegisti")}</span>
                  {d.durum !== "D" && (
                    <button type="button" onClick={() => ac(d.yol)} title={t("goruntuleyicideAc")} aria-label={t("goruntuleyicideAc")}
                      className="rounded p-1 text-soluk transition hover:bg-yuzey-2 hover:text-vurgu">
                      <FileSearch size={13} />
                    </button>
                  )}
                </header>
                {d.gizli ? (
                  <p className="px-3 py-2.5 text-[12.5px] text-uyari">{t("farkGizli")}</p>
                ) : d.ikili ? (
                  <p className="px-3 py-2.5 text-[12.5px] text-soluk">{t("farkIkili")}</p>
                ) : (
                  <div className="p-2">
                    {d.kesildi && <p className="px-1 pb-2 text-[11.5px] text-uyari">{t("farkKesildi")}</p>}
                    <Fark fark={d.fark} uzun />
                  </div>
                )}
              </article>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
