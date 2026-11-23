"""Davul vuruşlarının gerçek ses uzunluğu (decay).

Her vuruş için kendi frekans bandında ses zarfına bakılır: tepe noktasından DUSUS_DB kadar düşene
kadar geçen süre o vuruşun uzunluğudur. Bir sonraki aynı tür vuruştan önce kesilir.
MA3'e Temp/Flash olarak gidince cue tam bu süre basılı kalır."""
import numpy as np

SR = 22050
HOP = 256
DUSUS_DB = 12.0
EN_AZ, EN_COK = 0.03, 1.2
# sınıfa göre üst sınır: hi-hat kapalıyken kısa çalar, uzun görünürse arkadaki tiz ses (synth, zil) sayılmıştır
UST = {"kick": 0.6, "snare": 0.8, "clap": 0.6, "hat": 0.2, "shaker": 0.2, "openhat": 0.6}
# sınıf -> (alt Hz, üst Hz)
BANT = {"kick": (30, 160), "snare": (180, 5000), "clap": (800, 6000), "hat": (6000, 10500), "shaker": (5000, 10500)}


def _zarf(y, alt, ust):
    from scipy.signal import butter, sosfiltfilt
    ny = SR / 2
    sos = butter(4, [alt / ny, min(ust / ny, 0.99)], btype="band", output="sos")
    f = sosfiltfilt(sos, y)
    n = len(f) // HOP
    rms = np.sqrt(np.mean(f[: n * HOP].reshape(n, HOP) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def uzunluklar(ses_yolu, vuruslar, y=None):
    """vuruslar: {sinif: [t, ...]} -> {sinif: [uzunluk_sn, ...]} (aynı sırada)."""
    if y is None:
        import librosa
        y, _ = librosa.load(ses_yolu, sr=SR, mono=True)
    out = {}
    for c, ts in vuruslar.items():
        if not ts:
            out[c] = []
            continue
        alt, ust = BANT.get(c, BANT["snare"])
        env = _zarf(y, alt, ust)
        taban = np.percentile(env, 10)
        srt = sorted(ts)
        res = []
        for t in ts:
            i0 = int(t * SR / HOP)
            if i0 >= len(env):
                res.append(EN_AZ)
                continue
            w = env[i0: i0 + max(2, int(0.05 * SR / HOP))]
            pk = i0 + int(np.argmax(w))
            # yerel taban: çevredeki sürekli sesin seviyesi (pad, synth, zil); vuruş bunun üstüne çıktığı kadar sürer
            w0, w1 = max(0, i0 - int(0.6 * SR / HOP)), min(len(env), i0 + int(1.0 * SR / HOP))
            yerel = np.percentile(env[w0:w1], 25)
            esik = max(env[pk] - DUSUS_DB, yerel + 2, taban + 3)
            k = pk
            ust = UST.get(c, EN_COK)
            son = min(len(env) - 1, pk + int(ust * SR / HOP))
            while k < son and env[k] > esik:
                k += 1
            L = (k * HOP) / SR - t
            j = np.searchsorted(srt, t, side="right")
            if j < len(srt):
                L = min(L, srt[j] - t - 0.02)
            res.append(round(float(min(ust, max(EN_AZ, L))), 3))
        out[c] = res
    return out
