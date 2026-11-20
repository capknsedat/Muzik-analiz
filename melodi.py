"""Riff / melodi / döngü bulucu: kanal başına notalardan (Basic Pitch) tekrar eden kalıplar.

Her ölçü 16'lık ızgarada 12 nota sınıfı x 16 adım bir desen olur (hangi adımda hangi nota başladı).
1, 2 ve 4 ölçülük pencereler birbiriyle karşılaştırılır (±1 adım tolerans, Jaccard benzerliği);
birbirine benzeyen pencereler aynı riff sayılır. Kapsamı en iyi açıklayan pencere uzunluğu seçilir.
Çıktı: "Bas riff A: 2 ölçü, 12 tekrar, D-F-A-C" gibi; haritada her riff ayrı satır.
"""
import numpy as np

NOTA = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
ADIM = 16


def _desenler(notes, bars, guc_min=0.25):
    starts = np.array([b["start"] for b in bars])
    ends = np.array([b["end"] for b in bars])
    D = np.zeros((len(bars), 12, ADIM), bool)
    ilk = {}
    for a, b, n, g in notes:
        if g < guc_min:
            continue
        i = int(np.searchsorted(starts, a, side="right") - 1)
        if i < 0 or i >= len(bars):
            continue
        step = int((a - starts[i]) / max(1e-6, ends[i] - starts[i]) * ADIM)
        if 0 <= step < ADIM:
            D[i, n % 12, step] = True
            ilk.setdefault(i, []).append((step, n))
    return D, ilk


def _benzer(A, B):
    """±1 adım toleranslı Jaccard."""
    if not A.any() and not B.any():
        return 0.0
    Ad = A | np.roll(A, 1, -1) | np.roll(A, -1, -1)
    Bd = B | np.roll(B, 1, -1) | np.roll(B, -1, -1)
    hit = (A & Bd).sum() + (B & Ad).sum()
    return hit / (A.sum() + B.sum() + 1e-9)


def riffler(notes, bars, ad, esik=0.6, min_tekrar=3, min_nota=3):
    """Dönüş: [{"ad", "harf", "uzunluk", "tekrar", "araliklar": [(ilk_ölçü_idx, son_ölçü_idx)], "notalar"}]"""
    if not notes or len(bars) < 4:
        return []
    D, ilk = _desenler(notes, bars)
    n = len(bars)
    best = None
    for L in (4, 2, 1):
        wins = [(i, D[i:i + L]) for i in range(0, n - L + 1, L) if D[i:i + L].sum() >= min_nota]
        groups = []
        for i, W in wins:
            for g in groups:
                if _benzer(W, g["W"]) >= esik:
                    g["i"].append(i)
                    break
            else:
                groups.append({"W": W, "i": [i]})
        groups = [g for g in groups if len(g["i"]) >= min_tekrar]
        cover = sum(len(g["i"]) * L for g in groups)
        # uzun riff tercih: kapsam %85'ine kadar yakınsa uzun olan kalır
        if best is None or cover > best[0] * 1.18:
            best = (cover, L, groups)
    cover, L, groups = best
    groups.sort(key=lambda g: -len(g["i"]))
    # A'nın arkasından hep B geliyorsa (A B A B ...) ikisi tek bir 2L'lik riff: "A" + "B" birleşir
    birlesik = []
    kul = set()
    for x, ga in enumerate(groups):
        if x in kul:
            continue
        for y, gb in enumerate(groups):
            if y == x or y in kul:
                continue
            pair = [i for i in ga["i"] if i + L in gb["i"]]
            if len(pair) >= min_tekrar and len(pair) >= 0.7 * min(len(ga["i"]), len(gb["i"])):
                birlesik.append({"i": pair, "L": 2 * L})
                kul |= {x, y}
                break
        else:
            birlesik.append({"i": ga["i"], "L": L})
            kul.add(x)
    groups = sorted(birlesik, key=lambda g: -len(g["i"]) * g["L"])
    out = []
    for k, g in enumerate(groups[:4]):
        i0 = g["i"][0]
        L = g["L"]
        seq = []
        for j in range(i0, i0 + L):
            seq += [NOTA[nn % 12] for _, nn in sorted(ilk.get(j, []))]
        uniq = []
        for x in seq:
            if not uniq or uniq[-1] != x:
                uniq.append(x)
        out.append({"ad": ad, "harf": chr(65 + k), "uzunluk": L, "tekrar": len(g["i"]),
                    "araliklar": [(i, i + L - 1) for i in g["i"]], "notalar": "-".join(uniq[:12])})
    return out


def hepsi(notalar, bars):
    adlar = {"lead": "Vokal melodi", "bass": "Bas riff", "guitar": "Gitar riff", "piano": "Piyano riff",
             "other6": "Synth riff", "other": "Synth riff", "m53_synth": "Synth riff", "m53_strings": "Strings melodi",
             "m53_brass": "Brass melodi", "m53_keys": "Klavye riff", "m53_electric-guitar": "Gitar riff"}
    if any(k.startswith("m53_") for k in notalar):  # 53 stem varsa kaba 6 stem notaları atlanır
        notalar = {k: v for k, v in notalar.items() if k not in ("other6", "guitar", "piano")}
    res = []
    for k, ns in notalar.items():
        for rf in riffler(ns, bars, adlar.get(k, k)):
            rf["kaynak"] = k
            res.append(rf)
    return res
