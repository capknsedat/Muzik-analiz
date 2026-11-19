"""Tür / tarz tahmini: BPM + davul kalıbı + enstrüman varlığına dayalı kurallar.

Bu bir sınıflandırma modeli değil; nedenleriyle birlikte en olası 3 adayı verir.
"""
import numpy as np


def rhythm_features(an):
    bars = an["olculer"]
    secs = [s for s in an["bolumler"] if s["has_kick"]] or an["bolumler"]
    idx = [i for s in secs for i in range(s["start_bar"], s["end_bar"])]
    B = [bars[i] for i in idx] or bars

    def share(classes, steps):
        tot = hit = 0
        for b in B:
            for c in classes:
                ci = ["kick", "snare", "clap", "hat", "openhat", "shaker", "cymbal", "tom"].index(c)
                row = b["pattern"][ci] > 0
                tot += row.sum()
                hit += row[list(steps)].sum()
        return hit / tot if tot else 0.0

    n = max(1, len(B))
    kick_q = np.mean([(b["pattern"][0][[0, 4, 8, 12]] > 0).mean() for b in B]) if B else 0
    f = {
        "bpm": an["ritim"]["bpm"],
        "four_floor": float(kick_q),
        "kick_bar": sum(b["kick"] for b in B) / n,
        "backbeat": share(["snare", "clap"], [4, 12]),
        "halftime": share(["snare", "clap"], [8]),
        "offbeat_hat": share(["hat", "openhat"], [2, 6, 10, 14]),
        "hat_bar": sum(b["hat"] + b["shaker"] for b in B) / n,
        "perc_bar": sum(b["tom"] + b["shaker"] for b in B) / n,
        "vocal": any(s.get("has_vocal") for s in an["bolumler"]),
        "dembow": share(["snare", "clap"], [3, 6, 11, 14]),
    }
    return f


def guess(an):
    f = rhythm_features(an)
    bpm = f["bpm"]
    cands = []

    def add(name, score, why):
        cands.append((score, name, why))

    in_ = lambda lo, hi: lo <= bpm <= hi  # noqa: E731
    ff = f["four_floor"] > 0.75
    if ff and in_(115, 131):
        s = 2 + (f["offbeat_hat"] > 0.3) + (f["backbeat"] > 0.5)
        add("House", s, f"4/4 kick, {bpm:.0f} BPM" + (", off-beat hat" if f["offbeat_hat"] > 0.3 else ""))
        if f["perc_bar"] > 4:
            add("Afro / Tech house", s + 0.5, "4/4 kick, yoğun perküsyon/shaker/tom")
    if ff and in_(124, 150):
        add("Techno", 2 + (f["vocal"] is False) + in_(128, 145) * 0.5, f"4/4 kick, {bpm:.0f} BPM")
    if ff and in_(128, 145):
        add("Trance", 1.5 + (f["offbeat_hat"] > 0.3) * 0.5, f"4/4 kick, {bpm:.0f} BPM")
    if f["halftime"] > 0.4 and (in_(125, 165) or in_(62, 82)):
        add("Trap", 2.5 + (f["hat_bar"] > 10), "snare/clap 3. vuruşta (yarım tempo), sık hi-hat")
        add("Dubstep", 1.5 + in_(136, 150), "yarım tempo snare")
    if in_(160, 182) and f["backbeat"] > 0.4 and not ff:
        add("Drum & Bass", 3, f"{bpm:.0f} BPM, 2-4 snare, kırık kick")
    if not ff and f["backbeat"] > 0.5 and in_(70, 110):
        add("Hip-hop", 2.5, "2-4 snare, 4/4 olmayan kick")
    if f["dembow"] > 0.35 and in_(85, 110):
        add("Reggaeton / Dembow", 3, "dembow snare deseni")
    if not ff and f["backbeat"] > 0.5 and in_(100, 160):
        add("Pop / Rock", 2 if f["vocal"] else 1.5, "2-4 snare, canlı davul kalıbı")
    if not ff and f["backbeat"] < 0.4 and in_(120, 145) and f["kick_bar"] > 1.5:
        add("Breakbeat", 2, "kırık (senkoplu) kick/snare")
    if f["vocal"]:
        cands = [(s + 0.2 if n in ("House", "Pop / Rock") else s, n, w) for s, n, w in cands]
    if not cands:
        add("Belirsiz", 0, "kalıp hiçbir kurala uymadı")
    cands.sort(reverse=True)
    seen, out = set(), []
    for s, n, w in cands:
        if n in seen:
            continue
        seen.add(n)
        out.append({"tur": n, "puan": round(s, 1), "neden": w})
    return {"adaylar": out[:3], "ozellikler": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in f.items()}}
