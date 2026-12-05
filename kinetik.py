"""Kinetik tavan: winch'e asılı RGB toplar (1 winch) ya da aynalar / paneller (3 winch).

Şekil = yükseklik haritası: ızgaradaki her nesne için tavandan iniş (0 = tavanda, 1 = en alt).
Hareket = zamana göre değişen harita (müziğin vuruşuna bağlı faz). Exe hesaplar; çıkış Art-Net (canlı) ya da MA3 (cue).
Güvenlik: her winch için en yüksek hız / ivme; şekil değişimi daha hızlıysa süre uzatılır (gecis_suresi) ya da kare kare sınırlanır (Sinirlayici).
"""
import math

# ---------------- kurulum ----------------


def kurulum(sutun=10, satir=10, aralik=0.5, alt=6.0, nesne="top", ayna_r=0.2, yilan=False, dizilim="kare"):
    """sutun × satir; aralik metre (kare: nesneler arası, üçgen: üçgen kenarı); alt: en alt iniş (m);
    nesne 'top' (1 winch), 'cubuk' (2), 'ucgen' / 'ayna' (3); ayna_r: askı yarıçapı (m).
    dizilim 'kare' ya da 'ucgen' (üçgen döşeme: komşu üçgenler ters döner, LED çubuklu üçgen tavanlar gibi)."""
    return {"sutun": int(sutun), "satir": int(satir), "aralik": float(aralik), "alt": float(alt), "nesne": nesne,
            "ayna_r": float(ayna_r), "yilan": bool(yilan), "dizilim": dizilim}


