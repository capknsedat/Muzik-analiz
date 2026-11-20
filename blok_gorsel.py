"""Bloklar haritası (PNG): her kanal bir satır, vuruşlar ince çizgi, bloklar (riff / desen / break) çevresinde kare.
Kullanıcı bu kareleri düzenleyicide seçip sequence'a çevirir: tek cue ya da N cue, Temp / Flash / Swap / Goto / Go,
kare boyunca ya da her vuruşta.
"""
import os
import sys

from PIL import Image, ImageDraw

from tc_gorsel import _font, _kisalt, _rgb, _zaman

SATIRLAR = [("_kick", "Kick", "#d62828"), ("_snare", "Snare", "#3a86ff"), ("_clap", "Clap", "#5aa9ff"),
            ("_hat", "Hat", "#8d99ae"), ("bass", "Bas", "#7b2cbf"), ("guitar", "Gitar", "#f4a261"),
            ("piano", "Piyano", "#2a9d8f"), ("other6", "Synth", "#e9c46a"), ("other", "Diğer", "#bdb2ff"),
            ("lead", "Vokal / lead", "#52b788"), ("vocals", "Vokal", "#52b788"), ("", "Break / genel", "#adb5bd")]
SEC = {"intro": "#4a78c8", "groove": "#3aa05a", "verse": "#3aa05a", "nakarat": "#e0c000", "breakdown": "#8a5ad0",
       "build-up": "#e02a2a", "drop": "#e0c000", "outro": "#4a78c8"}


def ciz(data, path, t0=0.0, t1=None):
    B = data.get("bloklar") or []
    dur = float(data["sure"])
    t1 = min(dur, t1 or dur)
    span = max(1.0, t1 - t0)
    var = {b.get("kaynak", "") for b in B} | {a.get("kaynak", "") for a in data.get("adaylar") or [] if not a.get("sakin")}
    rows = [r for r in SATIRLAR if r[0] in var]
    W, LW, TOP, RH, SH = 2400, 150, 74, 64, 30
    H = TOP + SH + RH * max(1, len(rows)) + 40
    im = Image.new("RGB", (W, H), (18, 18, 18))
    d = ImageDraw.Draw(im)
    f, fs, fb = _font(15), _font(12), _font(18, True)
    X0, X1 = LW, W - 16

    def tx(t):
        return X0 + (t - t0) / span * (X1 - X0)

    d.text((14, 22), f"Bloklar haritası · {data.get('parca', '')} · {data.get('bpm')} BPM", fill=(235, 235, 235), font=fb,
           anchor="lm")
    d.text((14, 50), "Çizgi = vuruş · Kare = blok (düzenleyicide seçip sequence yaparsın: tek/N cue, Temp/Flash/Swap/Goto/Go)",
           fill=(160, 160, 160), font=fs, anchor="lm")
    # bölümler
    for s in data.get("bolumler", []):
        if s["bit"] < t0 or s["bas"] > t1:
            continue
        a, b = tx(max(s["bas"], t0)), tx(min(s["bit"], t1))
        c = _rgb(SEC.get(s.get("etiket", "").split()[0] if s.get("etiket") else "", "#888888"))
        d.rectangle([a + 1, TOP, b - 1, TOP + SH - 4], fill=c)
        d.text(((a + b) / 2, TOP + SH / 2 - 2), _kisalt(d, s["ad"], f, b - a - 6), fill=(15, 15, 15), font=f, anchor="mm")
        d.line([(a, TOP + SH), (a, H - 30)], fill=(60, 60, 60), width=1)
    # zaman cetveli
    step = next(s for s in (5, 10, 15, 30, 60) if span / s <= 16)
    k = int(t0 // step) + 1
    while k * step < t1:
        d.text((tx(k * step), H - 16), _zaman(k * step), fill=(150, 150, 150), font=fs, anchor="mm")
        k += 1
    y = TOP + SH
    tum = {}
    for a in data.get("adaylar") or []:
        for h in a.get("vuruslar") or []:
            tum.setdefault(a.get("kaynak", ""), set()).update(h)
    for kay, ad, renk in rows:
        c = _rgb(renk)
        d.rectangle([0, y, W, y + RH - 2], fill=(28, 28, 28))
        d.rectangle([8, y + 18, 20, y + 30], fill=c)
        d.text((28, y + 24), ad, fill=(230, 230, 230), font=f, anchor="lm")
        mid = y + RH * 0.62
        for t in sorted(tum.get(kay, ())):
            if t0 <= t <= t1:
                d.line([(tx(t), mid - 9), (tx(t), mid + 9)], fill=tuple(int(v * 0.55) for v in c), width=1)
        for b in (b for b in B if b.get("kaynak", "") == kay):
            a_, b_ = b["aralik"]
            if b_ < t0 or a_ > t1:
                continue
            xa, xb = tx(max(a_, t0)), tx(min(b_, t1))
            secili = bool(b.get("karar"))
            d.rectangle([xa, y + 6, xb, y + RH - 8], outline=(255, 255, 255) if secili else c, width=3 if secili else 2)
            for t in b.get("vuruslar") or []:
                if a_ <= t <= b_:
                    d.line([(tx(t), mid - 11), (tx(t), mid + 11)], fill=c, width=2)
            lab = b.get("riff", "")
            if secili:
                k_ = b["karar"]
                lab = f"{k_.get('seq', '')}: {k_.get('tus')} {k_.get('cue')} cue"
            d.text((xa + 5, y + 16), _kisalt(d, lab, fs, xb - xa - 8), fill=(240, 240, 240), font=fs, anchor="lm")
        y += RH
    im.save(path)
    return path


def klasor(outdir, ad="bloklar.png"):
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    if "bloklar" not in data:
        data["bloklar"] = serit.bloklar(data)
    return ciz(data, os.path.join(outdir, ad))


if __name__ == "__main__":
    print(klasor(sys.argv[1]))
