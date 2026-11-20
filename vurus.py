"""Ayrılmış stem'lerden vuruş/nota olaylarını çıkarır ve sınıflandırır.

kick stem   -> kick
snare stem  -> snare veya clap (gövde tonu ve gürültü yapısına göre)
zil stem    -> hat (kapalı), openhat, shaker, cymbal (crash/zil): eğitilmiş sınıflandırıcı (model/vurus_kapi.joblib);
               snare/kick sızıntısı atılır
tom stem    -> tom/perc (yalnızca tom stem'i o anda baskınsa; yoksa sızıntı sayılır)
bas stem    -> bas notası başlangıçları
diğer stem  -> synth/lead vuruşları (stab, pluck, akor girişleri)
vokal stem  -> vokal cümle başları/bitişleri

Eşikler egitim/stem_degerlendir.py ile gerçek şarkılarda (MDB Drums) ayarlandı.
"""
import json
import os

import numpy as np
import librosa

SR = 44100
HOP = 441
FPS = SR / HOP
HERE = os.path.dirname(os.path.abspath(__file__))
PARAM_PATH = os.path.join(HERE, "model", "vurus_esikleri.json")

DEFAULT = {  # delta (tepe belirginliği), floor_db (stem içi taban), rel_db (miks'e göre), gecikme (sn)
    "kick": {"delta": 0.08, "floor_db": -40, "rel_db": -30, "lag": 0.0},
    "snare": {"delta": 0.08, "floor_db": -40, "rel_db": -30, "lag": 0.0},
    "cymbals": {"delta": 0.06, "floor_db": -45, "rel_db": -35, "lag": 0.0},
    "toms": {"delta": 0.12, "floor_db": -35, "rel_db": -25, "lag": 0.0},
    "bass": {"delta": 0.15, "floor_db": -35, "rel_db": -25, "lag": 0.0},
    "other": {"delta": 0.15, "floor_db": -35, "rel_db": -25, "lag": 0.0},
}


def params():
    p = {k: dict(v) for k, v in DEFAULT.items()}
    if os.path.exists(PARAM_PATH):
        for k, v in json.load(open(PARAM_PATH, encoding="utf-8")).items():
            p.setdefault(k, {}).update(v)
    return p


def spec_db(x):
    S = np.abs(librosa.stft(x.astype(np.float32), n_fft=2048, hop_length=HOP))
    M = librosa.feature.melspectrogram(S=S ** 2, sr=SR, n_mels=64, fmin=25, fmax=18000)
    return S, librosa.power_to_db(M, ref=1.0)


def frame_db(Mdb):
    return librosa.power_to_db(librosa.db_to_power(Mdb).sum(0), ref=1.0)


def egri(x):
    """Stem enerji eğrisi (dB, FPS kare/sn), detect_all eğrileriyle aynı ölçek."""
    return frame_db(spec_db(x)[1])


MEL_F = librosa.mel_frequencies(n_mels=66, fmin=25, fmax=18000)[1:-1]
# Her stem'in onset'i sadece kendi frekans bölgesinden hesaplanır (sızıntıya karşı)
BANDS = {"kick": (25, 300), "snare": (120, 10000), "toms": (60, 1500), "cymbals": (2500, 18000),
         "bass": (25, 400), "other": (150, 18000)}


def onsets(stem_Mdb, mix_e_db, p, stem_e_db=None, band=None):
    """Bir stem'in mel-dB spektrumundan vuruş kareleri ve güçleri."""
    M = stem_Mdb
    if band is not None:
        M = stem_Mdb[(MEL_F >= band[0]) & (MEL_F < band[1])]
    env = librosa.onset.onset_strength(S=M, sr=SR, hop_length=HOP, lag=1, max_size=1)
    env = env / (np.percentile(env, 99.5) + 1e-9)
    pk = librosa.util.peak_pick(env, pre_max=3, post_max=3, pre_avg=10, post_avg=10,
                                delta=p["delta"], wait=3)
    e = frame_db(stem_Mdb) if stem_e_db is None else stem_e_db
    ref = np.percentile(e, 99.5)
    look = np.minimum(pk + 2, len(e) - 1)  # vuruştan hemen sonraki tepe enerjisi
    peak_e = np.maximum(e[pk], e[look])
    keep = (peak_e - ref > p["floor_db"]) & (peak_e - mix_e_db[look] > p["rel_db"])
    pk = pk[keep]
    strength = np.clip((np.maximum(e[pk], e[np.minimum(pk + 2, len(e) - 1)]) - ref + 40) / 40, 0.02, 1.0)
    return pk, strength, env


