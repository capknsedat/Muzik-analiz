"""Doğruluğu bilinen 1 dakikalık test şarkıları üretir (44.1 kHz stereo WAV + MP3 + cevap anahtarı JSON).

Her şarkıda 8-10 enstrüman var ve hangisinin nerede çaldığı, her davul vuruşunun zamanı, riff'lerin hangi
ölçülerde tekrar ettiği bilinir. Exe'nin çıktısı bu anahtarla karşılaştırılır (ornek_karsilastir.py).

    python ornek_uret.py <çıktı klasörü>
"""
import json
import os
import sys

import numpy as np
import soundfile as sf

SR = 44100


class Sarki:
    def __init__(self, ad, bpm, n_bars, offset=0.5, seed=0):
        self.ad, self.bpm, self.n_bars, self.offset = ad, bpm, n_bars, offset
        self.beat = 60.0 / bpm
        self.bar = 4 * self.beat
        self.rng = np.random.default_rng(seed)
        self.sure = offset + n_bars * self.bar + 1.5
        self.L = np.zeros(int(SR * self.sure))
        self.R = np.zeros_like(self.L)
        self.anahtar = {"ad": ad, "bpm": bpm, "offset": offset, "olcu_suresi": self.bar, "bolumler": [],
                        "vuruslar": {}, "riffler": [], "enstrumanlar": {}}

    def t(self, bar, beat=0.0):  # bar 1 tabanlı
        return self.offset + (bar - 1) * self.bar + beat * self.beat

    def ekle(self, sig, t, pan=0.0, gain=1.0):
        i = int(t * SR)
        j = min(len(self.L), i + len(sig))
        if j <= i:
            return
        s = sig[: j - i] * gain
        self.L[i:j] += s * np.sqrt(0.5 * (1 - pan))
        self.R[i:j] += s * np.sqrt(0.5 * (1 + pan))

    def bolum(self, ad, b0, b1):
        self.anahtar["bolumler"].append({"etiket": ad, "ilk_olcu": b0, "son_olcu": b1,
                                         "bas": round(self.t(b0), 3), "bit": round(self.t(b1 + 1), 3)})

    def vurus(self, sinif, t):
        self.anahtar["vuruslar"].setdefault(sinif, []).append(round(t, 4))

    def enstruman(self, ad, b0, b1):
        self.anahtar["enstrumanlar"].setdefault(ad, []).append([b0, b1])

    def riff(self, kaynak, ad, b0, b1, uzunluk, notalar):
        self.anahtar["riffler"].append({"kaynak": kaynak, "ad": ad, "ilk_olcu": b0, "son_olcu": b1,
                                        "uzunluk": uzunluk, "notalar": notalar})

    def yaz(self, klasor):
        os.makedirs(klasor, exist_ok=True)
        y = np.stack([self.L, self.R], 1)
        y = y / (np.abs(y).max() + 1e-9) * 0.89
        p = os.path.join(klasor, self.ad)
        sf.write(p + ".wav", y, SR)
        try:
            sf.write(p + ".mp3", y, SR, format="MP3")
        except Exception:
            pass
        json.dump(self.anahtar, open(p + "_anahtar.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return p


# ---------------- sesler ----------------
def env(n, a=0.005, d=0.1, s=0.6, r=0.1, dur=None):
    t = np.arange(n) / SR
    dur = dur or n / SR
    e = np.where(t < a, t / a, np.where(t < a + d, 1 - (1 - s) * (t - a) / d, s))
    rel = np.clip((t - (dur - r)) / r, 0, 1)
    return e * (1 - rel)


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def lp(x, k):
    """basit tek kutuplu alçak geçiren (k: 0..1, küçük = koyu)"""
    from scipy.signal import lfilter
    return lfilter([k], [1, k - 1], x)


def kick(rng=None):
    t = np.arange(int(0.4 * SR)) / SR
    f = 48 + 140 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7) + 0.3 * np.exp(-t * 300) * np.sin(2 * np.pi * 3000 * t)


def snare(rng):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    return 0.55 * rng.standard_normal(n) * np.exp(-t * 18) + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)


def clap(rng):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    e = sum(np.exp(-np.clip(t - d, 0, None) * 60) * (t >= d) for d in (0, 0.011, 0.022)) + np.exp(-t * 14) * 0.5
    from scipy.signal import lfilter
    x = rng.standard_normal(n)
    x = lfilter([1, -0.9], [1], x)
    return 0.4 * x * e / 3


def hat(rng, acik=False):
    n = int((0.25 if acik else 0.05) * SR)
    t = np.arange(n) / SR
    from scipy.signal import lfilter
    x = lfilter([1, -1], [1], rng.standard_normal(n))
    return 0.18 * x * np.exp(-t * (12 if acik else 90))


