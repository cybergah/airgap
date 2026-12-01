"""Egitim verisi disa aktarimi: kayitli sohbetlerdeki basarili turlar -> Unsloth / QLoRA icin .jsonl.

    python egitim_verisi.py cikti.jsonl                 # tum kayitli sohbetler
    python egitim_verisi.py cikti.jsonl --proje C:\\yol  # bu proje kokunu de maskele
    python ajan.py --egitim-verisi cikti.jsonl          # ayni islev (Airgap.exe --ajan --egitim-verisi ...)

Her satir bir tur: {"messages": [system, user, assistant(tool_calls), tool, ..., assistant], "tools": [...]}.
Bu, Hugging Face sohbet sablonlarinin (tokenizer.apply_chat_template(messages, tools=tools)) ve Unsloth'un
beklendigi standart bicimdir; arac argumanlari sozluk olarak yazilir.

Secilen tur: kullanicinin bir istegiyle baslar, en az bir arac cagrisi yapar, tum cagrilar bilinen araclara
gecerli argumanlarla gider ve sonuclari gelir, tur araclarsiz bir son cevapla biter. Elenen: kullanicinin
reddettigi ya da durdurdugu, hatayla biten, ajanin modele hatirlatma/duzeltme notu dustugu (model takildi) ve
otomatik baglam sikistirmasiyla ciktisi ya da argumani kisaltilmis turlar.

Gizlilik: sistem istemi proje yolu, isletim sistemi ve AGENTS.md notlari olmadan sadelestirilir; kullanici
klasoru yollari (C:\\Users\\ad, /home/ad, /Users/ad), bilinen proje kokleri, kullanici adi, e-posta adresleri ve
anahtar/parola desenleri (.env satirlari, sk-..., ghp_..., AKIA..., ozel anahtar bloklari, JWT...) maskelenir.
Maskeleme bir desen listesidir, kusursuz degildir: paylasmadan once dosyaya goz at.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import ajan as a

MASKE = "***"
EV_ADI = "user"  # C:\Users\<ad> -> C:\Users\user
PROJE_YERINE = {"win": "C:\\project", "posix": "/project"}

# Ajanin kullanici rolunde modele dustugu notlar (tur ici mudahale): bu notlari iceren tur egitime alinmaz.
_NOT_SABITLERI = [a.YARIM_CAGRI_NOTU, a.KOD_UYGULANMADI_NOTU, a.BUTCE_NOTU, a.SON_ADIMLAR_NOTU, a.UZUN_DUSUNME_NOTU,
                  a.TEKRAR_NOTU, a.HATA_TEKRAR_NOTU, a.BOZUK_CAGRI_NOTU, a.BOS_YANIT_NOTU, a.STATIK_NOTU]
AJAN_NOTU_BASLARI = tuple(n.split("{")[0][:60] for n in _NOT_SABITLERI) + (
    "You called no tools, so anything you said", "[Automatic check]")
# Turlar arasinda dusulen notlar (kullanici dosyayi geri aldi): turun parcasi degil, ayiklanir.
ARA_NOT_BASLARI = ("[Note: the user restored ", "[Note: the user reverted ")
SIKISTIRMA_IZLERI = (a.SIKISTIRMA_ISARETI, " ...[kisaltildi]")
SONUC_RET = ("REJECTED",)
SONUC_DURDU = ("Durduruldu",)
SONUC_HATA = ("HATA",)

NEDENLER = {
    "arac_yok": ("araç çağrısı yok", "no tool call"),
    "yarim": ("son cevap yok", "no final answer"),
    "reddedildi": ("kullanıcı reddetti", "declined by the user"),
    "durduruldu": ("durduruldu", "stopped"),
    "hata_ile_bitti": ("hatayla bitti", "ended with an error"),
    "ajan_notu": ("ajan modele düzeltme notu düştü", "the agent had to correct the model"),
    "sikistirilmis": ("bağlam sıkıştırması kısalttı", "shortened by context compaction"),
    "gecersiz_cagri": ("geçersiz araç çağrısı", "invalid tool call"),
    "tekrar": ("aynı tur daha önce aktarıldı", "duplicate turn"),
}


# ------------------------------------------------------------------ sistem istemi
def sade_sistem_istemi() -> str:
    """Ajanin sistem istemi; proje koku, isletim sistemi/kabuk ve projeye ozel kurallar (AGENTS.md, on doldurma)
    olmadan. Egitim verisi bir bilgisayara ya da projeye baglanmasin."""
    metin = a.SISTEM_ISTEMI.format(kok="", isletim_sistemi="", kabuk="", kurallar="")
    satirlar = [s for s in metin.splitlines() if not s.startswith(("Project root:", "Operating system:"))]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(satirlar)).strip()


# ------------------------------------------------------------------ maskeleme
_AYRAC = r"(?:\\\\|\\|/)+"  # \  \\ (JSON icinde)  /
_GIZLI_AD = r"(?:api[_-]?key|apikey|secret|token|passw(?:or)?d|passwd|pwd|auth[_-]?key|access[_-]?key|private[_-]?key|credentials?|client[_-]?secret)"
GIZLI_DESENLER: list[tuple[re.Pattern, str]] = [
    # Ozel anahtar bloklari
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.S),
     "-----BEGIN PRIVATE KEY-----\n" + MASKE + "\n-----END PRIVATE KEY-----"),
    # Bilinen anahtar bicimleri
    (re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}"), MASKE),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"), MASKE),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), MASKE),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), MASKE),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), MASKE),
    (re.compile(r"\bhf_[A-Za-z0-9]{30,}"), MASKE),
    (re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"), MASKE),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MASKE),  # JWT
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}"), r"\1 " + MASKE),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^\s:/@\"']+:)[^\s@/\"']+(@)"), r"\1" + MASKE + r"\2"),  # url parolasi
    # .env / kabuk satiri: BUYUK_HARFLI_AD=deger (read_file satir numarasi da olabilir)
    (re.compile(r"(?m)^(\s*(?:\d+\t)?\s*(?:export\s+|set\s+|\$env:)?[A-Z][A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|AUTH|CREDENTIALS?)[A-Z0-9_]*\s*=\s*)"
                r"(?![\s\"'$%]|\*\*\*)([^\s#]+)"), r"\1" + MASKE),
    # Tirnakli deger: api_key = "...", "password": "...", token: '...'
    (re.compile(rf"(?i)(\b\w*{_GIZLI_AD}\w*[\"']?\s*[:=]\s*)([\"'])(?!\*\*\*)([^\"'\n]{{4,}})\2"), r"\1\2" + MASKE + r"\2"),
    # E-posta adresleri
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), "user@example.com"),
]
EV_DESENLERI: list[tuple[re.Pattern, str]] = [
    # C:\Users\ad, C:/Users/ad, C:\\Users\\ad (JSON icinde)
    (re.compile(rf"(?i)\b([A-Z]:{_AYRAC}(?:Users|Documents and Settings){_AYRAC})(?!{EV_ADI}\b|Public\b|Default\b)[^\\/\s\"'<>|:*?]+"),
     rf"\g<1>{EV_ADI}"),
    (re.compile(rf"(?<![\w.])(/home/|/Users/)(?!{EV_ADI}\b|Shared\b)[^/\s\"'<>|:*?]+"), rf"\g<1>{EV_ADI}"),
]


def kok_deseni(kok: str) -> re.Pattern | None:
    """Bir proje kokunun metindeki her yazilisi: buyuk/kucuk harf, \\ / ya da \\\\ ayraci."""
    parcalar = [p for p in re.split(r"[\\/]+", str(kok).strip()) if p]
    if len(parcalar) < 2:
        return None  # "C:" ya da "/" maskelenmez
    govde = _AYRAC.join(re.escape(p) for p in parcalar)
    on = "" if re.fullmatch(r"[A-Za-z]:", parcalar[0]) else _AYRAC
    return re.compile(rf"(?i)(?<![\w.]){on}{govde}(?![\w.-])")


class Maskeleyici:
    """Metindeki kisisel yol ve gizli bilgileri maskeler; kac yerin maskelendigini sayar."""

    def __init__(self, proje_kokleri=(), kullanici: str | None = None):
        self.sayac = 0
        self.kokler: list[tuple[re.Pattern, str]] = []
        for kok in sorted({str(k) for k in proje_kokleri if k}, key=len, reverse=True):  # uzun kok once
            desen = kok_deseni(kok)
            if desen:
                yerine = PROJE_YERINE["win" if re.match(r"[A-Za-z]:", kok) else "posix"]
                self.kokler.append((desen, yerine.replace("\\", "\\\\")))
        if kullanici is None:
            try:
                kullanici = getpass.getuser()
            except Exception:
                kullanici = ""
        self.kullanici = None
        if kullanici and len(kullanici) >= 3 and kullanici.lower() not in (EV_ADI, "admin", "root", "test", "dev"):
            self.kullanici = re.compile(rf"(?i)(?<![\w.-]){re.escape(kullanici)}(?![\w-])")

    def _uygula(self, desen: re.Pattern, yerine: str, metin: str) -> str:
        metin, n = desen.subn(yerine, metin)
        self.sayac += n
        return metin

    def metin(self, metin: str) -> str:
        if not isinstance(metin, str) or not metin:
            return metin
        for desen, yerine in GIZLI_DESENLER:
            metin = self._uygula(desen, yerine, metin)
        for desen, yerine in self.kokler:  # proje koku ev klasorunden once: tam kok tek parca olarak degisir
            metin = self._uygula(desen, yerine, metin)
        for desen, yerine in EV_DESENLERI:
            metin = self._uygula(desen, yerine, metin)
        if self.kullanici:
            metin = self._uygula(self.kullanici, EV_ADI, metin)
        return metin

    def deger(self, deger):
        """Sozluk/liste icindeki tum dizeler (arac argumanlari)."""
        if isinstance(deger, str):
            return self.metin(deger)
        if isinstance(deger, list):
            return [self.deger(d) for d in deger]
        if isinstance(deger, dict):
            return {k: self.deger(v) for k, v in deger.items()}
        return deger


# ------------------------------------------------------------------ tur secimi
def _arac_semalari() -> dict[str, dict]:
    return {t["function"]["name"]: t["function"].get("parameters", {}) for t in a.ollama_araclari()}


def _ajan_notu(icerik: str) -> bool:
    return icerik.startswith(AJAN_NOTU_BASLARI)


def _ara_not(icerik: str) -> bool:
    return icerik.startswith(ARA_NOT_BASLARI)


def turlara_ayir(mesajlar: list[dict]) -> list[list[dict]]:
    """Kayitli mesajlari turlara boler: her tur kullanicinin (ajan notu olmayan) bir mesajiyla baslar.
    Turlar arasindaki "kullanici dosyayi geri aldi" notlari atilir."""
    turlar: list[list[dict]] = []
    for m in mesajlar:
        icerik = m.get("content") or ""
        if m.get("role") == "user" and _ara_not(icerik):
            continue
        if m.get("role") == "user" and not _ajan_notu(icerik):
            turlar.append([m])
        elif turlar:
            turlar[-1].append(m)
    return turlar


def _read_file_semaya(arg: dict) -> dict:
    """read_file'in ajanin kabul ettigi takma adlari (line_start/line_end, start_line/end_line, line) semadaki
    offset/limit'e cevrilir (Araclar.read_file ile ayni kural): egitim verisi semada olmayan argumani ogretmesin."""
    takma = ("line_start", "line_end", "start_line", "end_line", "line")
    if not any(k in arg for k in takma):
        return arg
    yeni = {k: v for k, v in arg.items() if k not in takma}
    try:
        bas = arg.get("line_start") or arg.get("start_line") or arg.get("line")
        son = arg.get("line_end") or arg.get("end_line")
        offset = int(bas or arg.get("offset") or 1)
        if bas or son:
            yeni["offset"] = offset
        if son:
            yeni["limit"] = max(int(son) - offset + 1, 1)
    except (TypeError, ValueError):
        return arg  # cevrilemedi: gecersiz cagri olarak elenir
    return yeni