def decay_time(S_band_db, f, max_frames=120):
    """Vuruştan sonra enerjinin 20 dB düşmesine kadar geçen süre (sn)."""
    seg = S_band_db[f:f + max_frames]
    if not len(seg):
        return 0.0
    pk = seg[:4].max()
    below = np.flatnonzero(seg[2:] < pk - 20)
    return float((below[0] + 2) / FPS) if len(below) else max_frames / FPS


def fine_env(x_hp, t, pre=0.015, post=1.0):
    """Vuruş çevresinde 1 ms çözünürlüklü genlik zarfı (dB)."""
    i0 = max(0, int((t - pre) * SR))
    i1 = min(len(x_hp), int((t + post) * SR))
    seg = np.abs(x_hp[i0:i1])
    w = int(0.001 * SR)
    if len(seg) < w * 4:
        return np.zeros(4) - 120, 0
    env = np.sqrt(np.convolve(seg ** 2, np.ones(w) / w, mode="valid")[::w] + 1e-12)
    return 20 * np.log10(env + 1e-9), int((t - i0 / SR) * 1000)


def highpass(x, fc=3000):
    from scipy import signal as sps
    sos = sps.butter(4, fc, "highpass", fs=SR, output="sos")
    return sps.sosfilt(sos, np.asarray(x, dtype=np.float64))


_FREQS = librosa.fft_frequencies(sr=SR, n_fft=2048)
CYM_BANDS = [(800, 2000), (2000, 4000), (4000, 7000), (7000, 11000), (11000, 16000)]
CYM_FEATS = ["atak_ms", "sonum20_ms", "sonum10_ms", "merkez_hz", "orta_tiz_db"] + \
    [f"bant_{a}_{b}" for a, b in CYM_BANDS]


def cymbal_features(S, f, x_hp):
    """Zil vuruşu özellikleri. Zarf 1 ms çözünürlükte (3 kHz üstü):
    atak = tepeden 20 dB aşağıdaki son noktadan tepeye süre (sürekli ses ise 40),
    sönüm = tepeden 20 / 10 dB düşüş süresi (5 ms yumuşatılmış).
    Spektrum: ağırlık merkezi, 0.8-5 kHz ile 6-16 kHz farkı, 5 bandın toplama göre payı."""
    t = f / FPS
    i0 = max(0, int((t - 0.03) * SR))
    i1 = min(len(x_hp), int((t + 1.2) * SR))
    seg = x_hp[i0:i1]
    w = int(0.001 * SR)
    n = len(seg) // w
    if n < 60:
        return None
    e = 10 * np.log10((seg[:n * w].reshape(n, w) ** 2).mean(1) + 1e-12)
    k0 = int(round((t - i0 / SR) * 1000))
    lo, hi = max(0, k0 - 20), min(n, k0 + 30)
    pk = lo + int(np.argmax(e[lo:hi]))
    pv = e[pk]
    pre = e[max(0, pk - 40):pk + 1]
    below = np.flatnonzero(pre < pv - 20)
    rise = (len(pre) - 1 - below[-1]) if len(below) else 40
    sm = np.convolve(e, np.ones(5) / 5, mode="same")
    a20 = np.flatnonzero(sm[pk:] < pv - 20)
    a10 = np.flatnonzero(sm[pk:] < pv - 10)
    d20 = a20[0] if len(a20) else n - pk
    d10 = a10[0] if len(a10) else n - pk
    spec = S[:, min(f + 1, S.shape[1] - 1)] ** 2
    tot = spec.sum() + 1e-12
    cent = float((_FREQS * spec).sum() / tot)
    db = lambda v: 10 * np.log10(v + 1e-12)  # noqa: E731
    mid = db(spec[(_FREQS > 800) & (_FREQS < 5000)].sum())
    high = db(spec[(_FREQS > 6000) & (_FREQS < 16000)].sum())
    shape = [db(spec[(_FREQS >= a) & (_FREQS < b)].sum()) - db(tot) for a, b in CYM_BANDS]
    return [float(rise), float(d20), float(d10), cent, mid - high] + shape


