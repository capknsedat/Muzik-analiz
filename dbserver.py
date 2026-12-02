"""Pioneer çalarların parça bilgisi sunucusu (dbserver, TCP 12523): rekordbox parça no -> ad, sanatçı, süre, BPM.

Akış (djl-analysis "dbserver" bölümü):
  1) çaların 12523 portuna "RemoteDBServer" sorulur, asıl port (2 bayt) döner
  2) o porta bağlanılır, 0x11 00000001 selamlaşma
  3) SETUP (0x0000, soran çalar no) -> 0x4000
  4) METADATA isteği (0x2002, DMST + parça no) -> 0x4000 (kaç öğe)
  5) RENDER MENU (0x3000) -> 0x4001 başlık, 0x4101 öğeler, 0x4201 son
Öğe türleri: 0x04 ad, 0x07 sanatçı, 0x0b süre (sn), 0x0d tempo (x100), 0x05 albüm, 0x0f anahtar (ton).
Soran çalar numarası: eski çalarlar 1-4 dışından soruyu kabul etmeyebilir; boş bir 1-4 numarası kullanılır.
"""
import socket
import struct

MAGIC = 0x872349ae


def _n4(v):
    return b"\x11" + struct.pack(">I", v & 0xffffffff)


def _n2(v):
    return b"\x10" + struct.pack(">H", v & 0xffff)


def _n1(v):
    return b"\x0f" + bytes([v & 0xff])


def mesaj(islem_no, tur, args):
    """args: sayılar (4 bayt) listesi."""
    etiket = bytes([0x06] * len(args)) + bytes(12 - len(args))
    g = _n4(MAGIC) + _n4(islem_no) + _n2(tur) + _n1(len(args)) + b"\x14" + struct.pack(">I", 12) + etiket
    for a in args:
        g += _n4(a)
    return g


def _oku_tam(s, n):
    b = b""
    while len(b) < n:
        p = s.recv(n - len(b))
        if not p:
            raise ConnectionError("bağlantı kapandı")
        b += p
    return b


def alan_oku(s):
    t = _oku_tam(s, 1)[0]
    if t == 0x0f:
        return _oku_tam(s, 1)[0]
    if t == 0x10:
        return struct.unpack(">H", _oku_tam(s, 2))[0]
    if t == 0x11:
        return struct.unpack(">I", _oku_tam(s, 4))[0]
    if t == 0x14:
        n = struct.unpack(">I", _oku_tam(s, 4))[0]
        return _oku_tam(s, n)
    if t == 0x26:
        n = struct.unpack(">I", _oku_tam(s, 4))[0]
        return _oku_tam(s, n * 2).decode("utf-16-be", "replace").rstrip("\0")
    raise ValueError(f"bilinmeyen alan türü {t:#x}")


def mesaj_oku(s):
    """(tür, [argümanlar])"""
    m = alan_oku(s)
    if m != MAGIC:
        raise ValueError("dbserver: magic tutmadı")
    alan_oku(s)  # işlem no
    tur = alan_oku(s)
    n = alan_oku(s)
    alan_oku(s)  # etiketler
    return tur, [alan_oku(s) for _ in range(n)]


def port_sor(ip, zaman=2.0):
    with socket.create_connection((ip, 12523), timeout=zaman) as s:
        s.sendall(struct.pack(">I", 15) + b"RemoteDBServer\0")
        return struct.unpack(">H", _oku_tam(s, 2))[0]


def parca_bilgi(ip, soran, kaynak_no, slot, parca, tur=1, zaman=3.0):
    """{ad, sanatci, sure, bpm, album, ton} ya da hata fırlatır."""
    port = port_sor(ip, zaman)
    with socket.create_connection((ip, port), timeout=zaman) as s:
        s.sendall(_n4(1))
        alan_oku(s)
        s.sendall(mesaj(0xfffffffe, 0x0000, [soran]))
        mesaj_oku(s)
        dmst = (soran << 24) | (1 << 16) | (slot << 8) | tur
        s.sendall(mesaj(1, 0x2002, [dmst, parca]))
        t, a = mesaj_oku(s)
        adet = a[1] if t == 0x4000 and len(a) > 1 else 0
        if not adet or adet == 0xffffffff:
            raise LookupError("çalar parçayı bulamadı")
        s.sendall(mesaj(2, 0x3000, [dmst, 0, adet, 0, adet, 0]))
        b = {}
        while True:
            t, a = mesaj_oku(s)
            if t == 0x4201:
                break
            if t != 0x4101 or len(a) < 7:
                continue
            k, ana, yazi = a[6] & 0xff if isinstance(a[6], int) else 0, a[1], a[3] if isinstance(a[3], str) else ""
            if k == 0x04:
                b["ad"] = yazi
            elif k == 0x07:
                b["sanatci"] = yazi
            elif k == 0x05:
                b["album"] = yazi
            elif k == 0x0b:
                b["sure"] = int(ana)
            elif k == 0x0d:
                b["bpm"] = ana / 100.0
            elif k == 0x0f:
                b["ton"] = yazi
        try:
            s.sendall(mesaj(0xfffffffe, 0x0100, []))  # kapat
        except OSError:
            pass
        return b