def _argumanlar(cagri: dict):
    islev = cagri.get("function") if isinstance(cagri, dict) else None
    if not isinstance(islev, dict):
        return None, None
    arg = islev.get("arguments", {})
    if isinstance(arg, str):
        try:
            arg = json.loads(arg) if arg.strip() else {}
        except ValueError:
            return islev.get("name"), None
    if not isinstance(arg, dict):
        return islev.get("name"), None
    if islev.get("name") == "read_file":
        arg = _read_file_semaya(arg)
    return islev.get("name"), arg


def _cagri_gecerli(ad, arg, semalar: dict) -> bool:
    if ad not in semalar or arg is None:
        return False
    sema = semalar[ad]
    ozellik = sema.get("properties", {})
    if any(k not in arg for k in sema.get("required", [])):
        return False
    if any(k not in ozellik for k in arg):
        return False
    tipler = {"string": str, "integer": int, "boolean": bool, "number": (int, float)}
    for k, v in arg.items():
        tip = tipler.get(ozellik[k].get("type"))
        if v is not None and tip and (not isinstance(v, tip) or (tip is int and isinstance(v, bool))):
            return False
    return True


def tur_incele(tur: list[dict], semalar: dict | None = None) -> str | None:
    """Tur egitime uygunsa None, degilse eleme nedeni (NEDENLER anahtari)."""
    semalar = semalar or _arac_semalari()
    govde = tur[1:]
    if not govde or govde[-1].get("role") != "assistant" or govde[-1].get("tool_calls") \
            or not (govde[-1].get("content") or "").strip():
        return "yarim"
    for m in govde:
        icerik = m.get("content") or ""
        if m.get("role") == "user":
            return "ajan_notu"
        if any(iz in icerik for iz in SIKISTIRMA_IZLERI) or any(
                iz in json.dumps(c, ensure_ascii=False) for c in m.get("tool_calls") or [] for iz in SIKISTIRMA_IZLERI):
            return "sikistirilmis"
        if m.get("role") == "tool" and icerik.startswith(SONUC_RET):
            return "reddedildi"
        if m.get("role") == "tool" and icerik.startswith(SONUC_DURDU):
            return "durduruldu"
    cagri_sayisi = 0
    i = 0
    son_sonuc = None
    while i < len(govde):
        m = govde[i]
        cagrilar = m.get("tool_calls") or [] if m.get("role") == "assistant" else []
        if m.get("role") == "tool":
            return "gecersiz_cagri"  # cagrisi olmayan sonuc
        if cagrilar:
            sonuclar = govde[i + 1:i + 1 + len(cagrilar)]
            if len(sonuclar) != len(cagrilar) or any(s.get("role") != "tool" for s in sonuclar):
                return "gecersiz_cagri"
            for c, s in zip(cagrilar, sonuclar):
                ad, arg = _argumanlar(c)
                if not _cagri_gecerli(ad, arg, semalar) or (s.get("tool_name") and s["tool_name"] != ad):
                    return "gecersiz_cagri"
            cagri_sayisi += len(cagrilar)
            son_sonuc = sonuclar[-1].get("content") or ""
            i += 1 + len(cagrilar)
            continue
        i += 1
    if not cagri_sayisi:
        return "arac_yok"
    if son_sonuc is not None and son_sonuc.startswith(SONUC_HATA):
        return "hata_ile_bitti"
    return None


