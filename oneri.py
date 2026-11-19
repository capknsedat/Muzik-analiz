"""Analizde bulunan her öğe için efekt önerisi (ışık tasarımı kuralları; kullanıcı onaylar/değiştirir).

Efekt = (ad, cue sayısı, ne yapar). Seçimler video izleyerek değil, sahne ışık tasarımı pratiğine göre
yazıldı: kick/clap vuruşa kilitli kısa flaş (bump), bas uzun wash, vokal solo ön ışık (duş), build-up
yoğunluk rampası, drop öncesi karartma, drop'ta tam flaş."""

EFEKT = {
    "BUMP": ("Bump (kısa flaş)", 2, "vuruşta dimmer tam, hızla sönüm"),
    "STROBE": ("Strobe", 2, "açık/kapalı; hız build-up'ta artar"),
    "BLINDER": ("Blinder vuruşu", 2, "seyirci ışığı, crash/impact için"),
    "WASH_PULSE": ("Wash nabzı", 3, "bas notasıyla yavaş renkli wash"),
    "DUS": ("Duş ışığı", 3, "tepe spot/duş, açılış-tutuş-kapanış"),
    "RAMPA": ("Yoğunluk rampası", 3, "riser/build-up boyunca dimmer ve hız artar"),
    "KARARTMA": ("Karartma", 2, "boşlukta tam karanlık, dönüşte patlama"),
    "CHASE": ("Chase", 4, "lead/melodi notalarıyla adım ilerler"),
    "RENK": ("Yavaş renk geçişi", 3, "ambient/breakdown için"),
    "FLAS_DROP": ("Drop flaşı", 3, "drop'un ilk vuruşunda tam flaş + strobe"),
}
SEC_EF = {"intro": "RENK", "outro": "RENK", "breakdown": "RENK", "groove": "WASH_PULSE", "verse": "WASH_PULSE",
          "build-up": "RAMPA", "drop": "FLAS_DROP", "nakarat": "FLAS_DROP"}
HIT_EF = {"Kick": "BUMP", "Snare": "BUMP", "Clap": "BUMP", "Hi-hat": None, "Acik hat": "BLINDER",
          "Shaker": None, "Crash": "BLINDER", "Tom": "CHASE"}
FX_EF = {"Riser": "RAMPA", "Impact": "BLINDER", "Bosluk": "KARARTMA", "Snare roll": "STROBE"}


def oneriler(an, rows=None):
    out = []
    for s in an["bolumler"]:
        ef = SEC_EF.get(s["label"])
        if ef:
            out.append({"oge": f"Bölüm: {s['ad']}", "zaman": (round(s["start"], 1), round(s["end"], 1)), "efekt": ef})
    for grup, title, _c, spans, hits in rows or []:
        if grup == "Davul" and HIT_EF.get(title) and hits:
            out.append({"oge": f"{title} ({len(hits)} vuruş)", "zaman": None, "efekt": HIT_EF[title]})
        elif grup == "Efekt":
            ef = FX_EF.get(title)
            if ef and spans:
                for t0, t1, *_ in spans:
                    out.append({"oge": title, "zaman": (round(float(t0), 1), round(float(t1), 1)), "efekt": ef})
        elif grup == "Enstrüman" and spans:
            ef = {"Vokal": "DUS", "Bas": "WASH_PULSE", "Synth / Lead": "CHASE"}.get(title)
            if ef:
                for t0, t1, *_ in spans:
                    if t1 - t0 >= 4:
                        out.append({"oge": f"{title} bölgesi", "zaman": (round(float(t0), 1), round(float(t1), 1)),
                                    "efekt": ef})
    return out


def yaz(oner, yol):
    with open(yol, "w", encoding="utf-8") as f:
        f.write("Önerilen efektler (onaylamak ya da değiştirmek için)\n\n")
        for o in oner:
            ad, n, ne = EFEKT[o["efekt"]]
            z = f"{o['zaman'][0]}-{o['zaman'][1]} sn" if o["zaman"] else "tüm şarkı"
            f.write(f"- {o['oge']} [{z}] -> {ad}, {n} cue: {ne}\n")
