"""Ses dosyası okuma: mp3, wav, flac, ogg, m4a/aac, aiff ve video (mp4, mov, mkv) içindeki ses.
Önce librosa (soundfile / audioread) denenir; olmazsa PyAV (içinde ffmpeg kütüphaneleri var) ile çözülür.
grandMA3 ve Reaper için mp3 / wav dışındaki girişler aynı klasöre wav olarak çıkarılır.
"""
import os

import numpy as np

DOGRUDAN = (".mp3", ".wav")  # MA3 ses havuzu ve Reaper bunları doğrudan alır


def _av_oku(path, sr):
    import av
    parcalar = []
    with av.open(path) as c:
        st = next(s for s in c.streams if s.type == "audio")
        rs = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
        for fr in c.decode(st):
            for f2 in rs.resample(fr):
                parcalar.append(f2.to_ndarray())
        for f2 in rs.resample(None):
            parcalar.append(f2.to_ndarray())
    if not parcalar:
        raise ValueError("dosyada ses yok")
    return np.concatenate(parcalar, axis=1).astype(np.float32)


def oku(path, sr, mono=False):
    """(kanal, örnek) float32; mono=True ise (örnek,)"""
    ext = os.path.splitext(path)[1].lower()
    y = None
    if ext in (".mp3", ".wav", ".flac", ".ogg", ".aif", ".aiff"):
        try:
            import librosa
            y, _ = librosa.load(path, sr=sr, mono=False)
        except Exception:
            y = None
    if y is None:
        y = _av_oku(path, sr)
    if y.ndim == 1:
        y = np.stack([y, y])
    return y.mean(0) if mono else y


def konsol_icin(path, outdir, sr=44100):
    """MA3 / Reaper'ın alacağı dosya: mp3 ve wav aynen kalır, diğerleri outdir'e 16 bit wav olarak yazılır."""
    if os.path.splitext(path)[1].lower() in DOGRUDAN:
        return path
    import soundfile as sf
    y = oku(path, sr)
    hedef = os.path.join(outdir, os.path.splitext(os.path.basename(path))[0] + ".wav")
    sf.write(hedef, y.T, sr, subtype="PCM_16")
    return hedef
