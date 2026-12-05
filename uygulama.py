"""MP3'ü sayfaya bırak, analiz + görsel harita + grandMA3 dosyaları çıksın (yerel, tek sayfa).

Kullanım:
    python3 uygulama.py [--port 8765] [--tarayici-yok]

Tarayıcıda http://localhost:8765 açılır. Yalnızca bu bilgisayardan erişilir (127.0.0.1).
Sonuçlar bu klasördeki sonuclar/ altına yazılır; her yükleme kendi klasörüne gider.
Aynı anda tek analiz çalışır (ağır iş), diğerleri sırada bekler.
"""
import argparse
import json
import mimetypes
import os
import re
import shutil
import sys
import threading
import time
import traceback
import uuid
import unicodedata
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# exe olarak çalışırken sonuçlar exe'nin yanındaki sonuclar/ klasörüne yazılır
OUT_ROOT = os.path.join(os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else HERE, "sonuclar")
BOLUM_RENK_YOL = os.path.join(OUT_ROOT, "bolum_renkleri.json")
try:
    import serit as _serit_r
    _serit_r.bolum_renk_yukle(BOLUM_RENK_YOL)
except Exception:
    pass
MAX_BYTES = 300 * 1024 * 1024
JOBS = {}
JOBS_LOCK = threading.Lock()
RUN_LOCK = threading.Lock()  # tek analiz birden
PORT = 8765


def slug(name):
    base = os.path.splitext(os.path.basename(name))[0]
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:40] or "parca"


def ozet(an):
    r, k = an["ritim"], an["ton"]
    return {
        "dosya": an["dosya"], "sure": an["sure"], "bpm": r["bpm"], "sabit": bool(r["sabit_tempo"]),
        "olcu": len(an["olculer"]), "ton": f"{k['ad']} ({k['camelot']})", "ton_guven": round(float(k["guven"]), 2),
        "tur": [c["tur"] for c in an["tur"]["adaylar"]],
        "bolumler": [{"ad": s["ad"], "label": s["label"], "olcu": f"{s['ilk_olcu']}-{s['son_olcu']}",
                      "baslangic": s["start"], "bitis": s["end"], "nakarat": bool(s.get("nakarat"))}
                     for s in an["bolumler"]],
        "cue": len(an["isik"]["cue_listesi"]),
        "sequenceler": [{"no": q["no"], "ad": q["ad"], "olay": len(q["olaylar"])} for q in an["ma3"]["sequenceler"]],
    }


def _reaper_uygula(outdir, rp, log=None):
    """Hazır Reaper projesinden açılan şarkı: region / marker'lar ve proje saati seritler.json'a eklenir."""
    import reaper
    import serit
    fp = os.path.join(outdir, "seritler.json")
    data = serit.yukle(fp)
    reaper.proje_uygula(data, rp["parca"], rp.get("ad", ""))
    serit.kaydet(data, fp)
    if rp.get("metin"):
        with open(os.path.join(outdir, "reaper_kaynak.rpp"), "w", encoding="utf-8") as f:
            f.write(rp["metin"])
    if log:
        log(f"Reaper: {len(rp['parca']['bolgeler'])} region, {len(rp['parca']['markerlar'])} marker, "
            f"başlangıç {_tc_yazi(rp['parca']['tc_bas'])}")


def _tc_yazi(sn, fps=30):
    k = int(round(max(0.0, sn) * fps))
    f, k = k % fps, k // fps
    return f"{k // 3600 % 24:02d}:{k // 60 % 60:02d}:{k % 60:02d}:{f:02d}"


def _analiz_cocuk(path, outdir, opts, rp, slug_, q, ma3al=None):
    """AYRI İŞLEMDE çalışır: analiz, Reaper, zip, dalga ve PDF. Setlist / ses / arayüz ana işlemde kalır;
    analiz işlemciyi (Python GIL'i) ne kadar meşgul ederse etsin müzik, Dur ve setlist düğmeleri beklemez."""
    # bütün çekirdekleri almasın: ses, video, timecode ve arayüze en az 2 çekirdek kalsın (kütüphaneler yüklenmeden önce)
    _n = str(max(2, (os.cpu_count() or 4) - 2))
    for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ.setdefault(_k, _n)
    if os.name == "nt":
        try:  # analiz düşük öncelikte: işlemciyi önce setlist ve ses kullansın
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
        except Exception:
            pass
    try:
        import ses as _ses
        _cl = _ses.cocuk_hazirla("analiz")
        _cl.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {os.path.basename(path)}\n")
    except Exception:
        pass
    try:  # onnxruntime torch'tan ÖNCE yüklensin (ters sırada Windows'ta DLL çakışması: Basic Pitch'te 0xC0000005 çökme)
        import onnxruntime  # noqa: F401
    except Exception:
        pass
    if not (ma3al and not ma3al.get("analiz", True)):  # torch da çekirdek sınırına uysun (onnxruntime'dan SONRA)
        try:
            import torch
            torch.set_num_threads(int(_n))
        except Exception:
            pass
    log = lambda s: q.put(("log", str(s)))
    try:
        if ma3al and not ma3al.get("analiz", True):  # MA3'ten al, analizsiz: yalnız tempo + MA3'ten gelenler
            import serit
            log("MA3'ten al: tempo ve vuruşlar (analizsiz)")
            data = ma3al_hizli(path, outdir, ma3al)
            serit.kaydet(data, os.path.join(outdir, "seritler.json"))
            oz = _ma3al_uygula(outdir, ma3al, log)
            q.put(("bitti", {"dosya": os.path.basename(path), "sure": data["sure"], "bpm": data["bpm"], "ma3": oz}, ""))
        else:
            import analiz
            an, report = analiz.analyze(path, outdir, log=log, ma3_opts=opts)
            if rp:
                _reaper_uygula(outdir, rp, log)
            if ma3al:
                _ma3al_uygula(outdir, ma3al, log)
            g = os.path.join(outdir, "grandma3")
            shutil.make_archive(os.path.join(outdir, slug_ + "_grandma3"), "zip", g)
            q.put(("bitti", ozet(an), report))
    except Exception:
        q.put(("hata", traceback.format_exc()[-1500:]))
        return
    try:  # dalga (düzenleyici ve PDF raporu aynı önbelleği kullanır): rapor yazılmadan önce hazır olsun
        import ses
        import serit as _s
        ses.tepeler(outdir, _s.yukle(os.path.join(outdir, "seritler.json"))["mp3"])
    except Exception:
        log("Dalga çıkarılamadı: " + traceback.format_exc()[-300:])
    try:
        import pdf_rapor
        pdf_rapor.yaz(outdir)
    except Exception:
        log("PDF rapor yazılamadı: " + traceback.format_exc()[-300:])


def surec_onceligi(pid, en_dusuk):
    """Analiz işleminin önceliği: setlist çalarken en düşük (Windows IDLE), yoksa normalin altı (BELOW_NORMAL).
    Böylece müzik, video, timecode ve MIDI işlemciyi hep önce alır; analiz boşta kalan zamanda ilerler."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x0200, False, int(pid))  # PROCESS_SET_INFORMATION
            if h:
                k.SetPriorityClass(h, 0x40 if en_dusuk else 0x4000)  # IDLE / BELOW_NORMAL
                k.CloseHandle(h)
        else:
            os.setpriority(os.PRIO_PROCESS, int(pid), 19 if en_dusuk else 10)
        return True
    except Exception:
        return False


def _setlist_caliyor():
    try:
        return _MOTOR is not None and _MOTOR.durum in ("caliyor", "bekliyor")
    except Exception:
        return False


def run_job(job, path, outdir, opts, rp=None, ma3al=None):
    job["durum"] = "sirada"
    import contextlib
    # MA3'ten al (analizsiz) sıraya girmez: yalnız tempo okur, süren analizi beklemez
    with (contextlib.nullcontext() if ma3al and not ma3al.get("analiz", True) else RUN_LOCK):
        job["durum"] = "calisiyor"
        job["basladi"] = time.time()
        import multiprocessing as mp
        import queue as _queue
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        pr = ctx.Process(target=_analiz_cocuk, args=(path, outdir, opts, rp, job["slug"], q, ma3al), daemon=True)
        try:
            pr.start()
        except Exception:
            job["durum"] = "hata"
            job["hata"] = "analiz işlemi başlatılamadı: " + traceback.format_exc()[-1200:]
            job["bitti"] = time.time()
            return
        oncelik = None
        while True:
            dus = _setlist_caliyor()
            if dus != oncelik and pr.pid and surec_onceligi(pr.pid, dus):
                oncelik = dus
                job["oncelik"] = "en düşük (setlist çalıyor)" if dus else "düşük"
            try:
                m = q.get(timeout=0.5)
            except _queue.Empty:
                if not pr.is_alive():
                    break
                continue
            if m[0] == "log":
                job["log"].append(m[1])
            elif m[0] == "bitti":
                job["ozet"], job["rapor"] = m[1], m[2]
                job["durum"] = "bitti"  # sonuçlar hazır: ekranda hemen "bitti" (dalga ve PDF çocuk işlemde sürer)
                job["bitti"] = time.time()
            elif m[0] == "hata":
                job["durum"] = "hata"
                job["hata"] = m[1]
        pr.join(5)
        if job["durum"] not in ("bitti", "hata"):
            job["durum"] = "hata"
            job["hata"] = f"analiz işlemi beklenmedik şekilde kapandı (çıkış kodu {pr.exitcode})"
        job.setdefault("bitti", time.time())


_DJ_SES = (".mp3", ".wav", ".aif", ".aiff", ".flac", ".m4a", ".aac", ".ogg", ".mp4")
_DJ_BEKLEYEN = {}  # analizi süren iş -> Pro DJ Link parça anahtarı (bitince setliste eklenir, eşlenir)
_DJ_IZ = {"t": None}
_DJ_SONUC = {}  # biten / hata veren DJ Link işleri (sayfada gösterilir): iş -> {anahtar, durum, adim}


def _dj_klasorler():
    """Parça aranacak yerler: Müzik / Masaüstü / İndirilenler + takılı her sürücüdeki rekordbox USB'si (Contents) + ayardakiler."""
    import prodjlink
    ev = os.path.expanduser("~")
    l = [os.path.join(ev, x) for x in ("Music", "Müzik", "Desktop", "Masaüstü", "Downloads", "İndirilenler")]
    if sys.platform == "win32":
        import string
        for h in string.ascii_uppercase[2:]:
            for alt in ("Contents", "PIONEER", "Music", ""):
                l.append(f"{h}:\\{alt}")
    else:
        for kok in ("/media", "/mnt", "/Volumes"):
            if os.path.isdir(kok):
                l += [os.path.join(kok, x) for x in os.listdir(kok)]
    l += list(prodjlink.ornek(OUT_ROOT).ayar.get("klasorler") or [])
    gor, out = set(), []
    for x in l:
        try:
            if x and os.path.isdir(x) and os.path.realpath(x) not in gor:
                gor.add(os.path.realpath(x))
                out.append(x)
        except OSError:
            pass
    return out


def _dj_dosya_ara(dj, anahtar, sinir=10, sure_siniri=12.0):
    """Parçanın adı (ve sanatçısı) dosya adında geçen ses dosyaları, en iyi eşleşen önce."""
    import prodjlink
    bi = dj.bilgi.get(anahtar) or {}
    ad, sa = prodjlink._sade(bi.get("ad")), prodjlink._sade(bi.get("sanatci"))
    if not ad:
        return []
    kelime = [w for w in ad.split() if len(w) > 1]
    t0, out = time.monotonic(), []
    for kok in _dj_klasorler():
        for dp, dn, fn in os.walk(kok):
            if time.monotonic() - t0 > sure_siniri:
                break
            dn[:] = [d for d in dn if not d.startswith(".") and d.lower() not in ("windows", "program files", "$recycle.bin", "appdata")]
            for f in fn:
                if os.path.splitext(f)[1].lower() not in _DJ_SES:
                    continue
                y = prodjlink._sade(os.path.splitext(f)[0] + " " + os.path.basename(dp))
                if not y:
                    continue
                isabet = sum(1 for w in kelime if w in y.split())
                if isabet < max(1, len(kelime) - 1):
                    continue
                puan = isabet * 10 + (5 if sa and any(w in y for w in sa.split()) else 0) + (3 if ad in y else 0)
                out.append((puan, os.path.join(dp, f)))
    out.sort(key=lambda x: (-x[0], len(x[1])))
    return [{"yol": y, "ad": os.path.basename(y), "puan": p} for p, y in out[:sinir]]


def _dj_bekleyen_izle():
    """DJ Link'ten hazırlanan analizler bitince: setliste ekle (yoksa) ve parça anahtarıyla eşle."""
    if _DJ_IZ["t"] and _DJ_IZ["t"].is_alive():
        return

    def is_():
        import prodjlink
        while _DJ_BEKLEYEN:
            time.sleep(1.0)
            for jid, k in list(_DJ_BEKLEYEN.items()):
                jb = find_job(jid) or {}
                if jb.get("durum") == "hata" or not jb:
                    _DJ_BEKLEYEN.pop(jid, None)
                    _DJ_SONUC[jid] = {"anahtar": k, "durum": "hata", "adim": (str(jb.get("hata") or "iş bulunamadı").strip().splitlines() or [""])[-1][-200:]}
                    continue
                fp = os.path.join(jb.get("outdir") or "", "seritler.json")
                if jb.get("durum") != "bitti" or not os.path.isfile(fp):
                    continue
                try:
                    d = json.load(open(fp, encoding="utf-8"))
                    m = motor()
                    sl = json.loads(json.dumps(m.setlist))
                    pl = sl.setdefault("parcalar", [])
                    if not any(p.get("analiz") == jid for p in pl):
                        ses = os.path.join(jb["outdir"], os.path.basename(d.get("mp3") or ""))
                        pl.append({"ad": d.get("parca") or jb.get("slug"), "dosya": ses, "sure": d.get("sure") or 0,
                                   "bpm": d.get("bpm") or 0, "analiz": jid,
                                   "tc": str(len(pl) + 1).zfill(2) + ":00:00:00", "db": 0})
                        m.setlist_ayarla(sl)
                    prodjlink.ornek(OUT_ROOT).esle(k, jid, d.get("parca") or jb.get("slug"))
                    _DJ_SONUC[jid] = {"anahtar": k, "durum": "bitti", "adim": "setliste eklendi: " + str(d.get("parca") or jb.get("slug"))}
                except Exception as e:
                    print("DJ Link setliste ekleme:", e)
                    _DJ_SONUC[jid] = {"anahtar": k, "durum": "hata", "adim": f"setliste eklenemedi: {e}"[:200]}
                _DJ_BEKLEYEN.pop(jid, None)
    _DJ_IZ["t"] = threading.Thread(target=is_, daemon=True)
    _DJ_IZ["t"].start()


def new_job(name, data, opts, rp=None, ma3al=None):
    jid = f"{int(time.time())}_{slug(name)}"
    outdir = os.path.join(OUT_ROOT, jid)
    os.makedirs(outdir, exist_ok=True)
    ext = os.path.splitext(name)[1].lower()
    ext = ext if re.fullmatch(r"\.[a-z0-9]{2,5}", ext) else ".mp3"
    path = os.path.join(outdir, slug(name) + ext)
    if data is not None:
        with open(path, "wb") as f:
            f.write(data)
    job = {"id": jid, "slug": slug(name), "ad": name, "durum": "sirada", "log": [], "outdir": outdir,
           "olusturuldu": time.time()}
    with JOBS_LOCK:
        JOBS[jid] = job
    if rp:
        job["reaper"] = True
    if data is None and ma3al and ma3al.get("_ses"):  # müzik seçilmedi: timecode'un içindeki müzik
        shutil.copy(ma3al["_ses"], path)
    threading.Thread(target=run_job, args=(job, path, outdir, opts, rp, ma3al), daemon=True).start()
    return job


MA3AL_DIR = lambda: os.path.join(OUT_ROOT, ".ma3al")


