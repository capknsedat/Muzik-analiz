"""Görsel PDF rapor: özet, bölümler + enerji, şerit çizelgesi (TCHelper görünümü gibi) ve analiz haritası.

    python3 pdf_rapor.py <sonuc_klasoru>

Girdi: klasördeki seritler.json, sonuc.json ve harita.png. Çıktı: <parca>_rapor.pdf (A4 yatay).
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

import serit  # noqa: E402

SEC_COL = serit.BOLUM_RENK
A4 = (11.69, 8.27)
BG, TX, MUT, LINE = "#ffffff", "#1b1d21", "#6b7280", "#d1d5db"
TUR = {"go": "GO", "gop": "GO+", "flash": "FLASH", "temp": "TEMP", "swap": "SWAP", "cuecue": "CUE CUE"}


def fmt(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def _enerji_renk(e):
    """düşük mavi -> yeşil -> sarı -> yüksek kırmızı (düzenleyicideki renkler)"""
    import colorsys
    h = (210 - (min(10, max(1, float(e))) - 1) / 9 * 210) / 360
    r, g, b = colorsys.hls_to_rgb(h, 0.55, 0.85)
    return (r, g, b)


def _tepeler(d):
    """Dalga: düzenleyicinin önbelleği (.onbellek/tepeler.json) ya da sesten (saniyede 100 tepe)."""
    out = _OUT.get("dir") or ""
    fp = os.path.join(out, ".onbellek", "tepeler.json")
    try:
        if os.path.isfile(fp):
            return json.load(open(fp, encoding="utf-8"))
        import numpy as np
        import librosa
        y, sr = librosa.load(d["mp3"], sr=22050, mono=True)
        hop = sr // 100
        n = len(y) // hop
        v = np.abs(y[: n * hop]).reshape(n, hop).max(1)
        return {"fps": 100, "v": (v / (v.max() + 1e-9)).tolist()}
    except Exception:
        return None


_OUT = {}


def _page(pdf, title, sub=""):
    fig = plt.figure(figsize=A4, facecolor=BG)
    fig.text(0.04, 0.955, title, fontsize=17, weight="bold", color=TX)
    if sub:
        fig.text(0.04, 0.925, sub, fontsize=10, color=MUT)
    return fig


def _summary(pdf, d, sj):
    r, k = sj.get("ritim", {}), sj.get("ton", {})
    tur = " / ".join(c["tur"] for c in sj.get("tur", {}).get("adaylar", [])[:2])
    fig = _page(pdf, d["parca"], f"{fmt(d['sure'])}  ·  {d['bpm']} BPM  ·  {k.get('ad', '')} ({k.get('camelot', '')})"
                f"  ·  {len(d['olcu_baslari'])} ölçü  ·  {tur}"
                + (f"  ·  {sj['ses']['lufs']} LUFS, crest {sj['ses']['crest_db']} dB" if sj.get("ses") else ""))
    # en üstte: bölümler, dalga, renkli enerji (düzenleyicideki gibi)
    dur = d["sure"]
    axs = fig.add_axes([0.04, 0.835, 0.92, 0.045])
    for s in d["bolumler"]:
        axs.add_patch(Rectangle((s["bas"], 0), s["bit"] - s["bas"], 1, color=SEC_COL.get(s["etiket"], "#999"), lw=0))
        axs.text((s["bas"] + s["bit"]) / 2, 0.5, s["ad"], ha="center", va="center", fontsize=8, color=TX, clip_on=True)
    axs.set_xlim(0, dur)
    axs.set_ylim(0, 1)
    axs.axis("off")
    axw = fig.add_axes([0.04, 0.715, 0.92, 0.115])
    tp = _tepeler(d)
    if tp:
        import numpy as np
        v = np.asarray(tp["v"], dtype=float)
        fps = float(tp.get("fps") or 100)
        k = max(1, int(len(v) / 2400))  # sayfa genişliğine indir (tepe korunur)
        n = len(v) // k
        v = v[: n * k].reshape(n, k).max(1) if n else v
        t = np.arange(len(v)) * k / fps
        axw.fill_between(t, -v, v, color="#5c6b7a", lw=0)
    axw.set_xlim(0, dur)
    axw.set_ylim(-1.05, 1.05)
    axw.axis("off")
    axw.text(-0.004, 0.5, "dalga", transform=axw.transAxes, ha="right", va="center", fontsize=9, color=MUT)
    ax = fig.add_axes([0.04, 0.6, 0.92, 0.11])
    bars = d["olcu_baslari"]
    for i, e in enumerate(d.get("enerji", [])):
        if i < len(bars):
            a = bars[i]
            b = bars[i + 1] if i + 1 < len(bars) else dur
            c = _enerji_renk(e)
            ax.add_patch(Rectangle((a, 0), b - a, e, color=c, alpha=0.28, lw=0))
            ax.plot([a, b], [e, e], color=c, lw=1.8, solid_capstyle="butt")
    ax.set_xlim(0, dur)
    ax.set_ylim(0, 10.5)
    ax.set_yticks([1, 5, 10])
    ax.tick_params(axis="y", labelsize=8)
    ax.set_ylabel("enerji", fontsize=9, color=MUT)
    ax.set_xticks([t for t in range(0, int(dur) + 1, 30)])
    ax.set_xticklabels([fmt(t)[:-2] for t in range(0, int(dur) + 1, 30)], fontsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    # bölüm tablosu
    rows = [[s["ad"], f"{s['ilk_olcu']}", f"{fmt(s['bas'])} – {fmt(s['bit'])}", f"{s['bit'] - s['bas']:.0f} sn",
             str(s.get("enerji", ""))] for s in d["bolumler"]]
    ax2 = fig.add_axes([0.04, 0.08, 0.5, 0.46])
    ax2.axis("off")
    ax2.set_title("Bölümler", loc="left", fontsize=12, weight="bold", color=TX)
    if rows:
        tb = ax2.table(cellText=rows, colLabels=["bölüm", "ilk ölçü", "zaman", "süre", "enerji"], loc="upper left",
                       cellLoc="left", colLoc="left")
        tb.auto_set_font_size(False)
        tb.set_fontsize(9)
        tb.scale(1, 1.35)
        for (ri, ci), c in tb.get_celld().items():
            c.set_edgecolor(LINE)
            if ri == 0:
                c.set_text_props(color=MUT)
            elif ci == 0:
                lab = d["bolumler"][ri - 1]["etiket"]
                c.set_facecolor(SEC_COL.get(lab, "#eee") + "55")
    # şerit özeti
    ax3 = fig.add_axes([0.58, 0.08, 0.38, 0.46])
    ax3.axis("off")
    ax3.set_title("Şeritler (grandMA3 sequence'ları)", loc="left", fontsize=12, weight="bold", color=TX)
    srows = [[s["ad"], TUR.get(s["tur"], s["tur"]), str(len(s["olaylar"])), "evet" if s.get("acik", True) and s["olaylar"] else "hayır"]
             for s in d["seritler"]]
    tb = ax3.table(cellText=srows, colLabels=["şerit", "tür", "olay", "konsola"], loc="upper left", cellLoc="left",
                   colLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(9)
    tb.scale(1, 1.25)
    for (ri, ci), c in tb.get_celld().items():
        c.set_edgecolor(LINE)
        if ri == 0:
            c.set_text_props(color=MUT)
        elif ci == 0:
            c.set_facecolor(d["seritler"][ri - 1]["renk"] + "55")
    fig.text(0.04, 0.03, "GO = Goto cue (nokta) · FLASH / TEMP = başta bas, sonda bırak (blok uzunluğu = basılı kalma süresi)"
             " · GO+ = chase adımı", fontsize=8, color=MUT)
    pdf.savefig(fig)
    plt.close(fig)


def _lanes(pdf, d, bars_per_row=16, rows_per_page=2):
    starts = d["olcu_baslari"]
    dur = d["sure"]
    lanes = [s for s in d["seritler"] if s["olaylar"]]
    chunks = []
    for i in range(0, len(starts), bars_per_row):
        a = starts[i]
        b = starts[i + bars_per_row] if i + bars_per_row < len(starts) else dur
        chunks.append((i, a, b))
    first_no = d["bolumler"][0]["ilk_olcu"] if d.get("bolumler") else 1
    for p in range(0, len(chunks), rows_per_page):
        fig = _page(pdf, "Şerit çizelgesi", f"{d['parca']} · her satır {bars_per_row} ölçü")
        for k, (bi, a, b) in enumerate(chunks[p:p + rows_per_page]):
            top = 0.88 - k * 0.43
            ax = fig.add_axes([0.11, top - 0.40, 0.86, 0.40])
            n = len(lanes)
            ax.set_xlim(a, a + (starts[1] - starts[0]) * bars_per_row if len(starts) > 1 else b)
            ax.set_ylim(n + 1.3, 0)
            ax.axis("off")
            # bölümler
            for s in d["bolumler"]:
                if s["bit"] < a or s["bas"] > b:
                    continue
                x0, x1 = max(a, s["bas"]), min(b, s["bit"])
                ax.add_patch(Rectangle((x0, 0.05), x1 - x0, 0.8, color=SEC_COL.get(s["etiket"], "#999"), lw=0))
                ax.text(x0 + 0.1, 0.45, f"{s['ad']} · E{s.get('enerji', '')}", fontsize=7, va="center", color=TX,
                        clip_on=True)
            # ölçü çizgileri
            for j in range(bi, min(bi + bars_per_row + 1, len(starts))):
                x = starts[j]
                ax.plot([x, x], [0.9, n + 1.2], color="#9ca3af" if (j % 4 == 0) else LINE, lw=0.6 if j % 4 else 0.9)
                ax.text(x + 0.05, n + 1.25, str(j + first_no), fontsize=6, color=MUT, va="top")
            for li, s in enumerate(lanes):
                y = 1 + li
                ax.add_patch(Rectangle((a, y + 0.02), b - a, 0.96, color="#f3f4f6" if li % 2 else "#ffffff", lw=0,
                                       zorder=0))
                fig.text(0.105, 0, "")  # yer tutucu
                for e in s["olaylar"]:
                    if e["bit"] < a or e["bas"] > b:
                        continue
                    if s["tur"] in ("go", "gop"):
                        ax.plot([e["bas"]] * 2, [y + 0.15, y + 0.85], color=s["renk"], lw=1.6 if s["tur"] == "go" else 0.9)
                        if s["tur"] == "go":
                            ax.text(e["bas"] + 0.05, y + 0.5, f"{e['cue']} {e['ad']}"[:34], fontsize=5.5, va="center",
                                    color=TX, clip_on=True)
                    else:
                        ax.add_patch(Rectangle((e["bas"], y + 0.18), max(0.02, e["bit"] - e["bas"]), 0.64,
                                               color=s["renk"], lw=0, alpha=0.55 + 0.45 * min(1, e.get("guc", 1))))
            for li, s in enumerate(lanes):
                yy = top - 0.40 * (1 + li + 0.5) / (n + 1.3)
                fig.text(0.105, yy, f"{s['ad']}  {TUR.get(s['tur'], s['tur'])}", fontsize=7, ha="right", va="center", color=TX)
            fig.text(0.105, top - 0.40 * 0.45 / (n + 1.3), f"{fmt(a)}", fontsize=7, ha="right", va="center", color=MUT)
        pdf.savefig(fig)
        plt.close(fig)


def _kurgu(pdf, d):
    k = d.get("kurgu")
    if not k:
        return
    import textwrap
    fig = _page(pdf, "Senaryo", "hangi bölümde hangi sequence, hangi cue mantığıyla çalışıyor (look'ları sen kurarsın)")
    y = 0.88
    for b, h in zip(k["bolumler"], k["hikaye"]):
        lines = textwrap.wrap(h, 150)
        if y - 0.022 * len(lines) < 0.04:
            pdf.savefig(fig)
            plt.close(fig)
            fig = _page(pdf, "Senaryo (devam)", "")
            y = 0.88
        fig.patches.append(Rectangle((0.03, y - 0.013), 0.008, 0.016, transform=fig.transFigure,
                                     color=SEC_COL.get(b["rol"], "#999"), figure=fig))
        for i, ln in enumerate(lines):
            fig.text(0.045, y - i * 0.022, ln, fontsize=7.5, color=TX, va="center")
        y -= 0.022 * len(lines) + 0.012
    pdf.savefig(fig)
    plt.close(fig)


def _image(pdf, path, title):
    if not os.path.isfile(path):
        return
    img = plt.imread(path)
    fig = _page(pdf, title)
    h, w = img.shape[:2]
    ax = fig.add_axes([0.03, 0.03, 0.94, 0.86])
    ax.imshow(img, aspect="auto" if w / h > 2.5 else "equal")
    ax.axis("off")
    pdf.savefig(fig, dpi=200)
    plt.close(fig)


def yaz(outdir):
    d = json.load(open(os.path.join(outdir, "seritler.json"), encoding="utf-8"))
    sp = os.path.join(outdir, "sonuc.json")
    sj = json.load(open(sp, encoding="utf-8")) if os.path.isfile(sp) else {}
    path = os.path.join(outdir, f"{d['parca']}_rapor.pdf")
    _OUT["dir"] = outdir
    plt.rcParams["font.family"] = "DejaVu Sans"
    with PdfPages(path) as pdf:
        _summary(pdf, d, sj)
        _kurgu(pdf, d)
        _lanes(pdf, d)
        _image(pdf, os.path.join(outdir, "harita.png"), "Analiz haritası (bloklar)")
        _image(pdf, os.path.join(outdir, "harita_vurus.png"), "Analiz haritası (vuruş vuruş)")
        _image(pdf, os.path.join(outdir, "bloklar.png"), "Bloklar haritası (vuruşlar ve kareler)")
        # grandMA3 timecode görünümü artık rapora girmez: kullanıcı MA3'e gidenleri düzenleyip değiştiriyor
        info = pdf.infodict()
        info["Title"] = f"{d['parca']} analiz raporu"
    return path


if __name__ == "__main__":
    print(yaz(sys.argv[1]))
