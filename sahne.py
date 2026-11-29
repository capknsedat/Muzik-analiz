"""Sahne ekranı: videoyu exe'nin açtığı ayrı, çerçevesiz, tam ekran ve HEP ÜSTTE kalan pencerede gösterir.

Tarayıcı sekmesi kendini başka pencerelerin üstünde tutamıyor. Bu yüzden exe, Edge (yoksa Chrome) ile ayrı bir
"uygulama penceresi" açar (--app + --kiosk: adres çubuğu, çerçeve yok, tam ekran), Windows'a da "bu pencere hep
üstte" der (SetWindowPos HWND_TOPMOST). Pencere seçilen ekranda açılır (--window-position). Görüntü yine
/video?tam=1 sayfasıdır; çalmayı sunucudan okur, ses yine ses kartından gelir.
Windows dışında ya da tarayıcı bulunamazsa destek yok: arayüz eski usul açılır pencereye döner.
"""
import os
import subprocess
import threading
import time

BASLIK = "MuzikAnaliz Sahne"
_proc = None
_lock = threading.Lock()
_gorsel = ""  # sahne penceresi ayrı tarayıcı profilinde: varsayılan görsel buradan okunur
_gorsel_no = 0  # görsel her değişince artar: sahne penceresi yalnız değişince indirir
_istek = False  # sahne açık olmalı mı (tarayıcı süreci kendini başka sürece devredip kapanabiliyor)
_teshis = {"pencere": 0, "ustte": False, "surec": False, "aciklama": ""}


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
    return _istek and (_teshis["pencere"] > 0 or (_proc is not None and _proc.poll() is None))


def teshis():
    """Arayüzde gösterilir: pencere bulundu mu, hep üstte mi."""
    return dict(_teshis, istek=_istek)


def arguman(exe, url, x, y, w, h, profil):
    return [exe, f"--app={url}", "--kiosk", f"--user-data-dir={profil}", "--new-window",
            f"--window-position={int(x)},{int(y)}", f"--window-size={max(320, int(w))},{max(240, int(h))}",
            "--no-first-run", "--no-default-browser-check", "--disable-translate", "--disable-features=Translate",
            "--edge-kiosk-type=fullscreen", "--autoplay-policy=no-user-gesture-required", "--disable-session-crashed-bubble", "--hide-crash-restore-bubble"]


def ac(port, x, y, w, h, profil):
    """Sahne penceresini seçilen ekranın sol üst köşesine (x, y: ekranın tarayıcıdaki koordinatı) açar."""
    global _proc, _istek
    exe = tarayici()
    if not exe:
        return False, "Edge ya da Chrome bulunamadı"
    with _lock:
        kapat()
        os.makedirs(profil, exist_ok=True)
        url = f"http://localhost:{port}/video?tam=1&exe=1"
        bayrak = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: arkada konsol açılmasın
        _proc = subprocess.Popen(arguman(exe, url, x, y, w, h, profil), creationflags=bayrak)
        _istek = True
        _teshis.update(pencere=0, ustte=False, surec=True, aciklama="")
        p = _proc
    threading.Thread(target=_ustte_tut, args=(p,), daemon=True).start()
    return True, ""


def kapat():
    global _proc, _istek
    _istek = False
    p, _proc = _proc, None
    _pencereleri_kapat()
    if p and p.poll() is None:
        try:
            p.terminate()
            p.wait(3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


def _win():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    # 64 bit Windows'ta tutamaçlar işaretçi boyunda: tipler açıkça verilmezse HWND_TOPMOST (-1) ve büyük HWND'ler
    # yanlış geçebiliyor, SetWindowPos sessizce başarısız oluyordu
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.SetWindowPos.restype = wintypes.BOOL
    u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.GetWindowLongW.restype = ctypes.c_long
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]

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
    return u, bul


def _pencereleri_kapat():
    if os.name != "nt":
        return
    try:
        u, bul = _win()
        for h in bul():
            u.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE: süreç başka sürece devrettiyse pencere yine kapansın
    except Exception:
        pass


def _ustte_tut(p):
    """Sahne açık olmalı oldukça (tarayıcının ilk süreci kapansa da: Edge kendini devredebiliyor) pencere başlığıyla
    bulunur; "hep üstte" değilse yeniden verilir. Konum / boyuta, odağa dokunulmaz (NOMOVE|NOSIZE|NOACTIVATE),
    pencere yeniden çizdirilmez: video kasmasın. Olmazsa odak vererek bir kez daha denenir. Durum ve Windows'un
    hata kodu _teshis'e yazılır (arayüzde görünür)."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    u, bul = _win()
    HWND_TOPMOST = wintypes.HWND(-1)
    SWP = 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE
    GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x0008
    t0 = time.time()
    son_hata = ""
    while _istek and _proc is p:
        try:
            hs = bul()
            ust = True
            for h in hs:
                if u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST:
                    continue
                ok = u.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP)
                if not ok or not (u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST):
                    e1 = ctypes.get_last_error()
                    ok = u.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)  # odak vererek (SHOWWINDOW)
                    if not ok or not (u.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOPMOST):
                        e2 = ctypes.get_last_error()
                        b = ctypes.create_unicode_buffer(64)
                        u.GetClassNameW(h, b, 64)
                        son_hata = f"SetWindowPos {'başarılı ama bayrak yok' if ok else 'başarısız'}, Windows hata {e1}/{e2}, sınıf {b.value}"
                        ust = False
            _teshis.update(pencere=len(hs), ustte=bool(hs) and ust, surec=p.poll() is None,
                           aciklama=(son_hata if hs and not ust else "") if hs else
                           ("pencere bekleniyor" if time.time() - t0 < 20 else "pencere bulunamadı"))
            if not hs and p.poll() is not None and time.time() - t0 > 20:
                break  # tarayıcı kapandı / hiç açılmadı
        except Exception as ex:
            _teshis["aciklama"] = (type(ex).__name__ + ": " + str(ex))[:160]
        time.sleep(0.5)


def gorsel_al():
    return _gorsel


def gorsel_no():
    return _gorsel_no


def gorsel_ver(g):
    global _gorsel, _gorsel_no
    yeni = g if isinstance(g, str) and (g == "" or g.startswith("data:image/")) else _gorsel
    if yeni != _gorsel:
        _gorsel, _gorsel_no = yeni, _gorsel_no + 1
