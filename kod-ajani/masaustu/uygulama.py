"""Airgap masaustu: VS Code olmadan, Edge uygulama penceresinde ayni ajan ve sohbet.

    python masaustu/uygulama.py            # gelistirme
    Airgap.exe                             # paketlenmis hali (paketle_exe.py)

Yapi: yalniz 127.0.0.1'de dinleyen kucuk bir HTTP sunucusu paneli (vscode-eklenti/media) sunar; Edge bunu
--app kipinde adres cubugu olmayan bir pencerede acar. Ajan, eklentideki gibi `ajan.py --sunucu` alt surecidir
ve satir basina bir JSON konusur. Sunucuya her istek rastgele bir anahtar ve Host denetimi ister: baska bir
web sayfasi ya da yerel program onay veremez, komut gonderemez.
"""
from __future__ import annotations

import hashlib
import json
import re
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

DONDURULMUS = getattr(sys, "frozen", False)
KAYNAK = Path(getattr(sys, "_MEIPASS", "")) if DONDURULMUS else Path(__file__).resolve().parent.parent
MASAUSTU = KAYNAK / "masaustu"
ARAYUZ = MASAUSTU / "arayuz" / "dist"  # React arayuzu (npm run build)
VERI = Path(os.environ.get("KOD_AJANI_MASAUSTU_VERI") or Path(os.environ.get("APPDATA") or Path.home()) / "kod-ajani" / "masaustu")
AYAR_DOSYASI = VERI / "ayarlar.json"
# On yonlendirici ifadeleri: ajan.py'deki VARSAYILAN_YONLENDIRME_KELIMELERI ile ayni (test_on_yonlendirici denetler).
# Uygulama ajani alt surec olarak calistirir, onu ice aktarmaz; liste ayarlar.json'a yazilir ve oradan duzenlenir.
VARSAYILAN_YONLENDIRME_KELIMELERI = [
    "bellek sızıntısı", "bellek sizintisi", "memory leak", "bellek analizi", "memory analysis",
    "bellek dökümü", "bellek dokumu", "memory dump", "core dump", "segfault", "segmentation fault",
    "use-after-free", "use after free", "double free", "dangling pointer", "sarkan işaretçi",
    "buffer overflow", "arabellek taşması", "arabellek tasmasi", "heap overflow", "heap corruption",
    "yığın taşması", "yigin tasmasi", "stack smashing", "valgrind", "addresssanitizer", "-fsanitize",
    "gdb", "lldb", "windbg", "strace", "ltrace", "objdump", "readelf", "disassembl", "ghidra", "radare2",
    "race condition", "yarış durumu", "deadlock", "mmap", "syscall", "sistem çağrısı",
    "kernel module", "çekirdek modülü", "device driver", "aygıt sürücüsü", "inline assembly",
]
BAGLAM_SECENEKLERI = (8192, 16384, 32768)  # ayarlar penceresindeki num_ctx secenekleri
# sicaklik / tekrar_cezasi: her ajan cagrisinda Modelfile'daki temperature / presence_penalty degerlerini ezer
# (ajan.VARSAYILAN_ORNEKLEME ile ayni varsayilan; test_ajan denetler). ayarlar.json'dan degistirilir.
ORNEKLEME_SINIRLARI = {"sicaklik": (0.0, 2.0), "tekrar_cezasi": (-2.0, 2.0)}
VARSAYILAN_AYAR = {"model": "qwen3.6:35b-a3b", "yedek_model": "qwen3.6-yerel:35b", "gomme": "", "dusunme": "", "baglam_boyutu": 16384, "maks_adim": 40,
                   "sicaklik": 0.4, "tekrar_cezasi": 0.5,
                   "harita_butcesi": 1000, "on_doldurma": True, "on_yonlendirici": True,
                   "yonlendirme_kelimeleri": VARSAYILAN_YONLENDIRME_KELIMELERI, "korumali": False, "korumali_imaj": "python:3.13-slim", "dil": "",
                   "son_klasorler": [], "ayar_surumu": 4}
GIZLI_AYARLAR = ("son_klasorler", "ayar_surumu")  # panelde gosterilmez, panelden degistirilemez
YAYIN_SURESI = 8  # pencere kapandiktan sonra bekleme; sayfa yenilenirken (F5) akis bu kadar kopuk kalmaz
CANLI_ARALIK = 4  # olay akisina bos satir araligi: kopan pencere en gec bu kadar saniyede anlasilir
TURLER = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".html": "text/html",
          ".woff2": "font/woff2"}
# Shiki renkleri ve React stil nitelikleri satir ici stil ister; betik yalniz kendi kaynagimizdan.
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
       "font-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")  # kucuk yazi tipleri gomulu
SESSIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ollama_adresi() -> str:
    """OLLAMA_HOST sunucunun dinledigi adrestir; 0.0.0.0 ("her yerde dinle") baglanilacak adres degildir."""
    adres = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip().rstrip("/")
    if "://" not in adres:
        adres = "http://" + adres
    p = urlparse(adres)
    makine = p.hostname or "127.0.0.1"
    if makine in ("0.0.0.0", "::", "[::]"):
        makine = "127.0.0.1"
    return f"{p.scheme}://{makine}:{p.port or 11434}"


OLLAMA = ollama_adresi()


def sistem_dili() -> str:
    """Windows arayuz dili Turkce ise "tr", degilse "en" (Airgap'in varsayilani Ingilizce)."""
    try:
        if os.name == "nt":
            import ctypes
            return "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en"
        import locale
        return "tr" if (locale.getlocale()[0] or "").lower().startswith("tr") else "en"
    except Exception:
        return "en"


