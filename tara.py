"""Seçili aralıkta yeniden analiz: kanal ayırma tekrar yapılmaz, analizde ayrılmış kanallar (outdir/kanallar/*.mp3)
yalnız o aralıkta daha hassas taranır. Bulunanlar düzenleyiciye döner; var olan olaylara dokunulmaz (yakınında olay
varsa yeni sayılmaz). Dosyaya yazılmaz: düzenleyici ekler, Geri al ile geri alınır, Kaydet ile kalıcı olur."""
import os
import numpy as np

SR = 22050
HOP = 256
# satır -> (kanal dosyası, olay uzunluğu sn (0 = nokta), en kısa ara sn, ad)
VURUS = {"KICK": ("kick", 0.05, 0.11, "kick"), "SNARE": ("snare", 0.03, 0.11, "snare"), "HAT": ("cymbals", 0.0, 0.07, "hat"),
         "TOM": ("toms", 0.05, 0.09, "tom")}
# süreli satırlar: kanal o aralıkta duyuluyorsa bölge (bas varken, vokal varken)
SURELI = {"BAS": ("bass", "bas"), "VOKAL": ("lead", "vokal")}
# hassasiyet: çarpan (şarkının güçlü vuruşlarına göre eşik) ve süreli bölgeler için dB payı
HASSAS = {"normal": (0.30, 0.0), "hassas": (0.17, 4.0), "cok": (0.09, 8.0)}

_ON = {}  # dosya + mtime -> (zarf, ref) (aynı şarkıda ikinci taramada tekrar çözülmesin)


def _kanal(outdir, ad):
    for uz in (".mp3", ".wav", ".flac"):
        p = os.path.join(outdir, "kanallar", ad + uz)
        if os.path.isfile(p):
            return p
    return None


def _yukle(p):
    import ses
    key = (p, os.path.getmtime(p))
    if key not in _ON:
        y = ses.oku(p, SR, mono=True)
        _ON.clear()  # bellek: yalnız son birkaç kanal
        _ON[key] = y
    return _ON[key]


def _zarf(y):
    import librosa
    return librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)


def _vuruslar(y, t0, t1, carpan, ara):
    import librosa
    env = _zarf(y)
    ref = float(np.percentile(env, 99.5)) or 1.0
    a, b = max(0, int(t0 * SR / HOP)), min(len(env), int(t1 * SR / HOP) + 1)
    if b - a < 3:
        return []
    seg = env[a:b]
    w = max(1, int(ara * SR / HOP))
    pk = librosa.util.peak_pick(seg, pre_max=w, post_max=w, pre_avg=w * 2, post_avg=w * 2, delta=carpan * ref * 0.35, wait=w)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    rref = float(np.percentile(rms, 99)) or 1.0
    out = []
    for i in pk:
        if seg[i] < carpan * ref:
            continue
        k = a + i
        if rms[min(k + 2, len(rms) - 1)] < rref * 0.03:  # sızıntı / sessizlik
            continue
        out.append((float(librosa.frames_to_time(k, sr=SR, hop_length=HOP)), min(1.0, float(seg[i] / ref))))
    return out


def _bolgeler(y, t0, t1, pay):
    import librosa
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
    db = 20 * np.log10(rms + 1e-9)
    act = db[db > db.max() - 40]
    esik = float(np.percentile(act, 40)) - pay if len(act) else db.max() - 20
    a, b = max(0, int(t0 * SR / HOP)), min(len(db), int(t1 * SR / HOP) + 1)
    out, bas = [], None
    for k in range(a, b):
        on = db[k] > esik
        if on and bas is None:
            bas = k
        if (not on or k == b - 1) and bas is not None:
            s, e = bas * HOP / SR, k * HOP / SR
            if e - s >= 0.5:
                out.append((s, e, float(min(1.0, max(0.0, (db[bas:k].mean() - esik) / 20)))))
            bas = None
    return out


def tara(outdir, data, t0, t1, hassasiyet="hassas"):
    """data: düzenleyicinin şu anki verisi (müzik zamanında). Dönüş: {satır adı: [yeni olaylar]}, özet"""
    t0, t1 = sorted((max(0.0, float(t0)), float(t1)))
    carpan, pay = HASSAS.get(str(hassasiyet), HASSAS["hassas"])
    import serit
    var = {s["ad"]: s for s in data.get("seritler", []) if s.get("bulgu")}
    tanim = {a: {"ad": a, "tur": t, "renk": r, "aciklama": ac} for a, t, r, ac in serit.SERITLER}
    ekle, ozet, yeni_satir = {}, [], {}
    olur = lambda satir: satir in var or satir in tanim  # satırı olmayan ve tanımı da olmayan (TOM) atlanır
    for satir, (kanal, uz, ara, ad) in VURUS.items():
        p = _kanal(outdir, kanal)
        if not p or not olur(satir):
            continue
        eski = sorted(e["bas"] for e in (var.get(satir) or {}).get("olaylar", []))
        yeni = []
        for t, g in _vuruslar(_yukle(p), t0, t1, carpan, ara):
            if any(abs(t - x) < ara * 0.8 for x in eski) or any(abs(t - e["bas"]) < ara for e in yeni):
                continue
            yeni.append({"bas": round(t, 3), "bit": round(t + uz, 3), "ad": ad, "cue": 1, "fade": 0.0, "guc": round(g, 2), "yeni_tarama": True})
        if yeni:
            ekle[satir] = yeni
            ozet.append(f"{satir} +{len(yeni)}")
    for satir, (kanal, ad) in SURELI.items():
        p = _kanal(outdir, kanal)
        if not p or not olur(satir):
            continue
        eski = [(e["bas"], e["bit"]) for e in (var.get(satir) or {}).get("olaylar", [])]
        yeni = []
        for s, e, g in _bolgeler(_yukle(p), t0, t1, pay):
            # var olan bölgelerin dışında kalan parçalar
            parca = [(s, e)]
            for a, b in eski:
                parca = [q for x in parca for q in ((x[0], min(x[1], a)), (max(x[0], b), x[1])) if q[1] - q[0] >= 0.5]
            for a, b in parca:
                yeni.append({"bas": round(a, 3), "bit": round(b, 3), "ad": ad, "cue": 1, "fade": 0.0, "guc": round(g, 2), "yeni_tarama": True})
        if yeni:
            ekle[satir] = yeni
            ozet.append(f"{satir} +{len(yeni)}")
    for satir in ekle:
        if satir not in var:
            yeni_satir[satir] = tanim[satir]
    return ekle, yeni_satir, (" · ".join(ozet) if ozet else "yeni bir şey bulunmadı")