def ma3_tc_cek(tc_no, bekle=25.0):
    """MA3'ten TC al: konsola timecode'u kütüphaneye dışa aktarmasını söyler (OSC), XML'i okur, sonucu ve içindeki müziği
    sonuclar/.ma3al/<anahtar>/ altına koyar. onPC bu bilgisayarda olmalı (XML onun kütüphanesine yazılır)."""
    import ma3_al
    import ma3_canli
    tc_no = int(tc_no)
    kut = ma3_canli.ma3_kutuphane()
    if not kut:
        raise ValueError("Bu bilgisayarda grandMA3 onPC kütüphanesi yok (ProgramData\\MALightingTechnology\\gma3_library). "
                         "MA3'ten al için onPC bu bilgisayarda çalışmalı.")
    c = motor().ayar["ma3"]
    if not c.get("ip"):
        raise ValueError("Konsol IP'si boş: Ayarlar > grandMA3 canlı bağlantı (OSC) > Konsol / onPC IP (onPC bu bilgisayardaysa 127.0.0.1)")
    kdir = os.path.join(kut, "datapools", "timecodes")
    os.makedirs(kdir, exist_ok=True)
    dosya = f"muzikanaliz_al_{tc_no}"
    fp = os.path.join(kdir, dosya + ".xml")
    if os.path.exists(fp):
        os.remove(fp)  # eski dışa aktarım okunmasın
    d = kdir.replace("\\", "/").replace("'", "").rstrip("/") + "/"
    bg = ma3_canli.Baglanti(c["ip"], int(c.get("port") or 8000), c.get("prefix", "gma3"))
    bg.komutlar([ma3_canli._lua(
        f"local o=DataPool().Timecodes[{tc_no}] if not o then Printf('MuzikAnaliz: timecode {tc_no} yok') return end "
        f"local ok,r=pcall(function() return o:Export('{d}','{dosya}.xml') end) "
        f"if not (ok and r) then Cmd('Export Timecode {tc_no} \\034{dosya}\\034 /nc') end "
        f"Printf('MuzikAnaliz: timecode {tc_no} disa aktarildi')")])
    t0, boy = time.time(), -1
    while time.time() - t0 < bekle:  # dosya yazılıp boyu sabitlenene kadar
        if os.path.isfile(fp):
            b = os.path.getsize(fp)
            if b > 0 and b == boy:
                break
            boy = b
        time.sleep(0.5)
    else:
        raise ValueError(f"Timecode {tc_no} gelmedi ({int(bekle)} sn). Konsolda timecode {tc_no} var mı, Ayarlar'daki IP doğru mu?")
    return ma3_tc_ac(fp, tc_no)


def ma3_tc_ac(xml, tc_no):
    """XML'i okuyup sonucu saklar: {anahtar, ad, muzik, ozet}."""
    import ma3_al
    tc = ma3_al.oku(xml)
    if not tc["trackler"] and not tc["markerlar"]:
        raise ValueError("timecode boş: sequence track'i ya da marker yok")
    kok = MA3AL_DIR()
    os.makedirs(kok, exist_ok=True)
    for f in os.listdir(kok):  # bir günden eski alımlar silinsin
        try:
            if time.time() - os.path.getmtime(os.path.join(kok, f)) > 86400:
                shutil.rmtree(os.path.join(kok, f), ignore_errors=True)
        except OSError:
            pass
    anahtar = f"{int(time.time() * 1000)}_{int(tc_no)}"
    d = os.path.join(kok, anahtar)
    os.makedirs(d)
    ses = tc.pop("ses")
    muzik = None
    if ses and ses["veri"]:
        muzik = os.path.basename(ses["dosya"]) or "muzik.mp3"
        with open(os.path.join(d, "muzik" + (os.path.splitext(muzik)[1].lower() or ".mp3")), "wb") as f:
            f.write(ses["veri"])
    ad = re.sub(r"\s+TC$", "", tc["ad"].strip()) or f"Timecode {tc_no}"
    tc.update({"tc_no": int(tc_no), "parca": ad, "muzik": muzik})
    try:  # show hafızası: bu timecode'un sequence'leri (Show taşı > Konsoldan oku bunları okur)
        sh = _show_oku()
        sh["tc_seq"] = list(dict.fromkeys(str(t["seq"]) for t in tc["trackler"] if str(t.get("seq") or "").strip()))
        sh["tc_no"] = int(tc_no)
        _show_yaz(sh)
    except Exception:
        pass
    with open(os.path.join(d, "tc.json"), "w", encoding="utf-8") as f:
        json.dump(tc, f, ensure_ascii=False)
    oz = {"serit": len([t for t in tc["trackler"] if t["olaylar"]]), "olay": sum(1 for t in tc["trackler"] for e in t["olaylar"] if e[1] != "Off"),
          "bolum": len(tc["markerlar"])}
    return {"anahtar": anahtar, "ad": ad, "muzik": muzik, "ozet": oz, "sure": tc["sure"]}


