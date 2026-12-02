"""Akıllı öneri: şarkının analizine ve rig'e bakıp grup grup karışık phaser (dimmer + pozisyon + renk) önerir.

Okur: bölümler, ölçü başları, ölçü enerjisi (1-10), şeritler (BUILD, BREAKDOWN, BLACKOUT, IMPACT, VOKAL, kick),
      grupların rolü / ailesi / yetenekleri.
Verir: [{bas, bit, bolum, grup, tip, katmanlar, neden}]
  tip "ana"   : 8 ölçülük cümle boyunca çalan efekt (grup başına dimmer + varsa pozisyon + renk)
  tip "vurgu" : kısa vuruş (drop başı flaş, impact, karartma)
Aynı tohum aynı sonucu verir. Bir önceki cümlenin seçimi tekrar edilmez (A/B değişim).
"""
import random

import efekt

CUMLE = 8  # ölçü

# enerji -> phaser hızı (vuruş başına döngü)
def hiz(e):
    return 8 if e <= 3 else 4 if e <= 5 else 2 if e <= 7 else 1 if e <= 9 else 0.5


DIMMER = {
    "intro": ["dalga", "nefes", "kuyruk"],
    "verse": ["dalga", "chase", "parilti", "nefes"],
    "groove": ["nabiz", "chase", "cift_vurus", "parilti"],
    "build-up": ["chase", "rampa_yukari", "dolma", "bounce"],
    "drop": ["flas", "havai", "chase", "bounce", "dolup_bosalma", "cift_vurus"],
    "nakarat": ["havai", "nabiz", "chase", "vu"],
    "breakdown": ["nefes", "dalga", "kuyruk"],
    "outro": ["dalga", "nefes", "rampa_asagi"],
}
STROBE = {"drop": ["strobe_patlama", "flas"], "nakarat": ["flas", "cift_vurus"], "build-up": ["flas"]}
POZ = {
    "intro": ["yay", "sekiz", "daire"],
    "verse": ["sekiz", "daire", "yay", "dalga"],
    "groove": ["dalga", "pan", "sekiz"],
    "build-up": ["tilt", "fan", "pan"],
    "drop": ["fan", "dalga", "step_flyout", "daire", "kare"],
    "nakarat": ["daire", "fan", "dalga", "sekiz"],
    "breakdown": ["daire", "yay", "sekiz"],
    "outro": ["yay", "daire"],
}
RENK = {
    "intro": [("mavi", "camgobegi"), ("mor", "mavi")],
    "verse": [("kirmizi", "turuncu"), ("magenta", "mor"), ("mavi", "camgobegi")],
    "groove": [("magenta", "turuncu"), ("yesil", "camgobegi")],
    "build-up": [("beyaz", "camgobegi"), ("beyaz", "amber")],
    "drop": [("beyaz", "kirmizi"), ("magenta", "camgobegi"), ("kirmizi", "turuncu")],
    "nakarat": [("magenta", "camgobegi"), ("turuncu", "kirmizi")],
    "breakdown": [("amber", "kirmizi"), ("mavi", "mor")],
    "outro": [("mavi", "mor"), ("amber", "turuncu")],
}
POZ_ROL = ("spot", "beam", "hareketli")
POZ_AILE = ("kafa_pantilt", "kafa_tilt", "kafa_tilt_zoom", "strike")


def _ozellik(g):
    s = " ".join(list(g.get("ozellik") or []) + list(g.get("yetenek") or [])).lower()
    return {"pan": "pan" in s, "tilt": "tilt" in s,
            "renk": any(x in s for x in ("rgb", "color", "colorrgb", "coloradd")),
            "dimmer": "dimmer" in s or not s}


def _poz_var(g):
    o = _ozellik(g)
    aile = (g.get("cihaz") or {}).get("aile", "")
    return (o["pan"] or o["tilt"]) and (g.get("rol") in POZ_ROL or aile in POZ_AILE or g.get("rol") == "efekt")


def _serit(data, ad):
    ad = ad.upper()
    out = []
    for s in data.get("seritler") or []:
        if str(s.get("ad", "")).upper().startswith(ad) and s.get("acik", True) is not False:
            out += [(float(o["bas"]), float(o["bit"])) for o in s.get("olaylar") or []]
    return sorted(out)


def _ortusme(araliklar, a, b):
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in araliklar) / max(1e-6, b - a)


