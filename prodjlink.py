"""Pro DJ Link: ağdaki Pioneer DJ çalarlarını (CDJ-2000 / NXS / NXS2 / 3000, XDJ-1000 / XZ / AZ ...) görür.

Exe ağa "sanal CDJ" olarak katılır (50000'e her 1,5 sn keep-alive), çalarlar da ona durum paketlerini yollar:
  50000  keep-alive (cihaz adı, numarası, IP)
  50001  beat paketi (her vuruşta: BPM, pitch, barın kaçıncı vuruşu) · CDJ-3000 / XDJ-AZ: kesin konum (0x0b, ms)
  50002  durum paketi (~5/sn: çalıyor mu, master / on air, BPM, pitch, parçanın kaçıncı beat'i, rekordbox parça no)

Konum: kesin konum gelen çalarlarda doğrudan; diğerlerinde "kaçıncı beat" + eşlenen şarkının bizim analizdeki
vuruş zamanları + son beat'ten beri geçen süre × pitch. Setlist şarkısıyla eşleme parça anahtarıyla (kaynak çalar :
slot : rekordbox no) kaydedilir; aynı USB'deki aynı parça bir dahaki sefere tanınır.

Paket yerleşimi: Deep Symmetry "DJ Link Ecosystem Analysis" (djl-analysis) ve grandma3-pro-dj-link
(MIT, Copyright (c) 2026 Harrison / Anon772000). Pioneer DJ / AlphaTheta'nın resmi ürünü değildir; uyumludur.
"""
import json
import os
import socket
import struct
import threading
import time
import uuid

MAGIC = b"Qspt1WmJOL"
PORTLAR = (50000, 50001, 50002)
VARSAYILAN = {
    "acik": False,
    "kart": "",          # Pioneer ağına bağlı kartın IP'si (boş: hepsi / ilk uygun)
    "no": 5,             # exe'nin sanal CDJ numarası (1-4 çalarlarda, 5+ boş)
    "deck": "oto",       # oto: On Air + Master · master · 1..6: o deck
    "durunca_dur": True,  # deck durunca TC de dursun (kapalı: son kare tutulur)
    "esle": {},          # parça anahtarı -> {"analiz": id, "ad": şarkı adı, "ofs": beat ofseti}
}
_tek = None
_tek_kilit = threading.Lock()


def ornek(kok=None):
    global _tek
    with _tek_kilit:
        if _tek is None:
            _tek = DJLink(kok)
        return _tek


def _u16(b, o):
    return (b[o] << 8) | b[o + 1]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _ad(b, o):
    return b[o:o + 20].split(b"\0", 1)[0].decode("ascii", "replace").strip()


def cozumle(veri, port):
    """Tek paketi sözlüğe çevirir; tanınmazsa None."""
    if len(veri) < 0x0b or veri[:10] != MAGIC:
        return None
    tur = veri[0x0a]
    if port == 50000 and tur == 0x06 and len(veri) >= 0x30:
        return {"tur": "var", "no": veri[0x24], "ad": _ad(veri, 0x0c), "ip": ".".join(str(x) for x in veri[0x2c:0x30]),
                "cesit": veri[0x34] if len(veri) > 0x34 else 1}
    if port == 50001 and tur == 0x28 and len(veri) >= 0x60:
        ham, pitch = _u16(veri, 0x5a), _u32(veri, 0x54)
        bb = veri[0x5c]
        if ham == 0xffff or not 1 <= bb <= 4:
            return None
        return {"tur": "beat", "no": veri[0x21], "ad": _ad(veri, 0x0b), "bpm": ham / 100.0,
                "hiz": pitch / 0x100000, "bar": bb}
    if port == 50001 and tur == 0x0b and len(veri) >= 0x30:  # kesin konum (CDJ-3000, XDJ-AZ): ~30 ms'de bir
        return {"tur": "konum", "no": veri[0x21], "uzunluk": _u32(veri, 0x24), "ms": _u32(veri, 0x28)}
    if port == 50002 and tur == 0x0a and len(veri) >= 0xcc:
        f, mod = veri[0x89], veri[0x7b]
        ham, pitch = _u16(veri, 0x92), _u32(veri, 0x8c)
        beat = _u32(veri, 0xa0)
        return {"tur": "durum", "no": veri[0x21], "ad": _ad(veri, 0x0b), "kaynak_no": veri[0x28], "slot": veri[0x29], "tip": veri[0x2a],
                "parca": _u32(veri, 0x2c), "mod": mod, "caliyor": bool(f & 0x40) or mod in (3, 4, 7, 0x12),
                "master": bool(f & 0x20), "onair": bool(f & 0x08), "bpm": None if ham == 0xffff else ham / 100.0,
                "hiz": pitch / 0x100000, "beat": None if beat == 0xffffffff else beat, "bar": veri[0xa6]}
    return None


