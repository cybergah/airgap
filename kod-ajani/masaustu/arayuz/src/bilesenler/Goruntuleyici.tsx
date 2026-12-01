import { memo, useEffect, useMemo, useState, type ReactNode } from "react";
import clsx from "clsx";
import { AtSign, Check, Copy, FolderSearch, Lock, RefreshCw, X } from "lucide-react";
import { useT, type Anahtar } from "../dil";
import { renklendir, uzantidanDil } from "../renklendir";
import { DosyaSimgesi } from "./DosyaAgaci";

export type Sekme = { yol: string; icerik?: string; hata?: string; boyut?: number; yukleniyor: boolean };

const HATA: Record<string, Anahtar> = {
  proje_disi: "hataProjeDisi",
  gizli: "hataGizli",
  yok: "hataYok",
  buyuk: "hataBuyuk",
  ikili: "hataIkili",
  okunamadi: "hataOkunamadi",
};
const RENK_SINIRI = 300_000; // harf; daha buyuk dosyada renklendirme tarayiciyi yavaslatir

type Ozellikler = {
  sekmeler: Sekme[];
  aktif: string | null;
  sec: (yol: string) => void;
  kapat: (yol: string) => void;
  ekle: (yol: string) => void;
  goster: (yol: string) => void;
  yenidenYukle: (yol: string) => void;
};

/** Sekmeli, salt okunur kod paneli: satir numarali ve (bilinen dillerde) renklendirilmis. */
export function Goruntuleyici({ sekmeler, aktif, sec, kapat, ekle, goster, yenidenYukle }: Ozellikler) {
  const t = useT();
  const sekme = sekmeler.find((s) => s.yol === aktif) ?? null;
  const adlar = sekmeler.map((s) => s.yol.split("/").pop() ?? s.yol);
  const [kopyalandi, setKopyalandi] = useState(false);

  const yolKopyala = async (yol: string) => {
    try {
      await navigator.clipboard.writeText(yol);
      setKopyalandi(true);
      setTimeout(() => setKopyalandi(false), 1200);
    } catch { /* pano kapali */ }
  };

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-derin/40" aria-label={t("goruntuleyici")}>
      {/* sekmeler */}
      <div className="flex shrink-0 overflow-x-auto border-b border-kenar-2 bg-derin/70" role="tablist">
        {sekmeler.map((s, i) => {
          const ad = adlar[i];
          const ayni = adlar.filter((a) => a === ad).length > 1; // ayni adli iki dosya: klasoru de goster
          const secili = s.yol === aktif;
          return (
            <div
              key={s.yol}
              role="tab"
              aria-selected={secili}
              title={s.yol}
              onAuxClick={(e) => { if (e.button === 1) { e.preventDefault(); kapat(s.yol); } }}
              className={clsx(
                "group relative flex shrink-0 items-center border-r border-kenar-2 text-[12.5px] transition",
                secili ? "bg-zemin text-parlak" : "text-soluk hover:bg-yuzey/50 hover:text-metin",
              )}
            >
              {secili && <span className="absolute inset-x-0 top-0 h-[2px] bg-vurgu shadow-[0_0_8px_#00ff41]" />}
              <button type="button" onClick={() => sec(s.yol)} className="flex items-center gap-1.5 py-2 pl-3 pr-1">
                <DosyaSimgesi ad={ad} size={13} className={secili ? "text-vurgu" : "opacity-70"} />
                <span className="max-w-[180px] truncate">{ad}</span>
                {ayni && <span className="max-w-[120px] truncate font-mono text-[10.5px] text-soluk/70">{s.yol.slice(0, s.yol.lastIndexOf("/"))}</span>}
              </button>
              <button
                type="button"
                onClick={() => kapat(s.yol)}
                aria-label={`${t("sekmeKapat")}: ${s.yol}`}
                title={t("sekmeKapat")}
                className={clsx("mr-1.5 rounded p-0.5 transition hover:bg-yuzey-2 hover:text-metin", secili ? "opacity-100" : "opacity-0 focus:opacity-100 group-hover:opacity-100")}
              >
                <X size={12} />
              </button>
            </div>
          );
        })}
      </div>

      {sekme && (
        <>
          {/* arac cubugu */}
          <div className="flex shrink-0 items-center gap-2 border-b border-kenar-2 px-3 py-1.5">
            <div className="min-w-0 flex-1 truncate font-mono text-[11.5px] text-soluk" title={sekme.yol}>
              {sekme.yol.split("/").map((p, i, d) => (
                <span key={i} className={i === d.length - 1 ? "text-metin" : undefined}>{i > 0 && <span className="mx-1 text-soluk/50">/</span>}{p}</span>
              ))}
            </div>
            {sekme.icerik !== undefined && (
              <span className="shrink-0 font-mono text-[10.5px] text-soluk/80">{t("satirSayisi", { n: satirlarinaBol(sekme.icerik).length })}</span>
            )}
            <span className="flex shrink-0 items-center gap-1 rounded border border-kenar px-1.5 py-px font-mono text-[10px] uppercase tracking-wide text-soluk" title={t("saltOkunurIpucu")}>
              <Lock size={10} />{t("saltOkunur")}
            </span>
            <Dugme baslik={t("sohbeteEkle")} onClick={() => ekle(sekme.yol)}><AtSign size={13} /></Dugme>
            <Dugme baslik={kopyalandi ? t("kopyalandi") : t("yoluKopyala")} onClick={() => void yolKopyala(sekme.yol)}>
              {kopyalandi ? <Check size={13} /> : <Copy size={13} />}
            </Dugme>
            <Dugme baslik={t("gezgindeGoster")} onClick={() => goster(sekme.yol)}><FolderSearch size={13} /></Dugme>
            <Dugme baslik={t("yenidenYukle")} onClick={() => yenidenYukle(sekme.yol)}><RefreshCw size={13} /></Dugme>
          </div>

          {/* icerik */}
          <div className="min-h-0 flex-1 overflow-auto bg-kod" role="tabpanel">
            {sekme.yukleniyor && sekme.icerik === undefined ? (
              <p className="p-4 font-mono text-[12px] text-soluk">{t("yukleniyor")}</p>
            ) : sekme.hata ? (
              <p className="m-4 rounded-lg border border-uyari/40 bg-uyari/10 px-3 py-2 text-[13px] text-uyari">
                {t(HATA[sekme.hata] ?? "hataOkunamadi", { mb: ((sekme.boyut ?? 0) / 1_000_000).toFixed(1) })}
              </p>
            ) : (
              <KodPaneli yol={sekme.yol} icerik={sekme.icerik ?? ""} />
            )}
          </div>
        </>
      )}
    </section>
  );
}