def _olculer(data):
    ob = [float(x) for x in data.get("olcu_baslari") or []]
    sure = float(data.get("sure") or 0)
    bpm = float(data.get("bpm") or 120)
    bar = 240.0 / bpm
    if len(ob) < 2:
        ob = [i * bar for i in range(int(sure / bar) + 1)]
    while sure and ob[-1] + bar < sure:  # analiz son ölçüleri vermediyse uzat
        ob.append(ob[-1] + bar)
    return ob, bar


def cumleler(data):
    """Bölümleri 8 ölçülük cümlelere böler: [{bas, bit, bolum, anahtar, i, n, enerji}]."""
    ob, bar = _olculer(data)
    en = data.get("enerji") or []
    sure = float(data.get("sure") or (ob[-1] + bar))
    out = []
    for b in data.get("bolumler") or []:
        bas, bit = float(b["bas"]), float(b["bit"])
        ad = f'{b.get("etiket", "")} {b.get("ad", "")}'.replace("buildup", "build-up")
        anahtar = efekt._bolum_anahtar(ad)
        idx = [i for i, t in enumerate(ob) if bas - bar * .25 <= t < bit - bar * .25] or [0]
        parca = [idx[j:j + CUMLE] for j in range(0, len(idx), CUMLE)]
        if len(parca) > 1 and len(parca[-1]) < CUMLE // 2:  # kısa artığı öncekine kat
            parca[-2] += parca.pop()
        for j, p in enumerate(parca):
            c_bas = bas if j == 0 else ob[p[0]]
            c_bit = bit if j == len(parca) - 1 else ob[p[-1] + 1] if p[-1] + 1 < len(ob) else bit
            es = [en[i] for i in p if i < len(en)]
            e = round(sum(es) / len(es)) if es else int(b.get("enerji") or 5)
            out.append({"bas": round(c_bas, 3), "bit": round(min(c_bit, sure), 3), "bolum": b.get("ad") or anahtar,
                        "anahtar": anahtar, "i": j, "n": len(parca), "enerji": max(1, min(10, e))})
    return out


def _sec(rng, havuz, onceki):
    aday = [x for x in havuz if x != onceki] or havuz
    return rng.choice(aday)


def _grup_katmanlar(g, c, rng, onceki, kick, vokal):
    """Bir grup + bir cümle için karışık phaser katmanları."""
    gad = str(g.get("ad") or g.get("no"))
    gi = efekt._grid_bilgi(g)
    rol = g.get("rol") or "wash"
    a, e = c["anahtar"], c["enerji"]
    v = hiz(e)
    if a == "build-up":  # cümle cümle hızlanır: 2 -> 1 -> ½ -> ¼
        v = max(0.25, 2 / 2 ** c["i"])
    if vokal > .5 and a not in ("drop", "build-up"):
        v = min(16, v * 2)  # vokal varken sakin
    coklu = gi["adet"] > 1
    yay = ("sag", "dis") if c["i"] % 2 == 0 else ("merkez", "sol")
    neden = [f"enerji {e}", f"hız {v:g} vuruş"]
    kat = []
    o = onceki.get(gad, {})
    secim = {}

    if rol in ("strobe", "blinder"):
        if a not in STROBE and a != "drop":
            return [], secim, []
        s = _sec(rng, STROBE.get(a, ["flas"]), o.get("dim"))
        kat.append({"tur": "dimmer", "sekil": s, "yog": 100, "alt": 0, "vurus": max(.5, v), "faz": 0})
        secim["dim"] = s
        return kat, secim, neden + [f"{rol}: yalnız {a}"]

    dh = DIMMER.get(a, DIMMER["verse"])
    if kick > 1.5 and a in ("drop", "groove", "nakarat") and rol == "wash":
        dh = ["nabiz", "cift_vurus"] + dh[:1]
        neden.append("kick yoğun")
    s = _sec(rng, dh, o.get("dim"))
    secim["dim"] = s
    alt = 0 if e >= 8 else 10 if e >= 5 else 20
    d = {"tur": "dimmer", "sekil": s, "yog": 100 if e >= 6 else 60 + e * 5, "alt": alt, "vurus": v,
         "faz": 360 if coklu else 0, "yayilim": yay[0], "eksen": gi["eksen"]}
    if coklu and e >= 8 and gi["adet"] >= 4:
        d["wings"] = 2  # yüksek enerjide ortadan / dışa ayna
        d["yayilim"] = "dis"
    if coklu and s in ("parilti",):
        d["yayilim"] = "rastgele"
    kat.append(d)

    if _poz_var(g):
        p = _sec(rng, POZ.get(a, POZ["verse"]), o.get("poz"))
        secim["poz"] = p
        pv = v * 2 if a in ("breakdown", "intro", "outro", "verse") else v
        if a == "build-up":
            pv = v
        boyut = int(10 + e * 4) if a != "breakdown" else 15
        pk = {"tur": "pozisyon", "sekil": p, "boyut": min(60, boyut), "vurus": min(32, max(.5, pv)),
              "faz": (180 if p == "fan" else 360) if coklu else 0, "yayilim": yay[1] if coklu else "hepsi",
              "eksen": gi["eksen"]}
        if p == "fan":
            pk["yon"] = "ayna"
        if coklu and e >= 7 and gi["adet"] >= 4 and p != "fan":
            pk["groups"] = 2  # tek / çift ayrı faz
        if (g.get("cihaz") or {}).get("aile") in ("kafa_tilt", "kafa_tilt_zoom", "strike") and p not in ("tilt", "step_flyout"):
            pk["sekil"] = "tilt"  # yalnız tilt'li cihaz
            secim["poz"] = "tilt"
        kat.append(pk)
        neden.append("pozisyon: pan/tilt var")

    if _ozellik(g)["renk"] and rol != "efekt":
        r = _sec(rng, RENK.get(a, RENK["verse"]), o.get("renk"))
        secim["renk"] = r
        kat.append({"tur": "renk", "sekil": "iki_renk", "renk1": r[0], "renk2": r[1],
                    "vurus": min(32, v * 4), "faz": 180 if coklu else 0, "yayilim": "sag"})
    return kat, secim, neden