def classify_cymbal(S, f, x_hp=None):
    """Zil stem'indeki bir vuruşu sınıflandır (yalnız model/vurus_kapi.joblib yoksa kullanılan yedek kural):
    sönüm 20 dB için >0,5 sn crash, >0,15 sn açık hat, değilse kapalı hat."""
    if x_hp is None:
        return _cymbal_rules_S(S, f)
    ft = cymbal_features(S, f, x_hp)
    if ft is None:
        return "hat", 0.0, 0.0
    d20, cent = ft[1], ft[3]
    if d20 > 500:
        return "cymbal", d20 / 1000, cent
    if d20 > 150:
        return "openhat", d20 / 1000, cent
    return "hat", d20 / 1000, cent


def _cymbal_rules_S(S, f):
    """x_hp olmadan (yalnız spektrogram) kaba kurallar."""
    spec = S[:, min(f + 1, S.shape[1] - 1)]
    cent = float((_FREQS * spec).sum() / (spec.sum() + 1e-9))
    d = decay_time(librosa.amplitude_to_db(S[_FREQS > 3000].sum(0) + 1e-9), f)
    if d > 0.6:
        return "cymbal", d, cent
    if d > 0.15:
        return "openhat", d, cent
    return "hat", d, cent


def is_kick(Sk, f, bass_e=None, kick_e=None):
    """Kick stem'indeki vuruş gerçekten kick mi, yoksa bas notası sızıntısı mı?
    Kick'in perdesi ilk ~50 ms'de hızla düşer (veya başında tık vardır); bas notası sabittir."""
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    band = (freqs >= 30) & (freqs < 400)
    fq = freqs[band]

    def cent(k):
        k = min(k, Sk.shape[1] - 1)
        p = Sk[band, k] ** 2
        return float((fq * p).sum() / (p.sum() + 1e-12))
    c0, c1 = cent(f + 1), cent(f + 6)
    click_band = Sk[(freqs > 1500) & (freqs < 6000)]
    click = librosa.amplitude_to_db(np.array([click_band[:, min(f + 1, Sk.shape[1] - 1)].sum() + 1e-9]))[0] - \
        librosa.amplitude_to_db(np.array([click_band[:, max(f - 2, 0)].sum() + 1e-9]))[0]
    if c0 / (c1 + 1e-9) > 1.2 or click > 10:
        return True
    if bass_e is not None and kick_e is not None and kick_e[f] - bass_e[f] > 6:
        return True
    return False


def classify_snare(S, f):
    """snare (tonal gövde + gürültü) mi clap (gövdesiz, çoklu patlama) mi"""
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    seg = S[:, f:f + 4].mean(1)
    body = seg[(freqs > 120) & (freqs < 300)].sum()
    noise = seg[(freqs > 1000) & (freqs < 6000)].sum()
    ratio = librosa.amplitude_to_db(np.array([body + 1e-9]))[0] - librosa.amplitude_to_db(np.array([noise + 1e-9]))[0]
    return ("snare" if ratio > -8 else "clap"), ratio


TOM_DOMINANCE_DB = 12  # yedek kural: tom stem'i o anda kick/snare/zil stem'lerinden en az bu kadar güçlü olmalı
STEM_NAMES = ("kick", "snare", "cymbals", "toms", "bass", "other")
CTX_STEMS = ("kick", "snare", "cymbals", "toms")
KAPI_PATH = os.path.join(HERE, "model", "vurus_kapi.joblib")
KAPI_ESIK = float(os.environ.get("VURUS_KAPI_ESIK", 0.5))  # snare filtresi: bu olasılığın altı sızıntı sayılır
_KAPI = None


def kapi():
    """Eğitilmiş vuruş filtreleri: {"snare": ikili, "toms": ikili, "cymbals": çok sınıflı} ya da {}."""
    global _KAPI
    if _KAPI is None:
        _KAPI = {}
        if os.path.exists(KAPI_PATH) and os.environ.get("VURUS_KAPI") != "0":  # =0: filtresiz karşılaştırma
            import joblib
            _KAPI = joblib.load(KAPI_PATH)
    return _KAPI


