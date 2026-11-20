"""grandMA3 timecode penceresinde şarkının nasıl görüneceğinin çizimi (PNG).

Üstte ses dalgası (Sound track) ve bölümler, altında her sequence bir track: Goto olayları cue numaralı
bayrak, Temp/Flash basılı kaldığı süre blok, Off ince çizgi. Konsolun kendi görüntüsü değil; aynı mantıkla
yerleşimi gösteren bir çizimdir.
"""
import os
import sys

import numpy as np

BG, PANEL, GRID, TX, MUT = "#1e1f22", "#2a2c30", "#3a3d42", "#e6e6e6", "#9aa0a8"
TOKEN_COL = {"goto": "#ffd166", "temp": "#4cc9f0", "flash": "#f94144", "go+": "#90be6d", "off": "#bbbbbb"}
SEC_COL = {"intro": "#9db4c0", "groove": "#90be6d", "verse": "#52b788", "nakarat": "#e5383b", "breakdown": "#f9c74f",
           "build-up": "#f8961e", "drop": "#f94144", "outro": "#9db4c0"}


def _fmt(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def ciz(data, spec, path, mp3=None, t0=0.0, t1=None, baslik=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    seqs = spec["sequenceler"]
    dur = data["sure"]
    t1 = min(dur, t1 or dur)
    n = len(seqs)
    H = 1.35 + 0.42 * n
    fig = plt.figure(figsize=(18, H), dpi=110, facecolor=BG)
    left, right = 0.13, 0.985
    top_h = 0.9 / H
    ax = fig.add_axes([left, 0.25 / H, right - left, 1 - (0.6 + 0.25) / H], facecolor=PANEL)
    ax.set_xlim(t0, t1)
    ax.set_ylim(n + 1.6, 0)
    # ölçü ızgarası
    for i, b in enumerate(data.get("olcu_baslari", [])):
        if t0 <= b <= t1:
            ax.axvline(b, color=GRID, lw=1.0 if i % 4 == 0 else 0.4, zorder=0)
    # ses dalgası (Sound track)
    if mp3 and os.path.isfile(mp3):
        try:
            import soundfile as sf
            y, sr = sf.read(mp3, dtype="float32", always_2d=True)
            y = y.mean(1)
            hop = max(1, sr // 200)
            m = np.abs(y[: len(y) // hop * hop]).reshape(-1, hop).max(1)
            tt = np.arange(len(m)) * hop / sr
            m = m / (m.max() + 1e-9)
            ax.fill_between(tt, 0.8 - 0.38 * m, 0.8 + 0.38 * m, color="#6c8ead", lw=0, zorder=2)
        except Exception:
            pass
    # bölümler
    for s in data.get("bolumler", []):
        if s["bit"] < t0 or s["bas"] > t1:
            continue
        ax.add_patch(Rectangle((s["bas"], 1.25), s["bit"] - s["bas"], 0.3, color=SEC_COL.get(s["etiket"], "#888"),
                               lw=0, zorder=2))
        ax.text(max(s["bas"], t0) + 0.15, 1.4, s["ad"], fontsize=7.5, va="center", color="#111", zorder=3, clip_on=True)
    fig.text(0.008, 1 - (0.6 + 0.25 + 0.8 / (n + 1.6) * (1 - 0.85 / H) * H) / H, "", color=TX)
    # track'ler
    span = t1 - t0
    for i, s in enumerate(seqs):
        y = 1.6 + i + 0.5
        ax.axhline(1.6 + i, color=GRID, lw=0.6, zorder=1)
        acik = {}

        def renk(k0, s=s):
            if k0 != "goto":
                return TOKEN_COL[k0]
            return {"temp": TOKEN_COL["temp"], "flash": TOKEN_COL["flash"]}.get(s["tur"], "#e9c46a")
        for e in sorted(s["olaylar"], key=lambda e: e[1]):
            kind, t = e[0], e[1]
            if t > t1 + 1 or t < t0 - 30:
                continue
            durum = e[4] if len(e) > 4 else "On"
            if kind in ("temp", "flash") and durum == "On":
                acik[kind] = t
            elif kind in ("temp", "flash") or kind == "off":
                k0 = next((k for k in ("temp", "flash", "goto") if k in acik), None)
                if k0:
                    a = acik.pop(k0)
                    ax.add_patch(Rectangle((a, y - 0.28), max(0.03, t - a), 0.56, color=renk(k0), alpha=0.55,
                                           lw=0, zorder=3))
                ax.plot([t, t], [y - 0.32, y + 0.32], color=TOKEN_COL["off"], lw=0.7, zorder=4)
                acik.pop("goto", None)
            elif kind == "goto":
                if s["tur"] != "ana":
                    acik.setdefault("goto", t)  # cue cue / aralık: Off'a kadar blok
                ax.plot([t, t], [y - 0.34, y + 0.34], color=TOKEN_COL["goto"], lw=1.2, zorder=5)
                ax.add_patch(Rectangle((t, y - 0.34), span * 0.004, 0.2, color=TOKEN_COL["goto"], lw=0, zorder=5))
                if s["tur"] == "ana" or span <= 40:
                    ax.text(t + span * 0.005, y + 0.08, str(e[2]) + (" " + e[3][:22] if s["tur"] == "ana" else ""),
                            fontsize=6.5, color=TX, va="center", zorder=6, clip_on=True)
            elif kind == "go+":
                ax.plot([t, t], [y - 0.3, y + 0.3], color=TOKEN_COL["go+"], lw=0.8, zorder=5)
        for k0, a in acik.items():  # pencere sonunda hâlâ basılı olanlar
            if a < t1:
                ax.add_patch(Rectangle((a, y - 0.28), t1 - a, 0.56, color=renk(k0), alpha=0.55, lw=0, zorder=3))
        fig.text(left - 0.005, 1 - ((0.6 / H) + (1 - 0.85 / H) * (y / (n + 1.6))), f"{s['no']}  {s.get('satir') or s['ad']}"[:30],
                 ha="right", va="center", fontsize=7.5, color=TX)
    fig.text(left - 0.005, 1 - ((0.6 / H) + (1 - 0.85 / H) * (0.8 / (n + 1.6))), "Sound (mp3)", ha="right",
             va="center", fontsize=7.5, color=MUT)
    fig.text(left - 0.005, 1 - ((0.6 / H) + (1 - 0.85 / H) * (1.4 / (n + 1.6))), "Bölümler", ha="right",
             va="center", fontsize=7.5, color=MUT)
    ticks = np.arange(np.ceil(t0 / 5) * 5, t1 + 0.01, 5 if span <= 90 else 15)
    ax.set_xticks(ticks)
    ax.set_xticklabels([_fmt(x) for x in ticks], color=MUT, fontsize=7)
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_color(GRID)
    ax.tick_params(colors=MUT)
    leg = "  ".join(f"■ {k}" for k in ("Goto", "Temp", "Flash", "Go+"))
    fig.text(0.008, 1 - 0.28 / H, (baslik or f"Timecode {spec['tc_no']} · {spec['tc_ad']}") +
             f"   ·   {data.get('bpm')} BPM   ·   {_fmt(t0)}-{_fmt(t1)}", color=TX, fontsize=11, weight="bold", va="center")
    for j, (k, lab) in enumerate((("goto", "Goto (cue no)"), ("temp", "Temp basılı"), ("flash", "Flash basılı"),
                                  ("go+", "Go+"), ("off", "Off"))):
        fig.text(0.62 + j * 0.075, 1 - 0.28 / H, "■ " + lab, color=TOKEN_COL[k], fontsize=8.5, va="center")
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
