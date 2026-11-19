"""Analizden ışık planı: cue listesi, sequence'lar ve timecode olayları.

Ana cue listesi tek sequence'tır (bölüm, fraz, boşluk, riser, snare roll); aynı ana
düşen cue'lar birleşir. Vuruşa kilitli her katman ayrı bir sequence olur.

Kurallar (ilk sürüm, kullanıcının tarzına göre geliştirilecek):

Bölüm -> ana görünüm (look) sequence'ı
  intro      AMBIENT    düşük yoğunluk, yavaş renk
  groove     GROOVE     orta yoğunluk, ölçüye bağlı hareket
  verse      GROOVE     + vokalde ön ışık
  build-up   BUILD      yoğunluk ve hız artar, snare roll'da strobe hızlanır
  drop       DROP       tam yoğunluk, kick'e flaş, clap'e strobe
  breakdown  BREAKDOWN  yavaş renk geçişi, beam, düşük
  outro      AMBIENT    sönerek biter
Özel cue'lar
  boşluk     BLACKOUT   drop öncesi sessizlikte karartma
  impact     IMPACT_FLASH  bölüm başındaki vuruşta tam flaş (ayrı flaş katmanı)
  riser      RISER      riser boyunca yoğunluk rampası (fade süresi = riser süresi)
Ritim katmanları (vuruşa kilitli; her vuruş bir adım ilerletir veya flaş yapar)
  kick       KICK_PULSE    dimmer flaşı / chase adımı
  snare,clap SNARE_HIT     strobe / renk değişimi
  hat,shaker HAT_SPARKLE   düşük yoğunluklu pırıltı
  openhat    OPENHAT_SWELL kısa parlama
  cymbal     CRASH_FLASH   büyük flaş
  tom        TOM_CHASE     yön değiştiren chase
  bas        BASS_WASH     alt wash nabzı
  synth      LEAD_CHASE    lead notalarıyla chase adımı
Hangi katmanın hangi bölümde açık olduğu da kurala bağlı (ör. breakdown'da
kick katmanı kapalı, drop'ta hepsi açık).
"""
import csv
import json

LOOK = {"intro": "AMBIENT", "groove": "GROOVE", "verse": "GROOVE", "build-up": "BUILD",
        "drop": "DROP", "nakarat": "DROP", "breakdown": "BREAKDOWN", "outro": "AMBIENT"}
LAYER = {"kick": "KICK_PULSE", "snare": "SNARE_HIT", "clap": "SNARE_HIT", "hat": "HAT_SPARKLE",
         "shaker": "HAT_SPARKLE", "openhat": "OPENHAT_SWELL", "cymbal": "CRASH_FLASH",
         "tom": "TOM_CHASE", "bas": "BASS_WASH", "synth": "LEAD_CHASE"}
# Bölüme göre açık katmanlar
ACTIVE = {
    "AMBIENT": {"HAT_SPARKLE"},
    "GROOVE": {"KICK_PULSE", "SNARE_HIT", "HAT_SPARKLE", "BASS_WASH"},
    "BUILD": {"SNARE_HIT", "HAT_SPARKLE", "TOM_CHASE"},
    "DROP": {"KICK_PULSE", "SNARE_HIT", "OPENHAT_SWELL", "CRASH_FLASH", "BASS_WASH", "LEAD_CHASE", "TOM_CHASE"},
    "BREAKDOWN": {"LEAD_CHASE", "HAT_SPARKLE"},
}
LOOK_DESC = {
    "AMBIENT": "düşük yoğunluk, yavaş renk",
    "GROOVE": "orta yoğunluk, ölçüye bağlı hareket",
    "BUILD": "yoğunluk/hız artışı, strobe hızlanır",
    "DROP": "tam yoğunluk, vuruşa kilitli flaş ve strobe",
    "BREAKDOWN": "yavaş renk geçişi, beam, düşük yoğunluk",
}
MIN_STRENGTH = {"HAT_SPARKLE": 0.15, "LEAD_CHASE": 0.25, "BASS_WASH": 0.25}


