"""Derin analiz: açık kaynak modellerle ek katmanlar.

1. HTDemucs 6 stem (Meta, MIT): gitar ve piyano ayrı; kalan 'other' synth / pad.
2. UVR MDX-Net Karaoke 2 (UVR, MIT; ONNX): vokal stem'i -> ana vokal / koro + arka vokal.
3. All-In-One (Kim & Nam, MIT; kod + ağırlıklar): intro / verse / chorus / bridge bölümleri.
   Kendi Demucs'unu çalıştırmaz, SCNet stem'lerimizi kullanır.
4. Basic Pitch (Spotify, Apache-2.0; ONNX): stem başına nota / MIDI.

Her adım ayrı ayrı denenir; biri çalışmazsa analiz onsuz devam eder (log'a yazılır).
Sonuçlar .onbellek altında saklanır, aynı mp3 ikinci kez hızlı açılır.
"""
import hashlib
import json
import os
import sys
import tempfile
import time
import types
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "model")
SR = 44100

HTDEMUCS_6S = ("htdemucs_6s.th",
               "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/5c90dfd2-34c22ccb.th")
KARAOKE = ("UVR_MDXNET_KARA_2.onnx",
           "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR_MDXNET_KARA_2.onnx")
AIO_FILES = ["harmonix-fold0-0vra4ys2.pth", "harmonix-fold1-3ozjhtsj.pth", "harmonix-fold2-gmgo0nsy.pth",
             "harmonix-fold3-i92b7m8p.pth", "harmonix-fold4-1bql5qo0.pth", "harmonix-fold5-x4z5zeef.pth",
             "harmonix-fold6-x7t226rq.pth", "harmonix-fold7-qwwskhg6.pth"]
AIO_URL = "https://huggingface.co/taejunkim/allinone/resolve/main/"
# All-In-One etiketi -> bizim bölüm etiketlerimiz (bridge / inst için kick'e bakılır)
AIO_ETIKET = {"intro": "intro", "outro": "outro", "verse": "verse", "chorus": "nakarat", "break": "breakdown",
              "bridge": None, "inst": None, "solo": None}


def _indir(ad, url, alt=""):
    d = os.path.join(MODEL_DIR, alt) if alt else MODEL_DIR
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, ad)
    if not os.path.exists(p):
        print("indiriliyor:", ad, flush=True)
        tmp = p + ".part"
        urllib.request.urlretrieve(url, tmp)
        os.replace(tmp, p)
    return p


def _torch():
    sys.modules.setdefault("torchaudio", types.ModuleType("torchaudio"))
    import torch
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    return torch


# --------------------------------------------------------------------------- 1. 6 stem
def alti_stem(y2, log=print):
    """y2: (2, n). Dönüş: {guitar, piano, other6: (2, n) float32}"""
    torch = _torch()
    from demucs.states import load_model
    from demucs.apply import apply_model
    # Meta'nın resmi ağırlığı (dl.fbaipublicfiles.com); eski demucs torch.load'u weights_only'siz çağırıyor
    pkg = torch.load(_indir(*HTDEMUCS_6S), map_location="cpu", weights_only=False)
    m = load_model(pkg)
    m.eval()
    log("ayırma 3: gitar / piyano (HTDemucs 6 stem)")
    with torch.no_grad():
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        out = apply_model(m, torch.tensor(y2, dtype=torch.float32)[None], shifts=0, overlap=0.25,
                          progress=False, device=dev)[0].cpu().numpy()
    src = list(m.sources)
    return {"guitar": out[src.index("guitar")], "piano": out[src.index("piano")],
            "other6": out[src.index("other")]}


