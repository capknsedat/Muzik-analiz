"""Doğruluğu bilinen sentetik bir test parçası üretir (128 BPM, 4/4).

Yapı (ölçü numaraları 1'den başlar):
  1-16  intro      kick + off-beat hat
 17-32  groove     + bas + clap (2 ve 4)
 33-48  breakdown  kick yok, pad + lead
 49-56  build-up   hızlanan snare roll + riser, son yarım ölçü boşluk
 57-72  drop       kick + bas + clap + hat + lead
 73-88  outro      kick + hat
Başta 0.5 sn sessizlik var (downbeat fazını test etmek için).
"""
import sys
import numpy as np
import soundfile as sf

SR = 22050
BPM = 128
BEAT = 60 / BPM
BAR = 4 * BEAT
OFFSET = 0.5
N_BARS = 88
rng = np.random.default_rng(0)

out = np.zeros(int(SR * (OFFSET + N_BARS * BAR + 1)))


def add(sig, t):
    i = int(t * SR)
    j = min(len(out), i + len(sig))
    out[i:j] += sig[: j - i]


def kick():
    t = np.arange(int(0.35 * SR)) / SR
    f = 50 + 120 * np.exp(-t * 30)
    return 0.9 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8)


def hat(open_=False):
    n = int((0.18 if open_ else 0.05) * SR)
    x = rng.standard_normal(n)
    x = np.diff(np.diff(x, prepend=0), prepend=0)  # kaba yüksek geçiren
    return 0.12 * x * np.exp(-np.arange(n) / SR * (15 if open_ else 60))


def clap(gain=0.35):
    n = int(0.2 * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)
    body = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30)
    return gain * (0.6 * x * np.exp(-t * 25) + 0.5 * body)


def tone(freq, dur, kind="saw", gain=0.2):
    t = np.arange(int(dur * SR)) / SR
    if kind == "saw":
        x = 2 * ((t * freq) % 1) - 1
    else:
        x = np.sin(2 * np.pi * freq * t)
    env = np.minimum(1, t / 0.01) * np.minimum(1, (dur - t) / 0.02)
    return gain * x * env


def midi(n):
    return 440 * 2 ** ((n - 69) / 12)


bass_notes = [33, 33, 36, 31]  # A1 A1 C2 G1 (ölçü başına)
chords = [[57, 60, 64], [57, 60, 64], [60, 64, 67], [55, 59, 62]]
lead_pat = [69, 72, 76, 74, 72, 69, 67, 69]


def bar_start(b):  # b: 1 tabanlı
    return OFFSET + (b - 1) * BAR


for b in range(1, N_BARS + 1):
    t0 = bar_start(b)
    sec = ("intro" if b <= 16 else "groove" if b <= 32 else "breakdown" if b <= 48
           else "build" if b <= 56 else "drop" if b <= 72 else "outro")
    h = (b - 1) % 4
    if sec in ("intro", "groove", "drop", "outro"):
        for k in range(4):
            add(kick(), t0 + k * BEAT)
            add(hat(open_=True), t0 + k * BEAT + BEAT / 2)
    if sec in ("groove", "drop"):
        add(clap(), t0 + BEAT)
        add(clap(), t0 + 3 * BEAT)
        for k in range(4):  # off-beat bas
            add(tone(midi(bass_notes[h]), BEAT / 2 * 0.9, "sine", 0.45), t0 + k * BEAT + BEAT / 2)
    if sec == "drop":
        for k in range(16):
            add(hat(), t0 + k * BEAT / 4)
    if sec in ("breakdown", "drop"):
        for n in chords[h]:
            add(tone(midi(n), BAR, "saw", 0.04), t0)
        for k, n in enumerate(lead_pat):
            add(tone(midi(n + 12), BEAT / 2 * 0.9, "saw", 0.07), t0 + k * BEAT / 2)
    if sec == "build":
        pos = b - 49  # 0..7
        div = 4 if pos < 2 else 8 if pos < 4 else 16 if pos < 7 else 32
        last = 1.0 if pos < 7 else 0.5  # son yarım ölçü boşluk
        for k in range(int(div * last)):
            add(clap(0.15 + 0.25 * (pos + k / div) / 8), t0 + k * BAR / div)
        n = int((BAR * last) * SR)
        noise = rng.standard_normal(n)
        noise = np.diff(noise, prepend=0)
        g = np.linspace(pos / 8, (pos + last) / 8, n) ** 2
        add(0.15 * noise * g, t0)
        for n_ in chords[h]:
            add(tone(midi(n_), BAR * last, "saw", 0.03), t0)

out /= np.max(np.abs(out)) * 1.1
path = sys.argv[1] if len(sys.argv) > 1 else "test_parca.wav"
sf.write(path, out, SR)
print("yazıldı:", path, f"{len(out)/SR:.1f} sn")