def crash(rng):
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    from scipy.signal import lfilter
    return 0.2 * lfilter([1, -0.95], [1], rng.standard_normal(n)) * np.exp(-t * 2.2)


def saw(f, n, detune=0.0):
    t = np.arange(n) / SR
    x = 2 * ((t * f) % 1) - 1
    if detune:
        x = 0.5 * x + 0.5 * (2 * ((t * f * (1 + detune)) % 1) - 1)
    return x


def bas(m, dur):
    n = int(dur * SR)
    x = saw(hz(m), n) * 0.6 + np.sin(2 * np.pi * hz(m) * np.arange(n) / SR)
    return 0.5 * lp(x, 0.08) * env(n, 0.003, 0.08, 0.7, 0.03, dur)


def lead(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t))
    x = 2 * ((np.cumsum(f) / SR) % 1) - 1
    return 0.22 * lp(x, 0.35) * env(n, 0.01, 0.1, 0.7, 0.05, dur)


def pluck(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = saw(hz(m), n, 0.006)
    return 0.2 * lp(x, 0.25) * np.exp(-t * 9)


def piyano(m, dur):
    n = int(max(dur, 0.6) * SR)
    t = np.arange(n) / SR
    f = hz(m)
    x = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * (1 + 0.0004 * k * k) * t) for k in range(6))
    return 0.22 * x * np.exp(-t * 2.5) * env(n, 0.002, 0.05, 1, 0.08, n / SR)


def yayli(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m) * (1 + 0.006 * np.sin(2 * np.pi * 5 * t + m))
    x = sum(2 * ((np.cumsum(f * (1 + d)) / SR) % 1) - 1 for d in (-0.004, 0, 0.004)) / 3
    return 0.13 * lp(x, 0.12) * env(n, 0.25, 0.2, 0.9, 0.3, dur)


def pad(m, dur):
    n = int(dur * SR)
    x = sum(saw(hz(m + o), n, 0.01) for o in (0, 7, 12)) / 3
    return 0.08 * lp(x, 0.04) * env(n, 0.6, 0.3, 0.9, 0.6, dur)


def gitar(m, dur):
    """distorsiyonlu power chord"""
    n = int(dur * SR)
    x = saw(hz(m), n, 0.003) + saw(hz(m + 7), n, 0.003) + 0.5 * saw(hz(m + 12), n)
    return 0.16 * np.tanh(3 * lp(x, 0.2)) * env(n, 0.005, 0.1, 0.8, 0.05, dur)


def vokal(m, dur, sesli="a"):
    """formant süzgeçli testere + vibrato: insan sesine benzer"""
    from scipy.signal import lfilter
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m) * (1 + 0.012 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t / 0.3, 0, 1))
    x = 2 * ((np.cumsum(f) / SR) % 1) - 1
    F = {"a": (800, 1150, 2900), "o": (450, 800, 2830), "e": (400, 1700, 2600), "i": (270, 2140, 2950)}[sesli]
    y = 0
    for fc, g in zip(F, (1.0, 0.6, 0.3)):
        r = np.exp(-np.pi * 90 / SR)
        th = 2 * np.pi * fc / SR
        y = y + g * lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], x)
    return 0.5 * y * env(n, 0.04, 0.1, 0.85, 0.08, dur)


def riser(dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 200 * (8 ** (t / dur))
    return 0.12 * np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / dur) ** 2


