# PyInstaller tarifi: pyinstaller MuzikAnaliz.spec  ->  dist/MuzikAnaliz/MuzikAnaliz.exe
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hidden = [], [], []
for pkg in ("librosa", "madmom", "demucs", "sklearn", "omegaconf", "ml_collections", "einops", "soundfile",
            "matplotlib", "mido", "openunmix", "lazy_loader", "audioread", "scipy", "numba", "llvmlite",
            "soxr", "pooch", "diffq", "julius", "dora", "treetable"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass
# vendor/msst çalışırken sys.path'e eklenerek import ediliyor; PyInstaller'ın görmesi için modül olarak da topla
hidden += ["utils.settings", "utils.model_utils", "models.scnet", "models.scnet.scnet", "models.demucs4ht"]
hidden += ["analiz", "uygulama", "serit", "reaper", "pdf_rapor", "ma3", "yapi", "vurus", "ritim", "ton", "stil",
           "isik", "kural", "cikti", "harita", "oneri", "ayristir", "yaml", "tqdm", "tqdm.auto"]
datas += [("duzenleyici.html", "."), ("model", "model"), ("vendor", "vendor"), ("rehber.md", "."), ("efekt_lua.lua", "."), ("tc_lua.lua", ".")]

a = Analysis(["MuzikAnaliz.py"], pathex=[".", "vendor/msst"], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "PyQt5", "PySide6", "IPython", "torchaudio"],
             noarchive=False)
pyz = PYZ(a.pure)
# UTF-8 modu: Windows'ta dosyalar cp1252 yerine UTF-8 yazılsın (Türkçe harfler)
exe = EXE(pyz, a.scripts, [("X utf8_mode=1", None, "OPTION")], exclude_binaries=True, name="MuzikAnaliz", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MuzikAnaliz")