RESCUE_BAND = (5000, 9000)  # clap/snare gürültü bölgesi; kick bu bölgede neredeyse sessizdir
RESCUE_RISE_DB = 20.0       # kick ile aynı anda çalan clap: bu bölgede ani yükseliş (yalnız kick ~9 dB, kick+clap ~39 dB)


def band_curve(S, band=RESCUE_BAND):
    m = (_FREQS >= band[0]) & (_FREQS < band[1])
    return 10 * np.log10((S[m] ** 2).sum(0) + 1e-12)


def band_rise(hi, f):
    """Bir kare çevresinde bantta ani yükseliş (dB) ve yükselişin başladığı kare."""
    n = len(hi)
    lo, up = max(1, f - 3), min(n - 1, f + 3)
    if up <= lo:
        return 0.0, f
    d = hi[lo:up + 1] - hi[lo - 1:up]
    g = lo + int(np.argmax(d))
    pre = hi[max(0, g - 4):max(1, g)].min()
    return float(hi[g:g + 4].max() - pre), g


def rescue_snare(pk, st, hi, kick_pk, min_gap=5):
    """Taban kapısı (stem içi seviye) yüzünden elenen ama kick ile aynı anda çalan clap/snare'leri aday olarak ekler.
    Kick'in stem'i o anda tüm sesi alır, snare stem'ine kalan seviye düşük kalır; yüksek bantta ani yükseliş
    ise hâlâ ortadadır. Son kararı eğitilmiş snare kapısı verir."""
    new = []
    for kf in kick_pk:
        rise, g = band_rise(hi, int(kf))
        if rise >= RESCUE_RISE_DB and not (len(pk) and np.min(np.abs(pk - g)) <= min_gap) \
                and not any(abs(g - x) <= min_gap for x in new):
            new.append(g)
    if not new:
        return pk, st
    allpk = np.concatenate([pk, np.array(new, dtype=pk.dtype)])
    allst = np.concatenate([st, np.full(len(new), 0.3)])
    o = np.argsort(allpk)
    return allpk[o], allst[o]


def analyze_stems(stems, mix_mono):
    """Her stem için spektrum, enerji eğrisi ve vuruş kareleri. Dönüş: (D, mix_e)."""
    p = params()
    _, mix_M = spec_db(mix_mono)
    mix_e = frame_db(mix_M)
    D = {}
    for name in STEM_NAMES:
        if name not in stems:
            continue
        S, Mdb = spec_db(stems[name])
        e = frame_db(Mdb)
        n = min(len(e), len(mix_e))
        pk, st, _ = onsets(Mdb[:, :n], mix_e[:n], p[name], e[:n], BANDS[name])
        D[name] = {"S": S, "e": e, "pk": pk, "st": st, "ref": float(np.percentile(e[:n], 99.5))}
    if "snare" in D:
        d = D["snare"]
        d["hi"] = band_curve(d["S"])
        if "kick" in D:
            d["pk"], d["st"] = rescue_snare(d["pk"], d["st"], d["hi"], D["kick"]["pk"])
    return D, mix_e


def peak_e(D, name, f):
    e = D[name]["e"]
    return float(e[f:f + 3].max()) if f < len(e) else -120.0


def hit_features(D, mix_e, name, f, x_hp=None):
    """Bir stem'deki vuruş için özellik vektörü; model eğitiminde ve çıkarımda aynı fonksiyon.
    [stem içi seviye, miks'e göre seviye, kick / snare / zil / tom stem'lerine göre fark (dB), + stem'e özel]"""
    own = peak_e(D, name, f)
    v = [own - D[name]["ref"], own - float(mix_e[min(f, len(mix_e) - 1):f + 3].max())]
    for o in CTX_STEMS:
        v.append(0.0 if o == name or o not in D else own - peak_e(D, o, f))
    if name == "snare":
        v.append(classify_snare(D[name]["S"], f)[1])
        v.append(band_rise(D[name]["hi"], f)[0])
    elif name == "cymbals":
        v += cymbal_features(D[name]["S"], f, x_hp) or [0.0] * len(CYM_FEATS)
    return v


