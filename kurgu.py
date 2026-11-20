"""Işık kurgusu / hikâye: kullanıcının rig'i (fixture grupları) + şarkının bölümleri ve riffleri -> öneri.

Kural tabanlı (internet bağlantısı ya da API anahtarı gerekmez). Kaynak: ışık tasarımcılarının ortak pratiği
(rapor ve PDF'te özet): şarkı bir hikâyedir; intro merak, verse anlatım, build gerilim, drop doruk, breakdown nefes.
Doruk için güç saklanır: sakin bölümde az grup, düşük yoğunluk, yavaş hareket; drop'ta her şey ve kontrast.
Aynı türden iki grup varsa (ör. Beam A / Beam B) biri sakin bölümlere, diğeri doruğa ayrılır: göz yorulmaz,
drop'ta "yeni" bir şey görünür.
"""
import re

TURLER = {  # tür -> (ad, görev)
    "spot": ("Spot", "gobo, key light, yavaş hareket"),
    "beam": ("Beam", "havada ışın, fan, vuruş"),
    "wash": ("Wash", "renk zemini"),
    "ledtup": ("LED tüp / bar", "chase, riff, akış"),
    "pixel": ("Pixel line", "nota nota riff, chase"),
    "panel": ("Panel / matrix", "vuruş, blinder, desen"),
    "strobe": ("Strobe", "snare, impact, build"),
    "blinder": ("Blinder", "seyirciye vuruş, doruk"),
    "efekt": ("Efekt (lazer, duman, pyro)", "yalnız doruk"),
}

VARSAYILAN_RIG = [
    {"ad": "Spot A", "tur": "spot"}, {"ad": "Spot B", "tur": "spot"},
    {"ad": "Beam A", "tur": "beam"}, {"ad": "Beam B", "tur": "beam"},
    {"ad": "Wash A", "tur": "wash"}, {"ad": "Wash B", "tur": "wash"},
    {"ad": "LED tüp", "tur": "ledtup"}, {"ad": "Pixel line", "tur": "pixel"},
    {"ad": "Panel", "tur": "panel"}, {"ad": "Strobe A", "tur": "strobe"}, {"ad": "Strobe B", "tur": "strobe"},
    {"ad": "Efekt", "tur": "efekt"},
]

# Bölüm rolü: (duygu, yoğunluk %, renk, hareket, her tür için ne yapsın; None = kapalı)
ROL = {
    "intro": ("merak, açılış", 35, "soğuk tek renk (mavi / camgöbeği)", "çok yavaş", {
        "wash": "düşük, tek renk", "spot": "sabit gobo, sahneye", "pixel": "yavaş nefes", "ledtup": "yavaş nefes"}),
    "verse": ("anlatım", 55, "bölümün ana rengi, sakin", "yavaş", {
        "wash": "renk zemini", "spot": "vokale key light, yavaş tarama", "ledtup": "bas riffini takip",
        "pixel": "melodi riffini takip", "beam": "kapalı ya da düşük, sabit"}),
    "groove": ("akış", 55, "sıcak, iki renk", "orta", {
        "wash": "renk zemini", "ledtup": "hat döngüsü (phaser)", "pixel": "riff", "beam": "yavaş süpürme",
        "spot": "gobo rotasyonu"}),
    "build-up": ("gerilim, bekleyiş", 70, "doygunluk azalır, beyaza gider", "hızlanan", {
        "pixel": "hızlanan chase (1/4 -> 1/16)", "ledtup": "hızlanan chase", "beam": "yukarı toplanır, tilt",
        "strobe": "son 2 ölçü rampa", "wash": "beyaza doğru", "spot": "iris kapanır, hızlanır",
        "panel": "son ölçüde vuruş vuruş"}),
    "drop": ("patlama, doruk", 100, "doygun ve kontrastlı (kırmızı / beyaz)", "hızlı, büyük", {
        "beam": "fan + kick vuruşu", "strobe": "snare ve impact", "blinder": "ilk vuruşta seyirciye",
        "panel": "kick / snare vuruşu", "pixel": "riff ya da kick", "ledtup": "kick chase",
        "wash": "tam renk", "spot": "büyük hareket", "efekt": "ilk vuruşta"}),
    "nakarat": ("coşku, birlik", 90, "sıcak, geniş", "büyük", {
        "wash": "tam renk", "beam": "geniş hareket", "blinder": "nakarat başında", "spot": "seyirciye tarama",
        "pixel": "melodi riffi", "panel": "vuruş", "strobe": "vurgu"}),
    "breakdown": ("nefes, duygusal", 40, "tek renk, sıcak ya da derin mavi", "çok yavaş", {
        "wash": "düşük, tek renk", "spot": "tek spot vokale / sahneye", "pixel": "yavaş nefes",
        "beam": "kapalı ya da tek ışın"}),
    "outro": ("kapanış", 30, "intronun rengi (ayna)", "yavaşlayan", {
        "wash": "sönerek", "spot": "son görüntü", "pixel": "yavaş nefes"}),
}

