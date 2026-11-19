"""Davul / perküsyon vuruşu tespiti ve sınıflandırması (öğrenilmiş model).

Her 10 ms'lik kare için, çevresindeki ±birkaç karenin log-mel spektrumu ve
spektral artışları (flux) bir yapay sinir ağına (MLP) verilir; ağ her sınıf
için "bu karede bu vuruş başladı" olasılığını verir. Olasılık eğrilerindeki
tepeler vuruş olarak alınır.

Sınıflar: kick, snare (rim dahil), clap, hat (kapalı), openhat, shaker
(tambur dahil), cymbal (crash/ride), tom (konga/perc dahil).

Model egitim/egit.py ile gerçek kayıtlar (MDB Drums) + sentetik EDM
parçalarıyla eğitilir ve model/davul_mlp.joblib olarak kaydedilir.
"""
import os

import numpy as np
import librosa

SR = 44100
HOP = 441          # 10 ms
N_FFT = 2048
N_MELS = 64
FPS = SR / HOP
CLASSES = ["kick", "snare", "clap", "hat", "openhat", "shaker", "cymbal", "tom"]
CLASS_TR = {"kick": "kick", "snare": "snare/rim", "clap": "clap", "hat": "kapalı hi-hat",
            "openhat": "açık hi-hat", "shaker": "shaker/tambur", "cymbal": "crash/ride",
            "tom": "tom/perc"}
OFFS_L = [-2, -1, 0, 1, 2, 3, 5, 8, 12]
OFFS_D = [-1, 0, 1, 2]
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model", "davul_mlp.joblib")


def logmel(y):
    S = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP)) ** 2
    M = librosa.feature.melspectrogram(S=S, sr=SR, n_mels=N_MELS, fmin=25, fmax=18000)
    L = np.log10(M + 1e-10)
    L = L - np.percentile(L.max(axis=0), 99)  # parça seviyesine göre normalize
    return np.maximum(L, -8.0)


def _shift(A, o):
    """A[:, t+o] (kenarlar tekrarlanır)."""
    T = A.shape[1]
    idx = np.clip(np.arange(T) + o, 0, T - 1)
    return A[:, idx]


def features(y):
    """(kare sayısı, özellik) matrisi."""
    L = logmel(y)
    D = np.maximum(0, np.diff(L, axis=1, prepend=L[:, :1]))
    X = np.vstack([_shift(L, o) for o in OFFS_L] + [_shift(D, o) for o in OFFS_D])
    return X.T.astype(np.float32)


def labels(events, n_frames, widen=1):
    """events: [(zaman, sınıf, ...)] -> (n_frames, n_class) 0/1 hedef."""
    Y = np.zeros((n_frames, len(CLASSES)), dtype=np.uint8)
    for e in events:
        t, c = e[0], e[1]
        if c not in CLASSES:
            continue
        f = int(round(t * FPS))
        Y[max(0, f - widen):min(n_frames, f + widen + 1), CLASSES.index(c)] = 1
    return Y


def peaks(prob, thr, min_gap=3):
    """Olasılık eğrisinden vuruş kareleri (yerel maksimum ve eşik üstü)."""
    p = np.convolve(prob, [0.25, 0.5, 0.25], mode="same")
    is_max = (p >= np.roll(p, 1)) & (p >= np.roll(p, -1)) & (p >= thr)
    idx = np.flatnonzero(is_max)
    out = []
    for i in idx:
        if out and i - out[-1] < min_gap:
            if p[i] > p[out[-1]]:
                out[-1] = i
            continue
        out.append(i)
    return np.array(out, dtype=int), p


def load_model(path=MODEL_PATH):
    import joblib
    return joblib.load(path)


def detect(y, model=None, thresholds=None):
    """y: SR (44.1 kHz) mono ses. Dönüş: [(zaman, sınıf, güç 0-1)] ve olasılık matrisi."""
    model = model or load_model()
    X = features(y)
    P = model["clf"].predict_proba(model["scaler"].transform(X))
    thr = thresholds or model["thresholds"]
    events = []
    for ci, c in enumerate(CLASSES):
        pk, p = peaks(P[:, ci], thr[c])
        for i in pk:
            events.append((i / FPS, c, float(p[i])))
    events.sort()
    return events, P
