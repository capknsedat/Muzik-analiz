"""Tempo, vuruş (beat) ve ölçü başı (downbeat) tespiti.

Ana yöntem: madmom RNN + DBN downbeat takipçisi (Böck ve ark. 2016).
Tempo sabitse (elektronik müzik), vuruşlara doğrusal bir ızgara uydurulur:
BPM 0.01 hassasiyetle bulunur ve ışık için titremeyen, kusursuz düzenli bir
vuruş ızgarası elde edilir. Tempo değişiyorsa (canlı kayıt) takipçinin
vuruşları olduğu gibi kullanılır.
"""
import numpy as np


def track(y, sr):
    """Dönüş: dict(bpm, sabit_tempo, beats[], beat_pos[] (1=ölçü başı), beats_per_bar)"""
    import warnings
    warnings.filterwarnings("ignore")
    from madmom.audio.signal import Signal
    from madmom.features.downbeats import RNNDownBeatProcessor, DBNDownBeatTrackingProcessor

    sig = Signal(y.astype(np.float32), sample_rate=sr, num_channels=1)
    act = RNNDownBeatProcessor()(sig)
    out = DBNDownBeatTrackingProcessor(beats_per_bar=[3, 4], fps=100)(act)
    beats, pos = out[:, 0], out[:, 1].astype(int)
    bpb = int(pos.max()) if len(pos) else 4

    ibi = np.diff(beats)
    med = float(np.median(ibi))
    res = {"beats_per_bar": bpb, "takip_beats": beats, "takip_pos": pos}

    # Kesin BPM: madmom'un tempo durumları kare (10 ms) ile sınırlı olduğundan
    # vuruşları hafifçe kayar. BPM'i, tüm parçadaki onset eğrisini en iyi
    # örnekleyen periyot olarak 0.01 adımla incelt.
    import librosa
    hop = int(sr / 100)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    L = librosa.amplitude_to_db(S, ref=np.max)
    env = librosa.onset.onset_strength(S=L, sr=sr, hop_length=hop)
    low = librosa.onset.onset_strength(S=L[freqs < 150], sr=sr, hop_length=hop)
    comb = env / (env.max() + 1e-9) + low / (low.max() + 1e-9)
    ft = librosa.frames_to_time(np.arange(len(comb)), sr=sr, hop_length=hop)
    dur = len(y) / sr
    bpm0 = 60.0 / med
    best = (-1.0, bpm0)
    for b in np.arange(bpm0 * 0.98, bpm0 * 1.02, 0.01):
        T = 60.0 / b
        ph = np.arange(0, T, 0.005)
        kk = np.arange(int(dur / T))
        v = np.interp(ph[:, None] + kk[None, :] * T, ft, comb).mean(1).max()
        if v > best[0]:
            best = (v, b)
    bpm = best[1]
    rb = round(bpm * 2) / 2
    if abs(bpm - rb) < 0.06:
        bpm = rb
    period = 60.0 / bpm
    # Faz: madmom vuruşlarının dairesel ortalaması (yarım vuruş kaymasına karşı
    # güvenli), sonra ±30 ms içinde onset eğrisine göre ince ayar
    z = np.exp(2j * np.pi * beats / period).mean()
    t0 = (np.angle(z) / (2 * np.pi) * period) % period
    kk = np.arange(int(dur / period) + 1)
    offs = np.arange(-0.03, 0.0301, 0.002)
    v = np.interp((t0 + offs)[:, None] + kk[None, :] * period, ft, comb).mean(1)
    t0 = (t0 + offs[v.argmax()]) % period
    # Sabit tempo testi: ızgara parça boyunca her 16 vuruşluk pencerede yerel
    # olarak en fazla 35 ms kayıyorsa tempo sabittir. (Off-beat hat/bas yüzünden
    # yarım vuruş kayma da uyumlu sayılır.)
    grid_all = t0 + period * kk
    w_offs = np.arange(-period / 2, period / 2, 0.004)
    ok = tot = 0
    for i in range(0, len(grid_all) - 16, 8):
        g = grid_all[i:i + 16]
        vv = np.interp(g[None, :] + w_offs[:, None], ft, comb).mean(1)
        if vv.max() < 0.08:
            continue
        tot += 1
        o = abs(w_offs[vv.argmax()])
        ok += min(o, period / 2 - o) < 0.035
    fit = ok / tot if tot else 0.0
    res["onset_env"] = (ft, comb)
    if fit >= 0.8:
        grid = (t0 % period) + period * np.arange(int(dur / period) + 1)
        grid = grid[grid < dur - 0.05]
        # Ölçü başı fazı: takipçinin "1" dediği vuruşların ızgaradaki çoğunluk fazı
        gi = np.round((beats[pos == 1] - grid[0]) / period).astype(int)
        oy = np.bincount(gi % bpb, minlength=bpb).astype(float)
        oy = oy / oy.sum() if oy.sum() else np.ones(bpb) / bpb
        # Four-on-the-floor gibi her vuruşun aynı olduğu müzikte takipçi "1"i yanlış vuruşa koyabiliyor.
        # İkinci ipucu: parça değişimleri (yeni enstrüman girişi, bölüm başı) ölçü başında olur. Her vuruşta
        # bir ölçü sonrası ile bir ölçü öncesi arasındaki tını farkı (mel) ölçülür; yerel tepelerin hangi vuruş
        # fazında toplandığına bakılır. Değişim ipucu açıkça başka fazı gösteriyorsa takipçinin oyu düzeltilir.
        try:
            M = librosa.power_to_db(librosa.feature.melspectrogram(S=S ** 2, sr=sr, n_mels=40))
            bi = np.searchsorted(ft, grid)
            bm = np.array([M[:, a:b].mean(1) if b > a else M[:, min(a, M.shape[1] - 1)]
                           for a, b in zip(bi[:-1], bi[1:])])
            nb = len(bm)
            dm = np.zeros(nb)
            for i in range(bpb, nb - bpb):
                dm[i] = np.linalg.norm(bm[i:i + bpb].mean(0) - bm[i - bpb:i].mean(0))
            deg = np.zeros(bpb)
            for i in range(2, nb - 2):
                if dm[i] > 0 and dm[i] == dm[i - 2:i + 3].max():
                    deg[i % bpb] += dm[i]
            deg = deg / deg.sum() if deg.sum() > 0 else np.zeros(bpb)
        except Exception:
            deg = np.zeros(bpb)
        skor = 0.5 * oy + deg
        phase = int(skor.argmax())
        # Değişim ipucu tek bir fazda açıkça toplanmışsa (yarıdan fazlası ve takipçinin fazından 1.6 kat güçlü) takipçinin oyundan baskındır:
        # takipçi build-up / kick'siz girişlerde "1"i bütünüyle yanlış vuruşa koyabiliyor.
        tp = int(oy.argmax())
        if deg.max() >= 0.5 and deg.max() >= 1.6 * deg[tp]:
            phase = int(deg.argmax())
        res["olcu_fazi"] = {"takipci": [round(float(v), 2) for v in oy], "degisim": [round(float(v), 2) for v in deg]}
        gpos = ((np.arange(len(grid)) - phase) % bpb) + 1
        res.update(bpm=float(round(bpm, 2)), sabit_tempo=True, izgara_uyumu=round(fit, 2),
                   beats=grid, beat_pos=gpos)
    else:
        res.update(bpm=float(round(60.0 / med, 1)), sabit_tempo=False, izgara_uyumu=round(fit, 2),
                   beats=beats, beat_pos=pos)
    return res


def bar_starts(r):
    return r["beats"][r["beat_pos"] == 1]


def grid_position(t, r, subdiv=4):
    """Zamanı (ölçü, vuruş, 16'lık, sapma_ms) konumuna çevirir. Ölçü/vuruş 1 tabanlı."""
    beats, pos = r["beats"], r["beat_pos"]
    i = int(np.searchsorted(beats, t, side="right") - 1)
    if i < 0:
        period = beats[1] - beats[0]
        i, frac_beats = 0, (t - beats[0]) / period
    else:
        period = (beats[i + 1] - beats[i]) if i + 1 < len(beats) else (beats[i] - beats[i - 1])
        frac_beats = (t - beats[i]) / period
    sub = int(round(frac_beats * subdiv))
    carry = sub // subdiv
    sub = sub % subdiv
    bi = i + carry
    bi = min(max(bi, 0), len(beats) - 1)
    bar = int(np.sum(pos[: bi + 1] == 1))
    if bar == 0:
        bar = 0  # ilk ölçü başından önce (pickup)
    q_time = beats[i] + (carry * subdiv + sub) / subdiv * period if i >= 0 else t
    return bar, int(pos[bi]), sub + 1, round((t - q_time) * 1000, 1)