def keepalive(no, ad, mac, ip, es=1):
    """Sanal CDJ'nin 'buradayım' paketi (54 bayt, 50000'e yayın)."""
    b = bytearray(0x36)
    b[0:10] = MAGIC
    b[0x0a] = 0x06
    a = ad.encode("ascii", "replace")[:20]
    b[0x0c:0x0c + len(a)] = a
    b[0x20], b[0x21] = 1, 2
    b[0x22:0x24] = (0x36).to_bytes(2, "big")
    b[0x24], b[0x25] = no & 0xff, 1
    b[0x26:0x2c] = bytes(mac[:6])
    b[0x2c:0x30] = socket.inet_aton(ip)
    b[0x30] = max(1, es)
    b[0x34] = 1
    return bytes(b)


def _mac():
    n = uuid.getnode()
    return [(n >> (8 * i)) & 0xff for i in range(5, -1, -1)]


def _sade(s):
    """Ad karşılaştırması: küçük harf, Türkçe harf sade, parantez içi (Extended Mix vb.) ve noktalama yok."""
    import re
    s = str(s or "").lower().translate(str.maketrans("çğıöşüâî", "cgiosuai"))
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s if len(s) >= 3 else ""


class DJLink:
    def __init__(self, kok):
        self.kok = kok
        self.yol = os.path.join(kok, "canli", "prodjlink.json") if kok else None
        self.ayar = json.loads(json.dumps(VARSAYILAN))
        try:
            self.ayar.update(json.load(open(self.yol, encoding="utf-8")))
        except Exception:
            pass
        self.cihaz = {}       # no -> durum sözlüğü
        self.goruldu = {}     # parça anahtarı -> {bpm, uzunluk, deck, son}
        self.soketler = []
        self.calis = False
        self.hata = ""
        self.kilit = threading.Lock()
        self._vurus_cache = {}
        self.bilgi = {}       # parça anahtarı -> {ad, sanatci, sure, bpm} (çaların dbserver'ından) ya da {"hata", "t"}
        self.dinleyici = [self._rcp_bes]   # beat olayı: f(no, bar, bpm, master_mi)
        if self.ayar.get("acik"):
            self.baslat()

    def _soran_no(self):
        """dbserver'a soran çalar numarası: kendi numaramız 1-4 ise o, değilse ağda olmayan bir 1-4 (eski çalarlar 5+ kabul etmiyor)."""
        no = int(self.ayar.get("no") or 5)
        if no <= 4:
            return no
        dolu = {c["no"] for c in self.cihaz.values() if time.monotonic() - c["son"] < 5}
        return next((n for n in (4, 3, 2, 1) if n not in dolu), no)

    def _bilgi_iste(self, anahtar, kaynak_no, slot, tip, parca):
        """Parçanın adı / sanatçısı / süresi: kaynak çaların dbserver'ından, arka planda, parça başına bir kez (hata: 30 sn sonra yeniden)."""
        b = self.bilgi.get(anahtar)
        if b is not None and (b.get("ad") or b.get("bekliyor") or time.monotonic() - b.get("t", 0) < 30):
            return
        k = self.cihaz.get(kaynak_no)
        if not k or not k.get("ip"):
            return
        self.bilgi[anahtar] = {"bekliyor": True, "t": time.monotonic()}

        def is_(ip=k["ip"]):
            try:
                import dbserver
                b = dbserver.parca_bilgi(ip, self._soran_no(), kaynak_no, slot, parca, tip)
                self.bilgi[anahtar] = dict(b, t=time.monotonic())
                g = self.goruldu.setdefault(anahtar, {})
                if b.get("sure"):  # çalardaki gerçek süre: eski / tahmini değerin üstüne yazılır
                    g["uzunluk"] = b["sure"]
            except Exception as e:
                self.bilgi[anahtar] = {"hata": f"{type(e).__name__}: {e}"[:120], "t": time.monotonic()}
        threading.Thread(target=is_, daemon=True).start()

    def _rcp_bes(self, no, bar, bpm, master):
        """Takip edilen (ya da master) deck'in vuruşu: RCP'deki Resolume BPM + 1. vuruşta RESYNC."""
        c = self.takip_deck()
        if (c["no"] != no) if c else not master:
            return
        import rcp
        if not getattr(self, "_rcp_kur", False):
            rcp.kur(os.path.join(self.kok or ".", "canli"))
            self._rcp_kur = True
        rcp.dj_vurus(bar, f"Deck {no}")
        threading.Thread(target=rcp.dj_bpm, args=(round(bpm, 2),), daemon=True).start()

    # ---- ayar ----
    def ayar_yaz(self, yeni):
        acikti = self.ayar.get("acik")
        kart = self.ayar.get("kart")
        for k in VARSAYILAN:
            if k in yeni:
                self.ayar[k] = yeni[k]
        try:
            self.ayar["no"] = max(1, min(32, int(self.ayar["no"])))
        except Exception:
            self.ayar["no"] = 5
        self.kaydet()
        if self.ayar["acik"] and (not acikti or kart != self.ayar.get("kart")):
            self.durdur()
            self.baslat()
        elif not self.ayar["acik"] and acikti:
            self.durdur()
        return self.ayar

    def kaydet(self):
        if not self.yol:
            return
        try:
            os.makedirs(os.path.dirname(self.yol), exist_ok=True)
            json.dump(self.ayar, open(self.yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:
            pass

    def esle(self, anahtar, analiz, ad, ofs=0):
        with self.kilit:
            if analiz or ad:
                dj = (self.bilgi.get(anahtar) or {}).get("ad") or ""
                self.ayar["esle"][anahtar] = {"analiz": analiz or "", "ad": ad or "", "ofs": int(ofs or 0), "dj": dj}
            else:
                self.ayar["esle"].pop(anahtar, None)
        self.kaydet()

    # ---- ağ ----
    def _kart(self):
        try:
            import canli
            l = canli.ag_kartlari_tum()
        except Exception:
            l = []
        k = self.ayar.get("kart") or ""
        for x in l:
            if x["ip"] == k:
                return x
        # boşsa: Pioneer'ın sevdiği 169.254 ya da ilk yerel olmayan kart
        for x in l:
            if x["ip"].startswith("169.254."):
                return x
        for x in l:
            if not x["ip"].startswith("127."):
                return x
        return {"ip": "127.0.0.1", "yayin": "127.255.255.255", "ad": "Loopback"}

    def baslat(self):
        if self.calis:
            return
        self.hata = ""
        self.calis = True
        self.soketler = []
        for p in PORTLAR:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind(("0.0.0.0", p))
                s.settimeout(0.5)
                self.soketler.append(s)
                threading.Thread(target=self._oku, args=(s, p), daemon=True).start()
            except Exception as e:
                self.hata = (self.hata + " · " if self.hata else "") + f"UDP {p} açılamadı: {e} (rekordbox ya da başka DJ Link programı açık olabilir)"
        threading.Thread(target=self._keepalive, daemon=True).start()

    def durdur(self):
        self.calis = False
        for s in self.soketler:
            try:
                s.close()
            except Exception:
                pass
        self.soketler = []

    def _keepalive(self):
        mac = _mac()
        while self.calis:
            try:
                k = self._kart()
                pk = keepalive(int(self.ayar.get("no") or 5), "Muzik Analiz", mac, k["ip"], len(self.cihaz) + 1)
                s = next((x for x in self.soketler if x.getsockname()[1] == 50000), None)
                if s is not None:
                    for hedef in {k.get("yayin") or "255.255.255.255", "255.255.255.255"}:
                        try:
                            s.sendto(pk, (hedef, 50000))
                        except OSError:
                            pass
            except Exception as e:
                self.hata = f"keep-alive: {e}"
            time.sleep(1.5)

    def _oku(self, s, port):
        while self.calis:
            try:
                veri, adr = s.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                self.isle(veri, port, adr[0], time.monotonic())
            except Exception as e:
                self.hata = f"paket: {e}"

    # ---- paket işleme (test de buradan besler) ----
    def isle(self, veri, port, ip, t):
        p = cozumle(veri, port)
        if p is None or p["no"] == int(self.ayar.get("no") or 5) and p["tur"] == "var" and p.get("ad") == "Muzik Analiz":
            return
        no = p["no"]
        if not 1 <= no <= 32:
            return
        with self.kilit:
            c = self.cihaz.setdefault(no, {"no": no, "ad": "", "ip": ip, "son": t, "caliyor": False, "master": False,
                                           "onair": False, "bpm": None, "hiz": 1.0, "beat": None, "bar": 0,
                                           "yb": None, "yb_t": 0.0, "konum_ms": None, "konum_t": 0.0, "uzunluk": None,
                                           "parca": 0, "anahtar": ""})
            c["son"] = t
            if p.get("ad"):
                c["ad"] = p["ad"]
            if p["tur"] == "var":
                c["ip"] = p["ip"] or ip
                c["oyuncu"] = p.get("cesit") == 1
                return
            if p["tur"] == "konum":
                if p["uzunluk"] and p["ms"] <= p["uzunluk"] * 1000 + 5000:
                    c["konum_ms"], c["konum_t"], c["uzunluk"] = p["ms"], t, p["uzunluk"]
                return
            if p["tur"] == "beat":
                c["hiz"] = p["hiz"]
                c["bpm"] = p["bpm"]
                c["bar"] = p["bar"]
                # beat paketi vuruşun tam anında gelir: yerel sayaç bir artar (durum paketi ~200 ms geç kalabilir)
                if c["yb"] is not None:
                    c["yb"] += 1
                c["yb_t"] = t
                c["caliyor"] = True
                master = c["master"]
                bpm = p["bpm"] * p["hiz"]
            else:  # durum
                c.update(caliyor=p["caliyor"], master=p["master"], onair=p["onair"], hiz=p["hiz"], parca=p["parca"])
                if p["bpm"] is not None:
                    c["bpm"] = p["bpm"]
                c["bar"] = p["bar"] or c["bar"]
                yeni = f"{p['kaynak_no']}:{p['slot']}:{p['parca']}" if p["parca"] else ""
                if yeni != c["anahtar"]:  # parça değişti: eski parçanın süresi / konumu yenisine geçmesin
                    c["uzunluk"], c["konum_ms"] = None, None
                    if yeni:  # yeni yükleme: aynı slot / numarada başka USB'nin parçası olabilir, bilgi ve süre tazelenir
                        self.bilgi.pop(yeni, None)
                        (self.goruldu.get(yeni) or {}).pop("uzunluk", None)
                c["anahtar"] = yeni
                if c["anahtar"]:
                    self._bilgi_iste(c["anahtar"], p["kaynak_no"], p["slot"], p["tip"] or 1, p["parca"])
                sb = p["beat"]
                if sb is None:
                    c["yb"] = None
                elif c["yb"] is None or abs(sb - c["yb"]) > 1 or sb > c["yb"]:
                    # ilk değer, atlama (cue / arama) ya da kaçırılan beat paketi: durumdaki değere geç
                    if c["yb"] is None or sb != c["yb"]:
                        c["yb_t"] = t
                    c["yb"] = sb
                if not p["caliyor"]:
                    c["yb_t"] = t  # durunca beat içinde ilerleme yok
                if c["anahtar"]:
                    g = self.goruldu.setdefault(c["anahtar"], {})
                    g.update(bpm=c["bpm"], deck=no, son=time.time(), uzunluk=c["uzunluk"] or g.get("uzunluk"))
                return
        for f in list(self.dinleyici):
            try:
                f(no, p["bar"], bpm, master)
            except Exception:
                pass

    # ---- takip ----
    def takip_deck(self, t=None):
        """Takip edilen çalar (sözlük) ya da None."""
        t = time.monotonic() if t is None else t
        canli_l = [c for c in self.cihaz.values() if t - c["son"] < 3 and c.get("anahtar") is not None]
        d = str(self.ayar.get("deck") or "oto")
        if d.isdigit():
            return next((c for c in canli_l if c["no"] == int(d)), None)
        if d == "master":
            return next((c for c in canli_l if c["master"]), None)
        cal = [c for c in canli_l if c["caliyor"] and c["anahtar"]]
        hava = [c for c in cal if c["onair"]] or cal
        return next((c for c in hava if c["master"]), None) or (hava[0] if hava else None) or \
            next((c for c in canli_l if c["master"]), None)

    def _vuruslar(self, analiz):
        if not analiz or not self.kok:
            return []
        v = self._vurus_cache.get(analiz)
        if v is None or time.monotonic() - v[0] > 30:
            try:
                b = json.load(open(os.path.join(self.kok, analiz, "seritler.json"), encoding="utf-8")).get("vuruslar") or []
            except Exception:
                b = []
            v = self._vurus_cache[analiz] = (time.monotonic(), [float(x) for x in b])
        return v[1]

    def _esle_al(self, anahtar):
        """Eşleme; çalardaki parça adı eşlemedeki adla tutmuyorsa (aynı numarada başka USB'nin parçası) None."""
        e = self.ayar["esle"].get(anahtar)
        if not e:
            return None
        simdi = _sade((self.bilgi.get(anahtar) or {}).get("ad"))
        if e.get("dj") and simdi and _sade(e["dj"]) != simdi:
            return None
        return e

    def sarki_bul(self, anahtar, parcalar):
        """Parçanın eşlendiği setlist şarkısının sırası ya da None."""
        e = self._esle_al(anahtar)
        if not e:
            return None
        for i, it in enumerate(parcalar):
            if e.get("analiz") and it.get("analiz") == e["analiz"]:
                return i
        for i, it in enumerate(parcalar):
            if e.get("ad") and it.get("ad") == e["ad"]:
                return i
        return None

    def oto_esle(self, parcalar):
        """Eşlenmemiş görülen parçalar: adı tutan tek şarkı ya da süresi + BPM'i tutan tek şarkı varsa kendiliğinden eşle."""
        for k, g in list(self.goruldu.items()):
            if self._esle_al(k):
                continue
            ad = _sade((self.bilgi.get(k) or {}).get("ad"))
            if ad:
                adl = [it for it in parcalar if _sade(it.get("ad")) and (_sade(it.get("ad")) in ad or ad in _sade(it.get("ad")))]
                if len(adl) == 1:
                    self.esle(k, adl[0].get("analiz"), adl[0].get("ad"))
                    continue
            if not g.get("uzunluk") or not g.get("bpm"):
                continue
            ad = [it for it in parcalar if abs(float(it.get("sure") or 0) - g["uzunluk"]) <= 2.0
                  and abs(float(it.get("bpm") or 0) - g["bpm"]) <= 1.0]
            if len(ad) == 1:
                self.esle(k, ad[0].get("analiz"), ad[0].get("ad"))

    def konum(self, c, parcalar, t=None):
        """(setlist sırası, şarkıdaki konum sn, çalıyor) ya da None."""
        t = time.monotonic() if t is None else t
        if not c or not c.get("anahtar"):
            return None
        i = self.sarki_bul(c["anahtar"], parcalar)
        if i is None:
            return None
        hiz = c["hiz"] if c["caliyor"] else 0.0
        if c["konum_ms"] is not None and t - c["konum_t"] < 0.5:
            return i, c["konum_ms"] / 1000.0 + (t - c["konum_t"]) * hiz, c["caliyor"]
        if c["yb"] is None:
            return None
        ofs = int((self.ayar["esle"].get(c["anahtar"]) or {}).get("ofs") or 0)
        v = self._vuruslar(parcalar[i].get("analiz"))
        n = c["yb"] - 1 + ofs  # rekordbox beat 1 = analizdeki 1. vuruş
        gecen = max(0.0, t - c["yb_t"]) * hiz
        if v and 0 <= n < len(v):
            aralik = (v[n + 1] - v[n]) if n + 1 < len(v) else (v[n] - v[n - 1] if n > 0 else 0.5)
            return i, v[n] + min(gecen, aralik * 1.02), c["caliyor"]
        bpm = float(parcalar[i].get("bpm") or c["bpm"] or 120)
        return i, max(0.0, n) * 60.0 / bpm + min(gecen, 60.0 / bpm), c["caliyor"]

    def hedef(self, parcalar, t=None):
        """Chase için: (setlist sırası, konum sn) ya da None (sinyal yok / durdu / eşleşmedi)."""
        if not self.calis:
            return None
        t = time.monotonic() if t is None else t
        self.oto_esle(parcalar)
        c = self.takip_deck(t)
        r = self.konum(c, parcalar, t)
        if r is None:
            return None
        i, k, cal = r
        if not cal and self.ayar.get("durunca_dur", True):
            return None
        return i, k

    def durum(self, parcalar=None):
        t = time.monotonic()
        if parcalar:
            self.oto_esle(parcalar)
        d = self.takip_deck(t)
        cih = []
        for c in sorted(self.cihaz.values(), key=lambda x: x["no"]):
            if t - c["son"] > 6:
                continue
            x = {k: c[k] for k in ("no", "ad", "ip", "caliyor", "master", "onair", "bpm", "hiz", "bar", "anahtar", "uzunluk")}
            x["beat"] = c["yb"]
            bi = self.bilgi.get(c["anahtar"]) or {}
            x["parca_ad"] = " – ".join(v for v in (bi.get("sanatci"), bi.get("ad")) if v)
            x["takip"] = d is c
            x["kesin"] = c["konum_ms"] is not None and t - c["konum_t"] < 1
            if parcalar is not None:
                r = self.konum(c, parcalar, t)
                x["sira"], x["konum"] = (r[0], round(r[1], 3)) if r else (None, None)
            cih.append(x)
        return {"acik": bool(self.ayar.get("acik")), "calis": self.calis, "hata": self.hata, "cihazlar": cih,
                "goruldu": [dict(v, anahtar=k, esle=self.ayar["esle"].get(k), bilgi={x: y for x, y in (self.bilgi.get(k) or {}).items() if x != "t"}) for k, v in
                            sorted(self.goruldu.items(), key=lambda kv: -kv[1].get("son", 0))][:60],
                "ayar": {k: v for k, v in self.ayar.items() if k != "esle"}, "kart": self._kart() if self.calis else None}