def tur_kaydi(tur: list[dict], maske: Maskeleyici, sistem: str, araclar: list | None) -> dict:
    """Turun egitim satiri: standart sohbet bicimi, maskelenmis."""
    mesajlar = [{"role": "system", "content": sistem}]
    for m in tur:
        rol = m.get("role")
        if rol == "user":
            mesajlar.append({"role": "user", "content": maske.metin(m.get("content") or "")})
        elif rol == "assistant":
            yeni = {"role": "assistant", "content": maske.metin(a.dusunceyi_temizle(m.get("content") or ""))}
            if m.get("tool_calls"):
                yeni["tool_calls"] = []
                for c in m["tool_calls"]:
                    ad, arg = _argumanlar(c)
                    yeni["tool_calls"].append({"type": "function", "function": {"name": ad, "arguments": maske.deger(arg)}})
            mesajlar.append(yeni)
        elif rol == "tool":
            mesajlar.append({"role": "tool", "name": m.get("tool_name") or "", "content": maske.metin(m.get("content") or "")})
    kayit: dict = {"messages": mesajlar}
    if araclar is not None:
        kayit["tools"] = araclar
    return kayit


# ------------------------------------------------------------------ dosyalar
def veri_tabani() -> Path:
    """Ajanin veri klasoru (sohbetler, kayitlar): ajan.GeriAlma ile ayni kural."""
    taban = os.environ.get("KOD_AJANI_VERI") or os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local/share")
    return Path(taban) / "kod-ajani"


