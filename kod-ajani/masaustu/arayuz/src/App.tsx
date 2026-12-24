import { useCallback, useEffect, useLayoutEffect, useReducer, useRef, useState, type PointerEvent as IsaretciOlayi } from "react";
import clsx from "clsx";
import { ArrowUp, CircleStop, FileDiff, Folder, FolderOpen, PanelLeftClose, PanelLeftOpen, Plus, Settings, Sparkles, WifiOff } from "lucide-react";
import { dinle, gonder, type Olay } from "./baglanti";
import { BASLANGIC, indirge, turDosyaDegistirdi, type Oge, type Onay, type OnayDurumu } from "./durum";
import { cevir, DilBaglami, sistemDili, type Dil } from "./dil";
import { Akis } from "./bilesenler/Akis";
import { AyarPenceresi, OnayPenceresi, type Ayar } from "./bilesenler/Pencereler";
import { Yazici, type YaziciRef } from "./bilesenler/Yazici";
import { Kalkan, Yazi } from "./bilesenler/Logo";
import { DosyaAgaci } from "./bilesenler/DosyaAgaci";
import { Goruntuleyici, type Sekme } from "./bilesenler/Goruntuleyici";
import { IncelemePaneli, type Inceleme, type IncelemeDosyasi } from "./bilesenler/IncelemePaneli";
import { SohbetListesi, type SohbetOzeti } from "./bilesenler/SohbetListesi";
import { kisayol } from "./kisayol";
import { anmaMetni, mesajaEkle } from "./agac";
import { AKTARIM_BOS, aktarimOlayi, type Aktarim } from "./egitim";
import { etkinSecim, mesajKomutu, secimCoz, yenidenDeneKomutu, type ModelSecimi } from "./modelSecimi";

const SOHBET_GENISLIK_ANAHTARI = "airgap.sohbetGenislik";
const MODEL_SECIMI_ANAHTARI = "airgap.modelSecimi";

function kayitliSecim(): ModelSecimi {
  try {
    return secimCoz(localStorage.getItem(MODEL_SECIMI_ANAHTARI));
  } catch {
    return "ana";
  }
}
const SOHBET_EN_AZ = 340; // px
const GORUNTULEYICI_EN_AZ = 320; // px

function kayitliGenislik(): number {
  try {
    const n = Number(localStorage.getItem(SOHBET_GENISLIK_ANAHTARI));
    return n >= SOHBET_EN_AZ ? n : 460;
  } catch {
    return 460;
  }
}

/** Sohbet kartlarindan ve agactan gelen yol: "./a\\b.py" -> "a/b.py". */
function yolDuzelt(yol: string): string {
  return yol.trim().replace(/\\/g, "/").replace(/^(\.\/)+/, "").replace(/\/+$/, "");
}

type Proje = { klasor: string; ad: string };
type Soru = { baslik: string; ayrinti: string; dugme: string; evet: () => void };
type Saglik = { ollama: boolean | null; surum?: string };
type Ceviri = (a: Parameters<typeof cevir>[1], d?: Record<string, string | number>) => string;