def akilli_oner(data, gruplar, tohum=1):
    """Analiz + gruplar -> öneri blokları (zamana göre sıralı)."""
    rng = random.Random(tohum)
    gruplar = [g for g in gruplar or [] if g.get("rol") != "diger" or len(gruplar) == 1]
    if not gruplar:
        return []
    ob, bar = _olculer(data)
    kick = _serit(data, "KICK")
    vok = _serit(data, "VOKAL")
    out = []
    onceki = {}
    for c in cumleler(data):
        kd = sum(1 for x, _ in kick if c["bas"] <= x < c["bit"]) / max(1, (c["bit"] - c["bas"]) / bar) / 4  # vuruş başına kick
        vo = _ortusme(vok, c["bas"], c["bit"])
        for g in gruplar:
            kat, secim, neden = _grup_katmanlar(g, c, rng, onceki, kd * 4, vo)
            if not kat:
                continue
            gad = str(g.get("ad") or g.get("no"))
            onceki[gad] = secim
            for k in kat:
                k["grup"] = gad
            out.append({"bas": c["bas"], "bit": c["bit"], "bolum": c["bolum"], "grup": gad, "tip": "ana",
                        "katmanlar": kat, "neden": ", ".join([c["anahtar"], f'cümle {c["i"] + 1}/{c["n"]}'] + neden)})
        if c["anahtar"] == "drop" and c["i"] == 0:  # drop'un ilk vuruşu: herkes flaş
            for g in gruplar:
                gad = str(g.get("ad") or g.get("no"))
                out.append({"bas": c["bas"], "bit": round(c["bas"] + bar / 2, 3), "bolum": c["bolum"], "grup": gad,
                            "tip": "vurgu", "katmanlar": [{"tur": "dimmer", "sekil": "strobe_patlama", "yog": 100,
                                                           "alt": 0, "vurus": .25, "faz": 0, "grup": gad}],
                            "neden": "drop başı vurgu"})
    vurgu_g = [g for g in gruplar if g.get("rol") in ("strobe", "blinder")] or gruplar
    for x, y in _serit(data, "IMPACT"):
        if any(o["tip"] == "vurgu" and abs(o["bas"] - x) < bar / 2 for o in out):
            continue
        for g in vurgu_g:
            gad = str(g.get("ad") or g.get("no"))
            out.append({"bas": round(x, 3), "bit": round(max(y, x + bar / 4), 3), "bolum": "", "grup": gad,
                        "tip": "vurgu", "katmanlar": [{"tur": "dimmer", "sekil": "flas", "yog": 100, "alt": 0,
                                                       "vurus": .5, "faz": 0, "grup": gad}], "neden": "impact"})
    for x, y in _serit(data, "BLACKOUT"):
        for g in gruplar:
            gad = str(g.get("ad") or g.get("no"))
            out.append({"bas": round(x, 3), "bit": round(y, 3), "bolum": "", "grup": gad, "tip": "vurgu",
                        "katmanlar": [{"tur": "dimmer", "sekil": "sabit", "yog": 0, "grup": gad}],
                        "neden": "drop öncesi karartma"})
    out.sort(key=lambda o: (o["bas"], o["tip"] != "ana", o["grup"]))
    return out
