"""Ses dosyası okuma: mp3, wav, flac, ogg, m4a/aac, aiff ve video (mp4, mov, mkv) içindeki ses.
Önce librosa (soundfile / audioread) denenir; olmazsa PyAV (içinde ffmpeg kütüphaneleri var) ile çözülür.
grandMA3 ve Reaper için mp3 / wav dışındaki girişler aynı klasöre wav olarak çıkarılır.
"""
import os
import sys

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


def cocuk_hazirla(ad="cocuk"):
    """Ayrı (spawn) işlemin başında: exe'de çocuk işlemin stdout / stderr'i None geliyor; tqdm / print 'NoneType has no
    attribute write' verip All-In-One gibi adımları düşürüyordu. Boşsa %TEMP%\\muzikanaliz_<ad>.log'a yönlenir;
    çocuk işlem C tarafında çökerse (çıkış kodu 3221225477) yeri de bu dosyaya yazılır (faulthandler)."""
    import tempfile
    try:
        f = open(os.path.join(tempfile.gettempdir(), f"muzikanaliz_{ad}.log"), "a", encoding="utf-8", errors="replace", buffering=1)
    except Exception:
        f = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = f
    if sys.stderr is None:
        sys.stderr = f
    try:
        import faulthandler
        faulthandler.enable(file=f, all_threads=True)
    except Exception:
        pass
    return f


def konsol_mp3(yol):
    """MA3 Sounds havuzuna gidecek dosya: HER ses (mp3 dahil) yanındaki 'ma3_ses' klasörüne temiz 44.1 kHz stereo
    CBR mp3 yapılır (en çok ~9 MB: 320-96 kbps, sığdığı en yüksek; ASCII ad, bir kez). mp4'ten çıkan 40-60 MB wav konsola girmiyordu; bazı mp3'ler de
    (kapak resmi / ID3 etiketi, 22 / 48 kHz, VBR) Sounds havuzuna girmiyordu: konsola hep aynı biçim gitsin."""
    if not os.path.isfile(yol) or os.path.basename(os.path.dirname(yol)) == "ma3_ses":
        return yol
    import re
    # ad yalnız ASCII (MA3 Sounds havuzu Türkçe harfli / uzun dosya adında sorun çıkarabiliyor); "_k3": önce 320 kbps, ~9 MB sınırını aşan uzun şarkıda bit hızı düşer (_k2: eski 256 üst sınırlı biçim)
    temiz = re.sub(r"[^A-Za-z0-9 _\-]", "_", os.path.splitext(os.path.basename(yol))[0].translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")))[:48]
    hedef = os.path.join(os.path.dirname(yol), "ma3_ses", temiz + "_k3.mp3")
    if os.path.isfile(hedef) and os.path.getmtime(hedef) >= os.path.getmtime(yol):
        return hedef
    # ayrı süreçte (çözme / kodlama GIL'i tutuyor: setlist çalarken ses takılmasın); olmazsa burada
    try:
        import multiprocessing as mp
        pr = mp.get_context("spawn").Process(target=_konsol_mp3_cocuk, args=(yol, hedef), daemon=True)
        pr.start()
        pr.join(900)
    except Exception:
        pass
    if not (os.path.isfile(hedef) and os.path.getmtime(hedef) >= os.path.getmtime(yol)):
        try:
            _konsol_mp3_yaz(yol, hedef)
        except Exception:
            if os.path.splitext(yol)[1].lower() == ".mp3":  # dönüştürülemezse mp3 eskisi gibi aynen gider
                return yol
            raise
    return hedef


def _konsol_mp3_cocuk(yol, hedef):
    """Yalnız ayrı süreçte: düşük öncelik + çökme kaydı (ana programda çağrılmaz, onun önceliği düşmesin)."""
    cocuk_hazirla("mp3")
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
    except Exception:
        pass
    _konsol_mp3_yaz(yol, hedef)


def konsol_mp3_uzak(yol):
    """Uzak konsola ağdan (OSC, ~1.4 KB'lık Lua satırlarıyla) gidecek mp3: en çok 128 kbps (4 dk ~3.8 MB, ~2-3 dk'da gider).
    Konsol aynı bilgisayardaysa konsol_mp3 kullanılır (dosyadan alır, boyut sorun değil)."""
    k = konsol_mp3(yol)
    if not os.path.isfile(k) or os.path.getsize(k) <= 4.2 * 2**20:
        return k
    hedef = os.path.join(os.path.dirname(k), os.path.splitext(os.path.basename(k))[0].replace("_k3", "").replace("_k2", "") + "_u128.mp3")  # uzak ad eskisiyle aynı: konsolda varsa yeniden gitmez
    if not (os.path.isfile(hedef) and os.path.getmtime(hedef) >= os.path.getmtime(k)):
        _konsol_mp3_yaz(k, hedef, ust=128)
    return hedef


def _konsol_mp3_yaz(yol, hedef, ust=320):
    import av
    sr = 44100
    y = oku(yol, sr)
    if y.ndim == 1:
        y = np.stack([y, y])
    y = np.clip(y[:2], -1, 1).astype(np.float32)
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    gecici = hedef + ".yaziliyor"
    # mp3 timecode XML'ine Base64 gömülüyor: uzun şarkıda (ör. 5:23) 320 kbps ile XML ~17 MB oluyor, konsol kütüphanede
    # bulamıyordu (Import Library: Object not found). mp3 en çok ~9 MB (XML ~12 MB) kalacak şekilde bit hızı seçilir.
    sure = y.shape[1] / sr
    kbps = next((k for k in (320, 256, 224, 192, 160, 128, 112, 96) if k <= ust and k * 1000 / 8 * sure <= 9 * 2**20), 96)
    with av.open(gecici, "w", format="mp3") as c:
        st = c.add_stream("libmp3lame", rate=sr)
        st.layout = "stereo"
        st.bit_rate = kbps * 1000
        n = 1152 * 64
        for i in range(0, y.shape[1], n):
            fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(y[:, i:i + n]), format="fltp", layout="stereo")
            fr.sample_rate = sr
            for p in st.encode(fr):
                c.mux(p)
        for p in st.encode(None):
            c.mux(p)
    os.replace(gecici, hedef)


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
