"""Ölçü tablosu, bölümler, tekrarlar, ritim döngüleri ve geçişler (riser, impact, boşluk).

Girdi: ritim (ritim.track), vuruş olayları [(t, sınıf, güç)], miks ve (varsa)
stem enerjileri. Hepsi ölçü (bar) ızgarasına oturtulur.
"""
import numpy as np

DRUM = ["kick", "snare", "clap", "hat", "openhat", "shaker", "cymbal", "tom"]
STEPS = 16  # ölçü başına 16'lık


# ---------------------------------------------------------------- ölçüler
def bar_table(r, events, env, dur):
    """env: {ad: (zamanlar, değer_db)} — miks/stem enerji eğrileri."""
    beats, pos = r["beats"], r["beat_pos"]
    bpb = r["beats_per_bar"]
    starts = list(beats[pos == 1])
    period = float(np.median(np.diff(beats)))
    # İlk ölçü başından önce yeterince yer varsa (pickup) eksik ölçü ekle
    pickup = bool(starts and starts[0] > bpb * period * 0.5)
    if pickup:  # ilk ölçü başından önce yarım ölçüden uzun müzik varsa "0. ölçü" olarak ekle
        starts.insert(0, max(0.0, starts[0] - bpb * period))
    edges = starts + [min(dur, starts[-1] + bpb * period)]
    ev_t = np.array([e[0] for e in events]) if events else np.zeros(0)
    ev_c = np.array([e[1] for e in events]) if events else np.zeros(0, dtype=str)
    ev_s = np.array([e[2] for e in events]) if events else np.zeros(0)
    bars = []
    for i in range(len(edges) - 1):
        t0, t1 = edges[i], edges[i + 1]
        L = t1 - t0
        row = {"bar": i + (0 if pickup else 1), "start": float(t0), "end": float(t1)}
        pat = np.zeros((len(DRUM), STEPS))
        m = (ev_t >= t0 - L / STEPS / 2) & (ev_t < t1 - L / STEPS / 2)
        for t, c, s in zip(ev_t[m], ev_c[m], ev_s[m]):
            if c not in DRUM:
                continue
            k = int(round((t - t0) / L * STEPS)) % STEPS
            ci = DRUM.index(c)
            pat[ci, k] = max(pat[ci, k], s)
        for ci, c in enumerate(DRUM):
            row[c] = int((pat[ci] > 0).sum())
        row["pattern"] = pat
        for name, (tt, v) in env.items():
            mm = (tt >= t0) & (tt < t1)
            row[name] = float(np.mean(v[mm])) if mm.any() else -80.0
        bars.append(row)
    return bars


def pattern_text(pat, classes=DRUM):
    """16'lık desen: x = vuruş, o = kısık vuruş, . = boş"""
    lines = []
    for ci, c in enumerate(classes):
        row = pat[ci]
        if (row > 0).sum() == 0:
            continue
        s = "".join("x" if v >= 0.5 else ("o" if v > 0 else ".") for v in row)
        s = " ".join(s[i:i + 4] for i in range(0, STEPS, 4))
        lines.append(f"{c:<8}{s}")
    return lines


def _pat_vec(b):
    w = np.array([1.5, 1.3, 1.3, 0.6, 0.8, 0.5, 0.8, 1.0])[:, None]
    return (np.minimum(b["pattern"], 1.0) > 0).astype(float) * w


def pat_sim(a, b):
    va, vb = _pat_vec(a).ravel(), _pat_vec(b).ravel()
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    if na == 0 and nb == 0:
        return 1.0
    if na == 0 or nb == 0:
        return 0.0
    return float(va @ vb / (na * nb))


# ---------------------------------------------------------------- bölümler
FEATS = ["mix_db", "low_db", "high_db", "kick", "snare", "clap", "hat", "openhat", "shaker",
         "cymbal", "tom", "bass_db", "vocals_db", "other_db", "drums_db"]


def _feat_matrix(bars):
    keys = [k for k in FEATS if k in bars[0]]
    F = np.array([[b[k] for k in keys] for b in bars], dtype=float)
    F = (F - F.mean(0)) / (F.std(0) + 1e-9)
    # desen benzerliği de katkı versin: her ölçünün kendi deseni
    P = np.array([_pat_vec(b).ravel() for b in bars])
    P = P / (np.linalg.norm(P, axis=1, keepdims=True) + 1e-9)
    if "chroma" in bars[0]:
        Cm = np.array([b["chroma"] for b in bars])
        return np.hstack([F, 2.0 * P, 2.5 * Cm])
    return np.hstack([F, 2.0 * P])