def ma3al_yukle(anahtar):
    if not re.fullmatch(r"\d+_\d+", str(anahtar or "")):
        return None, None
    d = os.path.join(MA3AL_DIR(), anahtar)
    try:
        tc = json.load(open(os.path.join(d, "tc.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    ses = next((os.path.join(d, f) for f in os.listdir(d) if f.startswith("muzik.")), None)
    return tc, ses


def ma3al_hizli(path, outdir, tc):
    """Analizsiz açılış: yalnız tempo / vuruşlar (dalga ve ızgara için), şeritler ve bölümler MA3'ten."""
    import numpy as np
    import librosa
    import ses
    import serit
    sr = 22050
    y = ses.oku(path, sr, mono=True)
    sure = round(len(y) / sr, 2)
    try:
        tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
        bpm = float(np.atleast_1d(tempo)[0]) or 120.0
        beats = [round(float(b), 3) for b in beats]
    except Exception:
        bpm, beats = 120.0, []
    if not beats:
        beats = [round(i * 60.0 / bpm, 3) for i in range(int(sure * bpm / 60))]
    # exe'nin kendi cue adlarında ölçü numarası var ("nakarat 2 olcu 67"): tempo ve ölçü başları onlardan (beat_track
    # hızlı şarkıda yarı / 2/3 tempo bulabiliyor; ızgara cue adlarıyla tutmuyordu)
    nok = []
    for tr in tc.get("trackler") or []:
        for t, tus, cad, _ in tr.get("olaylar") or []:
            m = re.search(r"olcu (\d+)", str(cad or ""))
            if m:
                nok.append((int(m.group(1)), float(t)))
    nok = sorted(set(nok))
    if len(nok) >= 3 and nok[-1][0] > nok[0][0]:
        xs = np.array([n for n, _ in nok], float)
        ys = np.array([t for _, t in nok], float)
        olcu, bas0 = np.polyfit(xs, ys, 1)  # ölçü süresi, 0. ölçünün zamanı
        if 0.8 < olcu < 6 and float(np.max(np.abs(ys - (olcu * xs + bas0)))) < olcu * 0.3:
            bpm = float(4 * 60.0 / olcu)
            b0 = bas0 + olcu  # 1. ölçü
            while b0 - olcu / 4 > 0:
                b0 -= olcu / 4
            beats = [round(float(b0 + i * olcu / 4), 3) for i in range(int((sure - b0) / (olcu / 4)) + 1)]
            bars = [round(float(bas0 + k * olcu), 3) for k in range(1, int((sure - bas0) / olcu) + 1)]
            return _ma3al_veri(path, tc, sure, bpm, beats, bars)
    return _ma3al_veri(path, tc, sure, bpm, beats, beats[::4])


def _ma3al_veri(path, tc, sure, bpm, beats, bars):
    import serit
    data = {"surum": serit.SURUM, "parca": tc.get("parca") or os.path.splitext(os.path.basename(path))[0],
            "mp3": os.path.abspath(path), "sure": sure, "bpm": round(bpm, 2), "olcu_basina_vurus": 4,
            "vuruslar": beats, "olcu_baslari": bars,
            "bolumler": [{"ad": "parca", "etiket": "groove", "bas": 0.0, "bit": sure, "enerji": 5, "ilk_olcu": 1}],
            "enerji": [], "seritler": [], "ma3": {"seq_base": 101, "tc_no": int(tc.get("tc_no") or 101), "bitis": "off"},
            "katman_v": 4, "adaylar": [], "bloklar": [], "kanallar": []}
    return data


def _ma3al_uygula(outdir, ma3al, log=None):
    import ma3_al
    import serit
    fp = os.path.join(outdir, "seritler.json")
    data = serit.yukle(fp)
    oz = ma3_al.uygula(data, ma3al, ma3al.get("tc_no"))
    serit.kaydet(data, fp)
    try:
        import ma3_canli
        ma3_canli.gonderilmis_say(outdir, data)
    except Exception:
        pass
    if log:
        log(f"MA3'ten: {oz['serit']} şerit, {oz['olay']} olay, {oz['bolum']} bölüm (timecode {ma3al.get('tc_no')})")
    return oz


def find_job(jid):
    """Bellekte yoksa (uygulama yeniden başlatıldıysa) sonuclar/ klasöründen bul."""
    job = JOBS.get(jid)
    if job:
        return job
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", jid or ""):
        return None
    outdir = os.path.join(OUT_ROOT, jid)
    if os.path.isfile(os.path.join(outdir, "seritler.json")):
        job = {"id": jid, "ad": jid, "slug": jid.split("_", 1)[-1], "outdir": outdir, "durum": "bitti", "log": []}
        return job
    return None


def peaks(outdir, data):
    """Düzenleyicideki dalga için saniyede 100 tepe değeri (önbellekli)."""
    import ses
    return ses.tepeler(outdir, data["mp3"])


def regenerate(job):
    """seritler.json'dan grandMA3 klasörü, zip ve Reaper projesi yeniden üretilir."""
    import ma3
    import reaper
    import serit
    outdir = job["outdir"]
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    ma3.write_spec(spec, outdir)
    shutil.make_archive(os.path.join(outdir, job["slug"] + "_grandma3"), "zip", os.path.join(outdir, "grandma3"))
    reaper.yaz(data, os.path.join(outdir, os.path.splitext(os.path.basename(data["mp3"] or job["slug"]))[0] + ".rpp"))
    try:
        import tc_gorsel
        tc_gorsel.ciz(data, spec, os.path.join(outdir, "timecode_gorunum.png"), mp3=data.get("mp3"))
    except Exception as e:
        print("timecode görünümü çizilemedi:", e)
    try:
        import blok_gorsel
        if "bloklar" not in data:
            data["bloklar"] = serit.bloklar(data)
        blok_gorsel.ciz(data, os.path.join(outdir, "bloklar.png"))
    except Exception as e:
        print("bloklar haritası çizilemedi:", e)
    try:
        import pdf_rapor
        pdf_rapor.yaz(outdir)
    except ImportError:
        pass
    n_ev = sum(len(s["olaylar"]) for s in spec["sequenceler"])
    return f"{len(spec['sequenceler'])} sequence, {n_ev} timecode olayı"


_MOTOR = None
_UI = {}  # açık arayüz sayfaları: id -> son işaret zamanı
_UI_KILIT = threading.Lock()


def _ui_isaret(sid, gule):
    """Arayüz sayfaları 2 sn'de bir 'merhaba' der. Son sayfa düzgünce kapatılınca ('güle güle') ve 5 sn içinde
    yenisi açılmazsa (sayfa yenileme değilse) müzik durur, sahne penceresi kapanır. Tarayıcı çökerse 'güle güle'
    gelmez: gösteri ortasında müzik kesilmesin diye o durumda dokunulmaz."""
    with _UI_KILIT:
        if gule:
            _UI.pop(sid, None)
        else:
            _UI[sid] = time.time()
    if not gule:
        return

    def kontrol():
        with _UI_KILIT:
            canli_var = any(time.time() - t < 6 for t in _UI.values())
        if canli_var or _MOTOR is None:
            return
        try:
            if _MOTOR.durum in ("caliyor", "duraklat", "bekliyor"):
                _MOTOR.komut("dur")
        except Exception as e:
            print("kapanışta müzik durdurulamadı:", e)
        try:
            __import__("sahne").kapat()
        except Exception:
            pass
    threading.Timer(5.0, kontrol).start()
_BILGI = {}
RPP = {}  # çözülmüş Reaper projeleri (müzik yüklenene kadar)


def _rpp_parca(rid, sira):
    pr = RPP.get(str(rid or ""))
    if not pr:
        return None
    try:
        n = int(sira or 1)
    except ValueError:
        n = 1
    p = next((x for x in pr["parcalar"] if x["sira"] == n), None)
    return {"parca": p, "ad": pr["ad"], "metin": pr["metin"]} if p else None


def _rpp_yol(f):
    """.rpp'deki müzik yolu bu bilgisayarda var mı (tam yol). Göreli yol tarayıcıdan bilinemez: müzik sürüklenmeli."""
    f = (f or "").strip()
    if f and os.path.isabs(f) and os.path.isfile(f):
        return f
    return None
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")


def _video_yani(ses):
    """Analizde ses wav'a çevrilir; aynı klasörde aynı adlı video (mp4 ...) varsa onu döndürür."""
    kok = os.path.splitext(ses)[0]
    for e in VIDEO_EXT:
        for x in (e, e.upper()):
            if os.path.isfile(kok + x):
                return kok + x
    return ""


def _sira_oku():
    try:
        return [str(x) for x in json.load(open(os.path.join(OUT_ROOT, "sira.json"), encoding="utf-8"))]
    except Exception:
        return []


def sarki_bilgi(jid):
    """Analiz klasöründen kısa bilgi (seritler.json değişmedikçe önbellekten)."""
    outdir = os.path.join(OUT_ROOT, jid)
    fp = os.path.join(outdir, "seritler.json")
    try:
        mt = os.path.getmtime(fp)
    except OSError:
        return None
    c = _BILGI.get(jid)
    if c and c[0] == mt:
        return c[1]
    d = json.load(open(fp, encoding="utf-8"))
    ton = ""
    try:
        t = json.load(open(os.path.join(outdir, "sonuc.json"), encoding="utf-8")).get("ton") or {}
        ton = f"{t.get('ad', '')} ({t.get('camelot', '')})" if t else ""
    except Exception:
        pass
    ses = os.path.basename(d.get("mp3") or "")
    b = {"id": jid, "ad": d.get("parca") or jid.split("_", 1)[-1], "bpm": d.get("bpm"), "sure": d.get("sure"), "ton": ton,
         "bolum": len(d.get("bolumler") or []), "serit": len(d.get("seritler") or []),
         "olay": sum(len(x.get("olaylar") or []) for x in d.get("seritler") or []),
         "blok": len(d.get("bloklar") or []), "karar": sum(1 for x in d.get("bloklar") or [] if x.get("karar")),
         "kilit": bool(d.get("kilit")),
         "video": os.path.splitext(ses)[1].lower() in VIDEO_EXT or bool(_video_yani(os.path.join(outdir, ses))), "zaman": int(jid.split("_")[0]) if jid.split("_")[0].isdigit() else 0}
    _BILGI[jid] = (mt, b)
    return b


def dosya_gonder(h, fp):
    """Dosyayı gönderir; ses/videoda Range desteği (ileri-geri atlama)."""
    ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
    size = os.path.getsize(fp)
    rng = re.match(r"bytes=(\d*)-(\d*)", h.headers.get("Range") or "")
    with open(fp, "rb") as f:
        if rng:
            a = int(rng.group(1) or 0)
            b = int(rng.group(2)) if rng.group(2) else size - 1
            b = min(b, a + 8 * 2**20, size - 1)  # parça parça (büyük video belleği doldurmasın)
            f.seek(a)
            return h.send(206, f.read(b - a + 1), ctype, {"Content-Range": f"bytes {a}-{b}/{size}", "Accept-Ranges": "bytes"})
        return h.send(200, f.read(), ctype, {"Accept-Ranges": "bytes"})



def motor():
    global _MOTOR
    if _MOTOR is None:
        import canli
        _MOTOR = canli.Motor(os.path.join(OUT_ROOT, "canli"))
        sl = _MOTOR.setlist
        if _bpm_doldur(sl):
            _MOTOR.setlist_ayarla(sl)
    return _MOTOR


def _bpm_doldur(sl):
    """BPM'i boş olan setlist şarkılarına analizdeki BPM'i yazar. Değişiklik olduysa True."""
    deg = False
    for p in (sl or {}).get("parcalar", []):
        if not p.get("analiz"):
            continue
        v = _video_yani(p.get("dosya") or "") if os.path.splitext(p.get("dosya") or "")[1].lower() == ".wav" else ""
        if v:  # eski kayıt: videonun wav'ı eklenmiş, görüntü yoktu
            p["dosya"] = v
            deg = True
        job = find_job(str(p["analiz"]))
        fp = os.path.join(job["outdir"], "seritler.json") if job else ""
        try:  # TIME SHIFT: müzik ofseti setlist çalmasına (müzik geriden başlar, TC aynı)
            import serit as _sr
            mo = _sr.zaman(json.load(open(fp, encoding="utf-8")))[0]
        except Exception:
            mo = float(p.get("ofset") or 0)
        if abs(float(p.get("ofset") or 0) - mo) > 1e-4:
            p["ofset"] = mo
            deg = True
        if float(p.get("bpm") or 0) > 0:
            continue
        fp = os.path.join(job["outdir"], "seritler.json") if job else ""
        try:
            b = float(json.load(open(fp, encoding="utf-8")).get("bpm") or 0)
        except Exception:
            b = 0
        if b > 0:
            p["bpm"] = round(b, 2)
            deg = True
    return deg


def _setlist_ofset(jid, mo):
    """Düzenleyicide kaydedilen müzik ofseti, o şarkının setlistteki bütün satırlarına hemen geçer."""
    m = _MOTOR
    if m is None:
        return
    sl = json.loads(json.dumps(m.setlist))
    deg = False
    for p in sl.get("parcalar", []):
        if p.get("analiz") == jid and abs(float(p.get("ofset") or 0) - mo) > 1e-4:
            p["ofset"] = mo
            deg = True
    if deg:
        m.setlist_ayarla(sl)


# Düzenleyicide çalınan şarkı (setlist değil): video önizlemesi ve sahne ekranı onu da gösterir
_DUZ = {"jid": "", "konum": 0.0, "cal": False, "video": "", "t": 0.0}


def _setlist_tc_no(jid, tc):
    """MA3'e gönderilen timecode no'su, o şarkının setlistteki satırlarına yazılır (Auto play bunu seçer)."""
    m = _MOTOR
    if m is None or not jid:
        return
    sl = json.loads(json.dumps(m.setlist))
    deg = False
    for p in sl.get("parcalar", []):
        if p.get("analiz") == jid and str(p.get("tc_no") or "") != str(tc):
            p["tc_no"] = int(tc)
            deg = True
    if deg:
        m.setlist_ayarla(sl)


def _setlist_tc(jid):
    """Şarkı setlistte ise Out TC'si (MA3 timecode'u bu saatten LTC ile başlasın); değilse None."""
    try:
        for p in motor().setlist.get("parcalar") or []:
            if p.get("analiz") == jid and p.get("tc"):
                return p["tc"]
    except Exception:
        pass
    return None


def canli_get(h, ad):
    import canli
    if ad == "bolum_renk":  # bölüm renkleri (bütün şarkılarda ortak)
        import serit
        return h.send(200, json.dumps({"renk": serit.BOLUM_RENK, "varsayilan": serit.VARSAYILAN_BOLUM_RENK}))
    if ad == "duzenleyici":
        d = dict(_DUZ, yas=round(time.time() - _DUZ["t"], 3))
        d.pop("t", None)
        return h.send(200, json.dumps(d, ensure_ascii=False))
    m = motor()
    if ad == "durum":
        return h.send(200, json.dumps(m.durum_json(), ensure_ascii=False))
    if ad == "cihazlar":
        return h.send(200, json.dumps(canli.cihazlar(ag=True), ensure_ascii=False))
    if ad.startswith("medya:"):  # setlistteki dosya (video penceresi için)
        it = m._oge(int(ad.split(":")[1]))
        if not it or not os.path.isfile(it["dosya"]):
            return h.send(404, '{"hata":"yok"}')
        return dosya_gonder(h, it["dosya"])
    if ad == "ltc_test.wav":  # dış senkron denemesi: 01:00:00:00'dan başlayan 4 dk LTC (kare hızı ayardaki gibi)
        import io, wave, ltc
        import numpy as np
        fps = int(m.ayar.get("fps") or 25)
        x = ltc.uret(3600.0, 240.0, fps=fps, sr=48000, genlik=0.5)
        bf = io.BytesIO()
        with wave.open(bf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        return h.send(200, bf.getvalue(), "audio/wav",
                      {"Content-Disposition": f'attachment; filename="ltc_test_01h_{fps}fps.wav"'})
    if ad == "ayar":
        import canli
        tc_ana = [canli.sarki_tc_no(m.kok, p.get("analiz") or "") for p in m.setlist.get("parcalar") or []]  # TC no boşsa gri görünen
        return h.send(200, json.dumps({"ayar": m.ayar, "setlist": m.setlist, "setlistler": m.setlistler(), "tc_ana": tc_ana},
                                      ensure_ascii=False))
    return h.send(404, '{"hata":"yok"}')


def canli_post(h, ad, q, body):
    if ad == "bolum_renk":
        import serit
        try:
            j = json.loads(body or b"{}")
        except ValueError:
            j = {}
        return h.send(200, json.dumps({"renk": serit.bolum_renk_kaydet(BOLUM_RENK_YOL, j.get("renk") or {})}))
    if ad == "duzenleyici":  # düzenleyici çalıyor / durdu / atladı
        try:
            j = json.loads(body or b"{}")
        except ValueError:
            j = {}
        _DUZ.update(jid=str(j.get("jid") or ""), konum=float(j.get("konum") or 0), cal=bool(j.get("cal")),
                    video=str(j.get("video") or ""), t=time.time())
        return h.send(200, '{"ok":true}')
    m = motor()
    if ad == "dosya":  # setliste dışarıdan ses / video dosyası
        d = os.path.join(OUT_ROOT, "canli", "dosyalar")
        os.makedirs(d, exist_ok=True)
        isim = q.get("ad") or "parca.mp3"
        ext = os.path.splitext(isim)[1].lower()
        ext = ext if re.fullmatch(r"\.[a-z0-9]{2,5}", ext) else ".mp3"
        fp = os.path.join(d, slug(isim) + ext)
        with open(fp, "wb") as f:
            f.write(body)
        return h.send(200, json.dumps({"dosya": fp, "ad": os.path.splitext(isim)[0]}, ensure_ascii=False))
    j = json.loads(body.decode("utf-8") or "{}") if body else {}
    if ad == "komut":
        m.komut(j.get("k"), j.get("d"))
    elif ad == "ayar":
        m.ayarla(j)
    elif ad == "ses":
        m.ses_ac()
    elif ad == "setlist":
        _bpm_doldur(j)
        m.setlist_ayarla(j)
    elif ad == "setlist_kaydet":
        j = {"ad": m.setlist_ad_kaydet(str(j.get("ad") or ""))}
    elif ad == "setlist_ac":
        m.setlist_ac(str(j.get("ad") or ""))
        if _bpm_doldur(m.setlist):
            m.setlist_ayarla(m.setlist)
    elif ad in ("ma3_test", "ma3_gonder"):  # grandMA3'e ağdan (OSC) canlı komut
        import ma3_canli
        c = m.ayar["ma3"]
        if not c.get("ip"):
            return h.send(400, json.dumps({"hata": "Konsol IP'si boş: Ayarlar > grandMA3 canlı bağlantı (OSC) > Konsol / onPC IP (onPC bu bilgisayardaysa 127.0.0.1)"}, ensure_ascii=False))
        bg = ma3_canli.Baglanti(c["ip"], int(c.get("port") or 8000), c.get("prefix", "gma3"))
        if ad == "ma3_test":  # sequence / timecode yazmaz: masadan cevap ister, MA3 ekranında kutu açar
            geldi, notu = ma3_canli.baglanti_testi(bg, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2))
            return h.send(200, json.dumps({"ozet": ("✓ " if geldi else "⚠ ") + notu, "geldi": geldi, "adet": 2, "komutlar": [],
                                           "adres": f"{bg.adres} → {c['ip']}:{bg.hedef[1]}"}, ensure_ascii=False))
        else:
            job = find_job(str(j.get("id") or ""))
            if not job:
                return h.send(404, '{"hata":"analiz bulunamadı"}')
            kl, spec = ma3_canli.sarki_komutlari(job["outdir"])
            kl = ["ClearAll"] + kl  # programmer'da açık kalan değer (preset vb.) cue'lara yazılmasın
            ozet = f"{len(spec['sequenceler'])} sequence gönderildi"
        n, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.06)
        if gnot:
            ozet += " · ⚠ " + gnot
        return h.send(200, json.dumps({"ozet": ozet, "adet": n, "komutlar": kl, "adres": f"{bg.adres} → {c['ip']}:{bg.hedef[1]}"},
                                      ensure_ascii=False))
    elif ad == "analiz":  # analiz edilmiş şarkıyı setliste ekle
        job = find_job(str(j.get("id") or ""))
        fp = os.path.join(job["outdir"], "seritler.json") if job else ""
        if not os.path.isfile(fp):
            return h.send(404, '{"hata":"analiz bulunamadı"}')
        data = json.load(open(fp, encoding="utf-8"))
        ses = os.path.join(job["outdir"], os.path.basename(data.get("mp3") or ""))
        ses = _video_yani(ses) or ses  # mp4 analiz edildiyse setliste videonun kendisi gider (görüntü + ses)
        rp = data.get("reaper") or {}
        return h.send(200, json.dumps({"dosya": ses, "ad": data.get("parca") or job["slug"], "sure": data.get("sure"),
                                       "bpm": data.get("bpm") or 0, "analiz": job["id"],
                                       # Reaper projesinden geldiyse: projedeki saat (MA3'teki hazır timecode'larla aynı)
                                       "tc": _tc_yazi(rp["tc_bas"], int(m.ayar.get("fps") or 30)) if rp.get("tc_bas") is not None else None,
                                       "fps_proje": rp.get("fps"), "fps": int(m.ayar.get("fps") or 30)},
                                      ensure_ascii=False))
    else:
        return h.send(404, '{"hata":"yok"}')
    out = m.durum_json()
    out["cevap"] = j
    return h.send(200, json.dumps(out, ensure_ascii=False))


_EFEKT_KILIT = threading.Lock()


def _kutu_yol():
    return os.path.join(OUT_ROOT, "canli", "kutular.json")


def _show_yol(ad="show.json"):
    return os.path.join(OUT_ROOT, "canli", ad)


def _show_oku():
    try:
        return json.load(open(_show_yol(), encoding="utf-8"))
    except Exception:
        return {}


def _show_yaz(sh):
    os.makedirs(os.path.dirname(_show_yol()), exist_ok=True)
    json.dump(sh, open(_show_yol(), "w", encoding="utf-8"), ensure_ascii=False)


def _show_seqler():
    """Okunacak sequence'ler: son MA3'ten TC al'ın track'leri + recipe yazılmış sequence'ler."""
    sh = _show_oku()
    return list(dict.fromkeys([str(s) for s in (sh.get("tc_seq") or [])] + [str(s) for s in (sh.get("recipe_seq") or [])]))


def _show_plan(ic):
    import show_tasi
    try:
        rig = json.load(open(_rig_yol(), encoding="utf-8"))
    except Exception:
        rig = {}
    dolu = [int(p.get("no")) for p in rig.get("presetler") or [] if str(p.get("havuz")) == "21" and str(p.get("no") or "").isdigit()]
    try:
        dolu += [int(k.get("preset")) for k in json.load(open(_kutu_yol(), encoding="utf-8")).get("kutular") or []
                 if str(k.get("preset") or "").isdigit() and str(k.get("havuz") or 21) == "21"]
    except Exception:
        pass
    return show_tasi.plan(ic, rig.get("gruplar") or [], dolu_preset=dolu)


def _show_cue_kaydet(ic, yaz=True):
    """Okunan cue içeriğini saklar; plan + eşitle farkı döner. Hafıza boşsa (ilk okuma) konsoldaki hal hafızaya alınır."""
    import show_tasi
    sh = _show_oku()
    if yaz:
        os.makedirs(os.path.dirname(_show_yol()), exist_ok=True)
        json.dump(ic, open(_show_yol("cue_icerik.json"), "w", encoding="utf-8"), ensure_ascii=False)
        if not sh.get("cue_iz"):
            sh["cue_iz"] = show_tasi.hafiza_guncelle({}, ic)
            _show_yaz(sh)
    seqler = {k: {"ad": v.get("ad"), "cue": len(v.get("cueler") or {})} for k, v in ic.items() if not k.startswith("_")}
    return {"seqler": seqler, "yok": ic.get("_yok") or [], "plan": _show_plan(ic), "fark": show_tasi.esitle(sh.get("cue_iz") or {}, ic)}


def _rig_yol():
    return os.path.join(OUT_ROOT, "canli", "rig.json")


def _sahne3d_yol():
    return os.path.join(OUT_ROOT, "canli", "sahne3d.json")


def mvr_yukle(veri, ad=""):
    """MVR -> rig.json (gruplar, tipler; konsoldan okunmuş gibi) + sahne3d.json (fikstürlerin 3D yeri, ışın açısı)."""
    import ma3_canli
    import mvr
    r = mvr.oku(veri)
    if not r["fikstur"]:
        raise ValueError("MVR'de fikstür yok")
    tipler = {k: dict(v, yetenek=ma3_canli.yetenek(v["ozellik"])) for k, v in r["tipler"].items()}
    gruplar = ma3_canli.rig_tamamla(r["gruplar"], r["tipler"])
    ma3_canli.SON_TIP.clear()
    ma3_canli.SON_TIP.update(tipler)
    os.makedirs(os.path.dirname(_rig_yol()), exist_ok=True)
    lay = mvr.layoutlar(r["fikstur"])
    ma3_canli.SON_LAYOUT[:] = lay
    rig = {"gruplar": gruplar, "presetler": [], "layoutlar": lay, "tipler": tipler, "zaman": time.time(), "kaynak": "mvr", "mvr_ad": ad}
    json.dump(rig, open(_rig_yol(), "w", encoding="utf-8"), ensure_ascii=False)
    sahne = {"ad": ad, "fikstur": r["fikstur"], "truss": r["truss"], "katmanlar": r["katmanlar"], "zaman": time.time()}
    json.dump(sahne, open(_sahne3d_yol(), "w", encoding="utf-8"), ensure_ascii=False)
    return dict(rig, sahne3d=sahne)


def _dimmersiz_yukle(efekt, gruplar=None):
    """Konsoldan çekilen gruplardan Dimmer kanalı olmayanlar (sade RGB): efekt parlaklığı renge işler."""
    if gruplar is None:
        try:
            gruplar = json.load(open(_rig_yol(), encoding="utf-8")).get("gruplar") or []
        except Exception:
            gruplar = []
    efekt.DIMMERSIZ = {str(x).strip().lower() for g in gruplar if g.get("dimmersiz") for x in (g.get("no"), g.get("ad")) if x}
    efekt.GRUP_FIX = {str(x).strip().lower(): g.get("fikstur") or [] for g in gruplar for x in (g.get("no"), g.get("ad")) if x}
    try:
        efekt.TIP_OZ = json.load(open(_rig_yol(), encoding="utf-8")).get("tipler") or {}
    except Exception:
        efekt.TIP_OZ = dict(getattr(__import__("ma3_canli"), "SON_TIP", {}) or {})
    # MVR'den gelen gruplar konsolda yok olabilir: seçim "Group" yerine fikstür listesiyle (MVR FixtureID = MA3 Fixture ID)
    efekt.MVR_GRUP = {str(x).strip().lower(): g["fikstur"] for g in gruplar if g.get("kaynak") == "mvr" and g.get("fikstur")
                      for x in (g.get("no"), g.get("ad")) if x}


def ma3_efekt_post(h, kind, job, fp, j):
    """Düzenleyiciden MA3'e canlı: efekt (programmer), konsoldan grup okuma, değişen şeritleri timecode'a yazma."""
    import ma3_canli
    import efekt
    import efekt_hazir
    c = motor().ayar["ma3"]
    islem = str(j.get("islem") or "")
    if kind == "efekt" and islem == "rig":  # kayıtlı grup bilgisi (konsola gitmez)
        try:
            rig = json.load(open(_rig_yol(), encoding="utf-8"))
        except Exception:
            rig = {"gruplar": []}
        import serit
        spec = serit.ma3_spec(serit.yukle(fp))
        seqler = {(q.get("satir") or q["ad"]): q["no"] for q in spec["sequenceler"]}
        try:
            rig["sahne3d"] = json.load(open(_sahne3d_yol(), encoding="utf-8"))
        except (OSError, ValueError):
            pass
        return h.send(200, json.dumps(dict(rig, ip=c.get("ip", ""), seqler=seqler, bpm_master=c.get("bpm_master") or "", tc_no=c.get("tc_no") or spec["tc_no"],
                                                hazir=efekt.HAZIR, renk_cs=efekt_hazir.RENK_CS),
                                      ensure_ascii=False))
    if kind == "efekt" and islem == "show_bilgi":  # Show taşı ekranı: kutular + recipe sequence'leri (konsola gitmez)
        try:
            kt = json.load(open(_kutu_yol(), encoding="utf-8")).get("kutular") or []
        except Exception:
            kt = []
        try:
            sh = json.load(open(os.path.join(os.path.dirname(_kutu_yol()), "show.json"), encoding="utf-8"))
        except Exception:
            sh = {}
        return h.send(200, json.dumps({"kutular": kt, "recipe_seq": sh.get("recipe_seq") or [], "eslesme": sh.get("eslesme") or {}}, ensure_ascii=False))
    if kind == "efekt" and islem == "esitle_uygula":  # eşitle onayı: konsoldaki hal hafızaya (çatışmada seçilen taraf)
        import show_tasi
        try:
            ic = json.load(open(_show_yol("cue_icerik.json"), encoding="utf-8"))
        except Exception:
            return h.send(400, json.dumps({"hata": "Önce konsoldan oku"}, ensure_ascii=False))
        sh = _show_oku()
        sh["cue_iz"] = show_tasi.hafiza_guncelle(sh.get("cue_iz") or {}, ic, j.get("secim") or {})
        _show_yaz(sh)
        return h.send(200, json.dumps({"ok": True, "adet": len(sh["cue_iz"]),
                                       "fark": show_tasi.esitle(sh["cue_iz"], ic)}, ensure_ascii=False))
    if kind == "efekt" and islem == "show_cue":  # son okunan cue içeriği (konsola gitmez)
        try:
            ic = json.load(open(_show_yol("cue_icerik.json"), encoding="utf-8"))
        except Exception:
            return h.send(200, json.dumps({"bos": True, "seqler": _show_seqler()}, ensure_ascii=False))
        return h.send(200, json.dumps(_show_cue_kaydet(ic, yaz=False), ensure_ascii=False))
    if kind == "efekt" and islem == "show_eslesme_kaydet":
        sy = os.path.join(os.path.dirname(_kutu_yol()), "show.json")
        try:
            sh = json.load(open(sy, encoding="utf-8"))
        except Exception:
            sh = {}
        sh["eslesme"] = j.get("eslesme") or {}
        os.makedirs(os.path.dirname(sy), exist_ok=True)
        json.dump(sh, open(sy, "w", encoding="utf-8"), ensure_ascii=False)
        return h.send(200, json.dumps({"ok": True}))
    if kind == "efekt" and islem in ("sfx_plan", "sfx_profiller"):  # SFX önizleme: desen planı (konsola gitmez)
        import sfx
        import serit
        if islem == "sfx_profiller":
            return h.send(200, json.dumps({"profiller": sfx.PROFILLER, "tur_profil": sfx.TUR_PROFIL}, ensure_ascii=False))
        data = serit.yukle(fp)
        cfg = j.get("cfg") or ((data.get("sfx") or {}).get(str(j.get("tur") or "flame")) or {})
        return h.send(200, json.dumps(sfx.plan(cfg, float(data.get("bpm") or 120)), ensure_ascii=False))
    if kind == "efekt" and islem in ("kutu_liste", "kutu_kaydet", "kn_kutu_liste", "kn_kutu_kaydet"):  # efekt / kinetik kutuları: bütün projelerde ortak, konsola gitmez
        ky = _kutu_yol() if not islem.startswith("kn_") else os.path.join(os.path.dirname(_kutu_yol()), "kinetik_kutular.json")
        if islem.endswith("kutu_kaydet"):
            kt = [k for k in (j.get("kutular") or []) if isinstance(k, dict)][:500]
            os.makedirs(os.path.dirname(ky), exist_ok=True)
            tmp = ky + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"kutular": kt}, f, ensure_ascii=False)
            os.replace(tmp, ky)
        try:
            kt = json.load(open(ky, encoding="utf-8")).get("kutular") or []
        except Exception:
            kt = []
        return h.send(200, json.dumps({"kutular": kt}, ensure_ascii=False))
    if kind == "efekt" and islem == "cue_hedef":  # timeline'daki vuruş -> MA3 sequence / cue (konsola gitmez)
        import serit
        data = serit.yukle(fp)
        if isinstance(j.get("seritler"), list):  # düzenleyicideki kaydedilmemiş hal
            data["seritler"] = j["seritler"]
        try:
            hd = serit.cue_hedefi(data, j.get("serit_id"), float(j.get("t") or 0))
        except Exception as e:
            return h.send(400, json.dumps({"hata": f"cue bulunamadı: {e}"}, ensure_ascii=False))
        if not hd:
            return h.send(400, json.dumps({"hata": "Bu şerit MA3'e cue olarak gitmiyor"}, ensure_ascii=False))
        return h.send(200, json.dumps(hd, ensure_ascii=False))
    if kind == "canli_tc" and j.get("ilerleme"):  # gönderim çubuğu: kaç komut gitti / onaylandı
        return h.send(200, json.dumps(ma3_canli.ILERLEME))
    if kind == "canli_tc" and j.get("plan"):  # Update onay penceresi: hiçbir şey göndermeden ne gideceğini söyler
        return h.send(200, json.dumps(ma3_canli.gonderim_plani(job["outdir"], c.get("tc_no") or None), ensure_ascii=False))
    if not c.get("ip"):
        return h.send(400, json.dumps({"hata": "Konsol IP'si boş: Ayarlar > grandMA3 canlı bağlantı (OSC) > Konsol / onPC IP (onPC bu bilgisayardaysa 127.0.0.1)"}, ensure_ascii=False))
    bg = ma3_canli.Baglanti(c["ip"], int(c.get("port") or 8000), c.get("prefix", "gma3"))
    hedef = f"{bg.adres} → {c['ip']}:{bg.hedef[1]}"
    if kind == "efekt" and islem in ("sfx_live", "sfx_preset", "sfx_arm"):  # SFX: programmer'a phaser / All preset / ARM-DISARM
        import sfx
        import serit
        data = serit.yukle(fp)
        cfg = j.get("cfg") or ((data.get("sfx") or {}).get(str(j.get("tur") or "flame")) or {})
        bpm = float(data.get("bpm") or 120)
        try:
            if islem == "sfx_live":
                kl, ozet = sfx.programmer_komutlari(cfg, bpm)
            elif islem == "sfx_preset":
                kl, ozet = sfx.preset_komutlari(cfg, bpm, int(j.get("no") or 101), str(j.get("ad") or ""), int(j.get("havuz") or 21))
                ozet = [f"preset {int(j.get('havuz') or 21)}.{int(j.get('no') or 101)}'den ilk boş numaraya"] + ozet
            else:
                arm = bool(j.get("arm"))
                kl = sfx.arm_komutlari(cfg, arm, int(j["no"]) if j.get("no") else None, int(j.get("havuz") or 21))
                ozet = ["SFX ARM" if arm else "SFX DISARM"] + (["All preset'e kaydedildi"] if j.get("no") else [])
        except (ValueError, TypeError, KeyError) as e:
            return h.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        _, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.03)
        return h.send(200, json.dumps({"ozet": ", ".join(ozet) + (" ⚠ " + gnot if gnot else ""), "adet": len(kl)}, ensure_ascii=False))
    if kind == "efekt" and islem == "kinetik_preset":  # Kinetik kutu preset'e bırakıldı: durağan şekil All preset'e
        import kinetik
        import serit
        data = serit.yukle(fp)
        try:
            kl = kinetik.preset_komutlari(dict(data.get("kinetik") or {}, _bpm=float(data.get("bpm") or 120)), j.get("ayar") or {},
                                          int(j.get("no") or 101), str(j.get("ad") or ""))
        except (ValueError, TypeError) as e:
            return h.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        _, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.03)
        return h.send(200, json.dumps({"ozet": f"preset 21.{int(j.get('no') or 101)}'den ilk boş numaraya" + (" ⚠ " + gnot if gnot else ""), "adet": len(kl)}, ensure_ascii=False))
    if kind == "efekt" and islem == "kinetik_live":  # Kinetik Live: seçili bölüm programmer'a phaser olarak (timecode yok)
        import kinetik
        import serit
        data = serit.yukle(fp)
        K = dict(j.get("kinetik") or data.get("kinetik") or {}, _bpm=float(data.get("bpm") or 120))  # Live: kaydetmeden (anlık) ayar gelir
        s = j.get("ayar") or (K.get("bolum") or {}).get(str(j.get("bolum") or ""))
        if not s:
            return h.send(400, json.dumps({"hata": "bu bölüme kinetik şekil verilmemiş"}, ensure_ascii=False))
        try:
            kl, ozet = kinetik.programmer_komutlari(K, s, yaz=j.get("yaz") or None)
        except (ValueError, TypeError) as e:
            return h.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        canli = bool(j.get("canli"))  # LIVE'ın otomatik gönderimi: yeni seçim gelince eskisi kesilir, MA3'te kırmızı kutu çıkmaz
        try:
            _, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.03,
                                                iptal=ma3_canli.yeni_istek("kinetik") if canli else None, cubuk=not canli)
        except ma3_canli.Mesgul as e:
            return h.send(409, json.dumps({"hata": str(e)}, ensure_ascii=False))
        return h.send(200, json.dumps({"ozet": ", ".join(ozet) + (" ⚠ " + gnot if gnot else ""), "adet": len(kl)}, ensure_ascii=False))
    if kind == "efekt" and islem == "kinetik":  # Kinetik: bölüm bölüm şekil -> sequence cue'ları + timecode track
        import kinetik
        import serit
        data = serit.yukle(fp)
        tc = int(c.get("tc_no") or (data.get("ma3") or {}).get("tc_no") or serit.ma3_spec(data)["tc_no"])
        try:
            kl, ozet = kinetik.ma3_komutlari(data, tc)
        except ValueError as e:
            return h.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        _, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.03)
        if gnot:
            ozet.append("⚠ " + gnot)
        return h.send(200, json.dumps({"ozet": f"Timecode {tc}: " + ", ".join(ozet), "adet": len(kl), "adres": hedef}, ensure_ascii=False))
    if kind == "canli_tc":
        ad = j.get("seritler")
        uzak = not ma3_canli._yerel_mi(bg)
        ses = j.get("ses", True) is not False  # "Müziği de gönder" kutusu: kapalıysa mp3 konsola gitmez, konsola sorulmaz da
        ses_var = ma3_canli.ses_uzakta_var(bg, job["outdir"], int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2)) if (uzak and ses) else None
        kl, ozet, tc = ma3_canli.canli_tc_komutlari(job["outdir"], ad if isinstance(ad, list) else None,
                                                     c.get("tc_no") or None, int(c.get("ofset_kare") or 0),
                                                     numara=j.get("numara") if isinstance(j.get("numara"), dict) else None,
                                                     setlist_tc=_setlist_tc(job["id"]) if j.get("oto", True) else None, tc_slot=int(c.get("tc_slot") or 1), ilk_kez=j.get("ilk_kez", True) is not False,
                                                     bolum=j.get("bolum", True) is not False, uzak=uzak, ses_var=ses_var, ses=ses)
        if kl and kl[0] != "ClearAll":
            kl = ["ClearAll"] + kl  # MA3'e gönder / Update / Live: programmer'da açık kalan değer (preset vb.) cue'lara yazılmasın
        _, gnot = ma3_canli.komutlar_onayli(bg, kl, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.03,
                                            ad=job.get("slug") or job.get("ad") or job["id"])
        if gnot:
            ozet = list(ozet) + ["⚠ " + gnot]
        try:
            _setlist_tc_no(job["id"], int(tc))
        except Exception:
            pass
        return h.send(200, json.dumps({"ozet": f"Timecode {tc}: " + ", ".join(ozet), "adet": len(kl), "adres": hedef,
                                       "sira": ma3_canli.SON_SIRA.get("seritler", {}), "ma3": ma3_canli.SON_SIRA.get("ma3", {})},
                                      ensure_ascii=False))
    if kind == "efekt" and islem == "komut":  # Command wing: komut satırı (Please) tek satır olarak konsola
        k = " ".join(str(j.get("komut") or "").replace("\r", " ").replace("\n", " ").split())[:1800]
        if not k:
            return h.send(400, json.dumps({"hata": "komut boş"}, ensure_ascii=False))
        if k.lower() == "clearall":  # Programmer temizle: süren Kinetik LIVE gönderiminin kalanı da gitmesin
            ma3_canli.yeni_istek("kinetik")
        with _EFEKT_KILIT:
            bg.komut(k)
        return h.send(200, json.dumps({"komut": k, "adres": hedef}, ensure_ascii=False))
    import efekt
    _dimmersiz_yukle(efekt)
    if islem == "preset_oku":  # masadaki preset'in değerleri (kutuya numara değil veri olarak)
        with _EFEKT_KILIT:
            v, hata = ma3_canli.preset_oku(bg, int(c.get("dinle_port") or 8001), int(j.get("havuz") or 21), int(j.get("no") or 1),
                                           int(c.get("osc_satir") or 2))
        return h.send(200 if v else 502, json.dumps({"veri": v, "hata": hata}, ensure_ascii=False))
    if islem == "recipe_kesif":  # elle yapılmış recipe preset'in iç adları (preset'e recipe yazmak için)
        with _EFEKT_KILIT:
            r, hata = ma3_canli.recipe_kesif(bg, int(c.get("dinle_port") or 8001), int(j.get("havuz") or 21), int(j.get("no") or 1),
                                             int(c.get("osc_satir") or 2))
        if r:
            os.makedirs(os.path.dirname(_show_yol()), exist_ok=True)
            with open(_show_yol("recipe_kesif.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(f"{x['yol']}  {x['sinif']}  {x['ad']} = {x['deger']}" for x in r))
        return h.send(200 if r else 502, json.dumps({"satirlar": r, "hata": hata, "dosya": _show_yol("recipe_kesif.txt") if r else ""}, ensure_ascii=False))
    if islem == "cue_oku":  # show hafızası: sequence'lerin cue içleri (hard value, phaser) -> taşınabilir yap planı + eşitle farkı
        import show_tasi
        seqler = [s for s in (j.get("seqler") or []) if str(s).strip()] or _show_seqler()
        if not seqler:
            return h.send(400, json.dumps({"hata": "Okunacak sequence yok: önce MA3'ten TC al ya da sequence numarası yaz"}, ensure_ascii=False))
        with _EFEKT_KILIT:
            ic, hata = ma3_canli.cue_icerik_oku(bg, int(c.get("dinle_port") or 8001), seqler, int(c.get("osc_satir") or 2))
        if not ic:
            return h.send(502, json.dumps({"hata": hata or "Konsoldan cue gelmedi"}, ensure_ascii=False))
        return h.send(200, json.dumps(_show_cue_kaydet(ic), ensure_ascii=False))
    if islem == "patch":  # bütün patch (group'ta olmayanlar dahil): exe'de 3D sahne, MVR'ye dışa aktarılabilir
        pl, hata = ma3_canli.patch_oku(bg, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2))
        if pl:
            os.makedirs(os.path.dirname(_rig_yol()), exist_ok=True)
            json.dump({"patch": pl, "zaman": time.time()}, open(os.path.join(os.path.dirname(_rig_yol()), "patch.json"), "w", encoding="utf-8"),
                      ensure_ascii=False)
        ana = [f for f in pl if not f.get("ust")]
        return h.send(200 if pl else 502, json.dumps({"patch": pl, "adet": len(ana), "hucre": len(pl) - len(ana), "hata": hata}, ensure_ascii=False))
    if islem == "oku":
        gruplar, hata, presetler = ma3_canli.rig_oku(bg, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2))
        if gruplar:
            os.makedirs(os.path.dirname(_rig_yol()), exist_ok=True)
            json.dump({"gruplar": gruplar, "presetler": presetler, "layoutlar": ma3_canli.SON_LAYOUT, "tipler": ma3_canli.SON_TIP, "zaman": time.time()}, open(_rig_yol(), "w", encoding="utf-8"),
                      ensure_ascii=False)
        return h.send(200 if gruplar else 502, json.dumps({"gruplar": gruplar, "presetler": presetler, "layoutlar": ma3_canli.SON_LAYOUT, "tipler": ma3_canli.SON_TIP, "hata": hata},
                                                          ensure_ascii=False))
    if islem == "oto_poz":  # otomatik pozisyon: programmer'a (ve istenirse Position preset'lerine)
        kl, n = [], 0
        for p in j.get("poz_paket") if isinstance(j.get("poz_paket"), list) else [{"liste": j.get("liste"), "kaydet": j.get("kaydet"), "ad": j.get("ad")}]:
            k1, n = efekt.oto_poz_komutlari(p.get("liste") or [], p.get("kaydet"), str(p.get("ad") or ""))
            kl += k1
        if not n:
            return h.send(400, json.dumps({"hata": "Grupta FID'si olan fikstür yok (MA3'ten al ile grupları yeniden çek)"}, ensure_ascii=False))
        bg.komutlar(kl, ara=0.03)
        return h.send(200, json.dumps({"adet": len(kl), "adres": hedef}, ensure_ascii=False))
    if islem == "master_default":  # hücreli cihaz: ana cihaz master Dimmer 100 + hücre rengi 0, Store Default /Merge
        kl = ma3_canli.master_default_komutlari([str(x) for x in j.get("ana_fidler") or []], j.get("grup_no"), j.get("hucre_oz") or [],
                                                j.get("renk_sifir", True))
        if not kl:
            return h.send(400, json.dumps({"hata": "Ana cihaz bulunamadı (MA3'ten al ile yeniden çek)"}, ensure_ascii=False))
        bg.komutlar(kl, ara=0.05)
        return h.send(200, json.dumps({"adet": len(kl), "adres": hedef}, ensure_ascii=False))
    if islem == "sahne_kur":  # Sahne Kur: otomatik group + renk preset'leri (sequence / cue'ya hiçbir şey yazmaz)
        import sahne_kur
        try:
            rig = json.load(open(_rig_yol(), encoding="utf-8"))
        except Exception:
            rig = {}
        sec = {str(x) for x in j.get("gruplar") or []}
        gl = [g for g in rig.get("gruplar") or [] if str(g.get("no")) in sec]
        lsec = {str(x) for x in j.get("layoutlar") or []}
        gl += [sahne_kur.layout_grup(L, rig.get("gruplar") or []) for L in (rig.get("layoutlar") or ma3_canli.SON_LAYOUT or []) if str(L.get("no")) in lsec]
        if not gl:
            return h.send(400, json.dumps({"hata": "Grup ya da layout seçilmedi (MA3'ten al ile grupları çek, sonra seç)"}, ensure_ascii=False))
        kl, ng = sahne_kur.grup_komutlari(gl, set(j.get("varyant") or []), int(j.get("grup_no") or 101))
        kr, nr = sahne_kur.renk_komutlari(gl, rig.get("tipler") or {}, bool(j.get("rgb")), bool(j.get("teker")),
                                          int(j.get("preset_no") or 101))
        if not kl and not kr:
            return h.send(400, json.dumps({"hata": "Yapılacak bir şey yok: seçili gruplarda FID'li fikstür ya da renk özelliği bulunamadı"},
                                          ensure_ascii=False))
        bg.komutlar(kl + kr, ara=0.05)
        return h.send(200, json.dumps({"grup": ng, "rgb": nr["rgb"], "teker": nr["teker"], "adet": len(kl + kr), "adres": hedef},
                                      ensure_ascii=False))
    if islem == "hucre_grup":  # tipe göre: ana cihazlardan hücre grubu (grid tek satır) boş bir gruba yazılır
        sec = str(j.get("sec") or "").strip()
        if not re.fullmatch(r"[0-9. +Thru]+", sec):
            return h.send(400, json.dumps({"hata": "Hücre seçimi okunamadı"}, ensure_ascii=False))
        try:
            nolar = [int(float(g.get("no"))) for g in json.load(open(_rig_yol(), encoding="utf-8")).get("gruplar") or []]
        except Exception:
            nolar = []
        no = max(nolar or [0]) + 1
        bg.komutlar(ma3_canli.hucre_grup_komutlari(sec, no, j.get("ad") or "Hucreler"), ara=0.05)
        return h.send(200, json.dumps({"no": no, "adres": hedef}, ensure_ascii=False))
    if islem == "gradyan":  # Gradient renk: programmer'a (ve istenirse Color preset'e)
        kl, n = efekt.gradyan_komutlari(j.get("liste") or [], j.get("kaydet"), str(j.get("ad") or ""))
        if not n:
            return h.send(400, json.dumps({"hata": "Grupta FID'si olan fikstür yok (MA3'ten al ile grupları yeniden çek)"}, ensure_ascii=False))
        bg.komutlar(kl, ara=0.03)
        return h.send(200, json.dumps({"adet": len(kl), "adres": hedef}, ensure_ascii=False))
    if islem == "poz_oku":  # Auto position: Center preset'in her fikstürdeki Pan / Tilt değeri (yön kendiliğinden bulunur)
        v, hata = ma3_canli.poz_oku(bg, int(c.get("dinle_port") or 8001), int(j.get("preset") or 0), [str(x) for x in j.get("fidler") or []],
                                    int(c.get("osc_satir") or 2))
        return h.send(200 if v else 502, json.dumps({"deger": v, "hata": hata}, ensure_ascii=False))
    if islem == "cue_oku":  # Cue eşleştir: konsoldaki sequence'in cue'ları
        import serit
        sq = next((x for x in serit.ma3_spec(serit.yukle(fp))["sequenceler"] if x.get("id") == j.get("id")), None) or {}
        q, hata = ma3_canli.seq_cue_oku(bg, int(c.get("dinle_port") or 8001), str(sq.get("ad") or j.get("ad") or ""), sq.get("no") or j.get("no"),
                                        int(c.get("osc_satir") or 2))
        if q:
            q["exe"] = [{"no": x.get("no"), "ad": x.get("ad")} for x in sq.get("cues") or []]
        return h.send(200 if q else 502, json.dumps({"seq": q, "hata": hata}, ensure_ascii=False))
    if islem == "uyari":  # Konsol ekranı LIVE: MA3'te "<kullanıcı> bağlı, dokunmayın" çubuğu aç / kapat
        import getpass
        ad = str(c.get("gorunen_ad") or "").strip()  # Canlı mod › MA3 › Konsolda görünen ad (boş: Windows kullanıcı adı)
        if not ad:
            try:
                ad = getpass.getuser()
            except Exception:
                ad = ""
        ma3_canli.ma3_bagli_uyari(bg, bool(j.get("ac")), ad)
        return h.send(200, json.dumps({"ok": True}, ensure_ascii=False))
    if islem == "akilli":  # akıllı öneri: şarkının bölüm / cümle / enerji / kick / impact bilgisine göre grup grup karışık efekt
        import akilli
        try:
            tohum = int(j.get("tohum") or 1)
        except (TypeError, ValueError):
            tohum = 1
        return h.send(200, json.dumps({"oneri": akilli.akilli_oner(json.load(open(fp, encoding="utf-8")), j.get("gruplar") or [], tohum)},
                                      ensure_ascii=False))
    if islem == "oner":
        return h.send(200, json.dumps({"katmanlar": efekt.oner(str(j.get("bolum") or ""), j.get("gruplar") or [])},
                                      ensure_ascii=False))
    bpm = float(json.load(open(fp, encoding="utf-8")).get("bpm") or 120)
    if islem == "gonder":
        kl = efekt._tabanli(j.get("katmanlar") or [], float(j.get("bpm") or bpm), j.get("temel"), j.get("speed_master"))
    elif islem == "temizle":
        kl = ["ClearAll"]
    elif islem == "preset":
        kl = efekt.preset_komutlari(str(j.get("tur") or "dimmer"), int(j.get("no") or 1), str(j.get("ad") or ""), j.get("havuz"))
    elif islem == "sequence":
        kl = efekt.sequence_komutlari(j.get("katmanlar") or [], float(j.get("bpm") or bpm), int(j.get("seq") or 1),
                                      j.get("cue") or 1, str(j.get("ad") or ""), str(j.get("seq_ad") or ""),
                                      speed_master=j.get("speed_master"), temel=j.get("temel"))
    elif islem == "kutu_preset":
        kl = efekt.kutu_preset_komutlari(j.get("katmanlar") or [], float(j.get("bpm") or bpm), int(j.get("no") or 1),
                                         str(j.get("ad") or ""), speed_master=j.get("speed_master"), temel=j.get("temel"), havuz=j.get("havuz"))
    elif islem == "tasinabilir":  # elle yazılmış cue'lar: hard value -> All preset + recipe (group + preset)
        import show_tasi
        try:
            ic = json.load(open(_show_yol("cue_icerik.json"), encoding="utf-8"))
        except Exception:
            return h.send(400, json.dumps({"hata": "Önce konsoldan cue'ları oku (Show taşı > Konsoldan oku)"}, ensure_ascii=False))
        pl = _show_plan(ic)
        sec = j.get("secili")
        kl = show_tasi.komutlar(pl, set(sec) if isinstance(sec, list) else None)
        if not kl:
            return h.send(400, json.dumps({"hata": "Taşınabilir yapılacak cue yok (hepsi zaten recipe'li ya da boş)"}, ensure_ascii=False))
        try:
            sh = _show_oku()
            sh["recipe_seq"] = sorted(set(sh.get("recipe_seq") or []) | {p["seq"] for p in pl if p["durum"] == "tasinir"})
            _show_yaz(sh)
        except Exception:
            pass
    elif islem == "preset_kopya":  # PRESETLER'den All preset şeridine sürüklenen preset
        kl = efekt.preset_kopya_komutlari(j.get("havuz") or 0, j.get("no") or 0, j.get("hedef_havuz") or 21, j.get("hedef_no") or 0,
                                          j.get("mod") or "", str(j.get("ad") or ""))
        if not kl:
            return h.send(400, json.dumps({"hata": "preset geçersiz"}, ensure_ascii=False))
    elif islem == "preset_mod":  # masadan kutuya alınan preset: Universal / Global yap
        kl = efekt.preset_mod_komutlari(j.get("havuz") or 21, j.get("no") or 0, j.get("mod") or "")
        if not kl:
            return h.send(400, json.dumps({"hata": "preset ya da mod geçersiz"}, ensure_ascii=False))
    elif islem == "show_grup":  # show taşı 1: eski group numaralarına bu mekânın fikstürleri
        kl = efekt.grup_guncelle_komutlari(j.get("eslesme") or [])
    elif islem == "show_preset":  # show taşı 2 (grupları yeniden okuduktan sonra): kutulardan All preset'ler + Cook
        try:
            kt = json.load(open(_kutu_yol(), encoding="utf-8")).get("kutular") or []
        except Exception:
            kt = []
        seqler = j.get("seqler")
        if not seqler:
            try:
                seqler = json.load(open(os.path.join(os.path.dirname(_kutu_yol()), "show.json"), encoding="utf-8")).get("recipe_seq") or []
            except Exception:
                seqler = []
        kl = efekt.show_preset_komutlari(kt, float(j.get("bpm") or bpm), j.get("speed_master")) + efekt.show_cook_komutlari(seqler)
    elif islem == "cue_preset":
        try:  # show hafızası: recipe yazılan sequence'ler (show taşırken yalnız bunlar Cook /Overwrite olur)
            sy = os.path.join(os.path.dirname(_kutu_yol()), "show.json")
            sh = json.load(open(sy, encoding="utf-8")) if os.path.exists(sy) else {}
            rs = set(sh.get("recipe_seq") or []) | {int(j.get("seq") or 1)}
            sh["recipe_seq"] = sorted(rs)
            os.makedirs(os.path.dirname(sy), exist_ok=True)
            json.dump(sh, open(sy, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass
        kl = efekt.cue_preset_komutlari([str(g) for g in (j.get("gruplar") or [])][:16], int(j.get("no") or 1),
                                        int(j.get("seq") or 1), j.get("cue") or 1, str(j.get("ad") or ""), j.get("havuz") or 21)
    elif islem == "kutuphane":
        kl = efekt.kutuphane_komutlari(j.get("basliklar") or [], float(j.get("bpm") or bpm), speed_master=j.get("speed_master"))
    elif islem == "form_preset":
        tur = str(j.get("tur") or "dimmer")
        kl = efekt.form_preset_komutlari(j.get("katmanlar") or [], float(j.get("bpm") or bpm), tur, int(j.get("no") or 1),
                                         str(j.get("ad") or ""), speed_master=j.get("speed_master"))
        (bg.paket(kl) if c.get("lua_paket", True) is not False else bg.komutlar(kl, ara=0.006))
        mk = efekt.form_makro_satirlari(tur, str(j.get("ad") or ""), j.get("seq"), j.get("cue"))
        return h.send(200, json.dumps({"adet": len(kl), "komutlar": kl, "makro": mk, "adres": hedef}, ensure_ascii=False))
    else:
        return h.send(400, '{"hata":"islem?"}')
    # piksel piksel efektlerde yüzlerce satır olabiliyor: varsayılan tek tek değil, Lua paketleriyle (konsol kendi içinde çalıştırır)
    with _EFEKT_KILIT:  # aynı anda iki gönderim konsolda karışmasın (Live'da hızlı değişiklik)
        if c.get("lua_paket", True) is not False:  # Ayarlar > MA3: Lua paketi (varsayılan açık)
            pk = ma3_canli.lua_paketle(kl)
            if len(pk) > 8:  # kare kare efektler (dolma, içinden geçen...) yüzlerce satır: onaylı, MA3'te "DATA GONDERILIYOR" kutusu
                _, uyari = ma3_canli.komutlar_onayli(bg, pk, int(c.get("dinle_port") or 8001), int(c.get("osc_satir") or 2), ara=0.02, grup=4)
                hedef += f" ({len(pk)} Lua paketi, onaylı)" + (f" — {uyari}" if uyari else "")
            else:
                _, npk = bg.paket(kl)
                hedef += f" ({npk} Lua paketi)"
        else:
            bg.komutlar(kl, ara=0.006)
    return h.send(200, json.dumps({"adet": len(kl), "komutlar": kl, "adres": hedef, "uyari": " · ".join(efekt.UYARI)}, ensure_ascii=False))


def job_json(job):
    d = {k: job[k] for k in ("id", "ad", "durum", "log") if k in job}
    now = time.time()
    if "basladi" in job:
        d["gecen"] = round((job.get("bitti") or now) - job["basladi"])
    if job["durum"] == "bitti":
        d["ozet"], d["rapor"] = job["ozet"], job["rapor"]
        d["dosyalar"] = sorted(f for f in os.listdir(job["outdir"])
                               if os.path.isfile(os.path.join(job["outdir"], f)) and not f.startswith("."))
    if job["durum"] == "hata":
        d["hata"] = job["hata"]
    return d


def _surum():
    try:
        return open(os.path.join(HERE, "SURUM.txt"), encoding="utf-8").read().strip()
    except OSError:
        return ""


def _acik_surum(port):
    """Portu tutan açık programın sürümü; eski sürümlerde bu adres yok -> boş."""
    try:
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/program_surum", timeout=2) as r:
            return json.loads(r.read().decode("utf-8")).get("surum") or ""
    except Exception:
        return ""


class Handler(BaseHTTPRequestHandler):
    server_version = "MuzikAnaliz"

    def log_message(self, *a):
        pass

    def handle_one_request(self):
        # teşhis: 2 sn'den uzun süren istek konsola yazılır (takılma nerede: setlist, analiz, dosya...)
        t0 = time.monotonic()
        try:
            return super().handle_one_request()
        finally:
            dt = time.monotonic() - t0
            yol = getattr(self, "path", "") or ""
            if dt > 2.0 and "/dosya/" not in yol and "/medya:" not in yol:
                try:
                    print(f"[yavaş istek] {dt:.1f} sn  {getattr(self, 'command', '')} {yol[:120]}", flush=True)
                except Exception:
                    pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            # Medya localhost <-> 127.0.0.1 diğer adresten gelir (v6.2, bağlantı sınırı). Düzenleyicinin RGB dalgası sesi fetch
            # ile okuduğu için çapraz adres izni gerekir, yoksa tarayıcı engelliyor ve dalga gri kalıyordu. Yalnız kendi iki adresimiz.
            o = self.headers.get("Origin") or ""
            if o in (f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
                self.send_header("Access-Control-Allow-Origin", o)
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # tarayıcı isteği beklemeden bıraktı (sayfa yenilendi, şarkı değişti, ikinci istek geldi): cevap gidecek yer yok,
            # pencereye hata yığını basılmaz
            self.close_connection = True

    def rcp_api(self, yontem, ne, q):
        """RCP: ayar, Resolume'a köprü (r), TAP / RESYNC / BPM."""
        import rcp
        rcp.kur(os.path.join(OUT_ROOT, "canli"))
        govde = b""
        if yontem == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if n > 1024 * 1024:
                return self.send(400, '{"hata":"çok büyük"}')
            govde = self.rfile.read(n) if n > 0 else b""
        if ne == "ayar":
            if yontem == "POST":
                try:
                    return self.send(200, json.dumps(rcp.ayar_yaz(json.loads(govde or b"{}")), ensure_ascii=False))
                except Exception as e:
                    return self.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
            return self.send(200, json.dumps(rcp.ayar(), ensure_ascii=False), extra={"Cache-Control": "no-store"})
        if ne == "r":  # Resolume'a köprü: ?y=composition/layers/1/clear&m=POST
            y = (q.get("y") or [""])[0]
            m = ((q.get("m") or [yontem])[0] or yontem).upper()
            if m not in ("GET", "POST", "PUT") or ".." in y:
                return self.send(400, '{"hata":"geçersiz"}')
            kod, ic, ct = rcp.istek(m, y, govde, 3.0 if y.startswith("composition") and m == "GET" else 2.0)
            ek = {"Cache-Control": "max-age=30"} if y.endswith("/thumbnail") and kod == 200 else {"Cache-Control": "no-store"}
            return self.send(kod if kod != 204 else 200, ic or b"{}", ct, ek)
        if ne == "dj":
            return self.send(200, json.dumps(rcp.dj_durum(), ensure_ascii=False), extra={"Cache-Control": "no-store"})
        if ne in ("tap", "resync"):
            kod, ic, _ = rcp.bas_birak("tempo_tap" if ne == "tap" else "resync")
            return self.send(200 if 200 <= kod < 300 else 502, ic if kod >= 300 else b'{"ok":true}')
        if ne == "bpm":
            try:
                kod, ic, _ = rcp.bpm_yaz(float(json.loads(govde or b"{}").get("bpm")))
            except Exception as e:
                return self.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
            return self.send(200 if 200 <= kod < 300 else 502, ic if kod >= 300 else b'{"ok":true}')
        return self.send(404, '{"hata":"yok"}')

    def pdjl_api(self, yontem, ne):
        """Pro DJ Link: durum (cihazlar, görülen parçalar), ayar, parça eşleme, ağ kartları."""
        import prodjlink
        dj = prodjlink.ornek(OUT_ROOT)
        govde = {}
        if yontem == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                govde = json.loads(self.rfile.read(n) or b"{}") if 0 < n < 1024 * 1024 else {}
            except Exception:
                govde = {}
        try:
            pl = motor().setlist.get("parcalar") or []
        except Exception:
            pl = []
        if not isinstance(govde, dict):
            return self.send(400, '{"hata":"geçersiz"}')
        if ne == "durum":
            d = dj.durum(pl)
            m = motor()
            c = m.ayar.get("chase") or {}
            d["chase"] = bool(c.get("acik")) and c.get("kaynak") == "pdjl"
            d["fps"] = int(m.ayar.get("fps") or 30)
            d["setlist"] = [{"ad": p.get("ad"), "analiz": p.get("analiz") or "", "tc": p.get("tc"), "bpm": p.get("bpm"),
                             "sure": p.get("sure")} for p in pl]
            return self.send(200, json.dumps(d, ensure_ascii=False), extra={"Cache-Control": "no-store"})
        if ne == "kartlar":
            import canli
            return self.send(200, json.dumps(canli.ag_kartlari_tum(), ensure_ascii=False))
        if ne == "ayar" and yontem == "POST":
            return self.send(200, json.dumps(dj.ayar_yaz(govde), ensure_ascii=False))
        if ne == "esle" and yontem == "POST":
            sira = govde.get("sira")
            it = pl[int(sira)] if isinstance(sira, int) and 0 <= sira < len(pl) else {}
            dj.esle(str(govde.get("anahtar") or ""), it.get("analiz") or "", it.get("ad") or "", govde.get("ofs") or 0)
            return self.send(200, '{"ok":true}')
        if ne == "bul" and yontem == "POST":  # parçanın dosyasını bu bilgisayarda / USB'de ara (ad + sanatçı)
            return self.send(200, json.dumps({"adaylar": _dj_dosya_ara(dj, str(govde.get("anahtar") or ""))}, ensure_ascii=False))
        if ne == "hazirla" and yontem == "POST":  # bulunan dosyayı analiz et, bitince setliste ekle ve parçayla eşle
            yol = str(govde.get("yol") or "")
            if not os.path.isfile(yol) or os.path.splitext(yol)[1].lower() not in _DJ_SES:
                return self.send(400, json.dumps({"hata": "dosya yok ya da ses dosyası değil"}, ensure_ascii=False))
            if os.path.getsize(yol) > MAX_BYTES:
                return self.send(400, '{"hata":"dosya çok büyük"}')
            with open(yol, "rb") as f:
                veri = f.read()
            job = new_job(os.path.basename(yol), veri, {"seq_base": 101, "tc_no": 101, "exec_spec": None, "derin": bool(govde.get("derin"))})
            _DJ_BEKLEYEN[job["id"]] = str(govde.get("anahtar") or "")
            _dj_bekleyen_izle()
            return self.send(200, json.dumps({"id": job["id"]}, ensure_ascii=False))
        if ne == "temizle" and yontem == "POST":  # biten / hatalı satırları kapat
            _DJ_SONUC.clear()
            return self.send(200, '{"ok":true}')
        if ne == "bekleyen":
            out = []
            for jid, k in list(_DJ_BEKLEYEN.items()):
                jb = find_job(jid) or {}
                out.append({"id": jid, "anahtar": k, "durum": jb.get("durum"), "adim": (jb.get("log") or [""])[-1]})
            for jid, v in list(_DJ_SONUC.items())[-5:]:
                out.append(dict(v, id=jid))
            return self.send(200, json.dumps(out, ensure_ascii=False))
        if ne == "chase" and yontem == "POST":  # Dış senkron kaynağını Pro DJ Link yap / kapat
            ch = {"acik": bool(govde.get("acik"))}
            if govde.get("acik"):
                ch["kaynak"] = "pdjl"
            motor().ayarla({"chase": ch})
            return self.send(200, '{"ok":true}')
        return self.send(404, '{"hata":"yok"}')

    def do_GET(self):
        u = urlparse(self.path)
        parts = [unquote(p) for p in u.path.strip("/").split("/")]
        if u.path in ("/", "/video", "/canli", "/ma3.css", "/ekran.js", "/rcp", "/pdjl"):
            f = {"/": "ana.html", "/video": "video.html", "/canli": "canli.html", "/ma3.css": "ma3.css", "/ekran.js": "ekran.js", "/rcp": "rcp.html", "/pdjl": "pdjl.html"}[u.path]
            ct = "text/css; charset=utf-8" if f.endswith(".css") else "text/html; charset=utf-8"
            return self.send(200, open(os.path.join(HERE, f), encoding="utf-8").read(), ct, {"Cache-Control": "no-cache"})
        if len(parts) == 2 and parts[0] == "font" and re.fullmatch(r"[A-Za-z0-9-]+\.(otf|ttf)", parts[1]):  # yazı tipleri (Inter, JetBrains Mono)
            fp = os.path.join(HERE, "font", parts[1])
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    return self.send(200, f.read(), "font/otf" if fp.endswith(".otf") else "font/ttf", {"Cache-Control": "max-age=86400"})
        if u.path == "/vendor/three/three.module.min.js":  # 3D sahne önizlemesi (three.js, internetsiz çalışsın diye exe'nin içinde)
            with open(os.path.join(HERE, "vendor", "three", "three.module.min.js"), "rb") as f:
                return self.send(200, f.read(), "text/javascript; charset=utf-8", {"Cache-Control": "max-age=86400"})
        if len(parts) == 3 and parts[:2] == ["api", "rcp"]:
            return self.rcp_api("GET", parts[2], parse_qs(u.query))
        if len(parts) == 3 and parts[:2] == ["api", "pdjl"]:
            return self.pdjl_api("GET", parts[2])
        if u.path == "/api/program_surum":  # ikinci kopya, açık olanın sürümünü buradan sorar
            return self.send(200, json.dumps({"surum": _surum()}), extra={"Cache-Control": "no-store"})
        if u.path == "/klasik":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/sahne/durum":  # exe'nin kendi (hep üstte) sahne penceresi var mı, açık mı
            import sahne
            return self.send(200, json.dumps({"destek": sahne.destek(), "acik": sahne.acik(), "teshis": sahne.teshis(), "gno": sahne.gorsel_no()}))
        if u.path == "/api/sahne/gorsel":
            import sahne
            return self.send(200, json.dumps({"g": sahne.gorsel_al(), "no": sahne.gorsel_no()}), extra={"Cache-Control": "no-store"})
        if len(parts) == 4 and parts[:3] == ["api", "canli", "medya"]:
            return canli_get(self, "medya:" + parts[3])
        if (len(parts) == 4 and parts[:3] == ["api", "disa", "sarki"]) or u.path in ("/api/disa/proje", "/api/disa/setlist"):
            return self.disa_aktar(parts, parse_qs(u.query))
        if u.path == "/api/mvr/disari":  # MA3'ten okunan patch -> .mvr indir
            import mvr
            try:
                pl = json.load(open(os.path.join(os.path.dirname(_rig_yol()), "patch.json"), encoding="utf-8")).get("patch") or []
            except Exception:
                pl = []
            if not pl:
                return self.send(404, json.dumps({"hata": "Önce MA3'ten patch'i oku"}, ensure_ascii=False))
            veri = mvr.yaz(pl)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="ma3_patch.mvr"')
            self.send_header("Content-Length", str(len(veri)))
            self.end_headers()
            self.wfile.write(veri)
            return
        if u.path == "/api/sarkilar":
            out = []
            if os.path.isdir(OUT_ROOT):
                sira = _sira_oku()
                pos = {d: i for i, d in enumerate(sira)}
                # elle sıralananlar o sırada, yeniler eskiden yeniye en altta (klasör adı zaman damgasıyla başlıyor)
                for d in sorted(os.listdir(OUT_ROOT), key=lambda d: (pos.get(d, len(pos)), int(d.split('_')[0]) if d.split('_')[0].isdigit() else 0, d))[:300]:
                    try:
                        b = sarki_bilgi(d)
                    except Exception:
                        b = None
                    if b:
                        out.append(b)
            with JOBS_LOCK:
                sur = [{"id": j["id"], "ad": os.path.splitext(j["ad"])[0], "durum": j["durum"],
                        "adim": (j["log"] or [""])[-1], "gecen": round(time.time() - j.get("basladi", time.time())),
                        "hata": j.get("hata", "")[-400:]}
                       for j in JOBS.values() if j["durum"] in ("sirada", "calisiyor", "hata")]
            return self.send(200, json.dumps({"sarkilar": out, "suren": sur}, ensure_ascii=False))
        if len(parts) == 3 and parts[:2] == ["api", "bilgi"]:
            b = sarki_bilgi(parts[2]) if re.fullmatch(r"[A-Za-z0-9_\-]+", parts[2]) else None
            if not b:
                return self.send(404, '{"hata":"yok"}')
            od = os.path.join(OUT_ROOT, parts[2])
            b = dict(b, dosyalar=sorted(f for f in os.listdir(od) if os.path.isfile(os.path.join(od, f)) and not f.startswith(".")))
            return self.send(200, json.dumps(b, ensure_ascii=False))
        if len(parts) == 2 and parts[0] == "durum":
            job = JOBS.get(parts[1])
            if not job:
                return self.send(404, '{"hata":"yok"}')
            return self.send(200, json.dumps(job_json(job), ensure_ascii=False,
                                             default=lambda o: o.item() if hasattr(o, "item") else str(o)))
        if len(parts) == 3 and parts[:2] == ["api", "canli"]:
            return canli_get(self, parts[2])
        if len(parts) == 2 and parts[0] == "duzenle":
            return self.send(200, open(os.path.join(HERE, "duzenleyici.html"), encoding="utf-8").read(),
                             "text/html; charset=utf-8")
        if len(parts) == 3 and parts[:2] == ["api", "serit"]:
            job = find_job(parts[2])
            fp = os.path.join(job["outdir"], "seritler.json") if job else ""
            if not job or not os.path.isfile(fp):
                return self.send(404, '{"hata":"yok"}')
            import serit
            data = serit.yukle(fp)
            if "bloklar" not in data:
                try:
                    data["bloklar"] = serit.bloklar(data)
                except Exception as ex:
                    print("bloklar atlandı:", ex)
            ses = "/dosya/" + job["id"] + "/" + os.path.basename(data.get("mp3") or "")
            vy = _video_yani(os.path.join(job["outdir"], os.path.basename(data.get("mp3") or "x")))
            if not vy and os.path.splitext(data.get("mp3") or "")[1].lower() in VIDEO_EXT:
                vy = os.path.join(job["outdir"], os.path.basename(data.get("mp3")))
            video = ("/dosya/" + job["id"] + "/" + os.path.basename(vy)) if vy and os.path.isfile(vy) else ""
            return self.send(200, json.dumps({"data": data, "peaks": peaks(job["outdir"], data), "ses": ses, "video": video},
                                             ensure_ascii=False))
        if len(parts) == 2 and parts[0] == "api" and parts[1] == "liste":
            out = []
            if os.path.isdir(OUT_ROOT):
                for d in sorted(os.listdir(OUT_ROOT), reverse=True):
                    if os.path.isfile(os.path.join(OUT_ROOT, d, "seritler.json")):
                        out.append({"id": d, "ad": d.split("_", 1)[-1]})
            return self.send(200, json.dumps(out[:50], ensure_ascii=False))
        if parts[0] == "dosya" and (len(parts) == 3 or (len(parts) == 4 and parts[2] == "kanallar")):
            job = find_job(parts[1])
            name = os.path.basename(parts[-1])
            sub = "kanallar" if len(parts) == 4 else ""  # ayrılmış kanallar (düzenleyicide solo / mute)
            fp = os.path.join(job["outdir"], sub, name) if job else ""
            if not job or name.startswith(".") or not os.path.isfile(fp):
                return self.send(404, "yok", "text/plain")
            if name.lower().endswith(".rpp") and not sub:
                # .rpp sesleri yanındaki dosyalardan okur (mp3 + kanallar/): tek başına inince Reaper "missing file" der.
                # Bu yüzden proje, sesleriyle birlikte tek .zip olarak iner (açınca .rpp'yi çift tıkla).
                import io
                import zipfile
                kok = os.path.splitext(name)[0]
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                    z.write(fp, f"{kok}/{name}")
                    for f in sorted(os.listdir(job["outdir"])):
                        if f.lower().endswith((".mp3", ".wav", ".flac", ".ogg", ".m4a")) and f != "kontrol.wav":
                            z.write(os.path.join(job["outdir"], f), f"{kok}/{f}")
                    kd = os.path.join(job["outdir"], "kanallar")
                    if os.path.isdir(kd):
                        for f in sorted(os.listdir(kd)):
                            if not f.startswith("."):
                                z.write(os.path.join(kd, f), f"{kok}/kanallar/{f}")
                return self.send(200, buf.getvalue(), "application/zip",
                                 {"Content-Disposition": f'attachment; filename="{kok}_reaper.zip"'})
            ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
            if ctype.startswith("video/"):  # düzenleyicideki video: parça parça (Range), ileri-geri atlanabilsin
                return dosya_gonder(self, fp)
            if name.endswith((".txt", ".csv", ".json")):
                ctype = "text/plain; charset=utf-8"
            with open(fp, "rb") as f:
                data = f.read()
            if ctype.startswith("audio/"):
                rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
                if rng:  # tarayıcının ses çubuğunda ileri-geri atlaması için
                    a = int(rng.group(1) or 0)
                    b = int(rng.group(2)) if rng.group(2) else len(data) - 1
                    return self.send(206, data[a:b + 1], ctype, {"Content-Range": f"bytes {a}-{b}/{len(data)}",
                                                                 "Accept-Ranges": "bytes"})
                return self.send(200, data, ctype, {"Accept-Ranges": "bytes"})
            disp = "inline" if name.endswith((".png", ".txt", ".pdf")) else f'attachment; filename="{name}"'
            return self.send(200, data, ctype, {"Content-Disposition": disp})
        self.send(404, "yok", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        parts = [unquote(p) for p in u.path.strip("/").split("/")]
        if len(parts) == 3 and parts[:2] == ["api", "rcp"]:
            return self.rcp_api("POST", parts[2], parse_qs(u.query))
        if len(parts) == 3 and parts[:2] == ["api", "pdjl"]:
            return self.pdjl_api("POST", parts[2])
        if u.path in ("/api/reaper/oku", "/api/reaper/ac"):
            return self.reaper_proje(u.path.rsplit("/", 1)[1], {k: v[0] for k, v in parse_qs(u.query).items()})
        if len(parts) == 3 and parts[:2] == ["api", "ma3al"]:
            return self.ma3al_post(parts[2], {k: v[0] for k, v in parse_qs(u.query).items()})
        if len(parts) == 3 and parts[0] == "api" and parts[1] in ("serit", "yaz", "reaper", "efekt", "canli_tc", "kilit", "cueler", "kanal_sil", "etiketler", "yeniden_analiz"):
            return self.api_post(parts[1], parts[2])
        if len(parts) == 3 and parts[:2] == ["api", "canli"]:
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BYTES:
                return self.send(400, '{"hata":"dosya çok büyük"}')
            body = self.rfile.read(n) if n > 0 else b""
            try:
                return canli_post(self, parts[2], q, body)
            except json.JSONDecodeError as e:
                return self.send(400, json.dumps({"hata": f"bozuk JSON: {e}"}, ensure_ascii=False))
            except Exception as e:
                return self.send(500, json.dumps({"hata": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        if u.path == "/api/mvr/yukle":  # MVR dosyası: rig (gruplar, tipler) + 3D sahne; konsol gerekmez
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 1024 * 1024 * 1024:
                return self.send(400, '{"hata":"MVR dosyası boş ya da çok büyük"}')
            try:
                return self.send(200, json.dumps(mvr_yukle(self.rfile.read(n), unquote(parse_qs(u.query).get("ad", [""])[0])), ensure_ascii=False))
            except Exception as e:
                return self.send(400, json.dumps({"hata": f"MVR okunamadı: {type(e).__name__}: {e}"}, ensure_ascii=False))
        if len(parts) == 3 and parts[:2] == ["api", "sahne"]:  # sahne penceresi: ac / kapat / gorsel
            import sahne
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20 * 1024 * 1024:
                return self.send(400, '{"hata":"çok büyük"}')
            try:
                q = json.loads(self.rfile.read(n) or b"{}") if n else {}
            except Exception:
                q = {}
            if "gorsel" in q:
                sahne.gorsel_ver(q.get("gorsel") or "")
            if parts[2] == "ac":
                ok, hata = sahne.ac(PORT, q.get("x", 0), q.get("y", 0), q.get("w", 1920), q.get("h", 1080),
                                    os.path.join(OUT_ROOT, "canli", "sahne_profil"))
                return self.send(200 if ok else 400, json.dumps({"ok": ok, "hata": hata}, ensure_ascii=False))
            if parts[2] == "kapat":
                sahne.kapat()
            return self.send(200, '{"ok":true}')
        if u.path in ("/api/ui/merhaba", "/api/ui/gule"):  # arayüz sayfası açık mı (kapatınca müzik dursun)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                sid = str(json.loads(self.rfile.read(n) or b"{}").get("id") or "")[:40] if n < 4096 else ""
            except Exception:
                sid = ""
            _ui_isaret(sid, u.path.endswith("gule"))
            return self.send(200, '{"ok":true}')
        if u.path == "/api/ice":  # .muzik (şarkı) ya da .maproje (proje) paketini içe al
            return self.ice_al()
        if u.path == "/api/sira":  # soldaki şarkı listesinin sırası (sürükle bırak)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                ids = [str(x) for x in json.loads(self.rfile.read(n) or b"{}").get("ids", []) if re.fullmatch(r"[A-Za-z0-9_\-]+", str(x))]
                json.dump(ids, open(os.path.join(OUT_ROOT, "sira.json"), "w", encoding="utf-8"))
            except Exception as e:
                return self.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
            return self.send(200, '{"ok":true}')
        if len(parts) == 3 and parts[:2] == ["api", "sil"]:
            jid = parts[2]
            if not re.fullmatch(r"[A-Za-z0-9_\-]+", jid or ""):
                return self.send(400, '{"hata":"geçersiz id"}')
            with JOBS_LOCK:
                j = JOBS.get(jid)
                if j and j["durum"] in ("sirada", "calisiyor"):
                    return self.send(409, '{"hata":"analiz sürüyor, bitince silebilirsin"}')
                JOBS.pop(jid, None)
            d = os.path.join(OUT_ROOT, jid)
            if os.path.isdir(d) and os.path.dirname(os.path.abspath(d)) == os.path.abspath(OUT_ROOT):
                import shutil
                shutil.rmtree(d, ignore_errors=True)
                if os.path.isdir(d):
                    return self.send(500, json.dumps({"hata": "klasör silinemedi (dosya açık olabilir: Reaper, PDF...)"}, ensure_ascii=False))
            return self.send(200, '{"ok":true}')
        if u.path != "/yukle":
            return self.send(404, "yok", "text/plain")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        n = int(self.headers.get("Content-Length") or 0)
        ma3al = None
        if q.get("ma3al"):  # MA3'ten TC al: seçilen müzik (gövde) ya da boş gövde = timecode'un içindeki müzik
            tc, ses_yol = ma3al_yukle(q["ma3al"])
            if not tc:
                return self.send(400, json.dumps({"hata": "MA3'ten alınan timecode bulunamadı, tekrar al"}, ensure_ascii=False))
            ma3al = dict(tc, analiz=q.get("analiz", "1") != "0", _ses=ses_yol)
            if n <= 0:
                if not ses_yol:
                    return self.send(400, json.dumps({"hata": "timecode'da müzik yok: müzik dosyası seç"}, ensure_ascii=False))
                job = new_job(tc["parca"] + os.path.splitext(ses_yol)[1], None,
                              {"seq_base": 101, "tc_no": int(tc.get("tc_no") or 101), "exec_spec": None, "derin": q.get("derin", "1") != "0"},
                              None, ma3al)
                return self.send(200, json.dumps({"id": job["id"]}))
        if n <= 0 or n > MAX_BYTES:
            return self.send(400, json.dumps({"hata": f"dosya boş ya da {MAX_BYTES // 2**20} MB'tan büyük"}))
        data = self.rfile.read(n)
        try:
            opts = {"seq_base": int(q.get("seq") or 101), "tc_no": int(q.get("tc") or 101), "exec_spec": None,
                    "derin": q.get("derin", "1") != "0"}
            if q.get("rig"):
                rig = json.loads(q["rig"])
                opts["rig"] = [{"ad": str(g.get("ad", ""))[:24], "tur": str(g.get("tur", "")), "adet": int(g.get("adet") or 0)}
                               for g in rig if isinstance(g, dict)][:40]
            ex = (q.get("exec") or "").strip()
            if ex:
                pg, e = ex.split(".")
                opts["exec_spec"] = (int(pg), int(e))
        except (ValueError, TypeError):
            return self.send(400, json.dumps({"hata": "grandMA3 numaraları sayı olmalı (executor: sayfa.numara, ör. 1.201)"}))
        rp = _rpp_parca(q.get("rpp"), q.get("parca"))
        if ma3al:
            opts["tc_no"] = int(ma3al.get("tc_no") or opts["tc_no"])
        job = new_job(q.get("ad") or "parca.mp3", data, opts, rp, ma3al)
        self.send(200, json.dumps({"id": job["id"]}))


    def disa_aktar(self, parts, q):
        import arsiv
        d = os.path.join(OUT_ROOT, ".disa")
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):  # önceki paketler (en çok 1 saatlik) temizlensin
            try:
                if time.time() - os.path.getmtime(os.path.join(d, f)) > 3600:
                    os.remove(os.path.join(d, f))
            except OSError:
                pass
        try:
            if parts[2] == "sarki":
                jid = parts[3]
                if not re.fullmatch(r"[A-Za-z0-9_\-]+", jid) or not os.path.isdir(os.path.join(OUT_ROOT, jid)):
                    return self.send(404, '{"hata":"şarkı yok"}')
                fp = os.path.join(d, jid + ".muzik")
                ad = arsiv.sarki_paketle(OUT_ROOT, jid, fp)
                isim = slug(ad) + ".muzik"
            elif parts[2] == "setlist":  # yalnız setlist + müzik / video dosyaları (analizsiz), başkasına verilir
                fp = os.path.join(d, "setlist.setlist")
                ad = arsiv.setlist_paketle(motor(), fp)
                isim = slug(ad) + "_" + time.strftime("%Y%m%d_%H%M") + ".setlist"
            else:
                fp = os.path.join(d, "proje.maproje")
                arsiv.proje_paketle(OUT_ROOT, motor(), fp, sira=_sira_oku(), hepsi=(q.get("hepsi", ["1"])[0] != "0"))
                isim = "proje_" + time.strftime("%Y%m%d_%H%M") + ".maproje"
        except Exception as e:
            return self.send(500, json.dumps({"hata": f"paket yapılamadı: {e}"}, ensure_ascii=False))
        size = os.path.getsize(fp)
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(size))
        self.send_header("Content-Disposition", f'attachment; filename="{isim}"')
        self.end_headers()
        with open(fp, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1 << 20)

    def reaper_proje(self, islem, q):
        """Hazır Reaper projesi: 'oku' .rpp'yi çözer (şarkılar, region, marker, proje saati);
        'ac' müziği diskteki yolundan okuyup analize başlatır (müzik sürüklenmediyse)."""
        import reaper
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if 0 < n <= 20 * 2**20 else b""
        try:
            if islem == "oku":
                metin = body.decode("utf-8", errors="replace")
                if "<REAPER_PROJECT" not in metin[:2000]:
                    return self.send(400, '{"hata":"Reaper projesi değil (.rpp)"}')
                pr = reaper.proje_oku(metin)
                ps = reaper.parcalar(pr)
                rid = uuid.uuid4().hex[:12]
                ad = os.path.basename(q.get("ad") or "proje.rpp")
                with JOBS_LOCK:
                    RPP[rid] = {"metin": metin, "ad": ad, "parcalar": ps, "t": time.time()}
                    for k in [k for k, v in RPP.items() if time.time() - v["t"] > 6 * 3600]:
                        RPP.pop(k, None)
                return self.send(200, json.dumps({"id": rid, "offs": pr["offs"], "parcalar": [
                    {"sira": p["sira"], "dosya": p["dosya"], "ad": re.split(r"[\\/]", p["dosya"])[-1], "tc": _tc_yazi(p["tc_bas"], int(p.get("fps") or 30)),
                     "adlar": [re.split(r"[\\/]", x)[-1] for x in p["dosyalar"]], "fps": p.get("fps"),
                     "tc_bas": p["tc_bas"], "nb": len(p["bolgeler"]), "nm": len(p["markerlar"]),
                     "diskte": any(_rpp_yol(x) for x in p["dosyalar"])} for p in ps],
                    "bolge": len(pr["bolgeler"]), "marker": len(pr["markerlar"])}, ensure_ascii=False))
            rp = _rpp_parca(q.get("id"), q.get("parca"))
            if not rp:
                return self.send(404, '{"hata":"Reaper projesi bulunamadı, yeniden sürükle"}')
            yol = next((y for y in map(_rpp_yol, rp["parca"]["dosyalar"]) if y), None)
            if not yol:
                return self.send(404, json.dumps({"hata": "müzik dosyası bulunamadı: " + rp["parca"]["dosya"] +
                                                  " (müziği de .rpp ile birlikte sürükle)"}, ensure_ascii=False))
            if os.path.getsize(yol) > MAX_BYTES:
                return self.send(400, '{"hata":"dosya çok büyük"}')
            with open(yol, "rb") as f:
                data = f.read()
            job = new_job(os.path.basename(yol), data, {"seq_base": int(q.get("seq") or 101), "tc_no": int(q.get("tc") or 101),
                                                        "exec_spec": None, "derin": q.get("derin", "1") != "0"}, rp)
            return self.send(200, json.dumps({"id": job["id"]}))
        except Exception as e:
            return self.send(500, json.dumps({"hata": f"{type(e).__name__}: {e}"}, ensure_ascii=False))

    def ice_al(self):
        import arsiv, tempfile
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return self.send(400, '{"hata":"dosya boş"}')
        d = os.path.join(OUT_ROOT, ".disa")
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".zip", dir=d)
        try:
            with os.fdopen(fd, "wb") as f:  # büyük proje belleğe alınmadan diske yazılır
                kalan = n
                while kalan > 0:
                    b = self.rfile.read(min(kalan, 1 << 20))
                    if not b:
                        break
                    f.write(b)
                    kalan -= len(b)
            r = arsiv.ice_al(tmp, OUT_ROOT, motor())
            sira = _sira_oku()
            if r.get("sira"):
                sira = r["sira"] + [x for x in sira if x not in r["sira"]]
            else:
                sira = sira + [x for x in r["sarkilar"] if x not in sira]
            if sira:
                json.dump(sira, open(os.path.join(OUT_ROOT, "sira.json"), "w", encoding="utf-8"))
            _BILGI.clear()
            return self.send(200, json.dumps(r, ensure_ascii=False))
        except zipfile.BadZipFile:
            return self.send(400, '{"hata":"dosya bozuk ya da paket değil"}')
        except Exception as e:
            return self.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass

    def ma3al_post(self, islem, q):
        """MA3'ten TC al. 'cek': konsoldan timecode'u alır (yeni şarkı ya da düzenleyici için). 'sarki': alınanı açık
        şarkıya uygular, düzenleyiciye şeritleri ve bölümleri döner (kaydetmez: geri al ile dönülebilir)."""
        n = int(self.headers.get("Content-Length") or 0)
        try:
            j = json.loads(self.rfile.read(n) or b"{}") if 0 < n < 65536 else {}
        except ValueError:
            j = {}
        try:
            if islem == "cek":
                return self.send(200, json.dumps(ma3_tc_cek(int(j.get("tc") or 1)), ensure_ascii=False))
            if islem == "dosya" and os.environ.get("MUZIK_TEST"):  # test: XML'i dosyadan (konsolsuz)
                return self.send(200, json.dumps(ma3_tc_ac(str(j.get("yol")), int(j.get("tc") or 1)), ensure_ascii=False))
            if islem == "sarki":
                import ma3_al
                import serit
                tc, _ = ma3al_yukle(j.get("anahtar"))
                job = find_job(str(j.get("id") or ""))
                if not tc or not job:
                    return self.send(404, json.dumps({"hata": "timecode ya da şarkı bulunamadı"}, ensure_ascii=False))
                data = serit.yukle(os.path.join(job["outdir"], "seritler.json"))
                oz = ma3_al.uygula(data, tc, tc.get("tc_no"))
                try:
                    import ma3_canli
                    ma3_canli.gonderilmis_say(job["outdir"], data)
                except Exception:
                    pass
                return self.send(200, json.dumps({"seritler": [L for L in data["seritler"] if not L.get("bulgu")],
                                                  "bolumler": data["bolumler"] if tc["markerlar"] else None,
                                                  "ma3": data["ma3"], "ozet": oz}, ensure_ascii=False))
        except (ValueError, OSError) as e:
            return self.send(400, json.dumps({"hata": str(e)}, ensure_ascii=False))
        except Exception as e:
            return self.send(500, json.dumps({"hata": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return self.send(404, '{"hata":"yok"}')

    def api_post(self, kind, jid):
        """Aynı şarkının seritler.json'unu okuyup yazan istekler sırayla (aynı anda iki kayıt birbirini ezmesin)."""
        import serit
        job = find_job(jid)
        if job and kind in ("serit", "kilit", "kanal_sil", "reaper", "etiketler"):
            with serit._kilit(os.path.join(job["outdir"], "seritler.json")):
                return self._api_post(kind, jid)
        return self._api_post(kind, jid)

    def _api_post(self, kind, jid):
        import serit
        job = find_job(jid)
        if not job:
            return self.send(404, '{"hata":"analiz bulunamadı"}')
        fp = os.path.join(job["outdir"], "seritler.json")
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if 0 < n <= 50 * 2**20 else b""
        try:
            if kind in ("serit", "reaper", "kilit", "kanal_sil"):
                eski_k = serit.yukle(fp)
                if kind == "kilit":  # soldaki listede şarkı kilidi: kilitliyken kararlar (MA3'e giden vs.) değişmez
                    eski_k["kilit"] = bool(json.loads(body.decode("utf-8") or "{}").get("kilit"))
                    serit.kaydet(eski_k, fp)
                    return self.send(200, json.dumps({"kilit": eski_k["kilit"]}))
                if eski_k.get("kilit"):
                    return self.send(409, json.dumps({"hata": "Şarkı kilitli: değiştirmek için soldaki listeden kilidi aç"}, ensure_ascii=False))
            if kind == "etiketler":  # düzenleyicide MA3'E GİDEN kutularının üstüne yazılan "(cue no) ad": MA3'e gidecek haliyle
                q = json.loads(body.decode("utf-8") or "{}")
                data = serit.yukle(fp)
                if isinstance(q.get("seritler"), list):
                    data["seritler"] = q["seritler"]
                if isinstance(q.get("bolumler"), list):
                    data["bolumler"] = q["bolumler"]
                sp = serit.ma3_spec(data, ofsetli=False)
                out, seqb = {}, {}
                for sq in sp["sequenceler"]:
                    seqb[sq.get("id") or ""] = {"no": sq.get("no"), "ad": sq.get("ad") or "", "cue": len(sq.get("cues") or sq.get("cueler") or [])}
                    lst = out.setdefault(sq.get("id") or "", [])
                    for ev in sq.get("olaylar") or []:
                        try:
                            lst.append([round(float(ev[1]), 3), ev[2], ev[3] or "", ev[0], sq["no"]])
                        except (TypeError, ValueError, IndexError):
                            pass
                return self.send(200, json.dumps({"etiket": out, "seq": seqb}, ensure_ascii=False))
            if kind == "kanal_sil":  # düzenleyicide kanal (stem) "gizle ve dosyayı sil": dosya diskten silinir, listeden kalkar
                dosya = str(json.loads(body.decode("utf-8") or "{}").get("dosya") or "").replace("\\", "/")
                if not dosya.startswith("kanallar/") or "/" in dosya[9:] or ".." in dosya:
                    return self.send(400, json.dumps({"hata": "geçersiz kanal"}, ensure_ascii=False))
                yol = os.path.join(job["outdir"], "kanallar", os.path.basename(dosya))
                if os.path.isfile(yol):
                    os.remove(yol)
                eski_k["kanallar"] = [k for k in eski_k.get("kanallar") or [] if k.get("dosya") != dosya]
                serit.kaydet(eski_k, fp)
                return self.send(200, json.dumps({"kanallar": eski_k["kanallar"]}, ensure_ascii=False))
            if kind == "cueler":  # şerit ayarında cue adları: bu şerit MA3'e hangi cue'larla gider (yazmaz)
                L = json.loads(body.decode("utf-8") or "{}").get("serit") or {}
                data = serit.yukle(fp)
                data["seritler"] = [dict(L, bulgu=False, acik=True)]
                sp = serit.ma3_spec(data, ofsetli=False)
                cues = sp["sequenceler"][0]["cues"] if sp["sequenceler"] else []
                return self.send(200, json.dumps({"cueler": [{"no": c["no"], "ad": c["ad"], "ad0": c.get("ad0", c["ad"]), "komut": c.get("komut") or ""} for c in cues],
                                                  "duzenlenebilir": bool(sp["sequenceler"] and sp["sequenceler"][0].get("duzenlenebilir"))},
                                                 ensure_ascii=False))
            if kind == "serit":
                data = json.loads(body.decode("utf-8"))
                old = serit.yukle(fp)
                # Reaper region'larının adı / rengi düzenleyiciden değişebilir (bölüm penceresi); geri kalan Reaper bilgisi değişmez
                yeni_rb = ((data.get("reaper") or {}).get("bolgeler") or []) if isinstance(data.get("reaper"), dict) else []
                eski_rb = (old.get("reaper") or {}).get("bolgeler") or []
                if yeni_rb and len(yeni_rb) == len(eski_rb):
                    for e_, y_ in zip(eski_rb, yeni_rb):
                        if isinstance(y_, dict):
                            if isinstance(y_.get("ad"), str):
                                e_["ad"] = y_["ad"][:60]
                            if isinstance(y_.get("renk"), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", y_["renk"]):
                                e_["renk"] = y_["renk"].lower()
                for k in ("mp3", "parca", "sure", "vuruslar", "olcu_baslari", "reaper", "kilit"):  # bunlar düzenleyiciden değişmez
                    data[k] = old.get(k)
                # MA3 kalıcı sequence sıraları: düzenleyicide eksik kalsa da (eski açılmış pencere) kaybolmasın
                eski_sira = {L.get("id"): L["ma3_sira"] for L in old.get("seritler", []) if "ma3_sira" in L}
                for L in data.get("seritler", []):
                    if "ma3_sira" not in L and L.get("id") in eski_sira:
                        L["ma3_sira"] = eski_sira[L["id"]]
                if isinstance(data.get("ma3"), dict) and "sira_ad" not in data["ma3"] and (old.get("ma3") or {}).get("sira_ad"):
                    data["ma3"]["sira_ad"] = old["ma3"]["sira_ad"]
                serit.zaman_temiz(data)
                serit.kaydet(data, fp)
                _setlist_ofset(jid, data["zaman"]["muzik"])
                return self.send(200, json.dumps({"data": serit.yukle(fp)}, ensure_ascii=False))
            if kind == "reaper":
                import reaper
                import tempfile
                with tempfile.NamedTemporaryFile("wb", suffix=".rpp", delete=False) as tf:
                    tf.write(body)
                eski = serit.yukle(fp)
                data = reaper.oku(tf.name, json.loads(json.dumps(eski)))
                os.unlink(tf.name)
                # Hazır proje (şerit track'i yok): region / marker'lar ve proje saati alınır, MA3 şeritleri olduğu gibi kalır
                ps = reaper.parcalar(reaper.proje_oku(body.decode("utf-8", errors="replace")))
                ad = os.path.basename(eski.get("mp3") or "").lower()
                parca = next((p for p in ps if re.split(r"[\\/]", p["dosya"])[-1].lower() == ad), ps[0] if len(ps) == 1 else None)
                strip = bool(data["seritler"])
                if not strip:
                    data = eski
                if parca and (parca["bolgeler"] or parca["markerlar"]):
                    reaper.proje_uygula(data, parca, "")
                elif not strip:
                    return self.send(400, json.dumps({"hata": "projede şerit track'i (adı 'KICK [flash]' gibi) ya da bu şarkıya ait region / marker yok"}, ensure_ascii=False))
                serit.kaydet(data, fp)
                n_ev = sum(len(x["olaylar"]) for x in data["seritler"] if not x.get("bulgu"))
                oz = f"{len(data['seritler'])} şerit, {n_ev} olay" if strip else ""
                if parca:
                    oz += (" · " if oz else "") + f"{len(parca['bolgeler'])} region, {len(parca['markerlar'])} marker, başlangıç {_tc_yazi(parca['tc_bas'])}"
                return self.send(200, json.dumps({"data": serit.yukle(fp), "ozet": oz}, ensure_ascii=False))
            if kind == "yeniden_analiz":  # seçili aralıkta exe'nin bulduklarını yeniden tara (kanal ayırma yok)
                import tara
                j = json.loads(body.decode("utf-8") or "{}")
                try:
                    ekle, yeni_satir, oz = tara.tara(job["outdir"], j.get("data") or serit.yukle(fp), j.get("t0", 0), j.get("t1", 0), j.get("hassasiyet") or "hassas")
                except Exception as e:
                    return self.send(500, json.dumps({"hata": f"yeniden analiz olmadı: {e}"}, ensure_ascii=False))
                return self.send(200, json.dumps({"ekle": ekle, "yeni_satir": yeni_satir, "ozet": oz}, ensure_ascii=False))
            if kind in ("efekt", "canli_tc"):
                import ma3_canli
                try:
                    return ma3_efekt_post(self, kind, job, fp, json.loads(body.decode("utf-8") or "{}"))
                except ma3_canli.Mesgul as e:  # önceki şarkının gönderimi sürerken ikinci gönderim konsola karışmasın
                    return self.send(409, json.dumps({"hata": str(e), "mesgul": True}, ensure_ascii=False))
            if kind == "yaz":
                oz = regenerate(job)
                files = sorted(f for f in os.listdir(job["outdir"])
                               if os.path.isfile(os.path.join(job["outdir"], f)) and not f.startswith(".")
                               and f.endswith((".zip", ".rpp", ".pdf", ".json", ".png", ".txt")))
                return self.send(200, json.dumps({"ozet": oz, "dosyalar": files}, ensure_ascii=False))
        except Exception as e:
            return self.send(500, json.dumps({"hata": f"{type(e).__name__}: {e}"}, ensure_ascii=False))


PAGE = r"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Müzik → grandMA3</title>
<style>
:root{--bg:#1b1d21;--panel:#24272d;--line:#33373f;--tx:#e8eaed;--mut:#9aa0a8;--acc:#4cc9f0;--ok:#90be6d;--err:#f94144}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color-scheme:dark}
main{max-width:1180px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 20px}
#drop{border:2px dashed var(--line);border-radius:14px;padding:38px 16px;text-align:center;background:var(--panel);cursor:pointer;transition:.15s}
#drop.over,#drop:hover{border-color:var(--acc);background:#262b33}
#drop b{font-size:17px}#drop span{color:var(--mut);display:block;margin-top:6px}
details{margin:12px 0;color:var(--mut)}summary{cursor:pointer}
.opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-top:10px}
label{display:block;font-size:13px;color:var(--mut)}
input[type=text]{width:100%;margin-top:4px;padding:7px 9px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--tx)}
#prog{display:none;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-top:16px}
#prog .now{font-weight:600}#prog .t{color:var(--mut);float:right}
#prog ul{margin:8px 0 0;padding-left:18px;color:var(--mut);font-size:13px;max-height:140px;overflow:auto}
.bar{height:4px;border-radius:2px;background:var(--line);overflow:hidden;margin-top:10px}
.bar i{display:block;height:100%;width:30%;background:var(--acc);animation:mv 1.3s infinite ease-in-out}
@keyframes mv{0%{margin-left:-30%}100%{margin-left:100%}}
#err{display:none;margin-top:16px;padding:12px 14px;border-radius:10px;border:1px solid var(--err);color:#ffb3b5;white-space:pre-wrap;font:13px/1.4 ui-monospace,monospace}
#res{display:none;margin-top:22px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}
.chip{background:var(--panel);border:1px solid var(--line);border-radius:999px;padding:5px 13px;font-size:14px}.chip b{color:var(--acc)}
#map{width:100%;border-radius:10px;border:1px solid var(--line);display:block;cursor:zoom-in}
.dl{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.dl a{background:var(--panel);border:1px solid var(--line);color:var(--tx);text-decoration:none;padding:8px 14px;border-radius:9px;font-size:14px}
.dl a:hover{border-color:var(--acc)}.dl a.main{background:var(--acc);color:#10242b;border-color:var(--acc);font-weight:600}
table{border-collapse:collapse;width:100%;font-size:14px;margin:6px 0 16px}
th,td{padding:6px 10px;text-align:left;border-bottom:1px solid var(--line)}th{color:var(--mut);font-weight:500}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:8px}
h2{font-size:16px;margin:22px 0 4px}
pre{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto;font-size:12.5px;line-height:1.45}
.note{color:var(--mut);font-size:13px}
@media(max-width:600px){main{padding:16px 12px 48px}}
</style></head><body><main>
<h1>Müzik → grandMA3 <a href="/canli" target="_blank" style="float:right;font-size:14px;font-weight:500;color:var(--acc);text-decoration:none;border:1px solid var(--acc);border-radius:9px;padding:5px 12px">Canlı mod (setlist + LTC)</a></h1>
<p class="sub">MP3'ü bırak: tempo, ton, yapı, her vuruş ve döngüler çıkarılır; grandMA3 için timecode ve sequence dosyaları hazırlanır.</p>
<div id="drop"><b>MP3'ü buraya sürükle</b><span>ya da tıklayıp seç (mp3, wav, flac, m4a, ogg)</span>
<input id="file" type="file" accept="audio/*,video/*,.mp3,.wav,.flac,.m4a,.aac,.ogg,.aif,.aiff,.mp4,.mov,.mkv" hidden></div>
<details><summary>grandMA3 numaraları (isteğe bağlı)</summary><div class="opts">
<label>İlk sequence numarası<input type="text" id="o_seq" value="101"></label>
<label>Timecode numarası<input type="text" id="o_tc" value="101"></label>
<label>Executor (sayfa.numara, boş = atama yok)<input type="text" id="o_ex" placeholder="1.201"></label>
<label><input type="checkbox" id="o_derin" checked> Derin analiz: gitar / piyano / koro ayrı, AI bölümler, notalar (+4-6 dk)</label></div></details>
<div id="prog"><span class="t" id="t"></span><div class="now" id="now">Başlıyor…</div><div class="bar"><i></i></div><ul id="steps"></ul></div>
<div id="err"></div>
<div id="res">
<div class="chips" id="chips"></div>
<a id="mapl" target="_blank"><img id="map" alt="Analiz haritası"></a>
<div class="dl" id="dl"></div>
<h2>Bölümler</h2><table id="secs"></table>
<h2>grandMA3 sequence'ları</h2><table id="seqs"></table>
<p class="note">Bu dosyalar henüz gerçek konsolda denenmedi: önce grandMA3 onPC'de, boş bir show'da deneyin. Adımlar pakette KURULUM.txt içinde.</p>
<details><summary>Tam rapor</summary><pre id="rep"></pre></details>
</div></main>
<script>
const $=s=>document.querySelector(s);
const COL={intro:'#9db4c0',groove:'#90be6d',verse:'#52b788',nakarat:'#e5383b',breakdown:'#f9c74f','build-up':'#f8961e',drop:'#f94144',outro:'#9db4c0'};
const fmt=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const drop=$('#drop'),inp=$('#file');
drop.onclick=()=>inp.click();
inp.onchange=()=>inp.files[0]&&go(inp.files[0]);
['dragover','dragenter'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.add('over')}));
['dragleave','drop'].forEach(e=>drop.addEventListener(e,ev=>{ev.preventDefault();drop.classList.remove('over')}));
drop.addEventListener('drop',ev=>{const f=ev.dataTransfer.files[0];f&&go(f)});
let timer=null;
async function go(f){
  $('#res').style.display='none';$('#err').style.display='none';$('#prog').style.display='block';
  $('#now').textContent='Yükleniyor: '+f.name;$('#steps').innerHTML='';$('#t').textContent='';
  const q=new URLSearchParams({ad:f.name,seq:$('#o_seq').value,tc:$('#o_tc').value,exec:$('#o_ex').value,derin:$('#o_derin').checked?'1':'0'});
  let r,j;
  try{r=await fetch('/yukle?'+q,{method:'POST',body:f});j=await r.json()}catch(e){return fail('Sunucuya ulaşılamadı: '+e)}
  if(!r.ok)return fail(j.hata||'yükleme hatası');
  poll(j.id);
}
function fail(m){$('#prog').style.display='none';const e=$('#err');e.textContent=m;e.style.display='block'}
function poll(id){
  clearTimeout(timer);
  fetch('/durum/'+id).then(r=>r.json()).then(d=>{
    const L=d.log||[];
    $('#now').textContent=d.durum==='sirada'?'Sırada, önceki analiz bitince başlar…':(L[L.length-1]||'Başlıyor…');
    $('#steps').innerHTML=L.slice(0,-1).map(x=>'<li>'+x.replace(/</g,'&lt;')+'</li>').join('');
    $('#steps').scrollTop=1e6;
    if(d.gecen!=null)$('#t').textContent=fmt(d.gecen);
    if(d.durum==='bitti')return show(d);
    if(d.durum==='hata')return fail(d.hata);
    timer=setTimeout(()=>poll(id),1500);
  }).catch(()=>{timer=setTimeout(()=>poll(id),3000)});
}
function show(d){
  const o=d.ozet,base='/dosya/'+d.id+'/';
  $('#prog').style.display='none';$('#res').style.display='block';
  $('#chips').innerHTML=[['BPM',o.bpm+(o.sabit?'':' (ortalama)')],['Ton',o.ton+(o.ton_guven<0.3?' · emin değil':'')],['Süre',fmt(o.sure)],['Ölçü',o.olcu],['Tür',o.tur.join(' / ')]]
    .map(([k,v])=>`<span class="chip">${k} <b>${v}</b></span>`).join('');
  $('#map').src=base+'harita.png';$('#mapl').href=base+'harita.png';
  const zip=d.dosyalar.find(f=>f.endsWith('_grandma3.zip'));
  const names={'cue_listesi.csv':'Cue listesi (CSV)','vuruslar.mid':'Vuruşlar (MIDI)','kontrol.wav':'Kontrol sesi (müzik + vuruş tıkları)','rapor.txt':'Rapor','harita.png':'Harita - bloklar (PNG)','harita_vurus.png':'Harita - vuruş vuruş (PNG)','timecode_gorunum.png':'grandMA3 timecode görünümü (PNG)','bloklar.png':'Bloklar haritası: vuruşlar + kareler (PNG)','notalar.mid':'Notalar: vokal, bas, gitar, piyano, synth (MIDI)','sonuc.json':'Tüm sonuç (JSON)'};
  const rpp=d.dosyalar.find(f=>f.endsWith('.rpp')),pdf=d.dosyalar.find(f=>f.endsWith('.pdf'));
  $('#dl').innerHTML=(rpp?`<a class="main" href="${base+rpp}">Reaper projesi (.zip: proje + sesler)</a>`:'')+
    `<a href="/duzenle/${d.id}" target="_blank">Şeritleri düzenle (cue, flash, temp)</a>`+
    (pdf?`<a href="${base+pdf}" target="_blank">Analiz raporu (PDF)</a>`:'')+
    (zip?`<a href="${base+zip}">grandMA3 paketi (.zip, sonra)</a>`:'')+
    Object.keys(names).filter(n=>d.dosyalar.includes(n)).map(n=>`<a href="${base+n}">${names[n]}</a>`).join('');
  $('#secs').innerHTML='<tr><th>Bölüm</th><th>Ölçü</th><th>Zaman</th></tr>'+o.bolumler.map(s=>
    `<tr><td><span class="dot" style="background:${COL[s.label]||'#888'}"></span>${s.ad}${s.nakarat?' · nakarat':''}</td><td>${s.olcu}</td><td>${fmt(s.baslangic)} – ${fmt(s.bitis)}</td></tr>`).join('');
  $('#seqs').innerHTML='<tr><th>No</th><th>Ad</th><th>Olay</th></tr>'+o.sequenceler.map(s=>`<tr><td>${s.no}</td><td>${s.ad}</td><td>${s.olay}</td></tr>`).join('');
  $('#rep').textContent=d.rapor;
  window.scrollTo({top:$('#res').offsetTop-10,behavior:'smooth'});
}
</script></body></html>
"""


def _konsol_secimi_kapat():
    """Windows konsolunda QuickEdit (fareyle seçim) kapatılır. Açıkken siyah pencereye tıklanınca seçim başlar ve
    program konsola bir satır yazmak istediği anda Esc'ye basılana kadar TAMAMEN durur (setlist, analiz, arayüz donar)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mod = ctypes.c_uint32()
        if h and k.GetConsoleMode(h, ctypes.byref(mod)):
            # 0x40 ENABLE_QUICK_EDIT_MODE kapat, 0x20 ENABLE_INSERT_MODE kapat, 0x80 ENABLE_EXTENDED_FLAGS aç (yoksa değişiklik tutmaz)
            k.SetConsoleMode(h, (mod.value & ~0x40 & ~0x20) | 0x80)
    except Exception:
        pass


def main():
    _konsol_secimi_kapat()
    ap = argparse.ArgumentParser(description="MP3 bırak, analiz + grandMA3 dosyaları")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--tarayici-yok", action="store_true", help="tarayıcıyı kendiliğinden açma")
    a = ap.parse_args()
    os.makedirs(OUT_ROOT, exist_ok=True)
    global PORT
    PORT = a.port
    import atexit
    atexit.register(lambda: __import__("sahne").kapat())  # exe kapanınca sahne penceresi de kapansın
    if os.name == "nt":  # siyah pencere (cmd) X ile kapatılınca atexit çalışmaz: Windows'un kapanma sinyalinde sahneyi kapat
        try:
            import ctypes
            _HANDLER = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)

            def _konsol_kapandi(tur):
                try:
                    __import__("sahne").kapat()
                except Exception:
                    pass
                return 0
            main._konsol_cb = _HANDLER(_konsol_kapandi)  # çöp toplayıcı silmesin
            ctypes.windll.kernel32.SetConsoleCtrlHandler(main._konsol_cb, True)
        except Exception:
            pass
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:  # program zaten açık: ikinci kopya arkada sessizce kalmasın, açık olanı göster ve çık
        acik = _acik_surum(a.port)
        if acik != _surum():  # eski (ya da başka) sürüm açık: yeni sürüm sanıp eskisini kullanmasın
            m = (f"Arkada başka bir MuzikAnaliz açık ({acik or 'eski sürüm'}).\n"
                 f"Bu {_surum()}. Önce açık olanı kapatın (siyah pencere dahil), sonra bunu yeniden açın.")
            print(m)
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, m, "MuzikAnaliz", 0x30)
            except Exception:
                time.sleep(8)
            return
        print(f"MuzikAnaliz zaten açık (port {a.port}). Açık olan pencere tarayıcıda gösteriliyor.")
        if not a.tarayici_yok:
            webbrowser.open(f"http://localhost:{a.port}")
        time.sleep(3)
        return
    url = f"http://localhost:{a.port}"
    _sv = _surum()
    print(f"MuzikAnaliz {_sv} · Hazır: {url}   (durdurmak için Ctrl+C)\nSonuçlar: {OUT_ROOT}")
    if not a.tarayici_yok:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    def _dj_ac():  # Pro DJ Link açık bırakıldıysa açılışta cihazları dinlemeye başla
        try:
            import prodjlink
            prodjlink.ornek(OUT_ROOT)
        except Exception as e:
            print("Pro DJ Link:", e)
    threading.Timer(1.5, _dj_ac).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nkapatıldı")


if __name__ == "__main__":
    main()