# --------------------------------------------------------------------------- 2. karaoke
def karaoke(vocals2, log=print):
    """vocals2: (2, n) vokal stem'i. Dönüş: {lead, koro} (2, n). MDX-Net: n_fft 5120, dim_f 2048, dim_t 256."""
    torch = _torch()
    import onnxruntime as ort
    NFFT, HOP, DF, DT, COMP = 5120, 1024, 2048, 256, 1.065
    log("ayırma 4: ana vokal / koro (UVR Karaoke)")
    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, os.cpu_count() or 1)
    s = ort.InferenceSession(_indir(*KARAOKE), so, providers=["CPUExecutionProvider"])
    mix = vocals2.astype(np.float32)
    nb = NFFT // 2 + 1
    trim = NFFT // 2
    chunk = HOP * (DT - 1)
    gen = chunk - 2 * trim
    n = mix.shape[1]
    pad = gen - n % gen
    mp = np.concatenate([np.zeros((2, trim), np.float32), mix, np.zeros((2, pad + trim), np.float32)], 1)
    win = torch.hann_window(NFFT)
    out = []
    for i in range(0, n + pad, gen):
        w = torch.from_numpy(np.ascontiguousarray(mp[:, i:i + chunk]))
        X = torch.stft(w, NFFT, HOP, window=win, center=True, return_complex=True)
        X = torch.view_as_real(X).permute(0, 3, 1, 2).reshape(1, 4, nb, DT)[:, :, :DF]
        Y = torch.from_numpy(s.run(None, {"input": X.numpy()})[0])
        Y = torch.cat([Y, torch.zeros(1, 4, nb - DF, DT)], 2).reshape(2, 2, nb, DT).permute(0, 2, 3, 1).contiguous()
        out.append(torch.istft(torch.view_as_complex(Y), NFFT, HOP, window=win, center=True).numpy()[:, trim:-trim])
    koro = (np.concatenate(out, 1)[:, :n] * COMP).astype(np.float32)  # model "enstrümantal" verir: koro + arka
    return {"lead": mix - koro, "koro": koro}


# --------------------------------------------------------------------------- 3. bölümler
def bolumler_aio(stems4, log=print):
    """stems4: {bass, drums, other, vocals: (2, n)}. Dönüş: {bpm, segments, beats, downbeats}"""
    _torch()
    vend = os.path.join(HERE, "vendor", "aio")
    if vend not in sys.path:
        sys.path.insert(0, vend)
    import soundfile as sf
    import allin1_infer
    from allin1_infer.models import loaders

    def _dl(model_name, cache_dir=None):
        return _indir(loaders.NAME_TO_FILE[model_name], AIO_URL + loaders.NAME_TO_FILE[model_name], "allinone")
    loaders._download_checkpoint = _dl
    log("bölümler: intro / verse / chorus (All-In-One)")
    with tempfile.TemporaryDirectory() as td:
        # Stem'ler All-In-One'ın beklediği yere yazılır, kendi ayırması atlanır
        sd = os.path.join(td, "dm", "htdemucs", "sarki")
        os.makedirs(sd)
        for k in ("bass", "drums", "other", "vocals"):
            sf.write(os.path.join(sd, k + ".wav"), np.clip(stems4[k].T, -1, 1), SR, subtype="PCM_16")
        src = os.path.join(td, "sarki.wav")
        sf.write(src, np.clip((stems4["bass"] + stems4["drums"] + stems4["other"] + stems4["vocals"]).T, -1, 1),
                 SR, subtype="PCM_16")
        r = allin1_infer.analyze(src, skip_separation=True, demix_dir=os.path.join(td, "dm"),
                                 spec_dir=os.path.join(td, "sp"), multiprocess=False,
                                 device="cuda" if sys.modules["torch"].cuda.is_available() else "cpu")
    return {"bpm": r.bpm, "beats": [float(x) for x in r.beats], "downbeats": [float(x) for x in r.downbeats],
            "segments": [{"start": float(s.start), "end": float(s.end), "label": s.label} for s in r.segments]}


# --------------------------------------------------------------------------- 4. notalar
def notalar(mono, log=print):
    """Basic Pitch: [(baş, bit, midi_nota, güç)]"""
    import soundfile as sf
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict
    mp = str(ICASSP_2022_MODEL_PATH)
    if not mp.endswith(".onnx"):
        mp = os.path.join(os.path.dirname(mp), "nmp.onnx")
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "s.wav")
        sf.write(p, np.clip(mono, -1, 1), SR, subtype="PCM_16")
        _, midi, notes = predict(p, mp)
    return [(float(a), float(b), int(n), float(v)) for a, b, n, v, *_ in notes]


