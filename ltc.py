"""SMPTE LTC (Linear Timecode) ses sinyali üretimi ve test için çözümü.

Canlı modda müzik bir kanaldan (PA mikserine), LTC başka bir kanaldan (grandMA3'ün LTC girişine) çalınır.
Kare başına 80 bit, biphase mark kodlama: her bit hücresinin başında geçiş, '1' bitinde hücre ortasında ikinci geçiş.
Desteklenen kare hızları: 24, 25, 30 (drop-frame yok).
"""
import numpy as np

SYNC = [0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1]


def _bcd(v, n):
    return [(v >> i) & 1 for i in range(n)]


def kare_bitleri(h, m, s, f, fps=25):
    b = [0] * 80
    b[0:4] = _bcd(f % 10, 4)
    b[8:10] = _bcd(f // 10, 2)
    b[16:20] = _bcd(s % 10, 4)
    b[24:27] = _bcd(s // 10, 3)
    b[32:36] = _bcd(m % 10, 4)
    b[40:43] = _bcd(m // 10, 3)
    b[48:52] = _bcd(h % 10, 4)
    b[56:58] = _bcd(h // 10, 2)
    b[64:80] = SYNC
    # polarite düzeltme biti: karedeki 0 sayısı çift olsun (her kare aynı seviyeden başlar)
    pb = 59 if fps == 25 else 27
    b[pb] = 0
    if (80 - sum(b)) % 2:
        b[pb] = 1
    return b


def tc_str(sn, fps=25):
    k = int(round(sn * fps))
    f = k % fps
    s = (k // fps) % 60
    m = (k // (fps * 60)) % 60
    h = (k // (fps * 3600)) % 24
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def uret(baslangic_sn, sure_sn, fps=25, sr=48000, genlik=0.5):
    """baslangic_sn: ilk karenin timecode'u (saniye, ör. 3600 = 01:00:00:00). Dönüş: float32 mono sinyal."""
    n_kare = int(np.ceil(sure_sn * fps))
    k0 = int(round(baslangic_sn * fps))
    hucre = sr / (fps * 80.0)  # bir bit hücresi kaç örnek
    yarim = []
    for k in range(k0, k0 + n_kare):
        f = k % fps
        s = (k // fps) % 60
        m = (k // (fps * 60)) % 60
        h = (k // (fps * 3600)) % 24
        for bit in kare_bitleri(h, m, s, f, fps):
            yarim += [1, 1] if bit else [1, 0]  # 1 = o yarım hücrenin başında geçiş var
    yarim = np.array(yarim, dtype=np.int8)
    seviye = np.cumsum(yarim) % 2  # her geçişte seviye değişir
    # yarım hücreleri örneklere yay
    idx = (np.arange(int(n_kare * 80 * hucre)) / (hucre / 2)).astype(np.int64)
    idx = np.minimum(idx, len(seviye) - 1)
    x = seviye[idx].astype(np.float32) * 2 - 1
    # SMPTE yükselme süresi ~25 µs: kısa yumuşatma (keskin kenar hoparlöre/kabloya zarar vermesin)
    w = max(1, int(sr * 25e-6))
    if w > 1:
        x = np.convolve(x, np.ones(w, dtype=np.float32) / w, mode="same")
    return (x * genlik).astype(np.float32)


def coz(x, sr=48000, fps=25):
    """Test için: sinyalden timecode listesi çıkarır."""
    sgn = x > 0
    gec = np.flatnonzero(sgn[1:] != sgn[:-1]) + 1
    hucre = sr / (fps * 80.0)
    bits, i = [], 0
    while i < len(gec) - 1:
        d = gec[i + 1] - gec[i]
        if d < hucre * 0.75:  # yarım hücre: '1' (iki yarım)
            bits.append(1)
            i += 2
        else:
            bits.append(0)
            i += 1
    out = []
    for j in range(len(bits) - 79):
        if bits[j + 64:j + 80] == SYNC:
            b = bits[j:j + 80]
            v = lambda a, n: sum(b[a + q] << q for q in range(n))
            out.append(f"{v(56, 2)}{v(48, 4)}:{v(40, 3)}{v(32, 4)}:{v(24, 3)}{v(16, 4)}:{v(8, 2)}{v(0, 4)}")
    return out


_KARE_ONBELLEK = {}


def _kare_seviye(k, fps):
    """k. karenin (gün içindeki kare sırası) 160 yarım hücrelik seviye dizisi. Kare başına geçiş sayısı çift
    (polarite biti), bu yüzden her kare aynı seviyeden başlar ve tek başına üretilebilir."""
    anahtar = (k, fps)
    v = _KARE_ONBELLEK.get(anahtar)
    if v is None:
        if len(_KARE_ONBELLEK) > 4000:
            _KARE_ONBELLEK.clear()
        kk = k % (fps * 86400)
        f, s, m, h = kk % fps, (kk // fps) % 60, (kk // (fps * 60)) % 60, (kk // (fps * 3600)) % 24
        yarim = []
        for bit in kare_bitleri(h, m, s, f, fps):
            yarim += [1, 1] if bit else [1, 0]
        v = (np.cumsum(np.array(yarim, dtype=np.int8)) % 2).astype(np.float32) * 2 - 1
        _KARE_ONBELLEK[anahtar] = v
    return v


def blok(kare0, ornek0, n, sr, fps=25):
    """Gerçek zamanlı üretim: timecode'u kare0 (kare sayısı) olan ana göre ornek0. örnekten başlayan n örnek.
    ornek0 negatif olabilir (ön sarma). Tam sayı aritmetiği: uzun çalmada kayma olmaz, her yerden başlatılabilir."""
    i = np.arange(ornek0, ornek0 + n, dtype=np.int64)
    g = kare0 * 160 + (i * (fps * 160)) // sr  # gün içindeki yarım hücre sırası
    kare = g // 160
    ic = g % 160
    out = np.empty(n, dtype=np.float32)
    for k in np.unique(kare):
        m = kare == k
        out[m] = _kare_seviye(int(k), fps)[ic[m]]
    return out


class Okuyucu:
    """Akan sesten LTC çözer (dış senkron). besle(x, t_son): x mono blok, t_son bloğun son örneğinin
    zamanı (time.monotonic). Her çözülen karede self.son = (tc_saniye, o anın monotonic zamanı, fps)."""

    def __init__(self, sr):
        self.sr = sr
        self.durum = 0
        self.son_gecis = None
        self.n = 0
        self.hucre = sr / (27 * 80.0)
        self.yarim = None
        self.bits = []
        self.tepe = 0.0
        self.max_kare = 0
        self.son = None
        self.onceki = None
        self.kilit = 0

    def besle(self, x, t_son):
        x = np.asarray(x, dtype=np.float32)
        L = len(x)
        if L == 0:
            return
        self.tepe = max(self.tepe * 0.95, float(np.abs(x).max()))
        th = max(1e-3, self.tepe * 0.2)
        v = np.where(x > th, 1, np.where(x < -th, 0, -1)).astype(np.int8)
        v = np.concatenate([[self.durum], v])
        idx = np.where(v >= 0, np.arange(len(v)), 0)
        np.maximum.accumulate(idx, out=idx)
        s = v[idx]
        gec = np.flatnonzero(s[1:] != s[:-1])  # bloğun içindeki geçiş örnekleri
        self.durum = int(s[-1])
        for p in gec:
            mutlak = self.n + int(p)
            if self.son_gecis is None:
                self.son_gecis = mutlak
                continue
            d = mutlak - self.son_gecis
            self.son_gecis = mutlak
            h = self.hucre
            if d < h * 0.3 or d > h * 1.6:
                self.yarim = None
                self.bits = []
                continue
            if d > h * 0.75:
                self.yarim = None
                self.hucre += (d - h) * 0.05
                self._bit(0, t_son - (L - p) / self.sr)
            elif self.yarim is None:
                self.yarim = d
            else:
                self.hucre += (d + self.yarim - h) * 0.05
                self.yarim = None
                self._bit(1, t_son - (L - p) / self.sr)
        self.n += L

    def _bit(self, b, t):
        self.bits.append(b)
        if len(self.bits) > 80:
            del self.bits[0]
        if len(self.bits) < 80 or self.bits[64:80] != SYNC:
            return
        bb = self.bits
        v = lambda a, n: sum(bb[a + q] << q for q in range(n))
        f = v(8, 2) * 10 + v(0, 4)
        s = v(24, 3) * 10 + v(16, 4)
        m = v(40, 3) * 10 + v(32, 4)
        h = v(56, 2) * 10 + v(48, 4)
        if f > 29 or s > 59 or m > 59 or h > 23:
            return
        self.max_kare = max(self.max_kare, f)
        tahmin = self.sr / (80.0 * self.hucre)
        fps = min((24, 25, 30), key=lambda q: abs(q - tahmin))
        if self.max_kare >= 25:
            fps = 30
        elif self.max_kare == 24:
            fps = max(fps, 25)
        tc = h * 3600 + m * 60 + s + (f + 1) / fps  # kare bitti: şu an bir sonraki karenin başı
        # iki ardışık kare tutarlıysa kilitlen (gürültüde yanlış okuma atlanır)
        if self.onceki is not None and abs((tc - self.onceki[0]) - (t - self.onceki[1])) < 1.5 / fps:
            self.kilit = min(self.kilit + 1, 10)
        else:
            self.kilit = 0
        self.onceki = (tc, t)
        if self.kilit >= 1:
            self.son = (tc, t, fps)
        self.bits = []


if __name__ == "__main__":
    sig = uret(3600 + 59.8, 1.0, fps=25)
    print(coz(sig)[:8])
