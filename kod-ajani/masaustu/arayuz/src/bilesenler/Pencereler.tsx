import { useEffect, useRef, useState, type ReactNode } from "react";
import clsx from "clsx";
import { Download, X } from "lucide-react";
import { useT } from "../dil";
import { Kalkan } from "./Logo";
import { baglamSecenekleri, kelimeleriAyristir, kelimeleriYaz } from "../modelSecimi";
import { aktarimMesgul, type Aktarim } from "../egitim";

export type Ayar = {
  model: string;
  yedek_model: string;
  gomme: string;
  harita_butcesi: number;
  dusunme: string;
  maks_adim: number;
  baglam_boyutu: number;
  on_doldurma: boolean;
  on_yonlendirici: boolean;
  yonlendirme_kelimeleri: string[];
  korumali: boolean;
  korumali_imaj: string;
  dil: string;
};

function Pencere({ acik, kapat, baslik, children }: { acik: boolean; kapat: () => void; baslik: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const t = useT();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (acik && !d.open) d.showModal();
    if (!acik && d.open) d.close();
  }, [acik]);
  return (
    <dialog
      ref={ref}
      onClose={kapat}
      onClick={(e) => { if (e.target === ref.current) kapat(); }}
      className="m-auto w-[min(460px,92vw)] animate-gir rounded-2xl border border-kenar bg-yuzey p-0 text-metin shadow-[0_30px_80px_-20px_rgb(0_0_0/0.9),0_0_0_1px_rgb(0_255_65/0.08)] backdrop:bg-black/60 backdrop:backdrop-blur-sm"
    >
      <div className="flex items-center gap-2.5 border-b border-kenar-2 px-5 py-3.5">
        <Kalkan boyut={18} />
        <h2 className="flex-1 text-[15px] font-semibold text-parlak">{baslik}</h2>
        <button type="button" onClick={kapat} className="rounded-md p-1 text-soluk transition hover:bg-yuzey-2 hover:text-metin" aria-label={t("kapat")}><X size={16} /></button>
      </div>
      <div className="max-h-[calc(90vh-4rem)] overflow-y-auto px-5 py-4">{children}</div>
    </dialog>
  );
}