def proje_kimligi(kok: str | Path) -> str:
    """Sohbet klasorunun adi: ajan.GeriAlma'daki kimlik (cozulmus yolun kucuk harfli sha256'si)."""
    return hashlib.sha256(str(Path(kok).resolve()).lower().encode("utf-8")).hexdigest()[:16]


def masaustu_projeleri() -> list[str]:
    """Masaustu uygulamasinin bildigi proje klasorleri (ayarlar.json son_klasorler); yoksa bos."""
    klasor = Path(os.environ.get("KOD_AJANI_MASAUSTU_VERI")
                  or Path(os.environ.get("APPDATA") or Path.home()) / "kod-ajani" / "masaustu")
    try:
        ayar = json.loads((klasor / "ayarlar.json").read_text(encoding="utf-8-sig"))
        return [str(k) for k in ayar.get("son_klasorler", []) if isinstance(k, str)]
    except (OSError, ValueError, AttributeError):
        return []


def sohbet_dosyalari(taban: Path) -> list[tuple[Path, str]]:
    """(dosya, proje kimligi): sohbetler/<kimlik>.json (eklenti) ve sohbetler/<kimlik>/<sohbet>.json (masaustu)."""
    klasor = taban / "sohbetler"
    if not klasor.is_dir():
        return []
    dosyalar = [(f, f.stem) for f in klasor.glob("*.json")] + [(f, f.parent.name) for f in klasor.glob("*/*.json")]
    return sorted(dosyalar)