# ---------------- şarkılar ----------------
def edm():
    s = Sarki("ornek1_edm_128", 128, 32, seed=1)
    r = s.rng
    s.bolum("intro", 1, 6); s.bolum("build-up", 7, 10); s.bolum("drop", 11, 18)
    s.bolum("breakdown", 19, 24); s.bolum("drop", 25, 32)
    akor = [57, 53, 48, 55]  # Am F C G
    bas_riff = [(0, 45), (0.75, 45), (1.5, 57), (2, 45), (2.75, 48), (3.5, 43)]  # 1 ölçü
    lead_riff = [(0, 69), (0.5, 72), (1, 76), (1.5, 74), (2, 72), (2.5, 69), (3, 67), (3.5, 69),
                 (4, 69), (4.5, 72), (5, 77), (5.5, 76), (6, 74), (7, 72)]  # 2 ölçü
    for b in range(1, 33):
        sec = "intro" if b <= 6 else "build" if b <= 10 else "drop" if b <= 18 else "break" if b <= 24 else "drop"
        ak = akor[(b - 1) % 4]
        if sec in ("intro", "break"):
            s.ekle(pad(ak, s.bar * 0.98), s.t(b), 0, 1)
        if sec == "intro" or sec == "drop":
            for k in range(4):
                s.ekle(hat(r), s.t(b, k + 0.5), 0.3); s.vurus("hat", s.t(b, k + 0.5))
        if sec == "drop":
            for k in range(4):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(clap(r), s.t(b, k), -0.1); s.vurus("clap", s.t(b, k))
            for be, m in bas_riff:
                s.ekle(bas(m, s.beat * 0.45), s.t(b, be))
            if (b - 11) % 2 == 0 or (b - 25) % 2 == 0:
                for be, m in lead_riff:
                    s.ekle(lead(m, s.beat * 0.45), s.t(b, be), 0.15)
            if b in (11, 25):
                s.ekle(crash(r), s.t(b), 0); s.vurus("crash", s.t(b))
        if sec == "build":
            n = {7: 4, 8: 8, 9: 8, 10: 16}[b]
            for k in range(n if b < 10 else 14):
                tt = s.t(b, k * 4 / n)
                s.ekle(snare(r) * (0.4 + 0.6 * (b - 7) / 3), tt); s.vurus("snare", tt)
            if b == 7:
                s.ekle(riser(4 * s.bar - s.beat), s.t(7))
            for k in range(8):
                s.ekle(pluck(ak + 12 + (0, 4, 7, 12)[k % 4], s.beat * 0.4), s.t(b, k / 2), -0.3)
        if sec == "break":
            for be, m in [(0, 69), (1, 72), (2, 76), (3, 72)]:
                s.ekle(piyano(m, s.beat), s.t(b, be), -0.2)
            s.ekle(yayli(ak - 12, s.bar), s.t(b), 0.2)
            if b >= 21:
                for i, (be, m, du) in enumerate([(0, 76, 1.5), (1.5, 74, 0.5), (2, 72, 2)]):
                    s.ekle(vokal(m - 12, du * s.beat * 0.95, "aoa"[i % 3]), s.t(b, be))
    for a, b0, b1 in [("kick", 11, 18), ("kick", 25, 32), ("clap", 11, 18), ("clap", 25, 32), ("hat", 1, 6),
                      ("hat", 11, 18), ("hat", 25, 32), ("bas", 11, 18), ("bas", 25, 32), ("synth lead", 11, 18),
                      ("synth lead", 25, 32), ("pad", 1, 6), ("pad", 19, 24), ("snare roll", 7, 10),
                      ("pluck arp", 7, 10), ("piyano", 19, 24), ("yaylı", 19, 24), ("vokal", 21, 24)]:
        s.enstruman(a, b0, b1)
    s.riff("bass", "Bas riff", 11, 32, 1, "A-A-A-A-C-G")
    s.riff("other", "Synth lead riff", 11, 32, 2, "A-C-E-D-C-A-G-A")
    s.riff("piano", "Piyano riff", 19, 24, 1, "A-C-E-C")
    s.riff("_kick", "Kick desen", 11, 32, 1, "4/4")
    return s


def pop():
    s = Sarki("ornek2_pop_100", 100, 25, seed=2)
    r = s.rng
    s.bolum("intro", 1, 4); s.bolum("verse", 5, 12); s.bolum("nakarat", 13, 20); s.bolum("outro", 21, 25)
    akor = [48, 55, 57, 53]  # C G Am F
    mel_verse = [(0, 64, 1), (1, 64, 0.5), (1.5, 65, 0.5), (2, 67, 1.5), (4, 67, 1), (5, 65, 1), (6, 64, 2)]
    mel_chor = [(0, 72, 1), (1, 71, 1), (2, 69, 1), (3, 67, 1), (4, 69, 1.5), (5.5, 67, 0.5), (6, 64, 2)]
    for b in range(1, 26):
        ak = akor[(b - 1) % 4]
        sec = "intro" if b <= 4 else "verse" if b <= 12 else "chorus" if b <= 20 else "outro"
        if sec in ("intro", "verse", "outro"):
            for k in range(8):  # piyano arpej
                s.ekle(piyano(ak + 12 + (0, 4, 7, 12, 7, 4, 0, 4)[k], s.beat * 0.5), s.t(b, k / 2), -0.25)
        if sec in ("verse", "chorus"):
            for k in (0, 2.5) if sec == "verse" else (0, 1.5, 2, 3.5):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r), s.t(b, k)); s.vurus("snare", s.t(b, k))
            for k in range(8):
                s.ekle(hat(r), s.t(b, k / 2), 0.35); s.vurus("hat", s.t(b, k / 2))
            for be, m in [(0, ak - 12), (1.5, ak - 12), (2, ak - 5), (3, ak - 12)]:
                s.ekle(bas(m, s.beat * 0.8), s.t(b, be))
        if sec == "verse" and (b - 5) % 2 == 0:
            for be, m, du in mel_verse:
                s.ekle(vokal(m, du * s.beat * 0.95, "aeo"[int(be) % 3]), s.t(b, be), 0.05)
        if sec == "chorus":
            s.ekle(gitar(ak - 12, s.bar * 0.97), s.t(b), 0.4)
            s.ekle(yayli(ak, s.bar), s.t(b), -0.4)
            if (b - 13) % 2 == 0:
                for be, m, du in mel_chor:
                    s.ekle(vokal(m, du * s.beat * 0.95, "oai"[int(be) % 3]), s.t(b, be))
            if b == 13:
                s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
        if sec == "outro" and b == 25:
            s.ekle(crash(r) * 0.6, s.t(b))
    for a, b0, b1 in [("piyano", 1, 12), ("piyano", 21, 25), ("kick", 5, 20), ("snare", 5, 20), ("hat", 5, 20),
                      ("bas", 5, 20), ("vokal", 5, 20), ("gitar", 13, 20), ("yaylı", 13, 20)]:
        s.enstruman(a, b0, b1)
    s.riff("piano", "Piyano arpej", 1, 12, 1, "C-E-G-C-G-E")
    s.riff("lead", "Vokal melodi (verse)", 5, 12, 2, "E-F-G-F-E")
    s.riff("lead", "Vokal melodi (nakarat)", 13, 20, 2, "C-B-A-G-A-G-E")
    s.riff("bass", "Bas riff", 5, 20, 1, "kök-kök-5-kök")
    return s