def yerlesim(k):
    """Her nesnenin sahnedeki yeri (m; x sağa, y arkaya) ve dönüşü (derece), satır satır."""
    su, sa, ar = k["sutun"], k["satir"], k["aralik"]
    out = []
    for j in range(sa):
        for i in range(su):
            if k.get("dizilim") in ("papyon", "baklava"):
                # iki üçgen yan yana: papyon = uçlar ortada birleşir, baklava = tabanlar birleşir; çiftler aralık kadar ayrık
                r, np_ = k.get("ayna_r", 0.2), (su + 1) // 2
                d, sol = (r, -90.0) if k["dizilim"] == "papyon" else (r / 2, 90.0)
                cx = (i // 2 - (np_ - 1) / 2) * ar
                out.append((cx - d if i % 2 == 0 else cx + d, ((sa - 1) / 2 - j) * ar, sol if i % 2 == 0 else -sol))
            elif k.get("dizilim") == "ucgen":
                out.append(((i - (su - 1) / 2) * ar / 2, ((sa - 1) / 2 - j) * ar * math.sqrt(3) / 2, 0.0 if (i + j) % 2 == 0 else 180.0))
            else:
                out.append(((i - (su - 1) / 2) * ar, ((sa - 1) / 2 - j) * ar, 0.0))
    return out


def konumlar(k):
    """Her nesnenin normalize konumu (-1..1; y: -1 arka sıra) ve sırası (patch sırası: satır satır ya da yılan)."""
    yl = yerlesim(k)
    mx = max([abs(x) for x, _, _ in yl] + [1e-9])
    my = max([abs(y) for _, y, _ in yl] + [1e-9])
    out = []
    su = k["sutun"]
    for j in range(k["satir"]):
        cols = range(su)
        if k["yilan"] and j % 2:
            cols = reversed(cols)
        for i in cols:
            x, y, _ = yl[j * su + i]
            out.append((x / mx, -y / my))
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


# ---------------- resim / video (Madrix'teki gibi): parlaklık -> yükseklik, piksel rengi -> RGB ----------------
# R = {"g": genişlik, "y": yükseklik, "fps": kare/sn, "kareler": [base64 RGB (g*y*3 bayt)], "ters": açık renk yukarı mı,
#      "h": (hazır hayvanlar) base64 g*y bayt yükseklik, 255 = en aşağı; yoksa yükseklik parlaklıktan}
# Düzenleyici resmi / videoyu tarayıcıda küçültür (en çok 64 piksel, en çok 48 kare), burada ızgaraya örneklenir.


import base64 as _b64
from functools import lru_cache as _lru


@_lru(maxsize=256)
def _kare_bayt(b64):
    return _b64.b64decode(b64)


def resim_nokta(R, x, y, t=0.0, p=None):
    """Izgara noktası (x, y: -1..1; y -1 arka sıra = resmin üstü) için (iniş 0..1, (r, g, b)) ya da None (resmin dışı).
    p: '_kay' (0..1 sola kayma, sarar), '_faz' (döndür, radyan) hareketten."""
    p = p or {}
    kl = R.get("kareler") or []
    if not kl:
        return None
    W, H = int(R["g"]), int(R["y"])
    n = int(t * float(R.get("fps") or 1) + 1e-9) % len(kl) if len(kl) > 1 else 0
    u, v = (x + 1) / 2, (y + 1) / 2
    if p.get("_dondur"):
        a = p["_dondur"]
        du, dv = u - 0.5, v - 0.5
        u, v = 0.5 + du * math.cos(a) - dv * math.sin(a), 0.5 + du * math.sin(a) + dv * math.cos(a)
        if not (0 <= u <= 1 and 0 <= v <= 1):
            return None
    u = (u + p.get("_kay", 0.0)) % 1.0 if p.get("_kay") is not None else u
    px, py = min(W - 1, max(0, int(u * W))), min(H - 1, max(0, int(v * H)))
    b = _kare_bayt(kl[n])
    o = (py * W + px) * 3
    r, g, bb = b[o], b[o + 1], b[o + 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * bb) / 255
    if R.get("h"):  # hazır hayvan: yükseklik ayrı kanaldan (şeklin içi = 255, aşağı iner), renk ayrı
        lum = _kare_bayt(R["h"])[py * W + px] / 255
    if R.get("ters"):
        lum = 1 - lum
    if R.get("duz"):  # yalnız ışıkla çizim: bütün toplar aynı yükseklikte, resim renkle
        return float(R.get("seviye", 0.5)), (r, g, bb)
    return 0.1 + 0.8 * lum, (r, g, bb)


def _resim(x, y, p):
    """p['_resim']: resim / video (resim_nokta). Eski: p['harita'] satır listesi (0..1, None = dışarıda)."""
    if p.get("_resim"):
        q = resim_nokta(p["_resim"], x, y, p.get("_t", 0.0), p)
        return None if q is None else q[0]
    h = p.get("harita") or [[0.5]]
    r, c = len(h), len(h[0])
    j = min(r - 1, max(0, round((y + 1) / 2 * (r - 1))))
    i = min(c - 1, max(0, round((x + 1) / 2 * (c - 1))))
    return h[j][i]


def _egik(x, y, p):
    """Eğik düzlem: bütün ızgara tek düz yüzey, bir köşesi aşağıda. 'Dön' hareketiyle eğim yönü döner (yüzey sallanır)."""
    a = math.radians(p.get("aci", 45)) + p.get("_faz", 0)
    return 0.5 + 0.38 * (x * math.cos(a) + y * math.sin(a)) / math.sqrt(2)


def _kivrim(x, y, p):
    """Kıvrım: yüzeyin bir yanı tavanda, öbür yanı aşağı kıvrılmış (sayfa çevirme). 'Dalga akar' ile kıvrım bir uçtan öbürüne gider."""
    c = 0.6 * math.sin(p.get("_faz", 0))
    return 0.12 + 0.76 / (1 + math.exp(-(x - c) * 4.5))


def _rnd(x, y):
    """Her noktaya sabit rastgele sayı (0..1), önizlemeyle aynı formül."""
    v = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
    return v - math.floor(v)


def _halka(x, y, p):
    """Halka: dış çemberdeki toplar aşağıda, ortası ve köşeler yukarıda. 'Dalga akar' ile halka büyür / küçülür."""
    r = math.hypot(x, y)
    R0 = 0.6 + 0.25 * math.sin(p.get("_faz", 0))
    return 0.15 + 0.7 * math.exp(-((r - R0) / 0.2) ** 2)


def _egik_halka(x, y, p):
    """Eğik halka: halka yatık durur, alçak yanı çember boyunca döner ('Dön' ile)."""
    r = math.hypot(x, y)
    a = math.atan2(y, x) - p.get("_faz", 0)
    ic = math.exp(-((r - 0.65) / 0.22) ** 2)
    return 0.15 + ic * (0.45 + 0.3 * math.cos(a)) if ic > 0.25 else None


def _merkez(x, y, p):
    """Merkezden dalga: suya taş atılmış gibi halkalar ortadan dışa akar."""
    r = math.hypot(x, y)
    return 0.5 + 0.35 * math.sin(math.pi * 2 * r - p.get("_faz", 0))


def _capraz(x, y, p):
    """Çapraz dalga: dalga köşeden köşeye akar."""
    return 0.5 + 0.35 * math.sin(math.pi * (x + y) / math.sqrt(2) * 1.2 + p.get("_faz", 0))


def _cift_dalga(x, y, p):
    """İki dalga: yatay ve dikey dalga üst üste, yüzey dama gibi tepeli çukurlu."""
    f = p.get("_faz", 0)
    return 0.5 + 0.2 * (math.sin(math.pi * x + f) + math.sin(math.pi * y + f))


def _vadi(x, y, p):
    """Vadi (V): orta sıra aşağıda, iki yan yukarı. 'Dalga akar' ile vadi sağa sola gider."""
    c = 0.5 * math.sin(p.get("_faz", 0))
    return 0.85 - 0.7 * min(1.0, abs(x - c))


def _kase(x, y, p):
    """Kase: kürenin tersi, ortası yukarıda, kenarlar aşağıda."""
    return 0.85 - 0.7 * math.sqrt(max(0.0, 1 - min(1.0, (x * x + y * y) / 2)))


def _iki_tepe(x, y, p):
    """İki tepe: iki alçak nokta ortanın çevresinde birbirini kovalar ('Dön' ile)."""
    a = p.get("_faz", 0)
    d1 = (x - 0.5 * math.cos(a)) ** 2 + (y - 0.5 * math.sin(a)) ** 2
    d2 = (x + 0.5 * math.cos(a)) ** 2 + (y + 0.5 * math.sin(a)) ** 2
    return 0.15 + 0.7 * max(math.exp(-d1 / 0.12), math.exp(-d2 / 0.12))


def _rastgele(x, y, p):
    """Rastgele: her top kendi fazında iner kalkar (yağmur / yıldız gibi)."""
    return 0.5 + 0.35 * math.sin(p.get("_faz", 0) + 2 * math.pi * _rnd(x, y))


def _yilan(x, y, p):
    """Yılan: dalga sıra sıra kıvrılarak ilerler (her sıra bir öncekinin biraz gerisinde)."""
    j = (y + 1) / 2
    return 0.5 + 0.35 * math.sin(math.pi * 1.5 * x + p.get("_faz", 0) - 2.5 * j)


SEKILLER = {"duz": _duz, "dalga": _dalga, "kure": _kure, "spiral": _spiral, "piramit": _piramit, "kus": _kus, "egik": _egik, "kivrim": _kivrim, "halka": _halka, "egik_halka": _egik_halka, "merkez": _merkez, "capraz": _capraz, "cift_dalga": _cift_dalga, "vadi": _vadi, "kase": _kase, "iki_tepe": _iki_tepe, "rastgele": _rastgele, "yilan": _yilan, "resim": _resim}


def serit_renk(x, y, renkler, yon="x"):
    """Bayrak / şerit renkleri: renkler ızgarada eşit şeritlere (yon 'x' soldan sağa, 'y' arkadan öne), yükseklikten bağımsız."""
    u = (x + 1) / 2 if yon != "y" else (y + 1) / 2
    return _hex(renkler[min(len(renkler) - 1, max(0, int(u * len(renkler))))])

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
    if hareket == "git_gel":  # dalga bir ileri bir geri (sarkaç)
        return {"_faz": 0.5 * math.pi * genlik * math.sin(f)}
    if hareket == "nabiz":  # vuruşta hızlı iner, yavaş toparlar
        u = (f / (2 * math.pi)) % 1.0
        return {"_nefes": -0.15 * genlik * math.exp(-u * 6)}
    if hareket == "buyu":  # şekil büyür / küçülür
        return {"_olcek": 1.0 + 0.35 * genlik * math.sin(f)}
    if hareket == "salla":  # bütün yüzey bir yana bir yana yatar
        return {"_salla": 0.25 * genlik * math.sin(f)}
    if hareket == "nefes":  # bütün şekil yavaşça aşağı yukarı
        return {"_nefes": 0.1 * genlik * math.sin(f)}
    if hareket == "kaydir":  # resim / şekil bir turda bir kez sola kayar (sarar)
        return {"_kay": (f / (2 * math.pi)) % 1.0}
    if hareket == "dondur":  # resim bir turda bir kez döner
        return {"_dondur": f}
    if hareket == "step":
        n, u = step_adim(t, bpm, tempo)
        return {"_step": (n, u), "_sg": genlik}
    return {}


# Step flyout (efektlerdeki gibi): tekler / çiftler sırayla adım atar; hareket eden yanar, bekleyen söner.
# Bir tur = 4 adım; her adım (konum: +1 yukarı / 0 / -1 aşağı, yanık mı) adımın SONUNDAKİ hal.
STEP_A = [(1, 1), (1, 0), (0, 1), (0, 0)]
STEP_B = [(0, 0), (-1, 1), (-1, 0), (0, 1)]
STEP_BOY = 0.15  # genlik 1'de bir adım = alt'ın %15'i


def step_adim(t, bpm=128, tempo=1.0):
    """Hangi adımdayız (0..3) ve adımın ne kadarı bitti (0 < u <= 1). t=0: önceki turun son adımı bitmiş."""
    c = (60.0 / bpm) * max(0.25, tempo) / 4
    q = t / c
    n = math.ceil(q - 1e-9) - 1
    return n % 4, q - n


def step_hal(idx, n, u, genlik=1.0):
    """idx. nesne (patch sırası; tekler A, çiftler B): (iniş farkı, yanık mı). Adım içinde yumuşak (ease) kayar."""
    S = STEP_A if idx % 2 == 0 else STEP_B
    a, b = S[(n - 1) % 4][0], S[n][0]
    e = u * u * (3 - 2 * u)
    return -STEP_BOY * genlik * (a + (b - a) * e), bool(S[n][1])


def step_parlak(hareket, t, bpm=128, tempo=1.0):
    """Step hareketinde her nesnenin ışığı açık mı (fonksiyon: idx -> bool); başka harekette hep açık."""
    if hareket != "step":
        return lambda idx: True
    n, u = step_adim(t, bpm, tempo)
    return lambda idx: step_hal(idx, n, u)[1]


def _sira(x, y, yon):
    """Phaser yönüne göre nesnenin sırası (0..1)."""
    r = min(1.0, math.hypot(x, y) / math.sqrt(2))
    return {"sagdan": (1 - x) / 2, "onden": (1 + y) / 2, "arkadan": (1 - y) / 2, "merkez": r, "distan": 1 - r,
            "rastgele": _rnd(x, y)}.get(yon, (x + 1) / 2)


def faz_kaymalari(k, ph):
    """Phaser (MA3'teki gibi): her nesnenin zaman kayması (tur cinsinden, 0 = kayma yok).
    ph: yayilma (derece, ör. 540), yon, kanat (1/2/4 aynalı), blok (N yan yana aynı), faz (başlangıç derecesi)."""
    ks = konumlar(k)
    if not ph:
        return [0.0] * len(ks)
    o = [_sira(x, y, ph.get("yon")) for x, y in ks]
    kn = max(1, int(ph.get("kanat") or 1))
    if kn > 1:
        def ay(u):
            u = u * kn
            n = min(kn - 1, int(u))
            f = u - n
            return f if n % 2 == 0 else 1 - f
        o = [ay(u) for u in o]
    bl = max(1, int(ph.get("blok") or 1))
    if bl > 1:  # sıraya diz, N'er N'er aynı faz
        tek = sorted(set(round(u, 6) for u in o))
        ad = {u: i // bl for i, u in enumerate(tek)}
        m = max(1, max(ad.values()))
        o = [ad[round(u, 6)] / m for u in o]
    y, f0 = float(ph.get("yayilma") or 0) / 360.0, float(ph.get("faz") or 0) / 360.0
    yy = float(ph.get("yayilma_y") or 0) / 360.0  # Y faz (önden arkaya, MAtricks Y gibi): yöne ek
    return [-(y * u + f0 + yy * (1 + ks[i][1]) / 2) for i, u in enumerate(o)]


def harita(k, sekil, p=None, t=0.0, hareket=None, bpm=128, tempo=1.0, genlik=1.0, ph=None):
    """Bütün nesneler için iniş (0..1) ve şeklin içinde mi. Dönüş: [(inis, icinde)] patch sırasıyla.
    ph: phaser (faz_kaymalari) + 'ust' / 'alt' (0..1 iniş aralığı) + 'resim_dalga' (0..1, resmin üstünden dalga)."""
    p0 = dict(p or {})
    p = dict(p0)
    p.update(hareket_param(hareket, t, bpm, tempo, genlik))
    tur = 60.0 / bpm * max(0.25, tempo)
    kay = faz_kaymalari(k, ph) if ph and (ph.get("yayilma") or ph.get("faz") or ph.get("yayilma_y")) else None
    fn = SEKILLER[sekil]
    out = []
    for idx, (x0, y0) in enumerate(konumlar(k)):
        if kay and kay[idx]:
            p = dict(p0)
            p.update(hareket_param(hareket, t + kay[idx] * tur, bpm, tempo, genlik))
        elif kay:
            p = dict(p0)
            p.update(hareket_param(hareket, t, bpm, tempo, genlik))
        x, y = x0, y0
        if sekil != "resim":  # döndür / kaydır / büyü artık her şekilde (resimde resim_nokta yapıyor)
            if p.get("_dondur"):
                a = p["_dondur"]
                x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
            if p.get("_kay") is not None:
                x = (x + 1 + 2 * p["_kay"]) % 2 - 1
            if p.get("_olcek"):
                x, y = x / p["_olcek"], y / p["_olcek"]
        v = fn(x, y, p)
        icinde = v is not None
        v = p.get("dis", 0.0) if v is None else v
        v += p.get("_nefes", 0.0) + p.get("_salla", 0.0) * x0
        if "_step" in p:
            v += step_hal(idx, *p["_step"], p.get("_sg", 1.0))[0]
        if ph and ph.get("resim_dalga") and sekil == "resim":
            ff = 2 * math.pi * (t / tur + (kay[idx] if kay else -_sira(x0, y0, ph.get("yon"))))
            v += float(ph["resim_dalga"]) * math.sin(ff)
        v = min(1.0, max(0.0, v))
        if ph and (ph.get("ust") is not None or ph.get("alt") is not None):
            u, a = float(ph.get("ust") or 0.0), float(ph.get("alt") if ph.get("alt") is not None else 1.0)
            v = u + (a - u) * v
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


# ---------------- nesne tipleri: askı noktaları (merkeze göre, r = askı yarıçapı / çubuğun yarı boyu) ----------------
# top: 1 · cubuk: 2 (iki uç) · ucgen / ayna / halka: 3 (120° aralık). Winch sırası: winch..winch4 (4 winch'li profiller de okunur).
NESNE_WINCH = {"top": 1, "cubuk": 2, "ucgen": 3, "ayna": 3, "halka": 3}


def aski_noktalari(nesne, r, don=0.0):
    if nesne == "cubuk":
        a = math.radians(don)
        return [(-r * math.cos(a), -r * math.sin(a)), (r * math.cos(a), r * math.sin(a))]
    if nesne in ("ucgen", "ayna", "halka"):
        return [(math.cos(math.radians(a + don)) * r, math.sin(math.radians(a + don)) * r) for a in (90, 210, 330)]
    return [(0.0, 0.0)]


EN_COK_EGIM = 35.0  # derece: daha fazlası nesneyi devirir / kabloyu sürter


def nesne_winch(inis, egx, egy, k, don=0.0):
    """Merkez iniş (0..1) ve eğim (derece, x: yana, y: öne) -> her askı noktasının winch inişi (0..1).
    Uç farkı = nokta · tan(eğim), alt'a göre normalize; eğim ±EN_COK_EGIM ile sınırlı."""
    tx = math.tan(math.radians(max(-EN_COK_EGIM, min(EN_COK_EGIM, egx))))
    ty = math.tan(math.radians(max(-EN_COK_EGIM, min(EN_COK_EGIM, egy))))
    return [min(1.0, max(0.0, inis + (px * tx + py * ty) / k["alt"])) for px, py in aski_noktalari(k["nesne"], k["ayna_r"], don)]


def yuzey_egimi(hm, k):
    """Yükseklik haritasının eğimi (derece) her nesne için: komşulardan; nesneler yüzeyi takip eder (dalga üstünde paneller yatar).
    hm: [(inis, icinde)] satır satır. Dönüş: [(egx, egy)]."""
    su, sa, alt = k["sutun"], k["satir"], k["alt"]
    yl = yerlesim(k)
    h = [x for x, _ in hm]
    out = []

    def I(ii, jj):
        return min(sa - 1, max(0, jj)) * su + min(su - 1, max(0, ii))
    for j in range(sa):
        for i in range(su):
            a, b = I(i - 1, j), I(i + 1, j)
            dx = (h[b] - h[a]) * alt / ((yl[b][0] - yl[a][0]) or 1)
            a, b = I(i, j + 1), I(i, j - 1)  # j küçük = arka (y+)
            dy = (h[b] - h[a]) * alt / ((yl[b][1] - yl[a][1]) or 1)
            out.append((math.degrees(math.atan(dx)), math.degrees(math.atan(dy))))
    return out


def egimler(hm, k, egim=(0.0, 0.0), yuzey=True):
    """Her nesnenin eğimi: elle verilen (öne, yana) + istenirse yüzeyin eğimi."""
    one, yana = float(egim[0] or 0), float(egim[1] or 0)
    yz = yuzey_egimi(hm, k) if yuzey and k["nesne"] != "top" else [(0.0, 0.0)] * len(hm)
    return [(yana + gx, one + gy) for gx, gy in yz]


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


def _isik_oynar(s):
    I = s.get("isik") or {}
    return bool(I.get("mod") == "dalga" or I.get("dimmer") == "chase")


def isik_katmani(k, s, t, bpm=120):
    """Işık katmanı (hareketten ayrı phaser): her nesne için (rgb ya da None = renk değişmez, dimmer 0..1 ya da None).
    s['isik']: mod ('dalga' renk dalgası / '' yok), dimmer ('ic' şeklin içi / 'hep' hep açık / 'chase'),
    hiz (hareketin bir turunda kaç tur: 1 / 2 / 4), yayilma (derece), yon (phaser yönleri)."""
    I = s.get("isik") or {}
    if not I:
        return None
    tur = 60.0 / bpm * max(0.25, float(s.get("tempo") or 1)) / max(1, int(I.get("hiz") or 1))
    ks = konumlar(k)
    kay = faz_kaymalari(k, {"yayilma": I.get("yayilma") or 0, "yon": I.get("yon"), "kanat": I.get("kanat"), "blok": I.get("blok")})
    R = [_hex(x) for x in (s.get("renkler") or ["#3a86ff", "#c77dff", "#ff4fd8"])]
    out = []
    for i in range(len(ks)):
        u = (t / tur + kay[i]) % 1.0
        rgb = None
        if I.get("mod") == "dalga" and R:
            q = u * len(R)
            a = int(q) % len(R)
            b = (a + 1) % len(R)
            f = q - int(q)
            rgb = tuple(round(R[a][n] + (R[b][n] - R[a][n]) * f) for n in range(3))
        d = I.get("dimmer")
        dim = 1.0 if d == "hep" else (1.0 if u < 0.5 else 0.0) if d == "chase" else None
        out.append((rgb, dim))
    return out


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
# profil: [{"rol": "winch"|"winch2"|"winch3"|"winch4"|"hiz"|"r"|"g"|"b"|"dimmer"|"bos", "bit": 8|16}] — MA3'ten çekilir ya da elle seçilir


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
        if r in ("winch", "winch2", "winch3", "winch4"):
            v = winchler[min(wi, len(winchler) - 1)]
            wi += 1
            if ters:
                v = 1 - v
        elif r == "hiz":
            v = hiz
        elif r == "kontrol":
            v = 0.0  # Art-Net: kontrol kanalı hep kapalı gider (motorları operatör açar)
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
         egim=None, sinirlayici=None, dt=1 / 30, ph=None):
    """Bir karede bütün nesnelerin DMX'i (patch sırasıyla art arda). Ayna: egim=(öne, yana) derece ya da hareketten (dalga)."""
    hm = harita(k, sekil, p, t, hareket, bpm, tempo, genlik, ph)
    inis = [h for h, _ in hm]
    nw = NESNE_WINCH.get(k["nesne"], 1)
    eg = egimler(hm, k, egim or (0.0, 0.0), hareket != "step")  # step: komşular zıt gider, yüzey eğimi anlamsız
    yl = yerlesim(k)
    wl = [nesne_winch(h, ex, ey, k, yl[i][2]) for i, ((h, _), (ex, ey)) in enumerate(zip(hm, eg))]
    if sinirlayici is not None:  # hız / ivme sınırı her winch'e ayrı
        duz = sinirlayici.adim([w for x in wl for w in x], dt)
        wl = [duz[i * nw:i * nw + nw] for i in range(len(wl))]
    out = []
    yan = step_parlak(hareket, t, bpm, tempo)
    kn = konumlar(k) if renk_mod == "serit" else None
    for idx, ((h0, icinde), w) in enumerate(zip(hm, wl)):
        rgb = (serit_renk(*kn[idx], renkler or ("#ff0000", "#ffffff", "#00a000")) if icinde and yan(idx) else (0, 0, 0)) if kn else \
            renk(h0, icinde and yan(idx), renk_mod, renkler or ("#3a86ff", "#c77dff", "#ff4fd8"))
        out += dmx_nesne(profil, w, rgb)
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
_WINCH_AD = ("winch", "hoist", "lift", "height", "hub", "xyz_z", "posz", "position_z", "targetheight", "targetpos", "zpos", "z")
_HIZ_AD = ("speed", "hiz", "msspeed", "positionmspeed")
# motoru açan / kilitleyen kanal (enable, control, safety): exe buna HİÇBİR ZAMAN değer yazmaz, motorları konsolda operatör açar
# (sedat: kontrol kanalı yanlışlıkla açıkken winch'e At verilince toplar bir anda indi, kablolar elle sarıldı)
_KONTROL_AD = ("control", "kontrol", "enable", "safety", "motor", "reset", "lock", "kilit")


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
    if any(x in a for x in _KONTROL_AD):
        return "kontrol"
    if any(x in a for x in _HIZ_AD):  # önce hız: 'WinchSpeed' winch değil
        return "hiz"
    if any(a == x or a.startswith(x) for x in _WINCH_AD if len(x) > 1) or "height" in a or a in ("z",):  # OrbisFly: TARGETHEIGHT
        return "winch"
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
    for n, a in enumerate(w[1:4], 2):
        es[a] = f"winch{n}"
    return es, {0: "top", 1: "top", 2: "cubuk"}.get(len(w), "ayna"), bos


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


# ---------------- MA3'e: her bölüm cue'lar + timecode track ----------------
# Cue no: bölüm i (1'den) için i*100+1 = giriş (geçiş süresiyle), i*100+2.. = hareketin fazları (4; kaydır / döndür 8; video: her kare).
# Timecode: bölüm başında giriş cue'su, sonra her çeyrek turda sıradaki faz (Goto). Değerler programmer'dan cue'ya (/o: exe'nin kendi sequence'i).


def resim_renkleri(kr, s, t, bpm=120):
    """Resmin renkleri her nesne için (patch sırası), hareket (kaydır / döndür) ve video karesi dahil."""
    hp = hareket_param(s.get("hareket"), t, bpm, float(s.get("tempo") or 1), float(s.get("genlik") or 1))
    out = []
    for x, y in konumlar(kr):
        q = resim_nokta(s["resim"], x, y, t, hp)
        out.append(q[1] if q else (0, 0, 0))
    return out


def _ph(s, kr):
    """Bölüm ayarındaki phaser: metre (en üst / en alt, resme dalga) -> 0..1 iniş."""
    ph = dict(s.get("phaser") or {})
    if not ph:
        return None
    alt = float(kr.get("alt") or 6)
    for a in ("ust", "alt", "resim_dalga"):
        if ph.get(a) not in (None, ""):
            ph[a] = max(0.0, min(1.0, float(ph[a]) / alt))
        else:
            ph.pop(a, None)
    return ph


def nesne_esle(motorlar, isiklar=(), wn=3):
    """Motorları ve ışıkları ayrı fikstür olan kinetik nesneler (üçgen / ayna / halka: 3 motor + LED). Yerlerine göre eşler:
    her motor en yakın wn-1 motorla bir nesne olur; ışıklar (ya da ışığın hücreleri) en yakın nesneye gider.
    motorlar / isiklar: [{fid, x, y}]. Dönüş: [{"motor": [fid..], "isik": [fid..], "x", "y"}] soldan sağa, önden arkaya."""
    import math as _m
    M = [dict(m, x=float(m.get("x") or 0), y=float(m.get("y") or 0)) for m in motorlar if str(m.get("fid") or "").strip()]
    wn = max(1, int(wn))
    kalan, out = list(M), []
    while len(kalan) >= wn:
        kalan.sort(key=lambda m: (m["y"], m["x"]))
        a = kalan.pop(0)
        kalan.sort(key=lambda m: _m.hypot(m["x"] - a["x"], m["y"] - a["y"]))
        grup = [a] + kalan[:wn - 1]
        kalan = kalan[wn - 1:]
        cx, cy = sum(m["x"] for m in grup) / wn, sum(m["y"] for m in grup) / wn
        grup.sort(key=lambda m: _m.atan2(m["y"] - cy, m["x"] - cx))  # motorlar çember sırasıyla (çubuk i: motor i - motor i+1)
        out.append({"motor": [str(m["fid"]) for m in grup], "isik": [], "x": cx, "y": cy})
    for L in isiklar or []:
        if not out or not str(L.get("fid") or "").strip():
            continue
        x, y = float(L.get("x") or 0), float(L.get("y") or 0)
        en = min(out, key=lambda o: _m.hypot(o["x"] - x, o["y"] - y))
        en["isik"].append(str(L["fid"]))
    for o in out:
        o["isik"].sort(key=lambda f: [int(p) if p.isdigit() else 0 for p in f.split(".")])
    out.sort(key=lambda o: (round(o["y"], 3), o["x"]))
    return out


def _nesne_satirlari(K, satir, renk_fn):
    """K['nesneler'] varsa (motor ve ışık ayrı fikstür): nesne başına hesaplanan winch / renk, gerçek fikstürlere dağıtılır.
    satir: [(winchler [0..1], rgb, inis)] nesne sırasıyla. Işık sayısı motor sayısına eşitse her çubuk kendi renginde:
    çubuk i = motor i ile motor i+1'in ortalama yüksekliği."""
    adlar = list(K["es"].keys())
    m_birim, alt = K.get("birim") == "m", float(K.get("alt", 6) or 6)
    out = []
    for o, (ws, rgb, h, ic) in zip(K["nesneler"], satir):
        for i, fid in enumerate(o.get("motor") or []):
            w = ws[min(i, len(ws) - 1)]
            v = [(round(w * alt, 3) if m_birim else round(w * 100, 1)) if K["es"][a] in ("winch", "winch2", "winch3", "winch4")
                 else round(float(K.get("hiz_deger", 30)), 1) if K["es"][a] == "hiz" else None for a in adlar]
            out.append((fid, v, [w]))
        isk = o.get("isik") or []
        nm = len(o.get("motor") or [])
        for i, fid in enumerate(isk):
            if len(isk) == nm and nm > 1 and ic:
                c = renk_fn((ws[i % len(ws)] + ws[(i + 1) % len(ws)]) / 2)
            else:
                c = rgb
            v = [round(c["rgb".index(K["es"][a])] / 2.55, 1) if K["es"][a] in ("r", "g", "b")
                 else (100 if any(c) else 0) if K["es"][a] == "dimmer" else None for a in adlar]
            out.append((fid, v, []))
    return out


def _degerler(K, s, t, bolum_renk=None):
    """Bir anda her fikstürün attribute değerleri: [(fid, [değer..])], attribute sırası K['es'] sırasıyla."""
    kr = kurulum(K.get("sutun", 10), K.get("satir", 10), K.get("aralik", 0.5), K.get("alt", 6), K.get("nesne", "top"), K.get("ayna_r", 0.2), dizilim=K.get("dizilim", "kare"))
    hr = None if s.get("hareket") in (None, "yok") else s["hareket"]
    p0 = {"_resim": s.get("resim"), "_t": t} if s.get("sekil") == "resim" and s.get("resim") else {}
    hm = harita(kr, s.get("sekil", "duz"), p0, t, hr, K.get("_bpm", 120), float(s.get("tempo") or 1), float(s.get("genlik") or 1), _ph(s, kr))
    rr = resim_renkleri(kr, s, t, K.get("_bpm", 120)) if p0 and s.get("renk_mod") == "resim" else None
    if s.get("renk_mod") == "serit":
        rr = [serit_renk(x, y, s.get("renkler") or ["#ff0000", "#ffffff", "#00a000"], s.get("serit_yon", "x")) for x, y in konumlar(kr)]
    yan = step_parlak(s.get("hareket"), t, K.get("_bpm", 120), float(s.get("tempo") or 1))
    renkler = s.get("renkler") or ["#3a86ff", "#c77dff", "#ff4fd8"]
    mod = s.get("renk_mod") or "yukseklik"
    if mod == "bolum" and bolum_renk:
        mod, renkler = "tek", [bolum_renk]
    m_birim = K.get("birim") == "m"
    out = []
    eg = egimler(hm, kr, s.get("egim") or [0, 0], s.get("yuzey", True) is not False and s.get("hareket") != "step")
    yl = yerlesim(kr)
    ik = isik_katmani(kr, s, t, K.get("_bpm", 120))
    nes = K.get("nesneler") or None
    ns = []
    sira = K.get("sira") or ([str(i) for i in range(len(nes))] if nes else [])
    for n, (fid, (h, ic), (ex, ey)) in enumerate(zip(sira, hm, eg)):
        w = nesne_winch(h, ex, ey, kr, yl[n][2])
        rgb = (rr[n] if ic and yan(n) else (0, 0, 0)) if rr else renk(h, ic and yan(n), mod, renkler)
        if ik:
            lr, ld = ik[n]
            if lr is not None:
                rgb = lr if (ic or ld) else (0, 0, 0)
            if ld is not None:
                rgb = rgb if ld else (0, 0, 0)
                if ld and not any(rgb):
                    rgb = lr or renk(h, True, mod, renkler)
        if nes:
            ns.append((w, rgb, h, bool(ic)))
            continue
        v = []
        for a, r in K["es"].items():
            if r in ("winch", "winch2", "winch3", "winch4"):
                x = w[min(len(w) - 1, {"winch": 0, "winch2": 1, "winch3": 2, "winch4": 3}[r])]
                v.append(round(x * kr["alt"], 3) if m_birim else round(x * 100, 1))
            elif r in ("r", "g", "b"):
                v.append(round(rgb["rgb".index(r)] / 2.55, 1))
            elif r == "dimmer":
                v.append(100 if any(rgb) else 0)
            elif r == "hiz":
                v.append(round(float(K.get("hiz_deger", 30)), 1))
        out.append((fid, v, [h for h in w]))
    if nes:
        return _nesne_satirlari(K, ns, lambda h: renk(h, True, mod, renkler))
    return out


def ma3_komutlari(data, tc, seq_no=190, sinir=1400):
    """data: şarkının seritler.json'u (kinetik, bolumler, bpm). Dönüş: (komutlar, özet listesi)."""
    import ma3_canli as M
    K = dict(data.get("kinetik") or {})
    if K.get("nesneler") and not K.get("sira"):
        K = dict(K, sira=[str(i) for i in range(len(K["nesneler"]))])
    if not K.get("es") or not K.get("sira"):
        raise ValueError("kinetik kurulmadı: group ve kanallar seçilmeli")
    K["_bpm"] = float(data.get("bpm") or 120)
    kr = kurulum(K.get("sutun", 10), K.get("satir", 10), K.get("aralik", 0.5), K.get("alt", 6), K.get("nesne", "top"), K.get("ayna_r", 0.2), dizilim=K.get("dizilim", "kare"))
    vmax, amax = float(K.get("vmax") or 0.8) * hiz_orani(K), float(K.get("amax") or 0.5)
    if not K.get("sinir"):  # sedat 5.12: şimdilik hız sınırı kapalı (release'te açılacak): geçişler tempoda yazılır
        vmax, amax = 1e6, 1e6
    K["es"] = {a: r for a, r in K["es"].items() if r != "kontrol"}  # kontrol (enable) kanalı asla gönderilmez
    adlar = list(K["es"].keys())
    bolumler = [b for b in data.get("bolumler") or [] if (K.get("bolum") or {}).get(b.get("ad"))]
    ad = M._ad_temiz("Kinetik " + str(data.get("parca") or ""))[:40]
    out, ozet, olay, cueler = [], [], [], []
    vur = 60.0 / K["_bpm"]
    once = None  # ilk bölüm: toplar tavanda (0) kabul edilir, oradan iniş de motor sınırına göre yavaşlatılır
    for i, b in enumerate(bolumler, 1):
        s = K["bolum"][b["ad"]]
        hareket = s.get("hareket") not in (None, "yok") or _isik_oynar(s)
        tur = vur * float(s.get("tempo") or 1)
        R = s.get("resim") if s.get("sekil") == "resim" else None
        video = bool(R and len(R.get("kareler") or []) > 1)
        # faz sayısı: video = kare sayısı (fps'le), kaydır / döndür 8 adım, öteki hareketler 4 (çeyrek tur)
        if video:
            N = len(R["kareler"])
            adim = 1.0 / max(0.25, float(R.get("fps") or 2))
        elif hareket:
            N = 4 if s.get("hareket") in ("kanat", "dalga", "don", "nefes", "step") and not _isik_oynar(s) else 8
            adim = tur / N
        else:
            N, adim = 1, 0.0
        fazlar = [n * adim for n in range(N)] if (video or hareket) else [0.0]
        giris = _degerler(K, s, 0.0, b.get("renk"))
        winch_giris = [w for _, _, ws in giris for w in ws]
        gecis = float(s.get("gecis") or 0)
        tmin = gecis_suresi(once if once is not None else [0.0] * len(winch_giris), winch_giris, kr, vmax, amax)
        if tmin > gecis + 1e-6:
            ozet.append(f"⚠ {b['ad']}: geçiş {gecis:.1f} sn yerine {tmin:.1f} sn (motor sınırı)")
            gecis = tmin
        once = winch_giris
        B = i * 100  # bölüm i: B+1 giriş, B+2.. fazlar (video en çok 48 kare)
        cue_list = [(B + 1, giris, round(gecis, 2), f"{b['ad']} giriş", [])]
        renk_ad = [a for a, r in K["es"].items() if r in ("r", "g", "b", "dimmer")] if s.get("hareket") == "step" else []
        if video or hareket:
            dl = [_degerler(K, s, t, b.get("renk")) for t in fazlar]
            en_yavas = max(gecis_suresi([w for _, _, ws in dl[n] for w in ws], [w for _, _, ws in dl[(n + 1) % N] for w in ws], kr, vmax, amax) for n in range(N))
            if en_yavas > adim + 1e-6:  # motor yetişmiyor: adım uzar (winch, renk, dimmer aynı fade'le birlikte gider)
                yeni = math.ceil(en_yavas * 100) / 100
                ozet.append(f"⚠ {b['ad']}: " + (f"video {1 / adim:.1f} yerine {1 / yeni:.1f} fps oynar (motor sınırı)" if video
                                                 else f"hareket yavaşladı: bir tur {adim * N:.1f} yerine {yeni * N:.1f} sn (motor sınırı)"))
                adim = yeni
            for n, d in enumerate(dl):
                cue_list.append((B + 2 + n, d, round(max(adim, 0.0), 3), f"{b['ad']} {n + 1}", renk_ad))
            t = float(b["bas"]) + gecis
            n = 1  # giriş fazı 0'a eşit: sıradaki faz 1'den başlar
            while t + adim <= float(b["bit"]) + 1e-6:
                olay.append((round(t, 3), "Goto", B + 2 + n % N))
                t += adim
                n += 1
        olay.append((round(float(b["bas"]), 3), "Goto", B + 1))
        cueler += cue_list
    olay.sort()
    if not cueler:
        raise ValueError("hiçbir bölüme kinetik şekil verilmemiş")
    # sequence: adıyla bulunur ya da seq_no'dan ilk boş numaraya kurulur (cue'lar boş açılır, sonra programmer'dan /o ile dolar)
    out.append("ClearAll")
    out.append(M._seq_kur(seq_no, ad, [c[0] for c in cueler]))
    for no, deg, fade, cad, aninda in cueler:
        out.append("ClearAll")
        out += _deger_komutlari(adlar, deg, sinir, aninda)
        out.append(M._lua(M._K_TANIM + M._QA + f"local q=QA('{ad}') if q then Cmd('Store '..q:ToAddr()..' Cue {no} /o /nc') "
                          f"Cmd('Label '..q:ToAddr()..' Cue {no} \\034{M._ad_temiz(cad)}\\034') Cmd(q:ToAddr()..' Cue {no} CueInFade {fade:.2f}') end"))
    out.append("ClearAll")
    tr = M._ad_temiz("Kinetik")
    out.extend(M._tc_sil(tc, tr, len(olay), ad))
    j = 0
    while j < len(olay):
        n = min(60, len(olay) - j)
        while n > 1 and len(M._tc_ekle(tc, tr, olay[j:j + n])) > sinir:
            n -= max(1, n // 5)
        out.append(M._tc_ekle(tc, tr, olay[j:j + n]))
        j += n
    ozet.insert(0, f"{ad}: {len(cueler)} cue, {len(olay)} olay, {len(K['sira'])} fikstür")
    return out, ozet


def _deger_komutlari(adlar, deg, sinir=1400, aninda=()):
    """Programmer'a değerler: fikstür başına {fid, değerler..}, MA3 satır sınırına göre parçalı Lua.
    aninda: bu attribute'lar cue'da fade 0 ile saklanır (step: ışık adımın başında yanar / söner, winch kayar)."""
    import ma3_canli as M
    al = ",".join("'" + a.replace("'", "") + "'" for a in adlar)
    satir = ["{'" + str(fid).replace("'", "") + "'," + ",".join("'n'" if x is None else str(x) for x in v) + "}" for fid, v, _ in deg]
    an = ",".join("'" + a.replace("'", "") + "'" for a in aninda)
    bas = (f"local Z={{{an}}} " if aninda else "") + f"local A={{{al}}} for _,x in ipairs({{"
    son = ("}) do Cmd('Fixture '..x[1]) for i=1,#A do if x[i+1]~='n' then Cmd('Attribute \\034'..A[i]..'\\034 At '..x[i+1]) end end "
           + ("for i=1,#Z do Cmd('Attribute \\034'..Z[i]..'\\034 At Fade 0') end " if aninda else "") + "Cmd('ClearSelection') end")
    out, j = [], 0
    while j < len(satir):
        n = len(satir) - j
        while n > 1 and len(bas + ",".join(satir[j:j + n]) + son) > sinir:
            n -= max(1, n // 5)
        out.append(M._lua(bas + ",".join(satir[j:j + n]) + son))
        j += n
    return out


def preset_komutlari(K, s, no=101, ad="", havuz=21):
    """Bir kinetik ayarın durağan hali (hareketin başı) All preset'e (21.no'dan ilk boş numara; üstüne yazılmaz).
    Kontrol / enable kanalı yazılmaz."""
    import ma3_canli as M
    K = dict(K)
    if K.get("nesneler") and not K.get("sira"):
        K = dict(K, sira=[str(i) for i in range(len(K["nesneler"]))])
    if not K.get("es") or not K.get("sira"):
        raise ValueError("kinetik kurulmadı: group ve kanallar seçilmeli")
    K["es"] = {a: r for a, r in K["es"].items() if r != "kontrol"}
    K.setdefault("_bpm", 120)
    deg = _degerler(K, s, 0.0)
    a = M._ad_temiz(ad or "Kinetik")[:30]
    out = ["ClearAll"] + _deger_komutlari(list(K["es"].keys()), deg)
    out.append(M._lua(f"local n={int(no)} local p=DataPool().PresetPools[{int(havuz)}] while p[n] do n=n+1 end "
                      f"Cmd('Store Preset {int(havuz)}.'..n..' /nc') Cmd('Label Preset {int(havuz)}.'..n..' \\034{a}\\034') "
                      f"Printf('MuzikAnaliz: kinetik preset {int(havuz)}.'..n..' {a}')"))
    out.append("ClearAll")
    return out


YAZ_GRUP = {"yukseklik": "Yükseklik", "hiz": "Hız", "renk": "Renk", "dimmer": "Dimmer"}


def yaz_grubu(rol):
    """Kanal rolü -> Live'da seçilebilen grup (yükseklik / hız / renk / dimmer)."""
    r = str(rol or "")
    if r.startswith("winch"):
        return "yukseklik"
    if r == "hiz":
        return "hiz"
    if r in ("r", "g", "b", "w", "a", "uv") or r.startswith("renk"):
        return "renk"
    if r == "dimmer":
        return "dimmer"
    return r


def hiz_orani(K, yaz=None):
    """Motorun gerçek hızı = vmax (hız kanalı %100) × hız kanalına yazılan % (hız kanalı eşli ve yazılıyorsa)."""
    es = K.get("es") or {}
    if "hiz" not in es.values() or (yaz is not None and "hiz" not in yaz):
        return 1.0
    return max(0.01, min(100.0, float(K.get("hiz_deger", 30)))) / 100.0


def programmer_komutlari(K, s, sinir=1400, yaz=None, temiz=False):
    """Live: seçili bölümün şekli / hareketi MA3 programmer'ına phaser olarak (timecode ve sequence YOK).
    Hareket N adım (kanat / dalga / dön / nefes / step 4, kaydır / döndür 8, video her kare); her adımda fikstür başına
    değerler, adımlar arası Transition 100 (step hareketinde 0). Hız Speed Hz: bir tur = BPM'e göre tempo.
    Kullanıcı beğenince MA3'te istediği yere Store eder. Kontrol / enable kanalı yazılmaz. Dönüş: (komutlar, özet).
    yaz: yalnız bu gruplar yazılır (yukseklik / hiz / renk / dimmer); öbürleri programmer'da olduğu gibi kalır
    (ör. dimmer'ı presetten açtın, kinetik yalnız yüksekliği oynatır). ClearAll yok (temiz=True hariç); adım sayısı hep
    aynı (8, video kare sayısı) ki önceki hareketin fazla adımları programmer'da kalmasın."""
    import ma3_canli as M
    K = dict(K)
    if K.get("nesneler") and not K.get("sira"):
        K = dict(K, sira=[str(i) for i in range(len(K["nesneler"]))])
    if not K.get("es") or not K.get("sira"):
        raise ValueError("kinetik kurulmadı: group ve kanallar seçilmeli")
    K["es"] = {a: r for a, r in K["es"].items() if r != "kontrol"}
    K.setdefault("_bpm", 120)
    adlar = list(K["es"].keys())
    kr = kurulum(K.get("sutun", 10), K.get("satir", 10), K.get("aralik", 0.5), K.get("alt", 6), K.get("nesne", "top"), K.get("ayna_r", 0.2), dizilim=K.get("dizilim", "kare"))
    vmax, amax = float(K.get("vmax") or 0.8) * hiz_orani(K, yaz), float(K.get("amax") or 0.5)
    if not K.get("sinir"):  # sedat 5.12: şimdilik hız sınırı kapalı (release'te açılacak): geçişler tempoda yazılır
        vmax, amax = 1e6, 1e6
    hareket = s.get("hareket") not in (None, "yok") or _isik_oynar(s)
    R = s.get("resim") if s.get("sekil") == "resim" else None
    video = bool(R and len(R.get("kareler") or []) > 1)
    tur = 60.0 / float(K["_bpm"]) * float(s.get("tempo") or 1)
    tekrar = 1
    if video:
        N, adim = min(48, len(R["kareler"])), 1.0 / max(0.25, float(R.get("fps") or 2))
    elif hareket:
        N = 4 if s.get("hareket") == "step" else 8  # 4 adımda dalga baklava gibi köşeli kalıyordu; 8 adım önizlemeye yakın
        adim = tur / N
        tekrar = 8 // N
    else:
        N, adim, tekrar = 1, tur, 8  # durağan da 8 aynı adım: önceki hareketin adımları kalıp oynamasın
    ozet = []
    dl = [_degerler(K, s, n * adim) for n in range(N)]
    secili = [g for g in (yaz or YAZ_GRUP) if g in YAZ_GRUP]
    I = s.get("isik") or {}
    dpr = I.get("dim_pr") if I.get("dimmer") == "preset" else None  # sedat 5.12: dimmer preset'ten gelir, exe dimmer yazmaz
    if dpr and dpr.get("no"):
        secili = [g for g in secili if g != "dimmer"]
    ix = [i for i, a in enumerate(adlar) if yaz_grubu(K["es"][a]) in secili]
    if not ix:
        raise ValueError("yazılacak bir şey seçilmedi (Yükseklik, Hız, Renk, Dimmer)")
    adlar = [adlar[i] for i in ix]
    dl = [[(fid, [v[i] for i in ix], ws) for fid, v, ws in d] for d in dl]
    if N > 1:
        en_yavas = max(gecis_suresi([w for _, _, ws in dl[n] for w in ws], [w for _, _, ws in dl[(n + 1) % N] for w in ws], kr, vmax, amax) for n in range(N))
        if en_yavas > adim + 1e-6:
            ozet.append(f"⚠ motor sınırı: bir tur {adim * N:.1f} yerine {en_yavas * N:.1f} sn")
            adim = en_yavas
    dl, N = dl * tekrar, N * tekrar
    grup = str(K.get("grup") or "").strip()
    sec = f"Group {grup}" if grup.replace(".", "").isdigit() else None
    if not sec:  # group yoksa fikstürler tek tek
        fl = [f for o in K["nesneler"] for f in (o.get("motor") or []) + (o.get("isik") or [])] if K.get("nesneler") else K["sira"]
        sec = "Fixture " + " + ".join(str(f) for f in fl)
    out = ["ClearAll"] if temiz else ["ClearSelection"]
    gecis = 0 if s.get("hareket") == "step" else 100
    for n, d in enumerate(dl, 1):
        if N > 1:
            out.append(f"Step {n}")
        out += _deger_komutlari(adlar, d, sinir)
        if N > 1:
            out += [sec] + [f'Attribute "{a}" At Transition {gecis}' for a in adlar if K["es"][a] != "hiz"] + ["ClearSelection"]
    if N > 1:
        hz = 1.0 / max(0.05, adim * N)
        out += [sec] + [f'Attribute "{a}" At Speed Hz {hz:.3f}' for a in adlar if K["es"][a] != "hiz"] + ["Step 1"]
        ne = ", ".join(YAZ_GRUP[g] for g in YAZ_GRUP if g in secili)
        ozet.insert(0, (f"programmer'da {N} adımlı phaser, bir tur {adim * N / tekrar:.2f} sn" if hareket or video else "programmer'da durağan şekil")
                    + f" · yazılan: {ne}")
    else:
        out.append(sec)
        ozet.insert(0, "programmer'da durağan şekil")
    if dpr and dpr.get("no"):
        out += [sec, f"At Preset {int(dpr.get('havuz') or 21)}.{int(dpr['no'])}", "ClearSelection"]
        ozet.append(f"dimmer preset {int(dpr.get('havuz') or 21)}.{int(dpr['no'])}'ten")
    ozet.append("beğenince MA3'te istediğin yere Store et")
    return out, ozet
