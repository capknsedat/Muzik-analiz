"""Şarkı ve proje dışa aktarma / içe alma.

Şarkı paketi (.muzik): bir analiz klasörünün tamamı (analiz, şeritler, kararlar, stem'ler, ses / video).
Proje paketi (.maproje): Live setlist + kayıtlı setlistler + soldaki listenin sırası + içindeki bütün şarkılar
(+ setliste dışarıdan eklenmiş ses / video dosyaları). Bilgisayara özel ayarlar (ses kartı, IP, MIDI port) taşınmaz.

Setlist paketi (.setlist): yalnız setlist (sıra, Out / In TC, kilitler, ses seviyesi) + şarkıların ses / video
dosyaları. Analiz, şerit, cue yok: başka birine verilir, o da kendi exe'sinde açıp zamanlamaya / ışık masasına devam eder.

Hepsi zip; içinde paket.json: {"tur": "sarki" | "proje" | "setlist", "surum": 1, ...}.
"""
import json
import os
import re
import shutil
import time
import zipfile

SURUM = 1
_SIKISMIS = {".mp3", ".mp4", ".mov", ".mkv", ".webm", ".m4v", ".m4a", ".aac", ".ogg", ".flac", ".zip", ".png", ".jpg", ".pdf"}
_ATLA = {".onbellek"}


def _ekle_klasor(z, kok, onek):
    for d, alt, dosyalar in os.walk(kok):
        alt[:] = [a for a in alt if a not in _ATLA]
        for f in dosyalar:
            fp = os.path.join(d, f)
            ic = onek + os.path.relpath(fp, kok).replace(os.sep, "/")
            tip = zipfile.ZIP_STORED if os.path.splitext(f)[1].lower() in _SIKISMIS else zipfile.ZIP_DEFLATED
            z.write(fp, ic, compress_type=tip)