def guvenli_yaz(hedef: Path, metin: str) -> None:
    """Gecici dosyaya yazip yerine koyar. Windows'ta virus tarayicisi yeni dosyayi bir an kilitleyebilir
    (os.replace PermissionError verir); birkac kez yeniden denenir."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(f"{hedef.name}.{threading.get_ident()}.tmp")  # her is parcacigina ayri
    gecici.write_text(metin, encoding="utf-8")
    for deneme in range(20):
        try:
            os.replace(gecici, hedef)
            return
        except PermissionError:
            if deneme == 19:
                gecici.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (deneme + 1))


def kelimeleri_temizle(liste) -> list[str]:
    """Yonlendirme ifadeleri: yalniz dolu dizeler, bosluklari kirpilmis, tekrarsiz, makul uzunlukta."""
    temiz: list[str] = []
    for k in liste if isinstance(liste, list) else []:
        if isinstance(k, str) and k.strip() and len(k.strip()) <= 100 and k.strip() not in temiz:
            temiz.append(k.strip())
    return temiz[:500]


def ayar_oku() -> dict:
    try:
        kayitli = json.loads(AYAR_DOSYASI.read_text(encoding="utf-8-sig"))  # elle duzenlenip BOM eklenmis olabilir
    except (OSError, ValueError):
        kayitli = {}
    kayitli = kayitli if isinstance(kayitli, dict) else {}
    surum = kayitli.get("ayar_surumu", 1)
    surum = surum if isinstance(surum, int) else 1
    if kayitli and surum < VARSAYILAN_AYAR["ayar_surumu"]:
        if surum < 2 and kayitli.get("baglam") == 16384:
            kayitli.pop("baglam")  # o zamanki varsayilan elle secilmis degildi: bugunku varsayilan gecerli
        if "baglam" in kayitli:  # surum 3: "baglam" -> "baglam_boyutu"; kullanicinin degeri korunur
            eski = kayitli.pop("baglam")
            kayitli.setdefault("baglam_boyutu", eski)
        kayitli["ayar_surumu"] = VARSAYILAN_AYAR["ayar_surumu"]
        try:  # yeni alanlar (yonlendirme_kelimeleri...) dosyada gorunsun, elle duzenlenebilsin
            ayar_yaz({**VARSAYILAN_AYAR, **kayitli})
        except OSError:
            pass
    ayar = {**VARSAYILAN_AYAR, **kayitli}
    b = ayar["baglam_boyutu"]
    if not isinstance(b, int) or isinstance(b, bool) or b < 2048:
        ayar["baglam_boyutu"] = VARSAYILAN_AYAR["baglam_boyutu"]  # elle bozulmus deger ajani baslatamaz hale getirmesin
    for ad, (alt, ust) in ORNEKLEME_SINIRLARI.items():  # elle yazilan 1 (tam sayi) gecerli; sinir disi / metin varsayilana doner
        v = ayar[ad]
        gecerli = isinstance(v, (int, float)) and not isinstance(v, bool) and alt <= v <= ust
        ayar[ad] = float(v) if gecerli else VARSAYILAN_AYAR[ad]
    if not isinstance(ayar["yonlendirme_kelimeleri"], list):
        ayar["yonlendirme_kelimeleri"] = VARSAYILAN_YONLENDIRME_KELIMELERI
    ayar["yonlendirme_kelimeleri"] = kelimeleri_temizle(ayar["yonlendirme_kelimeleri"])
    return ayar


def ayar_yaz(ayar: dict) -> None:
    guvenli_yaz(AYAR_DOSYASI, json.dumps(ayar, ensure_ascii=False, indent=2))


def gecmis_dosyasi(klasor: str) -> Path:
    """Birden cok sohbetten onceki tek panel gecmisi (proje basina bir dosya); yalniz tasima icin okunur."""
    ad = hashlib.sha1(os.path.normcase(os.path.abspath(klasor)).encode("utf-8")).hexdigest()[:16]
    return VERI / "gecmis" / f"{ad}.json"


# ajan.SOHBET_KIMLIGI ile ayni: ajan bu kimlikle kendi hafiza dosyasini secer (--sohbet-id).
SOHBET_KIMLIGI = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")


def proje_gecmis_klasoru(klasor: str) -> Path:
    """Projenin sohbetleri: gecmis/<proje>/<sohbet>.json ve sohbetler.json (baslik, tarih, etkin sohbet)."""
    return gecmis_dosyasi(klasor).with_suffix("")


def sohbet_dosyasi(klasor: str, sohbet: str) -> Path:
    return proje_gecmis_klasoru(klasor) / f"{sohbet}.json"


def yeni_sohbet_kimligi() -> str:
    return time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)


def ilk_baslik(olaylar: list[dict]) -> str:
    """Sohbetin kendiliginden basligi: ilk kullanici mesajinin ilk satiri (en fazla 60 harf)."""
    for o in olaylar:
        if o.get("tur") == "kullanici":
            satir = " ".join(str(o.get("metin", "")).split())
            return satir if len(satir) <= 60 else satir[:59].rstrip() + "…"
    return ""


def sohbet_dizini_yaz(klasor: str, dizin: dict) -> None:
    guvenli_yaz(proje_gecmis_klasoru(klasor) / "sohbetler.json", json.dumps(dizin, ensure_ascii=False, indent=1))


def sohbet_dizini_oku(klasor: str) -> dict:
    """Projenin sohbet dizini. Birden cok sohbetten onceki tek gecmis dosyasi varsa ilk sohbet olarak tasinir."""
    try:
        dizin = json.loads((proje_gecmis_klasoru(klasor) / "sohbetler.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        dizin = None
    if not isinstance(dizin, dict) or not isinstance(dizin.get("sohbetler"), list):
        dizin = {"aktif": None, "sohbetler": []}
        eski = gecmis_dosyasi(klasor)
        if eski.is_file():
            sid = yeni_sohbet_kimligi()
            try:
                zaman = eski.stat().st_mtime
                olaylar = json.loads(eski.read_text(encoding="utf-8-sig"))
                proje_gecmis_klasoru(klasor).mkdir(parents=True, exist_ok=True)
                os.replace(eski, sohbet_dosyasi(klasor, sid))
                baslik = ilk_baslik(olaylar if isinstance(olaylar, list) else [])
                dizin = {"aktif": sid, "sohbetler": [{"id": sid, "baslik": baslik, "elle": False,
                                                     "olusturma": zaman, "guncelleme": zaman}]}
                sohbet_dizini_yaz(klasor, dizin)
            except (OSError, ValueError):
                dizin = {"aktif": None, "sohbetler": []}
    dizin["sohbetler"] = [s for s in dizin["sohbetler"] if isinstance(s, dict) and isinstance(s.get("id"), str)
                          and SOHBET_KIMLIGI.fullmatch(s["id"])]
    return dizin


DOSYA_SINIRI = 5000


def proje_dosyalari(klasor: str) -> list[str]:
    """@ onerileri icin proje dosyalari; ajanin atladigi klasorler ve gizli dosyalar (.env, anahtar) yok."""
    sys.path.insert(0, str(KAYNAK))
    import ajan
    kok = Path(klasor)
    liste: list[str] = []
    for yer, altlar, dosyalar in os.walk(kok):
        altlar[:] = sorted(a for a in altlar if a not in ajan.ATLANAN_KLASORLER and not a.startswith("."))
        for ad in sorted(dosyalar):
            goreli = (Path(yer) / ad).relative_to(kok).as_posix()
            if not ajan.gizli_mi(goreli):
                liste.append(goreli)
                if len(liste) >= DOSYA_SINIRI:
                    return liste
    return liste


def cop_kutusuna(hedef: Path) -> bool:
    """Dosyayi ya da klasoru Geri Donusum Kutusu'na gonderir (Windows); baska sistemde kalici siler. Basarili ise True."""
    if os.name != "nt":
        try:
            if hedef.is_dir():
                shutil.rmtree(hedef)
            else:
                hedef.unlink()
            return True
        except OSError:
            return False
    import ctypes
    from ctypes import wintypes

    class Islem(ctypes.Structure):  # SHFILEOPSTRUCTW
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
                    ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_void_p)]

    kaynak = ctypes.create_unicode_buffer(str(hedef) + "\0")  # liste cift sifirla biter
    # FO_DELETE; FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI (soruyu panel sorar)
    islem = Islem(None, 3, ctypes.addressof(kaynak), None, 0x0004 | 0x0010 | 0x0040 | 0x0400, False, None, None)
    try:
        kod = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(islem))
    except OSError:
        return False
    return kod == 0 and not islem.fAnyOperationsAborted and not hedef.exists()


