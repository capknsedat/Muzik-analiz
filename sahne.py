"""Sahne ekranı: videoyu exe'nin açtığı ayrı, çerçevesiz, tam ekran ve HEP ÜSTTE kalan pencerede gösterir.

Tarayıcı sekmesi kendini başka pencerelerin üstünde tutamıyor. Bu yüzden exe, Edge (yoksa Chrome) ile ayrı bir
"uygulama penceresi" açar (--app + --kiosk: adres çubuğu, çerçeve yok, tam ekran), Windows'a da "bu pencere hep
üstte" der (SetWindowPos HWND_TOPMOST). Pencere seçilen ekranda açılır (--window-position). Görüntü yine
/video?tam=1 sayfasıdır; çalmayı sunucudan okur, ses yine ses kartından gelir.
Windows dışında ya da tarayıcı bulunamazsa destek yok: arayüz eski usul açılır pencereye döner.
"""
import os
import subprocess
import sys
import threading
import time

BASLIK = "MuzikAnaliz Sahne"
_proc = None
_lock = threading.Lock()
_gorsel = ""  # sahne penceresi ayrı tarayıcı profilinde: varsayılan görsel buradan okunur


def tarayici():
    """Edge (Windows'ta hep var), yoksa Chrome."""
    if os.name != "nt":
        return None
    adaylar = []
    for kok in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if kok:
            adaylar += [os.path.join(kok, "Microsoft", "Edge", "Application", "msedge.exe"),
                        os.path.join(kok, "Google", "Chrome", "Application", "chrome.exe")]
    for a in adaylar:
        if os.path.isfile(a):
            return a
    return None


def destek():
    return tarayici() is not None


def acik():
    return _proc is not None and _proc.poll() is None


def arguman(exe, url, x, y, w, h, profil):
    return [exe, f"--app={url}", "--kiosk", f"--user-data-dir={profil}", "--new-window",
            f"--window-position={int(x)},{int(y)}", f"--window-size={max(320, int(w))},{max(240, int(h))}",
            "--no-first-run", "--no-default-browser-check", "--disable-translate", "--disable-features=Translate",
            "--edge-kiosk-type=fullscreen", "--autoplay-policy=no-user-gesture-required", "--disable-session-crashed-bubble", "--hide-crash-restore-bubble"]


def ac(port, x, y, w, h, profil):
    """Sahne penceresini seçilen ekranın sol üst köşesine (x, y: ekranın tarayıcıdaki koordinatı) açar."""
    global _proc
    exe = tarayici()
    if not exe:
        return False, "Edge ya da Chrome bulunamadı"
    with _lock:
        kapat()
        os.makedirs(profil, exist_ok=True)
        url = f"http://localhost:{port}/video?tam=1&exe=1"
        bayrak = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: arkada konsol açılmasın
        _proc = subprocess.Popen(arguman(exe, url, x, y, w, h, profil), creationflags=bayrak)
        p = _proc
    threading.Thread(target=_ustte_tut, args=(p,), daemon=True).start()
    return True, ""


def kapat():
    global _proc
    p, _proc = _proc, None
    if p and p.poll() is None:
        try:
            p.terminate()
            p.wait(3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


def _ustte_tut(p):
    """Pencere açılınca (ve açık kaldıkça birkaç saniyede bir) Windows'a "hep üstte" denir.
    Konum / boyuta dokunulmaz (SWP_NOMOVE | SWP_NOSIZE): ekranı tarayıcı --window-position ile seçer, kiosk tam ekran yapar;
    ölçekleme (%125, %150) farklı ekranlarda koordinat karışmaz."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    HWND_TOPMOST, SWP = -1, 0x0001 | 0x0002 | 0x0040  # NOSIZE | NOMOVE | SHOWWINDOW
    ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def bul():
        out = []

        def cb(h, _):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n:
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if BASLIK in b.value:
                        out.append(h)
            return True
        u.EnumWindows(ENUM(cb), 0)
        return out

    t0 = time.time()
    while p.poll() is None:
        for h in bul():
            u.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP)
        time.sleep(0.5 if time.time() - t0 < 15 else 3)


def gorsel_al():
    return _gorsel


def gorsel_ver(g):
    global _gorsel
    _gorsel = g if isinstance(g, str) and (g == "" or g.startswith("data:image/")) else _gorsel
