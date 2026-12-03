"""Kinetik tavan: winch'e asılı RGB toplar (1 winch) ya da aynalar / paneller (3 winch).

Şekil = yükseklik haritası: ızgaradaki her nesne için tavandan iniş (0 = tavanda, 1 = en alt).
Hareket = zamana göre değişen harita (müziğin vuruşuna bağlı faz). Exe hesaplar; çıkış Art-Net (canlı) ya da MA3 (cue).
Güvenlik: her winch için en yüksek hız / ivme; şekil değişimi daha hızlıysa süre uzatılır (gecis_suresi) ya da kare kare sınırlanır (Sinirlayici).
"""
import math

# ---------------- kurulum ----------------


def kurulum(sutun=10, satir=10, aralik=0.5, alt=6.0, nesne="top", ayna_r=0.3, yilan=False):
    """sutun × satir ızgara; aralik metre; alt: en alt iniş (m); nesne 'top' (1 winch) ya da 'ayna' (3 winch, ayna_r: askı yarıçapı m)."""
    return {"sutun": int(sutun), "satir": int(satir), "aralik": float(aralik), "alt": float(alt), "nesne": nesne,
            "ayna_r": float(ayna_r), "yilan": bool(yilan)}


def konumlar(k):
    """Her nesnenin ızgaradaki normalize konumu (-1..1) ve sırası (patch sırası: satır satır ya da yılan)."""
    out = []
    for j in range(k["satir"]):
        cols = range(k["sutun"])
        if k["yilan"] and j % 2:
            cols = reversed(cols)
        for i in cols:
            x = (i - (k["sutun"] - 1) / 2) / max(1, (k["sutun"] - 1) / 2)
            y = (j - (k["satir"] - 1) / 2) / max(1, (k["satir"] - 1) / 2)
            out.append((x, y))
    return out


# ---------------- şekiller (x, y -> iniş 0..1, None = şeklin dışında: tavanda / sönük) ----------------


def _duz(x, y, p):
    return p.get("seviye", 0.5)


def _dalga(x, y, p):
    a = math.radians(p.get("aci", 0))
    u = x * math.cos(a) + y * math.sin(a)
    return 0.5 + 0.35 * math.sin(math.pi * p.get("dalga", 1.0) * u + p.get("_faz", 0))


def _kure(x, y, p):
    r2 = x * x + y * y
    return 0.15 + 0.7 * math.sqrt(max(0.0, 1 - min(1.0, r2 / 2)))


def _spiral(x, y, p):
    a = math.atan2(y, x) / (2 * math.pi) % 1
    r = math.hypot(x, y) / math.sqrt(2)
    return 0.1 + 0.8 * ((a + r * p.get("tur", 1.5) + p.get("_faz", 0) / (2 * math.pi)) % 1)


def _piramit(x, y, p):
    return 0.15 + 0.7 * (1 - max(abs(x), abs(y)))


def _kus(x, y, p):
    """Yukarıdan bakış: gövde dikey, kanatlar yatay. Kanat uçları gövdeden aşağıda; '_kanat' (-1..1) kanatları aşağı / yukarı oynatır."""
    govde = abs(x) < 0.18 and -0.75 < y < 0.8
    kuyruk = y > 0.55 and abs(x) < 0.3 + 0.4 * (y - 0.55)
    kanat = abs(y + 0.05 - 0.25 * abs(x)) < 0.28 - 0.12 * abs(x) and abs(x) < 1.02
    if govde or kuyruk:
        return 0.4
    if kanat:
        f = abs(x)
        return 0.4 + f * f * (0.3 + 0.25 * p.get("_kanat", 0))
    return None


def _resim(x, y, p):
    """p['harita']: satır listesi (0..1, None = dışarıda), ızgaraya en yakın komşuyla oturtulur."""
    h = p.get("harita") or [[0.5]]
    r, c = len(h), len(h[0])
    j = min(r - 1, max(0, round((y + 1) / 2 * (r - 1))))
    i = min(c - 1, max(0, round((x + 1) / 2 * (c - 1))))
    return h[j][i]


