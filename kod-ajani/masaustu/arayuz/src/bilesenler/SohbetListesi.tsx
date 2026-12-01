import { useEffect, useRef, useState } from "react";
import clsx from "clsx";
import { MessageSquare, Pencil, Trash2 } from "lucide-react";
import { useDil, useT } from "../dil";
import { sohbetZamani } from "../zaman";

export type SohbetOzeti = { id: string; baslik: string; guncelleme: number };

type Ozellikler = {
  liste: SohbetOzeti[];
  aktif: string | null;
  mesgul: boolean;
  ac: (id: string) => void;
  adlandir: (id: string, baslik: string) => void;
  sil: (s: SohbetOzeti) => void;
};

/** Secili projenin sohbetleri (en yeni ustte): tiklayinca gecilir; kalem ile yeniden adlandirilir, cop ile silinir. */
export function SohbetListesi({ liste, aktif, mesgul, ac, adlandir, sil }: Ozellikler) {
  const t = useT();
  const dil = useDil();
  const [duzenlenen, setDuzenlenen] = useState<string | null>(null);
  const [taslak, setTaslak] = useState("");
  const girdi = useRef<HTMLInputElement>(null);
  useEffect(() => { if (duzenlenen) girdi.current?.select(); }, [duzenlenen]);

  const bitir = (kaydet: boolean) => {
    if (kaydet && duzenlenen && taslak.trim()) adlandir(duzenlenen, taslak.trim());
    setDuzenlenen(null);
  };

  return (
    <nav className="mt-1.5 space-y-0.5 px-2" aria-label={t("sohbetler")}>
      {liste.map((s) => {
        const secili = s.id === aktif;
        const ad = s.baslik || t("adsizSohbet");
        if (duzenlenen === s.id) {
          return (
            <input
              key={s.id}
              ref={girdi}
              value={taslak}
              maxLength={80}
              aria-label={t("sohbetAdi")}
              onChange={(e) => setTaslak(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") { e.preventDefault(); bitir(true); }
                if (e.key === "Escape") { e.preventDefault(); bitir(false); }
              }}
              onBlur={() => bitir(true)}
              className="w-full rounded-lg border border-vurgu/50 bg-derin px-2.5 py-1.5 text-[12.5px] text-parlak outline-none"
            />
          );
        }
        return (
          <div key={s.id} className={clsx("group relative flex items-center rounded-lg transition", secili ? "bg-yuzey text-parlak" : "text-soluk hover:bg-yuzey/60 hover:text-metin")}>
            {secili && <span className="absolute inset-y-1.5 left-0 w-[2px] rounded-full bg-vurgu shadow-[0_0_8px_#00ff41]" />}
            <button
              type="button"
              onClick={() => !secili && ac(s.id)}
              disabled={mesgul && !secili}
              title={ad}
              aria-current={secili ? "true" : undefined}
              className="flex min-w-0 flex-1 items-center gap-2 py-1.5 pl-2.5 pr-1 text-left text-[12.5px] disabled:opacity-40"
            >
              <MessageSquare size={13} className={clsx("shrink-0", secili ? "text-vurgu" : "opacity-60")} />
              <span className={clsx("min-w-0 flex-1 truncate", !s.baslik && "italic")}>{ad}</span>
              <span className="shrink-0 font-mono text-[10px] text-soluk/70 group-hover:hidden group-focus-within:hidden">
                {sohbetZamani(s.guncelleme, Date.now(), dil)}
              </span>
            </button>
            <span className="hidden shrink-0 items-center pr-1 group-hover:flex group-focus-within:flex">
              <button type="button" onClick={() => { setTaslak(s.baslik); setDuzenlenen(s.id); }} title={t("yenidenAdlandir")} aria-label={`${t("yenidenAdlandir")}: ${ad}`}
                className="rounded p-1 text-soluk transition hover:bg-yuzey-2 hover:text-vurgu">
                <Pencil size={12} />
              </button>
              <button type="button" onClick={() => sil(s)} disabled={mesgul && secili} title={t("sohbetiSil")} aria-label={`${t("sohbetiSil")}: ${ad}`}
                className="rounded p-1 text-soluk transition hover:bg-yuzey-2 hover:text-sil disabled:opacity-40">
                <Trash2 size={12} />
              </button>
            </span>
          </div>
        );
      })}
    </nav>
  );
}
