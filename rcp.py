"""RCP (Resolume Control Panel): exe'nin içinden Resolume Arena / Avenue kontrolü.

Resolume'un REST API'si (Preferences > Webserver, varsayılan port 8080) üzerinden konuşur:
klip ızgarası ve thumbnail'ler, klip / column / deck tetikleme, layer bypass / solo / opacity / volume,
composition bypass / master, TAP / RESYNC / BPM, sahne kaydı (o an çalan klipler).
Tarayıcı Resolume'a doğrudan gidemez (başka adres), istekler buradan geçer.
Pro DJ Link açıksa BPM ve barın 1. vuruşu buradan Resolume'a gider (dj_bpm / dj_vurus).
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

VARSAYILAN = {
    "host": "127.0.0.1", "port": 8080,
    "poll_ms": 250,            # çalan klipleri okuma aralığı
    "tetik": "bas",            # bas: basınca tetikle | birak: bırakınca
    "dj_bpm": True,            # BPM'i Pro DJ Link master deck'ten al
    "dj_resync": True,         # barın 1. vuruşunda RESYNC
    "dj_deck": False,          # setlist şarkısı değişince Resolume deck'ini de değiştir
    "sahneler": [{"ad": f"Sahne {i}", "klipler": []} for i in range(1, 6)],
}

_yol = None
_kilit = threading.Lock()
_ayar = None
_dj = {"bpm_son": None, "bpm_t": 0.0, "hata_t": 0.0}
_dj_durum = {"kaynak": "", "bpm": None, "vurus": None, "t": 0.0}


def dj_durum():
    """RCP sayfası için: Pro DJ Link'ten son gelen BPM / vuruş."""
    d = dict(_dj_durum)
    d["yas"] = round(time.monotonic() - d.pop("t"), 3) if d.get("vurus") else None
    if d["yas"] is not None and d["yas"] > 3:
        return {}
    return d


def kur(klasor):
    global _yol
    os.makedirs(klasor, exist_ok=True)
    _yol = os.path.join(klasor, "rcp.json")


def ayar():
    global _ayar
    with _kilit:
        if _ayar is None:
            a = json.loads(json.dumps(VARSAYILAN))
            try:
                a.update(json.load(open(_yol, encoding="utf-8")))
            except Exception:
                pass
            _ayar = a
        return json.loads(json.dumps(_ayar))


def ayar_yaz(yeni):
    global _ayar
    a = ayar()
    for k in VARSAYILAN:
        if k in yeni:
            a[k] = yeni[k]
    a["host"] = str(a["host"]).strip() or "127.0.0.1"
    try:
        a["port"] = max(1, min(65535, int(a["port"])))
    except Exception:
        a["port"] = 8080
    try:
        a["poll_ms"] = max(100, min(5000, int(a["poll_ms"])))
    except Exception:
        a["poll_ms"] = 250
    if not isinstance(a.get("sahneler"), list):
        a["sahneler"] = VARSAYILAN["sahneler"]
    with _kilit:
        _ayar = a
        try:
            json.dump(a, open(_yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:
            pass
    return a


def istek(yontem, yol, govde=b"", zaman=2.0):
    """Resolume'a istek: (kod, içerik, içerik türü). yol 'composition/...' gibi (api/v1 sonrası)."""
    a = ayar()
    yol = yol.lstrip("/")
    if not yol.startswith("api/"):
        yol = "api/v1/" + yol
    url = f"http://{a['host']}:{a['port']}/{yol}"
    r = urllib.request.Request(url, data=(govde or None) if yontem != "GET" else None, method=yontem)
    if yontem != "GET":
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=zaman) as y:
            return y.status, y.read(), y.headers.get("Content-Type") or "application/json"
    except urllib.error.HTTPError as e:
        return e.code, e.read() or b"", e.headers.get("Content-Type") or "text/plain"
    except Exception as e:
        return 502, json.dumps({"hata": f"Resolume'a ulaşılamadı ({a['host']}:{a['port']}): {e}"}, ensure_ascii=False).encode(), "application/json"


def _tempo(param, deger):
    return istek("PUT", "composition", json.dumps({"tempocontroller": {param: {"value": deger}}}).encode(), 1.0)


def bas_birak(param):
    """TAP / RESYNC gibi olay parametreleri: bas ve bırak."""
    k = _tempo(param, True)
    if 200 <= k[0] < 300:
        _tempo(param, False)
    return k


def bpm_yaz(bpm):
    bpm = max(20.0, min(500.0, float(bpm)))
    return _tempo("tempo", round(bpm, 2))


# ---- Pro DJ Link'ten gelen tempo ----
def dj_bpm(bpm):
    """Pro DJ Link master deck'in BPM'i (pitch dahil). Değişince (≥0,05) Resolume'a yazar."""
    if bpm:
        _dj_durum["bpm"] = float(bpm)
    a = ayar()
    if not a.get("dj_bpm") or not bpm:
        return
    simdi = time.monotonic()
    if simdi < _dj["hata_t"]:  # Resolume kapalıysa 5 sn bekle, döngüyü tıkamasın
        return
    son = _dj["bpm_son"]
    if son is not None and abs(son - bpm) < 0.05:
        return
    k = bpm_yaz(bpm)
    if 200 <= k[0] < 300:
        _dj["bpm_son"] = bpm
    else:
        _dj["hata_t"] = simdi + 5.0


def dj_vurus(bar_ici, kaynak=""):
    """Barın kaçıncı vuruşu (1-4). 1'de RESYNC: Resolume'un barı DJ'in barına oturur."""
    _dj_durum.update(vurus=bar_ici, t=time.monotonic(), kaynak=kaynak or _dj_durum["kaynak"])
    a = ayar()
    if not a.get("dj_resync") or bar_ici != 1 or time.monotonic() < _dj["hata_t"]:
        return
    threading.Thread(target=bas_birak, args=("resync",), daemon=True).start()
