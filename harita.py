"""Görsel harita: en üstte spektrum, altında her öğe için bir satır.

Satırlar (soldan başlıklı):
  Bölümler        intro / build-up / drop ... renkli kutular
  Davul döngüsü A, B, C ...   aynı davul deseninin çaldığı ölçüler (sürekliyse tek uzun kutu)
  Melodi döngüsü 1, 2 ...     aynı akor/melodi içeriğinin çaldığı ölçüler
  Vokal, Bas, Synth/Lead      bulundukları aralıklar
  Kick, Snare, Clap, Hi-hat, Açık hat, Shaker, Crash/Ride, Tom/Perc
                  çaldığı ölçüler açık renk kutu, her vuruş koyu çizgi
  Riser, Impact, Boşluk, Snare roll
  Cue'lar         ışık cue noktaları
"""
import os

import numpy as np

import yapi

DRUM_ROWS = [("kick", "Kick", "#d62828"), ("snare", "Snare", "#1d4e89"), ("clap", "Clap", "#3a86ff"),
             ("hat", "Hi-hat", "#e9a800"), ("openhat", "Açık hat", "#f48c06"), ("shaker", "Shaker", "#8ab17d"),
             ("cymbal", "Crash/Zil", "#9d4edd"), ("tom", "Tom/Perc", "#6a4c93")]
SEC_COL = {"intro": "#9db4c0", "groove": "#90be6d", "verse": "#52b788", "nakarat": "#e5383b", "breakdown": "#f9c74f",
           "build-up": "#f8961e", "drop": "#f94144", "outro": "#9db4c0"}
RIFF_COL = {"Vokal melodi": "#80ed99", "Bas riff": "#9d4edd", "Gitar riff": "#e76f51", "Piyano riff": "#90e0ef",
            "Synth riff": "#f4a261"}
LOOP_COLS = ["#277da1", "#4d908e", "#577590", "#43aa8b", "#f3722c", "#bc4749", "#6d597a", "#b56576",
             "#355070", "#2a9d8f"]
FX_COL = {"riser": "#00b4d8", "impact": "#ef233c", "bosluk": "#e9ecef", "snare_roll": "#ff7b00",
          "downlifter": "#90e0ef"}
FX_NAME = {"riser": "Riser", "impact": "Impact", "bosluk": "Boşluk", "snare_roll": "Snare roll",
           "downlifter": "Downlifter"}


FAM = {"kick": 0, "snare": 1, "clap": 1, "hat": 2, "openhat": 2, "shaker": 2, "cymbal": 3, "tom": 4}
FAM_W = np.array([2.0, 1.5, 0.7, 0.5, 1.0])[:, None]


def _fam_pat(b):
    """Desen: aile bazında (kick / snare+clap / hat+openhat+shaker / zil / tom), 16'lık."""
    P = np.zeros((5, 16))
    for c, ci in zip(yapi.DRUM, range(len(yapi.DRUM))):
        P[FAM[c]] = np.maximum(P[FAM[c]], b["pattern"][ci] > 0)
    return P


def _fsim(A, B):
    """±1 adım toleranslı benzerlik (sınıflandırma ve zamanlama gürültüsüne dayanıklı)."""
    def dil(X):  # sadece kick/snare/tom için ±1 adım tolerans (hat'lerde 16'lık ile 8'lik ayrı kalsın)
        D = np.maximum(X, np.maximum(np.roll(X, 1, 1), np.roll(X, -1, 1)))
        D[[2, 3]] = X[[2, 3]]
        return D
    a, b = (A * FAM_W).ravel(), (B * FAM_W).ravel()
    if a.sum() == 0 and b.sum() == 0:
        return 1.0
    if a.sum() == 0 or b.sum() == 0:
        return 0.0
    m1 = ((A * dil(B)) * FAM_W).sum() / (A * FAM_W).sum()
    m2 = ((B * dil(A)) * FAM_W).sum() / (B * FAM_W).sum()
    return float(min(m1, m2))


