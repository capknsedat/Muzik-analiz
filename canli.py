"""Canlı mod: setlistteki şarkıları çalar, aynı anda LTC üretir ve Art-Net timecode gönderir.

- Ses kartı: istenen çıkış cihazı; müzik sol / sağ ve LTC istenen kanallara (ör. 1-2 PA mikseri, 3 grandMA3 LTC girişi).
- Her şarkının kendi TC başlangıcı var (varsayılan: 1. şarkı 01:00:00:00, 2. şarkı 02:00:00:00 ...).
  grandMA3'te o şarkının timecode'u aynı saate ayarlanır (plugin'deki "LTC başlangıç saati").
- Dış senkron (chase): başka bir kaynaktan gelen timecode'a kilitlenir. Kaynak ses girişinden LTC ya da ağdan
  Art-Net timecode olabilir. Gelen zaman hangi şarkının aralığındaysa o şarkı o noktadan çalar; timecode durursa durur.
- Art-Net: kendi zamanımızı OpTimeCode paketiyle ağa yollar (konsol LTC kablosuz alabilir).
"""
import json
import re
import os
import socket
import sys
import struct
import threading
import time
import traceback

import numpy as np

os.environ.setdefault("SD_ENABLE_ASIO", "1")  # Windows'ta ASIO sürücüleri de listelensin (sounddevice paketinde var)

import ltc  # noqa: E402

FPS_TIP = {24: 0, 25: 1, 29.97: 2, 30: 3}
TIP_FPS = {0: 24, 1: 25, 2: 30, 3: 30}
ARTNET_PORT = 6454

VARSAYILAN = {
    "cihaz": "",  # çıkış cihazının adı (boş = sistemin varsayılanı)
    "sr": 48000,
    "blok": 1024,  # 4K video + sonraki şarkı yüklenirken 512 örnekte (10.7 ms) ses takılabiliyordu; 1024 stres testinde 0 takılma
    "muzik_sol": 1, "muzik_sag": 2,  # 1 tabanlı çıkış kanalları, 0 = kapalı
    "ltc_kanal": 0,
    "muzik_db": 0.0, "ltc_db": -12.0,
    "fps": 30,  # MA3 timecode ile aynı (ofset de 30 fps)
    "on_ltc": 0.0,  # şarkıdan önce LTC kaç saniye önce başlasın (konsol kilitlensin)
    "son_ltc": 0.0,
    "otomatik_devam": False,
    "hizli_ac": False,  # True: şarkı ilk 4 sn çözülünce çalar, kalanı çalarken arkada çözülür (geçiş hızlı). False (v3 gibi, varsayılan): önce tamamen çözülür
    "bosluk": 2.0,  # otomatik devamda şarkılar arası sessizlik (saniye, ön LTC dahil değil)
    "artnet": {"gonder": False, "ip": "255.255.255.255", "hep": False, "kart": "", "akis": 0},  # akis: Art-Net Stream ID (MA3 DMX Protocols satırındaki Stream ID ile aynı olmalı) · kart: gönderilecek ağ kartının IP'si (boş = Windows seçer)
    "mtc": {"gonder": False, "port": "", "hep": False},  # MIDI Timecode çıkışı (5 pin DIN / USB MIDI)
    "chase": {"acik": False, "kaynak": "ltc", "cihaz": "", "kanal": 1, "kilit_kare": 3, "birak_ms": 600,
              "artnet_ip": "0.0.0.0", "midi_port": ""},
    # MIDI kontrol: pad / tuş / knob ile setlist (USB ya da ağdan rtpMIDI). esle: {aksiyon: {"tip": nota|cc|pc, "kanal": 1-16, "no": n}}
    "midi_kontrol": {"port": "", "esle": {}},
    "ma3": {"ip": "", "port": 8000, "prefix": "gma3", "test_seq": 999, "test_tc": 999, "bpm_master": "",
            "tc_no": "", "ofset_kare": 0, "tc_slot": 1, "osc_satir": 2, "dinle_port": 8001,
            "oto_play": False, "lua_paket": True, "gorunen_ad": ""},  # lua_paket: efekt komutları Lua paketleriyle (kapalı: tek tek OSC, yavaş, yedek)  # oto_play: setlistte parça değişince MA3'te o parçanın timecode'u seçilir, önceki parçanın sequence'ları Off
}


MIDI_AKSIYON = {"cal": "Çal / duraklat", "dur": "Dur", "onceki": "Önceki", "sonraki": "Sonraki"}


def midi_yazi(e):
    no = int(e.get("no") or 0)
    if e.get("tip") == "nota":
        ad = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][no % 12] + str(no // 12 - 1)
        return f"Nota {no} ({ad}) · K{e.get('kanal')}"
    return f"{'CC' if e.get('tip') == 'cc' else 'Program'} {no} · K{e.get('kanal')}"


def midi_kisa(e):
    return f"{ {'nota': 'N', 'cc': 'CC'}.get(e.get('tip'), 'PC') }{int(e.get('no') or 0)}" + (f" K{e.get('kanal')}" if int(e.get("kanal") or 1) != 1 else "")


def _sd():
    import sounddevice as sd
    return sd


def _yayin(ip, onek):
    try:
        import ipaddress
        return str(ipaddress.IPv4Network(f"{ip}/{int(onek)}", strict=False).broadcast_address)
    except Exception:
        return ""


_AG = {"t": 0.0, "l": []}


def ag_kartlari_tum():
    """169.254.x (link-local) kartlar dahil: Pioneer cihazları DHCP'siz ağda bu adresleri alır."""
    ag_kartlari()
    return _AG.get("tum") or _AG["l"]


def ag_kartlari():
    """Bilgisayardaki IPv4 ağ kartları: [{ad, ip, onek, yayin}]. 15 sn önbellekli."""
    if time.monotonic() - _AG["t"] < 15 and _AG["l"]:
        return _AG["l"]
    l = []
    try:
        import subprocess
        if sys.platform == "win32":
            komut = ["powershell", "-NoProfile", "-Command",
                     "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,IPAddress,PrefixLength | ConvertTo-Json -Compress"]
            # Türkçe kart adları (Ağ, Kablosuz…) için UTF-8; çözülemeyen bayt hata vermesin
            r = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8,
                               creationflags=0x08000000)
            j = json.loads(r.stdout or "[]")
            for x in (j if isinstance(j, list) else [j]):
                l.append({"ad": str(x.get("InterfaceAlias") or ""), "ip": str(x.get("IPAddress") or ""),
                          "onek": int(x.get("PrefixLength") or 24)})
        else:
            r = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
            for k in json.loads(r.stdout or "[]"):
                for a in k.get("addr_info", []):
                    l.append({"ad": k.get("ifname", ""), "ip": a.get("local", ""), "onek": int(a.get("prefixlen") or 24)})
    except Exception:
        pass
    if not l:  # yedek: yalnız IP'ler (ad yok)
        try:
            for ip in sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}):
                l.append({"ad": "", "ip": ip, "onek": 24})
        except Exception:
            pass
        if not any(x["ip"] == "127.0.0.1" for x in l):
            l.append({"ad": "Loopback", "ip": "127.0.0.1", "onek": 8})
    for x in l:
        x["yayin"] = _yayin(x["ip"], x["onek"])
    _AG["tum"] = [x for x in l if x["ip"]]  # Pro DJ Link ağları çoğu zaman 169.254.x (DHCP'siz): onlar için hepsi
    l = [x for x in l if x["ip"] and not x["ip"].startswith("169.254.")] or l
    l.sort(key=lambda x: (x["ip"].startswith("127."), x["ad"]))
    _AG.update(t=time.monotonic(), l=l)
    return l


def cihazlar(ag=False):
    try:
        sd = _sd()
        apis = sd.query_hostapis()
        out = []
        for i, d in enumerate(sd.query_devices()):
            out.append({"no": i, "ad": d["name"], "api": apis[d["hostapi"]]["name"], "cikis": d["max_output_channels"],
                        "giris": d["max_input_channels"], "sr": int(d["default_samplerate"])})
        import mtc
        mo, mi = mtc.portlar()
        return {"cihazlar": out, "midi_cikis": mo, "midi_giris": mi, "ag": ag_kartlari() if ag else []}
    except Exception as e:
        import mtc
        mo, mi = mtc.portlar()
        return {"cihazlar": [], "hata": f"{type(e).__name__}: {e}", "midi_cikis": mo, "midi_giris": mi, "ag": ag_kartlari() if ag else []}


def _cihaz_bul(ad, cikis=True):
    """Kayıtlı ad 'Ad (API)' biçiminde; bulunamazsa None (varsayılan cihaz)."""
    if not ad:
        return None
    for d in cihazlar()["cihazlar"]:
        if f"{d['ad']} ({d['api']})" == ad and (d["cikis"] if cikis else d["giris"]):
            return d["no"]
    raise RuntimeError(f"ses cihazı bulunamadı: {ad}")