def notalar_ayri(stemler, log=print):
    """Basic Pitch AYRI bir işlemde (exe --nota): onnxruntime Windows'ta bazen C tarafında çöküyordu (0xC0000005) ve bütün
    analizi götürüyordu. Burada çökerse yalnız notalar atlanır, analiz devam eder. stemler: {ad: mono} -> {ad: notalar}"""
    import subprocess
    td = tempfile.mkdtemp(prefix="ma_nota_")
    inp, out = os.path.join(td, "stem.npz"), os.path.join(td, "nota.json")
    try:
        np.savez(inp, **{k: np.asarray(v, dtype=np.float32) for k, v in stemler.items()})
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--nota", inp, out]
        else:
            cmd = [sys.executable, os.path.join(HERE, "MuzikAnaliz.py"), "--nota", inp, out]
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600,
                           creationflags=0x08000000 if os.name == "nt" else 0)  # CREATE_NO_WINDOW
        d = {}
        if os.path.isfile(out):  # her stem bitince yazılır: yarıda çökse de bitenler kalır
            try:
                d = json.load(open(out, encoding="utf-8"))
            except ValueError:
                d = {}
        if r.returncode != 0:
            son = (r.stdout or b"").decode("utf-8", "replace").strip().splitlines()[-3:]
            msj = f"Basic Pitch ayrı işlemde durdu (kod {r.returncode}) " + " | ".join(son)[-300:]
            if not d:
                raise RuntimeError(msj)
            log(msj + f" · biten {len(d)} / {len(stemler)} stem'in notaları kullanıldı")
        return {k: [tuple(x) for x in v] for k, v in d.items()}
    finally:
        import shutil
        shutil.rmtree(td, ignore_errors=True)


def nota_cli(inp, out):
    """exe --nota stem.npz nota.json: Basic Pitch'i bu işlemde çalıştırır (notalar_ayri çağırır)."""
    try:
        import onnxruntime  # noqa: F401  (torch'tan önce)
    except Exception:
        pass
    z = np.load(inp)
    res = {}
    for k in z.files:
        res[k] = notalar(z[k])
        gecici = out + ".yaziliyor"
        json.dump(res, open(gecici, "w", encoding="utf-8"))
        os.replace(gecici, out)


def nota_midi(notalar_d, bpm, path):
    """Stem başına bir kanal / iz: DAW'a veya MA3'e referans için."""
    import mido
    tpb = 480
    mf = mido.MidiFile(ticks_per_beat=tpb)
    for ch, (ad, ns) in enumerate(notalar_d.items()):
        tr = mido.MidiTrack()
        mf.tracks.append(tr)
        tr.append(mido.MetaMessage("track_name", name=ad, time=0))
        if ch == 0:
            tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
        ev = []
        for a, b, n, v in ns:
            vel = int(np.clip(v * 127, 20, 127))
            ev.append((a, 1, n, vel))
            ev.append((max(b, a + 0.03), 0, n, 0))
        ev.sort()
        last = 0
        for t, on, n, vel in ev:
            tk = int(round(t * bpm / 60 * tpb))
            tr.append(mido.Message("note_on" if on else "note_off", note=n, velocity=vel, channel=ch % 16,
                                   time=max(0, tk - last)))
            last = max(last, tk)
    mf.save(path)


