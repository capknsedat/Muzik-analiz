"""Windows exe giriş noktası.

Çift tıklayınca: yerel sayfa açılır (http://localhost:8765), mp3'ü sürükle bırak.
Komut satırı: MuzikAnaliz.exe --analiz parca.mp3 [--cikti klasor]   (sayfasız, CI testi için de)
"""
import multiprocessing
import os
import sys


def main():
    multiprocessing.freeze_support()
    if "--analiz" in sys.argv:
        i = sys.argv.index("--analiz")
        path = sys.argv[i + 1]
        out = sys.argv[sys.argv.index("--cikti") + 1] if "--cikti" in sys.argv else os.path.splitext(path)[0] + "_analiz"
        import analiz
        _, rep = analiz.analyze(path, out, log=lambda s: print("•", s, flush=True))
        try:
            import pdf_rapor
            pdf_rapor.yaz(out)
        except Exception as e:  # rapor olmasa da analiz geçerli
            print("PDF yazılamadı:", e)
        print(rep)
        return
    import uygulama
    sys.argv = [sys.argv[0]]
    uygulama.main()


if __name__ == "__main__":
    main()