export function AyarPenceresi({ ayar, kapat, kaydet, aktarim, disaAktar }: {
  ayar: Ayar | null; kapat: () => void; kaydet: (a: Partial<Ayar>) => void; aktarim: Aktarim; disaAktar: () => void;
}) {
  const t = useT();
  const [taslak, setTaslak] = useState<Ayar | null>(ayar);
  // Ifadeler yazilirken ayristirilmaz (virgul/satir sonu silinmesin); kaydederken listeye cevrilir.
  const [kelimeMetni, setKelimeMetni] = useState(() => kelimeleriYaz(ayar?.yonlendirme_kelimeleri));
  useEffect(() => {
    setTaslak(ayar);
    setKelimeMetni(kelimeleriYaz(ayar?.yonlendirme_kelimeleri));
  }, [ayar]);
  const alan = (ad: keyof Ayar, deger: string | number | boolean) => setTaslak((x) => (x ? { ...x, [ad]: deger } : x));
  return (
    <Pencere acik={!!ayar} kapat={kapat} baslik={t("ayarlar")}>
      {taslak && (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            kaydet({
              ...taslak,
              model: taslak.model.trim() || ayar!.model,
              yedek_model: (taslak.yedek_model ?? "").trim(),
              gomme: (taslak.gomme ?? "").trim(),
              yonlendirme_kelimeleri: kelimeleriAyristir(kelimeMetni),
            });
          }}
        >
          <Etiket ad={t("model")} ipucu={t("modelIpucu")}>
            <input className="girdi font-mono" value={taslak.model} onChange={(e) => alan("model", e.target.value)} />
          </Etiket>
          <Etiket ad={t("dilAyar")}>
            <select className="girdi" value={taslak.dil} onChange={(e) => alan("dil", e.target.value)}>
              <option value="">{t("dilOtomatik")}</option>
              <option value="tr">Türkçe</option>
              <option value="en">English</option>
            </select>
          </Etiket>
          <details className="group rounded-xl border border-kenar bg-derin/40">
            <summary className="cursor-pointer select-none px-3 py-2.5 text-[13px] text-soluk transition hover:text-metin">{t("gelismis")}</summary>
            <div className="space-y-4 border-t border-kenar-2 p-3">
              <Etiket ad={t("yedekModel")} ipucu={t("yedekModelIpucu")}>
                <input className="girdi font-mono" value={taslak.yedek_model ?? ""} placeholder={t("kapali")} onChange={(e) => alan("yedek_model", e.target.value)} />
              </Etiket>
              <div className="grid grid-cols-2 gap-3">
                <Etiket ad={t("gomme")} ipucu={t("gommeIpucu")}>
                  <input className="girdi font-mono" value={taslak.gomme ?? ""} placeholder="nomic-embed-text" onChange={(e) => alan("gomme", e.target.value)} />
                </Etiket>
                <Etiket ad={t("haritaButcesi")} ipucu={t("haritaButcesiIpucu")}>
                  <input className="girdi font-mono" type="number" min={0} step={100} value={taslak.harita_butcesi ?? 1000}
                    onChange={(e) => alan("harita_butcesi", Math.max(0, Math.round(Number(e.target.value) || 0)))} />
                </Etiket>
              </div>
              <div>
                <Etiket ad={t("dusunme")}>
                  <select className="girdi" value={taslak.dusunme} onChange={(e) => alan("dusunme", e.target.value)}>
                    <option value="">{t("varsayilan")}</option>
                    <option value="kapali">{t("kapali")}</option>
                    <option value="low">{t("dusuk")}</option>
                    <option value="medium">{t("orta")}</option>
                    <option value="high">{t("yuksek")}</option>
                    <option value="uyarlanir">{t("uyarlanir")}</option>
                  </select>
                </Etiket>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Etiket ad={t("maksAdim")}>
                  <input className="girdi font-mono" type="number" min={1} value={taslak.maks_adim} onChange={(e) => alan("maks_adim", Number(e.target.value) || 1)} />
                </Etiket>
                <Etiket ad={t("baglamBoyutu")}>
                  <select className="girdi font-mono" value={taslak.baglam_boyutu} onChange={(e) => alan("baglam_boyutu", Number(e.target.value))}>
                    {baglamSecenekleri(taslak.baglam_boyutu).map((n) => (
                      <option key={n} value={n}>{n.toLocaleString("en-US")}</option>
                    ))}
                  </select>
                </Etiket>
              </div>
              <span className="-mt-2 block text-xs text-soluk">{t("baglamBoyutuIpucu")}</span>
              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-kenar bg-derin/60 p-3 transition hover:border-vurgu/40">
                <input type="checkbox" className="mt-0.5 accent-[#00ff41]" checked={taslak.on_doldurma ?? true} onChange={(e) => alan("on_doldurma", e.target.checked)} />
                <span className="text-[13px]">
                  {t("onDoldurma")}
                  <span className="mt-0.5 block text-xs text-soluk">{t("onDoldurmaIpucu")}</span>
                </span>
              </label>
              <div className="rounded-xl border border-kenar bg-derin/60 transition hover:border-vurgu/40">
                <label className="flex cursor-pointer items-start gap-2.5 p-3">
                  <input type="checkbox" className="mt-0.5 accent-[#00ff41]" checked={taslak.on_yonlendirici ?? true} onChange={(e) => alan("on_yonlendirici", e.target.checked)} />
                  <span className="text-[13px]">
                    {t("onYonlendirici")}
                    <span className="mt-0.5 block text-xs text-soluk">{t("onYonlendiriciIpucu")}</span>
                  </span>
                </label>
                {(taslak.on_yonlendirici ?? true) && (
                  <label className="block space-y-1.5 px-3 pb-3">
                    <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-soluk">{t("yonlendirmeKelimeleri")}</span>
                    <textarea className="girdi min-h-24 resize-y font-mono text-[12px]" rows={4} value={kelimeMetni} onChange={(e) => setKelimeMetni(e.target.value)} spellCheck={false} />
                    <span className="block text-xs text-soluk">{t("yonlendirmeKelimeleriIpucu")}</span>
                  </label>
                )}
              </div>
              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-kenar bg-derin/60 p-3 transition hover:border-vurgu/40">
                <input type="checkbox" className="mt-0.5 accent-[#00ff41]" checked={taslak.korumali} onChange={(e) => alan("korumali", e.target.checked)} />
                <span className="text-[13px]">
                  {t("korumali")}
                  <span className="mt-0.5 block text-xs text-soluk">{t("korumaliIpucu")}</span>
                </span>
              </label>
              {taslak.korumali && (
                <Etiket ad={t("imaj")}>
                  <input className="girdi font-mono" value={taslak.korumali_imaj} onChange={(e) => alan("korumali_imaj", e.target.value)} />
                </Etiket>
              )}
              <div className="space-y-2 rounded-xl border border-kenar bg-derin/60 p-3">
                <button type="button" className="dugme w-full justify-center" onClick={disaAktar} disabled={aktarimMesgul(aktarim)}>
                  <Download size={15} />{t("egitimAktar")}
                </button>
                <span className="block text-xs text-soluk">{t("egitimAktarIpucu")}</span>
                {aktarim.durum !== "bos" && aktarim.durum !== "iptal" && (
                  <span role="status" className={clsx("block whitespace-pre-wrap break-words text-xs",
                    aktarim.durum === "hata" ? "text-sil" : aktarim.durum === "bitti" ? "text-vurgu" : "text-soluk")}>
                    {"metin" in aktarim ? aktarim.metin : aktarim.durum === "secim" ? t("egitimSecim") : t("egitimCalisiyor")}
                  </span>
                )}
              </div>
            </div>
          </details>
          <div className="flex justify-end gap-2 pt-1">
            <button type="button" className="dugme" onClick={kapat}>{t("vazgec")}</button>
            <button type="submit" className="dugme-ana">{t("kaydet")}</button>
          </div>
        </form>
      )}
    </Pencere>
  );
}

function Etiket({ ad, ipucu, children }: { ad: string; ipucu?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-soluk">{ad}</span>
      {children}
      {ipucu && <span className="block text-xs text-soluk">{ipucu}</span>}
    </label>
  );
}

export function OnayPenceresi({ soru, kapat }: { soru: { baslik: string; ayrinti: string; dugme: string; evet: () => void } | null; kapat: () => void }) {
  const t = useT();
  return (
    <Pencere acik={!!soru} kapat={kapat} baslik={soru?.baslik ?? ""}>
      {soru && (
        <>
          <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-soluk">{soru.ayrinti}</p>
          <div className="mt-5 flex justify-end gap-2">
            <button type="button" className="dugme" onClick={kapat}>{t("vazgec")}</button>
            <button type="button" className="dugme-ana" onClick={() => { soru.evet(); kapat(); }}>{soru.dugme}</button>
          </div>
        </>
      )}
    </Pencere>
  );
}
