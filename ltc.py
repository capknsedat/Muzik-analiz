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


if __name__ == "__main__":
    sig = uret(3600 + 59.8, 1.0, fps=25)
    print(coz(sig)[:8])
