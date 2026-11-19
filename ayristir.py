"""Enstrüman ayırma (stem separation).

1. SCNet (MUSDB18, 4 stem): davul / bas / vokal / diğer (synth, lead, pad...)
2. DrumSep (HTDemucs): davul stem'i -> kick / snare / zil (hat+cymbal) / tom

Kod: ZFTurbo/Music-Source-Separation-Training (MIT), vendor/msst altında.
Ağırlıklar model/ altında (GitHub release'lerinden indirilir).
CPU'da 1 dakikalık müzik için ~1 dakika sürer; GPU varsa çok daha hızlı.
"""
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "model")
WEIGHTS = {
    "scnet_checkpoint_musdb18.ckpt":
        "https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/download/v.1.0.6/scnet_checkpoint_musdb18.ckpt",
    "model_drumsep.th":
        "https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.5/model_drumsep.th",
}
SR = 44100


def _ensure_weights():
    import urllib.request
    os.makedirs(MODEL_DIR, exist_ok=True)
    for name, url in WEIGHTS.items():
        p = os.path.join(MODEL_DIR, name)
        if not os.path.exists(p):
            print("indiriliyor:", name, flush=True)
            urllib.request.urlretrieve(url, p)


def _imports():
    # openunmix (demucs bağımlılığı) torchaudio'yu import ediyor ama kullanmıyoruz
    sys.modules.setdefault("torchaudio", types.ModuleType("torchaudio"))
    vend = os.path.join(HERE, "vendor", "msst")
    if vend not in sys.path:
        sys.path.insert(0, vend)
    import warnings
    warnings.filterwarnings("ignore")
    import torch
    from utils.settings import get_model_from_config
    from utils.model_utils import demix
    return torch, get_model_from_config, demix


_CACHE = {}


def _load(kind):
    if kind in _CACHE:
        return _CACHE[kind]
    torch, get_model_from_config, _ = _imports()
    _ensure_weights()
    if kind == "scnet":
        mt, cfg, ck = "scnet", "config_musdb18_scnet.yaml", "scnet_checkpoint_musdb18.ckpt"
    else:
        mt, cfg, ck = "htdemucs", "config_drumsep.yaml", "model_drumsep.th"
    model, config = get_model_from_config(mt, os.path.join(MODEL_DIR, cfg))
    sd = torch.load(os.path.join(MODEL_DIR, ck), map_location="cpu", weights_only=False)
    for key in ("state", "state_dict"):
        if isinstance(sd, dict) and key in sd:
            sd = sd[key]
    model.load_state_dict(sd)
    model.eval()
    _CACHE[kind] = (model, config, mt)
    return _CACHE[kind]


def separate(y_stereo, drums=True, log=print):
    """y_stereo: (2, n) 44.1 kHz. Dönüş: {ad: (2, n) float32}
    adlar: drums, bass, vocals, other, kick, snare, cymbals, toms"""
    torch, _, demix = _imports()
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out = {}
    model, config, mt = _load("scnet")
    model.to(dev)
    log("ayırma 1/2: davul / bas / vokal / diğer")
    res = demix(config, model, y_stereo.astype(np.float32), dev, mt)
    out.update({k: v.astype(np.float32) for k, v in res.items()})
    if drums:
        model, config, mt = _load("drumsep")
        model.to(dev)
        log("ayırma 2/2: kick / snare / zil / tom")
        res = demix(config, model, out["drums"], dev, mt)
        out.update({k: v.astype(np.float32) for k, v in res.items()})
    return out


def separate_cached(path, cache_dir, log=print):
    """Aynı dosya için ayrılmış stem'leri tekrar hesaplamamak için .npz önbelleği."""
    import hashlib
    import librosa
    h = hashlib.md5(open(path, "rb").read()).hexdigest()[:12]
    cp = os.path.join(cache_dir, f"stems_{h}.npz")
    if os.path.exists(cp):
        d = np.load(cp)
        return {k: d[k].astype(np.float32) for k in d.files}
    y, _ = librosa.load(path, sr=SR, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    st = separate(y, log=log)
    os.makedirs(cache_dir, exist_ok=True)
    np.savez_compressed(cp, **{k: v.astype(np.float16) for k, v in st.items()})
    return st