SEKILLER = {"duz": _duz, "dalga": _dalga, "kure": _kure, "spiral": _spiral, "piramit": _piramit, "kus": _kus, "resim": _resim}

# ---------------- hareketler (zaman -> şekle verilen parametre) ----------------
# vuruş fazı: t saniyede kaçıncı vuruştayız (bpm), tempo: kaç vuruşta bir döngü


def _faz(t, bpm, tempo):
    return 2 * math.pi * (t * bpm / 60.0) / max(0.25, tempo)


def hareket_param(hareket, t, bpm=128, tempo=1.0, genlik=1.0):
    f = _faz(t, bpm, tempo)
    if hareket == "kanat":  # kanat çırp: her döngüde bir aşağı bir yukarı
        return {"_kanat": genlik * math.sin(f)}
    if hareket in ("dalga", "don"):  # dalga ilerler / spiral döner
        return {"_faz": f}
    if hareket == "nefes":  # bütün şekil yavaşça aşağı yukarı
        return {"_nefes": 0.1 * genlik * math.sin(f)}
    return {}


def harita(k, sekil, p=None, t=0.0, hareket=None, bpm=128, tempo=1.0, genlik=1.0):
    """Bütün nesneler için iniş (0..1) ve şeklin içinde mi. Dönüş: [(inis, icinde)] patch sırasıyla."""
    p = dict(p or {})
    p.update(hareket_param(hareket, t, bpm, tempo, genlik))
    fn = SEKILLER[sekil]
    out = []
    for x, y in konumlar(k):
        v = fn(x, y, p)
        icinde = v is not None
        v = p.get("dis", 0.0) if v is None else v
        v += p.get("_nefes", 0.0)
        out.append((min(1.0, max(0.0, v)), icinde))
    return out


# ---------------- 3 winch'li ayna / panel ----------------


def ayna_winch(inis, one, yana, k):
    """Aynanın merkezi 'inis' (0..1), eğim derece (öne / yana). 3 askı noktası 120° aralıkla ayna_r yarıçapında.
    Dönüş: 3 winch'in inişi (0..1). Uzunluk farkı = r · tan(eğim) (alt'a göre normalize)."""
    r, alt = k["ayna_r"], k["alt"]
    out = []
    for a in (90, 210, 330):
        ax, ay = math.cos(math.radians(a)) * r, math.sin(math.radians(a)) * r
        d = ay * math.tan(math.radians(one)) + ax * math.tan(math.radians(yana))
        out.append(min(1.0, max(0.0, inis + d / alt)))
    return out


# ---------------- renk ----------------


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def renk(inis, icinde, mod="yukseklik", renkler=("#3a86ff", "#c77dff", "#ff4fd8"), dis_renk=(0, 0, 0)):
    if not icinde:
        return dis_renk
    if mod == "tek":
        return _hex(renkler[0])
    # yüksekliğe göre: renkler arasında doğrusal
    c = [_hex(x) for x in renkler]
    u = min(1.0, max(0.0, inis)) * (len(c) - 1)
    i = min(len(c) - 2, int(u))
    f = u - i
    return tuple(round(c[i][n] + (c[i + 1][n] - c[i][n]) * f) for n in range(3))


# ---------------- güvenlik ----------------


def gecis_suresi(once, sonra, k, vmax=0.8, amax=0.5, en_az=0.0):
    """İki harita arasında motorun kaldırabileceği en kısa süre (sn): en uzun yol, hız + ivme sınırıyla (trapez profil)."""
    yol = max((abs(a - b) for a, b in zip(once, sonra)), default=0.0) * k["alt"]
    if yol <= 0:
        return en_az
    # hızlanıp yavaşlayarak: yol <= vmax²/amax ise üçgen profil
    if yol <= vmax * vmax / amax:
        t = 2 * math.sqrt(yol / amax)
    else:
        t = yol / vmax + vmax / amax
    return max(en_az, t)