export function App() {
  const [durum, olayIsle] = useReducer(indirge, BASLANGIC);
  const [proje, setProje] = useState<Proje | null>(null);
  const [projeler, setProjeler] = useState<Proje[]>([]);
  const [model, setModel] = useState("");
  // Ajanin su an calistigi model (yedege gecince degisir); ajan calismiyorsa null ve ayardaki model gosterilir.
  const [aktif, setAktif] = useState<{ model: string; yedek: boolean; ana: string; turIci: boolean } | null>(null);
  const [yedekModel, setYedekModel] = useState("");
  const [aktarim, setAktarim] = useState<Aktarim>(AKTARIM_BOS);
  // Mesaj kutusundaki Ana / Yedek anahtari: "yedek" iken istek ana modele hic ugramaz.
  const [secim, setSecimHam] = useState<ModelSecimi>(kayitliSecim);
  const setSecim = (s: ModelSecimi) => {
    setSecimHam(s);
    try { localStorage.setItem(MODEL_SECIMI_ANAHTARI, s); } catch { /* gizli pencere: yalniz bu oturum */ }
  };
  const [dilAyari, setDilAyari] = useState("");
  const [saglik, setSaglik] = useState<Saglik>({ ollama: null });
  const [bagli, setBagli] = useState(true);
  const [klasorYok, setKlasorYok] = useState(false);
  const [ayar, setAyar] = useState<Ayar | null>(null);
  const [soru, setSoru] = useState<Soru | null>(null);
  const [sohbetler, setSohbetler] = useState<{ aktif: string | null; liste: SohbetOzeti[] }>({ aktif: null, liste: [] });
  const [kenar, setKenar] = useState(() => window.innerWidth > 900);
  const [girdi, setGirdi] = useState("");
  const [dosyalar, setDosyalar] = useState<string[] | null>(null);
  const [dosyalarKesildi, setDosyalarKesildi] = useState(false);
  const [sekmeler, setSekmeler] = useState<Sekme[]>([]);
  const [aktifSekme, setAktifSekme] = useState<string | null>(null);
  const [sohbetGenislik, setSohbetGenislik] = useState(kayitliGenislik);
  const [inceleme, setInceleme] = useState<Inceleme | null>(null);
  const [tazele, tazeleIste] = useReducer((x: number) => x + 1, 0); // ajan dosya degistirdi: agac ve sekmeler yenilensin
  const sekmelerRef = useRef<Sekme[]>([]);
  sekmelerRef.current = sekmeler;
  const govdeRef = useRef<HTMLDivElement>(null);
  const [, yenile] = useReducer((x: number) => x + 1, 0);
  const akisRef = useRef<HTMLDivElement>(null);
  const altta = useRef(true);
  const yaziciRef = useRef<YaziciRef>(null);
  const klasorRef = useRef<string | null>(null);

  const dil: Dil = dilAyari === "tr" || dilAyari === "en" ? dilAyari : sistemDili();
  const t: Ceviri = (a, d) => cevir(dil, a, d);

  const olay = useCallback((o: Olay) => {
    switch (o.tur) {
      case "klasor":
        if (klasorRef.current !== String(o.klasor)) {
          // baska proje: oneriler/agac yeniden alinir, eski projenin sekmeleri kapanir
          setDosyalar(null);
          setSekmeler([]);
          setAktifSekme(null);
          setInceleme(null);
        }
        klasorRef.current = String(o.klasor);
        setAktif(null); // klasor degisince ajan yeniden (ana modelle) baslar
        setProje({ klasor: String(o.klasor), ad: String(o.ad) });
        setKlasorYok(false);
        return;
      case "klasor_yok":
        setProje(null);
        setKlasorYok(true);
        return;
      case "projeler":
        setProjeler(Array.isArray(o.liste) ? (o.liste as Proje[]) : []);
        return;
      case "dosyalar":
        if (String(o.klasor) === klasorRef.current) {
          setDosyalar(Array.isArray(o.liste) ? (o.liste as string[]) : []);
          setDosyalarKesildi(Boolean(o.kesildi));
        }
        return;
      case "dosya_icerik":
        if (String(o.klasor) !== klasorRef.current) return;
        setSekmeler((ss) => ss.map((s) => (s.yol === String(o.yol)
          ? {
              ...s,
              yukleniyor: false,
              icerik: typeof o.icerik === "string" ? o.icerik : undefined,
              hata: o.hata ? String(o.hata) : undefined,
              boyut: Number(o.boyut) || undefined,
            }
          : s)));
        return;
      case "dosya_silindi":
        // Agactan silindi: acik sekmesi kapanir, agac yenilenir.
        if (String(o.klasor) !== klasorRef.current) return;
        setSekmeler((ss) => ss.filter((s) => s.yol !== String(o.yol) && !(o.klasor_mu && s.yol.startsWith(String(o.yol) + "/"))));
        tazeleIste();
        return;
      case "tur_bitti":
      case "geri_alindi":
      case "dosya_geri_alindi":
        tazeleIste();
        break; // akista da islenir
      case "inceleme":
        // Yalniz bekleyen istegin cevabi alinir (oturum incelemesinde son kaydi ajan belirler).
        setInceleme((i) => (i && i.yukleniyor && i.nokta === String(o.nokta) && (!i.son || i.son === String(o.son))
          ? {
              ...i,
              yukleniyor: false,
              son: o.son ? String(o.son) : i.son,
              dosyalar: Array.isArray(o.dosyalar) ? (o.dosyalar as IncelemeDosyasi[]) : undefined,
              hata: o.hata ? String(o.hata) : undefined,
            }
          : i));
        return;
      case "geri_donuldu":
        // Mesaja geri donuldu: o mesaj duzenlenip yeniden gonderilebilsin diye kutuya geri konur.
        setGirdi(String(o.metin ?? ""));
        setInceleme(null);
        tazeleIste();
        requestAnimationFrame(() => yaziciRef.current?.odakla());
        return;
      case "model":
        setModel(String(o.model));
        if (o.yedek_model !== undefined) setYedekModel(String(o.yedek_model ?? ""));
        setAktif(null); // ayar degisti ya da sayfa yeniden baglandi; ajan calisiyorsa aktif_model hemen ardindan gelir
        return;
      case "egitim_aktarim":
        setAktarim((a) => aktarimOlayi(a, o));
        return;
      case "aktif_model":
        setAktif({ model: String(o.model ?? ""), yedek: Boolean(o.yedek), ana: String(o.ana ?? ""), turIci: Boolean(o.tur_ici) });
        return;
      case "surec_bitti":
        setAktif(null);
        break; // akista hata satiri olarak da gorunsun
      case "dil":
        setDilAyari(String(o.dil ?? ""));
        return;
      case "saglik":
        setSaglik({ ollama: Boolean(o.ollama), surum: o.surum ? String(o.surum) : undefined });
        return;
      case "sohbetler":
        setSohbetler({
          aktif: o.aktif ? String(o.aktif) : null,
          liste: Array.isArray(o.liste) ? (o.liste as SohbetOzeti[]) : [],
        });
        return;
      case "ayarlar":
        setAyar(o.ayar as Ayar);
        return;
    }
    olayIsle(o);
  }, []);

  useEffect(() => dinle(olay, () => olayIsle({ tur: "_sifirla" }), setBagli), [olay]);
  useEffect(() => { document.title = proje ? `${proje.ad} · Airgap` : "Airgap"; }, [proje]);
  useEffect(() => { document.documentElement.lang = dil; }, [dil]);

  // Calisirken gecen sureyi gostermek icin saniyede bir yeniden ciz.
  useEffect(() => {
    if (!durum.mesgul) return;
    const z = setInterval(yenile, 1000);
    return () => clearInterval(z);
  }, [durum.mesgul]);

  // Kullanici asagidaysa yeni cikti geldikce asagida kal.
  useLayoutEffect(() => {
    const a = akisRef.current;
    if (a && altta.current) a.scrollTop = a.scrollHeight;
  }, [durum.ogeler]);

  // Proje acilinca dosya agaci icin liste istenir (onceden yalniz "@" yazilinca isteniyordu).
  useEffect(() => {
    if (proje && dosyalar === null) void gonder({ tur: "dosya_listesi" });
  }, [proje, dosyalar]);

  // Tur bitti ya da geri alindi: dosyalar degismis olabilir. Gecmis yeniden yuklenirken art arda gelen
  // olaylar tek istege iner.
  useEffect(() => {
    if (!tazele) return;
    const z = setTimeout(() => {
      if (!klasorRef.current) return;
      void gonder({ tur: "dosya_listesi" });
      for (const s of sekmelerRef.current) void gonder({ tur: "dosya_oku", yol: s.yol });
    }, 300);
    return () => clearTimeout(z);
  }, [tazele]);

  const dosyaAc = (ham: string) => {
    const yol = yolDuzelt(ham);
    if (!yol || !proje) return;
    setSekmeler((ss) => (ss.some((s) => s.yol === yol) ? ss.map((s) => (s.yol === yol ? { ...s, yukleniyor: true } : s)) : [...ss, { yol, yukleniyor: true }]));
    setAktifSekme(yol);
    void gonder({ tur: "dosya_oku", yol });
  };

  // Kapatma guncel listeden yapilir (art arda hizli kapatmada eski liste kullanilmasin); etkin sekme
  // kapandiysa asagidaki etki ayni siradaki (yoksa bir onceki) sekmeyi secer.
  const kapananSira = useRef(0);
  const sekmeKapat = (yol: string) =>
    setSekmeler((ss) => {
      const i = ss.findIndex((s) => s.yol === yol);
      if (i < 0) return ss;
      kapananSira.current = i;
      return ss.filter((_, j) => j !== i);
    });
  useEffect(() => {
    if (aktifSekme !== null && !sekmeler.some((s) => s.yol === aktifSekme)) {
      setAktifSekme(sekmeler[Math.min(kapananSira.current, sekmeler.length - 1)]?.yol ?? null);
    }
  }, [sekmeler, aktifSekme]);

  const yenidenYukle = (yol: string) => {
    setSekmeler((ss) => ss.map((s) => (s.yol === yol ? { ...s, yukleniyor: true } : s)));
    void gonder({ tur: "dosya_oku", yol });
  };

  const sohbeteEkle = (yol: string) => {
    setGirdi((g) => mesajaEkle(g, anmaMetni(yolDuzelt(yol))));
    requestAnimationFrame(() => yaziciRef.current?.odakla());
  };

  // Goruntuleyici ile sohbet arasindaki ayirici: surukleyerek ya da ok tuslariyla sohbet genisligi.
  const genislikAyarla = (w: number, kaydet: boolean) => {
    const toplam = govdeRef.current?.clientWidth ?? window.innerWidth;
    const yeni = Math.round(Math.min(Math.max(w, SOHBET_EN_AZ), Math.max(SOHBET_EN_AZ, toplam - GORUNTULEYICI_EN_AZ)));
    setSohbetGenislik(yeni);
    if (kaydet) {
      try { localStorage.setItem(SOHBET_GENISLIK_ANAHTARI, String(yeni)); } catch { /* depo kapali */ }
    }
  };
  const ayiriciSurukle = (e: IsaretciOlayi<HTMLDivElement>) => {
    const govde = govdeRef.current;
    if (!govde) return;
    e.preventDefault();
    const hedef = e.currentTarget;
    hedef.setPointerCapture(e.pointerId);
    const sag = govde.getBoundingClientRect().right;
    let son = sohbetGenislik;
    const hareket = (ev: PointerEvent) => { son = sag - ev.clientX; genislikAyarla(son, false); };
    const bitir = () => {
      genislikAyarla(son, true);
      hedef.removeEventListener("pointermove", hareket);
      hedef.removeEventListener("pointerup", bitir);
      hedef.removeEventListener("pointercancel", bitir);
    };
    hedef.addEventListener("pointermove", hareket);
    hedef.addEventListener("pointerup", bitir);
    hedef.addEventListener("pointercancel", bitir);
  };
  const goruntuleyiciAcik = sekmeler.length > 0;

  // Faz 3: gozden gecirme, dosya bazinda geri alma ve mesaja geri donme
  const incele = (nokta: string, son: string | undefined, kapsam: Inceleme["kapsam"]) => {
    setInceleme({ kapsam, nokta, son, yukleniyor: true });
    void gonder({ tur: "inceleme", nokta, son: son ?? null });
  };
  // Sohbetteki ilk degisiklikli turun oncesi: oturum incelemesi buradan bugunku duruma bakar.
  const oturumBaslangici = durum.ogeler.find((x): x is Extract<Oge, { k: "geri" }> => x.k === "geri" && x.tip === "tur")?.nokta;
  // Mesaja geri donme ve "duzenle ve yeniden gonder" ayni akistir: mesajdan oncesine donulur, mesaj kutuya gelir.
  const noktayaDon = (o: Extract<Oge, { k: "kullanici" }>, baslik: "noktayaDonBaslik" | "duzenleBaslik" = "noktayaDonBaslik") => {
    if (!o.nokta || durum.mesgul) return;
    const nokta = o.nokta;
    const ozet = o.metin.length > 300 ? o.metin.slice(0, 300) + "…" : o.metin;
    setSoru({
      baslik: t(baslik),
      ayrinti: t("noktayaDonAyrinti", { metin: ozet }),
      dugme: t(baslik === "duzenleBaslik" ? "duzenle" : "geriDon"),
      evet: () => void gonder({ tur: "noktaya_don", nokta }),
    });
  };
  // Son yaniti yeniden iste: o turda dosya degistiyse once sorulur (degisiklikler geri alinir).
  const yenidenDene = (o: Extract<Oge, { k: "kullanici" }>) => {
    if (!o.nokta || durum.mesgul) return;
    const nokta = o.nokta;
    const gonderYeniden = () => void gonder(yenidenDeneKomutu(nokta, secim, yedekModel));
    if (!turDosyaDegistirdi(durum.ogeler, nokta)) return gonderYeniden();
    setSoru({ baslik: t("yenidenDeneBaslik"), ayrinti: t("yenidenDeneAyrinti"), dugme: t("yenidenDene"), evet: gonderYeniden });
  };
  const sohbetSil = (s: SohbetOzeti) =>
    setSoru({
      baslik: t("sohbetSilBaslik"),
      ayrinti: t("sohbetSilAyrinti", { ad: s.baslik || t("adsizSohbet") }),
      dugme: t("sil"),
      evet: () => void gonder({ tur: "sohbet_sil", id: s.id }),
    });

  const dosyaSil = (yol: string, klasor = false) =>
    setSoru({
      baslik: t(klasor ? "klasorSilBaslik" : "dosyaSilBaslik"),
      ayrinti: t(klasor ? "klasorSilAyrinti" : "dosyaSilAyrinti", { yol }),
      dugme: t("sil"),
      evet: () => void gonder({ tur: "dosya_sil", yol }),
    });

  const gonderMesaj = (metin = girdi) => {
    const m = metin.trim();
    if (!m || durum.mesgul) return;
    setGirdi("");
    altta.current = true;
    void gonder(mesajKomutu(m, secim, yedekModel));
  };

  const onayla = (onay: Onay, yanit: OnayDurumu) => {
    olayIsle({ tur: "_onayla", id: onay.id, yanit });
    void gonder({ tur: "onay", id: onay.id, yanit });
  };

  const geriAl = (o: Extract<Oge, { k: "geri" }>) => {
    if (durum.mesgul) return;
    const dugme = t(o.tip === "tur" ? "buTuruGeriAl" : "yenidenUygula");
    setSoru({
      baslik: `${dugme}?`,
      ayrinti:
        o.dosyalar.slice(0, 15).map((f) => `• ${f.yol}`).join("\n") +
        (o.dosyalar.length > 15 ? "\n" + t("dosyaDaha", { n: o.dosyalar.length - 15 }) : "") +
        "\n\n" + t("geriAlAyrinti"),
      dugme: t("devamEt"),
      evet: () => void gonder({ tur: "geri_al", nokta: o.nokta }),
    });
  };

  const yeniSohbet = () => {
    if (!proje) return;
    if (durum.mesgul) {
      setSoru({ baslik: t("yeniSohbet"), ayrinti: t("yeniSohbetSoru"), dugme: t("durdurBaslat"), evet: () => void gonder({ tur: "yeni" }) });
    } else void gonder({ tur: "yeni" });
  };

  // Klavye kisayollari (kisayol.ts): Esc durdur, Ctrl+N yeni sohbet, Ctrl+B kenar cubugu. Dinleyici bir kez
  // kurulur; guncel durum ve islevler ref ile okunur.
  const kisayolRef = useRef({ mesgul: false, yeniSohbet, setKenar });
  kisayolRef.current = { mesgul: durum.mesgul, yeniSohbet, setKenar };
  useEffect(() => {
    const tus = (e: KeyboardEvent) => {
      const r = kisayolRef.current;
      const k = kisayol(e, { mesgul: r.mesgul, pencereAcik: !!document.querySelector("dialog[open]") });
      if (!k) return;
      e.preventDefault();
      if (k === "durdur") void gonder({ tur: "dur" });
      else if (k === "yeniSohbet") r.yeniSohbet();
      else r.setKenar((x) => !x);
    };
    window.addEventListener("keydown", tus);
    return () => window.removeEventListener("keydown", tus);
  }, []);

  const sn = Math.max(0, Math.floor((Date.now() - durum.sonCikti) / 1000));
  const durumYazisi = !durum.mesgul
    ? null
    : durum.asama === "onay"
      ? t("onayBekliyor")
      : durum.asama === "komut"
        ? t("komutCalisiyor", { sn })
        : sn >= 5 ? t("modelYaziyor", { sn }) : t("modelCalisiyor", { sn });
  const bos = durum.ogeler.length === 0;

  return (
    <DilBaglami.Provider value={dil}>
      <div className="flex h-full bg-zemin text-metin">
        {/* ------------------------------------------------ kenar cubugu */}
        <aside className={clsx("flex shrink-0 flex-col overflow-hidden border-r border-kenar-2 bg-derin transition-[width] duration-300 ease-out", kenar ? "w-[264px]" : "w-0 border-r-0")}>
          <div className="flex items-center gap-2.5 px-4 pb-4 pt-4">
            <Kalkan boyut={30} />
            <div className="leading-none">
              <Yazi className="text-[15px]" />
              <div className="mt-1 font-mono text-[10px] tracking-wide text-soluk">local · private · gated</div>
            </div>
          </div>
          <div className="px-3">
            <button type="button" onClick={yeniSohbet} disabled={!proje} className="dugme w-full justify-start" title={t("yeniSohbetIpucu")}>
              <Plus size={15} className="text-vurgu" />{t("yeniSohbet")}
              <span className="ml-auto font-mono text-[10px] text-soluk/70">Ctrl+N</span>
            </button>
          </div>
          <div className="mt-6 flex items-center justify-between px-4 font-mono text-[10.5px] uppercase tracking-[0.16em] text-soluk">
            {t("projeler")}
            <button type="button" onClick={() => void gonder({ tur: "klasor_sec" })} className="rounded p-1 transition hover:bg-yuzey hover:text-vurgu" title={t("klasorAc")} aria-label={t("klasorAc")}>
              <FolderOpen size={14} />
            </button>
          </div>
          <nav className={clsx("mt-1.5 space-y-0.5 overflow-y-auto px-2", proje ? "max-h-[18%] shrink-0" : "flex-1")}>
            {projeler.map((p) => {
              const secili = proje && p.klasor === proje.klasor;
              return (
                <button
                  key={p.klasor}
                  type="button"
                  title={p.klasor}
                  disabled={durum.mesgul && !secili}
                  onClick={() => !secili && void gonder({ tur: "klasor_ac", klasor: p.klasor })}
                  className={clsx(
                    "group relative flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition disabled:opacity-40",
                    secili ? "bg-yuzey text-parlak" : "text-soluk hover:bg-yuzey/60 hover:text-metin",
                  )}
                >
                  {secili && <span className="absolute inset-y-1.5 left-0 w-[2px] rounded-full bg-vurgu shadow-[0_0_8px_#00ff41]" />}
                  <Folder size={14} className={secili ? "text-vurgu" : "opacity-70"} />
                  <span className="truncate">{p.ad}</span>
                </button>
              );
            })}
            {!projeler.length && <p className="px-2.5 py-2 text-xs text-soluk">{t("projeYok")}</p>}
          </nav>
          {proje && sohbetler.liste.length > 0 && (
            <div className="mt-4 flex max-h-[30%] shrink-0 flex-col border-t border-kenar-2 pt-3">
              <div className="px-4 font-mono text-[10.5px] uppercase tracking-[0.16em] text-soluk">{t("sohbetler")}</div>
              <div className="min-h-0 overflow-y-auto">
                <SohbetListesi
                  liste={sohbetler.liste}
                  aktif={sohbetler.aktif}
                  mesgul={durum.mesgul}
                  ac={(id) => void gonder({ tur: "sohbet_ac", id })}
                  adlandir={(id, baslik) => void gonder({ tur: "sohbet_adlandir", id, baslik })}
                  sil={sohbetSil}
                />
              </div>
            </div>
          )}
          {proje && (
            <div className="mt-4 flex min-h-0 flex-1 flex-col border-t border-kenar-2 pt-3">
              <DosyaAgaci
                key={proje.klasor}
                dosyalar={dosyalar}
                kesildi={dosyalarKesildi}
                seciliYol={aktifSekme}
                ac={dosyaAc}
                ekle={sohbeteEkle}
                sil={dosyaSil}
                mesgul={durum.mesgul}
                yenile={() => void gonder({ tur: "dosya_listesi" })}
              />
            </div>
          )}
          <div className="space-y-2.5 border-t border-kenar-2 p-3">
            <button type="button" onClick={() => void gonder({ tur: "ayar_al" })} className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] text-soluk transition hover:bg-yuzey hover:text-metin">
              <Settings size={15} />{t("ayarlar")}
            </button>
            <div className="flex flex-wrap gap-1.5 px-1">
              <span className="cip">● cloud: 0</span>
              <span className="cip">● api keys: 0</span>
              <span className="cip">● telemetry: 0</span>
            </div>
            <div className="flex items-center justify-between gap-2 px-1.5 font-mono text-[10.5px] text-soluk">
              <span className="flex min-w-0 items-center gap-1.5" title={aktif?.yedek ? t(aktif.turIci ? "turIciYedekIpucu" : "yedekIpucu", { ana: aktif.ana }) : t("aktifModel")}>
                <span className={clsx("truncate", aktif?.yedek && "text-uyari")}>{aktif?.model || model}</span>
                {aktif?.yedek && (
                  <span className="shrink-0 rounded border border-uyari/50 bg-uyari/10 px-1 py-px text-[9.5px] uppercase tracking-wide text-uyari">
                    {t("yedekEtiket")}
                  </span>
                )}
              </span>
              <span className={clsx("flex shrink-0 items-center gap-1", saglik.ollama === false && "text-sil")} title={saglik.surum ? `ollama ${saglik.surum}` : undefined}>
                <span className={clsx("h-1.5 w-1.5 rounded-full", saglik.ollama ? "bg-vurgu shadow-[0_0_6px_#00ff41]" : saglik.ollama === false ? "bg-sil" : "bg-soluk")} />
                {saglik.ollama === false ? t("ollamaKapali") : t("ollamaAcik")}
              </span>
            </div>
          </div>
        </aside>

        {/* ------------------------------------------------ ana alan */}
        <main className="izgara relative flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 shrink-0 items-center gap-2 border-b border-kenar-2 bg-zemin/70 px-3 backdrop-blur">
            <button type="button" onClick={() => setKenar(!kenar)} className="rounded-md p-1.5 text-soluk transition hover:bg-yuzey hover:text-metin" title={t("kenarIpucu")} aria-label={t("kenarIpucu")}>
              {kenar ? <PanelLeftClose size={17} /> : <PanelLeftOpen size={17} />}
            </button>
            {!kenar && <Kalkan boyut={20} />}
            <div className="min-w-0 truncate text-[13px]">
              <span className="font-medium text-parlak">{proje?.ad ?? t("klasorSecilmedi")}</span>
              {proje && <span className="ml-2 hidden font-mono text-[11px] text-soluk md:inline">{proje.klasor}</span>}
            </div>
            <span className="flex-1" />
            {!bagli && <span className="flex items-center gap-1 text-xs text-sil"><WifiOff size={13} />{t("baglantiKoptu")}</span>}
            {oturumBaslangici && (
              <button
                type="button"
                disabled={durum.mesgul}
                onClick={() => (inceleme ? setInceleme(null) : incele(oturumBaslangici, undefined, "oturum"))}
                title={t("incelemeOturum")}
                className={clsx("dugme", inceleme && "border-vurgu/50 text-parlak")}
              >
                <FileDiff size={14} className="text-vurgu" />{t("degisiklikler")}
              </button>
            )}
          </header>

          {saglik.ollama === false && (
            <div className="mx-auto mt-3 w-full max-w-3xl px-5">
              <div className="rounded-lg border border-sil/40 bg-sil/10 px-3 py-2 text-[13px] text-sil">{t("ollamaKapaliUyari")}</div>
            </div>
          )}

          {inceleme && <IncelemePaneli inceleme={inceleme} kapat={() => setInceleme(null)} ac={(yol) => { setInceleme(null); dosyaAc(yol); }} />}
          {/* gozden gecirme acikken gizlenir (kaldirilmaz): kapaninca sohbet ve kaydirma yeri yerinde kalir */}
          <div ref={govdeRef} className={clsx("flex min-h-0 flex-1", inceleme && "hidden")}>
          {goruntuleyiciAcik && (
            <>
              <Goruntuleyici
                sekmeler={sekmeler}
                aktif={aktifSekme}
                sec={setAktifSekme}
                kapat={sekmeKapat}
                ekle={sohbeteEkle}
                goster={(yol) => void gonder({ tur: "goster", yol })}
                yenidenYukle={yenidenYukle}
              />
              <div
                role="separator"
                aria-orientation="vertical"
                aria-label={t("boyutlandir")}
                tabIndex={0}
                onPointerDown={ayiriciSurukle}
                onDoubleClick={() => genislikAyarla(460, true)}
                onKeyDown={(e) => {
                  if (e.key === "ArrowLeft") { e.preventDefault(); genislikAyarla(sohbetGenislik + 32, true); }
                  if (e.key === "ArrowRight") { e.preventDefault(); genislikAyarla(sohbetGenislik - 32, true); }
                }}
                className="w-1 shrink-0 cursor-col-resize bg-kenar-2 transition hover:bg-vurgu/50 focus:bg-vurgu/60 focus:outline-none"
              />
            </>
          )}
          <div
            className="@container flex min-w-0 flex-col"
            style={goruntuleyiciAcik ? { width: `min(${sohbetGenislik}px, calc(100% - ${GORUNTULEYICI_EN_AZ}px))`, minWidth: 300, flex: "none" } : { flex: 1 }}
          >
          <div ref={akisRef} className="flex-1 overflow-y-auto" onScroll={(e) => {
            const a = e.currentTarget;
            altta.current = a.scrollHeight - a.scrollTop - a.clientHeight < 120;
          }}>
            {bos ? (
              <Karsilama proje={proje} klasorYok={klasorYok} t={t} ornek={(m) => { setGirdi(m); yaziciRef.current?.odakla(); }} />
            ) : (
              <Akis ogeler={durum.ogeler} eylemler={{
                onayla,
                geriAl,
                goster: (yol) => void gonder({ tur: "goster", yol }),
                ac: dosyaAc,
                dosyaGeriAl: (nokta, yol) => void gonder({ tur: "dosya_geri_al", nokta, yol }),
                noktayaDon: (o) => noktayaDon(o),
                duzenle: (o) => noktayaDon(o, "duzenleBaslik"),
                yenidenDene,
                incele: (nokta, son) => incele(nokta, son, "tur"),
              }} mesgul={durum.mesgul} />
            )}
          </div>

          {/* ------------------------------------------------ yazma alani */}
          <div className="shrink-0 px-5 pb-4 pt-2">
            <form
              className={clsx(
                "cam mx-auto max-w-3xl rounded-2xl border border-kenar transition duration-200 focus-within:border-vurgu/60 focus-within:shadow-[0_0_0_4px_rgb(0_255_65/0.08),0_0_40px_-12px_rgb(0_255_65/0.45)]",
                durum.mesgul && durum.asama !== "onay" && "tarama",
              )}
              onSubmit={(e) => { e.preventDefault(); gonderMesaj(); }}
            >
              <Yazici
                ref={yaziciRef}
                deger={girdi}
                degistir={setGirdi}
                gonder={() => gonderMesaj()}
                kapali={!proje}
                yerTutucu={proje ? t("yerTutucu") : t("yerTutucuKlasor")}
                dosyalar={dosyalar}
                dosyaIste={() => void gonder({ tur: "dosya_listesi" })}
                altSatir={
                  <div className="flex items-center gap-2 px-3 pb-2.5 pt-1">
                    <span className={clsx("flex items-center gap-1.5 font-mono text-[11px]", durum.asama === "onay" && durum.mesgul ? "text-uyari" : durumYazisi ? "text-vurgu" : "text-soluk")}>
                      {durumYazisi && <span className={clsx("inline-block h-3 w-1.5", durum.asama === "onay" ? "bg-uyari" : "animate-imlec bg-vurgu")} />}
                      {durumYazisi ?? t("ipucu")}
                    </span>
                    <span className="flex-1" />
                    {yedekModel && <ModelAnahtari secim={etkinSecim(secim, yedekModel)} yedekModel={yedekModel} anaModel={model} degistir={setSecim} t={t} />}
                    {durum.mesgul ? (
                      <button type="button" onClick={() => void gonder({ tur: "dur" })} className="dugme" title={t("durdurIpucu")}><CircleStop size={15} className="text-sil" />{t("durdur")}<span className="font-mono text-[10px] text-soluk/70">Esc</span></button>
                    ) : (
                      <button type="submit" disabled={!girdi.trim() || !proje} className="flex h-8 w-8 items-center justify-center rounded-full bg-vurgu text-derin shadow-[0_0_18px_-2px_rgb(0_255_65/0.7)] transition hover:scale-105 hover:bg-[#33ff67] disabled:scale-100 disabled:bg-kenar disabled:text-soluk disabled:shadow-none" aria-label={t("gonder")}>
                        <ArrowUp size={17} strokeWidth={2.5} />
                      </button>
                    )}
                  </div>
                }
              />
            </form>
          </div>
          </div>
          </div>
        </main>

        <AyarPenceresi
          ayar={ayar}
          kapat={() => { setAyar(null); setAktarim((a) => (a.durum === "bitti" || a.durum === "hata" ? AKTARIM_BOS : a)); }}
          kaydet={(a) => { void gonder({ tur: "ayar_kaydet", ayar: a }); setAyar(null); }}
          aktarim={aktarim}
          disaAktar={() => { setAktarim({ durum: "secim" }); void gonder({ tur: "egitim_aktar" }); }}
        />
        <OnayPenceresi soru={soru} kapat={() => setSoru(null)} />
      </div>
    </DilBaglami.Provider>
  );
}

