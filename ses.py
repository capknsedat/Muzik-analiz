"""Ses dosyası okuma: mp3, wav, flac, ogg, m4a/aac, aiff ve video (mp4, mov, mkv) içindeki ses.
Önce librosa (soundfile / audioread) denenir; olmazsa PyAV (içinde ffmpeg kütüphaneleri var) ile çözülür.
grandMA3 ve Reaper için mp3 / wav dışındaki girişler aynı klasöre wav olarak çıkarılır.
"""
import os

import numpy as np

DOGRUDAN = (".mp3", ".wav")  # MA3 ses havuzu ve Reaper bunları doğrudan alır


class Iptal(Exception):
    """Arka plan okuması yarıda bırakıldı (öncelikli bir iş geldi)."""


def _av_oku(path, sr, iptal=None):
    import av
    parcalar = []
    with av.open(path) as c:
        st = next((s for s in c.streams if s.type == "audio"), None)
        if st is None:  # sessiz video (setlistte görüntüsü oynasın): süresi kadar sessizlik
            sure = float(c.duration or 0) / 1e6
            if sure <= 0:
                raise ValueError("dosyada ses yok")
            return np.zeros((2, int(sure * sr)), dtype=np.float32)
        rs = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
        for i, fr in enumerate(c.decode(st)):
            if iptal is not None and i % 50 == 0 and iptal():
                raise Iptal()
            for f2 in rs.resample(fr):
                parcalar.append(f2.to_ndarray())
        for f2 in rs.resample(None):
            parcalar.append(f2.to_ndarray())
    if not parcalar:
        raise ValueError("dosyada ses yok")
    return np.concatenate(parcalar, axis=1).astype(np.float32)


def akis(path, sr):
    """Setlist için parça parça okuma: (tahmini örnek sayısı, üreteç). Üreteç (2, k) float32 parçalar verir.
    Süre bilinmiyorsa None döner (o zaman oku() kullanılır)."""
    import av
    c = av.open(path)
    try:
        st = next((s for s in c.streams if s.type == "audio"), None)
        if st is not None and st.duration and st.time_base:
            sure = float(st.duration * st.time_base)
        else:
            sure = float(c.duration or 0) / 1e6
        if sure <= 0:
            c.close()
            return None
    except Exception:
        c.close()
        raise
    tahmin = int(sure * sr)

    def uret():
        try:
            if st is None:  # sessiz video: süresi kadar sessizlik
                kalan = tahmin
                while kalan > 0:
                    k = min(kalan, sr * 10)
                    kalan -= k
                    yield np.zeros((2, k), dtype=np.float32)
                return
            rs = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
            biriken = []
            for fr in c.decode(st):
                for f2 in rs.resample(fr):
                    biriken.append(f2.to_ndarray())
                if len(biriken) >= 40:
                    yield np.concatenate(biriken, axis=1).astype(np.float32)
                    biriken = []
            for f2 in rs.resample(None):
                biriken.append(f2.to_ndarray())
            if biriken:
                yield np.concatenate(biriken, axis=1).astype(np.float32)
        finally:
            c.close()

    return tahmin, uret()


def oku(path, sr, mono=False, iptal=None):
    """(kanal, örnek) float32; mono=True ise (örnek,). iptal: arada sorulur, True dönerse Iptal fırlatılır (yalnız PyAV yolu)."""
    ext = os.path.splitext(path)[1].lower()
    y = None
    if iptal is not None:  # setlist: yarıda bırakılabilen PyAV yolu (librosa.load durdurulamıyor)
        try:
            y = _av_oku(path, sr, iptal)
        except Iptal:
            raise
        except Exception:
            y = None
    if y is None and ext in (".mp3", ".wav", ".flac", ".ogg", ".aif", ".aiff"):
        try:
            import librosa
            y, _ = librosa.load(path, sr=sr, mono=False)
        except Exception:
            y = None
    if y is None:
        y = _av_oku(path, sr, iptal)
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


def tepeler(outdir, yol):
    """Dalga için saniyede 100 tepe değeri; outdir/.onbellek/tepeler.json'a yazılır (düzenleyici ve PDF aynı veriyi kullanır).
    mp4 / mov gibi dosyalarda ses PyAV ile çıkarılır (oku)."""
    import json
    fp = os.path.join(outdir, ".onbellek", "tepeler.json")
    if os.path.isfile(fp):
        try:
            return json.load(open(fp, encoding="utf-8"))
        except (OSError, ValueError):
            pass
    sr = 22050
    y = oku(yol, sr, mono=True)
    hop = sr // 100
    n = len(y) // hop
    if n <= 0:
        raise ValueError("ses çok kısa / boş")
    v = np.abs(y[: n * hop]).reshape(n, hop).max(1)
    v = v / (v.max() + 1e-9)
    out = {"fps": 100, "v": [round(float(x), 3) for x in v]}
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    json.dump(out, open(fp, "w", encoding="utf-8"))
    return out