function Dugme({ baslik, onClick, children }: { baslik: string; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" onClick={onClick} title={baslik} aria-label={baslik} className="shrink-0 rounded p-1 text-soluk transition hover:bg-yuzey-2 hover:text-vurgu">
      {children}
    </button>
  );
}

function satirlarinaBol(icerik: string): string[] {
  const s = icerik.replace(/\r\n?/g, "\n").split("\n");
  if (s.length > 1 && s[s.length - 1] === "") s.pop(); // sondaki satir sonu bos satir sayilmaz
  return s;
}

const KodPaneli = memo(function KodPaneli({ yol, icerik }: { yol: string; icerik: string }) {
  const t = useT();
  const satirlar = useMemo(() => satirlarinaBol(icerik), [icerik]);
  const dil = uzantidanDil(yol);
  const renkli = !!dil && icerik.length <= RENK_SINIRI;
  const [parcalar, setParcalar] = useState<{ icerik: string; renk?: string }[][] | null>(null);

  useEffect(() => {
    let iptal = false;
    setParcalar(null);
    if (renkli && dil) {
      renklendir(satirlar.join("\n"), dil)
        .then((p) => { if (!iptal) setParcalar(p); })
        .catch(() => { if (!iptal) setParcalar(null); });
    }
    return () => { iptal = true; };
  }, [satirlar, dil, renkli]);

  const genislik = String(satirlar.length).length;
  return (
    <div className="min-w-max py-2 font-mono text-[12.5px] leading-[1.6]">
      {!renkli && dil && <p className="px-4 pb-2 text-[11px] text-soluk">{t("renklendirmeKapali")}</p>}
      {satirlar.map((satir, i) => (
        <div key={i} className="flex hover:bg-yuzey/40">
          <span className="sticky left-0 shrink-0 select-none bg-kod pl-3 pr-4 text-right text-soluk/60" style={{ width: `${genislik + 3}ch` }}>
            {i + 1}
          </span>
          <span className="whitespace-pre pr-6 text-metin">
            {parcalar?.[i]
              ? parcalar[i].map((p, j) => <span key={j} style={p.renk ? { color: p.renk } : undefined}>{p.icerik}</span>)
              : satir || " "}
          </span>
        </div>
      ))}
    </div>
  );
});