# --------------------------------------------------------------------------- hepsi
def calistir(path, stems2, cache_dir, log=print):
    """Dönüş: {"stems": {guitar, piano, other6, lead, koro: mono}, "aio": {...}|None,
    "notalar": {ad: [...]}, "hatalar": [..]}"""
    h = hashlib.md5(open(path, "rb").read()).hexdigest()[:12]
    os.makedirs(cache_dir, exist_ok=True)
    cs = os.path.join(cache_dir, f"ekstra_{h}.npz")
    cj = os.path.join(cache_dir, f"ekstra_{h}.json")
    res = {"stems": {}, "aio": None, "notalar": {}, "hatalar": [], "sureler": {}}
    if os.path.exists(cs) and os.path.exists(cj):
        d = np.load(cs)
        res["stems"] = {k: d[k].astype(np.float32) for k in d.files}
        res.update(json.load(open(cj, encoding="utf-8")))
        return res
    full = {}

    def adim(ad, f):
        t0 = time.time()
        try:
            f()
        except Exception as e:  # bir model çalışmazsa diğerleri devam etsin
            res["hatalar"].append(f"{ad}: {type(e).__name__}: {e}")
            log(f"{ad} atlandı: {e}")
        res["sureler"][ad] = round(time.time() - t0)

    def _6s():
        import librosa
        y2, _ = librosa.load(path, sr=SR, mono=False)
        if y2.ndim == 1:
            y2 = np.stack([y2, y2])
        full.update(alti_stem(y2, log))

    def _53():
        import coklu
        import librosa
        y2, _ = librosa.load(path, sr=SR, mono=False)
        if y2.ndim == 1:
            y2 = np.stack([y2, y2])
        full.update({"m53_" + k: v for k, v in coklu.ayir(y2, log).items()})

    def _kara():
        full.update(karaoke(stems2["vocals"], log))

    def _aio():
        res["aio"] = bolumler_aio(stems2, log)

    def _nota():
        log("notalar (Basic Pitch)")
        ist = {}
        for ad in ("lead", "bass", "guitar", "piano", "other6", "m53_synth", "m53_strings", "m53_brass",
                   "m53_keys", "m53_electric-guitar"):
            x = full.get(ad, stems2.get(ad))
            if x is None:
                continue
            x = x.mean(0) if x.ndim == 2 else x
            if np.sqrt(np.mean(x ** 2)) < 1e-3:  # neredeyse sessiz stem
                continue
            ist[ad] = x
        if ist:
            res["notalar"].update(notalar_ayri(ist, log))

    adim("6 stem", _6s)
    import coklu
    if coklu.kullanilabilir():
        adim("53 stem", _53)
    adim("karaoke", _kara)
    adim("bölümler", _aio)
    adim("notalar", _nota)
    res["stems"] = {k: v.mean(0).astype(np.float32) for k, v in full.items()}
    res["stems2"] = full  # stereo (yalnız ilk çalıştırmada; önbellekten gelince mono)
    if not res["hatalar"]:
        np.savez_compressed(cs, **{k: v.astype(np.float16) for k, v in res["stems"].items()})
        json.dump({k: res[k] for k in ("aio", "notalar", "sureler")}, open(cj, "w", encoding="utf-8"))
    return res


def bolum_sinirlari(aio, bars):
    """All-In-One sınırlarını en yakın ölçü başına oturtur. Dönüş: (bounds, ölçü başına etiket)"""
    starts = np.array([b["start"] for b in bars])
    n = len(bars)
    bounds = [0]
    for s in aio["segments"][1:]:
        if s["label"] == "end":
            continue
        k = int(np.argmin(np.abs(starts - s["start"])))
        if k - bounds[-1] >= 2 and n - k >= 2:
            bounds.append(k)
    bounds.append(n)
    lab = []
    for b in bars:
        mid = (b["start"] + b["end"]) / 2
        L = next((s["label"] for s in aio["segments"] if s["start"] <= mid < s["end"]), "")
        lab.append(L)
    return bounds, lab


