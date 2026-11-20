"""Test şarkısının cevap anahtarı ile exe'nin çıktısını karşılaştırır.

    python ornek_karsilastir.py <anahtar.json> <çıktı klasörü> [...]
Çıktı: Markdown tablo (stdout).
"""
import json
import os
import sys

import numpy as np


def f1(gercek, bulunan, tol=0.05):
    g = sorted(gercek)
    b = sorted(bulunan)
    used = set()
    tp = 0
    for t in g:
        j = int(np.searchsorted(b, t - tol))
        while j < len(b) and b[j] <= t + tol:
            if j not in used:
                used.add(j)
                tp += 1
                break
            j += 1
    p = tp / len(b) if b else 0.0
    r = tp / len(g) if g else 0.0
    return (2 * p * r / (p + r) if p + r else 0.0), p, r


def degerlendir(anahtar_yol, outdir):
    A = json.load(open(anahtar_yol, encoding="utf-8"))
    S = json.load(open(os.path.join(outdir, "sonuc.json"), encoding="utf-8"))
    D = json.load(open(os.path.join(outdir, "seritler.json"), encoding="utf-8"))
    res = {"ad": A["ad"]}
    bpm = S["ritim"]["bpm"]
    res["bpm"] = (A["bpm"], bpm, abs(bpm - A["bpm"]) / A["bpm"] < 0.02)
    # ölçü başı fazı: bulunan ölçü başları gerçek ızgaraya ne kadar yakın?
    bar = A["olcu_suresi"]
    ob = np.array(S["ritim"].get("olcu_baslari") or D.get("olcu_baslari") or [])
    if len(ob):
        faz = ((ob - A["offset"]) / bar) % 1
        faz = np.minimum(faz, 1 - faz) * bar
        res["olcu_basi"] = float(np.median(faz))
    # bölümler: sınırlar (±yarım ölçü) ve etiketler (gerçek bölümün ortasında)
    gs = [b["bas"] for b in A["bolumler"]][1:]
    bs = [b["start"] for b in S["bolumler"]][1:]
    sf1, sp, sr = f1(gs, bs, tol=bar * 0.5)
    res["bolum_sinir"] = (sf1, len(gs) + 1, len(bs) + 1)
    esles = 0
    adlar = []
    for g in A["bolumler"]:
        m = (g["bas"] + g["bit"]) / 2
        b = next((x for x in S["bolumler"] if x["start"] <= m < x["end"]), None)
        lab = b["label"] if b else "-"
        ok = lab == g["etiket"] or {lab, g["etiket"]} <= {"drop", "nakarat"} or {lab, g["etiket"]} <= {"verse", "groove"}
        esles += ok
        adlar.append(f"{g['etiket']}→{lab}{'' if ok else ' ✗'}")
    res["bolum_etiket"] = (esles, len(A["bolumler"]), adlar)
    # vuruşlar
    ol = S.get("olaylar") or []
    bul = {}
    for e in ol:
        bul.setdefault(e["sinif"], []).append(e["t"])
    vr = {}
    for c, ts in A["vuruslar"].items():
        if c == "crash":
            continue
        aday = bul.get(c, [])
        if c in ("snare", "clap"):  # snare ve clap aynı kanalda ayrılıyor; birleşik de bak
            aday = bul.get("snare", []) + bul.get("clap", [])
        if c in ("hat", "openhat"):
            aday = bul.get("hat", []) + bul.get("openhat", [])
        vr[c] = f1(ts, aday) + (len(ts), len(aday))
    res["vurus"] = vr
    # riffler
    ad = D.get("adaylar") or []
    starts = D["olcu_baslari"]
    rf = []
    for g in A["riffler"]:
        g0, g1 = A["offset"] + (g["ilk_olcu"] - 1) * bar, A["offset"] + g["son_olcu"] * bar
        en_iyi = None
        for c in ad:
            if c.get("sakin"):
                continue
            k = (c.get("kaynak") or "")
            uyum = {"bass": ("bass",), "piano": ("piano", "other6"), "other": ("other6", "other", "guitar", "piano"),
                    "lead": ("lead", "vocals"), "_kick": ("_kick",)}.get(g["kaynak"], (g["kaynak"],))
            if not any(k == u or k.endswith(u) for u in uyum):
                continue
            ort = sum(max(0, min(b, g1) - max(a, g0)) for a, b in c["araliklar"])
            kap = ort / max(1e-6, g1 - g0)
            if en_iyi is None or kap > en_iyi[1]:
                en_iyi = (c["ad"], kap, c["uzunluk"])
        rf.append((g["ad"], g["uzunluk"], en_iyi))
    res["riff"] = rf
    # enstrümanlar
    en = (S.get("derin") or {}).get("enstrumanlar") or {}
    res["enstruman_bulunan"] = {k: [x["ad"] for x in v] for k, v in en.items()}
    res["enstruman_gercek"] = sorted(A["enstrumanlar"])
    res["stemler"] = (S.get("derin") or {}).get("stemler")
    return res


def md(rs):
    L = ["| Şarkı | BPM (gerçek / bulunan) | Ölçü başı sapması | Bölüm sınırı F1 | Bölüm adı | Kick F1 | Snare/Clap F1 | Hat F1 |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rs:
        v = r["vurus"]
        sc = max([v[c][0] for c in ("snare", "clap") if c in v] or [0])
        L.append(f"| {r['ad']} | {r['bpm'][0]} / {r['bpm'][1]} {'✓' if r['bpm'][2] else '✗'} | "
                 f"{r.get('olcu_basi', 0) * 1000:.0f} ms | {r['bolum_sinir'][0]:.2f} ({r['bolum_sinir'][1]} gerçek, {r['bolum_sinir'][2]} bulunan) | "
                 f"{r['bolum_etiket'][0]}/{r['bolum_etiket'][1]} | {v.get('kick', (0,))[0]:.2f} | {sc:.2f} | {v.get('hat', (0,))[0]:.2f} |")
    for r in rs:
        L += ["", f"### {r['ad']}", "Bölümler: " + ", ".join(r["bolum_etiket"][2])]
        L.append("Vuruşlar: " + ", ".join(f"{c} F1 {x[0]:.2f} (gerçek {x[3]}, bulunan {x[4]})" for c, x in r["vurus"].items()))
        L.append("Riffler:")
        for g, u, b in r["riff"]:
            L.append(f"  - {g} ({u} ölçü): " + (f"bulundu → {b[0]} ({b[2]} ölçü), kapsama %{b[1] * 100:.0f}" if b and b[1] > 0.3
                                               else "BULUNAMADI" if not b else f"zayıf → {b[0]} kapsama %{b[1] * 100:.0f}"))
        L.append("Enstrümanlar (gerçek): " + ", ".join(r["enstruman_gercek"]))
        L.append("Enstrümanlar (tanınan, kanal: ad): " + "; ".join(f"{k}: {', '.join(v) or '-'}" for k, v in r["enstruman_bulunan"].items()))
    return "\n".join(L)


if __name__ == "__main__":
    args = sys.argv[1:]
    rs = [degerlendir(args[i], args[i + 1]) for i in range(0, len(args), 2)]
    print(md(rs))