def segment(bars, phrase=4, min_len=4):
    n = len(bars)
    F = _feat_matrix(bars)
    w = 4
    nov = np.zeros(n)
    for i in range(1, n):
        a = F[max(0, i - w):i].mean(0)
        b = F[i:min(n, i + w)].mean(0)
        nov[i] = np.linalg.norm(a - b)
    off = int(np.argmax([nov[k::phrase * 2].sum() for k in range(phrase * 2)])) % phrase
    cands = [i for i in range(1, n) if (i - off) % phrase == 0]
    vals = np.array([nov[i] for i in cands]) if cands else np.zeros(0)
    if not len(vals):
        return [0, n], nov, off
    thr = np.median(vals) + 0.5 * vals.std()
    bounds = [0]
    for i, v in zip(cands, vals):
        if v >= thr and i - bounds[-1] >= min_len and n - i >= min_len // 2:
            bounds.append(i)
    bounds.append(n)
    return bounds, nov, off


def _stats(s, bars, ref):
    sb = bars[s["start_bar"]:s["end_bar"]]
    g = lambda k: float(np.mean([b.get(k, 0) for b in sb]))  # noqa: E731
    s["bars"] = len(sb)
    s["ilk_olcu"] = sb[0]["bar"]
    s["son_olcu"] = sb[-1]["bar"]
    s["start"] = sb[0]["start"]
    s["end"] = sb[-1]["end"]
    s["energy"] = float(np.clip((g("mix_db") - ref["lo"]) / (ref["hi"] - ref["lo"] + 1e-9), 0, 1))
    for c in DRUM:
        s[c] = round(g(c), 2)
    s["has_kick"] = s["kick"] >= 1.5
    s["has_backbeat"] = (s["snare"] + s["clap"]) >= 1.0
    s["bass_level"] = g("bass_db") - ref["bass_hi"] if "bass_db" in sb[0] else g("low_db") - ref["low_hi"]
    s["has_bass"] = s["bass_level"] > -12
    # Vokal: stem'in miks içindeki payı (ayırma sızıntısı düşük seviyede kalır)
    # (smix_db: stem eğrileriyle aynı ölçekteki miks; mix_db başka ölçekte olduğundan vokal hep "yok" çıkıyordu)
    mref = "smix_db" if "smix_db" in sb[0] else "mix_db"
    s["vocal_level"] = g("vocals_db") - g(mref) if "vocals_db" in sb[0] else -99
    if "lead_db" in sb[0]:
        s["lead_vokal"] = round(g("lead_db") - g(mref), 1)
        s["koro"] = round(g("koro_db") - g(mref), 1) if "koro_db" in sb[0] else -99
    s["has_vocal"] = s["vocal_level"] > -18
    s["lead_level"] = g("other_db") - ref["other_hi"] if "other_db" in sb[0] else g("high_db") - ref["high_hi"]
    s["roll"] = float(np.max([b["snare"] + b["clap"] for b in sb])) >= 8
    x = np.arange(len(sb))
    dens = [sum(b[c] for c in ("snare", "clap", "hat", "shaker")) for b in sb]
    hi = [b["high_db"] for b in sb]
    s["rising"] = bool(len(sb) >= 2 and (np.polyfit(x, dens, 1)[0] > 0.4 or np.polyfit(x, hi, 1)[0] > 0.5))
    return s