def etiketle(sections, bar_lab):
    """Bizim enerji etiketlerimiz (build-up / drop / breakdown) korunur; diğerleri All-In-One'dan."""
    for s in sections:
        ls = [x for x in bar_lab[s["start_bar"]:s["end_bar"]] if x not in ("", "start", "end")]
        if not ls:
            continue
        a = max(set(ls), key=ls.count)
        s["aio"] = a
        if s["label"] in ("build-up", "drop"):
            continue
        if s["label"] in ("intro", "outro") and s.get("enerji_seviye", 5) <= 4:
            continue  # sakin baş / son: AI'nın "chorus" demesi (son akorun yankısı vb.) ezmesin
        if s["label"] == "breakdown" and a not in ("chorus",):
            continue
        m = AIO_ETIKET.get(a)
        if m is None:  # bridge / inst / solo
            m = "groove" if s.get("has_kick") else "breakdown"
        s["label"] = m
    cnt = {}
    for s in sections:
        cnt[s["label"]] = cnt.get(s["label"], 0) + 1
        s["ad"] = f"{s['label']} {cnt[s['label']]}"
        s["nakarat"] = s["label"] in ("nakarat",) or (s["label"] == "drop" and s.get("has_vocal", False))
    return sections


# --------------------------------------------------------------------------- kanallar (dinleme)
KANALLAR = [("kick", "Kick", "#d62828"), ("snare", "Snare / Clap", "#1d4e89"), ("cymbals", "Hi-hat / Zil", "#e9a800"),
            ("toms", "Tom / Perc", "#6a4c93"), ("bass", "Bas", "#9d4edd"), ("lead", "Ana vokal", "#80ed99"),
            ("koro", "Koro / arka vokal", "#c7f9cc"), ("vocals", "Vokal", "#80ed99"), ("guitar", "Gitar", "#e76f51"),
            ("piano", "Piyano", "#90e0ef"), ("other6", "Synth / Pad", "#f4a261"), ("other", "Synth / Diğer", "#f4a261")]


def kanallari_yaz(stems, outdir, log=print, fps=50):
    """Ayrılmış her kanalı outdir/kanallar/<ad>.mp3 olarak yazar (düzenleyicide solo / mute ile dinlemek için).
    stems: {ad: (2, n) ya da (n,)}. Dönüş: [{id, ad, renk, dosya, tepe: [fps'de 0-1]}]"""
    import soundfile as sf
    from concurrent.futures import ThreadPoolExecutor
    import coklu
    have = set(stems)
    skip = set()
    kanallar = list(KANALLAR)
    m53 = [k for k in stems if k.startswith("m53_")]
    if m53:  # 53 stem varsa 6 stem'in kaba gitar / piyano / synth'i yerine onlar
        skip |= {"guitar", "piano", "other6", "m53_lead-vocal", "m53_back-vocal"}
        kanallar += [("m53_" + k, ad, renk) for k, (ad, renk) in coklu.SECILEN.items()]
    if "lead" in have:
        skip.add("vocals")
    if "other6" in have:
        skip.add("other")
    sec = []
    for k, ad, renk in kanallar:
        if k not in have or k in skip:
            continue
        x = np.asarray(stems[k], np.float32)
        if np.sqrt(np.mean(x ** 2)) < 1e-3:  # sessiz kanal (ör. tom yoksa)
            continue
        sec.append((k, ad, renk, x))
    d = os.path.join(outdir, "kanallar")
    os.makedirs(d, exist_ok=True)
    log(f"kanallar yazılıyor ({len(sec)} kanal)")

    def one(item):
        k, ad, renk, x = item
        xs = x.T if x.ndim == 2 else x
        p = os.path.join(d, k + ".mp3")
        sf.write(p, np.clip(xs, -1, 1), SR, format="MP3", bitrate_mode="CONSTANT", compression_level=0.4)
        m = np.abs(x).max(0) if x.ndim == 2 else np.abs(x)
        hop = SR // fps
        n = len(m) // hop
        v = m[:n * hop].reshape(n, hop).max(1)
        return {"id": k, "ad": ad, "renk": renk, "dosya": "kanallar/" + k + ".mp3", "fps": fps,  # noqa
                "tepe": [round(float(a), 2) for a in np.sqrt(np.clip(v, 0, 1))]}  # karekök: sessiz yerler de görünsün

    with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as ex:
        return list(ex.map(one, sec))
