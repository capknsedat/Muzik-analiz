"""Müzik analizi + ışık planı (tek komut).

Kullanım:
    python3 analiz.py parca.mp3 [--cikti klasor] [--ma3-seq 101] [--ma3-tc 101] [--ma3-exec 1.201]

Adımlar:
  1. Tempo, vuruş, ölçü başı (madmom + kesin ızgara)
  2. Ton (key) ve Camelot kodu
  3. Enstrüman ayırma: davul / bas / vokal / diğer, davul -> kick / snare / zil / tom
  4. Her vuruş: kick, snare, clap, hat, openhat, shaker, cymbal (crash/zil), tom + bas ve synth notaları
  5. Ölçü tablosu, bölümler (intro, build-up, drop, breakdown, nakarat...), tekrarlar
  6. Ritim döngüleri (kaç ölçüde bir tekrar ediyor), fill'ler, desenler
  7. Riser, impact, boşluk, snare roll
  8. Tür/tarz tahmini
  9. Işık planı: cue listesi, bölüm sequence'ları, vuruşa kilitli timecode olayları
Çıktılar klasörde: rapor.txt, sonuc.json, cue_listesi.csv, timecode_olaylari.csv,
isik_plani.json, vuruslar.mid, etiketler_*.txt (Audacity), kontrol.wav, grafik.png, harita.png,
grandma3/ (timecode + kurulum macrosu + KURULUM.txt)
"""
import argparse
import json
import os
import sys
import time

try:  # torch, essentia / madmom'dan ÖNCE yüklenmeli; sonradan yüklenince bazı kurulumlarda MKL
    import torch  # noqa: F401  "Cannot load libtorch_cpu.so" diyerek süreci çökertiyor
except ImportError:
    pass

import numpy as np
import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ritim  # noqa: E402
import ton  # noqa: E402
import vurus  # noqa: E402
import yapi  # noqa: E402
import stil  # noqa: E402
import isik  # noqa: E402
import cikti  # noqa: E402
import harita  # noqa: E402
import ma3  # noqa: E402

SR = 44100


def fmt(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def mix_curves(y):
    """Miks için 100 fps eğriler: toplam, alçak (<150 Hz), tiz (>4 kHz), parlaklık."""
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=vurus.HOP))
    f = librosa.fft_frequencies(sr=SR, n_fft=2048)
    P = S ** 2
    db = lambda v: librosa.power_to_db(v + 1e-12, ref=1.0)  # noqa: E731
    cent = librosa.feature.spectral_centroid(S=S, sr=SR)[0]
    return {"mix_db": db(P.sum(0)), "low_db": db(P[f < 150].sum(0)), "high_db": db(P[f > 4000].sum(0)),
            "centroid": cent}


def ritim_grid(r):
    """Zaman -> (vuruş, 16'lık) konumu; vurus.detect_all snare/clap desenini bu konumlara göre tamamlar."""
    def grid(t):
        try:
            _, beat, sub, dev_ms = ritim.grid_position(t, r)
        except Exception:
            return None
        return (beat, sub) if abs(dev_ms) <= 40 else None
    return grid


