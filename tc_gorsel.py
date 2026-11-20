"""Timecode penceresinde şarkının nasıl görüneceğinin çizimi (PNG), grandMA3 timecode ekranının düzeninde:
solda track tablosu (No, Name, Target), üstte saniye cetveli, bölüm marker'ları, her sequence renkli bir satır,
olaylar siyah elmas + bayrak (yeşil = Goto / basış, kırmızı = Off / bırakma) ve altında "cue no + ad".
Konsolun ekran görüntüsü değil, plugin'in kuracağı timecode'un aynı yerleşimle çizimi.
"""
import os
import sys

import numpy as np

BG, PANEL, ROWBG, GRID, TX, MUT = "#121212", "#1c1c1c", "#262626", "#3a3a3a", "#e8e8e8", "#9a9a9a"
GOLD, CURSOR = "#d9b44a", "#2ecc40"
SEC_COL = {"intro": "#b9c48a", "groove": "#5f9e6e", "verse": "#3d8fd1", "nakarat": "#d1495b", "breakdown": "#d9b44a",
           "build-up": "#e08a2c", "drop": "#d1495b", "outro": "#b9c48a"}


def _mix(hexcol, k):
    """rengi koyulaştır (k: 0 siyah .. 1 aynı)"""
    hexcol = (hexcol or "#3a5bd9").lstrip("#")
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))