class Sinirlayici:
    """Canlı çıkış (Art-Net) için: her karede hedefe doğru hız ve ivme sınırıyla ilerler (m, m/sn)."""

    def __init__(self, k, vmax=0.8, amax=0.5):
        self.k, self.vmax, self.amax = k, vmax, amax
        self.konum = None
        self.hiz = None

    def adim(self, hedef, dt):
        alt = self.k["alt"]
        h = [x * alt for x in hedef]
        if self.konum is None:
            self.konum, self.hiz = list(h), [0.0] * len(h)
            return [x / alt for x in self.konum]
        for i, x in enumerate(h):
            fark = x - self.konum[i]
            # durabilmek için gereken hız: v² = 2·a·yol
            v_ist = math.copysign(min(self.vmax, math.sqrt(2 * self.amax * abs(fark))), fark)
            dv = max(-self.amax * dt, min(self.amax * dt, v_ist - self.hiz[i]))
            self.hiz[i] += dv
            adim = self.hiz[i] * dt
            if abs(adim) >= abs(fark):
                adim, self.hiz[i] = fark, 0.0
            self.konum[i] += adim
        return [x / alt for x in self.konum]


# ---------------- DMX ----------------
# profil: [{"rol": "winch"|"winch2"|"winch3"|"hiz"|"r"|"g"|"b"|"dimmer"|"bos", "bit": 8|16}] — MA3'ten çekilir ya da elle seçilir


PROFIL_TOP6 = [{"rol": "winch", "bit": 16}, {"rol": "hiz", "bit": 8}, {"rol": "r", "bit": 8}, {"rol": "g", "bit": 8}, {"rol": "b", "bit": 8}]
PROFIL_TOP3 = [{"rol": "winch", "bit": 8}, {"rol": "r", "bit": 8}, {"rol": "g", "bit": 8}]


def profil_boy(profil):
    return sum(2 if c.get("bit") == 16 else 1 for c in profil)


def dmx_nesne(profil, winchler, rgb, hiz=1.0, ters=False):
    """Bir nesnenin DMX baytları. winchler: [iniş 0..1] (top 1, ayna 3). ters: winch 0 = en alt olan cihazlar."""
    out = []
    wi = 0
    for c in profil:
        r, b16 = c.get("rol"), c.get("bit") == 16
        if r in ("winch", "winch2", "winch3"):
            v = winchler[min(wi, len(winchler) - 1)]
            wi += 1
            if ters:
                v = 1 - v
        elif r == "hiz":
            v = hiz
        elif r in ("r", "g", "b"):
            v = rgb["rgb".index(r)] / 255
        elif r == "dimmer":
            v = 1.0 if any(rgb) else 0.0
        else:
            v = 0.0
        v = min(1.0, max(0.0, v))
        if b16:
            n = round(v * 65535)
            out += [n >> 8, n & 255]
        else:
            out.append(round(v * 255))
    return out


def kare(k, profil, sekil, p=None, t=0.0, hareket=None, bpm=128, tempo=1.0, genlik=1.0, renk_mod="yukseklik", renkler=None,
         egim=None, sinirlayici=None, dt=1 / 30):
    """Bir karede bütün nesnelerin DMX'i (patch sırasıyla art arda). Ayna: egim=(öne, yana) derece ya da hareketten (dalga)."""
    hm = harita(k, sekil, p, t, hareket, bpm, tempo, genlik)
    inis = [h for h, _ in hm]
    if sinirlayici is not None:
        if k["nesne"] == "ayna":
            pass  # aynada sınır winch başına aşağıda uygulanır
        else:
            inis = sinirlayici.adim(inis, dt)
    out = []
    wl = []
    for (h0, icinde), h in zip(hm, inis):
        if k["nesne"] == "ayna":
            one, yana = egim or (0.0, 0.0)
            wl.append(ayna_winch(h, one, yana, k))
        else:
            wl.append([h])
    if sinirlayici is not None and k["nesne"] == "ayna":
        duz = sinirlayici.adim([w for x in wl for w in x], dt)
        wl = [duz[i * 3:i * 3 + 3] for i in range(len(wl))]
    for (h0, icinde), w in zip(hm, wl):
        out += dmx_nesne(profil, w, renk(h0, icinde, renk_mod, renkler or ("#3a86ff", "#c77dff", "#ff4fd8")))
    return out


