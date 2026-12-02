import { useEffect, useMemo, useState } from "react";
import clsx from "clsx";
import {
  AtSign, ChevronRight, ChevronsDownUp, File, FileCode2, FileJson, FileText, Folder, FolderOpen, RefreshCw, Search, Trash2, X,
} from "lucide-react";
import { useT } from "../dil";
import { agacKur, filtrele, satirlar, ustKlasorler } from "../agac";

const METIN = /\.(md|txt|rst|log|csv)$/i;
const JSON_ = /\.(json|jsonc|ya?ml|toml|ini|cfg)$/i;
const KOD = /\.(py|pyi|js|mjs|cjs|jsx|ts|tsx|cs|go|rs|java|c|h|cpp|hpp|sh|ps1|html|css|sql|lua|rb|php|kt|swift)$/i;

export function DosyaSimgesi({ ad, size = 14, className }: { ad: string; size?: number; className?: string }) {
  if (KOD.test(ad)) return <FileCode2 size={size} className={className} />;
  if (JSON_.test(ad)) return <FileJson size={size} className={className} />;
  if (METIN.test(ad)) return <FileText size={size} className={className} />;
  return <File size={size} className={className} />;
}

type Ozellikler = {
  dosyalar: string[] | null;
  kesildi: boolean;
  seciliYol: string | null;
  ac: (yol: string) => void;
  ekle: (yol: string) => void;
  sil: (yol: string, klasor?: boolean) => void;
  mesgul: boolean;
  yenile: () => void;
};

/** Proje dosya agaci (Explorer): klasorler acilip kapanir, dosyaya tiklayinca goruntuleyicide acilir,
 *  "@" ile mesaj kutusuna eklenir. Gizli/atlanan klasorler (.git, node_modules, dist...) sunucuda elenir. */