def ciz(data, spec, path, mp3=None, t0=0.0, t1=None, baslik=None, imlec=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle

    seqs = spec["sequenceler"]
    dur = data["sure"]
    t1 = min(dur, t1 or dur)
    span = t1 - t0
    rows = ["grup", "marker", "ses"] + list(range(len(seqs)))
    RH = 1.0
    n = len(rows)
    W, H = 20.0, 1.35 + 0.36 * n + 0.55
    fig = plt.figure(figsize=(W, H), dpi=100, facecolor=BG)
    # yerleşim (figür koordinatı)
    head_h, ruler_h, foot_h = 0.42 / H, 0.42 / H, 0.55 / H
    tab_w = 0.30
    body_top = 1 - head_h - ruler_h
    body_h = body_top - foot_h
    # başlık şeridi
    hb = fig.add_axes([0, 1 - head_h, 1, head_h], facecolor="#2b2b2b")
    hb.set_xlim(0, 1)
    hb.set_ylim(0, 1)
    hb.axis("off")
    hb.text(0.008, 0.5, baslik or f"Timecode {spec['tc_no']} '{spec['tc_ad']}'", color=TX, fontsize=12, va="center")
    for i, (a, b) in enumerate([("Cursor", f"{(imlec or t0):.2f}"), ("Selection Target", "Events"),
                                ("View Mode", "Timeline"), ("", "Settings"), ("Timecode", f"<{spec['tc_no']} '{spec['tc_ad'][:14]}'>")]):
        x = 0.62 + i * 0.075
        hb.add_patch(Rectangle((x, 0.08), 0.072, 0.84, color="#3a3a3a"))
        hb.text(x + 0.036, 0.68, a, color=MUT, fontsize=7, ha="center", va="center")
        hb.text(x + 0.036, 0.32, b, color=TX, fontsize=9, ha="center", va="center")
    # tablo
    tb = fig.add_axes([0, foot_h, tab_w, body_top - foot_h + ruler_h], facecolor=PANEL)
    tb.set_xlim(0, 1)
    tb.set_ylim(n + 1, 0)
    tb.axis("off")
    cols = [("Lock", 0.01), ("No", 0.08), ("Name", 0.22), ("Play", 0.47), ("Rec", 0.53), ("Target", 0.62)]
    for c, x in cols:
        tb.text(x, 0.5, c, color=TX, fontsize=9, va="center")
    tb.axhline(1, color=GRID, lw=0.8)
    # zaman ekseni
    ax = fig.add_axes([tab_w, foot_h, 1 - tab_w - 0.004, body_h], facecolor=BG)
    ax.set_xlim(t0, t1)
    ax.set_ylim(n, 0)
    ax.axis("off")
    ru = fig.add_axes([tab_w, body_top, 1 - tab_w - 0.004, ruler_h], facecolor=PANEL)
    ru.set_xlim(t0, t1)
    ru.set_ylim(1, 0)
    ru.axis("off")
    step = 6 if span <= 70 else 12 if span <= 160 else 30
    for x in np.arange(np.ceil(t0), t1 + 0.01, 1 if span <= 160 else 2):
        big = abs(x / step - round(x / step)) < 1e-6
        ru.plot([x, x], [1, 0.45 if big else 0.75], color=TX if big else MUT, lw=0.8 if big else 0.5)
        if big:
            ru.text(x + span * 0.002, 0.3, f"{x:.2f}" if x < 60 else f"{int(x // 60)}m{x % 60:05.2f}", color=GOLD,
                    fontsize=9, va="center")

    def satir_etiket(i, no, ad, target="", renk=None, grup=False):
        y = i + 1 + 0.5
        tb.add_patch(Rectangle((0, i + 1), 1, 1, color="#2a2a1a" if grup else (ROWBG if i % 2 else PANEL), lw=0))
        tb.axhline(i + 2, color="#303030", lw=0.5)
        tb.text(0.08, y, no, color=GOLD if grup else TX, fontsize=8.5, va="center")
        if grup:
            tb.text(0.155, y, "▼", color=TX, fontsize=8, va="center")
            tb.add_patch(Rectangle((0.215, i + 1.12), 0.24, 0.76, fill=False, ec="#ffffff", lw=1.2))
        tb.text(0.225 if grup else 0.22, y, ad[:22], color=TX, fontsize=8.5, va="center")
        if target:
            if renk:
                tb.add_patch(Rectangle((0.62, i + 1.3), 0.025, 0.4, fill=False, ec=renk, lw=1.4))
            tb.text(0.655, y, target[:30], color=TX, fontsize=8, va="center")

    # TrackGroup satırı
    satir_etiket(0, f"1 ({len(seqs) + 1})", "TrackGroup 1", grup=True)
    ax.add_patch(Rectangle((t0, 0), span, 1, color="#2a2a1a", lw=0))
    ax.axhline(1, color=GOLD, lw=0.6)
    # marker satırı: bölümler (MA'daki timecode marker'ları gibi)
    satir_etiket(1, "", "Marker", "bölümler")
    for s in data.get("bolumler", []):
        if s["bit"] < t0 or s["bas"] > t1:
            continue
        a, b = max(s["bas"], t0), min(s["bit"], t1)
        ax.add_patch(Rectangle((a, 1.15), b - a - span * 0.001, 0.7, color=SEC_COL.get(s["etiket"], "#888"), lw=0))
        ax.text((a + b) / 2, 1.5, s["ad"], color="#111", fontsize=8.5, ha="center", va="center", clip_on=True)
    # ses satırı
    satir_etiket(2, "2 (1)", "<Sound>", f"Sound '{os.path.basename(mp3 or 'mp3')[:22]}'", "#9a9a9a")
    ax.add_patch(Rectangle((t0, 2), span, 1, color="#2f3d2f", lw=0))
    if mp3 and os.path.isfile(mp3):
        try:
            import soundfile as sf
            y, sr = sf.read(mp3, dtype="float32", always_2d=True)
            y = y.mean(1)
            hop = max(1, sr // 150)
            m = np.abs(y[: len(y) // hop * hop]).reshape(-1, hop).max(1)
            tt = np.arange(len(m)) * hop / sr
            m = m / (m.max() + 1e-9)
            ax.fill_between(tt, 2.5 - 0.42 * m, 2.5 + 0.42 * m, color="#9fd39f", lw=0)
        except Exception:
            pass
    # sequence track'leri
    yaz_etiket = span <= 70
    for i, s in enumerate(seqs):
        r = 3 + i
        renk = s.get("renk") or "#3a5bd9"
        satir_etiket(r, f"{i + 3} (1)", f"<{s.get('satir') or s['ad']}>", f"Sequence {s['no']} '{(s.get('satir') or s['ad'])[:16]}'", renk)
        ax.add_patch(Rectangle((t0, r + 0.04), span, 0.92, color=_mix(renk, 0.55), lw=0))
        ax.axhline(r + 1, color="#303030", lw=0.5)
        evs = [e for e in s["olaylar"] if t0 - 0.01 <= e[1] <= t1]
        d = span * 0.0032  # elmas yarı genişliği
        ts_ = sorted(e[1] for e in evs)
        sik = len(ts_) > 1 and min(b - a for a, b in zip(ts_, ts_[1:])) < span * 0.04
        for e in evs:
            kind, t = e[0], e[1]
            off = kind == "off" or (len(e) > 4 and e[4] == "Off")
            yy = r + 0.52
            ax.add_patch(Polygon([(t - d, yy), (t, yy - 0.2), (t + d, yy), (t, yy + 0.2)], closed=True,
                                 color="#000000", lw=0, zorder=4))
            fc = "#e04040" if off else "#3ddc3d"
            ax.plot([t, t], [yy - 0.2, r + 0.1], color="#111111", lw=0.6, zorder=4)
            ax.add_patch(Polygon([(t, r + 0.08), (t + d * 1.8, r + 0.17), (t, r + 0.27)], closed=True, color=fc, lw=0, zorder=5))
            if yaz_etiket or s["tur"] == "ana":
                if kind == "goto":
                    lab = f"{e[2]} " + (e[3][:18] if s["tur"] == "ana" else "" if sik else f"Cue {e[2]}")
                elif kind == "go+":
                    lab = "Go+"
                elif off:
                    lab = "" if sik else "Off"
                else:
                    lab = "Temp" if kind == "temp" else "Flash"
                if s["tur"] == "ana" or span <= 40:
                    ax.text(t + d * 1.4, yy, lab, color=TX, fontsize=6.5, va="center", zorder=6, clip_on=True)
                else:
                    ax.text(t - d * 0.6, r + 0.88, "ıı", color=TX, fontsize=5.5, va="center", zorder=6, clip_on=True)
    # imleç
    ci = imlec if imlec is not None else t0 + span * 0.33
    ax.axvline(ci, color=CURSOR, lw=1.1, zorder=7)
    ru.axvline(ci, color=CURSOR, lw=1.1)
    ru.add_patch(Rectangle((ci - span * 0.012, 0.0), span * 0.024, 0.32, color=CURSOR, lw=0))
    ru.text(ci, 0.16, f"{ci:.2f}", color="#ffffff", fontsize=7.5, ha="center", va="center")
    # alt düğme şeridi
    fb = fig.add_axes([0, 0, 1, foot_h], facecolor=BG)
    fb.set_xlim(0, 1)
    fb.set_ylim(0, 1)
    fb.axis("off")
    for j, sym in enumerate(["|◀", "M<<", "■", "❚❚", "▶", ">>M", "▶|"]):
        x = 0.40 + j * 0.03
        fb.add_patch(Rectangle((x, 0.15), 0.027, 0.7, color="#3a3a3a"))
        fb.text(x + 0.0135, 0.5, sym, color=TX, fontsize=9, ha="center", va="center")
    fb.text(0.008, 0.5, f"{data.get('parca', '')} · {data.get('bpm')} BPM · yeşil bayrak = basış / Goto, kırmızı = Off",
            color=MUT, fontsize=8, va="center")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)
    return path


def klasor(outdir, t0=0.0, t1=None, ad="timecode_gorunum.png"):
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    return ciz(data, spec, os.path.join(outdir, ad), mp3=data.get("mp3"), t0=t0, t1=t1)


if __name__ == "__main__":
    print(klasor(sys.argv[1], *(float(x) for x in sys.argv[2:4])))