def tc_saniye(s, fps=25):
    """'HH:MM:SS:FF' ya da saniye -> saniye."""
    if isinstance(s, (int, float)):
        return float(s)
    p = [int(x or 0) for x in str(s).replace(";", ":").replace(".", ":").split(":")]
    while len(p) < 4:
        p.append(0)
    h, m, sn, f = p[:4]
    return h * 3600 + m * 60 + sn + f / fps


def tc_yazi(sn, fps=25):
    return ltc.tc_str(max(0.0, sn), int(round(fps)))


def ana_sec_lua(tc):
    """Auto play: timecode'daki track'lerden adı ANA olan ("<şarkı> ANA") sequence'i (yoksa ilk sequence'i) seçili sequence yapar.
    Sequence Sheet'i 'seçili sequence'i izleyen pencereler o şarkının ANA'sını gösterir. Plugin yok, tek Lua satırı."""
    return ('Lua "local ok,e=pcall(function() local tc=DataPool().Timecodes[%d] if not tc then return end local ilk,ana=nil,nil '
            "for _,g in ipairs(tc:Children()) do for _,t in ipairs(g:Children()) do local ok2,s=pcall(function() return t.target end) "
            "if ok2 and s and s:GetClass()=='Sequence' then ilk=ilk or s local n=string.upper(s.name or '') if ana==nil and (n=='ANA' or n:sub(-4)==' ANA') then ana=s end end end end "
            "local s=ana or ilk if s then Cmd('Select Sequence '..s.no) end end) "
            "if not ok then Printf('MuzikAnaliz auto play (ANA sec): '..tostring(e)) end\"" % int(tc))


# ---------------- Art-Net ----------------

