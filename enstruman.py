"""Enstrüman tanıma: ayrılmış kanalları ölçü ölçü dinleyip içinde ne çaldığını söyler.

Model: EfficientAT mn10_as (Schmid ve ark., MIT; AudioSet 527 sınıf, mAP 0.471), vendor/eat altında.
CPU'da çok hızlı (4 dakikalık şarkının tüm kanalları birkaç saniye).
Her kanal (synth/diğer, gitar, piyano, vokal...) ayrı ayrı sınıflandırılır; böylece miksin içinde
duyulmayan şeyler de bulunur (ör. synth kanalında strings ve brass ayrı ayrı).
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_URL = "https://github.com/fschmid56/EfficientAT/releases/download/v0.0.1/mn10_as_mAP_471.pt"
SR = 32000

# AudioSet sınıfı -> (bizim ad, renk). Aynı ada giden sınıfların en yükseği alınır.
SINIF = {
    "Synthesizer": ("Synth", "#f4a261"), "Sampler": ("Synth", "#f4a261"),
    "String section": ("Strings / yaylı", "#e9c46a"), "Bowed string instrument": ("Strings / yaylı", "#e9c46a"),
    "Violin, fiddle": ("Strings / yaylı", "#e9c46a"), "Cello": ("Strings / yaylı", "#e9c46a"),
    "Orchestra": ("Orkestra", "#d4a373"),
    "Brass instrument": ("Brass / üflemeli", "#ffb703"), "Trumpet": ("Brass / üflemeli", "#ffb703"),
    "Trombone": ("Brass / üflemeli", "#ffb703"), "French horn": ("Brass / üflemeli", "#ffb703"),
    "Saxophone": ("Saksafon", "#fb8500"),
    "Flute": ("Flüt / nefesli", "#a8dadc"), "Clarinet": ("Flüt / nefesli", "#a8dadc"),
    "Piano": ("Piyano", "#90e0ef"), "Electric piano": ("Elektro piyano", "#48cae4"),
    "Keyboard (musical)": ("Klavye", "#00b4d8"), "Harpsichord": ("Piyano", "#90e0ef"),
    "Organ": ("Org", "#b5838d"), "Electronic organ": ("Org", "#b5838d"), "Hammond organ": ("Org", "#b5838d"),
    "Guitar": ("Gitar", "#e76f51"), "Electric guitar": ("Elektro gitar", "#d62828"),
    "Acoustic guitar": ("Akustik gitar", "#bc6c25"), "Steel guitar, slide guitar": ("Gitar", "#e76f51"),
    "Plucked string instrument": ("Telli (pena)", "#dda15e"), "Harp": ("Arp", "#ccd5ae"),
    "Bell": ("Çan / bell", "#cdb4db"), "Tubular bells": ("Çan / bell", "#cdb4db"),
    "Mallet percussion": ("Marimba / vibrafon", "#bde0fe"), "Marimba, xylophone": ("Marimba / vibrafon", "#bde0fe"),
    "Glockenspiel": ("Marimba / vibrafon", "#bde0fe"), "Vibraphone": ("Marimba / vibrafon", "#bde0fe"),
    "Accordion": ("Akordeon", "#8338ec"), "Harmonica": ("Mızıka", "#8338ec"),
    "Choir": ("Koro", "#c7f9cc"), "Singing": ("Şarkı söyleme", "#80ed99"), "Rapping": ("Rap", "#52b788"),
    "Male singing": ("Erkek vokal", "#57cc99"), "Female singing": ("Kadın vokal", "#38a3a5"),
    "Synthetic singing": ("Efektli vokal / vocoder", "#22577a"), "Whistling": ("Islık", "#caf0f8"),
    "Scratching (performance technique)": ("Scratch", "#6c757d"),
    "Speech": ("Rap / konuşma", "#52b788"), "Narration, monologue": ("Rap / konuşma", "#52b788"),
}
TURLER = ["Techno", "House music", "Electronic dance music", "Trance music", "Dubstep", "Drum and bass",
          "Hip hop music", "Rhythm and blues", "Pop music", "Rock music", "Heavy metal", "Funk", "Disco", "Reggae",
          "Jazz", "Soul music", "Electronica", "Ambient music", "Middle Eastern music", "Music of Latin America",
          "Ska", "Punk rock", "Grunge", "Progressive rock", "Psychedelic rock", "Blues", "Country", "Classical music",
          "Flamenco", "Salsa music", "Afrobeat", "Dance music", "Electronic music", "Music of Asia", "Traditional music"]
# Hangi kanalda hangi adlar aranır (ör. bas kanalında "koro" aramak anlamsız)
KANAL_AD = {
    "other6": None, "other": None,  # hepsi
    "guitar": {"Gitar", "Elektro gitar", "Akustik gitar", "Telli (pena)", "Arp"},
    "piano": {"Piyano", "Elektro piyano", "Klavye", "Org", "Synth", "Marimba / vibrafon", "Çan / bell"},
    "lead": {"Erkek vokal", "Kadın vokal", "Rap", "Rap / konuşma", "Efektli vokal / vocoder", "Şarkı söyleme"},
    "koro": {"Koro", "Efektli vokal / vocoder"},
    "vocals": {"Erkek vokal", "Kadın vokal", "Rap", "Koro", "Efektli vokal / vocoder"},
}

ESIK = 0.1  # ölçü başına olasılık eşiği (en az 4 ölçü); AudioSet olasılıkları enstrümanlarda düşük kalıyor
_M = None


def _model():
    global _M
    if _M is not None:
        return _M
    import torch
    vend = os.path.join(HERE, "vendor", "eat")
    if vend not in sys.path:
        sys.path.insert(0, vend)
    from eat_mn.model import get_model
    p = os.path.join(HERE, "model", "mn10_as_mAP_471.pt")
    if not os.path.exists(p):
        import urllib.request
        os.makedirs(os.path.dirname(p), exist_ok=True)
        urllib.request.urlretrieve(MODEL_URL, p + ".part")
        os.replace(p + ".part", p)
    m = get_model(width_mult=1.0, pretrained_name=None, head_type="mlp", se_dims="c", num_classes=527)
    sd = torch.load(p, map_location="cpu", weights_only=True)
    m.load_state_dict(sd)
    m.eval()
    import csv
    with open(os.path.join(vend, "metadata", "class_labels_indices.csv"), encoding="utf-8") as f:
        labels = [r[2] for r in list(csv.reader(f))[1:]]
    mel = _mel_banks(128, 1024, SR, 0.0, SR // 2 - 1000)
    _M = (m, labels, torch.tensor(mel, dtype=torch.float32))
    return _M


def _mel_banks(n_mels, n_fft, sr, fmin, fmax):
    """Kaldi tipi üçgen mel filtreleri (torchaudio.compliance.kaldi.get_mel_banks ile aynı, VTLN yok)."""
    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)
    nb = n_fft // 2
    lo, hi = mel(fmin), mel(fmax)
    d = (hi - lo) / (n_mels + 1)
    b = np.arange(n_mels)[:, None]
    left, center, right = lo + b * d, lo + (b + 1) * d, lo + (b + 2) * d
    m = mel(sr / n_fft * np.arange(nb))[None, :]
    up = (m - left) / (center - left)
    down = (right - m) / (right - center)
    banks = np.maximum(0.0, np.minimum(up, down))
    return np.pad(banks, ((0, 0), (0, 1)))


def _melspec(x, mel):
    import torch
    x = torch.as_tensor(x, dtype=torch.float32)[None]
    x = torch.nn.functional.conv1d(x[:, None], torch.tensor([[[-.97, 1.0]]]))[:, 0]
    win = torch.hann_window(800, periodic=False)
    S = torch.stft(x, 1024, hop_length=320, win_length=800, center=True, window=win, return_complex=True)
    P = S.abs() ** 2
    M = torch.matmul(mel, P)
    return ((M + 1e-5).log() + 4.5) / 5.0


def turler(y_mono, sr=44100, n=6):
    """Miksin 10 sn'lik parçalarından AudioSet tür olasılıkları (ortalama). Dönüş: [(tür, olasılık)]"""
    import torch
    import librosa
    m, labels, mel = _model()
    y = librosa.resample(np.asarray(y_mono, np.float32), orig_sr=sr, target_sr=SR)
    L = len(y)
    pos = np.linspace(0, max(0, L - 10 * SR), n).astype(int)
    acc = np.zeros(len(labels))
    with torch.no_grad():
        for a in pos:
            lo, _ = m(_melspec(y[a:a + 10 * SR], mel)[:, None])
            acc += torch.sigmoid(lo)[0].numpy()
    acc /= len(pos)
    res = [(t, round(float(acc[labels.index(t)]), 3)) for t in TURLER if t in labels]
    return sorted(res, key=lambda r: -r[1])[:5]