def dosya_sil(klasor: str, yol: str) -> dict:
    """Dosya agacindan dosya ya da alt klasor silme: {"yol": goreli, "klasor_mu": ...} ya da {"hata": kod}.
    Sinirlar dosya_oku ile ayni: proje disi yol, gizli dosya ve .git silinmez; proje klasorunun kendisi de silinmez.
    Klasor icindekilerle birlikte gider (agacta gorunmeyen .env, __pycache__ dahil)."""
    sys.path.insert(0, str(KAYNAK))
    import ajan
    kok = Path(klasor).resolve()
    try:
        hedef = (kok / str(yol).replace("\\", "/").strip()).resolve()
        goreli = hedef.relative_to(kok).as_posix()
    except (OSError, ValueError):
        return {"hata": "proje_disi"}
    if ".git" in goreli.lower().split("/") or ajan.gizli_mi(goreli):
        return {"hata": "gizli"}
    if hedef == kok:
        return {"hata": "kok"}
    if not hedef.exists():
        return {"hata": "yok"}
    klasor_mu = hedef.is_dir()
    if not cop_kutusuna(hedef):
        return {"hata": "silinemedi"}
    return {"yol": goreli, "klasor_mu": klasor_mu}


GORUNTU_SINIRI = 2_000_000  # bayt; goruntuleyicide gosterilen en buyuk dosya


def dosya_oku(klasor: str, yol: str) -> dict:
    """Salt okunur goruntuleyici icin proje dosyasi: {"icerik": ...} ya da {"hata": kod}.

    Proje disina cikan yol (../, mutlak yol, baglanti), gizli bilgi tutabilecek dosya (.env, anahtar) ve .git
    icerigi verilmez; ikili ya da cok buyuk dosya metin olarak gonderilmez.
    """
    sys.path.insert(0, str(KAYNAK))
    import ajan
    kok = Path(klasor).resolve()
    try:
        hedef = (kok / str(yol).replace("\\", "/").strip()).resolve()
        goreli = hedef.relative_to(kok).as_posix()
    except (OSError, ValueError):
        return {"hata": "proje_disi"}
    if ".git" in goreli.lower().split("/") or ajan.gizli_mi(goreli):
        return {"hata": "gizli"}
    try:
        if not hedef.is_file():
            return {"hata": "yok"}
        boyut = hedef.stat().st_size
        if boyut > GORUNTU_SINIRI:
            return {"hata": "buyuk", "boyut": boyut}
        veri = hedef.read_bytes()
    except OSError:
        return {"hata": "okunamadi"}
    if b"\0" in veri[:8192]:
        return {"hata": "ikili", "boyut": boyut}
    return {"icerik": veri.decode("utf-8", errors="replace").removeprefix("\ufeff"), "boyut": boyut}


def ajan_komutu() -> list[str]:
    if DONDURULMUS:
        return [sys.executable, "--ajan"]
    return [sys.executable, "-B", str(KAYNAK / "ajan.py")]