def loudness(y2, sr):
    """Ses ölçümü (BS.1770 yaklaşımı): entegre LUFS, tepe dBFS, crest (tepe/RMS) dB.
    K-ağırlıklı filtre ve 400 ms bloklarla -70 LUFS mutlak + -10 LU göreli kapı."""
    from scipy.signal import lfilter

    def biquad(kind, fc, q, gain_db=0.0):
        A = 10 ** (gain_db / 40)
        w = 2 * np.pi * fc / sr
        al = np.sin(w) / (2 * q)
        c = np.cos(w)
        if kind == "shelf":
            sa = 2 * np.sqrt(A) * al
            b = [A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa)]
            a = [(A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa]
        else:
            b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
            a = [1 + al, -2 * c, 1 - al]
        return np.array(b) / a[0], np.array(a) / a[0]

    ch = y2 if y2.ndim == 2 else y2[None]
    b1, a1 = biquad("shelf", 1500.0, 1 / np.sqrt(2), 4.0)
    b2, a2 = biquad("hp", 38.0, 0.5)
    kw = np.stack([lfilter(b2, a2, lfilter(b1, a1, c)) for c in ch])
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    ms = np.array([np.mean(kw[:, i:i + blk] ** 2, axis=1).sum() for i in range(0, max(1, kw.shape[1] - blk), hop)])
    lk = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[lk > -70]
    lufs = None
    if len(g):
        rel = -0.691 + 10 * np.log10(g.mean()) - 10
        g2 = ms[(lk > -70) & (lk > rel)]
        lufs = round(float(-0.691 + 10 * np.log10(g2.mean())), 1) if len(g2) else None
    peak = float(np.max(np.abs(ch))) + 1e-12
    rms = float(np.sqrt(np.mean(ch ** 2))) + 1e-12
    return {"lufs": lufs, "tepe_db": round(float(20 * np.log10(peak)), 1), "rms_db": round(float(20 * np.log10(rms)), 1),
            "crest_db": round(float(20 * np.log10(peak / rms)), 1)}


def _etiket_duzelt(sections):
    """Bariz etiket hatalarını düzeltir (kısa ve alışılmadık yapılı parçalarda görülenler)."""
    if not sections:
        return sections
    E = [s.get("enerji_seviye", 5) for s in sections]
    mx = max(E)
    var_drop = any(s["label"] == "drop" for s in sections)
    for i, s in enumerate(sections):
        n = s["end_bar"] - s["start_bar"]
        onceki = sections[i - 1] if i else None
        if i == 0 and E[i] <= 4 and s["label"] in ("build-up", "groove", "verse", "breakdown"):
            s["label"] = "intro"  # şarkı sakin başlıyorsa ilk bölüm intro'dur
        elif i > 0 and s["label"] == "intro" and (onceki["label"] != "intro" or E[i] > 4):
            s["label"] = "verse" if s.get("has_vocal") else "groove"  # intro yalnız başta olur
        elif s["label"] == "build-up" and onceki and onceki["label"] in ("drop", "nakarat") and n >= 6:
            s["label"] = "breakdown"  # doruktan sonra uzun ve düşük bölüm: nefes
        elif (var_drop and s["label"] in ("groove", "verse") and E[i] >= mx - 1 and onceki
              and onceki["label"] in ("breakdown", "build-up")):
            s["label"] = "drop"  # kırılmadan sonra en yüksek enerjiye dönüş
    cnt = {}
    for s in sections:
        cnt[s["label"]] = cnt.get(s["label"], 0) + 1
        s["ad"] = f"{s['label']} {cnt[s['label']]}"
    return sections


AI_AD = {"intro": "intro", "outro": "outro", "verse": "kıta", "chorus": "nakarat", "bridge": "köprü",
         "inst": "enstrümantal", "solo": "solo", "break": "break"}
AYNI = {("verse", "kıta"), ("nakarat", "nakarat"), ("intro", "intro"), ("outro", "outro"), ("breakdown", "break")}


def _ai_adi_ekle(sections):
    """Enerji etiketi (drop / build-up / breakdown ...) kalır; AI bölüm modelinin dediği farklıysa yanına eklenir:
    'drop 2 (nakarat)', 'groove 1 (solo)'. Böylece hem ışık mantığı hem şarkı yapısı görünür."""
    if len({s.get("aio") for s in sections if s.get("aio")}) <= 1:
        return sections  # AI her yere aynı şeyi dediyse (kısa parçalarda olur) bilgi taşımaz
    for s in sections:
        a = AI_AD.get(s.get("aio") or "")
        if a and s["label"] not in ("intro", "outro") and (s["label"], a) not in AYNI:
            s["ad"] = f"{s['ad']} ({a})"
    return sections


def analyze(path, outdir, log=print, ma3_opts=None):
    t_start = time.time()
    os.makedirs(outdir, exist_ok=True)
    log("ses yükleniyor")
    import ses
    path = ses.konsol_icin(path, outdir)  # flac / m4a / mp4 ... -> wav (MA3 ve Reaper için)
    y2 = ses.oku(path, SR)
    if y2.ndim == 1:
        y2 = np.stack([y2, y2])
    y = y2.mean(0)
    dur = len(y) / SR

    log("tempo ve ölçü başları")
    r = ritim.track(y, SR)
    log("ton (key)")
    key = ton.detect_key(y, SR)

    curves = mix_curves(y)
    import ayristir
    stems2 = ayristir.separate_cached(path, os.path.join(outdir, ".onbellek"), log=log)
    stems = {k: v.mean(0) for k, v in stems2.items()}
    ek = None
    if os.environ.get("MUZIK_DERIN", "1") != "0" and (ma3_opts or {}).get("derin", True):
        import ekstra
        ek = ekstra.calistir(path, stems2, os.path.join(outdir, ".onbellek"), log=log)
    log("vuruşlar ve notalar")
    events, stem_curves = vurus.detect_all(stems, y, grid=ritim_grid(r))
    harm = stems["other"] + stems["bass"]

    n = len(curves["mix_db"])
    tt = np.arange(n) / vurus.FPS
    env = {k: (tt, v) for k, v in curves.items() if k != "centroid"}
    for k, v in stem_curves.items():
        if k in ("drums", "bass", "vocals", "other"):
            m = min(n, len(v))
            env[f"{k}_db"] = (tt[:m], v[:m])
    if "mix" in stem_curves:
        m = min(n, len(stem_curves["mix"]))
        env["smix_db"] = (tt[:m], stem_curves["mix"][:m])
    ek_curves = {}
    if ek:
        for k, v in ek["stems"].items():
            c = vurus.egri(v)
            m = min(n, len(c))
            ek_curves[k] = c[:m]
            env[f"{k}_db"] = (tt[:m], c[:m])

    log("ölçüler, bölümler, döngüler")
    bars = yapi.bar_table(r, events, env, dur)
    # Ölçü başına kroma (akor/nota içeriği): kıta ile nakaratı ayırmak için bölümlemeye de girer
    harm = stems["other"] + stems["bass"]
    C = librosa.feature.chroma_stft(y=harm + stems.get("vocals", 0) * 0.5, sr=SR, hop_length=4410)
    ct = np.arange(C.shape[1]) / 10.0
    for b in bars:
        m = (ct >= b["start"]) & (ct < b["end"])
        v = C[:, m].mean(1) if m.any() else np.zeros(12)
        b["chroma"] = v / (np.linalg.norm(v) + 1e-9)
    levels, _ = yapi.energy_levels(bars)
    for b, lv in zip(bars, levels):
        b["enerji_seviye"] = lv
    bounds, nov, off = yapi.segment_v2(bars)
    bar_lab = None
    if ek and ek.get("aio"):  # All-In-One sınırları (intro / verse / chorus) varsa onlar kullanılır
        own = bounds
        bounds, bar_lab = ekstra.bolum_sinirlari(ek["aio"], bars)
        # AI kısa ya da alışılmadık parçalarda sınır kaçırabiliyor: enerjide belirgin sıçrama olan (önceki 2 ölçü
        # ile sonraki 2 ölçünün ortalaması 3+ seviye farklı) kendi sınırlarımızı da ekle.
        lv = np.array(levels, float)
        sk = {i: abs(lv[i:i + 2].mean() - lv[i - 2:i].mean()) for i in range(2, len(lv) - 1)}
        ek_b = []
        for k in sorted(sk, key=lambda i: -sk[i]):  # en büyük sıçramadan başla
            if sk[k] < 3:
                break
            # tam yer: k'nin bir öncesi/sonrası içinde tek ölçüde 2+ seviye değişen ilk ölçü
            yon = np.sign(lv[k:k + 2].mean() - lv[k - 2:k].mean())
            for j in (k - 1, k, k + 1):
                if 1 <= j < len(lv) and (lv[j] - lv[j - 1]) * yon >= 2:
                    k = j
                    break
            if all(abs(k - x) >= 2 for x in bounds + ek_b):
                ek_b.append(k)
        if ek_b:
            bounds = sorted(set(bounds) | set(ek_b))
    sections = [{"start_bar": bounds[j], "end_bar": bounds[j + 1]} for j in range(len(bounds) - 1)]
    if bar_lab:
        for sc_ in sections:
            ls = bar_lab[sc_["start_bar"]:sc_["end_bar"]]
            sc_["aio_k"] = max(set(ls), key=ls.count) if ls else ""
    turler = None
    if ek:
        try:  # tür (AudioSet): funk / pop / rock ise four-on-the-floor olsa da kıta / nakarat etiketleri
            import enstruman
            log("tür tanıma (AudioSet)")
            turler = enstruman.turler(y, SR)
        except Exception as e:
            ek["hatalar"].append(f"tür tanıma: {type(e).__name__}: {e}")
    sections = yapi.label(sections, bars)
    sections = yapi.section_energy(sections, levels)
    sections = yapi.relabel_v2(sections, bars)
    sections = yapi.pop_labels(sections, bars)
    if bar_lab:
        sections = ekstra.etiketle(sections, bar_lab)
    sections = _etiket_duzelt(sections)
    sections = _ai_adi_ekle(sections)
    sections = yapi.repetition_letters(sections, bars)
    sections = yapi.loops(sections, bars)
    tr_curves = {"high_db": (tt, curves["high_db"]), "mix_db": (tt, curves["mix_db"]),
                 "centroid": (tt, curves["centroid"])}
    trans = yapi.transitions(r, bars, sections, tr_curves, events, roll=yapi.roll_bars(bars, sections))
    sc = {k: v for k, v in stem_curves.items() if k in ("vocals", "bass", "other")}
    mixc = stem_curves.get("mix", curves["mix_db"])
    araliklar = yapi.ranges(r, bars, sections, trans, levels, stem_t=tt, stem_curves=sc, mix_db=mixc)

    an = {
        "dosya": os.path.basename(path), "mp3_yol": os.path.abspath(path), "sure": round(dur, 2),
        "ritim": {"bpm": r["bpm"], "sabit_tempo": r["sabit_tempo"], "izgara_uyumu": r["izgara_uyumu"],
                  "olcu_basina_vurus": r["beats_per_bar"],
                  "olcu_suresi": round(r["beats_per_bar"] * 60 / r["bpm"], 3),
                  "vuruslar": [round(float(b), 3) for b in r["beats"]],
                  "olcu_baslari": [b["start"] for b in bars]},
        "ton": key, "olculer": bars, "bolumler": sections, "gecisler": trans, "olaylar": events,
        "enerji": levels, "fraz_fazi": int(off), "araliklar": araliklar,
        "dj_cue": yapi.dj_cues(sections, bars),
        "ses": loudness(y2, SR),
    }
    if ek:
        an["derin"] = {"aio": ek.get("aio"), "hatalar": ek["hatalar"], "sureler": ek.get("sureler", {}),
                       "notalar": ek["notalar"], "stemler": sorted(ek["stems"])}
        try:  # kanal başına enstrüman tanıma (AudioSet) + tür
            import enstruman
            log("enstrüman tanıma (AudioSet)")
            an["derin"]["enstrumanlar"] = enstruman.tani(ek["stems"], bars, log=log)
            an["derin"]["turler"] = turler if turler is not None else enstruman.turler(y, SR)
        except Exception as e:
            ek["hatalar"].append(f"enstrüman tanıma: {type(e).__name__}: {e}")
            log(f"enstrüman tanıma atlandı: {e}")
        try:  # notalardan riff / melodi tekrarları
            import melodi
            an["derin"]["riffler"] = melodi.hepsi(ek["notalar"], bars)
        except Exception as e:
            ek["hatalar"].append(f"riff: {type(e).__name__}: {e}")
    an["tur"] = stil.guess(an)
    log("ışık planı")
    an["isik"] = isik.build_plan(an)

    log("çıktılar yazılıyor")
    isik.write_outputs(an["isik"], outdir)
    cikti.write_midi(an, os.path.join(outdir, "vuruslar.mid"))
    cikti.write_labels(an, outdir)
    cikti.write_check_audio(an, y, SR, os.path.join(outdir, "kontrol.wav"))
    cikti.plot(an, os.path.join(outdir, "grafik.png"))
    log("görsel harita")
    C = librosa.feature.chroma_stft(y=harm, sr=SR, hop_length=4410)
    ct = np.arange(C.shape[1]) / 10.0
    bar_chroma = [C[:, (ct >= b["start"]) & (ct < b["end"])].mean(1) if ((ct >= b["start"]) & (ct < b["end"])).any()
                  else np.zeros(12) for b in bars]
    hc = {"t": tt, "mix": stem_curves.get("mix", curves["mix_db"])}
    for k2 in ("vocals", "bass", "other"):
        if k2 in stem_curves:
            hc[k2] = stem_curves[k2]
    hc.update(ek_curves)
    if ek and ek["notalar"]:
        try:
            ekstra.nota_midi(ek["notalar"], r["bpm"], os.path.join(outdir, "notalar.mid"))
        except Exception as e:
            log(f"nota MIDI yazılamadı: {e}")
    harita.draw(an, y, SR, os.path.join(outdir, "harita.png"), curves=hc, bar_chroma=bar_chroma)
    harita.draw(an, y, SR, os.path.join(outdir, "harita_vurus.png"), curves=hc, bar_chroma=bar_chroma, vurus=True)
    log("grandMA3 dosyaları")
    rows = harita.build_rows(an, hc, bar_chroma)
    import oneri
    oneri.yaz(oneri.oneriler(an, rows), os.path.join(outdir, "efekt_onerileri.txt"))
    import serit
    import reaper
    sd = serit.from_analysis(an)
    if os.environ.get("MUZIK_KANAL", "1") != "0":
        import ekstra
        kan = dict(stems2)
        if ek:
            kan.update(ek.get("stems2") or ek["stems"])
        try:
            sd["kanallar"] = ekstra.kanallari_yaz(kan, outdir, log=log)
        except Exception as e:
            log(f"kanallar yazılamadı: {e}")
    mo = ma3_opts or {}
    sd["ma3"].update({k: mo[k] for k in ("seq_base", "tc_no") if mo.get(k)})
    try:  # senaryo: hangi bölümde hangi sequence hangi cue mantığıyla (ışık yazılmaz)
        import kurgu
        sd["kurgu"] = kurgu.senaryo(sd, None)
        an["kurgu"] = sd["kurgu"]
    except Exception as e:
        log(f"senaryo atlandı: {e}")
    serit.kaydet(sd, os.path.join(outdir, "seritler.json"))
    log("Reaper projesi")
    reaper.yaz(sd, os.path.join(outdir, os.path.splitext(an["dosya"])[0] + ".rpp"))
    _spec = serit.ma3_spec(sd, exec_spec=mo.get("exec_spec"))
    an["ma3"] = ma3.write_spec(_spec, outdir)
    try:
        import tc_gorsel
        tc_gorsel.ciz(sd, _spec, os.path.join(outdir, "timecode_gorunum.png"), mp3=sd.get("mp3"))
    except Exception as e:
        log(f"timecode görünümü çizilemedi: {e}")
    try:
        import blok_gorsel
        blok_gorsel.ciz(sd, os.path.join(outdir, "bloklar.png"))
    except Exception as e:
        log(f"bloklar haritası çizilemedi: {e}")
    report = make_report(an)
    open(os.path.join(outdir, "rapor.txt"), "w", encoding="utf-8").write(report + "\n")
    js = {k: v for k, v in an.items() if k not in ("olculer", "olaylar", "isik", "ma3", "derin")}
    if "derin" in an:
        js["derin"] = {k: v for k, v in an["derin"].items() if k != "notalar"}
        js["derin"]["nota_sayisi"] = {k: len(v) for k, v in an["derin"]["notalar"].items()}
    js["olculer"] = [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in b.items() if k not in ("pattern", "chroma")}
                     for b in bars]
    js["olaylar"] = [{"t": round(t, 3), "sinif": c, "guc": round(s, 2), "kaynak": src} for t, c, s, src in events]
    json.dump(js, open(os.path.join(outdir, "sonuc.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    log(f"bitti ({time.time() - t_start:.0f} sn)")
    return an, report


def make_report(an):
    r = an["ritim"]
    k = an["ton"]
    L = []
    L.append(f"PARÇA: {an['dosya']}  ({fmt(an['sure'])})")
    L.append(f"BPM: {r['bpm']}  ({'sabit tempo' if r['sabit_tempo'] else 'değişken tempo, ortalama'})  |  "
             f"{r['olcu_basina_vurus']}/4  |  1 ölçü = {r['olcu_suresi']} sn  |  {len(an['olculer'])} ölçü")
    L.append(f"TON: {k['key']} {k['scale']} ({k['ad']}), Camelot {k['camelot']}  güven {k['guven']:.2f}"
             + (f"  | yakın adaylar: {', '.join(k['alternatifler'])}" if k["alternatifler"] else ""))
    sv = an.get("ses") or {}
    if sv:
        L.append(f"SES: {sv['lufs']} LUFS (entegre, yaklaşık)  |  tepe {sv['tepe_db']} dBFS  |  crest {sv['crest_db']} dB"
                 + ("  (sıkıştırılmış, yoğun master)" if sv["crest_db"] < 8 else ""))
    t = an["tur"]["adaylar"]
    ai = (an.get("derin") or {}).get("turler")
    if ai:  # AudioSet tür olasılıkları varsa onlar (kural tabanlı tahmin yedekte)
        L.append("TÜR (AI): " + " / ".join(f"{x} ({p:.2f})" for x, p in ai[:3])
                 + "   |  kural tahmini: " + t[0]["tur"])
    else:
        L.append("TÜR (tahmin): " + " / ".join(f"{c['tur']} ({c['neden']})" for c in t))
    L.append("")
    L.append("YAPI")
    gen = max([14] + [len(s_['ad']) + 2 for s_ in an["bolumler"]])
    L.append(f"{'bölüm':<{gen}}{'tekrar':<7}{'ölçü':<10}{'zaman':<20}{'enerji':<8}{'sev':<4}{'döngü':<8}"
             f"{'kick':>5}{'snr':>5}{'clap':>5}{'hat':>5}{'shk':>5}  bas vokal")
    for s in an["bolumler"]:
        L.append(f"{s['ad']:<{gen}}{s.get('tekrar',''):<7}{s['ilk_olcu']:>3}-{s['son_olcu']:<6}"
                 f"{fmt(s['start'])}-{fmt(s['end']):<10}{s['energy']:<8.2f}{s.get('enerji_seviye', 0):<4}"
                 f"{(str(s['dongu_olcu'])+' ölçü') if s.get('dongu_olcu') else '-':<8}"
                 f"{s['kick']:>5.1f}{s['snare']:>5.1f}{s['clap']:>5.1f}{s['hat']:>5.1f}{s['shaker']:>5.1f}  "
                 f"{'var' if s['has_bass'] else 'yok':<4}{'var' if s['has_vocal'] else 'yok'}"
                 + (f"  koro" if s.get("koro", -99) > -30 else "")
                 + (f"  [AI: {s['aio']}]" if s.get("aio") else "")
                 + ("  NAKARAT" if s.get("nakarat") else ""))
    d = an.get("derin")
    if d:
        L.append("")
        L.append("DERİN ANALİZ: " + ", ".join(f"{k} {v} sn" for k, v in d.get("sureler", {}).items())
                 + "  |  ek stem: " + (", ".join(d["stemler"]) or "-")
                 + "  |  nota: " + (", ".join(f"{k} {len(v)}" for k, v in d["notalar"].items()) or "-"))
        if d.get("aio"):
            L.append("  AI bölümler: " + "  ".join(f"{fmt(x['start'])} {x['label']}" for x in d["aio"]["segments"]
                                                   if x["label"] not in ("start", "end")))
        if d.get("turler"):
            L.append("  TÜR (AI): " + ", ".join(f"{t} {p:.2f}" for t, p in d["turler"]))
        for k, v in (d.get("enstrumanlar") or {}).items():
            if v:
                L.append(f"  {k} kanalında: " + ", ".join(x["ad"] for x in v))
        for r in d.get("riffler") or []:
            L.append(f"  {r['ad']} {r['harf']}: {r['uzunluk']} ölçü x {r['tekrar']}  ({r['notalar']})  ölçü "
                     + ", ".join(str(an["olculer"][a]["bar"]) for a, _ in r["araliklar"][:10]))
        for h in d.get("hatalar", []):
            L.append("  atlandı: " + h)
    if an.get("enerji"):
        L.append("")
        L.append("ENERJİ (ölçü başına 1-10)")
        lv = an["enerji"]
        for i in range(0, len(lv), 32):
            L.append(f"  {an['olculer'][i]['bar']:>4}: " + " ".join(
                "".join(str(min(x, 9)) if x < 10 else "X" for x in lv[j:j + 8]) for j in range(i, min(i + 32, len(lv)), 8)))
    if an.get("kurgu"):
        L.append("")
        L.append("SENARYO: hangi bölümde hangi sequence, hangi cue mantığıyla (look'ları sen kurarsın)")
        for h in an["kurgu"]["hikaye"]:
            L.append("  " + h)
    L.append("")
    L.append("GEÇİŞLER")
    for tr in an["gecisler"]:
        L.append(f"  {tr['tur']:<11}{fmt(tr['baslangic'])} - {fmt(tr['bitis'])}  ({tr['guc_db']})")
    if not an["gecisler"]:
        L.append("  (yok)")
    L.append("")
    L.append("RİTİM DESENLERİ (16'lık; x vuruş, o kısık vuruş)")
    for s in an["bolumler"]:
        if not s.get("desen"):
            continue
        bits = [f"döngü {s['dongu_olcu']} ölçü" if s.get("dongu_olcu") else "sabit döngü yok"]
        if s.get("fill_olculeri"):
            bits.append(f"fill ölçüleri: {s['fill_olculeri']}")
        L.append(f"  {s['ad']} ({', '.join(bits)})")
        for line in s["desen"]:
            L.append("    " + line)
    if an.get("araliklar"):
        L.append("")
        L.append("ARALIKLAR (başlangıç - bitiş, süre)")
        for x in an["araliklar"]:
            if x["tur"] in ("fraz", "bolum"):
                continue
            L.append(f"  {x['tur']:<11}{fmt(x['baslangic'])} - {fmt(x['bitis'])}  ({x['sure']:.2f} sn)  {x['ad']}")
    if an.get("dj_cue"):
        L.append("")
        L.append("DJ CUE NOKTALARI: " + ", ".join(f"{c['no']}) {fmt(c['zaman'])} {c['ad']}" for c in an["dj_cue"]))
    cnt = {}
    for _, c, _, _ in an["olaylar"]:
        cnt[c] = cnt.get(c, 0) + 1
    L.append("")
    L.append("TESPİT EDİLEN OLAYLAR: " + ", ".join(f"{c} {n}" for c, n in sorted(cnt.items(), key=lambda kv: -kv[1])))
    p = an["isik"]
    L.append("")
    L.append(f"IŞIK PLANI: {len(p['cue_listesi'])} cue, {len(p['timecode_olaylari'])} vuruşa kilitli timecode olayı")
    for c in p["cue_listesi"]:
        L.append(f"  Cue {c['cue']:<4}{c['tc']}  {c['sequence']:<10}{c['ad']}"
                 + (f"  (fade {c['fade']} sn)" if c["fade"] else "") + (f"  - {c['not']}" if c["not"] else ""))
    m = an.get("ma3")
    if m:
        L.append("")
        L.append(f"GRANDMA3: {len(m['timecodes'])} timecode ({', '.join(str(t['no']) + ' ' + t['ad'] for t in m['timecodes'])}) + "
                 f"{len(m['sequenceler'])} sequence (grandma3/KURULUM.txt)")
        for sq in m["sequenceler"]:
            L.append(f"  Sequence {sq['no']:<5}{sq['ad']:<26}{len(sq['cues']):>2} cue {len(sq['olaylar']):>5} olay")
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Müzik analizi + ışık planı")
    ap.add_argument("dosya")
    ap.add_argument("--cikti", default=None)
    ap.add_argument("--ma3-seq", type=int, default=101, help="grandMA3: ilk sequence numarası (varsayılan 101)")
    ap.add_argument("--ma3-tc", type=int, default=101, help="grandMA3: timecode havuz numarası (varsayılan 101)")
    ap.add_argument("--ma3-exec", default=None, help="grandMA3: sayfa.executor, ör. 1.201 (verilmezse atama yapılmaz)")
    a = ap.parse_args()
    out = a.cikti or os.path.splitext(a.dosya)[0] + "_analiz"
    ex = None
    if a.ma3_exec:
        pg, e = a.ma3_exec.split(".")
        ex = (int(pg), int(e))
    _, rep = analyze(a.dosya, out, log=lambda s: print("•", s, flush=True),
                     ma3_opts={"seq_base": a.ma3_seq, "tc_no": a.ma3_tc, "exec_spec": ex})
    print()
    print(rep)
    print(f"\nÇıktılar: {out}/")