def tani(stems, bars, log=print, pencere_olcu=4):
    """stems: {kanal: mono 44.1 kHz}. bars: ölçü tablosu (start/end).
    Dönüş: {kanal: [{"ad", "renk", "olcu": [ölçü başına olasılık]}]} (yalnız gerçekten duyulanlar)"""
    import torch
    import librosa
    m, labels, mel = _model()
    idx = {}
    for k, (ad, renk) in SINIF.items():
        if k in labels:
            idx.setdefault((ad, renk), []).append(labels.index(k))
    starts = np.array([b["start"] for b in bars])
    ends = np.array([b["end"] for b in bars])
    out = {}
    for kanal, x in stems.items():
        izin = KANAL_AD.get(kanal, "yok")
        if izin == "yok":
            continue
        y = librosa.resample(np.asarray(x, np.float32), orig_sr=44100, target_sr=SR)
        rms_all = np.sqrt(np.mean(y ** 2)) + 1e-9
        P = np.zeros((len(bars), len(idx)), np.float32)
        keys = list(idx)
        with torch.no_grad():
            for i in range(0, len(bars), pencere_olcu):
                j = min(len(bars), i + pencere_olcu) - 1
                a, b = int(starts[i] * SR), int(ends[j] * SR)
                seg = y[a:b]
                if len(seg) < SR // 2 or np.sqrt(np.mean(seg ** 2)) < rms_all * 0.1:  # sessiz pencere
                    continue
                logits, _ = m(_melspec(seg, mel)[:, None])
                pr = torch.sigmoid(logits)[0].numpy()
                for q, key in enumerate(keys):
                    P[i:j + 1, q] = pr[idx[key]].max()
        res = []
        for q, (ad, renk) in enumerate(keys):
            if izin is not None and ad not in izin:
                continue
            v = P[:, q]
            # En az 4 ölçüde belirgin olmalı (tek pencerelik yanlış alarmları ele)
            if (v > ESIK).sum() >= 4:
                res.append({"ad": ad, "renk": renk, "olcu": [round(float(z), 2) for z in v]})
        res.sort(key=lambda r: -sum(r["olcu"]))
        if res:  # en güçlüsünün en az %40'ı kadar duyulanlar, en fazla 4 enstrüman
            top = sum(res[0]["olcu"])
            res = [r for r in res if sum(r["olcu"]) >= 0.4 * top][:4]
        out[kanal] = res
        log(f"enstrüman ({kanal}): " + (", ".join(r["ad"] for r in res) or "-"))
    return out
