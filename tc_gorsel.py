"""Plugin'in kuracağı timecode'un grandMA3 Timecode penceresi görünümünde çizimi (PNG).

MA3 düzeni: gri başlık şeridi (Cursor, zoom, Selection Target, View Mode, Settings, Timecode, Setup),
solda track tablosu (Lock, No, Name, Play/Rec, Appearance, Note, Tags, Target), üstte cetvel,
TrackGroup satırında bölüm marker'ları, her sequence kendi renginde bir track; olaylar siyah elmas,
tepesinde yeşil token simgesi (Goto ok, Go+ üçgen, Flash/Temp çift karo, Off kare), altında "cue no + ad".
Konsolun ekran görüntüsü değil; aynı yerleşimle çizilmiş önizleme.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

# MA3 renkleri
from serit import BOLUM_RENK  # PDF ve plugin ile aynı bölüm renkleri
C_BG = (0, 0, 0)
C_WIN = (17, 17, 17)
C_TITLE = (94, 94, 94)
C_BOX = (58, 58, 58)
C_HEAD = (40, 40, 40)
C_CELL = (30, 30, 30)
C_SEP = (12, 12, 12)
C_RULER = (54, 54, 54)
C_TX = (235, 235, 235)
C_MUT = (165, 165, 165)
C_GOLD = (226, 190, 60)
C_GREEN = (40, 255, 40)
C_CURSOR = (30, 200, 30)
C_NAVY = (14, 22, 92)
C_OUT = (90, 20, 20)
SEC_COL = {"intro": "#4a78c8", "groove": "#3aa05a", "verse": "#3aa05a", "nakarat": "#e0c000", "breakdown": "#8a5ad0",
           "build-up": "#e02a2a", "drop": "#e0c000", "outro": "#4a78c8"}


def _rgb(h, varsay=(58, 91, 217)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return varsay


def _koyu(c, k):
    return tuple(int(v * k) for v in c)


def _font(size, bold=False):
    adlar = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    try:
        import matplotlib
        yol = os.path.join(matplotlib.get_data_path(), "fonts", "ttf", adlar[0])
        return ImageFont.truetype(yol, size)
    except Exception:
        pass
    for a in adlar + ["arial.ttf", "segoeui.ttf"]:
        try:
            return ImageFont.truetype(a, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _zaman(x):
    if x < 60:
        return f"{x:.2f}"
    return f"{int(x // 60)}m{x % 60:05.2f}"


def _kisalt(d, s, f, w):
    """metni w piksele sığacak kadar kes (MA'daki gibi kırpılmış etiket)"""
    if w <= 0:
        return ""
    if d.textlength(s, font=f) <= w:
        return s
    while s and d.textlength(s, font=f) > w:
        s = s[:-1]
    return s


def _token(d, kind, x, y, s):
    """event tepesindeki token simgesi; (x, y) sol üst. MA3: Goto yeşil ok, Go+ yeşil bayrak,
    Flash/Temp basış yeşil çizgili karo, bırakış turuncu daire-artı"""
    g = C_GREEN
    if kind == "goto":  # →
        d.line([(x, y + s * 0.5), (x + s * 0.8, y + s * 0.5)], fill=g, width=max(2, s // 5))
        d.polygon([(x + s * 0.55, y + s * 0.1), (x + s * 1.05, y + s * 0.5), (x + s * 0.55, y + s * 0.9)], fill=g)
    elif kind == "go+":  # bayrak
        d.polygon([(x - 3, y - 1), (x + s, y + s * 0.4), (x - 3, y + s * 0.85)], fill=g)
    elif kind == "birak":  # ⊕ turuncu
        o = (235, 120, 20)
        d.ellipse([x, y, x + s, y + s], outline=o, width=2)
        d.line([(x + s / 2, y + 3), (x + s / 2, y + s - 3)], fill=o, width=2)
        d.line([(x + 3, y + s / 2), (x + s - 3, y + s / 2)], fill=o, width=2)
    else:  # flash / temp basış: çizgili karo
        d.rectangle([x, y + 1, x + s * 1.1, y + s * 0.85], fill=g)
        for k in range(-1, 4):
            ox = x + k * s * 0.35
            d.line([(ox, y + s * 0.85), (ox + s * 0.4, y + 1)], fill=(0, 90, 0), width=2)
        if kind == "temp":
            d.line([(x, y + s + 1), (x + s * 1.1, y + s + 1)], fill=g, width=2)


def _transport(d, cx, y, h):
    bw, gap = int(h * 1.15), 3
    n = 7
    x0 = cx - (n * bw + (n - 1) * gap) // 2
    d.rounded_rectangle([x0 - 6, y - 4, x0 + n * (bw + gap) + 3, y + h + 4], radius=6, fill=(48, 48, 48))
    f = _font(int(h * 0.34))
    for j in range(n):
        x = x0 + j * (bw + gap)
        d.rounded_rectangle([x, y, x + bw, y + h], radius=4, fill=(78, 78, 78))
        cx_, cy_ = x + bw / 2, y + h / 2
        s = h * 0.22
        w = (255, 255, 255)
        if j == 0:  # |◀
            d.rectangle([cx_ - s, cy_ - s, cx_ - s * 0.6, cy_ + s], fill=w)
            d.polygon([(cx_ + s, cy_ - s), (cx_ - s * 0.5, cy_), (cx_ + s, cy_ + s)], fill=w)
        elif j == 1:
            d.text((cx_, cy_), "M<<", fill=w, font=f, anchor="mm")
        elif j == 2:  # ■
            d.rectangle([cx_ - s, cy_ - s, cx_ + s, cy_ + s], fill=w)
        elif j == 3:  # ❚❚
            d.rectangle([cx_ - s, cy_ - s, cx_ - s * 0.3, cy_ + s], fill=w)
            d.rectangle([cx_ + s * 0.3, cy_ - s, cx_ + s, cy_ + s], fill=w)
        elif j == 4:  # ▶
            d.polygon([(cx_ - s * 0.8, cy_ - s), (cx_ + s, cy_), (cx_ - s * 0.8, cy_ + s)], fill=w)
        elif j == 5:
            d.text((cx_, cy_), ">>M", fill=w, font=f, anchor="mm")
        else:  # ▶|
            d.polygon([(cx_ - s, cy_ - s), (cx_ + s * 0.5, cy_), (cx_ - s, cy_ + s)], fill=w)
            d.rectangle([cx_ + s * 0.6, cy_ - s, cx_ + s, cy_ + s], fill=w)


def _dalga(yol):
    """Ses dosyasının 200 Hz zarfı (0-1), MA3 ses track'indeki dalga formu için."""
    try:
        import numpy as np
        import ses
        x = ses.oku(yol, 8000, mono=True)
        x = np.asarray(x[0] if isinstance(x, tuple) else x, dtype="float32").reshape(-1)
        k = 40
        z = np.abs(x[:len(x) // k * k]).reshape(-1, k).max(1)
        return z / (np.percentile(z, 99.5) + 1e-9)
    except Exception:
        return None


def ciz(data, spec, path, mp3=None, t0=0.0, t1=None, baslik=None, imlec=None):
    seqs = spec["sequenceler"]
    dur = float(data["sure"])
    tam = t1 is None
    t1 = (dur * 1.04 if tam else min(dur * 1.04, t1)) if (t1 or dur) else 1.0
    span = max(0.5, t1 - t0)

    W = 2400
    TH, HH, RH, GH, FH = 54, 46, 50, 46, 78  # başlık, sütun başlığı/cetvel, track, group satırı, alt şerit
    n = len(seqs)
    dalga = _dalga(mp3) if mp3 else None
    SH = int(RH * 1.5) if dalga is not None else 0  # MA3'te ses track'i en üstte, dalga formuyla
    H = TH + HH + GH + SH + n * RH + FH
    im = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(im)
    f_t, f_s, f_m, f_k, f_xs = _font(19), _font(13), _font(15), _font(14), _font(12)

    # pencere
    d.rounded_rectangle([2, 2, W - 3, H - 3], radius=8, fill=C_WIN, outline=(70, 70, 70), width=2)
    # --- başlık şeridi
    d.rectangle([4, 4, W - 5, TH], fill=C_TITLE)
    d.rectangle([12, 13, 33, 41], outline=(240, 240, 240), width=2)
    d.rectangle([35, 13, 56, 41], outline=(240, 240, 240), width=2)
    d.text((22.5, 27), "M", fill=C_TX, font=_font(17, True), anchor="mm")
    d.text((45.5, 27), "A", fill=C_TX, font=_font(17, True), anchor="mm")
    d.rectangle([68, 18, 92, 36], outline=(150, 150, 150), width=2)
    d.text((110, TH / 2 + 2), baslik or f"Timecode {spec['tc_no']} '{spec['tc_ad']}'", fill=C_TX, font=f_t, anchor="lm")
    kut = [("Cursor", _zaman(imlec if imlec is not None else t0), 150), ("", "⊕", 66), ("", "⊖", 66), ("", "🔍", 66),
           ("", "⏱", 70), ("Selection Target", "Events", 128), ("View Mode", "Timeline", 112), ("", "Settings", 100),
           ("Timecode", f"<{spec['tc_no']} '{spec['tc_ad'][:12]}'>", 190), ("", "Setup", 76)]
    x = W - 5 - sum(k[2] for k in kut) - 2 * len(kut)
    for a, b, w in kut:
        d.rectangle([x, 4, x + w, TH], fill=C_BOX)
        if b == "⊕" or b == "⊖":
            cx_, cy_ = x + w / 2, TH / 2 + 2
            d.ellipse([cx_ - 11, cy_ - 11, cx_ + 11, cy_ + 11], outline=C_TX, width=2)
            d.line([(cx_ - 6, cy_), (cx_ + 6, cy_)], fill=C_TX, width=2)
            if b == "⊕":
                d.line([(cx_, cy_ - 6), (cx_, cy_ + 6)], fill=C_TX, width=2)
        elif b == "🔍":
            cx_, cy_ = x + w / 2 - 3, TH / 2
            d.ellipse([cx_ - 9, cy_ - 9, cx_ + 7, cy_ + 7], outline=C_TX, width=3)
            d.line([(cx_ + 5, cy_ + 5), (cx_ + 13, cy_ + 13)], fill=C_TX, width=4)
        elif b == "⏱":
            cx_, cy_ = x + w / 2, TH / 2 + 3
            d.ellipse([cx_ - 11, cy_ - 11, cx_ + 11, cy_ + 11], outline=C_GOLD, width=3)
            d.line([(cx_, cy_), (cx_, cy_ - 7)], fill=C_GOLD, width=2)
            d.rectangle([cx_ - 4, cy_ - 16, cx_ + 4, cy_ - 13], fill=C_GOLD)
            d.rectangle([x + w - 16, 8, x + w - 6, 13], fill=C_GOLD)
        elif a:
            d.text((x + 8, 14), a, fill=C_MUT, font=f_xs, anchor="lm")
            d.text((x + w / 2, 37), b, fill=C_TX, font=f_m, anchor="mm")
        else:
            d.text((x + w / 2, TH / 2), b, fill=C_TX, font=f_m, anchor="mm")
        d.polygon([(x + w - 9, 6), (x + w - 3, 6), (x + w - 3, 12)], fill=(150, 150, 150))
        x += w + 2

    # --- tablo sütunları
    cols = [("Lock", 4, 60), ("No", 60, 140), ("▼", 140, 186), ("Name", 186, 360), ("Play", 360, 404), ("Rec", 404, 440),
            ("Appearance", 440, 600), ("Note", 600, 720), ("Tags", 720, 820), ("Target", 820, 985)]
    X0, X1 = 988, W - 22  # zaman ekseni
    y0 = TH + 2
    for c, a, b in cols:
        d.rectangle([a, y0, b - 1, y0 + HH], fill=C_HEAD)
        d.text(((a + b) / 2, y0 + HH / 2), c, fill=C_TX, font=f_m, anchor="mm")

    def tx(t):
        return X0 + (t - t0) / span * (X1 - X0)

    # cetvel
    d.rectangle([X0, y0, X1, y0 + HH], fill=C_RULER)
    if dur < t1:
        d.rectangle([max(X0, tx(dur)), y0, X1, y0 + HH], fill=C_OUT)
    step = next(s for s in (1, 2, 5, 6, 10, 12, 15, 30, 60, 120) if span / s <= 11)
    minor = step / 10 if step in (1, 2, 5, 10) else step / 12 if step in (6, 12, 60, 120) else step / 15
    import math
    k = math.ceil(t0 / minor - 1e-9)
    while k * minor <= t1 + 1e-9:
        t = k * minor
        xx = tx(t)
        big = abs(t / step - round(t / step)) < 1e-6
        mid = abs((t * 2) / step - round((t * 2) / step)) < 1e-6
        d.line([(xx, y0 + HH - (22 if big else 12 if mid else 7)), (xx, y0 + HH - 2)], fill=C_TX, width=1)
        if big:
            d.text((xx + 2, y0 + 15), _zaman(t), fill=C_TX, font=f_m, anchor="lm")
        k += 1

    # --- TrackGroup satırı + marker'lar
    gy = y0 + HH
    d.rectangle([4, gy, X1, gy + GH], fill=C_CELL)
    d.rectangle([X0, gy, X1, gy + GH], fill=(42, 42, 42))
    d.text((70, gy + GH / 2), f"1 ({n + (1 if SH else 0)})", fill=C_GOLD, font=f_m, anchor="lm")
    d.text((163, gy + GH / 2), "▼", fill=C_TX, font=f_s, anchor="mm")
    d.rectangle([190, gy + 6, 352, gy + GH - 6], fill=C_NAVY, outline=(255, 255, 255), width=3)
    d.text((198, gy + GH / 2), "TrackGroup 1", fill=C_GOLD, font=f_m, anchor="lm")
    for s in data.get("bolumler", []):
        if s["bit"] < t0 or s["bas"] > t1:
            continue
        a, b = tx(max(s["bas"], t0)), tx(min(s["bit"], t1))
        # Marker'ın kendi Appearance'ı var (plugin bölüm rengini atar), bu yüzden yatayda renkli.
        renk = _rgb(s.get("renk") or BOLUM_RENK.get((s.get("etiket") or "").split(" ")[0], "") or "#606068")
        d.rounded_rectangle([a + 1, gy + 9, b - 2, gy + GH - 9], radius=5, fill=renk, outline=(20, 20, 20), width=2)
        etk = _kisalt(d, s["ad"], f_m, b - a - 10)
        yazi = (15, 15, 15) if sum(renk) > 450 else (245, 245, 245)
        d.text(((a + b) / 2, gy + GH / 2), etk, fill=yazi, font=f_m, anchor="mm")
    d.line([(4, gy), (X1, gy)], fill=C_GOLD, width=2)
    d.line([(4, gy + GH), (X1, gy + GH)], fill=C_GOLD, width=2)

    # --- sequence track'leri: tablo + gri track
    C_TRK = (88, 88, 92)
    ea, eb = tx(max(t0, 0)), tx(min(dur, t1))
    sb = gy + GH + SH
    if SH:
        sy = gy + GH
        snd = "[" + os.path.splitext(os.path.basename(mp3))[0][:40] + "_mp3]"
        d.rectangle([4, sy, X0 - 3, sy + SH], fill=C_CELL)
        d.rectangle([140, sy, 360, sy + SH], fill=C_NAVY, outline=(255, 255, 255), width=3)
        d.text((70, sy + SH / 2), "1 (1)", fill=C_TX, font=f_m, anchor="lm")
        d.text((148, sy + SH / 2), _kisalt(d, "<" + snd, f_m, 205), fill=C_TX, font=f_m, anchor="lm")
        d.text((700, sy + SH / 2 - 9), "Sound 1", fill=C_TX, font=f_s, anchor="lm")
        d.text((706, sy + SH / 2 + 9), _kisalt(d, "'" + snd + "'", f_s, 110), fill=C_TX, font=f_s, anchor="lm")
        d.rectangle([X0, sy, X1, sy + SH], fill=(8, 8, 8))
        mid, amp = sy + SH / 2, SH / 2 - 5
        cyan = (60, 225, 205)
        for xx in range(int(max(X0, tx(0))), int(min(X1, tx(dur)))):
            ta, tb = t0 + (xx - X0) / (X1 - X0) * span, t0 + (xx + 1 - X0) / (X1 - X0) * span
            ia, ib = int(ta * 200), max(int(ta * 200) + 1, int(tb * 200))
            if ia >= len(dalga):
                break
            v = min(1.0, float(dalga[ia:ib].max()))
            d.line([(xx, mid - v * amp), (xx, mid + v * amp)], fill=cyan)
    for i, s in enumerate(seqs):
        ry = sb + i * RH
        renk = _rgb(s.get("renk") or "#3a5bd9")
        ad = s.get("satir") or s["ad"]
        d.rectangle([4, ry, X0 - 3, ry + RH], fill=C_CELL)
        d.rectangle([140, ry, 360, ry + RH], fill=(6, 6, 6))
        d.text((70, ry + RH / 2), f"{i + 1 + (1 if SH else 0)} (1)", fill=C_TX, font=f_m, anchor="lm")
        d.text((196, ry + RH / 2), _kisalt(d, f"<{ad}>", f_m, 160), fill=C_TX, font=f_m, anchor="lm")
        hexs = "%02x%02x%02x" % renk
        d.rectangle([450, ry + 16, 468, ry + 34], fill=renk)
        d.text((478, ry + RH / 2), f"'ff{hexs}'", fill=C_TX, font=f_s, anchor="lm")
        d.rectangle([828, ry + 15, 848, ry + 35], outline=renk, width=2)
        d.text((856, ry + 15), f"Sequence {s['no']}", fill=C_TX, font=f_s, anchor="lm")
        d.text((862, ry + 33), _kisalt(d, f"'{ad}'", f_s, 120), fill=C_TX, font=f_s, anchor="lm")
        d.rectangle([X0, ry, X1, ry + RH], fill=(8, 8, 8))
        # MA3'te renk track'e (satıra) atanır: track'in görünümü (Appearance) tüm satırı boyar.
        # Zamana göre (soldan sağa) renk yok; bölümler yalnız üstteki marker satırında.
        tr_renk = tuple(int(C_TRK[k] * 0.45 + renk[k] * 0.55) for k in range(3))
        d.rectangle([ea, ry + 2, eb, ry + RH - 2], fill=tr_renk)
    ty0, ty1 = sb, sb + n * RH
    if SH:
        d.line([(4, gy + GH + SH), (X1, gy + GH + SH)], fill=C_SEP, width=3)
    for i in range(n + 1):
        d.line([(4, ty0 + i * RH), (X1, ty0 + i * RH)], fill=C_SEP, width=3)
    # olaylar
    for i, s in enumerate(seqs):
        ry = sb + i * RH
        evs = sorted((e for e in s["olaylar"] if t0 - 0.01 <= e[1] <= t1), key=lambda e: e[1])
        xs = [tx(e[1]) for e in evs]
        tsz = 13
        dy = ry + RH * 0.46
        for j, e in enumerate(evs):
            kind = e[0]
            birak = len(e) > 4 and e[4] == "Off"
            xx = xs[j]
            if kind == "off":  # Off: elmassız kısa siyah çizgi
                d.rectangle([xx - 6, dy - 2, xx + 6, dy + 2], fill=(0, 0, 0))
                continue
            d.line([(xx, ry + 4), (xx, dy)], fill=(0, 0, 0), width=2)
            d.polygon([(xx - 9, dy), (xx, dy - 11), (xx + 9, dy), (xx, dy + 11)], fill=(0, 0, 0))
            _token(d, "birak" if birak else kind, xx + 3, ry + 4, tsz)
            if birak:
                continue
            cue = e[2] if len(e) > 2 and e[2] is not None else ""
            nm = e[3] if len(e) > 3 and e[3] else (f"Cue {cue}" if cue != "" else "")
            lab = f"{cue} {nm}".strip() if kind != "go+" else ""
            sonraki = next((xs[q] for q in range(j + 1, len(evs)) if evs[q][0] != "off"), X1 + 40)
            yer = min(sonraki - 10, X1) - xx + 3
            if d.textlength(lab, font=f_k) > yer:
                lab = str(cue) if d.textlength(str(cue), font=f_k) <= yer else ""
            if lab:
                d.text((xx - 5, ry + RH - 8), lab, fill=C_TX, font=f_k, anchor="lm")

    # imleç
    ci = imlec if imlec is not None else t0 + span * 0.33
    cx = tx(ci)
    bot = sb + n * RH
    d.line([(cx, y0), (cx, bot)], fill=C_CURSOR, width=2)
    lb = _zaman(ci)
    wl = d.textlength(lb, font=f_s) + 10
    d.rectangle([cx - wl / 2, y0 - 1, cx + wl / 2, y0 + 16], fill=C_CURSOR)
    d.text((cx, y0 + 8), lb, fill=(255, 255, 255), font=f_s, anchor="mm")
    # kaydırma çubuğu
    d.rectangle([X1 + 4, y0, W - 6, bot], fill=(36, 36, 36))
    d.rectangle([X1 + 7, y0 + 4, W - 9, y0 + 34], fill=(90, 90, 90))

    # alt şerit: transport
    _transport(d, (X0 + X1) // 2 - 200, bot + 18, 42)
    d.text((14, bot + FH / 2), f"{data.get('parca', '')} · {data.get('bpm')} BPM", fill=C_MUT, font=f_s, anchor="lm")
    d.text((W - 14, bot + FH / 2), "→ Goto   bayrak Go+   çizgili karo Flash/Temp bas   ⊕ bırak   — Off", fill=C_MUT, font=f_s, anchor="rm")
    im.save(path)
    return path


def klasor(outdir, t0=0.0, t1=None, ad="timecode_gorunum.png"):
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    return ciz(data, spec, os.path.join(outdir, ad), mp3=data.get("mp3"), t0=t0, t1=t1)


if __name__ == "__main__":
    print(klasor(sys.argv[1], *(float(x) for x in sys.argv[2:4])))