def evrenlere_bol(baytlar, profil, ilk_evren=1, ilk_adres=1):
    """Art arda DMX -> {evren: 512 bayt}; bir nesne iki evrene bölünmez (MA3 patch'i gibi)."""
    boy = profil_boy(profil)
    ev, adr, out = ilk_evren, ilk_adres - 1, {}
    for i in range(0, len(baytlar), boy):
        if adr + boy > 512:
            ev, adr = ev + 1, 0
        out.setdefault(ev, [0] * 512)[adr:adr + boy] = baytlar[i:i + boy]
        adr += boy
    return out


# ---------------- MA3'ten profil (fixture type özellikleri / group) ----------------
# MA3'ten gelen tip bilgisinde kanal adları (attribute) var; winch'ler cihaza göre farklı adlandırılıyor, adından tanınır.
_WINCH_AD = ("winch", "hoist", "lift", "height", "hub", "xyz_z", "posz", "position_z", "z")
_HIZ_AD = ("speed", "hiz", "msspeed", "positionmspeed")


def _rol(ad):
    a = ad.lower().replace(" ", "")
    if a in ("colorrgb_r", "coloradd_r", "red"):
        return "r"
    if a in ("colorrgb_g", "coloradd_g", "green"):
        return "g"
    if a in ("colorrgb_b", "coloradd_b", "blue"):
        return "b"
    if a == "dimmer":
        return "dimmer"
    if any(a == x or a.startswith(x) for x in _WINCH_AD if len(x) > 1) or a in ("z",):
        return "winch"
    if any(x in a for x in _HIZ_AD):
        return "hiz"
    return None


def profil_ozellikten(ozellik):
    """Fixture type'ın özellik (attribute) listesinden roller. Dönüş: (eslesme {attribute: rol}, nesne 'top'|'ayna', taninmayan [..]).
    3 (ya da daha çok) winch kanalı varsa nesne ayna / panel sayılır."""
    es, bos = {}, []
    for o in ozellik or []:
        r = _rol(o)
        if r:
            es[o] = r
        else:
            bos.append(o)
    w = sorted(a for a, r in es.items() if r == "winch")
    for n, a in enumerate(w[1:3], 2):
        es[a] = f"winch{n}"
    return es, ("ayna" if len(w) >= 3 else "top"), bos


def izgara_konumdan(fiksturler, tolerans=0.15):
    """Group'taki fikstürlerin sahne konumundan (x, y; MA3 stage, mm ya da m) ızgara: sütun / satır sayısı, aralık (m)
    ve her fikstürün sıradaki yeri (patch sırası yerine sahnedeki yerine göre). Dönüş: (kurulum alanları, [fid sıralı])."""
    fx = [f for f in fiksturler if str(f.get("fid") or "").strip()]
    if not fx:
        return None, []

    def kume(d):
        v = sorted(set(round(float(f.get(d) or 0), 3) for f in fx))
        if not v:
            return [0.0]
        adim = min((b - a for a, b in zip(v, v[1:]) if b - a > 0), default=1.0)
        out = [v[0]]
        for x in v[1:]:
            if x - out[-1] > adim * (1 - tolerans):
                out.append(x)
        return out

    xs, ys = kume("x"), kume("y")
    ara = (xs[1] - xs[0]) if len(xs) > 1 else ((ys[1] - ys[0]) if len(ys) > 1 else 1.0)
    birim = 1000.0 if ara > 20 else 1.0  # MA3 konumu mm ise
    sira = sorted(fx, key=lambda f: (-float(f.get("y") or 0), float(f.get("x") or 0)))  # arka sıradan öne, soldan sağa
    return {"sutun": len(xs), "satir": len(ys), "aralik": round(ara / birim, 3)}, [str(f["fid"]) for f in sira]
