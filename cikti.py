"""Dışa aktarımlar: MIDI, Audacity etiketleri, kontrol sesi (tıklamalı), grafik."""
import os

import numpy as np

GM = {"kick": 36, "snare": 38, "clap": 39, "hat": 42, "openhat": 46, "shaker": 70, "cymbal": 49,
      "tom": 45}


def write_midi(an, path):
    import mido
    bpm = an["ritim"]["bpm"] if an["ritim"]["sabit_tempo"] else 120.0
    tpb = 480
    mid = mido.MidiFile(ticks_per_beat=tpb)
    sec2tick = lambda t: int(round(t * bpm / 60 * tpb))  # noqa: E731
    msgs = []  # (tick, track, msg)
    for t, c, s, _ in an["olaylar"]:
        v = int(np.clip(s * 127, 10, 127))
        if c in GM:
            msgs.append((sec2tick(t), 0, mido.Message("note_on", channel=9, note=GM[c], velocity=v)))
            msgs.append((sec2tick(t) + tpb // 16, 0, mido.Message("note_off", channel=9, note=GM[c], velocity=0)))
        elif c == "bas":
            msgs.append((sec2tick(t), 1, mido.Message("note_on", channel=1, note=36, velocity=v)))
            msgs.append((sec2tick(t) + tpb // 8, 1, mido.Message("note_off", channel=1, note=36, velocity=0)))
        elif c == "synth":
            msgs.append((sec2tick(t), 2, mido.Message("note_on", channel=2, note=60, velocity=v)))
            msgs.append((sec2tick(t) + tpb // 8, 2, mido.Message("note_off", channel=2, note=60, velocity=0)))
    for c in an["isik"]["cue_listesi"]:
        txt = f"Cue {c['cue']}: {c['ad']}".encode("ascii", "replace").decode()  # MIDI metni latin-1
        msgs.append((sec2tick(c["zaman"]), 3, mido.MetaMessage("marker", text=txt)))
    names = ["Davul (GM)", "Bas", "Synth/Lead", "Cue"]
    for ti, name in enumerate(names):
        tr = mido.MidiTrack()
        tr.append(mido.MetaMessage("track_name", name=name))
        if ti == 0:
            tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm)))
        last = 0
        for tick, tix, msg in sorted([m for m in msgs if m[1] == ti], key=lambda m: m[0]):
            tr.append(msg.copy(time=tick - last))
            last = tick
        mid.tracks.append(tr)
    mid.save(path)


def write_labels(an, outdir):
    with open(os.path.join(outdir, "etiketler_yapi.txt"), "w", encoding="utf-8") as f:
        for s in an["bolumler"]:
            f.write(f"{s['start']:.3f}\t{s['end']:.3f}\t{s['ad']} [{s.get('tekrar','')}]\n")
        for tr in an["gecisler"]:
            f.write(f"{tr['baslangic']:.3f}\t{tr['bitis']:.3f}\t{tr['tur']}\n")
    with open(os.path.join(outdir, "etiketler_cue.txt"), "w", encoding="utf-8") as f:
        for c in an["isik"]["cue_listesi"]:
            f.write(f"{c['zaman']:.3f}\t{c['zaman']:.3f}\tCue {c['cue']} {c['ad']}\n")
    with open(os.path.join(outdir, "etiketler_vuruslar.txt"), "w", encoding="utf-8") as f:
        for t, c, s, _ in an["olaylar"]:
            f.write(f"{t:.3f}\t{t:.3f}\t{c}\n")


def write_check_audio(an, y_mono, sr, path):
    """Orijinal müzik (sol+sağ, kısık) + tespit edilen vuruşlara tıklamalar (sağ kanal).
    Kulakla dinleyip tespitin doğru olup olmadığını kontrol etmek için."""
    import soundfile as sf
    n = len(y_mono)
    clicks = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(0)

    def tone(f, d, decay):
        t = np.arange(int(d * sr)) / sr
        return np.sin(2 * np.pi * f * t) * np.exp(-t * decay)

    snd = {
        "kick": tone(70, 0.08, 40) * 0.9,
        "snare": rng.standard_normal(int(0.05 * sr)) * np.exp(-np.arange(int(0.05 * sr)) / sr * 60) * 0.4,
        "hat": np.diff(rng.standard_normal(int(0.02 * sr) + 1)) * np.exp(-np.arange(int(0.02 * sr)) / sr * 200) * 0.15,
        "tom": tone(200, 0.08, 30) * 0.5,
        "cymbal": np.diff(rng.standard_normal(int(0.3 * sr) + 1)) * np.exp(-np.arange(int(0.3 * sr)) / sr * 10) * 0.2,
    }
    snd["clap"] = snd["snare"]
    snd["openhat"] = snd["hat"] * 1.5
    snd["shaker"] = snd["hat"] * 0.7
    for t, c, s, _ in an["olaylar"]:
        if c not in snd:
            continue
        i = int(t * sr)
        x = snd[c] * (0.4 + 0.6 * s)
        j = min(n, i + len(x))
        if i < n:
            clicks[i:j] += x[: j - i].astype(np.float32)
    # Ölçü başlarında hafif "bip"
    for t in an["ritim"]["olcu_baslari"]:
        i = int(t * sr)
        x = tone(1500, 0.03, 80) * 0.15
        j = min(n, i + len(x))
        if i < n:
            clicks[i:j] += x[: j - i].astype(np.float32)
    music = y_mono * 0.5
    out = np.stack([music, music * 0.6 + clicks], axis=1)
    out /= max(1.0, np.abs(out).max() / 0.98)
    sf.write(path, out, sr, subtype="PCM_16")


def plot(an, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    bars = an["olculer"]
    secs = an["bolumler"]
    colors = {"intro": "#9db4c0", "groove": "#c2dfa0", "verse": "#a8d5ba", "nakarat": "#f4a3a3", "breakdown": "#f2d49b",
              "build-up": "#f4a261", "drop": "#e76f51", "outro": "#9db4c0"}
    x = np.arange(1, len(bars) + 1)
    fig, axes = plt.subplots(3, 1, figsize=(15, 9), sharex=True)
    for ax in axes:
        for s in secs:
            ax.axvspan(s["start_bar"] + 0.5, s["end_bar"] + 0.5, color=colors.get(s["label"], "#ddd"), alpha=0.35)
        for b in range(8, len(bars), 8):
            ax.axvline(b + 0.5, color="#888", lw=0.4, ls=":")
    for s in secs:
        axes[0].text((s["start_bar"] + s["end_bar"]) / 2 + 0.5, 1.01, f"{s['ad']} [{s.get('tekrar','')}]",
                     ha="center", va="bottom", transform=axes[0].get_xaxis_transform(), fontsize=8)
    for k, c, lab in [("mix_db", "k", "miks"), ("drums_db", "#d62828", "davul"), ("bass_db", "#6a4c93", "bas"),
                      ("vocals_db", "#2a9d8f", "vokal"), ("other_db", "#e9c46a", "synth/diğer")]:
        if k in bars[0]:
            v = np.array([b[k] for b in bars])
            axes[0].plot(x, v - v.max(), c=c, label=lab)
    axes[0].set_ylabel("dB (göreli)")
    axes[0].set_ylim(-45, 3)
    axes[0].legend(loc="lower left", fontsize=8, ncol=5)
    for k, c in [("kick", "#d62828"), ("snare", "#457b9d"), ("clap", "#1d3557"), ("hat", "#e9c46a"),
                 ("openhat", "#f4a261"), ("shaker", "#8ab17d"), ("tom", "#6a4c93")]:
        axes[1].plot(x, [b[k] for b in bars], c=c, label=k, drawstyle="steps-mid")
    axes[1].set_ylabel("vuruş / ölçü")
    axes[1].legend(loc="upper left", fontsize=8, ncol=7)
    for c in an["isik"]["cue_listesi"]:
        bi = np.searchsorted([b["start"] for b in bars], c["zaman"] + 1e-3)
        axes[2].axvline(bi + 0.5 - 1, color="#e76f51" if c["tur"] == "bolum" else "#457b9d",
                        lw=1.5 if c["tur"] == "bolum" else 0.8)
    for tr in an["gecisler"]:
        b0 = np.searchsorted([b["start"] for b in bars], tr["baslangic"] + 1e-3)
        b1 = np.searchsorted([b["start"] for b in bars], tr["bitis"] + 1e-3)
        axes[2].axvspan(b0 - 0.5, max(b1 - 0.5, b0), color="#2a9d8f", alpha=0.3)
        axes[2].text(b0, 0.5, tr["tur"], rotation=90, fontsize=7, transform=axes[2].get_xaxis_transform())
    axes[2].set_yticks([])
    axes[2].set_ylabel("cue / geçiş")
    axes[2].set_xlabel(f"ölçü  (BPM {an['ritim']['bpm']})")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