def timecode(t, fps=30):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = int(t % 60)
    f = int(round((t - int(t)) * fps))
    if f >= fps:
        f = fps - 1
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def build_plan(an):
    """an: analiz sonucu dict (sections, transitions, events, rhythm, bars)."""
    cues = []
    secs = an["bolumler"]
    trans = an["gecisler"]
    fps = 30

    def add(t, label, look, kind, fade=0.0, note=""):
        cues.append({"zaman": round(t, 3), "tc": timecode(t, fps), "ad": label, "sequence": look,
                     "tur": kind, "fade": round(fade, 2), "not": note})

    for s in secs:
        look = LOOK.get(s["label"], "GROOVE")
        note = LOOK_DESC.get(look, "")
        if s.get("nakarat"):
            note += "; nakarat (vokal) - ön ışık açık"
        add(s["start"], f"{s['ad']} (ölçü {s['ilk_olcu']})", look, "bolum",
            fade=0.0 if look in ("DROP", "BUILD") else 2.0, note=note)
        # 8 ölçülük fraz işaretleri (bölüm içinde varyasyon cue'su)
        if s["bars"] > 8:
            bars = an["olculer"][s["start_bar"]:s["end_bar"]]
            for k in range(8, s["bars"], 8):
                add(bars[k]["start"], f"{s['ad']} fraz {k//8+1} (ölçü {bars[k]['bar']})", look, "fraz",
                    note="varyasyon: renk/pozisyon değişimi")
    impacts = []
    for tr in trans:
        if tr["tur"] == "bosluk":
            add(tr["baslangic"], "Boşluk - karartma", "BLACKOUT", "ozel", note=f"{tr['bitis']-tr['baslangic']:.2f} sn")
        elif tr["tur"] == "impact":
            impacts.append(tr["baslangic"])  # ana listeye değil, IMPACT flaş katmanına gider
        elif tr["tur"] == "riser":
            add(tr["baslangic"], "Riser başı - yoğunluk rampası", "RISER", "ozel",
                fade=tr["bitis"] - tr["baslangic"], note=f"{tr['bitis']-tr['baslangic']:.1f} sn rampa")
        elif tr["tur"] == "snare_roll":
            add(tr["baslangic"], "Snare roll - strobe hızlanır", "BUILD", "ozel")
        elif tr["tur"] == "downlifter":
            add(tr["baslangic"], "Downlifter - yoğunluk düşer", "BREAKDOWN", "ozel",
                fade=tr["bitis"] - tr["baslangic"])
    cues.sort(key=lambda c: (c["zaman"], c["tur"] != "bolum"))
    # Aynı ana (<= 60 ms) düşen cue'lar tek cue olur: bölüm cue'su kalır, diğerinin notu/fade'i eklenir
    merged = []
    for c in cues:
        if merged and c["zaman"] - merged[-1]["zaman"] <= 0.06:
            m = merged[-1]
            m["not"] = "; ".join(x for x in (m["not"], c["ad"]) if x)
            m["fade"] = max(m["fade"], c["fade"]) if c["sequence"] == "RISER" else m["fade"]
            continue
        merged.append(c)
    cues = merged
    for i, c in enumerate(cues):
        c["cue"] = i + 1

    # Ritim katmanları: bölümüne göre açık olan vuruşlar timecode olayına dönüşür
    def section_of(t):
        for s in secs:
            if s["start"] - 0.03 <= t < s["end"] - 0.03:
                return s
        return secs[-1] if t >= secs[-1]["start"] else secs[0]

    tc_events = []
    for t, c, st, _src in an["olaylar"]:
        layer = LAYER.get(c)
        if not layer:
            continue
        s = section_of(t)
        look = LOOK.get(s["label"], "GROOVE")
        if layer not in ACTIVE.get(look, set()):
            continue
        if st < MIN_STRENGTH.get(layer, 0.08):
            continue
        tc_events.append({"zaman": round(t, 3), "tc": timecode(t, fps), "katman": layer, "kaynak": c,
                          "guc": round(st, 2), "bolum": s["ad"]})
    for t in impacts:
        tc_events.append({"zaman": round(t, 3), "tc": timecode(t, fps), "katman": "IMPACT_FLASH",
                          "kaynak": "impact", "guc": 1.0, "bolum": section_of(t)["ad"]})
    tc_events.sort(key=lambda e: e["zaman"])

    # Sequence tanımları: her bölüm için döngü uzunluğu ve adım deseni
    seqs = []
    for s in secs:
        look = LOOK.get(s["label"], "GROOVE")
        seqs.append({
            "bolum": s["ad"], "look": look, "aciklama": LOOK_DESC.get(look, ""),
            "olcu": f"{s['ilk_olcu']}-{s['son_olcu']}", "dongu_olcu": s.get("dongu_olcu"),
            "aktif_katmanlar": sorted(ACTIVE.get(look, set())),
            "desen": s.get("desen", []),
            "fill_olculeri": s.get("fill_olculeri", []),
        })
    return {"cue_listesi": cues, "sequenceler": seqs, "timecode_olaylari": tc_events, "fps": fps}


def write_outputs(plan, outdir):
    import os
    with open(os.path.join(outdir, "cue_listesi.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["cue", "timecode", "saniye", "ad", "sequence", "tur", "fade_sn", "not"])
        for c in plan["cue_listesi"]:
            w.writerow([c["cue"], c["tc"], c["zaman"], c["ad"], c["sequence"], c["tur"], c["fade"], c["not"]])
    with open(os.path.join(outdir, "timecode_olaylari.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["timecode", "saniye", "katman", "kaynak", "guc", "bolum"])
        for e in plan["timecode_olaylari"]:
            w.writerow([e["tc"], e["zaman"], e["katman"], e["kaynak"], e["guc"], e["bolum"]])
    with open(os.path.join(outdir, "isik_plani.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