def drum_loops(bars, thr=0.8, max_rows=8):
    """Ölçüleri davul desenine göre grupla. Dönüş: [(ad, [ölçü indeksleri])]"""
    pats = [_fam_pat(b) for b in bars]
    protos, members = [], []
    for i, P in enumerate(pats):
        if P.sum() == 0:
            continue
        best = None
        for k, Q in enumerate(protos):
            sm = _fsim(P, Q)
            if sm >= thr and (best is None or sm > best[1]):
                best = (k, sm)
        if best is None:
            protos.append(P)
            members.append([i])
        else:
            members[best[0]].append(i)
    # Küçük grupları (1-2 ölçü) en benzer büyük gruba kat, benzemiyorsa fill
    big = [k for k, m in enumerate(members) if len(m) >= 3]
    final = {k: list(members[k]) for k in big}
    rest = []
    for k, m in enumerate(members):
        if k in big:
            continue
        for i in m:
            cand = [(_fsim(pats[i], protos[j]), j) for j in big]
            cand.sort(reverse=True)
            if cand and cand[0][0] >= 0.6:
                final[cand[0][1]].append(i)
            else:
                rest.append(i)
    groups = sorted(final.values(), key=lambda m: -len(m))[:max_rows]
    groups.sort(key=lambda m: min(m))
    out = [(f"Davul döngüsü {chr(65 + k)}", sorted(g)) for k, g in enumerate(groups)]
    if rest:
        out.append(("Fill / geçiş", sorted(rest)))
    return out


