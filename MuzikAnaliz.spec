# PyInstaller tarifi: pyinstaller MuzikAnaliz.spec  ->  dist/MuzikAnaliz/MuzikAnaliz.exe
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules
sys.path.insert(0, "vendor/aio")
sys.path.insert(0, "vendor/eat")

datas, binaries, hidden = [], [], []
for pkg in ("librosa", "madmom", "demucs", "sklearn", "omegaconf", "ml_collections", "einops", "soundfile",
            "matplotlib", "mido", "openunmix", "lazy_loader", "audioread", "scipy", "numba", "llvmlite",
            "soxr", "pooch", "diffq", "julius", "dora", "treetable",
            "onnxruntime", "hydra", "antlr4", "huggingface_hub", "basic_pitch", "pretty_midi", "mir_eval", "resampy",
            "beartype", "rotary_embedding_torch", "av", "sounddevice", "_sounddevice_data", "rtmidi"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
# vendor/msst çalışırken sys.path'e eklenerek import ediliyor; PyInstaller'ın görmesi için modül olarak da topla
hidden += ["utils.settings", "utils.model_utils", "models.scnet", "models.scnet.scnet", "models.demucs4ht",
           "models.bs_roformer", "models.bs_roformer.bs_roformer", "models.bs_roformer.attend",
           "models.bs_roformer.bs_conformer", "models.bs_roformer.mel_band_roformer", "models.bs_roformer.mel_band_conformer"]
hidden += ["arsiv", "rcp", "prodjlink", "dbserver", "akilli", "kinetik", "mvr", "sahne", "davul_uzunluk", "canli", "efekt", "efekt_hazir", "ltc", "mtc", "ma3_canli", "rtmidi", "sounddevice", "ses", "tc_gorsel", "blok_gorsel", "kurgu", "analiz", "uygulama", "serit", "reaper", "pdf_rapor", "ma3", "yapi", "vurus", "ritim", "ton", "stil",
           "isik", "kural", "cikti", "harita", "oneri", "ayristir", "ekstra", "enstruman", "melodi", "coklu", "yaml", "tqdm", "tqdm.auto"]
# vendor/aio (All-In-One + madmom_infer + demucs_infer): çalışırken sys.path'e eklenir
for pkg in ("allin1_infer", "madmom_infer", "demucs_infer", "eat_mn"):
    hidden += collect_submodules(pkg)
datas += [("duzenleyici.html", "."), ("canli.html", "."), ("ana.html", "."), ("video.html", "."), ("rcp.html", "."), ("pdjl.html", "."), ("ma3.css", "."), ("font", "font"), ("ekran.js", "."), ("model", "model"), ("vendor", "vendor"), ("rehber.md", "."), ("UCUNCU_TARAF_LISANSLAR.txt", "."), ("efekt_lua.lua", "."), ("tc_lua.lua", ".")]

a = Analysis(["MuzikAnaliz.py"], pathex=[".", "vendor/msst", "vendor/aio", "vendor/eat"], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "PyQt5", "PySide6", "IPython", "torchaudio"],
             noarchive=False)
pyz = PYZ(a.pure)
# UTF-8 modu: Windows'ta dosyalar cp1252 yerine UTF-8 yazılsın (Türkçe harfler)
exe = EXE(pyz, a.scripts, [("X utf8_mode=1", None, "OPTION")], exclude_binaries=True, name="MuzikAnaliz", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MuzikAnaliz")