def label(sections, bars):
    mix = np.array([b["mix_db"] for b in bars])
    ref = {"lo": np.percentile(mix, 5), "hi": np.percentile(mix, 95),
           "bass_hi": np.percentile([b.get("bass_db", -80) for b in bars], 90),
           "low_hi": np.percentile([b["low_db"] for b in bars], 90),
           "voc_hi": np.percentile([b.get("vocals_db", -80) for b in bars], 95),
           "other_hi": np.percentile([b.get("other_db", -80) for b in bars], 90),
           "high_hi": np.percentile([b["high_db"] for b in bars], 90)}
    sections = [_stats(s, bars, ref) for s in sections]
    n = len(sections)
    max_e = max(s["energy"] for s in sections)
    for i, s in enumerate(sections):
        if s["has_kick"] and s["has_bass"] and s["energy"] >= max(0.65, max_e - 0.2) \
                and (s["lead_level"] > -6 or s["has_vocal"]):
            s["label"] = "drop"
        elif not s["has_kick"] and (s["rising"] or s["roll"]) and i + 1 < n and s["bars"] <= 16:
            s["label"] = "build-up"
        elif not s["has_kick"]:
            s["label"] = "breakdown"
        else:
            s["label"] = "verse" if s["has_vocal"] else "groove"
    for i in range(n - 1):  # drop'tan hemen önceki yükselen bölüm build-up'tır
        if sections[i + 1]["label"] == "drop" and sections[i]["label"] in ("breakdown", "groove", "verse") \
                and (sections[i]["rising"] or sections[i]["roll"]) and sections[i]["bars"] <= 16:
            sections[i]["label"] = "build-up"
    drops = [i for i, s in enumerate(sections) if s["label"] == "drop"]
    first = drops[0] if drops else n
    for i in range(first):
        if sections[i]["label"] in ("groove", "breakdown") and sections[i]["energy"] < max_e - 0.15:
            sections[i]["label"] = "intro"
        else:
            break
    last = drops[-1] if drops else -1
    for i in range(n - 1, last, -1):
        if sections[i]["label"] in ("groove", "breakdown", "verse") and sections[i]["energy"] < max_e - 0.15:
            sections[i]["label"] = "outro"
        else:
            break
    # Vokalli en enerjik bölümler nakarat (chorus) olarak da işaretlenir
    for s in sections:
        s["nakarat"] = bool(s["label"] == "drop" and s["has_vocal"])
    # Aynı etiketli ardışık bölümleri birleştir
    merged = []
    for s in sections:
        # (AI bölüm etiketi farklıysa, ör. bridge -> inst -> chorus, birleştirme)
        if merged and merged[-1]["label"] == s["label"] and merged[-1].get("aio_k") == s.get("aio_k"):
            merged[-1]["end_bar"] = s["end_bar"]
        else:
            merged.append({"start_bar": s["start_bar"], "end_bar": s["end_bar"], "label": s["label"],
                           "aio_k": s.get("aio_k")})
    labels = [m["label"] for m in merged]
    merged = [_stats(m, bars, ref) for m in merged]
    for m, lab in zip(merged, labels):
        m["label"] = lab
        m["nakarat"] = bool(lab == "drop" and m["has_vocal"])
    # Numarala: drop 1, drop 2 ...
    cnt = {}
    for m in merged:
        cnt[m["label"]] = cnt.get(m["label"], 0) + 1
        m["ad"] = f"{m['label']} {cnt[m['label']]}"
    return merged


def repetition_letters(sections, bars):
    """Bölümleri benzerliğe göre harflendir (A, B, A ...): hangi bölüm hangisinin tekrarı."""
    F = _feat_matrix(bars)
    vecs = [F[s["start_bar"]:s["end_bar"]].mean(0) for s in sections]
    letters, protos = [], []
    for v in vecs:
        best = None
        for li, p in enumerate(protos):
            d = np.linalg.norm(v - p) / (np.sqrt(len(v)))
            if d < 0.35 and (best is None or d < best[1]):
                best = (li, d)
        if best is None:
            protos.append(v)
            letters.append(chr(ord("A") + len(protos) - 1))
        else:
            letters.append(chr(ord("A") + best[0]))
    for s, l in zip(sections, letters):
        s["tekrar"] = l
    return sections