def disa_aktar(cikti: str | Path, taban: str | Path | None = None, proje_kokleri=(), araclar: bool = True,
               kullanici: str | None = None) -> dict:
    """Kayitli sohbetlerdeki uygun turlari cikti dosyasina .jsonl olarak yazar; ozet sozluk doner."""
    taban = Path(taban) if taban else veri_tabani()
    kokler = list(dict.fromkeys([*proje_kokleri, *masaustu_projeleri()]))
    kimlikten_kok = {}
    for k in kokler:
        try:
            kimlikten_kok[proje_kimligi(k)] = str(Path(k).resolve())
        except (OSError, ValueError):
            pass
    semalar = _arac_semalari()
    sistem = sade_sistem_istemi()
    tanimlar = a.ollama_araclari() if araclar else None
    ozet = {"dosya": 0, "tur": 0, "aktarilan": 0, "maskelenen": 0, "elenen": {}, "cikti": str(cikti)}
    goruldu: set[str] = set()
    satirlar: list[str] = []
    for dosya, kimlik in sohbet_dosyalari(taban):
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
            mesajlar = veri["mesajlar"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not isinstance(mesajlar, list) or not all(isinstance(m, dict) for m in mesajlar):
            continue
        ozet["dosya"] += 1
        # Bu sohbetin proje koku biliniyorsa once o maskelenir; bilinen diger kokler de (baska projeden alinti).
        oncelikli = [kimlikten_kok[kimlik]] if kimlik in kimlikten_kok else []
        maske = Maskeleyici(oncelikli + kokler, kullanici)
        for tur in turlara_ayir(mesajlar):
            ozet["tur"] += 1
            neden = tur_incele(tur, semalar)
            if neden is None:
                satir = json.dumps(tur_kaydi(tur, maske, sistem, tanimlar), ensure_ascii=False)
                anahtar = hashlib.sha256(satir.encode("utf-8")).hexdigest()
                if anahtar in goruldu:
                    neden = "tekrar"
                else:
                    goruldu.add(anahtar)
                    satirlar.append(satir)
            if neden:
                ozet["elenen"][neden] = ozet["elenen"].get(neden, 0) + 1
        ozet["maskelenen"] += maske.sayac
    ozet["aktarilan"] = len(satirlar)
    hedef = Path(cikti)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(hedef.name + ".tmp")
    gecici.write_text("".join(s + "\n" for s in satirlar), encoding="utf-8")
    os.replace(gecici, hedef)
    return ozet


def ozet_metni(ozet: dict) -> str:
    elenen = ", ".join(f"{n} {a.L(*NEDENLER.get(k, (k, k)))}" for k, n in sorted(ozet["elenen"].items(), key=lambda x: -x[1]))
    return a.L(
        f"{ozet['aktarilan']} tur dışa aktarıldı ({ozet['dosya']} sohbet, {ozet['tur']} tur incelendi; "
        f"{ozet['maskelenen']} yer maskelendi)" + (f". Elenen: {elenen}" if elenen else "") + f". Dosya: {ozet['cikti']}",
        f"Exported {ozet['aktarilan']} turns ({ozet['dosya']} chats, {ozet['tur']} turns checked; "
        f"{ozet['maskelenen']} spots masked)" + (f". Skipped: {elenen}" if elenen else "") + f". File: {ozet['cikti']}")


def varsayilan_ad() -> str:
    return time.strftime("airgap-egitim-%Y%m%d-%H%M.jsonl")


def main(argv: list[str] | None = None) -> int:
    ayrac = argparse.ArgumentParser(description=a.L(
        "Kayitli sohbetlerdeki basarili turlari egitim verisi (.jsonl, Unsloth / QLoRA) olarak disa aktarir",
        "Export successful turns from saved chats as training data (.jsonl, Unsloth / QLoRA)"))
    ayrac.add_argument("cikti", nargs="?", default=None, help=a.L("cikti dosyasi (varsayilan: ", "output file (default: ")
                       + "airgap-egitim-<tarih>.jsonl)")
    ayrac.add_argument("--veri", help=a.L("ajanin veri klasoru (varsayilan: %%LOCALAPPDATA%%\\kod-ajani)",
                                          "the agent's data folder (default: %%LOCALAPPDATA%%\\kod-ajani)"))
    ayrac.add_argument("--proje", action="append", default=[],
                       help=a.L("maskelenecek proje koku (tekrarlanabilir; masaustundeki klasorler kendiliginden eklenir)",
                                "project root to mask (repeatable; the desktop app's folders are added automatically)"))
    ayrac.add_argument("--araclarsiz", action="store_true",
                       help=a.L("satirlara arac tanimlarini (tools) yazma", "do not write the tool definitions (tools) into lines"))
    secenek = ayrac.parse_args(argv)
    ozet = disa_aktar(secenek.cikti or varsayilan_ad(), secenek.veri, secenek.proje, not secenek.araclarsiz)
    print(ozet_metni(ozet))
    return 0


if __name__ == "__main__":
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