def stem_matrix(D, mix_e, name, x_hp=None):
    """Bir stem'in bütün vuruş adayları için özellik matrisi: ham özellikler + parçanın kendi medyanına göre
    fark. Parça içi göreli değerler, davul kitinin sesinden bağımsızdır (aynı sayılan 'açık hat', o parçanın
    kapalı hat'ından daha uzun sönümlüdür)."""
    pk = D[name]["pk"]
    if not len(pk):
        return np.zeros((0, 1))
    X = np.array([hit_features(D, mix_e, name, int(f), x_hp) for f in pk], dtype=float)
    return np.hstack([X, X - np.median(X, axis=0)])


PATTERN_MIN = 4        # bir 16'lık konumda en az bu kadar vuruş kabul edilmişse o konum "desen konumu"dur
PATTERN_RESCUE_P = float(os.environ.get("VURUS_DESEN_P", 0.25))
PATTERN_STRONG = 8          # tohumsuz döngü: bir konumda en az bu kadar aday
PATTERN_STRONG_MEAN = 0.25  # ... ve adayların ortalama olasılığı en az bu
PATTERN_STRONG_P = 0.12     # o konumda bu olasılığın üstündeki adaylar kabul  # desen konumundaki adaylar bu olasılıkla bile kabul edilir


def pattern_rescue(pr, pk, grid, lag=0.0):
    """Snare / clap kapısının elediği ama müziğin döngüsüne uyan vuruşları geri alır.
    Parça boyunca aynı 16'lık konumda (ör. 2. ve 4. vuruş) yeterince çok vuruş kabul edilmişse, o konumdaki düşük
    olasılıklı adaylar da (kick ile üst üste binmiş, daha kısık vs.) aynı döngünün parçası sayılır.
    grid(t) -> konum anahtarı ya da None."""
    slots = [grid(float(f) / FPS + lag) for f in pk]
    acc = pr >= KAPI_ESIK
    count = {}
    for sl, a in zip(slots, acc):
        if a and sl is not None:
            count[sl] = count.get(sl, 0) + 1
    good = {sl for sl, c in count.items() if c >= PATTERN_MIN}
    extra = np.array([(not a) and sl in good and p >= PATTERN_RESCUE_P for sl, a, p in zip(slots, acc, pr)], bool)
    # Hiç kabul edilmemiş ama döngü gibi tekrar eden konum: four-on-the-floor'da kick ile aynı anda çalan clap
    # (2. ve 4. vuruş) kapıdan hep düşük olasılıkla geçer, tohum olmadığı için yukarıdaki kural çalışmaz.
    # Bir konumda aday sayısı çok ve ortalama olasılık makulse o konumun adayları birlikte kabul edilir.
    adaylar = {}
    for sl, p in zip(slots, pr):
        if sl is not None:
            adaylar.setdefault(sl, []).append(p)
    if adaylar:
        az = sorted(len(v) for v in adaylar.values() if len(v) < PATTERN_STRONG)
        orta = az[len(az) // 2] if az else 1
        dongu = {sl for sl, v in adaylar.items()
                 if len(v) >= PATTERN_STRONG and len(v) >= 3 * orta and float(np.mean(v)) >= PATTERN_STRONG_MEAN}
        extra |= np.array([(not a) and sl in dongu and p >= PATTERN_STRONG_P for sl, a, p in zip(slots, acc, pr)], bool)
    return acc | extra


_FQ = librosa.fft_frequencies(sr=SR, n_fft=2048)


def _orta_tiz_orani(S, f):
    """1-5 kHz / 6-16 kHz enerji oranı (dB): clap orta bölgede güçlü, hat tizde."""
    seg = S[:, f:f + 3].mean(1) ** 2
    lo = seg[(_FQ > 1000) & (_FQ < 5000)].sum()
    hi = seg[(_FQ > 6000) & (_FQ < 16000)].sum()
    return float(10 * np.log10((lo + 1e-12) / (hi + 1e-12)))


def _clap_sizintisi_ayikla(events, D, fark_db=3.0, pencere=0.05):
    """Zil stem'ine sızan clap: clap / snare ile aynı anda çıkan, orta bölgesi parçanın hat'larına göre belirgin
    güçlü 'hat' vuruşları silinir (aynı anda çalan gerçek hat'ın orta/tiz oranı diğer hat'larla aynı kalır)."""
    if "cymbals" not in D:
        return events
    S = D["cymbals"]["S"]
    hats = [i for i, e in enumerate(events) if e[1] in ("hat", "openhat") and e[3] == "cymbals"]
    if len(hats) < 8:
        return events
    oran = {i: _orta_tiz_orani(S, int(round(events[i][0] * FPS))) for i in hats}
    orta = float(np.median(list(oran.values())))
    # Yalnız kick ile aynı anda çalan clap/snare'ler (four-on-the-floor): ayırıcı onları tek başına ayıramayıp
    # zil stem'ine de bırakıyor. Kick'siz backbeat'te aynı andaki hat gerçek hat'tır, dokunulmaz.
    kick_t = np.array([e[0] for e in events if e[1] == "kick"])
    vurus_t = np.array([e[0] for e in events if e[1] in ("clap", "snare")
                        and len(kick_t) and np.min(np.abs(kick_t - e[0])) < 0.03])
    if not len(vurus_t):
        return events
    sil = {i for i in hats if oran[i] > orta + fark_db and np.min(np.abs(vurus_t - events[i][0])) < pencere}
    return [e for i, e in enumerate(events) if i not in sil]


def detect_all(stems, mix_mono, log=print, grid=None):
    """stems: {ad: mono dizi}. grid: zaman -> 16'lık konum anahtarı (verilirse snare/clap döngü desenine göre
    tamamlanır). Dönüş: olay listesi [(t, sınıf, güç, kaynak)] ve eğriler."""
    p = params()
    D, mix_e = analyze_stems(stems, mix_mono)
    K = kapi()
    events = []
    curves = {name: d["e"] for name, d in D.items()}
    curves["mix"] = mix_e  # stem eğrileriyle aynı ölçekte miks (stem / miks oranı için)
    bass_on = D["bass"]["pk"] / FPS if "bass" in D else np.zeros(0)
    bass_e = D["bass"]["e"] if "bass" in D else None
    x_hp = highpass(stems["cymbals"]) if "cymbals" in D else None
    for name, d in D.items():
        lag = p[name].get("lag", 0.0)
        S, e = d["S"], d["e"]
        last_kick = -1.0
        keep = cls = None
        if name in K and len(d["pk"]):
            X = stem_matrix(D, mix_e, name, x_hp)
            if name == "cymbals":
                cls = [str(c) for c in K[name].predict(X)]
            else:
                pr = K[name].predict_proba(X)[:, 1]
                keep = pr >= KAPI_ESIK
                if name == "snare" and grid is not None:
                    keep = pattern_rescue(pr, d["pk"], grid, lag)
        for i, (f, s) in enumerate(zip(d["pk"], d["st"])):
            f = int(f)
            t = f / FPS + lag
            if name == "kick":
                near_bass = len(bass_on) and np.min(np.abs(bass_on - f / FPS)) < 0.03
                if (near_bass or s < 0.5) and not is_kick(S, f, bass_e, e):
                    continue
                if t - last_kick < 0.06:
                    continue
                last_kick = t
                events.append((t, "kick", float(s), name))
            elif name == "snare":
                if keep is not None and not keep[i]:
                    continue  # kick / hat sızıntısı
                c, _ = classify_snare(S, f)
                events.append((t, c, float(s), name))
            elif name == "cymbals":
                if cls is not None:
                    c = cls[i]
                else:
                    c = classify_cymbal(S, f, x_hp)[0]
                if c != "yok":
                    events.append((t, c, float(s), name))
            elif name == "toms":
                if keep is not None:
                    if not keep[i]:
                        continue
                else:
                    others = [peak_e(D, k, f) for k in ("kick", "snare", "cymbals") if k in D]
                    if others and peak_e(D, "toms", f) - max(others) < TOM_DOMINANCE_DB:
                        continue
                events.append((t, "tom", float(s), name))
            elif name == "bass":
                events.append((t, "bas", float(s), name))
            elif name == "other":
                events.append((t, "synth", float(s), name))
    events = _clap_sizintisi_ayikla(events, D)
    if "vocals" in stems:
        _, Mdb = spec_db(stems["vocals"])
        curves["vocals"] = frame_db(Mdb)
    if "drums" in stems:
        _, Mdb = spec_db(stems["drums"])
        curves["drums"] = frame_db(Mdb)
    curves["mix"] = mix_e
    events.sort(key=lambda e: e[0])
    return events, curves
