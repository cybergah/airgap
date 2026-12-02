"""Assistant prefill denemesi: zor setin birkac gorevinde ilk model cagrisini prefill'li ve prefill'siz karsilastirir.

    python prefill_test.py
    python prefill_test.py --gorevler zc_anahtar,zk_iki_hata --prefill "I'll start by locating the code."

Her gorev icin ajanin gercek sistem istemi ve 7 araciyla tek bir cagri yapilir (araclar calistirilmaz):
  1. /api/chat, prefill yok, dusunme acik   (baz cizgi: ajan bugun boyle calisir)
  2. /api/chat, prefill var, dusunme acik
  3. /api/chat, prefill var, dusunme kapali
  4. /api/generate (raw, Qwen sablonu), prefill var, dusunme kapali (Ollama'nin istemiyle belirtec belirtec ayni,
     tek fark prefill'in onune hep bos dusunme blogu konmasi)
Bakilanlar: model prefill'in devamini mi yazdi, arac cagrisi gecerli mi (bilinen arac, zorunlu alanlar, turler),
cevap metnine sablon isaretleri (<tool_call>, <think> ...) sizdi mi. Ollama ve modelin acik olmasi gerekir.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import ajan
from olcum_zor import GOREVLER

VARSAYILAN_GOREVLER = "zc_anahtar,zc_istatistik,zm_chunked_none,zk_iki_hata"
VARSAYILAN_PREFILL = "I'll start by locating the relevant code."
DUSUNCE_SINIRI = ajan.DUSUNME_SINIRI  # ajan gibi: bundan uzun dusunce kesilir
SIZINTI = ("<tool_call>", "</tool_call>", "<function=", "<parameter=", "<think>", "</think>", "<|im_start|>", "<|im_end|>")
KOLLAR = [("chat", False, True), ("chat", True, True), ("chat", True, False), ("ham", True, False)]


def sistem_istemi() -> str:
    return ajan.SISTEM_ISTEMI.format(
        kok="/work", isletim_sistemi="Linux container",
        kabuk="sh inside an isolated container: the project is the current directory, there is no network, "
              "and tools outside the image are not available", kurallar="")


def cagir(model: str, istek: str, yol: str, prefill: str | None, dusun: bool) -> dict:
    mesajlar = [{"role": "system", "content": sistem_istemi()}, {"role": "user", "content": istek}]
    akis_fn = ajan.model_akisi if yol == "chat" else ajan.model_akisi_ham
    sonuc = {"dusunce": "", "icerik": "", "cagrilar": [], "bitis": None, "uretilen": None, "kesildi": False}
    bas = time.time()
    akis = akis_fn(model, mesajlar, ajan.VARSAYILAN_BAGLAM, dusun=dusun, prefill=prefill)
    for parca in akis:
        mesaj = parca.get("message", {})
        sonuc["dusunce"] += mesaj.get("thinking") or ""
        sonuc["icerik"] += mesaj.get("content") or ""
        sonuc["cagrilar"] += mesaj.get("tool_calls") or []
        if parca.get("done"):
            sonuc["bitis"], sonuc["uretilen"] = parca.get("done_reason"), parca.get("eval_count")
        if len(sonuc["dusunce"]) > DUSUNCE_SINIRI and not sonuc["icerik"] and not sonuc["cagrilar"]:
            akis.close()
            sonuc["kesildi"] = True
            break
    sonuc["sure"] = round(time.time() - bas, 1)
    return sonuc


def cagri_hatalari(cagrilar: list[dict]) -> list[str]:
    """Arac cagrisi bicimini ajanin arac tanimlarina gore denetler."""
    tanimlar = {a["function"]["name"]: a["function"]["parameters"] for a in ajan.ollama_araclari()}
    turler = {"string": str, "integer": int, "boolean": bool, "number": (int, float), "array": list, "object": dict}
    hatalar = []
    for c in cagrilar:
        ad, arg = c.get("function", {}).get("name"), c.get("function", {}).get("arguments")
        if ad not in tanimlar:
            hatalar.append(f"bilinmeyen arac {ad!r}")
            continue
        if not isinstance(arg, dict):
            hatalar.append(f"{ad}: argumanlar sozluk degil ({type(arg).__name__})")
            continue
        p = tanimlar[ad]
        hatalar += [f"{ad}: eksik {z}" for z in p.get("required", []) if z not in arg]
        for k, v in arg.items():
            tur = p["properties"].get(k, {}).get("type")
            if tur is None:
                hatalar.append(f"{ad}: bilinmeyen alan {k}")
            elif tur in turler and not isinstance(v, turler[tur]):
                hatalar.append(f"{ad}.{k}: {tur} bekleniyordu, {type(v).__name__} geldi")
    return hatalar


def degerlendir(s: dict, prefill: str | None) -> dict:
    icerik = s["icerik"]
    if not prefill:
        devam = "-"
    elif not icerik.strip() and not s["cagrilar"]:
        devam = "hayir (bos cevap)"
    elif icerik.lstrip().startswith(prefill.strip()[:15]):
        devam = "hayir (prefill'i bastan yazdi)"
    else:
        devam = "evet"
    return {"devam": devam, "cagri_hatasi": cagri_hatalari(s["cagrilar"]),
            "sizinti": [i for i in SIZINTI if i in icerik]}


def kisa(metin: str, n: int = 70) -> str:
    metin = " ".join(metin.split())
    return metin if len(metin) <= n else metin[:n - 1] + "…"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", default="qwen3.6:35b-a3b")
    ap.add_argument("--gorevler", default=VARSAYILAN_GOREVLER)
    ap.add_argument("--prefill", default=VARSAYILAN_PREFILL)
    ap.add_argument("--json", help="ham sonuclari bu dosyaya yaz")
    a = ap.parse_args()
    gorevler = {g["ad"]: g for g in GOREVLER}
    adlar = [x.strip() for x in a.gorevler.split(",") if x.strip()]
    if eksik := [x for x in adlar if x not in gorevler]:
        print(f"bilinmeyen gorev: {', '.join(eksik)}", file=sys.stderr)
        return 2
    kayit = []
    for ad in adlar:
        print(f"\n=== {ad}: {kisa(gorevler[ad]['istek'], 100)}")
        satirlar = []
        for yol, pre, dusun in KOLLAR:
            prefill = a.prefill if pre else None
            etiket = f"{yol:4} prefill {'var' if pre else 'yok'} dusunme {'acik' if dusun else 'kapali'}"
            s = cagir(a.model, gorevler[ad]["istek"], yol, prefill, dusun)
            d = degerlendir(s, prefill)
            kayit.append({"gorev": ad, "kol": etiket, **s, **d})
            cagri = "; ".join(f"{c['function']['name']}({json.dumps(c['function']['arguments'], ensure_ascii=False)})"
                              for c in s["cagrilar"]) or "yok"
            satirlar.append((etiket, [
                f"devam: {d['devam']}",
                f"dusunce: {len(s['dusunce'])} harf{' (sinirda kesildi)' if s['kesildi'] else ''}, bitis: {s['bitis']}, "
                f"uretilen: {s['uretilen']}, {s['sure']} sn",
                f"metin: {kisa(s['icerik']) or '(bos)'}",
                f"arac: {kisa(cagri, 90)}",
                f"bicim: {'gecerli' if s['cagrilar'] and not d['cagri_hatasi'] else ', '.join(d['cagri_hatasi']) or 'arac cagrisi yok'}"
                + (f"; SIZINTI {d['sizinti']}" if d["sizinti"] else ""),
            ]))
        genislik = max(len(e) for e, _ in satirlar)
        for etiket, bilgiler in satirlar:
            for i, b in enumerate(bilgiler):
                print(f"  {etiket if i == 0 else '':{genislik}} | {b}")
            print()
    print("\n=== Ozet")
    for yol, pre, dusun in KOLLAR:
        etiket = f"{yol:4} prefill {'var' if pre else 'yok'} dusunme {'acik' if dusun else 'kapali'}"
        k = [r for r in kayit if r["kol"] == etiket]
        print(f"  {etiket}: devam {sum(r['devam'] == 'evet' for r in k)}/{len(k) if pre else 0}, "
              f"gecerli arac cagrisi {sum(bool(r['cagrilar']) and not r['cagri_hatasi'] for r in k)}/{len(k)}, "
              f"sizinti {sum(bool(r['sizinti']) for r in k)}, ortalama dusunce {sum(len(r['dusunce']) for r in k) // max(1, len(k))} harf")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(kayit, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