class Uygulama:
    def __init__(self):
        self.ayar = ayar_oku()
        self.anahtar = secrets.token_urlsafe(24)
        self.kilit = threading.RLock()
        self.dinleyiciler: list[queue.Queue] = []
        self.son_baglanti = time.time()
        self.klasor: str | None = None
        self.gecmis: list[dict] = []
        self.surec: subprocess.Popen | None = None
        self.mesgul = False
        self.saglik = {"tur": "saglik", "ollama": None}
        self.aktif: dict | None = None  # ajanin su an calistigi model (ana/yedek); gecmise yazilmaz
        self.sohbet: str | None = None  # projedeki etkin sohbet
        self.dizin: dict = {"aktif": None, "sohbetler": []}
        self.yeniden_nokta: str | None = None  # "yeniden dene": bu noktaya donulunce mesaj yeniden gonderilir
        self.yeniden_model: str | None = None  # yeniden denemede Ana / Yedek secimi
        klasorler = [k for k in self.ayar.get("son_klasorler", []) if os.path.isdir(k)]
        if klasorler:
            self.klasor_ac(klasorler[0], yayinla=False)

    def dil(self) -> str:
        """Ayardaki dil; bossa AIRGAP_LANG (ajanla ayni kural), o da yoksa Windows'un dili."""
        if self.ayar.get("dil") in ("tr", "en"):
            return self.ayar["dil"]
        ortam = (os.environ.get("AIRGAP_LANG") or os.environ.get("KOD_AJANI_DIL") or "").strip().lower()
        if ortam:
            return "tr" if ortam.startswith(("tr", "tur", "türk")) else "en"
        return sistem_dili()

    def L(self, tr: str, en: str) -> str:
        return tr if self.dil() == "tr" else en

    def saglik_denetle(self) -> None:
        """Ollama'yi duzenli yoklar; durum degisince panele bildirir (kenar cubugundaki nokta)."""
        import urllib.request
        while True:
            try:
                with urllib.request.urlopen(OLLAMA + "/api/version", timeout=3) as y:
                    yeni = {"tur": "saglik", "ollama": True, "surum": json.loads(y.read()).get("version", "")}
            except Exception:
                yeni = {"tur": "saglik", "ollama": False}
            if yeni != self.saglik:
                self.saglik = yeni
                self.yayinla(yeni, kaydet=False)
            time.sleep(8)

    # ------------------------------------------------------------ panel olaylari
    def yayinla(self, olay: dict, kaydet: bool = True) -> None:
        with self.kilit:
            if kaydet:
                self.gecmis.append(olay)
                if len(self.gecmis) > 5000:
                    self.gecmis = self.gecmis[-4000:]
            for q in list(self.dinleyiciler):
                q.put(olay)

    def ajan_olayi(self, olay: dict) -> None:
        tur = olay.get("tur")
        if tur == "tur_bitti":
            self.mesgul = False
            self.yayinla(olay)
            self.gecmis_kaydet()
            return
        if tur == "surec_bitti":
            self.mesgul = False
            self.aktif = None
        if tur in ("hazir", "aktif_model"):
            # Ajan acilista ana modelle baslar; yedege gecince / yeni sohbette ana modele donunce bildirir.
            # Gecmise yazilmaz: uygulama yeniden acilinca eski bir yedek durumu etikette gorunmesin.
            ana = str(olay.get("ana") or olay.get("model") or "")
            self.aktif = {"tur": "aktif_model", "model": str(olay.get("model") or ana), "yedek": bool(olay.get("yedek")), "ana": ana}
            if olay.get("tur_ici"):  # yedek yalniz bu istek icin (panel secimi / on yonlendirici)
                self.aktif["tur_ici"] = True
            self.yayinla(self.aktif, kaydet=False)
            if tur == "aktif_model":
                return
        if tur == "inceleme":  # yalniz o an bakan sayfa icin; gecmise yazilmaz (buyuk olabilir)
            self.yayinla(olay, kaydet=False)
            return
        if tur == "noktaya_donuldu":
            self.noktaya_donuldu(olay)
            return
        if tur == "noktaya_donulemedi":
            self.yeniden_nokta = None
        if tur == "degisiklik":
            olay = {k: v for k, v in olay.items() if k not in ("eski", "yeni")}  # panel farki gosterir
        self.yayinla(olay)

    def noktaya_donuldu(self, olay: dict) -> None:
        """Ajan sohbeti ve dosyalari bir mesajdan oncesine dondurdu: panel gecmisi de o mesajdan oncesine
        kisalir, sayfa bastan cizilir ve geri donulen mesaj yeniden duzenlenebilsin diye mesaj kutusuna konur."""
        nokta = olay.get("nokta")
        yeniden = self.yeniden_nokta is not None and self.yeniden_nokta == nokta
        self.yeniden_nokta = None
        with self.kilit:
            bitis = next((i for i, o in enumerate(self.gecmis) if o.get("tur") == "tur_bitti" and o.get("nokta") == nokta), None)
            kes = None if bitis is None else next(
                (i for i in range(bitis, -1, -1) if self.gecmis[i].get("tur") == "kullanici"), None)
            metin = str(self.gecmis[kes].get("metin", "")) if kes is not None else ""
            if kes is not None:
                self.gecmis = self.gecmis[:kes]
            n = len(olay.get("dosyalar") or [])
            if not yeniden:
                self.gecmis.append({"tur": "uyari", "metin": self.L(
                    f"Sohbet ve proje dosyaları seçilen mesajdan önceki duruma döndürüldü ({n} dosya). Önceki durumun yedeği alındı.",
                    f"The chat and project files went back to before the selected message ({n} file(s)). The previous state was backed up.")})
            olaylar = list(self.gecmis)
        self.gecmis_kaydet()
        self.yayinla({"tur": "temizle"}, kaydet=False)
        for o in olaylar:
            self.yayinla(o, kaydet=False)
        if metin and yeniden:
            secim, self.yeniden_model = self.yeniden_model, None
            # ayni mesaj yeniden: yeni yanit (panelde "Yedek" seciliyse yine yedekle)
            self.panel_mesaji({"tur": "mesaj", "metin": metin, **({"model": "yedek"} if secim == "yedek" else {})})
        elif metin:
            self.yayinla({"tur": "geri_donuldu", "metin": metin}, kaydet=False)

    def gecmis_kaydet(self) -> None:
        if not self.klasor:
            return
        with self.kilit:
            if not self.sohbet:
                self.sohbet = self._sohbet_olustur()
            saklanan = [o for o in self.gecmis if o.get("tur") != "ayrac"][-1500:]
            metin = json.dumps(saklanan, ensure_ascii=False)
            kayit = self._sohbet_kaydi(self.sohbet)
            if kayit is not None:
                kayit["guncelleme"] = time.time()
                if not kayit.get("elle"):
                    kayit["baslik"] = ilk_baslik(saklanan)
            dosya = sohbet_dosyasi(self.klasor, self.sohbet)
        try:
            guvenli_yaz(dosya, metin)
            self._dizin_yaz()
            self.yayinla(self.sohbetler_olayi(), kaydet=False)
        except OSError as hata:  # kayit yapilamadi diye sohbet durmasin
            self.yayinla({"tur": "uyari", "metin": self.L("Sohbet geçmişi kaydedilemedi: ", "Could not save chat history: ") + str(hata)}, kaydet=False)

    # ------------------------------------------------------------ proje klasoru
    def klasor_ac(self, klasor: str, yayinla: bool = True) -> None:
        klasor = os.path.abspath(klasor)
        self.ajan_kapat()
        with self.kilit:
            self.klasor = klasor
            self.dizin = sohbet_dizini_oku(klasor)
            kimlikler = [s["id"] for s in self.dizin["sohbetler"]]
            sid = self.dizin.get("aktif") if self.dizin.get("aktif") in kimlikler else None
            if sid is None and kimlikler:
                sid = max(self.dizin["sohbetler"], key=lambda s: s.get("guncelleme", 0))["id"]
            self.sohbet = sid or self._sohbet_olustur()
            self.dizin["aktif"] = self.sohbet
            self.gecmis = self._sohbet_olaylari(self.sohbet)
            self.yeniden_nokta = None
            self._dizin_yaz()
            son = [klasor] + [k for k in self.ayar.get("son_klasorler", []) if os.path.normcase(k) != os.path.normcase(klasor)]
            self.ayar["son_klasorler"] = son[:10]
            ayar_yaz(self.ayar)
        if yayinla:
            self.yayinla({"tur": "temizle"}, kaydet=False)
            self.yayinla({"tur": "klasor", "klasor": klasor, "ad": Path(klasor).name}, kaydet=False)
            self.yayinla(self.projeler_olayi(), kaydet=False)
            self.yayinla(self.sohbetler_olayi(), kaydet=False)
            for olay in list(self.gecmis):
                self.yayinla(olay, kaydet=False)

    # ------------------------------------------------------------ sohbetler
    def _sohbet_kaydi(self, sid: str | None) -> dict | None:
        return next((s for s in self.dizin["sohbetler"] if s["id"] == sid), None)

    def _sohbet_olustur(self) -> str:
        sid = yeni_sohbet_kimligi()
        simdi = time.time()
        self.dizin["sohbetler"].append({"id": sid, "baslik": "", "elle": False, "olusturma": simdi, "guncelleme": simdi})
        return sid

    def _sohbet_olaylari(self, sid: str) -> list[dict]:
        try:
            kayitli = json.loads(sohbet_dosyasi(self.klasor, sid).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            kayitli = []
        if isinstance(kayitli, list) and kayitli:
            return [*kayitli, {"tur": "tur_bitti", "basarili": False},
                    {"tur": "ayrac", "metin": self.L("Önceki oturum · ajan bu sohbeti hatırlıyor", "Previous session · the agent remembers this chat")}]
        return []

    def _dizin_yaz(self) -> None:
        if self.klasor:
            try:
                sohbet_dizini_yaz(self.klasor, self.dizin)
            except OSError:
                pass

    def _sohbet_bos(self) -> bool:
        return not any(o.get("tur") == "kullanici" for o in self.gecmis)

    def _sohbet_dosyalarini_sil(self, sid: str) -> None:
        """Panel gecmisi ve ajanin o sohbete ait hafizasi (kayit noktalari projede ortak, onlara dokunulmaz)."""
        sys.path.insert(0, str(KAYNAK))
        import ajan
        for yol in (sohbet_dosyasi(self.klasor, sid), ajan.sohbet_yolu(Path(self.klasor), sid)):
            try:
                yol.unlink(missing_ok=True)
            except OSError:
                pass

    def sohbetler_olayi(self) -> dict:
        liste = sorted(self.dizin["sohbetler"], key=lambda s: s.get("guncelleme", 0), reverse=True)
        return {"tur": "sohbetler", "aktif": self.sohbet,
                "liste": [{"id": s["id"], "baslik": s.get("baslik", ""), "guncelleme": s.get("guncelleme", 0)} for s in liste]}

    def sohbet_gec(self, sid: str | None) -> None:
        """Etkin sohbeti degistirir (None: yeni sohbet). Ajan sureci kapanir; bir sonraki mesajda o sohbetin
        hafizasiyla (--sohbet-id) baslar. Hic mesaj yazilmamis sohbetten ayrilinca o bos sohbet atilir."""
        self.ajan_kapat()
        self.mesgul = False
        with self.kilit:
            onceki = self.sohbet
            if onceki and onceki != sid and self._sohbet_bos():
                if sid is None:
                    sid = onceki  # zaten bos: ikinci bir bos sohbet acilmaz
                else:
                    self._sohbet_dosyalarini_sil(onceki)
                    self.dizin["sohbetler"] = [s for s in self.dizin["sohbetler"] if s["id"] != onceki]
            if sid is None:
                sid = self._sohbet_olustur()
            self.sohbet = sid
            self.dizin["aktif"] = sid
            self.gecmis = self._sohbet_olaylari(sid)
            self.yeniden_nokta = None
            olaylar = list(self.gecmis)
        self._dizin_yaz()
        self.yayinla({"tur": "temizle"}, kaydet=False)
        self.yayinla(self.sohbetler_olayi(), kaydet=False)
        for o in olaylar:
            self.yayinla(o, kaydet=False)

    def sohbet_sil(self, sid: str) -> None:
        if self._sohbet_kaydi(sid) is None:
            return
        if sid == self.sohbet:
            if self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan çalışırken bu sohbet silinemez; önce durdur.", "Stop the agent before deleting this chat.")}, kaydet=False)
                return
            self.ajan_kapat()
        self._sohbet_dosyalarini_sil(sid)
        with self.kilit:
            self.dizin["sohbetler"] = [s for s in self.dizin["sohbetler"] if s["id"] != sid]
            kalan = sorted(self.dizin["sohbetler"], key=lambda s: s.get("guncelleme", 0), reverse=True)
        if sid == self.sohbet:
            self.sohbet, self.gecmis = None, []
            self.sohbet_gec(kalan[0]["id"] if kalan else None)
        else:
            self._dizin_yaz()
            self.yayinla(self.sohbetler_olayi(), kaydet=False)

    def sohbet_adlandir(self, sid: str, baslik: str) -> None:
        kayit = self._sohbet_kaydi(sid)
        baslik = " ".join(str(baslik).split())[:80]
        if kayit is None or not baslik:
            return
        kayit["baslik"], kayit["elle"] = baslik, True
        self._dizin_yaz()
        self.yayinla(self.sohbetler_olayi(), kaydet=False)

    def projeler_olayi(self) -> dict:
        liste = [{"klasor": k, "ad": Path(k).name or k} for k in self.ayar.get("son_klasorler", []) if os.path.isdir(k)]
        return {"tur": "projeler", "liste": liste}

    def klasor_sec(self) -> None:
        """Windows klasor secme penceresi; ayri is parcaciginda acilir, sunucu beklemez."""
        def sec():
            try:
                import tkinter
                from tkinter import filedialog
                kok = tkinter.Tk()
                kok.withdraw()
                kok.attributes("-topmost", True)
                secilen = filedialog.askdirectory(parent=kok, title=self.L("Airgap: proje klasörünü seç", "Airgap: choose the project folder"),
                                                  initialdir=self.klasor or str(Path.home()), mustexist=True)
                kok.destroy()
            except Exception as hata:  # tkinter yoksa ya da pencere acilamadiysa
                self.yayinla({"tur": "hata", "metin": self.L("Klasör seçme penceresi açılamadı: ", "Could not open the folder picker: ") + str(hata)}, kaydet=False)
                return
            if secilen:
                self.klasor_ac(secilen)
        threading.Thread(target=sec, daemon=True).start()

    def egitim_verisi_aktar(self, hedef: str | None = None) -> None:
        """Ayarlar penceresindeki "Egitim verisi olarak disa aktar": kaydetme penceresiyle hedef secilir,
        kayitli sohbetlerin basarili turlari .jsonl'a yazilir. Ayri is parcaciginda; sonuc panele bildirilir."""
        def calis():
            yol = hedef
            if yol is None:
                try:
                    import tkinter
                    from tkinter import filedialog
                    kok = tkinter.Tk()
                    kok.withdraw()
                    kok.attributes("-topmost", True)
                    yol = filedialog.asksaveasfilename(
                        parent=kok, title=self.L("Airgap: eğitim verisini kaydet", "Airgap: save training data"),
                        initialdir=str(Path.home()), initialfile=time.strftime("airgap-egitim-%Y%m%d-%H%M.jsonl"),
                        defaultextension=".jsonl", filetypes=[("JSON Lines", "*.jsonl"), ("*", "*.*")])
                    kok.destroy()
                except Exception as hata:  # tkinter yoksa ya da pencere acilamadiysa
                    self.yayinla({"tur": "egitim_aktarim", "durum": "hata", "metin": self.L(
                        "Kaydetme penceresi açılamadı: ", "Could not open the save dialog: ") + str(hata)}, kaydet=False)
                    return
            if not yol:
                self.yayinla({"tur": "egitim_aktarim", "durum": "iptal"}, kaydet=False)
                return
            self.yayinla({"tur": "egitim_aktarim", "durum": "calisiyor"}, kaydet=False)
            try:
                if str(KAYNAK) not in sys.path:
                    sys.path.insert(0, str(KAYNAK))  # gelistirmede ajan.py ve egitim_verisi.py bir ust klasorde
                os.environ["AIRGAP_LANG"] = self.dil()  # ozet metni arayuz dilinde
                import egitim_verisi
                ozet = egitim_verisi.disa_aktar(yol, proje_kokleri=self.ayar.get("son_klasorler", []))
                self.yayinla({"tur": "egitim_aktarim", "durum": "bitti", "aktarilan": ozet["aktarilan"],
                              "metin": egitim_verisi.ozet_metni(ozet)}, kaydet=False)
            except Exception as hata:
                self.yayinla({"tur": "egitim_aktarim", "durum": "hata", "metin": self.L(
                    "Dışa aktarılamadı: ", "Export failed: ") + str(hata)}, kaydet=False)
        threading.Thread(target=calis, daemon=True).start()

    # ------------------------------------------------------------ ajan sureci
    def ajan_baslat(self) -> bool:
        if self.surec and self.surec.poll() is None:
            return True
        if not self.klasor:
            self.yayinla({"tur": "hata", "metin": self.L("Önce bir proje klasörü seç.", "Choose a project folder first.")})
            return False
        a = self.ayar
        argumanlar = ajan_komutu() + ["--sunucu", "--model", str(a["model"]), "--dizin", self.klasor,
                                      "--baglam", str(a["baglam_boyutu"]), "--maks-adim", str(a["maks_adim"]),
                                      "--harita-butce", str(a["harita_butcesi"]),
                                      "--sicaklik", str(a["sicaklik"]), "--tekrar-cezasi", str(a["tekrar_cezasi"]),
                                      "--yedek-model", str(a.get("yedek_model") or "")]  # bos: yedek kapali
        if a.get("gomme"):
            argumanlar += ["--gomme-modeli", str(a["gomme"])]
        if a.get("dusunme") in ("low", "medium", "high", "uyarlanir"):
            argumanlar += ["--dusunme-seviyesi", a["dusunme"]]
        elif a.get("dusunme") == "kapali":
            argumanlar.append("--dusunmesiz")
        if not a.get("on_doldurma", True):
            argumanlar.append("--on-doldurmasiz")
        if not a.get("on_yonlendirici", True):
            argumanlar.append("--on-yonlendiricisiz")
        argumanlar += ["--yonlendirme-kelimeleri",
                       json.dumps(kelimeleri_temizle(a.get("yonlendirme_kelimeleri")), ensure_ascii=False)]
        if a.get("korumali"):
            argumanlar += ["--korumali", str(a.get("korumali_imaj") or "python:3.13-slim")]
        if self.sohbet:
            argumanlar += ["--sohbet-id", self.sohbet]
        if any(o.get("tur") == "kullanici" for o in self.gecmis):
            argumanlar.append("--sohbet-yukle")
        ortam = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "AIRGAP_LANG": self.dil(), "KOD_AJANI_DIL": self.dil()}
        try:
            surec = subprocess.Popen(argumanlar, cwd=self.klasor, env=ortam, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, creationflags=SESSIZ)
        except OSError as hata:
            self.yayinla({"tur": "surec_bitti", "metin": self.L("Ajan başlatılamadı: ", "Could not start the agent: ") + str(hata)})
            return False
        self.surec = surec
        threading.Thread(target=self._oku, args=(surec,), daemon=True).start()
        threading.Thread(target=self._gunluk, args=(surec,), daemon=True).start()
        return True

    def _oku(self, surec: subprocess.Popen) -> None:
        for satir in surec.stdout:
            try:
                olay = json.loads(satir.decode("utf-8", "replace"))
            except ValueError:
                continue
            if isinstance(olay, dict) and self.surec is surec:  # kapatilan surecin gec olaylari atilir
                self.ajan_olayi(olay)
        kod = surec.wait()
        if self.surec is surec:
            self.surec = None
            self.ajan_olayi({"tur": "surec_bitti", "metin": self.L(f"Ajan süreci kapandı (kod {kod}). Ayrıntı: {VERI / 'ajan.log'}", f"The agent process exited (code {kod}). Details: {VERI / 'ajan.log'}")})

    def _gunluk(self, surec: subprocess.Popen) -> None:
        VERI.mkdir(parents=True, exist_ok=True)
        with open(VERI / "ajan.log", "ab") as f:
            for satir in surec.stderr:
                f.write(satir)
                f.flush()

    def ajana(self, komut: dict) -> bool:
        if not self.ajan_baslat():
            return False
        try:
            self.surec.stdin.write((json.dumps(komut, ensure_ascii=False) + "\n").encode("utf-8"))
            self.surec.stdin.flush()
            return True
        except OSError:
            return False

    def ajan_kapat(self) -> None:
        surec, self.surec = self.surec, None
        self.aktif = None
        if surec and surec.poll() is None:
            try:
                surec.stdin.close()
                surec.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                surec.kill()

    # ------------------------------------------------------------ panelden gelen
    def panel_mesaji(self, m: dict) -> None:
        tur = m.get("tur")
        if tur == "acildi":
            q = m.get("_kuyruk")
            if self.klasor:
                q.put({"tur": "klasor", "klasor": self.klasor, "ad": Path(self.klasor).name})
            else:
                q.put({"tur": "klasor_yok"})
            q.put(self.projeler_olayi())
            if self.klasor:
                q.put(self.sohbetler_olayi())
            q.put({"tur": "model", "model": self.ayar["model"], "yedek_model": self.ayar.get("yedek_model") or ""})
            if self.aktif:
                q.put(self.aktif)
            q.put({"tur": "dil", "dil": self.dil()})
            q.put(self.saglik)
            for olay in list(self.gecmis):
                q.put(olay)
        elif tur == "mesaj" and str(m.get("metin", "")).strip():
            self.yayinla({"tur": "kullanici", "metin": str(m["metin"])})
            kayit = self._sohbet_kaydi(self.sohbet)
            if kayit is not None and not kayit.get("elle") and not kayit.get("baslik"):
                kayit["baslik"], kayit["guncelleme"] = ilk_baslik(self.gecmis), time.time()
                self._dizin_yaz()
                self.yayinla(self.sohbetler_olayi(), kaydet=False)
            self.mesgul = True
            komut = {"tur": "mesaj", "metin": str(m["metin"]), "baglam": None}
            if m.get("model") == "yedek":  # panelin Ana / Yedek anahtari: istek ana modele ugramaz
                komut["model"] = "yedek"
            if not self.ajana(komut):
                self.mesgul = False
                self.yayinla({"tur": "tur_bitti", "basarili": False})
        elif tur == "onay" and self.surec:
            if m.get("yanit") in ("e", "h", "t"):
                with self.kilit:  # yeniden yuklemede kararin gorunmesi icin gecmise yazilir, sayfaya yayinlanmaz
                    self.gecmis.append({"tur": "onay_yanit", "id": m.get("id"), "yanit": m["yanit"]})
            self.ajana({"tur": "onay", "id": m.get("id"), "yanit": m.get("yanit")})
        elif tur == "dur" and self.surec:
            self.ajana({"tur": "dur"})
        elif tur == "geri_al":
            # Ajan calismiyorsa (uygulama yeniden acildi) baslatilir: eski turlar da geri alinabilsin.
            self.ajana({"tur": "geri_al", "nokta": m.get("nokta")})
        elif tur in ("noktaya_don", "dosya_geri_al", "inceleme") and re.fullmatch(r"[0-9a-f]{40}", str(m.get("nokta", ""))):
            if tur != "inceleme" and self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan çalışırken geri alınamaz; önce durdur.", "Stop the agent before undoing.")}, kaydet=False)
            elif tur == "noktaya_don":
                self.ajana({"tur": "noktaya_don", "nokta": m["nokta"]})
            elif tur == "dosya_geri_al":
                if isinstance(m.get("yol"), str) and m["yol"]:
                    self.ajana({"tur": "dosya_geri_al", "nokta": m["nokta"], "yol": m["yol"]})
            else:
                son = str(m.get("son", ""))
                self.ajana({"tur": "inceleme", "nokta": m["nokta"], "son": son if re.fullmatch(r"[0-9a-f]{40}", son) else None})
        elif tur == "klasor_sec":
            if self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan çalışırken klasör değiştirilemez; önce durdur.", "Stop the agent before switching folders.")}, kaydet=False)
            else:
                self.klasor_sec()
        elif tur == "klasor_ac":
            # Yalniz daha once kullanicinin sectigi klasorler: sayfa rastgele bir yolu actiramaz.
            istenen = os.path.normcase(os.path.abspath(str(m.get("klasor", ""))))
            bilinen = [k for k in self.ayar.get("son_klasorler", []) if os.path.normcase(os.path.abspath(k)) == istenen]
            if bilinen and os.path.isdir(bilinen[0]) and not self.mesgul:
                self.klasor_ac(bilinen[0])
        elif tur == "dosya_listesi" and self.klasor:
            liste = proje_dosyalari(self.klasor)
            m["_kuyruk"].put({"tur": "dosyalar", "klasor": self.klasor, "liste": liste, "kesildi": len(liste) >= DOSYA_SINIRI})
        elif tur == "dosya_oku" and self.klasor:
            # Salt okunur goruntuleyici: yalniz istegi yapan sayfaya gider, gecmise yazilmaz.
            yol = str(m.get("yol", ""))
            m["_kuyruk"].put({"tur": "dosya_icerik", "klasor": self.klasor, "yol": yol, **dosya_oku(self.klasor, yol)})
        elif tur == "dosya_sil" and self.klasor:
            # Dosya agacindaki cop dugmesi (panel once sorar). Ajan calisirken silinmez: tur ortasinda dosya kaybolmasin.
            if self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan çalışırken dosya silinemez; önce durdur.", "Stop the agent before deleting files.")}, kaydet=False)
                return
            sonuc = dosya_sil(self.klasor, str(m.get("yol", "")))
            if "hata" in sonuc:
                neden = {
                    "proje_disi": self.L("yol proje klasörünün dışında", "the path is outside the project folder"),
                    "gizli": self.L("gizli bilgi içerebilecek dosyalar ve .git buradan silinmez", "files that may hold secrets and .git are not deleted from here"),
                    "kok": self.L("proje klasörünün kendisi buradan silinmez", "the project folder itself is not deleted from here"),
                    "yok": self.L("bulunamadı", "not found"),
                }.get(sonuc["hata"], self.L("başka bir programda açık ya da yazma izni yok", "it is open in another program or is not writable"))
                self.yayinla({"tur": "uyari", "metin": self.L("Silinemedi: ", "Could not delete: ") + neden}, kaydet=False)
            else:
                self.yayinla({"tur": "dosya_silindi", "klasor": self.klasor, **sonuc}, kaydet=False)
        elif tur == "goster" and self.klasor:
            # Dosyayi Gezgin'de secili gosterir; acmaz (bir .py ya da .bat dosyasini acmak onu calistirabilir).
            kok = Path(self.klasor).resolve()
            try:
                hedef = (kok / str(m.get("yol", ""))).resolve()
                hedef.relative_to(kok)
            except (OSError, ValueError):
                return
            if hedef.exists() and os.name == "nt":
                subprocess.Popen(["explorer.exe", f"/select,{hedef}"], creationflags=SESSIZ)
        elif tur == "bag_ac":
            adres = str(m.get("adres", ""))
            if re.fullmatch(r"https?://[^\s\"'<>]+", adres) and len(adres) < 2000:
                import webbrowser
                webbrowser.open(adres)
        elif tur == "yeni" and self.klasor:
            # Eski sohbet silinmez, listede kalir; ajan calisiyorsa durdurulur.
            if self.surec and self.mesgul:
                self.ajana({"tur": "dur"})
            self.sohbet_gec(None)
        elif tur == "sohbet_ac" and self.klasor and self._sohbet_kaydi(m.get("id")) is not None:
            if self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan çalışırken sohbet değiştirilemez; önce durdur.", "Stop the agent before switching chats.")}, kaydet=False)
            elif m["id"] != self.sohbet:
                self.sohbet_gec(m["id"])
        elif tur == "sohbet_adlandir" and self.klasor and isinstance(m.get("baslik"), str):
            self.sohbet_adlandir(str(m.get("id")), m["baslik"])
        elif tur == "sohbet_sil" and self.klasor:
            self.sohbet_sil(str(m.get("id")))
        elif tur == "yeniden_dene" and self.klasor and re.fullmatch(r"[0-9a-f]{40}", str(m.get("nokta", ""))):
            # Son yanit: o mesajin oncesine donulur (dosyalar da), sonra ayni mesaj yeniden gonderilir.
            if self.mesgul:
                self.yayinla({"tur": "uyari", "metin": self.L("Ajan zaten çalışıyor.", "The agent is already running.")}, kaydet=False)
            else:
                self.yeniden_nokta = m["nokta"]
                self.yeniden_model = "yedek" if m.get("model") == "yedek" else None
                self.ajana({"tur": "noktaya_don", "nokta": m["nokta"]})
        elif tur == "egitim_aktar":
            self.egitim_verisi_aktar()
        elif tur == "ayar_al":
            m["_kuyruk"].put({"tur": "ayarlar", "ayar": {k: v for k, v in self.ayar.items() if k not in GIZLI_AYARLAR}})
        elif tur == "ayar_kaydet" and isinstance(m.get("ayar"), dict):
            yeni = dict(self.ayar)
            for k, v in m["ayar"].items():
                if k in VARSAYILAN_AYAR and k not in GIZLI_AYARLAR and type(v) is type(VARSAYILAN_AYAR[k]):
                    if k == "baglam_boyutu" and v not in BAGLAM_SECENEKLERI and v != self.ayar.get(k):
                        continue  # panel yalniz seceneklerden birini ya da dosyada elle yazilmis mevcut degeri gonderir
                    yeni[k] = kelimeleri_temizle(v) if k == "yonlendirme_kelimeleri" else v
            self.ayar = yeni
            ayar_yaz(yeni)
            self.ajan_kapat()
            self.yayinla({"tur": "uyari", "metin": self.L("Ayarlar kaydedildi; ajan bir sonraki mesajda yeni ayarlarla başlar.", "Settings saved; the agent restarts with them on your next message.")},
                         kaydet=False)
            self.yayinla({"tur": "model", "model": yeni["model"], "yedek_model": yeni.get("yedek_model") or ""}, kaydet=False)
            self.yayinla({"tur": "dil", "dil": self.dil()}, kaydet=False)