# Riff kaynağı -> hangi türler (sırayla tercih)
RIFF_TUR = {
    "kick": ["beam", "panel", "ledtup", "strobe"], "snare": ["strobe", "panel", "blinder"],
    "clap": ["strobe", "panel"], "hat": ["pixel", "ledtup"],
    "bass": ["ledtup", "wash", "pixel"], "lead": ["spot", "panel", "pixel"], "vocals": ["spot", "panel"],
    "guitar": ["ledtup", "pixel", "spot"], "piano": ["pixel", "panel"], "other6": ["pixel", "panel", "ledtup"],
    "other": ["pixel", "panel"],
}


def _base(etiket):
    return re.sub(r"\s*\d+$", "", etiket or "")


def _gruplar(rig, tur):
    return [g["ad"] for g in rig if g.get("tur") == tur]


def kurgu(data, rig=None):
    """Dönüş: {"rig", "bolumler": [{ad, rol, duygu, yogunluk, renk, hareket, gruplar: {grup: görev}}], "hikaye": [str]}"""
    rig = [g for g in (rig or VARSAYILAN_RIG) if g.get("ad") and g.get("tur") in TURLER]
    bs = data.get("bolumler", [])
    mx = max([b.get("enerji", 0) for b in bs] + [1])
    out, hikaye = [], []
    n_drop = sum(1 for b in bs if _base(b["etiket"]) == "drop")
    kac = {}
    for b in bs:
        rol = _base(b["etiket"])
        duygu, yog, renk, hareket, gorev = ROL.get(rol, ROL["verse"])
        gorev = dict(gorev)
        r = b.get("enerji", mx) / mx
        doruk = rol in ("drop", "nakarat") or r >= 0.85
        kac[rol] = kac.get(rol, 0) + 1
        sira = kac[rol]
        not_ = ""
        son = rol == "drop" and sira == n_drop and n_drop >= 2
        if rol == "drop" and not son and sira >= 2:
            # ortadaki drop: ilkinden farklı (ilki strobe + blinder, bu kez büyük hareket), son drop'a güç sakla
            gorev.update({"strobe": "yalnız impact", "beam": "büyük pan/tilt hareketi (ilk drop'tan farklı)",
                          "spot": "büyük hareket, gobo"})
            not_ = f" {sira}. drop: ilkinden farklı (bu kez hareket öne çıkar), en büyüğü son drop'a saklanır."
        elif rol == "drop" and sira == 1 and n_drop >= 2:
            not_ = " İlk drop: strobe + blinder öne çıkar, hareket ikinci drop'a kalır."
        elif not doruk and sira >= 2:
            not_ = f" {sira}. kez geliyor: ilkiyle aynı renk ailesi ama bir katman fazla (göz alışmasın)."
        if not doruk:
            yog = int(round(min(100, yog * (0.75 + 0.25 * r)) / 5) * 5)
        g = {}
        for tur, is_ in gorev.items():
            adlar = _gruplar(rig, tur)
            if not adlar:
                continue
            if son:
                sec, is_ = adlar, is_ + (" (hepsi)" if len(adlar) > 1 else "")
            elif len(adlar) >= 2:
                sec = [adlar[1]] if doruk else [adlar[0]]
                if not doruk and sira >= 2 and tur in ("spot", "wash"):
                    sec = adlar[:2]
            else:
                sec = adlar
            for a in sec:
                g[a] = is_
        out.append({"ad": b["ad"], "rol": rol, "duygu": duygu, "yogunluk": yog, "renk": renk, "hareket": hareket,
                    "gruplar": g, "bas": b["bas"], "bit": b["bit"], "not": not_})
    # hikâye: bölümler arası geçişleri anlat
    for i, k in enumerate(out):
        acik = ", ".join(f"{a}: {v}" for a, v in k["gruplar"].items()) or "seçili grup yok"
        kapali = [x["ad"] for x in rig if x["ad"] not in k["gruplar"]]
        s = (f"{k['ad']} ({k['duygu']}): %{k['yogunluk']}, {k['renk']}, hareket {k['hareket']}. {acik}."
             + k.get("not", "") + (f" Dinlenen: {', '.join(kapali)}." if kapali else ""))
        if k["rol"] == "build-up" and i + 1 < len(out):
            s += " Drop'tan yarım ölçü önce kısa blackout: patlama daha büyük görünür."
        hikaye.append(s)
    return {"rig": rig, "bolumler": out, "hikaye": hikaye}


def riff_grubu(rig, kaynak):
    """Riff / desen kaynağı için önerilen grup adı."""
    rig = rig or VARSAYILAN_RIG
    k = (kaynak or "").lstrip("_").replace("m53_", "")
    for tur in RIFF_TUR.get(k, ["pixel", "panel"]):
        adlar = _gruplar(rig, tur)
        if adlar:
            return adlar[0]
    return ""