def sarki_paketle(out_root, jid, hedef):
    kok = os.path.join(out_root, jid)
    ad = jid
    try:
        ad = json.load(open(os.path.join(kok, "seritler.json"), encoding="utf-8")).get("parca") or jid
    except Exception:
        pass
    with zipfile.ZipFile(hedef, "w", allowZip64=True) as z:
        z.writestr("paket.json", json.dumps({"tur": "sarki", "surum": SURUM, "id": jid, "ad": ad,
                                             "tarih": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False))
        _ekle_klasor(z, kok, "sarki/")
    return ad


def proje_paketle(out_root, motor, hedef, sira=None, hepsi=True):
    """hepsi=True: soldaki listedeki bütün şarkılar; False: yalnız setlistlerde geçenler."""
    setlist = json.loads(json.dumps(motor.setlist))
    kayitli = {}
    for ad in motor.setlistler():
        try:
            kayitli[ad] = json.load(open(os.path.join(motor.kok, "setlistler", ad + ".json"), encoding="utf-8"))
        except Exception:
            pass
    tum_sl = [setlist] + list(kayitli.values())
    gecen = {p.get("analiz") for sl in tum_sl for p in sl.get("parcalar", []) if p.get("analiz")}
    idler = []
    for d in sorted(os.listdir(out_root)):
        if os.path.isfile(os.path.join(out_root, d, "seritler.json")) and (hepsi or d in gecen):
            idler.append(d)
    # setliste dışarıdan eklenen (analizsiz) dosyalar
    medya = {}
    for sl in tum_sl:
        for p in sl.get("parcalar", []):
            if not p.get("analiz") and p.get("dosya") and os.path.isfile(p["dosya"]) and p["dosya"] not in medya:
                medya[p["dosya"]] = f"medya/{len(medya)}_{os.path.basename(p['dosya'])}"
    with zipfile.ZipFile(hedef, "w", allowZip64=True) as z:
        z.writestr("paket.json", json.dumps({
            "tur": "proje", "surum": SURUM, "tarih": time.strftime("%Y-%m-%d %H:%M"),
            "sarkilar": idler, "setlist": setlist, "setlistler": kayitli, "sira": sira or [],
            "medya": {v: os.path.basename(k) for k, v in medya.items()}, "medya_yol": medya}, ensure_ascii=False))
        for jid in idler:
            _ekle_klasor(z, os.path.join(out_root, jid), f"sarkilar/{jid}/")
        for k, v in medya.items():
            tip = zipfile.ZIP_STORED if os.path.splitext(k)[1].lower() in _SIKISMIS else zipfile.ZIP_DEFLATED
            z.write(k, v, compress_type=tip)
    return len(idler)


def setlist_paketle(motor, hedef):
    """Çalan setlist: şarkı dosyaları medya/ altına, setlist.json'da yalnız dosya adları. Dönüş: setlist adı."""
    sl = json.loads(json.dumps(motor.setlist))
    medya, parcalar = {}, []
    for p in sl.get("parcalar", []):
        f = p.get("dosya") or ""
        if not os.path.isfile(f):
            continue
        if f not in medya:
            medya[f] = f"medya/{len(medya)}_{os.path.basename(f)}"
        q = {k: v for k, v in p.items() if k != "analiz"}
        q["dosya"] = medya[f]
        parcalar.append(q)
    if not parcalar:
        raise ValueError("Setlist boş ya da dosyaları bulunamadı")
    with zipfile.ZipFile(hedef, "w", allowZip64=True) as z:
        z.writestr("paket.json", json.dumps({
            "tur": "setlist", "surum": SURUM, "tarih": time.strftime("%Y-%m-%d %H:%M"),
            "setlist": {"ad": sl.get("ad") or "Setlist", "parcalar": parcalar}}, ensure_ascii=False, indent=1))
        for k, v in medya.items():
            tip = zipfile.ZIP_STORED if os.path.splitext(k)[1].lower() in _SIKISMIS else zipfile.ZIP_DEFLATED
            z.write(k, v, compress_type=tip)
    return sl.get("ad") or "Setlist"


def _setlist_ice(z, pk, out_root, motor):
    sl = pk.get("setlist") or {}
    ad = "".join(c for c in str(sl.get("ad") or "Setlist") if c.isalnum() or c in " _-").strip()[:40] or "Setlist"
    kok = os.path.join(out_root, "canli", "setlist_dosyalari", re.sub(r"[^A-Za-z0-9_\-]+", "_", ad) + "_" + time.strftime("%Y%m%d_%H%M%S"))
    yeni = {}
    for p in sl.get("parcalar", []):
        ic = str(p.get("dosya") or "")
        if not ic or not _guvenli(ic) or ic in yeni:
            continue
        try:
            info = z.getinfo(ic)
        except KeyError:
            continue
        fp = os.path.join(kok, os.path.basename(ic).split("_", 1)[-1] or os.path.basename(ic))
        if os.path.exists(fp):
            fp = os.path.join(kok, os.path.basename(ic))
        os.makedirs(kok, exist_ok=True)
        with z.open(info) as src, open(fp, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        yeni[ic] = fp
    parcalar = []
    for p in sl.get("parcalar", []):
        if str(p.get("dosya") or "") in yeni:
            parcalar.append(dict(p, dosya=yeni[p["dosya"]], analiz=""))
    yeni_sl = {"ad": ad, "parcalar": parcalar}
    if motor is not None:
        d = os.path.join(motor.kok, "setlistler")
        os.makedirs(d, exist_ok=True)
        json.dump(yeni_sl, open(os.path.join(d, ad + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        motor.setlist_ayarla(yeni_sl)
        motor.setlist["ad"] = ad
    return {"tur": "setlist", "sarkilar": [], "setlist": ad, "parca": len(parcalar)}


def _guvenli(ad):
    return not (ad.startswith("/") or ad.startswith("\\") or ".." in ad.replace("\\", "/").split("/") or re.match(r"^[A-Za-z]:", ad))


def _cikar(z, onek, hedef_kok):
    for info in z.infolist():
        if not info.filename.startswith(onek) or info.is_dir():
            continue
        ic = info.filename[len(onek):]
        if not ic or not _guvenli(ic):
            continue
        fp = os.path.join(hedef_kok, *ic.split("/"))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with z.open(info) as src, open(fp, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)


def _yeni_id(out_root, jid):
    jid = re.sub(r"[^A-Za-z0-9_\-]", "_", jid)[:80] or "sarki"
    if not os.path.exists(os.path.join(out_root, jid)):
        return jid
    taban = jid.split("_", 1)[-1] if jid.split("_", 1)[0].isdigit() else jid
    t = int(time.time())
    while os.path.exists(os.path.join(out_root, f"{t}_{taban}")):
        t += 1
    return f"{t}_{taban}"


def _ayni_mi(out_root, jid, z, onek):
    """Aynı analiz zaten varsa (aynı klasör adı ve aynı seritler.json) tekrar kopyalama."""
    fp = os.path.join(out_root, jid, "seritler.json")
    try:
        return os.path.isfile(fp) and z.getinfo(onek + "seritler.json").file_size == os.path.getsize(fp)
    except KeyError:
        return False


def ice_al(zip_yol, out_root, motor=None):
    """Paketi açar. Dönüş: {"tur", "sarkilar": [yeni id], "ad"?, "setlist"?}"""
    with zipfile.ZipFile(zip_yol) as z:
        try:
            pk = json.loads(z.read("paket.json").decode("utf-8"))
        except KeyError:
            raise ValueError("Bu dosya Müzik Analiz paketi değil (paket.json yok)")
        if pk.get("tur") == "sarki":
            jid = str(pk.get("id") or "sarki")
            if _ayni_mi(out_root, jid, z, "sarki/"):
                return {"tur": "sarki", "sarkilar": [jid], "ad": pk.get("ad"), "zaten": True}
            yeni = _yeni_id(out_root, jid)
            _cikar(z, "sarki/", os.path.join(out_root, yeni))
            return {"tur": "sarki", "sarkilar": [yeni], "ad": pk.get("ad")}
        if pk.get("tur") == "setlist":
            return _setlist_ice(z, pk, out_root, motor)
        if pk.get("tur") != "proje":
            raise ValueError("Bilinmeyen paket türü")
        harita = {}
        for jid in pk.get("sarkilar", []):
            jid = str(jid)
            if _ayni_mi(out_root, jid, z, f"sarkilar/{jid}/"):
                harita[jid] = jid
                continue
            yeni = _yeni_id(out_root, jid)
            _cikar(z, f"sarkilar/{jid}/", os.path.join(out_root, yeni))
            harita[jid] = yeni
        medya_kok = os.path.join(out_root, "canli", "dosyalar")
        medya_yeni = {}
        for ic, ad in (pk.get("medya") or {}).items():
            if not _guvenli(ic):
                continue
            os.makedirs(medya_kok, exist_ok=True)
            ad = os.path.basename(str(ad)) or os.path.basename(ic)
            fp = os.path.join(medya_kok, ad)
            if os.path.exists(fp) and os.path.getsize(fp) != z.getinfo(ic).file_size:
                fp = os.path.join(medya_kok, os.path.basename(ic))  # aynı adlı başka dosya var: paketteki adla
            with z.open(ic) as src, open(fp, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            medya_yeni[ic] = fp
        eski_yol = {v: k for k, v in (pk.get("medya_yol") or {}).items()}  # paket içi -> eski tam yol

    def duzelt(sl):
        sl = json.loads(json.dumps(sl))
        for p in sl.get("parcalar", []):
            a = p.get("analiz")
            if a and a in harita:
                p["analiz"] = harita[a]
                p["dosya"] = os.path.join(out_root, harita[a], os.path.basename(p.get("dosya") or ""))
            elif p.get("dosya"):
                for ic, eski in eski_yol.items():
                    if eski == p["dosya"] and ic in medya_yeni:
                        p["dosya"] = medya_yeni[ic]
        return sl

    sonuc = {"tur": "proje", "sarkilar": list(harita.values())}
    if motor is not None:
        d = os.path.join(motor.kok, "setlistler")
        os.makedirs(d, exist_ok=True)
        for ad, sl in (pk.get("setlistler") or {}).items():
            ad = "".join(c for c in str(ad) if c.isalnum() or c in " _-").strip()[:40] or "setlist"
            json.dump(duzelt(sl), open(os.path.join(d, ad + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if pk.get("setlist"):
            motor.setlist_ayarla(duzelt(pk["setlist"]))
            sonuc["setlist"] = motor.setlist.get("ad")
    sira = [harita.get(str(x), str(x)) for x in pk.get("sira") or []]
    if sira:
        sonuc["sira"] = sira
    return sonuc