export function DosyaAgaci({ dosyalar, kesildi, seciliYol, ac, ekle, sil, mesgul, yenile }: Ozellikler) {
  const t = useT();
  const [acik, setAcik] = useState<Set<string>>(() => new Set());
  const [sorgu, setSorgu] = useState("");
  const agac = useMemo(() => agacKur(dosyalar ?? []), [dosyalar]);
  const gorunen = useMemo(() => satirlar(agac, acik), [agac, acik]);
  const bulunan = useMemo(() => filtrele(dosyalar ?? [], sorgu), [dosyalar, sorgu]);

  // Goruntuleyicide acilan dosya agacta da gorunsun: ust klasorleri acilir.
  useEffect(() => {
    if (!seciliYol) return;
    const ustler = ustKlasorler(seciliYol);
    setAcik((a) => (ustler.every((u) => a.has(u)) ? a : new Set([...a, ...ustler])));
  }, [seciliYol]);

  const degistir = (yol: string) =>
    setAcik((a) => {
      const y = new Set(a);
      if (y.has(yol)) y.delete(yol);
      else y.add(yol);
      return y;
    });

  const dosyaSatiri = (yol: string, ad: string, derinlik: number, ek?: string) => (
    <div
      key={yol}
      className={clsx(
        "group relative flex items-center rounded-md transition",
        seciliYol === yol ? "bg-yuzey text-parlak" : "text-soluk hover:bg-yuzey/60 hover:text-metin",
      )}
    >
      {seciliYol === yol && <span className="absolute inset-y-1 left-0 w-[2px] rounded-full bg-vurgu shadow-[0_0_8px_#00ff41]" />}
      <button
        type="button"
        onClick={() => ac(yol)}
        title={yol}
        className="flex min-w-0 flex-1 items-center gap-1.5 py-[3px] pr-1 text-left text-[12.5px]"
        style={{ paddingLeft: 8 + derinlik * 12 + 14 }}
      >
        <DosyaSimgesi ad={ad} size={13} className={clsx("shrink-0", seciliYol === yol ? "text-vurgu" : "opacity-70")} />
        <span className={clsx("truncate", ek && "max-w-[70%] shrink-0")}>{ad}</span>
        {ek && <span className="ml-1 min-w-0 truncate font-mono text-[10.5px] text-soluk/70">{ek}</span>}
      </button>
      <button
        type="button"
        onClick={() => ekle(yol)}
        title={t("sohbeteEkle")}
        aria-label={`${t("sohbeteEkle")}: ${yol}`}
        className="mr-1 shrink-0 rounded p-0.5 text-soluk opacity-0 transition hover:bg-yuzey-2 hover:text-vurgu focus:opacity-100 group-hover:opacity-100"
      >
        <AtSign size={12} />
      </button>
      <button
        type="button"
        onClick={() => sil(yol)}
        disabled={mesgul}
        title={t("dosyayiSil")}
        aria-label={`${t("dosyayiSil")}: ${yol}`}
        className="mr-1 shrink-0 rounded p-0.5 text-soluk opacity-0 transition hover:bg-yuzey-2 hover:text-sil focus:opacity-100 disabled:opacity-0 group-hover:opacity-100 group-hover:disabled:opacity-40"
      >
        <Trash2 size={12} />
      </button>
    </div>
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between px-4 font-mono text-[10.5px] uppercase tracking-[0.16em] text-soluk">
        {t("dosyalarBaslik")}
        <span className="flex items-center gap-0.5">
          <button type="button" onClick={yenile} className="rounded p-1 transition hover:bg-yuzey hover:text-vurgu" title={t("yenile")} aria-label={t("yenile")}>
            <RefreshCw size={12} />
          </button>
          <button type="button" onClick={() => setAcik(new Set())} className="rounded p-1 transition hover:bg-yuzey hover:text-vurgu" title={t("hepsiniDarat")} aria-label={t("hepsiniDarat")}>
            <ChevronsDownUp size={12} />
          </button>
        </span>
      </div>
      <div className="relative mx-3 mt-1.5">
        <Search size={12} className="pointer-events-none absolute left-2 top-1/2 -translate-y-1/2 text-soluk" />
        <input
          value={sorgu}
          onChange={(e) => setSorgu(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape" && sorgu) { e.preventDefault(); setSorgu(""); } // Esc burada ajani durdurmasin
            if (e.key === "Enter" && bulunan[0]) ac(bulunan[0]);
          }}
          placeholder={t("dosyaAra")}
          aria-label={t("dosyaAra")}
          className="w-full rounded-md border border-kenar-2 bg-derin/60 py-1 pl-6 pr-6 font-mono text-[11.5px] outline-none transition placeholder:text-soluk/60 focus:border-vurgu/50"
        />
        {sorgu && (
          <button type="button" onClick={() => setSorgu("")} className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-soluk hover:text-metin" aria-label={t("kapat")}>
            <X size={11} />
          </button>
        )}
      </div>
      <nav className="mt-1.5 min-h-0 flex-1 overflow-y-auto px-2 pb-2" aria-label={t("dosyalarBaslik")}>
        {dosyalar === null ? (
          <p className="px-2.5 py-2 text-xs text-soluk">{t("yukleniyor")}</p>
        ) : sorgu.trim() ? (
          bulunan.length ? (
            bulunan.map((yol) => {
              const i = yol.lastIndexOf("/");
              return dosyaSatiri(yol, yol.slice(i + 1), 0, i > 0 ? yol.slice(0, i) : undefined);
            })
          ) : (
            <p className="px-2.5 py-2 text-xs text-soluk">{t("eslesenYok")}</p>
          )
        ) : gorunen.length ? (
          gorunen.map((s) =>
            s.klasor ? (
              <div key={s.yol} className="group flex items-center rounded-md text-soluk transition hover:bg-yuzey/60 hover:text-metin">
                <button
                  type="button"
                  onClick={() => degistir(s.yol)}
                  title={s.yol}
                  aria-expanded={s.acik}
                  className="flex min-w-0 flex-1 items-center gap-1 py-[3px] pr-1 text-left text-[12.5px]"
                  style={{ paddingLeft: 8 + s.derinlik * 12 }}
                >
                  <ChevronRight size={13} className={clsx("shrink-0 transition-transform duration-150", s.acik && "rotate-90")} />
                  {s.acik ? <FolderOpen size={13} className="shrink-0 text-vurgu/80" /> : <Folder size={13} className="shrink-0 opacity-70" />}
                  <span className="truncate">{s.ad}</span>
                </button>
                <button
                  type="button"
                  onClick={() => sil(s.yol, true)}
                  disabled={mesgul}
                  title={t("klasoruSil")}
                  aria-label={`${t("klasoruSil")}: ${s.yol}`}
                  className="mr-1 shrink-0 rounded p-0.5 text-soluk opacity-0 transition hover:bg-yuzey-2 hover:text-sil focus:opacity-100 disabled:opacity-0 group-hover:opacity-100 group-hover:disabled:opacity-40"
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ) : (
              dosyaSatiri(s.yol, s.ad, s.derinlik)
            ),
          )
        ) : (
          <p className="px-2.5 py-2 text-xs text-soluk">{t("dosyaYok")}</p>
        )}
        {kesildi && <p className="px-2.5 pt-2 text-[11px] text-uyari/80">{t("dosyaSiniri")}</p>}
      </nav>
    </div>
  );
}