def sayfa(uyg: Uygulama) -> bytes:
    giris = ARAYUZ / "index.html"
    if giris.is_file():
        return giris.read_text(encoding="utf-8").replace("__ANAHTAR__", uyg.anahtar).encode("utf-8")
    return derlenmemis_sayfa(uyg)


def derlenmemis_sayfa(uyg: Uygulama) -> bytes:
    """Arayuz derlenmemisse (gelistirme) ne yapilacagini soyleyen sayfa."""
    tr = "Arayüz derlenmemiş. kod-ajani/masaustu/arayuz klasöründe: npm ci ve npm run build"
    en = "The interface is not built. In kod-ajani/masaustu/arayuz run: npm ci, then npm run build"
    return (f"<!doctype html><meta charset=utf-8><title>Airgap</title>"
            f"<body style='background:#0d1117;color:#e6edf3;font:15px system-ui;padding:40px'>"
            f"<p>{uyg.L(tr, en)}</p>").encode("utf-8")


def isleyici(uyg: Uygulama, port: int):
    izinli_host = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Isleyici(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # konsol yok; sessiz
            pass

        def _gecerli(self) -> bool:
            if self.headers.get("Host") not in izinli_host:  # DNS yeniden baglama saldirisina karsi
                return False
            koken = self.headers.get("Origin")
            return koken is None or koken in {f"http://{h}" for h in izinli_host}

        def _anahtar_dogru(self) -> bool:
            q = parse_qs(urlparse(self.path).query)
            verilen = (q.get("t") or [""])[0] or self.headers.get("X-Anahtar", "")
            return secrets.compare_digest(verilen, uyg.anahtar)

        def _gonder(self, kod: int, govde: bytes, tur: str = "text/plain; charset=utf-8") -> None:
            self.send_response(kod)
            self.send_header("Content-Type", tur)
            self.send_header("Content-Length", str(len(govde)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(govde)

        def do_GET(self):
            if not self._gecerli():
                return self._gonder(403, b"yasak")
            yol = urlparse(self.path).path
            if yol == "/":
                if not self._anahtar_dogru():
                    return self._gonder(403, b"anahtar gerekli")
                return self._gonder(200, sayfa(uyg), "text/html; charset=utf-8")
            if yol == "/olaylar":
                return self._olaylar() if self._anahtar_dogru() else self._gonder(403, b"anahtar gerekli")
            for on_ek, klasor in (("/assets/", ARAYUZ / "assets"), ("/", ARAYUZ)):
                if yol.startswith(on_ek):
                    ad = yol[len(on_ek):]
                    hedef = (klasor / ad).resolve()
                    if "/" not in ad and hedef.parent == klasor.resolve() and hedef.suffix in TURLER and hedef.is_file():
                        return self._gonder(200, hedef.read_bytes(), TURLER[hedef.suffix] + "; charset=utf-8")
            self._gonder(404, b"yok")

        def do_POST(self):
            if not self._gecerli() or not self._anahtar_dogru() or urlparse(self.path).path != "/komut":
                return self._gonder(403, b"yasak")
            try:
                uzunluk = min(int(self.headers.get("Content-Length", "0")), 2_000_000)
                m = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._gonder(400, b"bozuk")
            if not isinstance(m, dict):
                return self._gonder(400, b"bozuk")
            kuyruk = uyg.dinleyiciler[-1] if uyg.dinleyiciler else queue.Queue()
            m.pop("_kuyruk", None)
            m["_kuyruk"] = kuyruk
            try:
                uyg.panel_mesaji(m)
            except Exception:  # hicbir hata istegi cevapsiz birakmasin; ayrinti gunluge
                import traceback
                VERI.mkdir(parents=True, exist_ok=True)
                with open(VERI / "sunucu.log", "a", encoding="utf-8") as f:
                    traceback.print_exc(file=f)
                uyg.yayinla({"tur": "hata", "metin": uyg.L("Beklenmeyen bir hata oldu; ayrıntı sunucu.log dosyasında.", "Something went wrong; see sunucu.log for details.")}, kaydet=False)
                return self._gonder(500, b"hata")
            self._gonder(204, b"")

        def _olaylar(self):
            q: queue.Queue = queue.Queue()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with uyg.kilit:
                uyg.dinleyiciler.append(q)
            try:
                while True:
                    try:
                        olay = q.get(timeout=CANLI_ARALIK)
                        veri = "data: " + json.dumps(olay, ensure_ascii=False) + "\n\n"
                    except queue.Empty:
                        veri = ": canli\n\n"
                    self.wfile.write(veri.encode("utf-8"))
                    self.wfile.flush()
                    uyg.son_baglanti = time.time()
            except OSError:
                pass
            finally:
                with uyg.kilit:
                    if q in uyg.dinleyiciler:
                        uyg.dinleyiciler.remove(q)
                uyg.son_baglanti = time.time()

    return Isleyici


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Pencere kapanirken kopan baglantilar olagan; yalniz beklenmeyen hatalar gunluge yazilir.
        hata = sys.exc_info()[1]
        if isinstance(hata, (ConnectionError, TimeoutError)):
            return
        VERI.mkdir(parents=True, exist_ok=True)
        import traceback
        with open(VERI / "sunucu.log", "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)


def edge_yolu() -> str | None:
    adaylar = [shutil.which("msedge")]
    for ortam in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if os.environ.get(ortam):
            adaylar.append(str(Path(os.environ[ortam]) / "Microsoft" / "Edge" / "Application" / "msedge.exe"))
    return next((a for a in adaylar if a and os.path.isfile(a)), None)


def pencere_ac(adres: str) -> None:
    edge = edge_yolu()
    if edge:
        profil = VERI / "pencere"
        profil.mkdir(parents=True, exist_ok=True)
        subprocess.Popen([edge, f"--app={adres}", f"--user-data-dir={profil}", "--window-size=960,1040",
                          "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
                          "--disable-extensions"], creationflags=SESSIZ)
    else:  # Edge yoksa varsayilan tarayici
        import webbrowser
        webbrowser.open(adres)


def gizli_konsol() -> None:
    """Pencereli exe'nin konsolu yok: ajanin actigi her konsol programi (git, docker, powershell) Windows'ta yeni,
    gorunur bir konsol alir; ekranda pencere yanip soner ve bu konsollar kapanirken git CTRL_C ile olur
    (cikis kodu 0xC000013A; geri alma noktasi alinamiyordu). Her alt surec gizli konsolla baslar.
    VS Code eklentisinde ajan python.exe'dir ve gizli konsolu alt sureclere gecer; orada gerek yok."""
    if os.name != "nt" or not DONDURULMUS:
        return
    asil = subprocess.Popen.__init__

    def gizli(self, *a, **k):
        if len(a) < 12 and not k.get("creationflags"):
            k["creationflags"] = SESSIZ
        asil(self, *a, **k)

    subprocess.Popen.__init__ = gizli


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--ajan":  # paketlenmis exe ajanin kendisi olarak da calisir
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        gizli_konsol()
        sys.path.insert(0, str(KAYNAK))
        import ajan
        return ajan.main()
    uyg = Uygulama()
    threading.Thread(target=uyg.saglik_denetle, daemon=True).start()
    sunucu = Sunucu(("127.0.0.1", 0), None)
    port = sunucu.server_address[1]
    sunucu.RequestHandlerClass = isleyici(uyg, port)
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    adres = f"http://127.0.0.1:{port}/?t={uyg.anahtar}"
    if os.environ.get("KOD_AJANI_PENCERE") == "0":  # deneme: pencere acma, adresi yaz
        VERI.mkdir(parents=True, exist_ok=True)
        (VERI / "adres.txt").write_text(adres, encoding="utf-8")  # pencereli exe'de stdout yok
        if sys.stdout:
            print(adres, flush=True)
    else:
        pencere_ac(adres)
    acilis = time.time()
    try:
        while True:
            time.sleep(2)
            bagli = bool(uyg.dinleyiciler)
            if not bagli and time.time() - max(uyg.son_baglanti, acilis) > (YAYIN_SURESI if uyg.son_baglanti > acilis else 90):
                break  # pencere kapandi (ya da hic acilamadi)
    except KeyboardInterrupt:
        pass
    uyg.ajan_kapat()
    uyg.gecmis_kaydet()
    sunucu.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
