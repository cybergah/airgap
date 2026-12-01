// Dosya agaci icin saf yardimcilar (React yok; test/agac.test.mjs dogrudan dener).
// Sunucu duz bir goreli yol listesi gonderir ("a/b/c.py"); agac burada kurulur.

export type Dugum = { ad: string; yol: string; klasor: boolean; cocuklar: Dugum[] };
export type Satir = { ad: string; yol: string; klasor: boolean; derinlik: number; acik: boolean };

const karsilastir = (a: Dugum, b: Dugum) =>
  a.klasor !== b.klasor ? (a.klasor ? -1 : 1) : a.ad.localeCompare(b.ad, undefined, { sensitivity: "base", numeric: true });

/** Duz yol listesinden agac: once klasorler, sonra dosyalar; ikisi de ada gore. */
export function agacKur(dosyalar: string[]): Dugum[] {
  const kok: Dugum = { ad: "", yol: "", klasor: true, cocuklar: [] };
  const klasorler = new Map<string, Dugum>([["", kok]]);
  for (const ham of dosyalar) {
    const yol = ham.replace(/\\/g, "/").replace(/^\/+|\/+$/g, "");
    if (!yol) continue;
    const parcalar = yol.split("/");
    let ust = kok;
    for (let i = 0; i < parcalar.length - 1; i++) {
      const kyol = parcalar.slice(0, i + 1).join("/");
      let k = klasorler.get(kyol);
      if (!k) {
        k = { ad: parcalar[i], yol: kyol, klasor: true, cocuklar: [] };
        klasorler.set(kyol, k);
        ust.cocuklar.push(k);
      }
      ust = k;
    }
    if (!ust.cocuklar.some((c) => !c.klasor && c.yol === yol)) {
      ust.cocuklar.push({ ad: parcalar[parcalar.length - 1], yol, klasor: false, cocuklar: [] });
    }
  }
  const sirala = (d: Dugum) => {
    d.cocuklar.sort(karsilastir);
    d.cocuklar.forEach(sirala);
  };
  sirala(kok);
  return kok.cocuklar;
}

/** Ekranda gorunen satirlar: yalniz acik klasorlerin icerigi. */
export function satirlar(agac: Dugum[], acik: ReadonlySet<string>, derinlik = 0): Satir[] {
  const sonuc: Satir[] = [];
  for (const d of agac) {
    const a = d.klasor && acik.has(d.yol);
    sonuc.push({ ad: d.ad, yol: d.yol, klasor: d.klasor, derinlik, acik: a });
    if (a) sonuc.push(...satirlar(d.cocuklar, acik, derinlik + 1));
  }
  return sonuc;
}

/** Filtre: yolunda aranan metin gecen dosyalar (buyuk/kucuk harf fark etmez), once adinda gecenler. */
export function filtrele(dosyalar: string[], sorgu: string, sinir = 200): string[] {
  const q = sorgu.trim().toLowerCase().replace(/\\/g, "/");
  if (!q) return [];
  const adda: string[] = [];
  const yolda: string[] = [];
  for (const d of dosyalar) {
    const k = d.toLowerCase();
    if ((k.split("/").pop() ?? k).includes(q)) adda.push(d);
    else if (k.includes(q)) yolda.push(d);
  }
  return [...adda, ...yolda].slice(0, sinir);
}

/** Bir dosyanin ust klasorleri ("a/b/c.py" -> ["a", "a/b"]): dosya acilinca agacta gorunsun diye. */
export function ustKlasorler(yol: string): string[] {
  const p = yol.split("/");
  return p.slice(0, -1).map((_, i) => p.slice(0, i + 1).join("/"));
}

// Ajan "@yol" anmasini yalniz bu bicimde cozer (ajan.py _anilan_dosyalar: bosluksuz, uzantili).
const ANILABILIR = /^[\p{L}\p{N}_./-]*[\p{L}\p{N}_]\.[\p{L}\p{N}_]+$/u;

/** Mesaj kutusuna eklenecek metin: anilabilen yol "@yol", digerleri (bosluklu, uzantisiz) `yol`. */
export function anmaMetni(yol: string): string {
  return ANILABILIR.test(yol) ? `@${yol}` : `\`${yol}\``;
}

/** Mesajin sonuna, araya bosluk koyarak ekler. */
export function mesajaEkle(mesaj: string, ek: string): string {
  if (!mesaj) return ek + " ";
  return mesaj + (/\s$/.test(mesaj) ? "" : " ") + ek + " ";
}