def artnet_paket(sn, fps=25, akis=0):
    """ArtTimeCode (OpCode 0x9700, 19 bayt). akis = Stream ID (Art-Net 4; eski Filler2 baytı)."""
    q = int(round(fps))
    k = int(sn * q + 1e-6)
    f = k % q
    s = (k // q) % 60
    m = (k // (q * 60)) % 60
    h = (k // (q * 3600)) % 24
    return (b"Art-Net\x00" + struct.pack("<H", 0x9700) + bytes([0, 14, 0, int(akis) & 255, f, s, m, h, FPS_TIP.get(fps, 1)]))


def artnet_coz(p):
    if len(p) < 19 or p[:8] != b"Art-Net\x00" or struct.unpack("<H", p[8:10])[0] != 0x9700:
        return None
    f, s, m, h, tip = p[14], p[15], p[16], p[17], p[18]
    fps = TIP_FPS.get(tip, 25)
    return h * 3600 + m * 60 + s + f / fps, fps


# ---------------- Parça ----------------

def ma3_bpm_komutu(master, bpm):
    """'3.1', 124 -> 'Master 3.1 At BPM 124'. Speed master 16 sesle BPM takip ettiği için kabul edilmez."""
    m = re.fullmatch(r"\s*(?:3\.)?(\d{1,2})\s*", str(master or ""))
    try:
        b = float(bpm or 0)
    except (TypeError, ValueError):
        return None
    if not m or not 1 <= int(m.group(1)) <= 15 or not 0 < b <= 225:
        return None
    return f"Master 3.{int(m.group(1))} At BPM {b:g}" if b == round(b, 2) else f"Master 3.{int(m.group(1))} At BPM {b:.2f}"


def _oncelik_ver(surec=False):
    """v3'teki gibi: öncelik ayarı YAPILMAZ. (v4-v5'te süreç 'yüksek', zamanlama iş parçacıkları 'en yüksek' ve
    Python iş parçacığı geçişi 1 ms yapılmıştı; GIL yüzünden şarkı açma ve arayüz dakikalarca kilitleniyordu.)"""
    return


def kare_zamanlayici(fps_fn, gonder, dur, gec_sinir=0.25):
    """Saat gibi kare kare çağırır: n. kare t0 + n/fps'te (son tarihli; eski yol 10 ms döngüde aralığa bakıyordu, kayıyor ve
    yük altında 30 fps yerine ~22 kare gidiyordu). Uyanma gecikse bile kare sayısı kaymaz; çok gecikirse (gec_sinir sn,
    uyku / askı) saati şimdiye alır, kaçan kareleri art arda basmaz. fps değişince yeniden başlar. gonder(n, hedef_zaman)."""
    fps = float(fps_fn() or 25)
    t0, n = time.monotonic(), 0
    while not dur():
        f = float(fps_fn() or 25)
        if f != fps:
            fps, t0, n = f, time.monotonic(), 0
        hedef = t0 + n / fps
        kalan = hedef - time.monotonic()
        if kalan > 0:
            time.sleep(kalan)
            continue
        if -kalan > gec_sinir:
            t0, n = time.monotonic(), 0
            continue
        try:
            gonder(n, hedef)
        except Exception:
            pass
        n += 1


DOGRUDAN_OKU = (".mp3", ".wav", ".flac", ".ogg", ".aif", ".aiff")


def _yan_ses(dosya):
    """Videonun yanında analizden kalan wav / mp3 (varsa)."""
    for uz in (".wav", ".mp3"):
        yan = os.path.splitext(dosya)[0] + uz
        if os.path.isfile(yan):
            return yan
    return None


def _onbellek_yolu(dosya, sr, onbellek):
    import hashlib
    try:
        st = os.stat(dosya)
    except OSError:
        return None
    anahtar = hashlib.sha1(os.path.abspath(dosya).encode("utf-8", "replace")).hexdigest()[:16]
    return os.path.join(onbellek, f"{anahtar}_{st.st_size}_{int(st.st_mtime)}_{sr}.wav")


def _ses_cikar_cocuk(dosya, sr, yol, subtype="PCM_16"):
    """Ayrı süreçte: videonun sesini çıkarıp önbelleğe wav yazar (ana programın GIL'ini hiç meşgul etmez)."""
    try:
        import ses as _s
        _s.cocuk_hazirla("video_ses")
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
        else:
            os.nice(10)
    except Exception:
        pass
    import ses
    import soundfile as sf
    y = ses.oku(dosya, sr)
    if y.ndim == 1:
        y = np.stack([y, y])
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    gecici = yol + ".yaziliyor.wav"
    sf.write(gecici, np.ascontiguousarray(y[:2].T), sr, subtype=subtype)
    os.replace(gecici, yol)


def _ses_oku_onbellekli(dosya, sr, iptal=None, onbellek=None):
    """Setlist şarkısının sesi. mp3 / wav: v3'teki gibi librosa (hızlı). mp4 / mov gibi videolarda ses çıkarmak uzun sürüyor
    (4-5 dk'lık klip 5-10 sn, büyük videoda daha çok): ilk açılışta çıkarılan ses onbellek klasörüne wav olarak yazılır,
    sonraki açılışlar oradan (yarım saniyenin altında) okunur. Video çözülürken iptal edilebilir (başka şarkı seçildiyse)."""
    import ses
    if os.path.splitext(dosya)[1].lower() not in DOGRUDAN_OKU:
        # Analizde videonun sesi zaten yanına wav olarak çıkarılıyor: varsa onu oku (saniyenin altında; video çözmek
        # büyük klipte 10+ sn sürüyor ve o sırada bütün program donuyordu)
        yan = _yan_ses(dosya)
        if yan:
            try:
                return ses.oku(yan, sr)
            except Exception:
                pass
    if os.path.splitext(dosya)[1].lower() in DOGRUDAN_OKU and onbellek:
        # arka planda ayrı süreçte hazırlanmış wav varsa ondan oku (çözme / örnek hızı dönüşümü ana programda yapılmaz)
        yol = _onbellek_yolu(dosya, sr, onbellek)
        if yol and os.path.isfile(yol):
            try:
                import soundfile as sf
                y, _ = sf.read(yol, dtype="float32", always_2d=True)
                return y.T
            except Exception:
                pass
    if os.path.splitext(dosya)[1].lower() in DOGRUDAN_OKU or not onbellek:
        return ses.oku(dosya, sr) if os.path.splitext(dosya)[1].lower() in DOGRUDAN_OKU else ses.oku(dosya, sr, iptal=iptal)
    import soundfile as sf
    yol = _onbellek_yolu(dosya, sr, onbellek)
    if not yol:
        return ses.oku(dosya, sr, iptal=iptal)
    if os.path.isfile(yol):
        try:
            y, _ = sf.read(yol, dtype="float32", always_2d=True)
            return y.T
        except Exception:
            pass
    y = ses.oku(dosya, sr, iptal=iptal)
    if y.ndim == 1:
        y = np.stack([y, y])

    def yaz():
        try:
            os.makedirs(onbellek, exist_ok=True)
            gecici = yol + ".yaziliyor.wav"
            sf.write(gecici, np.ascontiguousarray(y[:2].T), sr, subtype="PCM_16")
            os.replace(gecici, yol)
        except Exception as e:
            print("ses önbelleği yazılamadı:", e)
    threading.Thread(target=yaz, daemon=True).start()
    return y


class Parca:
    """v3'teki gibi: setlist şarkısı (2, n) float32, açılırken bir kez tamamen çözülür. Akışlı / yarım açma yok."""

    def __init__(self, dosya, sr, iptal=None, hizli=False, onbellek=None):
        import ses
        self.dosya = dosya
        self.sr = sr
        if iptal is not None and iptal():
            raise ses.Iptal()
        self.muzik = np.ascontiguousarray(_ses_oku_onbellekli(dosya, sr, iptal, onbellek), dtype=np.float32)  # (2, n)
        if self.muzik.ndim == 1:
            self.muzik = np.ascontiguousarray(np.stack([self.muzik, self.muzik]))
        self.n = self.hazir = self.muzik.shape[1]
        self.sure = self.n / sr
        self.tam = True

    def birak(self):
        pass


def _tc_no(v):
    try:
        n = int(float(str(v).strip()))
        return n if n >= 1 else ""
    except (TypeError, ValueError):
        return ""


def sarki_tc_no(kok, jid):
    """Şarkının analizindeki MA3 timecode no'su (setlistte TC no boşsa bu kullanılır); okunamazsa None."""
    if not jid:
        return None
    fp = os.path.join(os.path.dirname(kok), jid, "seritler.json")
    if not os.path.isfile(fp):
        return None
    try:
        mt = os.path.getmtime(fp)
        k = _TC_ONB.get(fp)
        if k and k[0] == mt:
            return k[1]
        with open(fp, encoding="utf-8") as f:
            n = int(float((json.load(f).get("ma3") or {}).get("tc_no") or 101))
        _TC_ONB[fp] = (mt, n)
        return n
    except Exception:
        return None


_TC_ONB = {}  # seritler.json -> (değişme zamanı, tc no): setlist her açılışta bütün şarkıları baştan okumasın


class Motor:
    def __init__(self, kok):
        self.kok = kok
        os.makedirs(kok, exist_ok=True)
        self.ayar = json.loads(json.dumps(VARSAYILAN))
        self.setlist = {"ad": "Setlist", "parcalar": []}
        self._yukle_kayit()
        self.kilit = threading.RLock()
        self.durum = "dur"  # dur | caliyor | duraklat | yukleniyor | bekliyor (chase: timecode yok)
        self.indeks = 0
        self.parca = None
        self.pos = 0  # şarkı zaman çizgisinde örnek (0 = müzik başı, negatif = ön LTC)
        self.pos_t = time.monotonic()
        self.bitti = False
        self.hata = ""
        self.stream = None
        self.giris = None
        self.okuyucu = None
        self.dis = None  # (tc_sn, monotonic, fps, kaynak)
        self.onbellek = {}
        self._yuk = {}  # (dosya, sr) -> Event: o dosya şu an çözülüyor (aynı dosya iki iş parçacığında birden çözülmesin)
        self._yuk_kilit = threading.Lock()
        self._gen = 0  # her şarkı geçişinde artar; eski yüklemeler bunu görüp bırakır
        self._yukte_komut = None
        self._onceki_durum = "dur"
        self.ses_bilgi = ""
        self._artnet_sock = None
        self._artnet_dinle = None
        self._calis = True
        self.midi_giris = self.midi_cikis = None
        self.mtc_okuyucu = None
        self._midi_cikis_ad = ""
        self._mtc_son = None
        self.kontrol_giris = None
        self._kontrol_ad = ""
        self.midi_ogren = None  # "Al" basıldı: gelen ilk pad / tuş bu aksiyona atanır
        self.midi_son = ""  # en son gelen MIDI (ekranda görünür)
        self.midi_sc = False  # Map modu (Ayarlar > MIDI kontrol): panelde atanabilen düğmeler mor olur
        self._midi_t = {}
        _oncelik_ver(surec=True)
        threading.Thread(target=self._isit, daemon=True).start()
        threading.Thread(target=self._video_sesleri_hazirla, daemon=True).start()
        threading.Thread(target=self._mtc_dongu, daemon=True).start()
        threading.Thread(target=self._artnet_dongu, daemon=True).start()
        threading.Thread(target=self._dongu, daemon=True).start()
        threading.Thread(target=self.kontrol_ac, daemon=True).start()

    # ---- kayıt ----
    def _yol(self, ad):
        return os.path.join(self.kok, ad)

    def _yukle_kayit(self):
        try:
            a = json.load(open(self._yol("ayar.json"), encoding="utf-8"))
            for k, v in a.items():
                if isinstance(v, dict) and isinstance(self.ayar.get(k), dict):
                    self.ayar[k].update(v)
                elif k in self.ayar:
                    self.ayar[k] = v
            import mtc  # eski sürüm bozuk Türkçe port adı kaydetmiş olabilir
            self.ayar["mtc"]["port"] = mtc._duz(self.ayar["mtc"].get("port") or "")
            self.ayar["chase"]["midi_port"] = mtc._duz(self.ayar["chase"].get("midi_port") or "")
            self.ayar["midi_kontrol"]["port"] = mtc._duz(self.ayar["midi_kontrol"].get("port") or "")
        except Exception:
            pass
        try:
            self.setlist = json.load(open(self._yol("setlist.json"), encoding="utf-8"))
        except Exception:
            pass

    def kaydet(self):
        json.dump(self.ayar, open(self._yol("ayar.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        json.dump(self.setlist, open(self._yol("setlist.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def setlist_ad_kaydet(self, ad):
        d = os.path.join(self.kok, "setlistler")
        os.makedirs(d, exist_ok=True)
        ad = "".join(c for c in ad if c.isalnum() or c in " _-").strip()[:40] or "setlist"
        self.setlist["ad"] = ad
        json.dump(self.setlist, open(os.path.join(d, ad + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        self.kaydet()
        return ad

    def setlistler(self):
        d = os.path.join(self.kok, "setlistler")
        return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []

    def setlist_ac(self, ad):
        fp = os.path.join(self.kok, "setlistler", os.path.basename(ad) + ".json")
        self.setlist_ayarla(json.load(open(fp, encoding="utf-8")))

    def _on_sn(self):
        """Şarkı başlamadan önceki timecode payı. LTC çıkışı kapalıyken (Art-Net / MTC konsolu hemen yakalar)
        en çok 0,5 sn: aksi halde her şarkı 2 sn sessizlikle başlıyor gibi görünüyordu."""
        on = float(self.ayar["on_ltc"])
        return on if int(self.ayar.get("ltc_kanal") or 0) > 0 else min(on, 0.5)

    def setlist_ayarla(self, sl):
        temiz = []
        for p in sl.get("parcalar") or []:
            if not p.get("dosya"):
                continue
            temiz.append({"ad": str(p.get("ad") or os.path.basename(p["dosya"]))[:80], "dosya": str(p["dosya"]),
                          "tc": str(p.get("tc") or "01:00:00:00"), "tc_in": str(p.get("tc_in") or ""), "sure": float(p.get("sure") or 0),
                          "analiz": p.get("analiz") or "", "db": float(p.get("db") or 0),
                          "ofset": max(0.0, float(p.get("ofset") or 0)),  # TIME SHIFT: müzik bu kadar sn geç başlar (TC şarkının başından akar)
                          "bpm": float(p.get("bpm") or 0), "kilit": bool(p.get("kilit")),
                          "kilit_in": bool(p.get("kilit_in")),
                          "tc_no": _tc_no(p.get("tc_no"))})  # MA3 timecode no (boş = şarkının kendi no'su); Auto play bunu seçer
        with self.kilit:
            # sıra değişince (sürükle bırak) çalan şarkı aynı kalsın: indeksi şarkının yeni yerine taşı
            eski = self.setlist["parcalar"][self.indeks] if 0 <= self.indeks < len(self.setlist.get("parcalar") or []) else None
            yeni_i = None
            if eski:
                ayni = [i for i, p in enumerate(temiz) if p["dosya"] == eski["dosya"]]
                yeni_i = next((i for i in ayni if temiz[i]["tc"] == eski["tc"]), ayni[0] if len(ayni) == 1 else None)
            self.setlist = {"ad": str(sl.get("ad") or "Setlist")[:40], "parcalar": temiz}
            self.surum = getattr(self, "surum", 0) + 1
            self.indeks = yeni_i if yeni_i is not None else min(self.indeks, max(0, len(temiz) - 1))
            # çalan şarkı setlistten silindiyse sesi durdur (yoksa silinen şarkı çalmaya devam ediyor,
            # yeni eklenen şarkının videosu üstüne eski ses geliyordu)
            it = temiz[self.indeks] if 0 <= self.indeks < len(temiz) else None
            if self.parca is not None and (it is None or it["dosya"] != self.parca.dosya):
                self.durum = "dur"
                self.parca = None
                self.pos = 0
                self.bitti = False
            self._hata_sil("Şarkı açılamadı")  # setlist değişti (ör. açılamayan şarkı silindi): eski hata ekranda kalmasın
        self.kaydet()
        threading.Thread(target=self._on_yukle, daemon=True).start()
        threading.Thread(target=self._video_sesleri_hazirla, daemon=True).start()

    def ayarla(self, a):
        sesli = ("cihaz", "sr", "blok", "muzik_sol", "muzik_sag", "ltc_kanal", "chase")
        eski = json.dumps({k: self.ayar[k] for k in sesli}, sort_keys=True)
        oto0 = bool(self.ayar["ma3"].get("oto_play"))
        for k, v in a.items():
            if isinstance(v, dict) and isinstance(self.ayar.get(k), dict):
                self.ayar[k].update(v)
            elif k in VARSAYILAN:
                self.ayar[k] = type(VARSAYILAN[k])(v) if VARSAYILAN[k] is not None else v
        c = self.ayar["chase"]  # 0 ya da boş: sürekli atlama / kesik sayma (müzik takır tukur) olmasın
        try:
            c["kilit_kare"] = max(1, int(float(c.get("kilit_kare") or 3)))
        except (TypeError, ValueError):
            c["kilit_kare"] = 3
        try:
            c["birak_ms"] = max(200, int(float(c.get("birak_ms") or 600)))
        except (TypeError, ValueError):
            c["birak_ms"] = 600
        try:  # Stream ID 0-255 (boş / bozuk: 0)
            self.ayar["artnet"]["akis"] = min(255, max(0, int(float(self.ayar["artnet"].get("akis") or 0))))
        except (TypeError, ValueError):
            self.ayar["artnet"]["akis"] = 0
        self.kaydet()
        if not oto0 and self.ayar["ma3"].get("oto_play"):  # Auto play açıldı: o anki şarkının timecode'u seçilir, diğerleri Off
            self.oto_play(None, self._oge(), hepsi=True)
        if json.dumps({k: self.ayar[k] for k in sesli}, sort_keys=True) != eski and (self.stream or self.ayar["chase"]["acik"]):
            self.ses_ac()
        else:
            self.mtc_ac()
            self.kontrol_ac()

    # ---- ses akışı ----
    def ses_ac(self):
        """Çıkış (ve chase için giriş) akışını ayarlara göre yeniden açar."""
        self.ses_kapat()
        self.hata = ""
        a = self.ayar
        self.kontrol_ac()  # chase aynı MIDI portu açacaksa kontrol kendi açtığını önce bıraksın
        try:
            sd = _sd()
            dev = _cihaz_bul(a["cihaz"])
            kanallar = max(2, int(a["muzik_sol"]), int(a["muzik_sag"]), int(a["ltc_kanal"]))
            sr = int(a["sr"])
            if sr != (self.parca.sr if self.parca else sr):
                self.onbellek.clear()
                self.parca = None
            self.stream = sd.OutputStream(device=dev, samplerate=sr, channels=kanallar, dtype="float32",
                                          blocksize=int(a["blok"]), latency="low", callback=self._cb)
            self.stream.start()
            self.ses_bilgi = f"{kanallar} kanal, {sr} Hz, gecikme {self.stream.latency * 1000:.0f} ms"
        except Exception as e:
            self.stream = None
            self.hata = f"Ses çıkışı açılamadı: {e}"
        c = a["chase"]
        if c["acik"] and c["kaynak"] == "ltc":
            try:
                sd = _sd()
                dev = _cihaz_bul(c["cihaz"], cikis=False)
                info = sd.query_devices(dev, "input")
                kan = max(1, min(int(c["kanal"]), info["max_input_channels"]))
                sr = int(info["default_samplerate"])
                self.okuyucu = ltc.Okuyucu(sr)

                def gcb(indata, frames, tinfo, status, k=kan - 1):
                    self.okuyucu.besle(indata[:, k].copy(), time.monotonic())

                self.giris = sd.InputStream(device=dev, samplerate=sr, channels=kan, dtype="float32",
                                            blocksize=256, latency="low", callback=gcb)
                self.giris.start()
            except Exception as e:
                self.giris = None
                self.hata = (self.hata + " · " if self.hata else "") + f"LTC girişi açılamadı: {e}"
        if c["acik"] and c["kaynak"] == "artnet":
            self._artnet_dinle_ac(c.get("artnet_ip") or "0.0.0.0")
        if c["acik"] and c["kaynak"] == "pdjl":
            try:
                dj = self.djlink()
                if not dj.ayar.get("acik"):
                    dj.ayar_yaz({"acik": True})
                dj.baslat()
            except Exception as e:
                self.hata = (self.hata + " · " if self.hata else "") + f"Pro DJ Link açılamadı: {e}"
        if c["acik"] and c["kaynak"] == "mtc":
            try:
                import mtc
                self.mtc_okuyucu = mtc.Okuyucu()
                def mcb(msg):
                    self.mtc_okuyucu.besle(msg, time.monotonic())
                    if self._kontrol_ortak():
                        self.midi_geldi(msg)
                self.midi_giris = mtc.giris_ac(c.get("midi_port") or "", mcb)
            except Exception as e:
                self.midi_giris = None
                self.hata = (self.hata + " · " if self.hata else "") + f"MIDI girişi açılamadı: {e}"
        self.mtc_ac()
        self.kontrol_ac()

    # ---- MIDI kontrol (pad / tuş ile setlist) ----
    def _kontrol_ortak(self):
        """Kontrol cihazı chase'in MTC girişiyle aynı port mu (Windows'ta bir port iki kez açılamıyor: o zaman chase girişi paylaşılır)."""
        import mtc
        c, k = self.ayar["chase"], self.ayar["midi_kontrol"].get("port") or ""
        return bool(k) and c.get("acik") and c.get("kaynak") == "mtc" and mtc._kok(c.get("midi_port")) == mtc._kok(k)

    def kontrol_ac(self):
        """MIDI kontrol girişini ayara göre açar / kapatır."""
        import mtc
        ad = self.ayar["midi_kontrol"].get("port") or ""
        istenen = "" if (not ad or self._kontrol_ortak()) else ad
        if self.kontrol_giris is not None and self._kontrol_ad != istenen:
            try:
                self.kontrol_giris.close_port()
            except Exception:
                pass
            self.kontrol_giris, self._kontrol_ad = None, ""
        if istenen and self.kontrol_giris is None:
            try:
                import rtmidi
                g = rtmidi.MidiIn()
                n = mtc._bul(g, istenen)
                if n < 0:
                    raise RuntimeError(f"bulunamadı: {mtc._duz(istenen)}")
                g.open_port(n)
                g.ignore_types(sysex=True, timing=True, active_sense=True)
                g.set_callback(lambda ev, data=None: self.midi_geldi(ev[0]))
                self.kontrol_giris, self._kontrol_ad = g, istenen
                self._hata_sil("MIDI kontrol")
            except Exception as e:
                self.hata = (self.hata + " · " if self.hata else "") + f"MIDI kontrol girişi açılamadı: {e}"

    @staticmethod
    def midi_coz(msg):
        """Ham MIDI -> (tip, kanal, no) ya da None. Yalnız basma sayılır: Note On (hız > 0), CC (değer > 0), Program Change."""
        if not msg or len(msg) < 2:
            return None
        t, ch = msg[0] & 0xF0, (msg[0] & 0x0F) + 1
        if t == 0x90 and len(msg) > 2 and msg[2] > 0:
            return "nota", ch, msg[1]
        if t == 0xB0 and len(msg) > 2 and msg[2] > 0:
            return "cc", ch, msg[1]
        if t == 0xC0:
            return "pc", ch, msg[1]
        return None

    def midi_geldi(self, msg):
        m = self.midi_coz(list(msg))
        if not m:
            return
        tip, ch, no = m
        self.midi_son = midi_yazi({"tip": tip, "kanal": ch, "no": no})
        esle = self.ayar["midi_kontrol"].setdefault("esle", {})
        if self.midi_ogren:
            aks, self.midi_ogren = self.midi_ogren, None
            for k in [k for k, v in esle.items() if (v.get("tip"), v.get("kanal"), v.get("no")) == m]:
                del esle[k]  # aynı tuş iki işe atanmasın
            esle[aks] = {"tip": tip, "kanal": ch, "no": no}
            self._midi_t[aks] = time.monotonic()  # öğrenirken basılan tuş hemen çalıştırmasın
            self.kaydet()
            return
        for aks, v in list(esle.items()):
            if (v.get("tip"), int(v.get("kanal") or 0), int(v.get("no") or -1)) == m:
                t = time.monotonic()
                if t - self._midi_t.get(aks, 0) < 0.25:  # knob / pad tekrarları
                    return
                self._midi_t[aks] = t
                threading.Thread(target=self._midi_aksiyon, args=(aks,), daemon=True).start()
                return

    def _midi_aksiyon(self, aks):
        if aks == "cal":
            self.komut("duraklat" if self.durum == "caliyor" else "oynat")
        elif aks in ("oynat", "duraklat", "dur", "sonraki", "onceki"):
            self.komut(aks)
        elif aks.startswith("sarki:"):  # setlistteki şarkının play'i
            dosya = aks[6:]
            P = self.setlist.get("parcalar") or []
            i = next((k for k, p in enumerate(P) if p["dosya"] == dosya), None)
            if i is None:
                return
            if i == self.indeks and self.durum in ("caliyor", "yukleniyor"):
                return  # o şarkı zaten çalıyor: baştan başlatmaz, olduğu yerden devam eder
            if i == self.indeks and self.durum == "duraklat":
                self.komut("oynat")  # duraklatılmışsa kaldığı yerden
            else:
                self.komut("git", i)  # başka şarkı çalıyorsa ya da durmuşsa: bu şarkıya geç, baştan çal

    def mtc_ac(self):
        """MTC çıkış portunu ayara göre açar / kapatır."""
        m = self.ayar["mtc"]
        if self.midi_cikis is not None and (not m["gonder"] or m["port"] != self._midi_cikis_ad):
            try:
                self.midi_cikis.close_port()
            except Exception:
                pass
            self.midi_cikis = None
        if m["gonder"] and self.midi_cikis is None and m["port"]:
            try:
                import mtc
                self.midi_cikis = mtc.cikis_ac(m["port"])
                self._midi_cikis_ad = m["port"]
                self._mtc_son = None
            except Exception as e:
                self.hata = (self.hata + " · " if self.hata else "") + f"MIDI çıkışı açılamadı: {e}"

    def ses_kapat(self):
        for s in (self.stream, self.giris):
            try:
                if s is not None:
                    s.stop()
                    s.close()
            except Exception:
                pass
        self.stream = self.giris = None
        self.okuyucu = None
        if self.midi_giris is not None:
            try:
                self.midi_giris.close_port()
            except Exception:
                pass
            self.midi_giris = None
        self.mtc_okuyucu = None
        if self._artnet_dinle is not None:
            try:
                self._artnet_dinle.close()
            except Exception:
                pass
            self._artnet_dinle = None

    def _isit(self):
        """librosa'nın ilk kullanımı (içe aktarma + derleme) 1-2 sn sürüp ses iş parçacığını bekletiyor;
        açılışta, müzik çalmadan önce bir kez yapılır."""
        try:
            import librosa
            librosa.resample(np.zeros(4410, dtype=np.float32), orig_sr=44100, target_sr=48000)
        except Exception:
            pass

    def _cb(self, out, frames, tinfo, status):
        out.fill(0)
        if status and getattr(status, "output_underflow", False) and self.durum == "caliyor":
            self.takilma = getattr(self, "takilma", 0) + 1  # ses kartı boş kaldı (cızırtı / kesilme): ekranda sayılır
        try:
            self.isle(out, frames)
        except Exception:
            self.hata = "ses: " + traceback.format_exc()[-300:]

    def isle(self, out, frames):
        """Bir ses bloğunu doldurur (testlerde doğrudan çağrılır)."""
        p = self.parca
        if self.durum != "caliyor" or p is None:
            return
        a = self.ayar
        sr = p.sr
        pos = self.pos
        it = self._oge()
        n = p.n
        hz = p.hazir if not p.tam else n  # arkada okunmaya devam eden şarkıda yalnız hazır kısım
        mo = int(round(float((it or {}).get("ofset") or 0) * sr))  # TIME SHIFT: müzik mo örnek geç başlar
        mp = pos - mo
        # müzik
        g = 10 ** ((float(a["muzik_db"]) + float((it or {}).get("db") or 0)) / 20)
        if a["chase"]["acik"] and a["chase"].get("kaynak") == "pdjl":
            g = 0.0  # Pro DJ Link: müzik DJ'den geliyor, biz yalnız timecode (LTC / MTC / Art-Net) üretiyoruz
        a0, a1 = max(mp, 0), min(mp + frames, n, hz)
        if a1 > a0:
            o0 = a0 - mp
            for kan, sat in ((int(a["muzik_sol"]), 0), (int(a["muzik_sag"]), 1)):
                if 0 < kan <= out.shape[1]:
                    out[o0:o0 + a1 - a0, kan - 1] += p.muzik[sat, a0:a1] * g
        # LTC
        fps = int(a["fps"])
        lk = int(a["ltc_kanal"])
        pre = int(float(a["on_ltc"]) * sr)
        post = int(float(a["son_ltc"]) * sr)
        if 0 < lk <= out.shape[1] and it is not None and pos + frames > -pre and pos < n + mo + post:
            kare0 = int(round(tc_saniye(it["tc"], fps) * fps))
            out[:, lk - 1] = ltc.blok(kare0, pos, frames, sr, fps) * (10 ** (float(a["ltc_db"]) / 20))
        self.pos = pos + frames
        self.pos_t = time.monotonic()
        if self.pos >= n + mo + post:
            self.bitti = True

    # ---- durum ----
    def _oge(self, i=None):
        P = self.setlist["parcalar"]
        i = self.indeks if i is None else i
        return P[i] if 0 <= i < len(P) else None

    def _parca_al(self, i, iptal=None):
        it = self._oge(i)
        if it is None:
            return None
        sr = int(self.ayar["sr"])
        p = self._parca_yukle(it["dosya"], sr, iptal)
        it["sure"] = round(p.sure + float(it.get("ofset") or 0), 2)  # gösteri süresi: müzik ofseti + müzik
        self._bellek_temizle(i)
        return p

    def _parca_yukle(self, dosya, sr, iptal=None):
        """Dosyayı bir kez çözer. Başka bir iş parçacığı aynı dosyayı çözüyorsa onu bekler (eskiden şarkıya geçerken
        arka plan yüklemesiyle aynı dosya 2-3 kez birden çözülüyor, geçiş dakikalarca sürüyordu)."""
        key = (dosya, sr)
        while True:
            with self._yuk_kilit:
                p = self.onbellek.get(key)
                if p is not None:
                    return p
                ev = self._yuk.get(key)
                if ev is None:
                    ev = self._yuk[key] = threading.Event()
                    sahip = True
                else:
                    sahip = False
            if not sahip:
                ev.wait(180)
                continue
            try:
                p = Parca(dosya, sr, iptal, hizli=bool(self.ayar.get("hizli_ac")), onbellek=os.path.join(self.kok, "ses_onbellek"))
                with self._yuk_kilit:
                    self.onbellek[key] = p
                return p
            finally:
                with self._yuk_kilit:
                    self._yuk.pop(key, None)
                ev.set()

    def _bellek_temizle(self, i=None):
        """v3'teki gibi: bellekte yalnız çalan ve sıradaki şarkı (bir de o an açılmak istenen) tutulur.
        Arka planda bütün setlisti belleğe alma YOK (v4-v5'te kasmanın sebebiydi)."""
        # v3'teki gibi: önceki, çalan, sonraki (bir de açılmak istenen). Öncekini atınca geri dönüşte şarkı yeniden çözülüyordu.
        keep = {(self._oge(j) or {}).get("dosya") for j in (self.indeks - 1, self.indeks, self.indeks + 1, i)}
        sr = int(self.ayar["sr"])
        with self._yuk_kilit:
            for k in [k for k in list(self.onbellek) if k[0] not in keep or k[1] != sr]:
                eski = self.onbellek.pop(k, None)
                if eski is not None and eski is not self.parca:
                    eski.birak()

    def _video_sesleri_hazirla(self):
        """Setlistteki videoların (yanında analiz wav'ı olmayanların) sesi ayrı süreçte önbelleğe çıkarılır;
        o şarkıya geçildiğinde wav'dan saniyenin altında açılır. Ayrı süreç: çalan müzik ve arayüz hiç etkilenmez."""
        if getattr(self, "_vs_calisiyor", False):
            self._vs_tekrar = True
            return
        self._vs_calisiyor = True
        try:
            while True:
                self._vs_tekrar = False
                sr = int(self.ayar["sr"])
                onb = os.path.join(self.kok, "ses_onbellek")
                for it in list(self.setlist["parcalar"]):
                    d = it.get("dosya") or ""
                    if os.path.splitext(d)[1].lower() in DOGRUDAN_OKU or not os.path.isfile(d) or _yan_ses(d):
                        continue
                    yol = _onbellek_yolu(d, sr, onb)
                    if not yol or os.path.isfile(yol):
                        continue
                    try:
                        import multiprocessing as mp
                        pr = mp.get_context("spawn").Process(target=_ses_cikar_cocuk, args=(d, sr, yol), daemon=True)
                        pr.start()
                        pr.join(600)
                    except Exception as e:
                        print("video sesi hazırlanamadı:", os.path.basename(d), e)
                if not self._vs_tekrar:
                    break
        finally:
            self._vs_calisiyor = False

    def _onbellege_cikar(self, d, sr, iptal=None):
        """d dosyasının sesini ayrı süreçte ses_onbellek'e wav olarak yazar (yoksa). Ana programın GIL'ine dokunmaz."""
        if not d or not os.path.isfile(d) or ((d, sr) in self.onbellek):
            return
        if os.path.splitext(d)[1].lower() not in DOGRUDAN_OKU and _yan_ses(d):
            return  # videonun yanında analiz wav'ı var: zaten hızlı
        yol = _onbellek_yolu(d, sr, os.path.join(self.kok, "ses_onbellek"))
        if not yol or os.path.isfile(yol):
            return
        try:
            import multiprocessing as mp
            muzik = os.path.splitext(d)[1].lower() in DOGRUDAN_OKU
            pr = mp.get_context("spawn").Process(target=_ses_cikar_cocuk, args=(d, sr, yol, "PCM_24" if muzik else "PCM_16"), daemon=True)
            pr.start()
            t0 = time.monotonic()
            while pr.is_alive() and time.monotonic() - t0 < 600:
                if iptal is not None and iptal():
                    pr.terminate()
                    break
                pr.join(0.2)
        except Exception as e:
            print("ses önbelleği hazırlanamadı:", os.path.basename(d), e)

    def _on_yukle(self):
        # v3'teki gibi: çalan ve sonraki şarkı hazır tutulur (aynı dosya iki kez çözülmez: _parca_yukle).
        # Bu arada başka şarkıya geçilirse okuma bırakılır (iki çözme aynı anda yarışmasın).
        g = self._gen
        try:
            for j in (self.indeks, self.indeks + 1):
                it = self._oge(j)
                if it is not None and j != self.indeks:
                    # sıradaki şarkı: önce ayrı süreçte wav önbelleğine çıkar, sonra oradan oku. Çözme ana programda
                    # yapılınca çalan şarkının ses bloğu GIL'i bekleyip 20-40 ms gecikiyordu (stres testi: takılma 19 -> 2)
                    self._onbellege_cikar(it.get("dosya") or "", int(self.ayar["sr"]), iptal=lambda: self._gen != g)
                if self._gen != g:
                    return
                self._parca_al(j, iptal=lambda: self._gen != g)
        except Exception:
            pass

    def git(self, i, cal=False, konum=None, _g=None):
        with self.kilit:
            if not (0 <= i < len(self.setlist["parcalar"])):
                return
            if _g is not None and self._gen != _g:  # arka plandan açılırken Dur ya da başka şarkı geldi
                return
            onceki = self.durum if self.durum != "yukleniyor" else self._onceki_durum
            self._onceki_durum = onceki
            self.durum = "yukleniyor"
            self.indeks = i
            self._gen += 1
            g = self._gen
            self._yukte_komut = None
        t_yuk = time.monotonic()
        try:
            p = self._parca_al(i, iptal=lambda: self._gen != g)
            dt = time.monotonic() - t_yuk
            if dt > 1.0:
                print(f"[şarkı açma] {dt:.1f} sn  {os.path.basename(str((self._oge(i) or {}).get('dosya') or ''))}", flush=True)
        except Exception as e:
            if self._gen != g:  # bu arada başka şarkıya geçildi: o geçiş geçerli
                return
            self.hata = f"Şarkı açılamadı: {e}"
            self.durum = "dur"
            return
        with self.kilit:
            if self._gen != g:  # yüklenirken başka şarkı seçildi: sonraki git geçerli
                return
            k = self._yukte_komut  # yüklenirken "dur" / "duraklat" basıldıysa o geçerli (eskiden yok sayılıyordu)
            if k:
                cal = False
                onceki = "duraklat" if k == "duraklat" else "dur"
            onceki_oge, yeni_oge = getattr(self, '_son_oge', None), self._oge(i)
            self._son_oge = yeni_oge
            self.parca = p
            self._hata_sil("Şarkı açılamadı")  # eski şarkının hatası ekranda kalmasın
            # seçince (dururken) saat tam Out TC (konum 0); ön LTC payı yalnız çalmaya başlarken
            self.pos = int(((-self._on_sn() if cal else 0.0) if konum is None else konum) * p.sr)
            self.pos_t = time.monotonic()
            self.bitti = False
            self.durum = "caliyor" if cal else ("duraklat" if onceki in ("caliyor", "duraklat") and konum else "dur")
        threading.Thread(target=self._on_yukle, daemon=True).start()
        self.bpm_yolla()
        if onceki_oge is not yeni_oge:
            self.oto_play(onceki_oge, yeni_oge)

    def _hata_sil(self, onek):
        """hata satırından yalnız o türden olanı kaldırır (diğer hatalar, ör. ses çıkışı, kalır)."""
        self.hata = " · ".join(x for x in (self.hata or "").split(" · ") if x and not x.startswith(onek))

    def _ma3_parca(self, it):
        """Setlist öğesinin MA3 timecode no'su: setlistteki TC no (MA3'e gönderilince yazılır, elle de girilir),
        boşsa şarkının analizindeki no. Bütün tarif (ma3_spec) çözülmez: v6.9'da tarifte hata veren bir şarkı
        yüzünden Select Timecode hiç gönderilmiyordu."""
        try:
            if not it:
                return None
            tc = _tc_no(it.get("tc_no")) or sarki_tc_no(self.kok, it.get("analiz") or "")
            if not tc:
                return None
            return int(tc), []
        except Exception as e:
            self.hata = f"Auto play: şarkının timecode no'su okunamadı ({e})"
            return None

    @staticmethod
    def _aralik(nolar):
        """[101,102,103,108] -> '101 Thru 103 + 108'"""
        p, i = [], 0
        while i < len(nolar):
            j = i
            while j + 1 < len(nolar) and nolar[j + 1] == nolar[j] + 1:
                j += 1
            p.append(str(nolar[i]) if i == j else f"{nolar[i]} Thru {nolar[j]}")
            i = j + 1
        return " + ".join(p)

    def oto_play(self, onceki, yeni, hepsi=False):
        """Auto play: parça değişince önceki parçanın timecode'unu Off yapar, yeni parçanın timecode'unu ve onun
        ANA sequence'ini seçer (Sequence Sheet o şarkıya geçer).
        Sequence'lar timecode'un SwitchOff "Playbacks Off" ayarıyla kendiliğinden kapanır (ayrı Off Sequence yok).
        hepsi=True: setlistteki diğer bütün timecode'ları Off yapar (Auto play açılınca).
        Arka planda çalışır; MA3'e ulaşılamazsa müzik / setlist hiç etkilenmez."""
        c = self.ayar["ma3"]
        if not c.get("oto_play") or not c.get("ip") or yeni is None or (onceki is yeni and not hepsi):
            return

        def is_():
            try:
                kl = []
                y = self._ma3_parca(yeni)
                yt = y[0] if y else None
                if hepsi:
                    kap = []
                    for it in self.setlist["parcalar"]:
                        if it is yeni:
                            continue
                        m = self._ma3_parca(it)
                        if m and m[0] != yt and m[0] not in kap:
                            kap.append(m[0])
                else:
                    o = self._ma3_parca(onceki) if onceki else None
                    kap = [o[0]] if o and o[0] != yt else []
                if kap:
                    kl.append(f"Off Timecode {self._aralik(sorted(kap))}")
                if yt is not None:
                    kl.append(f"Select Timecode {yt}")
                    kl.append(ana_sec_lua(yt))  # sequence sheet de o şarkıya geçsin: timecode'daki ANA sequence'i (yoksa ilk sequence) seçilir
                if kl:
                    import ma3_canli
                    ma3_canli.Baglanti(c["ip"], int(c.get("port") or 8000), c.get("prefix", "gma3")).komutlar(kl, ara=0.03)
                    self.son_oto = kl
            except Exception as e:
                self.hata = f"Auto play: {e}"
        threading.Thread(target=is_, daemon=True).start()

    def bpm_yolla(self):
        """Şarkının BPM'ini MA3 speed master'a yollar (ayar: ma3.bpm_master, ör. 3.1; boş = kapalı)."""
        c = self.ayar["ma3"]
        it = self._oge()
        k = ma3_bpm_komutu(c.get("bpm_master"), (it or {}).get("bpm"))
        if not k or not c.get("ip"):
            return None
        try:
            import ma3_canli
            ma3_canli.Baglanti(c["ip"], int(c.get("port") or 8000), c.get("prefix", "gma3")).komut(k)
        except Exception as e:
            self.hata = f"MA3 BPM gönderilemedi: {e}"
            return None
        return k

    def _git_arka(self, i, cal=False):
        """Şarkı açma arka planda: düğmeye basınca istek hemen döner (ekran 'yükleniyor' gösterir). Eskiden istek şarkı
        okunana kadar bekliyordu; tarayıcının bağlantıları dolunca Dur, setlist ve ekran tamamen cevapsız kalıyordu."""
        with self.kilit:
            if 0 <= i < len(self.setlist["parcalar"]):
                if self.durum != "yukleniyor":
                    self._onceki_durum = self.durum
                self.durum = "yukleniyor"
                self.indeks = i
            self._gen += 1  # bu arada Dur / başka şarkı gelirse bu açma yapılmaz
            g = self._gen
        threading.Thread(target=self.git, args=(i,), kwargs={"cal": cal, "_g": g}, daemon=True).start()

    def komut(self, k, deger=None):
        if k == "midi_ogren":  # "Al": sıradaki pad / tuş bu aksiyona (boş = vazgeç)
            d = str(deger or "")
            self.midi_ogren = d if d in MIDI_AKSIYON or d.startswith("sarki:") else None
            return
        if k == "midi_sc":
            self.midi_sc = bool(deger)
            if not self.midi_sc:
                self.midi_ogren = None
            return
        if k == "midi_sil":
            self.ayar["midi_kontrol"].setdefault("esle", {}).pop(str(deger), None)
            self.kaydet()
            return
        if self.stream is None and k in ("oynat", "git") and not self.hata:
            self.ses_ac()
        if k == "oynat":
            if self.parca is None or self.durum == "dur" and self.pos >= self.parca.n + int(float((self._oge() or {}).get("ofset") or 0) * self.parca.sr):
                self._git_arka(self.indeks, cal=True)
            else:
                if self.durum == "dur" and self.pos == 0 and self._on_sn() > 0:
                    self.pos = int(-self._on_sn() * self.parca.sr)  # baştan çalarken ön LTC payı
                self.durum = "caliyor"
        elif k == "duraklat":
            with self.kilit:
                if self.durum == "yukleniyor":
                    self._yukte_komut = "duraklat"
                elif self.durum == "caliyor":
                    self.durum = "duraklat"
        elif k == "dur":
            with self.kilit:
                if self.durum == "yukleniyor":
                    # şarkı açılırken Dur: beklemeden durur; açılan şarkı yarıda bırakılır (dur her zaman çalışsın)
                    self._gen += 1
                    self._yukte_komut = None
                    self.parca = None
                    self.pos = 0
                    self.bitti = False
                    self.durum = "dur"
                else:
                    self.durum = "dur"
                    if self.parca:
                        self.pos = 0
        elif k == "sonraki":
            self._git_arka(self.indeks + 1, cal=self.durum == "caliyor")
        elif k == "onceki":
            self._git_arka(self.indeks - 1, cal=self.durum == "caliyor")
        elif k == "git":
            self._git_arka(int(deger), cal=True)
        elif k == "sec":
            self._git_arka(int(deger), cal=False)
        elif k == "konum" and self.parca is not None:
            self.pos = int(float(deger) * self.parca.sr)
            self.pos_t = time.monotonic()

    def konum_sn(self):
        p = self.parca
        if p is None:
            return 0.0
        if self.durum == "yukleniyor":  # yeni şarkı yüklenirken eski şarkının konumu yeni şarkının saatine eklenmesin
            return 0.0
        k = self.pos / p.sr
        if self.durum == "caliyor":
            k += min(0.2, time.monotonic() - self.pos_t)
        return k

    def duyulan_sn(self):
        """Hoparlörden şu an duyulan konum: yazılan konumdan ses kartı gecikmesi kadar geride.
        Art-Net / MTC çıkışı ve ekrandaki TC bunu kullanır (LTC ses ile aynı tampondan çıktığı için zaten aynı)."""
        k = self.konum_sn()
        if self.durum == "caliyor" and self.stream is not None:
            k0 = k
            k -= min(float(getattr(self.stream, "latency", 0) or 0), 0.5)
            if k0 >= 0 > k:  # şarkı başında gecikme yüzünden saat şarkının saatinden geriye düşmesin (…:59 görünmesin)
                k = 0.0
        return k

    def durum_json(self):
        it = self._oge()
        fps = int(self.ayar["fps"])
        k = self.duyulan_sn()
        d = {"durum": self.durum, "indeks": self.indeks, "konum": round(k, 3),
             "sure": round(self.parca.sure + float((it or {}).get("ofset") or 0), 2) if self.parca else (it or {}).get("sure", 0),
             "muzik_ofset": float((it or {}).get("ofset") or 0),  # konum gösteri saati; müzik / video konumu = konum - bu
             "ad": (it or {}).get("ad", ""), "hata": self.hata, "ses": self.ses_bilgi if self.stream else "kapalı", "takilma": getattr(self, "takilma", 0),
             # durum etiketleri için güncel ayar (başka sekmede değiştirilince de doğru görünsün)
             "ayar_ozet": {"ltc_kanal": int(self.ayar.get("ltc_kanal") or 0), "muzik": [int(self.ayar.get("muzik_sol") or 0), int(self.ayar.get("muzik_sag") or 0)], "artnet": bool(self.ayar["artnet"].get("gonder")),
                           "chase": bool(self.ayar["chase"].get("acik")),
                           "mtc": bool(self.ayar["mtc"].get("gonder")), "mtc_acik": self.midi_cikis is not None,
                           "kaynak": self.ayar["chase"].get("kaynak", "ltc"), "artnet_kart": self.ayar["artnet"].get("kart") or "",
                           "artnet_ip": self.ayar["artnet"].get("ip") or "", "mtc_port": self.ayar["mtc"].get("port") or "",
                           "giris_port": self.ayar["chase"].get("midi_port") or "", "giris_ip": self.ayar["chase"].get("artnet_ip") or ""},
             "tc": tc_yazi(tc_saniye(it["tc"], fps) + k, fps) if it else "--:--:--:--",
             "tc_sn": round(tc_saniye(it["tc"], fps) + k, 4) if it else None, "fps": fps,
             "video": bool(it) and os.path.splitext(it["dosya"])[1].lower() in (".mp4", ".mov", ".mkv", ".webm", ".m4v"),
             "surum": getattr(self, "surum", 0), "adet": len(self.setlist["parcalar"]),
             "ma3_ip": self.ayar["ma3"].get("ip") or "", "oto_play": bool(self.ayar["ma3"].get("oto_play")),  # panel Ayarlar'da değişeni hemen görsün
             "analiz": (it or {}).get("analiz") or "",
             "midi": {"port": self.ayar["midi_kontrol"].get("port") or "", "acik": self.kontrol_giris is not None or bool(self._kontrol_ortak() and self.midi_giris),
                      "ogren": self.midi_ogren, "son": self.midi_son, "sc": self.midi_sc,
                      "esle": {k: midi_yazi(v) for k, v in (self.ayar["midi_kontrol"].get("esle") or {}).items()},
                      "kisa": {k: midi_kisa(v) for k, v in (self.ayar["midi_kontrol"].get("esle") or {}).items()}}}  # düzenleyici çalan şarkıyı açıp çizgiyi setlistle yürütür
        dis = self._dis()
        if dis:
            d["dis_tc"] = tc_yazi(dis[0], dis[2])
            d["dis_sn"] = dis[0]
            d["dis_fps"] = dis[2]
            d["dis_kaynak"] = dis[3]
        return d

    # ---- dış senkron ----
    def _dis(self):
        """Dış timecode'un şu anki değeri (saniye, monotonic, fps, kaynak) ya da None."""
        c = self.ayar["chase"]
        if not c["acik"]:
            return None
        if c["kaynak"] == "ltc" and self.okuyucu is not None and self.okuyucu.son:
            tc, t, fps = self.okuyucu.son
            self.dis = (tc, t, fps, "LTC")
        if c["kaynak"] == "mtc" and self.mtc_okuyucu is not None and self.mtc_okuyucu.son:
            tc, t, fps = self.mtc_okuyucu.son
            self.dis = (tc, t, fps, "MTC")
        if self.dis is None:
            return None
        tc, t, fps, kay = self.dis
        simdi = time.monotonic()
        yas = simdi - t
        if yas * 1000 > max(200.0, float(c.get("birak_ms") or 600)):
            return None
        import mtc
        # gelen örnekler sarsıntılı (rtpMIDI / Wi-Fi / USB); düz akan saat çıkar ki şarkı ve giden TC takılmasın
        y = getattr(self, "_yumusat", None)
        if y is None or y[0] != kay:
            y = self._yumusat = (kay, mtc.Yumusat(), [None])
        if y[2][0] != (tc, t):
            y[2][0] = (tc, t)
            y[1].ornek(tc, t)
        return y[1].deger(simdi), simdi, fps, kay

    def _artnet_dinle_ac(self, ip):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((ip, ARTNET_PORT))
            s.settimeout(0.5)
            self._artnet_dinle = s
        except Exception as e:
            self.hata = (self.hata + " · " if self.hata else "") + f"Art-Net dinlenemedi (port {ARTNET_PORT}): {e}"
            return

        def oku(sock=s):
            while self._artnet_dinle is sock:
                try:
                    p, _ = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                r = artnet_coz(p)
                if r:
                    self.artnet_geldi(*r)

        threading.Thread(target=oku, daemon=True).start()

    def artnet_geldi(self, tc, fps):
        # Art-Net paketi karenin başını bildirir; geldiği an o karenin başı sayılır
        self.dis = (tc, time.monotonic(), fps, "Art-Net")

    def djlink(self):
        import prodjlink
        return prodjlink.ornek(os.path.dirname(self.kok))

    def _djlink_hedef(self):
        """Pro DJ Link kaynağı: takip edilen deck'in parçası + konumu -> (setlist sırası, konum) ya da None.
        Üst çubukta görünsün diye o şarkının Out TC'si + konum 'gelen' saat olarak da yazılır; BPM MA3 speed master'a."""
        dj = self.djlink()
        r = dj.hedef(self.setlist["parcalar"])
        if r is None:
            return None
        i, konum = r
        sure = float(self.setlist["parcalar"][i].get("sure") or 0)
        if sure and konum > sure + float(self.ayar.get("son_ltc") or 0) + 1.0:
            return None  # parça bizim analizdeki sürüden uzun (extended mix?): şarkı bitti say, TC durur
        fps = int(self.ayar["fps"])
        simdi = time.monotonic()
        self.dis = (tc_saniye(self.setlist["parcalar"][i]["tc"], fps) + konum, simdi, fps, "DJ Link")
        c = dj.takip_deck()
        bpm = round((c or {}).get("bpm") and c["bpm"] * c["hiz"] or 0, 2)
        m = self.ayar["ma3"]
        anah = ((c or {}).get("no"), (c or {}).get("anahtar"), i)
        if m.get("ip") and anah != getattr(self, "_dj_yazi", None):  # deck / parça değişti: MA3 komut satırına yaz
            self._dj_yazi = anah
            it = self.setlist["parcalar"][i]
            bilgi = dj.bilgi.get(anah[1]) or {}
            pa = " – ".join(x for x in (bilgi.get("sanatci"), bilgi.get("ad")) if x)
            yazi = f"DJ LINK: Deck {anah[0]} · {it.get('ad') or ''}" + (f" ({pa})" if pa and pa != it.get("ad") else "") + f" · TC {it.get('tc')}"
            yazi = re.sub(r"['\"\\\n\r%]", " ", yazi)[:120]

            def yaz(y=yazi):
                try:
                    import ma3_canli
                    ma3_canli.Baglanti(m["ip"], int(m.get("port") or 8000), m.get("prefix", "gma3")).komut(f"Lua \"Printf('{y}')\"")
                except Exception:
                    pass
            threading.Thread(target=yaz, daemon=True).start()
        son = getattr(self, "_dj_bpm", (0.0, 0.0))
        if bpm and m.get("bpm_master") and m.get("ip") and abs(bpm - son[0]) >= 0.1 and simdi - son[1] >= 0.5:
            self._dj_bpm = (bpm, simdi)
            k = ma3_bpm_komutu(m.get("bpm_master"), bpm)

            def yolla(k=k):
                try:
                    import ma3_canli
                    ma3_canli.Baglanti(m["ip"], int(m.get("port") or 8000), m.get("prefix", "gma3")).komut(k)
                except Exception as e:
                    self.hata = f"MA3 BPM gönderilemedi: {e}"
            if k:
                threading.Thread(target=yolla, daemon=True).start()
        return i, konum

    def chase_adim(self):
        """Dış timecode'a göre şarkı / konum seçer. Döngüden ~100 kez/sn çağrılır."""
        if self.ayar["chase"].get("kaynak") == "pdjl":
            hedef = self._djlink_hedef()
            if hedef is None:
                self.dis = None
                if self.durum in ("caliyor", "duraklat"):
                    self.durum = "bekliyor"
                return
            return self._chase_kilit(*hedef)
        dis = self._dis()
        if dis is None:
            if self.durum == "caliyor":
                self.durum = "bekliyor"
            return
        t = dis[0]
        fps = int(self.ayar["fps"])
        pre, post = float(self.ayar["on_ltc"]), float(self.ayar["son_ltc"])
        hedef = None
        # In TC: dışarıdan bu şarkı için gelecek saat (Ableton 1. saatte, biz 2. saatte gönderiyoruz gibi);
        # boşsa Out TC. Konum gelen - In; çıkışımız (LTC / Art-Net / MTC) Out TC + konum olarak kalır.
        for i, it in enumerate(self.setlist["parcalar"]):
            # In TC gelen sinyalin kare hızıyla yazılır (karşı taraf 25 fps gönderiyorsa kareler 25'lik)
            bas = tc_saniye(it["tc_in"], dis[2]) if it.get("tc_in") else tc_saniye(it["tc"], fps)
            if bas - pre <= t < bas + (it.get("sure") or 3600) + post:
                hedef = (i, t - bas)
                break
        if hedef is None:
            if self.durum in ("caliyor", "duraklat"):
                self.durum = "bekliyor"
            return
        return self._chase_kilit(*hedef)

    def _chase_kilit(self, i, konum):
        fps = int(self.ayar["fps"])
        # ses kartı tamponu: yazdığımız örnek ~gecikme kadar sonra duyulur; duyulan ses gelen TC ile aynı olsun
        lat = min(float(getattr(self.stream, "latency", 0) or 0), 0.5) if self.stream is not None else 0.0
        konum += lat
        if i != self.indeks or self.parca is None:
            self.git(i, cal=True, konum=konum)
            self._chase_hata = 0.0
            return
        sr = self.parca.sr
        # Ses kartı blokları düzensiz (ör. 100 ms tamponda topluca) çağırabilir; anlık fark zıplar.
        # Yeniden kilidi ~0,3 sn'lik ortalama farka göre ver, yalnız büyük atlamada (TC sarıldı) hemen atla.
        an = self.konum_sn() - konum
        h = getattr(self, "_chase_hata", 0.0) * 0.97 + an * 0.03
        self._chase_hata = h
        esik = max(1.0, float(self.ayar["chase"].get("kilit_kare") or 3)) / fps
        if self.durum != "caliyor" or abs(an) > max(0.5, 4 * esik) or abs(h) > esik:
            self.pos = int(konum * sr)
            self.pos_t = time.monotonic()
            self._chase_hata = 0.0
        if self.durum != "caliyor":
            self.durum = "caliyor"

    # ---- arka plan döngüsü: otomatik devam, Art-Net, chase ----
    def _dongu(self):
        _oncelik_ver()
        bosluk_bitis = None
        while self._calis:
            time.sleep(0.01)
            try:
                a = self.ayar
                if a["chase"]["acik"]:
                    self.chase_adim()
                elif self.bitti and self.durum == "caliyor":
                    self.bitti = False
                    if a["otomatik_devam"] and self.indeks + 1 < len(self.setlist["parcalar"]):
                        self.durum = "bekliyor"
                        bosluk_bitis = time.monotonic() + float(a["bosluk"])
                    else:
                        self.durum = "dur"
                if bosluk_bitis and time.monotonic() >= bosluk_bitis:
                    bosluk_bitis = None
                    if self.durum == "bekliyor":
                        self.git(self.indeks + 1, cal=True)
            except Exception:
                self.hata = "döngü: " + traceback.format_exc()[-300:]
                time.sleep(0.5)

    def _artnet_dongu(self):
        """Art-Net timecode: kendi iş parçacığında, kare kare saat gibi (kare_zamanlayici)."""
        def gonder(n, hedef):
            a = self.ayar
            an = a["artnet"]
            if not an["gonder"] or (a["chase"]["acik"] and a["chase"]["kaynak"] == "artnet"):  # kendi paketimizi geri okumayalım
                return
            it = self._oge()
            if it is not None and (self.durum == "caliyor" or an["hep"]):
                fps = int(a["fps"])
                self._artnet_yolla(tc_saniye(it["tc"], fps) + self.duyulan_sn(), fps, an["ip"], an.get("kart") or "", an.get("akis") or 0)
        kare_zamanlayici(lambda: int(self.ayar["fps"]), gonder, lambda: not self._calis)

    def _mtc_dongu(self):
        """MTC çeyrek kareleri: saniyede fps*4 mesaj, ses saatine bağlı. Atlamada tam kare SysEx."""
        import mtc
        _oncelik_ver()
        while self._calis:
            time.sleep(0.002)
            o = self.midi_cikis
            if o is None:
                self._mtc_son = None
                continue
            try:
                a = self.ayar
                fps = int(a["fps"])
                it = self._oge()
                if it is None or not (self.durum == "caliyor" or a["mtc"]["hep"]):
                    self._mtc_son = None
                    continue
                sn = max(0.0, tc_saniye(it["tc"], fps) + self.duyulan_sn())
                q = int(sn * fps * 4)
                son = self._mtc_son
                if son is None or q - son > 8 or son - q > 8:  # başlangıç ya da atlama: önce tam kare
                    o.send_message(mtc.tam_kare(q // 4, fps))
                    self._mtc_son = (q // 8) * 8 - 1 if q % 8 == 0 else (q // 8) * 8 + 7  # 8'li grup başından
                    continue
                if self.durum != "caliyor" or q <= son:
                    continue
                for qq in range(son + 1, q + 1):
                    o.send_message(mtc.ceyrek(qq, fps))
                self._mtc_son = q
            except Exception as e:
                self.hata = f"MTC: {e}"
                time.sleep(0.5)

    def _artnet_yolla(self, sn, fps, ip, kart="", akis=0):
        if self._artnet_sock is not None and getattr(self, "_artnet_kart", "") != kart:
            try:
                self._artnet_sock.close()
            except Exception:
                pass
            self._artnet_sock = None
        if self._artnet_sock is None:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._artnet_kart = kart
            if kart:
                try:
                    s.bind((kart, 0))  # paket bu kartın üzerinden çıkar
                except OSError as e:
                    self.hata = f"Art-Net: {kart} kartı bulunamadı ({e})"
                    s.close()
                    time.sleep(0.5)
                    return
            self._artnet_sock = s
        try:
            self._artnet_sock.sendto(artnet_paket(max(0.0, sn), fps, akis), (ip or "255.255.255.255", ARTNET_PORT))
        except OSError as e:
            self.hata = f"Art-Net gönderilemedi: {e}"
