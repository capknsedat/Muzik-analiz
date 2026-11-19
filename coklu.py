"""MVSep Mega 53 stem (ZFTurbo, MIT; BS-Roformer): synth, strings, brass, org, saksafon... ayrı kanallar.

Ekran kartı (NVIDIA / CUDA) varsa kullanılır; yalnız işe yarayan kanalların başlıkları (mask estimator)
çalıştırılır, 53'ünün hepsi değil: hem hızlı hem az bellek. Ağırlık ilk kullanımda indirilir (1,4 GB).
CPU'da da çalışır ama çok yavaştır (MUZIK_53=1 ile zorlanabilir).
"""
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "model")
URL = "https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.21/"
CKPT = "mvsep_mega_model_bs_roformer_53_stems_v1.ckpt"
YAML = "mvsep_mega_model_bs_roformer_53_stems.yaml"
SR = 44100

# Işık / harita için anlamlı kanallar: model adı -> (bizim ad, renk)
SECILEN = {  # davul / bas / genel vokal zaten SCNet + DrumSep + karaoke'den geliyor, burada yok
    "synth": ("Synth", "#f4a261"), "keys": ("Klavye", "#00b4d8"), "piano": ("Piyano", "#90e0ef"),
    "digital-piano": ("Dijital piyano", "#48cae4"), "organ": ("Org", "#b5838d"), "harpsichord": ("Klavsen", "#ade8f4"),
    "strings": ("Strings / yaylı", "#e9c46a"), "bowed_strings": ("Yaylılar (solo)", "#e9c46a"),
    "violin": ("Keman", "#f2cc8f"), "viola": ("Viyola", "#e6b980"), "cello": ("Çello", "#d4a373"),
    "double-bass": ("Kontrbas", "#a98467"),
    "brass": ("Brass / üflemeli", "#ffb703"), "trumpet": ("Trompet", "#ffd60a"), "trombone": ("Trombon", "#fca311"),
    "french-horn": ("Korno", "#f77f00"), "tuba": ("Tuba", "#d62828"), "saxophone": ("Saksafon", "#fb8500"),
    "woodwind": ("Nefesli", "#a8dadc"), "wind": ("Üflemeli (genel)", "#a8dadc"), "flute": ("Flüt", "#caf0f8"),
    "clarinet": ("Klarnet", "#90e0ef"), "oboe": ("Obua", "#8ecae6"), "bassoon": ("Fagot", "#669bbc"),
    "electric-guitar": ("Elektro gitar", "#d62828"), "acoustic-guitar": ("Akustik gitar", "#bc6c25"),
    "ukulele": ("Ukulele", "#dda15e"), "mandolin": ("Mandolin", "#dda15e"), "banjo": ("Banjo", "#dda15e"),
    "dobro": ("Dobro", "#dda15e"), "sitar": ("Sitar", "#bb3e03"), "harp": ("Arp", "#ccd5ae"),
    "lead-vocal": ("Ana vokal", "#80ed99"), "back-vocal": ("Koro / arka vokal", "#c7f9cc"),
    "percussion": ("Perküsyon", "#8ab17d"), "congas": ("Konga", "#6a994e"), "tambourine": ("Tef", "#a7c957"),
    "timpani": ("Timpani", "#6a4c93"), "bells": ("Çan / bell", "#cdb4db"), "wind-chimes": ("Rüzgar çanı", "#e0aaff"),
    "triangle": ("Üçgen", "#e0aaff"), "glockenspiel": ("Glockenspiel", "#bde0fe"), "marimba": ("Marimba", "#a2d2ff"),
    "accordion": ("Akordeon", "#8338ec"), "harmonica": ("Mızıka", "#8338ec"),
}
GRUP = 12  # 8 GB kartta aynı anda çalışan başlık sayısı (gerekirse gövde birkaç kez çalışır)
ESIK_DB = -30.0  # miksin bu kadar altındaki kanallar "yok" sayılır


def kullanilabilir():
    if os.environ.get("MUZIK_53") == "0":
        return False
    if os.environ.get("MUZIK_53") == "1":
        return True
    try:
        sys.modules.setdefault("torchaudio", types.ModuleType("torchaudio"))
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def _indir(ad):
    import urllib.request
    os.makedirs(MODEL_DIR, exist_ok=True)
    p = os.path.join(MODEL_DIR, ad)
    if not os.path.exists(p):
        print("indiriliyor:", ad, flush=True)
        urllib.request.urlretrieve(URL + ad, p + ".part")
        os.replace(p + ".part", p)
    return p


def ayir(y2, log=print, sec=None):
    """y2: (2, n) 44.1 kHz. Dönüş: {model_adı: (2, n) float32} yalnız seçili kanallar."""
    sys.modules.setdefault("torchaudio", types.ModuleType("torchaudio"))
    vend = os.path.join(HERE, "vendor", "msst")
    if vend not in sys.path:
        sys.path.insert(0, vend)
    import torch
    from utils.settings import get_model_from_config
    from utils.model_utils import demix
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    yaml_p, ck_p = _indir(YAML), _indir(CKPT)
    model, config = get_model_from_config("bs_roformer", yaml_p)
    sd = torch.load(ck_p, map_location="cpu", weights_only=True)  # yalnız tensör (kod çalıştırmaz)
    model.load_state_dict(sd.get("state_dict", sd) if isinstance(sd, dict) else sd)
    names = list(config.training.instruments)
    sec = [s for s in (sec or SECILEN) if s in names]
    heads = model.mask_estimators
    instr = list(names)
    if dev.type == "cuda":
        try:  # 8 GB altı kartlarda daha küçük parça
            gb = torch.cuda.get_device_properties(0).total_memory / 2 ** 30
            if gb < 10:
                config.inference.batch_size = 1
                config.audio.chunk_size = 352800
                if "chunk_size" in config.inference:
                    config.inference.chunk_size = 352800
            log(f"ayırma 5: 53 stem modeli, {len(sec)} kanal ({torch.cuda.get_device_name(0)}, {gb:.0f} GB)")
        except Exception:
            pass
    else:
        log(f"ayırma 5: 53 stem modeli, {len(sec)} kanal (CPU, yavaş)")
    model.to(dev).eval()
    import contextlib
    mix_rms = float(np.sqrt(np.mean(y2 ** 2))) + 1e-9
    out = {}
    for g in range(0, len(sec), GRUP):
        part = sec[g:g + GRUP]
        model.mask_estimators = torch.nn.ModuleList([heads[instr.index(x)] for x in part])
        model.num_stems = len(part)
        config.training.instruments = part
        if "target_instrument" in config.training:
            config.training.target_instrument = None
        log(f"  53 stem: {', '.join(part)}")
        amp = torch.autocast("cuda", dtype=torch.float16) if dev.type == "cuda" else contextlib.nullcontext()
        with torch.no_grad(), amp:  # GPU'da yarım hassasiyet: 8 GB kartta bellek yetsin, daha hızlı
            res = demix(config, model, y2.astype(np.float32), dev, "bs_roformer")
        for k, v in res.items():  # duyulmayan kanal atılır
            if 20 * np.log10(np.sqrt(np.mean(v ** 2)) / mix_rms + 1e-12) > ESIK_DB:
                out[k] = v.astype(np.float32)
        if dev.type == "cuda":
            torch.cuda.empty_cache()
    del model
    res = out
    return {k: v.astype(np.float32) for k, v in res.items()}