function Karsilama({ proje, klasorYok, ornek, t }: { proje: Proje | null; klasorYok: boolean; ornek: (m: string) => void; t: Ceviri }) {
  const ornekler = [t("ornek1"), t("ornek2"), t("ornek3")];
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-6 py-10 text-center">
      <div className="relative mb-6 animate-yuzme">
        <div className="isinma absolute inset-0 -z-10 scale-150 rounded-full bg-vurgu/20 blur-3xl" />
        <Kalkan boyut={96} canli />
      </div>
      <Yazi className="yazi-parilti text-[34px]" />
      <p className="mt-2 font-mono text-[14px] text-vurgu">
        {t("slogan")}<span className="animate-imlec">_</span>
      </p>
      <p className="mt-2 font-mono text-[11.5px] text-soluk">$ {t("ozellikler")}</p>

      {proje ? (
        <>
          <h1 className="mt-10 text-[17px] font-semibold text-parlak">{t("karsilamaBaslik", { ad: proje.ad })}</h1>
          <p className="mt-1.5 max-w-md text-[13px] leading-relaxed text-soluk">{t("karsilamaAlt", { ad: proje.ad })}</p>
          <div className="mt-6 grid w-full max-w-2xl gap-2.5 @xl:grid-cols-3">
            {ornekler.map((m, i) => (
              <button
                key={m}
                type="button"
                onClick={() => ornek(m)}
                style={{ animationDelay: `${120 + i * 70}ms` }}
                className="cam group animate-gir rounded-xl border border-kenar p-3.5 text-left text-[13px] leading-snug text-soluk transition duration-200 hover:-translate-y-0.5 hover:border-vurgu/50 hover:text-metin hover:shadow-[0_8px_30px_-12px_rgb(0_255_65/0.45)]"
              >
                <Sparkles size={14} className="mb-2 text-vurgu/70 transition group-hover:text-vurgu" />
                {m}
              </button>
            ))}
          </div>
        </>
      ) : (
        <>
          <h1 className="mt-10 text-[17px] font-semibold text-parlak">{t("klasorBaslik")}</h1>
          <p className="mt-1.5 max-w-md text-[13px] text-soluk">{klasorYok ? t("klasorAlt") : t("baglaniyor")}</p>
          <button type="button" onClick={() => void gonder({ tur: "klasor_sec" })} className="dugme-ana mt-6"><FolderOpen size={15} />{t("klasorSec")}</button>
        </>
      )}
    </div>
  );
}