# ---------------------------------------------------------------- döngüler
def loops(sections, bars):
    """Her bölüm için davul döngü uzunluğu (1/2/4/8 ölçü), ana desen ve fill ölçüleri."""
    for s in sections:
        sb = bars[s["start_bar"]:s["end_bar"]]
        n = len(sb)
        s["dongu_olcu"] = None
        if n == 0 or all(_pat_vec(b).sum() == 0 for b in sb):
            s["dongu_olcu"] = 0
            s["desen"] = []
            s["fill_olculeri"] = []
            continue
        for L in (1, 2, 4, 8):
            if L >= n:
                break
            sims = [pat_sim(sb[i], sb[i + L]) for i in range(n - L)]
            if np.mean(np.array(sims) >= 0.8) >= 0.75:
                s["dongu_olcu"] = L
                break
        L = s["dongu_olcu"] or 1
        # En sık görülen desen (medoid) = ana desen
        sim = np.array([[pat_sim(a, b) for b in sb] for a in sb])
        med = int(np.argmax(sim.sum(1)))
        s["ana_olcu"] = sb[med]["bar"]
        s["desen"] = pattern_text(sb[med]["pattern"])
        # Fill: ana desenden belirgin farklı ölçüler (genelde fraz sonları)
        ref_bars = [sb[(med % L) + k * L] for k in range((n - (med % L) + L - 1) // L) if (med % L) + k * L < n]
        fills = []
        for i, b in enumerate(sb):
            same_phase = sb[med - ((med - i) % L) if L > 1 else med]
            if pat_sim(b, same_phase) < 0.6 and _pat_vec(b).sum() > 0:
                fills.append(b["bar"])
        s["fill_olculeri"] = fills
    return sections


# ---------------------------------------------------------------- geçişler
def transitions(r, bars, sections, curves, events, roll=None):
    """Riser, downlifter, impact, boşluk (sessizlik), snare roll."""
    out = []
    beats = r["beats"]
    period = float(np.median(np.diff(beats)))
    tt, high = curves["high_db"]
    _, mix = curves["mix_db"]
    _, cent = curves["centroid"]

    def per_beat(v, t0, t1):
        bt = beats[(beats >= t0 - 1e-3) & (beats < t1 - 1e-3)]
        return np.array([np.mean(v[(tt >= b) & (tt < b + period)]) for b in bt]), bt

    bounds = [s["start"] for s in sections[1:]]
    for tb in bounds:
        # Riser: sınırdan önceki 2-16 ölçüde tiz enerji ve parlaklık düzenli artıyor mu
        best = None
        for nb in (16, 8, 4, 2):
            t0 = tb - nb * 4 * period
            if t0 < 0:
                continue
            h, bt = per_beat(high, t0, tb)
            c, _ = per_beat(cent, t0, tb)
            if len(h) < 6:
                continue
            x = np.arange(len(h))
            rh = np.corrcoef(x, h)[0, 1]
            rc = np.corrcoef(x, c)[0, 1]
            rise = np.polyfit(x, h, 1)[0] * len(h)
            if rh > 0.75 and rc > 0.3 and rise > 6:
                best = (t0, tb, rise)
                break
        if best:
            out.append({"tur": "riser", "baslangic": best[0], "bitis": best[1], "guc_db": round(best[2], 1)})
        # Downlifter: sınırdan sonraki 1-4 ölçüde düşüş
        for nb in (4, 2, 1):
            t1 = tb + nb * 4 * period
            h, _ = per_beat(high, tb, t1)
            if len(h) < 4:
                continue
            x = np.arange(len(h))
            if np.corrcoef(x, h)[0, 1] < -0.8 and (h[0] - h[-1]) > 8:
                out.append({"tur": "downlifter", "baslangic": tb, "bitis": t1, "guc_db": round(float(h[0] - h[-1]), 1)})
                break
        # Impact: sınırda ani enerji sıçraması
        before = mix[(tt >= tb - period) & (tt < tb - 0.02)]
        after = mix[(tt >= tb) & (tt < tb + period / 2)]
        if len(before) and len(after) and after.max() - before.mean() > 6:
            out.append({"tur": "impact", "baslangic": tb, "bitis": tb, "guc_db": round(float(after.max() - before.mean()), 1)})
    # Boşluk: parçanın ortasında yarım vuruştan uzun sessizlik (drop öncesi tipik)
    floor = np.median(mix) - 20
    quiet = mix < floor
    i = 0
    dt = tt[1] - tt[0]
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            ctx_b = mix[max(0, i - int(2 / dt)):i]
            ctx_a = mix[j:j + int(2 / dt)]
            loud = len(ctx_b) and len(ctx_a) and ctx_b.mean() > np.median(mix) - 8 and ctx_a.max() > np.median(mix)
            if loud and (j - i) * dt >= period / 2 and tt[i] > 2 and tt[min(j, len(tt) - 1)] < tt[-1] - 2:
                out.append({"tur": "bosluk", "baslangic": float(tt[i]), "bitis": float(tt[min(j, len(tt) - 1)]),
                            "guc_db": round(float(np.median(mix) - mix[i:j].mean()), 1)})
            i = j
        else:
            i += 1
    # Snare/clap roll: bir ölçüde 8+ snare/clap
    for b in (roll if roll is not None else [b for b in bars if b["snare"] + b["clap"] >= 8]):
        n_sn = b["snare"] + b["clap"]
        if True:
            out.append({"tur": "snare_roll", "baslangic": b["start"], "bitis": b["end"], "guc_db": float(n_sn)})
    # Ardışık roll ölçülerini birleştir
    out.sort(key=lambda e: (e["tur"], e["baslangic"]))
    merged = []
    for e in out:
        if merged and e["tur"] == merged[-1]["tur"] == "snare_roll" and e["baslangic"] - merged[-1]["bitis"] < 0.05:
            merged[-1]["bitis"] = e["bitis"]
            merged[-1]["guc_db"] = max(merged[-1]["guc_db"], e["guc_db"])
        else:
            merged.append(e)
    merged.sort(key=lambda e: e["baslangic"])
    return merged


# =====================================================================
# 2. sürüm eklemeleri (enerji seviyesi, SSM + fraz ızgaralı bölümleme,
# göreli drop / roll kuralları, tipli zaman aralıkları)
# =====================================================================
def _smooth_rows(F, k=2):
    """Ölçü özelliklerini k ölçülük kayan ortalamayla yumuşat (tek ölçülük fill gürültüsünü bastırır)."""
    if k <= 1 or len(F) < k:
        return F
    c = np.cumsum(np.vstack([np.zeros((1, F.shape[1])), F]), 0)
    out = np.empty_like(F)
    n = len(F)
    for i in range(n):
        a, b = max(0, i - k // 2), min(n, i + (k + 1) // 2)
        out[i] = (c[b] - c[a]) / (b - a)
    return out


def ssm(bars):
    """Ölçü x ölçü öz-benzerlik matrisi (kosinüs, 0..1)."""
    F = _smooth_rows(_feat_matrix(bars), 2)
    Fn = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
    return np.clip((Fn @ Fn.T + 1) / 2, 0, 1)


def foote_novelty(S, k):
    """Foote checkerboard çekirdeği (Gauss sönümlü), yarı genişlik k ölçü. Sınır = i. ölçünün başı."""
    n = len(S)
    x = np.arange(-k, k) + 0.5
    g = np.exp(-0.5 * (x / (k * 0.6)) ** 2)
    sgn = np.sign(x)
    K = np.outer(sgn, sgn) * np.outer(g, g)
    Sp = np.pad(S, k, mode="edge")
    nov = np.zeros(n)
    for i in range(1, n):
        nov[i] = max(0.0, float((Sp[i:i + 2 * k, i:i + 2 * k] * K).sum()))
    return nov / (nov.max() + 1e-9)


def segment_v2(bars, min_len=4, max_len=32):
    """Bölüm sınırları: (a) özellik farkı, (b) 4 ve 8 ölçülük Foote novelty birleşimi;
    sınırlar 8'lik fraz ızgarasına (yoksa 4'lüğe) oturur, en iyi sınır kümesi dinamik
    programlamayla seçilir (her sınırın bir maliyeti var, en az min_len ölçü)."""
    n = len(bars)
    if n < 2 * min_len:
        return [0, n], np.zeros(n), 0
    _, nov_d, _ = segment(bars)
    nov_d = nov_d / (nov_d.max() + 1e-9)
    S = ssm(bars)
    nov = 0.4 * nov_d + 0.3 * foote_novelty(S, 4) + 0.3 * foote_novelty(S, min(8, n // 4 or 1))
    # Fraz fazı: 8'lik ızgaranın hangi ölçüden başladığı (pickup / kırık intro için)
    off = int(np.argmax([nov[k::8].sum() for k in range(8)]))
    w = np.zeros(n)
    for i in range(1, n):
        d = (i - off) % 8
        w[i] = 1.0 if d == 0 else (0.75 if d == 4 else (0.3 if d % 2 == 0 else 0.0))
    score = nov * w
    cand = score[w > 0.5]
    pen = float(np.median(cand) + 0.4 * cand.std()) if len(cand) else 1.0
    # DP: best[i] = 0..i arası, i'de sınır olan en iyi toplam
    best = np.full(n + 1, -1e9)
    prev = np.zeros(n + 1, dtype=int)
    best[0] = 0.0
    for i in range(min_len, n + 1):
        gain = 0.0 if i == n else score[i] - pen
        if i < n and (w[i] == 0 or n - i < min_len // 2):
            continue
        for j in range(max(0, i - max_len) if max_len else 0, i - min_len + 1):
            if best[j] <= -1e8:
                continue
            v = best[j] + gain
            if v > best[i]:
                best[i], prev[i] = v, j
    if best[n] <= -1e8 and max_len:  # uzunluk sınırıyla çözüm yoksa sınırsız dene
        return segment_v2(bars, min_len, None)
    bounds = [n]
    while bounds[-1] > 0:
        bounds.append(int(prev[bounds[-1]]))
    return bounds[::-1], nov, off


def energy_levels(bars):
    """Her ölçü için 1-10 enerji seviyesi (DJ yazılımlarındaki 'energy level' gibi).
    Ses yüksekliği tek başına yanıltıcı (master'lı parçada her yer yüksek); bu yüzden
    alçak bant, davul yoğunluğu, aktif stem sayısı ve parlaklık birlikte kullanılır."""
    def col(k, d=-80.0):
        return np.array([b.get(k, d) for b in bars], dtype=float)

    def rel(v, p=90):
        return np.clip((v - np.percentile(v, p)) / 18.0 + 1, 0, 1.2)  # p'inci yüzdelik = 1, 18 dB altı = 0

    hits = np.array([sum(b[c] for c in ("kick", "snare", "clap", "hat", "openhat", "shaker", "tom")) for b in bars], float)
    kick = np.clip(col("kick", 0) / 4.0, 0, 1)
    parts = [
        (2.0, rel(col("mix_db"), 95)),
        (2.0, rel(col("low_db"))),
        (1.5, kick),
        (1.0, np.clip(hits / (np.percentile(hits, 90) + 1e-9), 0, 1.2)),
        (1.0, rel(col("high_db"))),
    ]
    act = np.zeros(len(bars))
    nst = 0
    for k in ("bass_db", "other_db", "vocals_db", "drums_db"):
        if k in bars[0]:
            v = col(k)
            act += (v > np.percentile(v, 90) - 15).astype(float)
            nst += 1
    if nst:
        parts.append((1.5, act / nst))
    e = sum(w * p for w, p in parts) / sum(w for w, _ in parts)
    e = _smooth_rows(e[:, None], 2)[:, 0]
    lo, hi = np.percentile(e, 2), np.percentile(e, 98)
    lv = 1 + 9 * np.clip((e - lo) / (hi - lo + 1e-9), 0, 1)
    return [int(round(x)) for x in lv], e


def relabel_v2(sections, bars):
    """label() sonrası göreli kurallar:
    - drop: önceki bölüm build-up/breakdown ve enerji belirgin sıçrıyor (en yüksek bölüm olmasa da)
    - build-up: kick devam etse bile, ölçüden ölçüye yükselen ve drop'a bağlanan kısa bölüm
    - drop'tan sonraki aynı enerjili kısım drop olarak kalır (label birleştirir)"""
    for i in range(1, len(sections)):
        s, p = sections[i], sections[i - 1]
        jump = s["energy"] - p["energy"]
        if s["label"] in ("groove", "verse") and p["label"] in ("build-up", "breakdown") \
                and s["has_kick"] and s["has_bass"] and jump >= 0.3 and s["energy"] >= 0.5:
            s["label"] = "drop"
    for i in range(len(sections) - 1):
        s, nx = sections[i], sections[i + 1]
        if nx["label"] == "drop" and s["label"] in ("groove", "verse", "breakdown") and s["bars"] <= 16 \
                and (s["rising"] or s["roll"] or s.get("enerji_egim", 0) > 0.15):
            s["label"] = "build-up"
    # 16 ölçüden uzun "build-up" gerçek bir build değildir: parçanın başındaysa intro, değilse breakdown
    for i, s in enumerate(sections):
        if s["label"] == "build-up" and s["bars"] > 16:
            s["label"] = "intro" if i == 0 else "breakdown"
    cnt = {}
    for s in sections:
        cnt[s["label"]] = cnt.get(s["label"], 0) + 1
        s["ad"] = f"{s['label']} {cnt[s['label']]}"
        s["nakarat"] = bool(s["label"] == "drop" and s["has_vocal"])
    return sections


def section_energy(sections, levels):
    for s in sections:
        lv = levels[s["start_bar"]:s["end_bar"]]
        s["enerji_seviye"] = int(round(float(np.mean(lv)))) if lv else 1
        s["enerji_egim"] = float(np.polyfit(np.arange(len(lv)), lv, 1)[0]) if len(lv) >= 3 else 0.0
    return sections


def roll_bars(bars, sections):
    """Snare/clap roll: ölçüdeki snare+clap sayısı o bölümün olağan deseninin belirgin üstünde
    (>= 2 kat ve >= 6) ya da 12+ (1/16 roll). Sabit, senkoplu clap deseni (ör. ..xx ..xo) roll sayılmaz."""
    out = []
    for s in sections:
        sb = bars[s["start_bar"]:s["end_bar"]]
        dens = np.array([b["snare"] + b["clap"] for b in sb], float)
        base = float(np.median(dens)) if len(dens) else 0.0
        for b, d in zip(sb, dens):
            if (d >= 6 and d >= 2 * max(base, 1)) or (d >= 12 and d > base + 3):
                out.append(b)
    return out


def _runs(mask):
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j < len(mask) and mask[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def _snap(t, grid, tol):
    if not len(grid):
        return t
    k = int(np.argmin(np.abs(grid - t)))
    return float(grid[k]) if abs(grid[k] - t) <= tol else float(t)


def presence_ranges(t, v_db, mix_db, beats, rel_db=-14.0, floor_below_peak=24.0, min_beats=1.0, gap_beats=1.0):
    """Bir stem'in 'çalıyor' olduğu aralıklar: miks'e göre payı rel_db'nin üstünde ve kendi tepesinin
    floor_below_peak dB altından yüksek. Histerezis yerine: kısa boşluklar birleşir, kısa parçalar atılır.
    Başlangıç/bitiş 8'lik ızgaraya (yarım vuruş) oturtulur."""
    period = float(np.median(np.diff(beats)))
    m = min(len(t), len(v_db), len(mix_db))
    t, v, mx = t[:m], v_db[:m], mix_db[:m]
    from scipy.ndimage import uniform_filter1d
    vs = uniform_filter1d(v, size=15)
    mx_top = np.percentile(mx, 98)
    # Stem parçada gerçekten var mı: en yüksek yerleri miks'in en yüksek yerlerine göre çok kısıksa
    # (yalnızca ayırma sızıntısı) hiç aralık üretme
    if np.percentile(vs, 98) < mx_top + rel_db - 4:
        return []
    on = (vs - mx > rel_db) & (vs > np.percentile(vs, 98) - floor_below_peak) & (vs > mx_top - 30)
    dt = t[1] - t[0]
    rr = _runs(on)
    merged = []
    for a, b in rr:
        if merged and (a - merged[-1][1]) * dt < gap_beats * period:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    eighth = np.concatenate([beats, beats + period / 2])
    eighth.sort()
    out = []
    for a, b in merged:
        t0, t1 = float(t[a]), float(t[min(b, m - 1)])
        if t1 - t0 < min_beats * period:
            continue
        out.append((_snap(t0, eighth, period / 4), _snap(t1, eighth, period / 4),
                    float(np.mean(vs[a:b] - mx[a:b]))))
    return out


def ranges(r, bars, sections, trans, levels, stem_t=None, stem_curves=None, mix_db=None):
    """Tipli zaman aralıkları (başlangıç + bitiş). Işık tarafında bunlar 'basılı tut / bırak'
    (Flash, Temp) ya da açık/kapalı olarak kullanılır; tek noktalı cue'lar yerine süreli olaylar.

    türler: bolum, fraz (8 ölçü), drop, build (drop'a geri sayım), breakdown, kick_yok, vokal, bas,
            lead, riser, downlifter, bosluk, snare_roll, impact (süre 1 vuruş)"""
    beats = r["beats"]
    period = float(np.median(np.diff(beats)))
    out = []

    def add(tur, t0, t1, guc=1.0, ad="", **kw):
        if t1 - t0 <= 0.01:
            return
        d = {"tur": tur, "baslangic": round(float(t0), 3), "bitis": round(float(t1), 3),
             "sure": round(float(t1 - t0), 3), "guc": round(float(guc), 2), "ad": ad}
        d.update(kw)
        out.append(d)

    for s in sections:
        add("bolum", s["start"], s["end"], s.get("enerji_seviye", 5) / 10, s["ad"], etiket=s["label"],
            ilk_olcu=s["ilk_olcu"], son_olcu=s["son_olcu"])
        if s["label"] in ("drop", "nakarat", "breakdown", "build-up"):
            add({"build-up": "build", "nakarat": "drop"}.get(s["label"], s["label"]), s["start"], s["end"],
                s.get("enerji_seviye", 5) / 10, s["ad"])
        sb = bars[s["start_bar"]:s["end_bar"]]
        for k in range(0, len(sb), 8):
            blk = sb[k:k + 8]
            add("fraz", blk[0]["start"], blk[-1]["end"], float(np.mean(levels[s["start_bar"] + k:s["start_bar"] + k + len(blk)])) / 10,
                f"{s['ad']} fraz {k // 8 + 1}", ilk_olcu=blk[0]["bar"], olcu_sayisi=len(blk))
    # kick'siz bölgeler (ölçü çözünürlüğü), parçanın ilk ve son kick'i arasında
    has_k = np.array([b["kick"] > 0 for b in bars])
    if has_k.any():
        first, last = int(np.argmax(has_k)), len(has_k) - 1 - int(np.argmax(has_k[::-1]))
        for a, b in _runs(~has_k[first:last + 1]):
            a, b = a + first, b + first
            add("kick_yok", bars[a]["start"], bars[b - 1]["end"], 1.0, f"kick yok {b - a} ölçü", olcu_sayisi=b - a)
    # stem varlığı
    if stem_curves is not None and mix_db is not None:
        for name, tur, rel in (("vocals", "vokal", -14.0), ("bass", "bas", -12.0), ("other", "lead", -18.0)):
            if name in stem_curves:
                for t0, t1, g in presence_ranges(stem_t, stem_curves[name], mix_db, beats, rel_db=rel,
                                                 min_beats=2 if tur != "vokal" else 1):
                    add(tur, t0, t1, float(np.clip((g - rel) / 12, 0, 1)), tur)
    # geçişler
    drops = [s for s in sections if s["label"] in ("drop", "nakarat")]
    for tr in trans:
        if tr["tur"] == "impact":
            add("impact", tr["baslangic"], tr["baslangic"] + period, 1.0, "impact")
        else:
            add(tr["tur"], tr["baslangic"], tr["bitis"], 1.0, tr["tur"])
    # drop'a geri sayım: drop'tan önceki build/riser/roll başından drop'a kadar
    for d in drops:
        cands = [x["baslangic"] for x in out if x["tur"] in ("build", "riser", "snare_roll")
                 and abs(x["bitis"] - d["start"]) < period * 1.5]
        if cands:
            add("geri_sayim", min(cands), d["start"], 1.0, f"{d['ad']} öncesi", hedef=d["ad"])
    out.sort(key=lambda x: (x["baslangic"], x["tur"]))
    return out


def dj_cues(sections, bars, max_n=8):
    """DJ tarzı hot cue noktaları: ilk vuruş + bölüm başları, öncelik drop > build > breakdown > diğer."""
    pr = {"drop": 0, "build-up": 1, "breakdown": 2, "intro": 4, "outro": 5}
    c = [(-1, bars[0]["start"], "başlangıç")]
    for s in sections[1:]:
        c.append((pr.get(s["label"], 3), s["start"], s["ad"]))
    c = sorted(c[:1] + sorted(c[1:])[:max_n - 1], key=lambda x: x[1])
    return [{"no": i + 1, "zaman": round(t, 3), "ad": ad} for i, (_, t, ad) in enumerate(c)]


DANS_TURLERI = {"Techno", "House music", "Electronic dance music", "Trance music", "Dubstep", "Drum and bass",
                "Electronica", "Dance music", "Electronic music", "Ambient music"}


def dans_mi(turler, esik=0.08):
    """AI tür olasılıklarından (enstruman.turler) dans müziği mi. True / False / None (emin değil).
    Funk, disco, pop, rock gibi kıta-nakarat yapılı türler belirgin önde ise False: four-on-the-floor kick
    olsa bile EDM etiketleri (drop / groove) yerine kıta / nakarat kullanılır."""
    if not turler:
        return None
    dans = sum(p for t, p in turler if t in DANS_TURLERI)
    diger = sum(p for t, p in turler if t not in DANS_TURLERI)
    if turler[0][0] not in DANS_TURLERI and turler[0][1] >= esik and diger > 1.5 * dans:
        return False
    return True if dans >= esik and dans > diger else None


def pop_labels(sections, bars, four_floor_kick=3.5, dans=None):
    """Dans müziği değilse (her vuruşta kick yok) 'drop / groove' yerine kıta ve nakarat.
    Enerjili bölümler kroma + desen benzerliğine göre kümelenir; ortalama enerjisi ve tekrar
    sayısı en yüksek küme nakarat, diğerleri kıta. Intro / outro / breakdown / build-up korunur."""
    kick_secs = [s for s in sections if s["has_kick"]]
    if not kick_secs:
        return sections
    kick_rate = float(np.mean([s["kick"] for s in kick_secs]))
    if kick_rate >= four_floor_kick and dans is not False:
        return sections  # four-on-the-floor dans müziği: EDM etiketleri kalsın
    body = [i for i, s in enumerate(sections) if s["label"] in ("drop", "groove", "verse")]
    if not body:
        return sections
    if len(body) == 1:
        sections[body[0]]["label"] = "verse"
    else:
        F = _feat_matrix(bars)
        vec = {i: F[sections[i]["start_bar"]:sections[i]["end_bar"]].mean(0) for i in body}
        groups = []
        for i in body:
            for g in groups:
                d = np.linalg.norm(vec[i] - vec[g[0]]) / np.sqrt(len(vec[i]))
                if d < 0.45:
                    g.append(i)
                    break
            else:
                groups.append([i])
        def score(g):
            return np.mean([sections[i]["energy"] for i in g]) + 0.15 * (len(g) - 1) \
                + 0.1 * np.mean([sections[i]["has_vocal"] for i in g])
        best = max(groups, key=score)
        for i in body:
            sections[i]["label"] = "nakarat" if i in best else "verse"
        # Hepsi tek kümeye düştüyse enerjiye göre ayır: üst yarı nakarat
        if len(groups) == 1:
            es = sorted(sections[i]["energy"] for i in body)
            thr = es[len(es) // 2]
            for i in body:
                sections[i]["label"] = "nakarat" if sections[i]["energy"] >= thr else "verse"
    cnt = {}
    for s in sections:
        cnt[s["label"]] = cnt.get(s["label"], 0) + 1
        s["ad"] = f"{s['label']} {cnt[s['label']]}"
        s["nakarat"] = s["label"] == "nakarat"
    return sections