def melodic_loops(bar_chroma, active, sections, block=4, thr=0.8, max_rows=6):
    """Akor/melodi döngüleri: bölüm başlarından itibaren 4 ölçülük bloklar karşılaştırılır.
    Her ölçünün kroması önce parçanın ortalama kromasından arındırılır; yoksa aynı tonda çalan
    her blok birbirine %98 benzer görünür ve bütün parça tek döngü sanılır."""
    bc = [np.asarray(c, dtype=float) / (np.linalg.norm(c) + 1e-9) for c in bar_chroma]
    act = [i for i in range(len(bc)) if active[i]]
    if act:
        mean = np.mean([bc[i] for i in act], axis=0)
        bar_chroma = [c - mean for c in bc]
    blocks = []
    for s in sections:
        for st in range(s["start_bar"], s["end_bar"], block):
            en = min(st + block, s["end_bar"])
            idx = [i for i in range(st, en) if active[i]]
            if len(idx) < max(1, (en - st) // 2):
                continue
            v = np.concatenate([bar_chroma[i] / (np.linalg.norm(bar_chroma[i]) + 1e-9) for i in range(st, st + block)
                                if i < len(bar_chroma)] + [np.zeros(12)] * max(0, st + block - len(bar_chroma)))
            if len(v) < 12 * block:
                v = np.concatenate([v, np.zeros(12 * block - len(v))])
            blocks.append((list(range(st, en)), v / (np.linalg.norm(v) + 1e-9)))
    protos, members = [], []
    for idx, v in blocks:
        best = None
        for k, p in enumerate(protos):
            sm = float(v @ p)
            if sm >= thr and (best is None or sm > best[1]):
                best = (k, sm)
        if best is None:
            protos.append(v)
            members.append(list(idx))
        else:
            members[best[0]] += idx
    groups = sorted(members, key=lambda m: -len(m))
    main = [g for g in groups if len(g) > block][:max_rows]
    main.sort(key=lambda m: min(m))
    return [(f"Melodi döngüsü {k + 1}", sorted(g)) for k, g in enumerate(main)]


def runs(idx):
    """Ardışık indeksleri [başlangıç, bitiş] aralıklarına çevir."""
    out = []
    for i in idx:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


def presence_spans(t, v, mix, rel_db, min_len, gap=0.25):
    """Bir stem'in miks içinde duyulur olduğu zaman aralıkları."""
    on = (v - mix) > rel_db
    on &= v > np.percentile(v, 99) - 40
    spans = []
    i = 0
    n = len(on)
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            spans.append([t[i], t[min(j, n - 1)]])
            i = j
        else:
            i += 1
    merged = []
    for s in spans:
        if merged and s[0] - merged[-1][1] < gap:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    return [s for s in merged if s[1] - s[0] >= min_len]


GROUP_COL = {"Yapı": "#adb5bd", "Döngüler": "#4cc9f0", "Enstrüman": "#80ed99", "Tanınan": "#e9c46a", "Riff / melodi": "#c77dff", "Davul": "#ff6b6b",
             "Efekt": "#ffd166", "Işık": "#f8f9fa"}


def build_rows(an, curves=None, bar_chroma=None, vurus=False):
    """vurus=True: davul/bas/synth her vuruşu tek çizgi (vuruşlu harita); False: çalınan aralık blok."""
    """Satırlar: (grup, başlık, renk, [(t0, t1, alpha, renk, yazı)], [vuruş zamanları])"""
    bars = an["olculer"]
    starts = np.array([b["start"] for b in bars])
    ends = np.array([b["end"] for b in bars])
    rows = []
    rows.append(("Yapı", "Bölümler", "#adb5bd",
                 [(s["start"], s["end"], 0.95, SEC_COL.get(s["label"], "#ccc"), f"{s['ad']} [{s.get('tekrar', '')}]")
                  for s in an["bolumler"]], []))
    for k, (name, idx) in enumerate(drum_loops(bars)):
        col = LOOP_COLS[k % len(LOOP_COLS)] if not name.startswith("Fill") else "#6c757d"
        spans = [(starts[a], ends[b], 0.9, col, f"{b - a + 1} ölçü" if b > a else "") for a, b in runs(idx)]
        rows.append(("Döngüler", name, col, spans, []))
    if bar_chroma is not None:
        oth = np.percentile([x.get("other_db", -80) for x in bars], 90)
        bas = np.percentile([x.get("bass_db", -80) for x in bars], 90)
        active = [b.get("other_db", -80) > oth - 20 or b.get("bass_db", -80) > bas - 20 for b in bars]
        for k, (name, idx) in enumerate(melodic_loops(bar_chroma, active, an["bolumler"])):
            col = ["#06d6a0", "#118ab2", "#ef476f", "#ffd166", "#8338ec", "#fb5607"][k % 6]
            spans = [(starts[a], ends[b], 0.85, col, f"{b - a + 1} ölçü" if b > a else "") for a, b in runs(idx)]
            rows.append(("Döngüler", name, col, spans, []))
    if curves:
        t = curves["t"]
        mix = curves["mix"]
        notes = (an.get("derin") or {}).get("notalar", {})
        if "lead" in curves:  # derin analiz: ana vokal / koro, gitar, piyano, synth ayrı
            inst = (("lead", "Ana vokal", "#80ed99", -14), ("koro", "Koro / arka vokal", "#c7f9cc", -20),
                    ("bass", "Bas", "#9d4edd", -16), ("guitar", "Gitar", "#e76f51", -16),
                    ("piano", "Piyano", "#90e0ef", -16), ("other6", "Synth / Lead / Pad", "#f4a261", -14))
        else:
            inst = (("vocals", "Vokal", "#80ed99", -14), ("bass", "Bas", "#9d4edd", -16),
                    ("other", "Synth / Lead", "#f4a261", -14))
        m53 = [k for k in curves if k.startswith("m53_")]
        if m53:  # 53 stem (GPU): gitar / piyano / synth yerine ayrı ayrı gerçek kanallar
            import coklu
            inst = tuple(x for x in inst if x[0] not in ("guitar", "piano", "other6")) + tuple(
                ("m53_" + k, ad, renk, -18) for k, (ad, renk) in coklu.SECILEN.items()
                if "m53_" + k in curves and k not in ("lead-vocal", "back-vocal"))
        for key, title, col, rel in inst:
            if key not in curves:
                continue
            v = curves[key][:len(t)]
            spans = [(a, b, 0.3 if vurus else 0.8, col, "")
                     for a, b in presence_spans(t[:len(v)], v, mix[:len(v)], rel, 1.0)]
            if not spans:
                continue
            hits = []
            if vurus:
                if key in notes:  # Basic Pitch nota başları (yalnız stem'in duyulduğu yerlerde)
                    hits = [a for a, b, n, g in notes[key] if g > 0.3 and any(s0 <= a <= s1 for s0, s1, *_ in spans)]
                else:
                    hits = [e[0] for e in an["olaylar"] if (key == "bass" and e[1] == "bas")
                            or (key in ("other", "other6") and e[1] == "synth")]
            rows.append(("Enstrüman", title, col, spans, hits))
    d = an.get("derin") or {}
    tags = {}
    for kanal, lst in (d.get("enstrumanlar") or {}).items():  # aynı enstrüman birkaç kanalda çıkabilir
        if kanal in ("lead", "koro", "vocals"):
            continue
        for x in lst:
            o = np.array(x["olcu"])
            tags[x["ad"]] = (x["renk"], np.maximum(tags[x["ad"]][1], o) if x["ad"] in tags else o)
    from enstruman import ESIK
    for ad, (col, o) in tags.items():
        idx = [i for i, v in enumerate(o) if v > ESIK]
        spans = [(starts[a], ends[b], 0.8, col, f"{b - a + 1} ölçü" if b > a else "") for a, b in runs(idx)]
        if spans:
            rows.append(("Tanınan", ad, col, spans, []))
    say = {}
    for r in d.get("riffler") or []:
        say[r["ad"]] = say.get(r["ad"], 0) + 1
        if say[r["ad"]] > 2:  # kanal başına en çok tekrar eden 2 riff (harita okunur kalsın)
            continue
        col = RIFF_COL.get(r["ad"], "#adb5bd")
        spans = [(starts[a], ends[min(b, len(ends) - 1)], 0.85, col, r["harf"]) for a, b in r["araliklar"]]
        rows.append(("Riff / melodi", f"{r['ad']} {r['harf']} ({r['uzunluk']}ö x{r['tekrar']})", col, spans, []))
    for c, title, col in DRUM_ROWS:
        hits = [e[0] for e in an["olaylar"] if e[1] == c]
        if not hits:
            continue
        idx = [i for i, b in enumerate(bars) if b[c] > 0]
        # TCHelper gibi: çalındığı aralık tek blok (her vuruşu çizgi çizmek barkod gibi görünüyordu)
        if vurus:
            spans = [(starts[a], ends[b], 0.25, col, "") for a, b in runs(idx)]
            rows.append(("Davul", title, col, spans, hits))
        else:
            spans = [(starts[a], ends[b], 0.8, col, f"{b - a + 1} ölçü") for a, b in runs(idx)]
            rows.append(("Davul", title, col, spans, []))
    fx_rows = {}
    for tr in an["gecisler"]:
        fx_rows.setdefault(tr["tur"], []).append(tr)
    for k in ("riser", "downlifter", "snare_roll", "impact", "bosluk"):
        if k in fx_rows:
            col = FX_COL.get(k, "#555")
            spans = [(tr["baslangic"], max(tr["bitis"], tr["baslangic"] + 0.3), 0.9, col, "") for tr in fx_rows[k]]
            rows.append(("Efekt", FX_NAME.get(k, k), col, spans, []))
    cues = an["isik"]["cue_listesi"]
    rows.append(("Işık", "Bölüm cue'ları", "#f8f9fa", [], [c["zaman"] for c in cues if c["tur"] == "bolum"]))
    rows.append(("Işık", "Özel cue'lar", "#ffd166", [], [c["zaman"] for c in cues if c["tur"] == "ozel"]))
    return rows


def draw(an, y, sr, path, curves=None, bar_chroma=None, vurus=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, FancyBboxPatch
    import librosa

    BG, PANEL, GRID, TXT = "#1b1d21", "#24272c", "#3a3f47", "#e9ecef"
    bars = an["olculer"]
    dur = an["sure"]
    rows = build_rows(an, curves, bar_chroma, vurus=vurus)
    n_rows = len(rows)
    width = min(60, max(18, dur / 7))
    if os.environ.get("HARITA_GENISLIK"):  # video için uzun harita
        width = float(os.environ["HARITA_GENISLIK"])
    row_h, spec_h, top, bottom = 0.34, 2.8, 0.7, 0.5
    H = spec_h + n_rows * row_h + top + bottom + 0.3
    fig = plt.figure(figsize=(width, H), facecolor=BG)
    left = 2.7 / width
    ax_s = fig.add_axes([left, 1 - (spec_h + top) / H, 0.985 - left, spec_h / H], facecolor=BG)
    ax_r = fig.add_axes([left, bottom / H, 0.985 - left, n_rows * row_h / H], facecolor=PANEL, sharex=ax_s)

    M = librosa.feature.melspectrogram(y=y, sr=sr, n_fft=2048, hop_length=1024, n_mels=128, fmax=16000)
    ax_s.imshow(librosa.power_to_db(M, ref=np.max), origin="lower", aspect="auto", cmap="magma",
                vmin=-80, vmax=0, extent=[0, len(y) / sr, 0, 128])
    mel_f = librosa.mel_frequencies(n_mels=128, fmax=16000)
    ticks = [60, 250, 1000, 4000, 10000]
    ax_s.set_yticks([np.searchsorted(mel_f, f) for f in ticks])
    ax_s.set_yticklabels(["60", "250", "1k", "4k", "10k"], fontsize=7, color=TXT)
    ax_s.tick_params(colors=TXT)
    r, k = an["ritim"], an["ton"]
    fig.text(0.01, 1 - 0.35 / H, f"{an['dosya']}", fontsize=13, color=TXT, weight="bold", va="center")
    fig.text(left, 1 - 0.35 / H, f"♩ = {r['bpm']}   |   {r['olcu_basina_vurus']}/4   |   {k['key']} {k['scale']} "
             f"({k['camelot']})   |   {((an.get('derin') or {}).get('turler') or [[an['tur']['adaylar'][0]['tur']]])[0][0]}   |   {len(bars)} ölçü",
             fontsize=11, color="#4cc9f0", va="center")
    for s in an["bolumler"]:
        ax_s.axvline(s["start"], color="w", lw=0.8, alpha=0.6)

    # Satırlar
    for ri, (grp, title, col, spans, hits) in enumerate(rows):
        y0 = n_rows - 1 - ri
        ax_r.add_patch(Rectangle((0, y0), dur, 1, color=PANEL if ri % 2 else "#2a2e34", lw=0, zorder=0))
        for sp in spans:
            a, b, alpha, c = sp[0], sp[1], sp[2], sp[3]
            ax_r.add_patch(Rectangle((a, y0 + 0.12), b - a, 0.76, color=c, alpha=alpha, lw=0, zorder=1))
            if len(sp) > 4 and sp[4] and (b - a) > dur / 50:
                ax_r.text((a + b) / 2, y0 + 0.5, sp[4], ha="center", va="center", fontsize=6.5,
                          color="#111" if grp == "Yapı" else "white", zorder=3, clip_on=True)
        if hits:
            lw = 1.4 if grp == "Işık" else 0.5
            ax_r.vlines(hits, y0 + 0.15, y0 + 0.85, colors=col, lw=lw, zorder=2)
    ax_r.set_ylim(0, n_rows)
    ax_r.set_yticks([])
    # Sol panel: grup sekmeleri + satır adı + numara kutusu
    trans = ax_r.get_yaxis_transform()
    ax_w = width * (0.985 - left)
    fx = lambda inch: -inch / ax_w  # noqa: E731  (eksenin solundaki inç -> eksen oranı)
    grp_spans = {}
    for ri, (grp, *_rest) in enumerate(rows):
        grp_spans.setdefault(grp, []).append(n_rows - 1 - ri)
    for grp, ys in grp_spans.items():
        y_lo, y_hi = min(ys), max(ys) + 1
        ax_r.add_patch(FancyBboxPatch((fx(2.45), y_lo + 0.05), 0.12 / ax_w, y_hi - y_lo - 0.1, transform=trans,
                                      boxstyle="round,pad=0,rounding_size=0.004", color=GROUP_COL.get(grp, "#888"),
                                      clip_on=False))
        ax_r.text(fx(2.52), (y_lo + y_hi) / 2, grp, transform=trans, rotation=90, ha="center", va="center",
                  fontsize=7, color=GROUP_COL.get(grp, "#888"), clip_on=False)
    for ri, (grp, title, col, spans, hits) in enumerate(rows):
        y0 = n_rows - 1 - ri
        ax_r.text(fx(2.25), y0 + 0.5, title, transform=trans, ha="left", va="center", fontsize=8, color=TXT,
                  clip_on=False)
        ax_r.add_patch(Rectangle((fx(0.38), y0 + 0.12), 0.3 / ax_w, 0.76, transform=trans, color=col, clip_on=False))
        ax_r.text(fx(0.23), y0 + 0.5, str(ri + 1), transform=trans, ha="center", va="center", fontsize=6.5,
                  color="#111", clip_on=False)
    # Ölçü çizgileri: her 4 ölçü ince, her 8 ölçü kalın + numara
    for b in bars:
        if b["bar"] % 8 == 1:
            ax_r.axvline(b["start"], color="#6c757d", lw=0.7, zorder=4)
            ax_r.text(b["start"], n_rows + 0.08, str(b["bar"]), fontsize=7, ha="center", va="bottom", color=TXT)
        elif b["bar"] % 4 == 1:
            ax_r.axvline(b["start"], color=GRID, lw=0.4, zorder=4)
    ax_r.set_xlim(0, dur)
    xt = np.arange(0, dur, 15 if dur < 400 else 30)
    ax_r.set_xticks(xt)
    ax_r.set_xticklabels([f"{int(x // 60)}:{int(x % 60):02d}" for x in xt], fontsize=7, color=TXT)
    ax_r.tick_params(axis="x", colors=TXT)
    plt.setp(ax_s.get_xticklabels(), visible=False)
    for ax in (ax_s, ax_r):
        for sp in ax.spines.values():
            sp.set_color(GRID)
    fig.savefig(path, dpi=int(os.environ.get("HARITA_DPI", 110)), facecolor=BG)
    plt.close(fig)