/** Mesaj kutusundaki Ana / Yedek gecis dugmesi: tek tikla secilir; yedek tanimli degilse "Yedek" kapali. */
function ModelAnahtari({ secim, yedekModel, anaModel, degistir, t }: {
  secim: ModelSecimi; yedekModel: string; anaModel: string; degistir: (s: ModelSecimi) => void; t: Ceviri;
}) {
  const secenekler: [ModelSecimi, string, string][] = [
    ["ana", t("anaSecim"), t("anaSecimIpucu", { model: anaModel })],
    ["yedek", t("yedekSecim"), yedekModel ? t("yedekSecimIpucu", { model: yedekModel }) : t("yedekTanimsiz")],
  ];
  return (
    <div role="radiogroup" aria-label={t("modelAnahtari")} title={t("modelAnahtari")}
      className="flex shrink-0 items-center rounded-full border border-kenar bg-derin/60 p-0.5 font-mono text-[10.5px] uppercase tracking-wide">
      {secenekler.map(([deger, ad, ipucu]) => (
        <button
          key={deger}
          type="button"
          role="radio"
          aria-checked={secim === deger}
          disabled={deger === "yedek" && !yedekModel}
          title={ipucu}
          onClick={() => degistir(deger)}
          className={clsx(
            "rounded-full px-2 py-0.5 transition disabled:cursor-not-allowed disabled:opacity-40",
            secim === deger
              ? deger === "yedek" ? "bg-uyari/15 text-uyari" : "bg-vurgu/15 text-vurgu"
              : "text-soluk hover:text-metin",
          )}
        >
          {ad}
        </button>
      ))}
    </div>
  );
}