def hiphop():
    s = Sarki("ornek3_hiphop_90", 90, 22, seed=3)
    r = s.rng
    s.bolum("intro", 1, 2); s.bolum("verse", 3, 10); s.bolum("nakarat", 11, 18); s.bolum("outro", 19, 22)
    loop = [(0, 60), (0.5, 63), (1, 67), (2, 65), (2.5, 63), (3, 62)]  # Cm piyano döngüsü
    for b in range(1, 23):
        sec = "intro" if b <= 2 else "verse" if b <= 10 else "hook" if b <= 18 else "outro"
        for be, m in loop:
            s.ekle(piyano(m, s.beat * 0.6), s.t(b, be), -0.2, 0.9)
        if sec in ("verse", "hook"):
            for k in (0, 1.75, 2.5):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r), s.t(b, k)); s.vurus("snare", s.t(b, k))
            for k in range(8):
                acik = k == 7
                s.ekle(hat(r, acik), s.t(b, k / 2), 0.3); s.vurus("openhat" if acik else "hat", s.t(b, k / 2))
            for be, m in [(0, 36), (1.75, 36), (2.5, 39), (3.5, 34)]:
                s.ekle(bas(m, s.beat * 0.7), s.t(b, be))
        if sec == "verse":  # rap: kısa, tek perdeli heceler
            for k in range(14):
                s.ekle(vokal(50 + (k % 3), s.beat * 0.22, "aeio"[k % 4]), s.t(b, 0.25 + k * 0.27), 0, 0.8)
        if sec == "hook":
            s.ekle(yayli(48 + (0, 3, 7)[b % 3], s.bar), s.t(b), 0.3)
            for be, m in [(0, 72), (1, 75), (2, 74), (3, 70)]:
                s.ekle(lead(m, s.beat * 0.9), s.t(b, be), -0.1)
            for be, m, du in [(0, 67, 1), (1, 70, 1), (2, 72, 2)]:
                s.ekle(vokal(m - 12, du * s.beat * 0.95, "oao"[int(be) % 3]), s.t(b, be), 0.1, 0.8)
            for be in (0, 2):
                s.ekle(clap(r), s.t(b, be + 1), 0.1); s.vurus("clap", s.t(b, be + 1))
    for a, b0, b1 in [("piyano", 1, 22), ("kick", 3, 18), ("snare", 3, 18), ("hat", 3, 18), ("bas", 3, 18),
                      ("rap vokal", 3, 10), ("vokal (nakarat)", 11, 18), ("yaylı", 11, 18),
                      ("synth lead", 11, 18), ("clap", 11, 18)]:
        s.enstruman(a, b0, b1)
    s.riff("piano", "Piyano döngüsü", 1, 22, 1, "C-D#-G-F-D#-D")
    s.riff("bass", "Bas riff", 3, 18, 1, "C-C-D#-A#")
    s.riff("other", "Synth lead", 11, 18, 1, "C-D#-D-A#")
    s.riff("_kick", "Kick desen (boom bap)", 3, 18, 1, "1, 2.75, 3.5")
    return s


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "ornekler"
    for f in (edm, pop, hiphop):
        print(f().yaz(out))
