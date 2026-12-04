"""Şeritler: analizden düzenlenebilir ışık zaman çizelgesi (TCHelper / Reaper mantığı).

Her şerit = bir sequence = timecode'da bir track. Her olayın türü şeridin türünden gelir:
  go     nokta olay  -> Goto Cue N        (ana cue listesi: bölüm ve fraz başları)
  flash  aralık      -> başında Flash bas, sonunda bırak   (vuruş flaşı, impact, blackout, strobe)
  temp   aralık      -> başında Temp bas, sonunda bırak    (vokal, bas, build, breakdown)
  gop    nokta olay  -> Go+ (chase adımı)                  (hat, lead)

Dosya: seritler.json (tek doğru kaynak). Düzenleyici, Reaper dışa/içe aktarımı ve grandMA3
yazıcısı hep bu dosyayı okur/yazar. Analiz yeniden çalışınca kullanıcının düzenlemesi silinmesin
diye ayrı dosya: seritler.json varsa analiz onu ezmez (bkz. olustur(..., ustune_yaz=False)).
"""
import json
import threading
import re
import os
import uuid

import isik

SURUM = 1

# ad, tür, renk, açıklama. Sıra = düzenleyicide ve timecode'da yukarıdan aşağı sıra.
# Bölüm renkleri: PDF, düzenleyici ve grandMA3'teki ANA cue renkleri aynı kaynaktan gelir
BOLUM_RENK = {"intro": "#9db4c0", "groove": "#90be6d", "verse": "#52b788", "nakarat": "#e5383b", "breakdown": "#f9c74f",
              "build-up": "#f8961e", "drop": "#f94144", "outro": "#9db4c0"}


def cue_notu(data, t):
    """MA3 cue Note alanı: bölüm adı, ölçü, şarkıdaki zaman, BPM (ör. 'drop 2 (nakarat) · ölçü 65 · 2:13.9 · 115 BPM')."""
    ad = next((b["ad"] for b in data.get("bolumler", []) if b["bas"] - 0.05 <= t < b["bit"]), "")
    ob = data.get("olcu_baslari") or []
    olcu = sum(1 for x in ob if x <= t + 0.05)
    parca = [ad] if ad else []
    if olcu:
        parca.append(f"ölçü {olcu}")
    parca.append(f"{int(t // 60)}:{t % 60:04.1f}")
    if data.get("bpm"):
        parca.append(f"{float(data['bpm']):g} BPM")
    return " · ".join(parca)


def bolum_at(data, t):
    for b in data.get("bolumler", []):
        if b["bas"] - 0.05 <= t < b["bit"]:
            return b["etiket"]
    return ""


def _bolum_bilgi(data, t):
    """(etiket numarasız, bağıl enerji 0..1)"""
    import re
    bs = data.get("bolumler", [])
    mx = max([b.get("enerji", 0) for b in bs] + [1])
    for b in bs:
        if b["bas"] - 0.05 <= t < b["bit"]:
            return re.sub(r"\s*\d+$", "", b["etiket"]) or "GENEL", b.get("enerji", mx) / mx
    return "GENEL", 1.0


def _yuzde(r):
    return int(max(30, min(100, round(r * 10) * 10)))


VARSAYILAN_BOLUM_RENK = dict(BOLUM_RENK)


def bolum_renk_yukle(yol):
    """Kullanıcının seçtiği bölüm renkleri (bütün şarkılarda ortak; MA3'te bölüm appearance'ları da ortak)."""
    try:
        d = json.load(open(yol, encoding="utf-8"))
        for k, v in d.items():
            if k in BOLUM_RENK and isinstance(v, str) and len(v) == 7 and v.startswith("#"):
                BOLUM_RENK[k] = v.lower()
    except Exception:
        pass


def bolum_renk_kaydet(yol, yeni):
    for k, v in (yeni or {}).items():
        if k in BOLUM_RENK and isinstance(v, str) and len(v) == 7 and v.startswith("#"):
            BOLUM_RENK[k] = v.lower()
        elif k in BOLUM_RENK and v is None:  # varsayılana dön
            BOLUM_RENK[k] = VARSAYILAN_BOLUM_RENK[k]
    try:
        json.dump(BOLUM_RENK, open(yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except OSError:
        pass
    return dict(BOLUM_RENK)


def bolum_rengi(data, t):
    """Bölümün rengi: düzenleyicide o bölüme tek tek verilen renk (b["renk"]) yoksa bölüm türünün ortak rengi."""
    for b in data.get("bolumler", []):
        if b["bas"] - 0.05 <= t < b["bit"]:
            return b.get("renk") or BOLUM_RENK.get(b["etiket"], "") or BOLUM_RENK.get(b["etiket"].split(" ")[0], "")
    return ""


SERITLER = [
    ("ANA", "go", "#e9c46a", "bölüm ve 8 ölçülük fraz başları (Goto cue)"),
    ("BUILD", "temp", "#f8961e", "build-up / drop'a geri sayım boyunca"),
    ("BREAKDOWN", "temp", "#f9c74f", "breakdown boyunca"),
    ("BLACKOUT", "swap", "#adb5bd", "drop öncesi boşluk (Swap: diğer katmanları keser)"),
    ("IMPACT", "flash", "#ef233c", "bölüm başı vuruşu, crash"),
    ("STROBE", "flash", "#ff7b00", "snare roll"),
    ("KICK", "flash", "#d62828", "kick vuruşları (açık bölümlerde)"),
    ("SNARE", "flash", "#3a86ff", "snare / clap vuruşları"),
    ("VOKAL", "temp", "#52b788", "vokal varken"),
    ("BAS", "temp", "#7b2cbf", "bas varken"),
    ("LEAD", "temp", "#4cc9f0", "lead / synth varken"),
    ("HAT LOOP", "temp", "#8d99ae", "hi-hat çaldığı sürece döngü: cue'ya BPM'e bağlı phaser/chase koy"),
    ("HAT", "gop", "#6c757d", "her hi-hat vuruşu Go+ (varsayılan kapalı; HAT LOOP yerine istersen aç)"),
]
KAPALI = {"HAT"}  # MA3'e varsayılan olarak yazılmayan şeritler (düzenleyicide kutuyu işaretleyince açılır)
# Bu temp şeritlerinde aralık boyunca birden çok cue: başta 1, ortada 2, son çeyrekte 3 (Goto ile, Off ile biter)
COK_CUE = {"BUILD": ["BUILD 1 başlangıç", "BUILD 2 yükseliş", "BUILD 3 son"]}
# Vuruş şeritleri bölüme göre ayrı cue: KICK INTRO, KICK VERSE, KICK DROP... (her vuruş o bölümün cue'suna Goto + Off).
# Böylece 300 vuruş aynı cue'yu çakmaz; DROP 1 ve DROP 2 aynı cue'yu paylaşır (aynı karakter tekrar gelir).
BOLUM_CUE = {"KICK", "SNARE"}
# Bölüme göre cue'lu döngü (temp): aralık bölüm sınırlarında bölünür, her parça o bölümün cue'suna Goto, sonda Off.
BOLUM_TEMP = {"HAT LOOP"}
SAKIN = 0.45  # enerjisi şarkının en yükseğinin bu oranından az olan bölümdeki vuruşlar "öneri" işaretlenir:
# yine yazılır, düzenleyicideki "Sequence yaz" ekranı bunları ayrıca sorar (Ekle / Çıkar).
TUR_ACIKLAMA = {"go": "Goto (nokta)", "flash": "Flash (bas/bırak aralığı)", "swap": "Swap (bas/bırak; diğerlerini keser)", "temp": "Temp (bas/bırak aralığı)",
                "cuecue": "Cue cue (her vuruş kendi cue'su: Goto, sonra Off)",
                "gop": "Go+ (nokta, chase)", "toggle": "Toggle (aç/kapa aralığı)", "top": "Top (nokta: ilk cue'dan başlat)"}


def _id():
    return uuid.uuid4().hex[:10]


def olay(bas, bit=None, ad="", cue=1, fade=0.0, guc=1.0):
    bas = round(float(bas), 3)
    bit = round(float(bit if bit is not None else bas), 3)
    return {"id": _id(), "bas": bas, "bit": max(bas, bit), "ad": ad, "cue": _no(cue), "fade": round(float(fade), 2),
            "guc": round(float(guc), 2)}


def _section_of(secs, t):
    for s in secs:
        if s["start"] - 0.03 <= t < s["end"] - 0.03:
            return s
    return secs[-1] if t >= secs[-1]["start"] else secs[0]


def _active(secs, t, layer):
    look = isik.LOOK.get(_section_of(secs, t)["label"], "GROOVE")
    return layer in isik.ACTIVE.get(look, set())


def from_analysis(an):
    """Analiz sonucundan (analiz.analyze içindeki an) şeritleri üretir."""
    r = an["ritim"]
    beats = r["vuruslar"]
    period = 60.0 / r["bpm"]
    secs = an["bolumler"]
    rng = an.get("araliklar", [])
    lanes = {ad: [] for ad, *_ in SERITLER}

    # ANA: isik.build_plan'ın birleştirilmiş cue listesi (bölüm, fraz, özel cue'lar) + cue tekniği kuralları
    import sys
    import kural
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    K = kural.yukle(os.path.join(base, "cue_kurallari.json"))
    bar_len = period * r["olcu_basina_vurus"]

    def ana(t, ad, fade=None):
        sec = _section_of(secs, t)
        prog = (t - sec["start"]) / max(1e-6, sec["end"] - sec["start"])
        fraz = int(round((t - sec["start"]) / (8 * bar_len)))
        L = kural.look(K, sec["label"], fraz, sec.get("enerji_seviye"), prog)
        e = olay(t, ad=ad, fade=L["fade"] if fade is None else fade)
        e["look"] = L
        return e

    for c in an["isik"]["cue_listesi"]:
        e = ana(c["zaman"], c["ad"], fade=None if c["tur"] in ("bolum", "fraz") else c["fade"])
        lanes["ANA"].append(e)
    V = K["vurgular"]
    for sec in secs:
        if sec["label"] == "build-up":
            # build boyunca her 2 ölçüde bir rampa adımı (hız ve yoğunluk artar)
            t = sec["start"] + 2 * bar_len
            while t < sec["end"] - bar_len * 0.5:
                if all(abs(t - x["bas"]) > period for x in lanes["ANA"]):
                    lanes["ANA"].append(ana(t, f"{sec['ad']} rampa", fade=2 * bar_len))
                t += 2 * bar_len
            n = V.get("build_sonu_strobe_olcu", 0)
            if n:
                lanes["STROBE"].append(olay(max(sec["start"], sec["end"] - n * bar_len), sec["end"], "build sonu strobe"))

    def from_rng(lane, tur, ad=None):
        for x in rng:
            if x["tur"] == tur:
                lanes[lane].append(olay(x["baslangic"], x["bitis"], ad or x["ad"], guc=x.get("guc", 1)))

    # BUILD: geri sayım varsa o (build + riser + roll birleşimi), yoksa build
    if any(x["tur"] == "geri_sayim" for x in rng):
        from_rng("BUILD", "geri_sayim")
    else:
        from_rng("BUILD", "build")
    from_rng("BREAKDOWN", "breakdown")
    from_rng("BLACKOUT", "bosluk", "boşluk")
    from_rng("IMPACT", "impact", "impact")
    from_rng("STROBE", "snare_roll", "roll")
    from_rng("VOKAL", "vokal")
    from_rng("BAS", "bas")
    from_rng("LEAD", "lead")

    # Drop / nakarat girişi: öncesinde kısa karartma (boşluk yoksa) ve "1"de impact
    for sec in secs:
        if sec["label"] not in ("drop", "nakarat"):
            continue
        d = sec["start"]
        nb = V.get("drop_oncesi_karartma_vurus", 0)
        if nb and not any(x["bitis"] > d - period * 1.5 and x["baslangic"] < d for x in rng if x["tur"] == "bosluk"):
            lanes["BLACKOUT"].append(olay(d - nb * period, d, "drop öncesi karartma"))
        ni = V.get("drop_impact_vurus", 0)
        if ni and not any(abs(x["baslangic"] - d) < period / 2 for x in rng if x["tur"] == "impact"):
            lanes["IMPACT"].append(olay(d, d + ni * period, "drop impact"))

    # Vuruşlar: süre = 1/16 nota (bir sonraki vuruşa taşmadan)
    # Bu şeritler "exe'nin buldukları" katında: bulunan her vuruş görünsün (build-up dahil). Hangisinin ışığa
    # gideceğini kullanıcı seçer; eskiden ışık görünümüne göre (build'de kick yok gibi) eleniyordu.
    for ad, ev in vurus_seritleri(an["olaylar"], period).items():
        lanes[ad].extend(ev)
    for t, c, st, _src in an["olaylar"]:
        if c == "cymbal" and _active(secs, t, "CRASH_FLASH"):
            lanes["IMPACT"].append(olay(t, t + period, "crash", guc=st))
    # HAT LOOP: hat'in çaldığı ölçü aralıkları tek parça (1 ölçüden kısa boşluklar birleşir)
    hats = sorted(t for t, c, st, _src in an["olaylar"] if c in ("hat", "openhat", "shaker"))
    if hats:
        a0 = prev = hats[0]
        for t in hats[1:] + [None]:
            if t is None or t - prev > bar_len * 1.05:
                if prev - a0 >= bar_len * 2:  # en az 2 ölçü süren hat döngüsü
                    lanes["HAT LOOP"].append(olay(a0, prev + period / 2, "hat loop"))
                if t is not None:
                    a0 = t
            if t is not None:
                prev = t
    if not V.get("vokalde_on_isik", True):
        lanes["VOKAL"] = []
    for ad in ("KICK", "SNARE", "HAT", "IMPACT", "BLACKOUT", "STROBE"):
        lanes[ad] = _thin(lanes[ad], 0.06)

    data = {
        "surum": SURUM, "parca": os.path.splitext(an["dosya"])[0], "mp3": an.get("mp3_yol"),
        "sure": an["sure"], "bpm": r["bpm"], "olcu_basina_vurus": r["olcu_basina_vurus"],
        "vuruslar": beats, "olcu_baslari": r["olcu_baslari"],
        "bolumler": [{"ad": s["ad"], "etiket": s["label"], "bas": round(s["start"], 3), "bit": round(s["end"], 3),
                      "enerji": s.get("enerji_seviye", 5), "ilk_olcu": s["ilk_olcu"]} for s in secs],
        "enerji": an.get("enerji", []),
        "seritler": [],
        "ma3": {"seq_base": 101, "tc_no": 101, "bitis": "off"}, "katman_v": 3,
    }
    for ad, tur, renk, acik in SERITLER:
        ev = sorted(lanes[ad], key=lambda e: e["bas"])
        if not ev and ad != "ANA":  # bulunmayan şey listede çıkmasın
            continue
        if tur in ("go", "gop"):
            for e in ev:
                e["bit"] = e["bas"]
        # ANA dışındakiler "bulgu": exe'nin bulduğu malzeme (vuruşlar, vokal, bas...). MA3'e gitmez; kullanıcı
        # içinden seçip şerit yapar ya da satırı "MA3'e al" ile taşır.
        data["seritler"].append({"id": _id(), "ad": ad, "tur": tur, "renk": renk, "aciklama": acik,
                                 "acik": (bool(ev) or ad in ("ANA",)) and ad not in KAPALI, "olaylar": ev,
                                 "bulgu": ad != "ANA"})
    for L in data["seritler"]:
        if L["ad"] in BOLUM_CUE:
            for e in L["olaylar"]:
                if _bolum_bilgi(data, e["bas"] + 0.1)[1] < SAKIN:
                    e["oneri"] = True
    try:
        data["adaylar"] = adaylar(an, data)
        data["bloklar"] = bloklar(data)
    except Exception as ex:  # aday listesi yardımcı; analiz bunun yüzünden düşmesin
        data["adaylar"] = []
        print("adaylar atlandı:", ex)
    return data


def vurus_seritleri(olaylar, period):
    """Analizin bütün davul vuruşları -> KICK / SNARE / HAT şerit olayları. olaylar: (t, sinif, guc, kaynak)
    ya da sonuc.json'daki {"t", "sinif", "guc"}."""
    import isik
    six = period / 4
    out = {"KICK": [], "SNARE": [], "HAT": []}
    for o in olaylar:
        t, c, st = (o["t"], o["sinif"], o.get("guc", 1.0)) if isinstance(o, dict) else (o[0], o[1], o[2])
        if c == "kick":
            out["KICK"].append(olay(t, t + six, "kick", guc=st))
        elif c in ("snare", "clap"):
            out["SNARE"].append(olay(t, t + six, c, guc=st))
        elif c in ("hat", "shaker") and st >= isik.MIN_STRENGTH["HAT_SPARKLE"]:
            out["HAT"].append(olay(t, ad=c, guc=st))
    return {k: _thin(v, 0.06) for k, v in out.items()}


def adaylar(an, data):
    """Sequence yaz ekranının sorduğu adaylar: riffler (melodik + davul deseni) ve sakin bölüm vuruşları.
    Her aday: ad, kaynak, aralıklar [(bas, bit)], vuruslar [[t...] her tekrar için], oneri ("cuecue" | "phaser")."""
    import melodi
    bars = an["olculer"]
    st = [b["start"] for b in bars]
    en = [b["end"] for b in bars]
    per = 60.0 / data["bpm"]
    notalar = dict((an.get("derin") or {}).get("notalar") or {})
    riffs = list((an.get("derin") or {}).get("riffler") or [])
    davul = {"kick": "Kick desen", "snare": "Snare desen", "hat": "Hat desen", "clap": "Clap desen"}
    for c, ad in davul.items():
        hits = [(t, t + 0.05, 60, 1.0) for t, cc, _g, _s in an["olaylar"] if cc == c]
        notalar["_" + c] = hits
        for rf in melodi.riffler(hits, bars, ad, esik=0.7, min_tekrar=3):
            rf["kaynak"] = "_" + c
            riffs.append(rf)
    out = []
    for rf in riffs:
        src = rf.get("kaynak")
        on = sorted(n[0] for n in notalar.get(src, []) if (len(n) < 4 or n[3] >= 0.25))
        occ, hits = [], []
        for a, b in rf["araliklar"]:
            if a >= len(st) or b >= len(en):
                continue
            t0, t1 = st[a], en[b]
            occ.append((round(t0, 3), round(t1, 3)))
            hits.append([round(t, 3) for t in on if t0 - 0.03 <= t < t1 - 0.03])
        if not occ:
            continue
        n = max(len(h) for h in hits) if hits else 0
        ad = f"{rf['ad']} {rf['harf']}"
        out.append({"id": _id(), "ad": ad, "kaynak": src or "", "notalar": rf.get("notalar", ""),
                    "uzunluk": rf["uzunluk"], "tekrar": len(occ), "araliklar": occ, "vuruslar": hits,
                    "oneri": "cuecue" if 0 < n <= 8 else "phaser",
                    "aciklama": (f"{rf['uzunluk']} ölçü, {len(occ)} tekrar, tekrar başına {n} vuruş"
                                 + (f", notalar {rf['notalar']}" if rf.get("notalar") and not (src or "").startswith("_") else ""))})
    for L in data["seritler"]:
        on = [e for e in L["olaylar"] if e.get("oneri")]
        if on:
            out.append({"id": _id(), "ad": f"{L['ad']} sakin bölümler", "kaynak": "serit:" + L["ad"], "tekrar": len(on),
                        "araliklar": [], "vuruslar": [], "oneri": "ekle", "sakin": True,
                        "aciklama": f"{len(on)} vuruş enerjisi düşük bölümde (ör. intro, groove). Yazılsın mı?"})
    return out


TUSLAR = ("Temp", "Flash", "Swap", "Goto", "Go")


def _blok_oneri(kaynak, vurus_sayisi, olcu_vurus):
    """blok için varsayılan karar: davul deseni -> her vuruşta Temp, N cue (Restart Next Cue);
    melodik riff -> kare boyunca tek cue Temp (phaser merge)"""
    if kaynak.startswith("_"):
        if kaynak == "_hat" and olcu_vurus > 4:
            return {"cue": 1, "tus": "Flash", "basis": "kare"}
        return {"cue": max(1, min(4, olcu_vurus)), "tus": "Temp", "basis": "vurus"}
    return {"cue": 1, "tus": "Temp", "basis": "kare"}


def bloklar(data):
    """Riff adaylarını bölüm bölüm bloklara böler (blok = haritadaki kare: aralık + içindeki vuruşlar).
    Aynı bölümdeki ardışık tekrarlar tek blok olur. Ayrıca breakdown bölümleri BLACKOUT, yoğun vuruş
    bölgeleri (STROBE şeridi) STROBE önerisi olarak gelir. Kullanıcı her bloğa sequence/cue/tuş/basış seçer."""
    secs = data.get("bolumler", [])
    per = 60.0 / (data.get("bpm") or 120)
    bpb = int(data.get("olcu_basina_vurus", 4))

    def bolum(t):
        for b in secs:
            if b["bas"] - 0.05 <= t < b["bit"] - 0.05:
                return b
        return secs[-1] if secs else {"ad": "", "bas": 0, "bit": data.get("sure", 0)}

    out = []
    for a in data.get("adaylar") or []:
        if a.get("sakin") or not a.get("araliklar"):
            continue
        grup = []
        for (t0, t1), h in zip(a["araliklar"], a["vuruslar"]):
            b = bolum(t0 + 0.01)
            if grup and grup[-1]["bolum"] == b["ad"] and t0 - grup[-1]["aralik"][1] < per * bpb * 0.6:
                grup[-1]["aralik"][1] = t1
                grup[-1]["vuruslar"] += h
                grup[-1]["tekrar"] += 1
            else:
                grup.append({"bolum": b["ad"], "aralik": [t0, t1], "vuruslar": list(h), "tekrar": 1})
        for k, g in enumerate(grup):
            olc = max(1, round((g["aralik"][1] - g["aralik"][0]) / (per * bpb)))
            ov = round(len(g["vuruslar"]) / olc) if g["vuruslar"] else 0
            out.append({"id": f"{a['id']}-{k}", "aday": a["id"], "ad": f"{a['ad']} · {g['bolum']}", "riff": a["ad"],
                        "kaynak": a.get("kaynak", ""), "bolum": g["bolum"], "aralik": [round(x, 3) for x in g["aralik"]],
                        "vuruslar": sorted(round(t, 3) for t in g["vuruslar"]), "tekrar": g["tekrar"],
                        "oneri": _blok_oneri(a.get("kaynak", ""), len(g["vuruslar"]), ov),
                        "seq": a["ad"].upper(), "karar": None})
    for b in secs:  # nefes bölümleri: karartma önerisi
        if re.sub(r"\s*\d+$", "", b.get("etiket", "")) == "breakdown":
            out.append({"id": f"bd-{b['ad']}", "ad": f"Break · {b['ad']}", "riff": "Break", "kaynak": "", "bolum": b["ad"],
                        "aralik": [b["bas"], b["bit"]], "vuruslar": [], "tekrar": 1, "seq": "BLACKOUT",
                        "oneri": {"cue": 1, "tus": "Temp", "basis": "kare"}, "karar": None})
    st = next((L for L in data.get("seritler", []) if L["ad"] == "STROBE"), None)
    for i, e in enumerate(st["olaylar"] if st else []):
        out.append({"id": f"st-{i}", "ad": f"Yoğun vuruş · {bolum(e['bas'])['ad']}", "riff": "Yoğun vuruş", "kaynak": "_snare",
                    "bolum": bolum(e["bas"])["ad"], "aralik": [e["bas"], e["bit"]], "vuruslar": [], "tekrar": 1,
                    "seq": "STROBE", "oneri": {"cue": 1, "tus": "Flash", "basis": "kare"}, "karar": None})
    out.sort(key=lambda x: x["aralik"][0])
    return out


def _thin(ev, gap):
    out = []
    for e in sorted(ev, key=lambda e: e["bas"]):
        if out and e["bas"] - out[-1]["bas"] < gap:
            continue
        if out and out[-1]["bit"] > e["bas"]:
            out[-1]["bit"] = e["bas"]  # aynı şeritte aralıklar üst üste binmesin
        out.append(e)
    return out


def normalize(data):
    """Düzenleyiciden ya da Reaper'dan gelen veriyi temizler: sıralar, üst üste binmeyi keser,
    go/gop'ta bit=bas yapar, ANA cue numaralarını sıraya göre yeniden verir."""
    for L in data["seritler"]:
        ev = []
        for e in L["olaylar"]:
            e.setdefault("id", _id())
            e["bas"] = round(max(0.0, float(e["bas"])), 3)
            e["bit"] = round(max(e["bas"], float(e.get("bit", e["bas"]))), 3)
            e.setdefault("ad", "")
            e.setdefault("cue", 1)
            e.setdefault("fade", 0.0)
            e.setdefault("guc", 1.0)
            tus = (e.get("ek") or {}).get("tus") if isinstance(e.get("ek"), dict) else None
            if tus in ("Goto", "Go+", "Top", "Off") or (tus is None and L["tur"] in ("go", "gop", "top")):
                e["bit"] = e["bas"]  # cue başına mod: Temp / Flash'a çevrilen olay go şeridinde de kuyruğunu korur
            elif e["bit"] - e["bas"] < 0.02:
                e["bit"] = round(e["bas"] + 0.05, 3)
            ev.append(e)
        ev.sort(key=lambda e: e["bas"])
        if L["tur"] in ("flash", "temp", "swap", "cuecue", "toggle"):
            for a, b in zip(ev, ev[1:]):
                if a["bit"] > b["bas"]:
                    a["bit"] = b["bas"]
        if L["tur"] == "go" and not any(e.get("cue_sabit") for e in ev):
            for i, e in enumerate(ev, 1):
                e["cue"] = i
        L["olaylar"] = ev
    return data


def zaman(data):
    """TIME SHIFT: (müzik ofseti, olay ofseti, kilit). Müzik / olay zamanları analizdeki gibi müzik zamanında saklanır;
    gösteride (setlist, MA3 timecode) müzik 'muzik' sn, olaylar 'olay' sn geç başlar."""
    z = data.get("zaman") if isinstance(data.get("zaman"), dict) else {}
    def sn(v):
        try:
            return min(600.0, max(0.0, round(float(v or 0), 4)))
        except (TypeError, ValueError):
            return 0.0
    return sn(z.get("muzik")), sn(z.get("olay")), z.get("kilit") is not False


def zaman_temiz(data):
    m, o, k = zaman(data)
    data["zaman"] = {"muzik": m, "olay": o, "kilit": k}
    return data["zaman"]


_KAYIT_KILIT = {}


def _kilit(path):
    import threading
    k = os.path.abspath(path)
    if k not in _KAYIT_KILIT:
        _KAYIT_KILIT.setdefault(k, threading.RLock())
    return _KAYIT_KILIT[k]


def kaydet(data, path):
    """Aynı dosyaya aynı anda iki kayıt gelse de (ör. kaydet + kilit) dosya yarım kalmaz: tek tek, her biri kendi
    geçici dosyasıyla yazılır; Windows'ta okuyan biri dosyayı tutuyorsa birkaç kez yeniden denenir."""
    import threading
    import time as _t
    normalize(data)
    with _kilit(path):
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        for i in range(10):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == 9:
                    raise
                _t.sleep(0.05 * (i + 1))


def yukle(path):
    with _kilit(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    # Klasör taşındıysa mp3'ü seritler.json'un yanında ara
    mp3 = data.get("mp3") or ""
    if not os.path.exists(mp3):
        yan = os.path.join(os.path.dirname(os.path.abspath(path)), os.path.basename(mp3))
        if os.path.exists(yan):
            data["mp3"] = yan
    return katman_gecis(data, os.path.dirname(os.path.abspath(path)))


def katman_gecis(data, klasor=None):
    """Eski analizler: analizin ürettiği şeritler (ANA hariç) 'bulgu' katına geçer (MA3'e gitmez)."""
    if (data.get("katman_v") or 0) < 2:
        adlar = {a for a, *_ in SERITLER} - {"ANA"}
        for L in data.get("seritler", []):
            if "bulgu" not in L and L.get("ad") in adlar:
                L["bulgu"] = True
        data["katman_v"] = 2
    if data.get("katman_v") == 2 and klasor:
        # v3: bulgu katındaki KICK / SNARE / HAT şeritleri bulunan bütün vuruşları gösterir (eskiden build-up gibi
        # bölümlerde ışık görünümüne göre eleniyordu: kanalda kick var, şeritte yok)
        try:
            son = json.load(open(os.path.join(klasor, "sonuc.json"), encoding="utf-8"))
            yeni = vurus_seritleri(son.get("olaylar") or [], 60.0 / float(data.get("bpm") or 120))
            for L in data.get("seritler", []):
                if L.get("bulgu") and L.get("ad") in yeni and len(yeni[L["ad"]]) > len(L.get("olaylar") or []):
                    L["olaylar"] = yeni[L["ad"]]
                    L["acik"] = True
            data["katman_v"] = 3
        except (OSError, ValueError, KeyError):
            pass
    if data.get("katman_v") == 3 and klasor:
        # v4: bulgu katındaki KICK / SNARE / HAT vuruşları sesin gerçek uzunluğu kadar (decay) olur
        # Ölçüm (tam şarkıyı okumak, ~30 sn) açılışı BEKLETMEZ: önbellek tamamsa hemen uygulanır, değilse arka planda
        # bir kez ölçülür ve sonraki açılışta uygulanır. Ölçüm hata verirse bir daha denenmez (katman_v 4 olur).
        try:
            if uzunluk_uygula(data, klasor, olc=False):
                data["katman_v"] = 4
            else:
                _uzunluk_arkada(data, klasor)
        except Exception as ex:  # ses okunamazsa eski sabit uzunluk kalır
            print("vuruş uzunluğu uygulanamadı:", ex)
            data["katman_v"] = 4
    return data


_UZ_KUYRUK = set()
_UZ_KILIT = threading.Lock()


def _uzunluk_arkada(data, klasor):
    """vurus_uzunluk.json'u arka planda (düşük öncelik, tek iş parçacığı) bir kez hazırlar."""
    with _UZ_KILIT:
        if klasor in _UZ_KUYRUK:
            return
        _UZ_KUYRUK.add(klasor)
    kopya = json.loads(json.dumps({"mp3": data.get("mp3"), "bpm": data.get("bpm"),
                                   "seritler": [L for L in data.get("seritler", []) if L.get("bulgu") and L.get("ad") in UZ_SERIT]}))

    def is_():
        try:
            uzunluk_uygula(kopya, klasor, olc=True)
        except Exception as ex:
            print("vuruş uzunluğu ölçülemedi:", ex)
            try:  # bir daha denenmesin: boş işaret
                yol = os.path.join(klasor, "vurus_uzunluk.json")
                if not os.path.exists(yol):
                    with open(yol, "w", encoding="utf-8") as f:
                        json.dump({"_hata": str(ex)[:200]}, f)
            except OSError:
                pass
    threading.Thread(target=is_, daemon=True).start()


def _dusuk_oncelik():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), -2)
        except Exception:
            pass


UZ_SERIT = {"KICK": "kick", "SNARE": "snare", "HAT": "hat"}


def uzunluk_uygula(data, klasor, olc=True):
    """Bulgu KICK/SNARE/HAT vuruşlarının bit'ini ölçülen ses uzunluğuna çeker. Ölçüm klasördeki
    vurus_uzunluk.json'da saklanır (bir kere hesaplanır). Kullanıcının elle değiştirdiği vuruşa dokunmaz.
    olc=False: ölçmez; önbellekte eksik varsa False döner (bir şey değiştirmeden). Ölçüm hata vermişse (_hata) True."""
    lanes = [L for L in data.get("seritler", []) if L.get("bulgu") and L.get("ad") in UZ_SERIT]
    if not lanes:
        return True
    yol = os.path.join(klasor, "vurus_uzunluk.json")
    try:
        onbellek = json.load(open(yol, encoding="utf-8"))
    except (OSError, ValueError):
        onbellek = {}
    eksik = {}
    for L in lanes:
        for e in L["olaylar"]:
            c = e.get("ad") or UZ_SERIT[L["ad"]]
            if str(e["bas"]) not in onbellek.get(c, {}):
                eksik.setdefault(c, []).append(e["bas"])
    if onbellek.get("_hata"):
        return True
    if eksik:
        if not olc:
            return False
        import davul_uzunluk
        mp3 = data.get("mp3") or ""
        if not os.path.exists(mp3):
            raise OSError("ses dosyası yok: " + mp3)
        r = davul_uzunluk.uzunluklar(mp3, eksik)
        for c, ts in eksik.items():
            onbellek.setdefault(c, {}).update({str(t): v for t, v in zip(ts, r[c])})
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(onbellek, f)
    six = 60.0 / float(data.get("bpm") or 120) / 4
    for L in lanes:
        for e in L["olaylar"]:
            v = onbellek.get(e.get("ad") or UZ_SERIT[L["ad"]], {}).get(str(e["bas"]))
            # yalnız analizin verdiği sabit uzunluktaki (ya da sıfır uzunluklu) vuruşlar güncellenir
            if v and (abs(e["bit"] - e["bas"]) < 0.005 or abs(e["bit"] - e["bas"] - six) < 0.006):
                e["bit"] = round(e["bas"] + v, 3)
    return True


# ------------------------------------------------------------------ grandMA3 tarifi
def _ma3_uygun(L):
    return not L.get("bulgu") and L.get("acik", True) and any(not e.get("haric") for e in L.get("olaylar", []))


def ma3_sira_ata(data):
    """Her MA3 şeridine kalıcı bir sıra (sequence = seq_base + sıra, appearance = app_base + sıra). Şerit silinince
    sonrakiler kaymaz (dolu sequence'ler yanlış şeride bağlanmasın); silinen şeridin numarası boş kalır ve aynı adla
    yeniden eklenirse konsolda duran o sequence'e döner. İlk seferde eski düzen (sırayla) korunur. Değişti mi döner."""
    cfg = data.setdefault("ma3", {})
    ad_sira = cfg.setdefault("sira_ad", {})
    seritler = [L for L in data.get("seritler", []) if not L.get("bulgu")]
    degisti = False
    if not any("ma3_sira" in L for L in seritler):  # eski şarkı: konsoldaki numaralar sırayla verilmişti
        for k, L in enumerate([L for L in seritler if _ma3_uygun(L)]):
            L["ma3_sira"] = k
            degisti = True
    kullanilan = set()
    for L in seritler:  # kopyalanan şeritte aynı sıra iki kez olmasın
        v = L.get("ma3_sira")
        if isinstance(v, int) and v not in kullanilan:
            kullanilan.add(v)
        elif "ma3_sira" in L:
            del L["ma3_sira"]
            degisti = True
    dolu = kullanilan | {v for v in ad_sira.values() if isinstance(v, int)}
    for L in seritler:  # tiki kapalı şerit de numarasını alır: tik açılıp kapanınca diğerleri kaymasın
        if "ma3_sira" in L or not any(not e.get("haric") for e in L.get("olaylar", [])):
            continue
        v = ad_sira.get(L["ad"])
        if not isinstance(v, int) or v in kullanilan:
            v = 0
            while v in dolu:
                v += 1
        L["ma3_sira"] = v
        kullanilan.add(v)
        dolu.add(v)
        degisti = True
    for L in seritler:
        if "ma3_sira" in L and ad_sira.get(L["ad"]) != L["ma3_sira"]:
            ad_sira[L["ad"]] = L["ma3_sira"]
            degisti = True
    return degisti


def _cue_listesi(L):
    """Şerit ayarında elle düzenlenmiş cue listesi: [{no, ad, komut}] (numaralar seyrek olabilir: silinen cue'nun numarası boş kalır)."""
    import ma3
    out, gor = [], set()
    for c in L.get("cueler") or []:
        try:
            no = _no(c.get("no"))
        except (TypeError, ValueError, AttributeError):
            continue
        if no < 1 or no in gor:
            continue
        gor.add(no)
        ad = ma3.clean(str(c.get("ad") or ""), 48) or f"CUE {no}"
        out.append({"no": no, "ad": ad, "ad0": ad, "fade": 0.0, "komut": ma3.komut_temiz(c.get("komut") or "")})
    return sorted(out, key=lambda c: c["no"])


def olcu_sira(data, t):
    """Vuruşun ölçü içindeki yeri: 1..ölçü başına vuruş (4/4'te 1-4)."""
    import bisect
    bars = data.get("olcu_baslari") or []
    bpb = int(data.get("olcu_basina_vurus") or 4)
    per = 60.0 / float(data.get("bpm") or 120)
    i = bisect.bisect_right(bars, t + 0.05) - 1
    if i < 0:
        return 1
    return int(round((t - bars[i]) / per)) % bpb + 1


def _no(v):
    """Cue numarası: tam sayıysa int, değilse 3 haneli ondalık (araya eklenen cue: 1.5, 1.25)."""
    f = round(float(v), 3)
    return int(f) if f == int(f) else f


def _zincir_cue(once, cues):
    """Kutu bitince dönülecek cue: önceki olaylar sırayla oynatılınca sequence hangi cue'da kalır (Goto o cue; Go+ bir sonraki
    cue, sondan sonra başa döner). Son olay Off ise / hiç olay yoksa None (Off gider)."""
    nos = [_no(c["no"]) for c in cues]
    cur = None
    for q in once:
        if q[0] == "goto" and q[2] is not None:
            cur = _no(q[2])
        elif q[0] == "go+" and nos:
            sonra = [n for n in nos if cur is None or n > cur]
            cur = sonra[0] if sonra else nos[0]
        elif q[0] == "off":
            cur = None
        elif q[0] in ("flash", "temp", "swap", "toggle"):  # şeridin kendi basışları: basılıyken o cue, bırakınca kapalı
            cur = (_no(q[2]) if q[2] is not None else None) if (len(q) < 5 or q[4] != "Off") else None
        elif q[0] == "top" and nos:
            cur = nos[0]
    return cur


def _go_hizala(ev, cues, ek_ev):
    """MA3'ten gelen Go+ şeridi: bir olay Temp / Flash / Goto'ya çevrilince (ya da araya cue girince) sonraki Go+'lar
    konsoldaki sıradan kaymasın. Her Go+ açık Goto olur: bir önceki olayın cue'sundan sonraki cue. Temp'in bitişte
    önceki cue'ya dönmesi sırayı değiştirmez (Go+ 4'e dönüp yine 5'i çalmasın, 6'ya geçsin)."""
    nos = sorted(_no(c["no"]) for c in cues)
    if not nos:
        return ev
    hedef = {(round(e["bas"], 3), _no(e["ek"]["no"])) for e in ek_ev if e["ek"].get("no")}
    ptr, out = None, []
    for q in sorted(ev, key=lambda q: q[1]):
        if q[0] == "go+":
            sonra = [n for n in nos if ptr is None or n > ptr]
            # bilinen cue'ların sonu: konsoldaki sequence'te daha çok cue olabilir (MA3'ten yalnız TC'de geçenler gelir), başa sarmaz
            ptr = sonra[0] if sonra else int(ptr) + 1
            q = ("goto", q[1], ptr) + tuple(q[3:])
        elif q[0] == "top":
            ptr = nos[0]
        elif q[2] is not None and (round(q[1], 3), _no(q[2])) in hedef:
            ptr = _no(q[2])
        out.append(q)
    return out


def _ek_cueler(data, L, cues, ev, ek_ev):
    """Seçimle cue verilmiş vuruşlar: her (grup, sıra) şeridin son cue'sundan sonra yeni bir cue. Go+ / Top cue seçmez;
    Goto cue'ya gider; Temp / Flash / Swap / Toggle o cue'ya Goto, vuruş bitince Off (çok cue'lu şeritlerdeki gibi)."""
    import ma3
    sira = sorted(ek_ev, key=lambda x: x["bas"])
    nokta_tus = ("Go+", "Top", "Off")

    def anahtar(x):
        """aynı anahtar = aynı cue. "no" verilmişse (elle sequence, bağlı kopya, var olan cue seçimi) o numara."""
        if x.get("no"):
            return ("#", _no(x["no"]))
        return (str(x.get("g") or ""), int(x.get("k") or 1))

    # elle verilen numaralar önce ayrılır; şeridin kendi cue'su varsa o kullanılır (yeniden yazılmaz)
    var = {_no(c["no"]) for c in cues}
    nos = {}
    for e in sira:
        x = e["ek"]
        if str(x.get("tus") or "Goto") in nokta_tus or not x.get("no"):
            continue
        k = anahtar(x)
        if k in nos:
            continue
        nos[k] = _no(x["no"])
        if nos[k] not in var:
            var.add(nos[k])
            c = {"no": nos[k], "ad": ma3.clean(str(x.get("ad") or f"{L['ad']} {nos[k]}"), 48) or f"Cue {nos[k]}", "fade": 0.0, "yeni": True}
            if x.get("kopya"):  # kopyalanan vuruş: konsolda kaynak cue'nun kopyası olur (görünüşü de onunki, bölüm rengi verilmez)
                c["kopya"] = _no(x["kopya"])
            else:
                c.update(renk=bolum_rengi(data, e["bas"]), bolum=bolum_at(data, e["bas"]))
            cues.append(c)
    no = int(max(var or {0}))  # otomatik numaralar tam sayı, en büyüğün üstünden
    # numara sırası: önce atamanın (g) ilk görüldüğü sıra, sonra k (ölçüye göre: 1. vuruş hep ilk yeni cue)
    gs = []
    for e in sira:
        g = str(e["ek"].get("g") or "")
        if g not in gs:
            gs.append(g)
    for key in sorted({anahtar(e["ek"]) for e in sira if str(e["ek"].get("tus") or "Goto") not in nokta_tus and not e["ek"].get("no")},
                      key=lambda q: (gs.index(q[0]), q[1])):
        no += 1
        nos[key] = no
        e = next(x for x in sira if anahtar(x["ek"]) == key)
        cues.append({"no": no, "ad": ma3.clean(str(e["ek"].get("ad") or f"{L['ad']} {no}"), 48) or f"Cue {no}", "fade": 0.0, "yeni": True,
                     "renk": bolum_rengi(data, e["bas"]), "bolum": bolum_at(data, e["bas"])})
    cues.sort(key=lambda c: float(c["no"]))
    adi = lambda c: next(q["ad"] for q in cues if _no(q["no"]) == _no(c))
    # kutu bitince: o anki durum (şeridin kendi olayları + çizgi olan Goto'lar) neyse ona dön: son olay Goto ise o cue'ya Goto,
    # Off ise / hiç yoksa Off. Kutu sürerken başka olay geldiyse o devraldı, bir şey eklenmez. Şerit "kutu_son": "off" ise hep Off.
    taban = sorted(ev + [("goto", e["bas"], nos[anahtar(e["ek"])], None) for e in sira if str(e["ek"].get("tus") or "Goto") == "Goto"]
                   + [("off", e["bas"], None, None) for e in sira if str(e["ek"].get("tus")) == "Off"], key=lambda q: q[1])
    off_mu = str(L.get("kutu_son") or "onceki") == "off"
    for e in sira:
        x = e["ek"]
        tus = str(x.get("tus") or "Goto")
        if tus == "Off":  # elle Off çizgisi: sequence'ı kapatır
            if cues:
                ev.append(("off", e["bas"], _no(cues[0]["no"]), cues[0]["ad"]))
            continue
        if tus in nokta_tus:
            ev.append(("go+" if tus == "Go+" else "top", e["bas"], None if tus == "Go+" else 1, None if tus == "Go+" else (cues[0]["ad"] if cues else L["ad"])))
            if tus == "Top" and not cues:
                cues.append({"no": 1, "ad": ma3.clean(L["ad"], 30) or "TOP", "fade": 0.0})
            continue
        c = nos[anahtar(x)]
        ev.append(("goto", e["bas"], c, adi(c)))
        if tus != "Goto" and e.get("bit", e["bas"]) > e["bas"] + 0.02:
            if any(e["bas"] < q[1] <= e["bit"] for q in taban):
                continue
            once = [q for q in taban if q[1] <= e["bas"] and not (q[0] == "goto" and q[1] == e["bas"] and q[2] == c)]
            don = _zincir_cue(once, cues) if not off_mu else None  # Go+ şeridinde (ANA Go+): o ana kadar Go+'ların vardığı cue
            if don is not None:
                ev.append(("goto", e["bit"], don, adi(don)))
            else:
                ev.append(("off", e["bit"], c, adi(c)))
    ev.sort(key=lambda q: q[1])
    return cues, ev


def _sayi(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


KISA_TUS = {"temp": "Temp", "flash": "Flash", "swap": "Swap", "toggle": "Toggle", "go+": "Go+", "go": "Go+", "goto": "Goto", "off": "Off", "top": "Top"}
_KISA_RE = {
    "no": re.compile(r"\((\d+(?:\.\d+)?)\)"),
    "tus": re.compile(r"\[(temp|flash|swap|toggle|go\+?|goto|off|top)\]", re.I),
    "fade": re.compile(r"<\s*(timetonext(?::\s*\d*\.?\d+)?|\d*\.?\d+\s*b?(?:\s*/\s*\d*\.?\d+\s*b?)?)\s*>", re.I),
    "komut": re.compile(r"\{([^{}]*)\}"),
}


def kisa_coz(ad, bpm=120.0, sonraki=None, acik=None):
    """Cue adında kısa yazım (MArkers gibi): 'Drop (100) [Temp] <4B> {Go+ Exec 201}'.
    (100) cue no · [Temp] tuş · <5> fade sn · <4B> fade vuruş · <4/2> giriş/çıkış · <TimeToNext> / <TimeToNext:0.5> sonraki olaya kadar
    · {komut} cue komutu. acik: {"no","tus","fade","komut"} -> bool (kapalı olan işlenmez, adda kalır). Dönüş (temiz ad, {..})."""
    ad = str(ad or "")
    acik = acik or {}
    per = 60.0 / float(bpm or 120)
    out = {}

    def sn(x):
        x = x.strip().lower()
        return float(x[:-1]) * per if x.endswith("b") else float(x)
    for k, rx in _KISA_RE.items():
        if acik.get(k, True) is False:
            continue
        m = rx.search(ad)
        if not m:
            continue
        v = m.group(1).strip()
        try:
            if k == "no":
                f = float(v)
                out["no"] = int(f) if f == int(f) else f
            elif k == "tus":
                out["tus"] = KISA_TUS[v.lower()]
            elif k == "fade":
                if v.lower().startswith("timetonext"):
                    if sonraki is None:
                        raise ValueError
                    c = float(v.split(":", 1)[1]) if ":" in v else 1.0
                    out["fade"] = round(max(0.0, sonraki) * c, 3)
                else:
                    gir, _, cik = v.partition("/")
                    out["fade"] = round(sn(gir), 3)
                    if cik.strip():
                        out["cikis"] = round(sn(cik), 3)
            elif k == "komut":
                out["komut"] = v
        except (ValueError, KeyError, IndexError):
            continue
        ad = (ad[:m.start()] + ad[m.end():])
    return re.sub(r"\s+", " ", ad).strip(), out


def _kisa_uygula(data, L, acik):
    """Şeridin olaylarında kısa yazımı çözer (kopyalar üstünde: kaydedilen şarkı değişmez). Dönüş: [(olay, bilgi)]."""
    sira = sorted(L["olaylar"], key=lambda e: e["bas"])
    bpm = float(data.get("bpm") or 120)
    yeni, bilgi = [], []
    tus0 = {"gop": "Goto", "go": "Goto", "temp": "Temp", "flash": "Flash", "swap": "Swap", "toggle": "Toggle", "cuecue": "Goto", "top": "Top"}.get(L["tur"], "Goto")
    for i, e in enumerate(sira):
        ek = e.get("ek") if isinstance(e.get("ek"), dict) else None
        ad0 = (ek.get("ad") if ek else None) or e.get("ad") or ""
        if not any(ch in ad0 for ch in "([<{"):
            yeni.append(e)
            continue
        sonraki = sira[i + 1]["bas"] - e["bas"] if i + 1 < len(sira) else None
        ad, k = kisa_coz(ad0, bpm, sonraki, acik)
        if not k:
            yeni.append(e)
            continue
        e = dict(e, ad=ad)
        if ek:
            ek = dict(ek, ad=ad)
        if L["tur"] == "go" and not ek:
            if "no" in k:
                e["cue"] = k["no"]
            if "fade" in k:
                e["fade"] = k["fade"]
            if "komut" in k:
                e["komut"] = k["komut"]
        elif "no" in k or "tus" in k:  # numara / tuş verilmiş vuruş kendi cue'suna gider (seçimle cue verilmiş gibi)
            ek = dict(ek or {"g": "kisa", "k": 1, "ad": ad, "tus": tus0})
            if "no" in k:
                ek["no"] = k["no"]
            if "tus" in k:
                ek["tus"] = k["tus"]
            if not ek.get("no") and ek["tus"] not in ("Go+", "Top", "Off"):
                ek["g"] = "kisa " + ad
        if ek:
            e["ek"] = ek
        bilgi.append((e, k))
        yeni.append(e)
    L["olaylar"] = yeni
    return bilgi


def ma3_spec(data, seq_base=None, tc_no=None, exec_spec=None, ofsetli=True):
    """ma3.py yazıcılarının beklediği tarif. Olay türleri:
    ("goto", t, cue, ad), ("go+", t, None, None), ("flash", t, 1, ad, "On"|"Off"), ("temp", ...)"""
    import ma3
    cfg = data.get("ma3", {})
    seq_base = seq_base or cfg.get("seq_base", 101)
    tc_no = tc_no or cfg.get("tc_no", 101)
    song = ma3.clean(data["parca"], 20) or "Parca"
    seqs = []
    ma3_sira_ata(data)
    no = seq_base
    for L0 in data["seritler"]:
        L = dict(L0, olaylar=[e for e in L0["olaylar"] if not e.get("haric")])
        if L.get("bulgu") or not L.get("acik", True) or not L["olaylar"]:
            continue
        # MA3'e gönder penceresi: Off gecikme (Temp / Flash / Swap / Toggle / cue-cue): her basışın Off'u bu kadar sonra
        og = _sayi(L0.get("off_gec"))
        if og and og > 0 and L["tur"] in ("temp", "flash", "swap", "toggle", "cuecue"):
            L["olaylar"] = [dict(e, bit=round(e["bas"] + og, 3)) for e in L["olaylar"]]
        kisa = _kisa_uygula(data, L, (data.get("ma3") or {}).get("kisa") or {})
        # Seçimle cue verilmiş vuruşlar (e["ek"] = {g: grup, k: grup içi sıra, ad, tus}): aynı sequence'ta şeridin kendi
        # cue'larından sonra yeni cue'lar olur (seçim yeni şerit açmaz). Geri kalanlar şeridin yapısıyla gider.
        ek_ev = [e for e in L["olaylar"] if isinstance(e.get("ek"), dict)]
        L["olaylar"] = [e for e in L["olaylar"] if not isinstance(e.get("ek"), dict)]
        # şerit adı tam kalsın (CLAP DESEN 3 / CLAP DESEN A kesilip aynı ada düşmesin), şarkı adı kalan yere sığsın
        sad = ma3.clean(L["ad"], 24)
        name = (ma3.clean(song, max(0, 30 - len(sad) - 1)) + " " + sad).strip()
        if L0.get("ma3_ad"):  # MA3'ten alınan şerit: konsoldaki sequence'in kendi adı (Update yenisini açmasın)
            name = "".join(ch for ch in str(L0["ma3_ad"]) if ch not in "'\"\\").strip()[:40] or name
        if not L["olaylar"]:  # şeridin bütün vuruşları seçimle cue almış
            cues, ev, tur = [], [], L["tur"]
        elif L["tur"] == "go":
            cues, ev, seen = [], [], set()
            for e in L["olaylar"]:
                lab = e.get("ad") or ""
                lab = ma3.clean(lab, 48) or f"Cue {e['cue']}"
                if lab in seen:
                    lab = ma3.clean(f"{lab} {e['cue']}", 48)
                seen.add(lab)
                if any(c["no"] == e["cue"] for c in cues):  # aynı cue'ya geri dönüş: cue bir kez, Goto her seferinde
                    ev.append(("goto", e["bas"], e["cue"], next(c["ad"] for c in cues if c["no"] == e["cue"])))
                    continue
                cues.append({"no": e["cue"], "ad": lab, "fade": e.get("fade", 0.0),
                             "gecikme": e.get("gecikme", 0.0), "komut": e.get("komut", ""),
                             "renk": bolum_rengi(data, e["bas"]), "bolum": bolum_at(data, e["bas"]),
                             "look": e.get("look"), "not": cue_notu(data, e["bas"])})
                ev.append(("goto", e["bas"], e["cue"], lab))
            tur = "ana"
        elif L["tur"] == "top":  # her vuruşta Top (sequence'ı ilk cue'dan başlatır)
            cues = [{"no": 1, "ad": ma3.clean(L["ad"], 30) or "TOP", "fade": 0.0}]
            ev = [("top", e["bas"], 1, cues[0]["ad"]) for e in L["olaylar"]]
            tur = "top"
        elif L["tur"] == "gop":
            ncue = int(L.get("cue_sayisi") or ma3.STEP_CUES)
            cues = ([{"no": 1, "ad": ma3.clean(L["ad"], 30) or "ADIM 1", "fade": 0.0}] if ncue == 1 else
                    [{"no": i, "ad": f"ADIM {i}", "fade": 0.0} for i in range(1, ncue + 1)])
            if _cue_listesi(L):  # şerit ayarında elle düzenlenmiş cue listesi (ekle / sil / ad / komut)
                cues = _cue_listesi(L)
            if L0.get("gop_mod") == "dongu" and not L0.get("ma3_ad"):
                # ADIM döngüsü (sedat): her vuruş kendi ADIM'ına Goto ile (1,2,3,4,1,2..): müzikte atlanan vuruşta sıra kaymaz
                srt = sorted(L["olaylar"], key=lambda e: e["bas"])
                # numara vuruşa bir kez yazılır (cue_sabit): vuruş silinince sonrakiler kaymaz
                cno = {_no(c["no"]): c for c in cues}
                ev = []
                for i, e in enumerate(srt):
                    c = cno.get(_no(e.get("cue"))) if e.get("cue_sabit") else None
                    c = c or cues[i % len(cues)]
                    ev.append(("goto", e["bas"], c["no"], c["ad"]))
            else:
                ev = [("go+", e["bas"], None, None) for e in L["olaylar"]]
            tur = "adim"
        elif L["tur"] == "temp" and L["ad"] in COK_CUE and not L0.get("ma3_ad"):
            # Birden çok cue'lu temp: Goto 1 (başta), Goto 2 (ortada), Goto 3 (son çeyrek), Off (sonda).
            # Temp tuşunun "basılıyken" davranışına güvenmek yerine numarayla gidilir: hangi cue'da olacağı kesin.
            names = COK_CUE[L["ad"]]
            cues = [{"no": i + 1, "ad": ma3.clean(n, 30), "fade": 0.0} for i, n in enumerate(names)]
            ev = []
            beats = data.get("olcu_baslari") or []
            def snap(t):
                return min(beats, key=lambda b: abs(b - t)) if beats else t
            for e in L["olaylar"]:
                d = e["bit"] - e["bas"]
                ts = [e["bas"]] + ([snap(e["bas"] + d * 0.5), snap(e["bas"] + d * 0.75)] if d > 4 else [])
                for k, t in enumerate(ts):
                    if k == 0 or ts[k - 1] < t < e["bit"] - 0.1:
                        ev.append(("goto", t, k + 1, cues[k]["ad"]))
                ev.append(("off", e["bit"], 1, cues[0]["ad"]))
            tur = "temp"
        elif L["tur"] == "cuecue":
            # Tek sequence, cue cue: her vuruş kendi cue'suna Goto, vuruş bitince Off (temp basışı gibi)
            cues, ev, nos = [], [], {}
            for e in L["olaylar"]:
                k = int(e.get("cue") or 1)
                if k not in nos:
                    nos[k] = ma3.clean(e.get("ad") or f"{L['ad']} {k}", 30)
                ev.append(("goto", e["bas"], k, nos[k]))
                ev.append(("off", e["bit"], k, nos[k]))
            cues = [{"no": k, "ad": nos[k], "fade": 0.0} for k in sorted(nos)]
            tur = "cuecue"
        elif (L["ad"] in BOLUM_CUE or L["ad"] in BOLUM_TEMP) and not L.get("yapi") and not L0.get("ma3_ad"):
            # (MA3'ten alınan şerit konsoldaki yapısıyla gider: KICK Temp ise Temp)
            # (kullanıcı şerit ayarında yapı seçtiyse — tek cue / çok cue — o geçerli; bu özel yol yalnız analizin varsayılanı)
            # Bölüm başına cue (adında önerilen yoğunluk): sakin bölümde hafif, doruğa (drop) tam güç saklanır.
            cues, ev, nos = [], [], {}
            sinir = sorted({b["bas"] for b in data.get("bolumler", [])})

            import bisect
            bars = data.get("olcu_baslari") or []
            bpb = int(data.get("olcu_basina_vurus") or 4)
            per = 60.0 / float(data.get("bpm") or 120)

            def vurus_sira(t):
                """ölçü içindeki vuruş: 1..4 (kick döngüsünün kaçıncı vuruşu)"""
                i = bisect.bisect_right(bars, t + 0.05) - 1
                if i < 0:
                    return 1
                return min(bpb, int((t - bars[i]) / per + 0.5) % bpb + 1)

            def cue_no(t, dongu=False):
                b, r = _bolum_bilgi(data, t + 0.1)
                key = (b, vurus_sira(t)) if dongu else (b, 0)
                if key not in nos:
                    nos[key] = len(nos) + 1
                    ad = f"{L['ad']} {b}" + (f" V{key[1]}" if dongu else "")
                    cues.append({"no": nos[key], "ad": ma3.clean(ad, 30), "fade": 0.0,
                                 "renk": bolum_rengi(data, t), "bolum": b})
                return nos[key], r

            for e in L["olaylar"]:
                if L["ad"] in BOLUM_CUE:
                    k, r = cue_no(e["bas"], dongu=True)
                    ev.append(("goto", e["bas"], k, cues[k - 1]["ad"]))
                    ev.append(("off", e["bit"], k, cues[k - 1]["ad"]))
                    continue
                parca = [e["bas"]] + [x for x in sinir if e["bas"] + 0.5 < x < e["bit"] - 0.5] + [e["bit"]]
                acik = False
                for a, b in zip(parca, parca[1:]):
                    k, r = cue_no(a)
                    ev.append(("goto", a, k, cues[k - 1]["ad"]))
                    acik = True
                if acik:
                    ev.append(("off", e["bit"], 1, cues[0]["ad"]))
            if not ev:
                continue
            tur = L["tur"]
        else:
            tok = {"flash": "Flash", "swap": "Swap", "toggle": "Toggle"}.get(L["tur"], "Temp")
            ncue = max(1, int(L.get("cue_sayisi") or 1))
            if ncue > 1:  # bloklardan: N cue, her basış sıradaki cue (Restart Mode = Next Cue)
                cues = [{"no": i, "ad": ma3.clean(f"{L['ad']} {i}", 30), "fade": 0.0} for i in range(1, ncue + 1)]
            else:
                cues = [{"no": 1, "ad": ma3.clean(L["ad"], 30) or "ON", "fade": 0.0}]
            if _cue_listesi(L):
                cues = _cue_listesi(L)
                ncue = len(cues)
            ev = []
            for i, e in enumerate(sorted(L["olaylar"], key=lambda x: x["bas"])):
                if ncue > 1:
                    # N cue: her basış sırasıyla kendi cue'suna Goto, bırakınca Off. Next Cue'ya güvenilmez:
                    # timecode nereden oynatılırsa oynatılsın doğru cue gelir.
                    c = cues[i % ncue]
                    ev.append(("goto", e["bas"], c["no"], c["ad"]))
                    ev.append(("off", e["bit"], c["no"], c["ad"]))
                    continue
                ev.append((L["tur"], e["bas"], cues[0]["no"], cues[0]["ad"], "On"))
                ev.append((L["tur"], e["bit"], cues[0]["no"], cues[0]["ad"], "Off"))
            tur = L["tur"]
        if ek_ev:
            cues, ev = _ek_cueler(data, L, cues, ev, ek_ev)
            if L0.get("ma3_ad") and any(q[0] == "go+" for q in ev):
                ev = _go_hizala(ev, cues, ek_ev)
        kisa_komut = False
        for e, k in kisa:  # kısa yazımdaki fade / komut, olayın gittiği cue'ya (numarayla, yoksa adıyla)
            if not ("fade" in k or "komut" in k):
                continue
            ek = e.get("ek") or {}
            no = ek.get("no") if ek else (e.get("cue") if L["tur"] in ("go", "cuecue") else None)
            ad = ma3.clean(e.get("ad") or "", 48)
            c = next((c for c in cues if no is not None and _sayi(c["no"]) == _sayi(no)), None) or next((c for c in cues if c["ad"] == ad and ad), None)
            if not c:
                continue
            if "fade" in k:
                c["fade"] = k["fade"]
                c["kisa_fade"] = True
                if "cikis" in k:
                    c["cikis"] = k["cikis"]
            if "komut" in k:
                c["komut"] = ma3.komut_temiz(k["komut"])
                kisa_komut = True
        ova = L0.get("cue_adlari") or {}  # kullanıcının şerit ayarında verdiği cue adları (cue no -> ad)
        kom = L0.get("cue_komut") or {}  # cue no -> MA komutu (cue'nun Command özelliği)
        for c in cues:
            c.setdefault("ad0", c["ad"])
            v = ova.get(str(c["no"])) if isinstance(ova, dict) else None
            if isinstance(v, str) and v.strip():
                c["ad"] = ma3.clean(v.strip(), 48)
            v = kom.get(str(c["no"])) if isinstance(kom, dict) else None
            if isinstance(v, str):
                c["komut"] = ma3.komut_temiz(v)
        # Başlangıç cue (Go+ şeridi): ilk vuruş Go+ yerine o cue'ya Goto; timecode nereden oynatılırsa oynatılsın sıra doğru başlar
        bc = _sayi(L0.get("ma3_bas_cue"))
        if bc and bc > 0 and any(q[0] == "go+" for q in ev):
            bc = int(bc) if float(bc) == int(bc) else bc
            hedef = next((c for c in cues if _sayi(c.get("no")) == bc), None)
            if hedef:
                i0 = min((k for k, q in enumerate(ev) if q[0] == "go+"), key=lambda k: ev[k][1])
                ev = list(ev)
                ev[i0] = ("goto", ev[i0][1], hedef["no"], hedef["ad"])
        sira = int(L0.get("ma3_sira", no - seq_base))
        no = seq_base + sira
        sn = _sayi(L0.get("ma3_seq"))
        if sn and sn >= 1:  # şeride elle verilen sequence numarası (pencerede)
            no = int(sn)
        seqs.append({"no": no, "sira": sira, "kare": int(_sayi(L0.get("ma3_kare")) or 0), "id": L0.get("id"), "ad": name, "tur": tur, "katman": L["ad"], "cues": cues, "olaylar": ev,
                     "renk": L.get("renk", ""), "satir": L["ad"], "restart": L.get("restart"),
                     "komut_var": bool(L0.get("cue_komut") or L0.get("cueler") or kisa_komut),
                     "koru": bool(L0.get("ma3_ad")),  # konsoldan gelen sequence: fazla cue silinmez, cue adları ezilmez
                     "cue_sil": [c for c in (L0.get("cue_sil") or []) if isinstance(c, (int, float))],
                     "seq_sifirla": bool(L0.get("seq_sifirla")),  # yapısı değişti, Update'te "fazla cue'lar Sil" denildi
                     "duzenlenebilir": L["tur"] not in ("go", "cuecue", "top") and (bool(L0.get("ma3_ad")) or (not (L["tur"] == "temp" and L["ad"] in COK_CUE)
                     and not (L["ad"] in BOLUM_CUE or L["ad"] in BOLUM_TEMP)))})
    # TIME SHIFT: timecode'da olaylar olay ofseti, bölüm marker'ları ve müzik müzik ofseti kadar geç
    # (ofsetli=False: düzenleyicinin etiketleri gibi müzik zamanında isteyenler)
    mo, oo = zaman(data)[:2] if ofsetli else (0.0, 0.0)
    for sq in seqs:  # şerit başına ofset (kare, 30 fps): geç yanan ışıklar için o şerit birkaç kare erken başlar (eksi)
        d = oo + (sq.get("kare", 0) / 30.0 if ofsetli else 0.0)
        if d:
            sq["olaylar"] = [(ev[0], round(max(0.0, ev[1] + d), 3)) + tuple(ev[2:]) for ev in sq["olaylar"]]
    tcs = [{"no": tc_no, "ad": f"{song} TC", "idx": list(range(len(seqs))),
            "gruplar": [("Seritler", list(range(len(seqs))))]}]
    return {"parca": song, "bpm": data.get("bpm"), "mp3_yol": data.get("mp3"), "tc_no": tc_no, "seq_base": seq_base,
            "app_base": int(cfg.get("app_base") or 901), "tc_ad": f"{song} TC", "sure": data["sure"] + max(mo, oo), "muzik_ofset": mo,
            "exec": exec_spec, "sequenceler": seqs, "timecodes": tcs, "bitis": cfg.get("bitis", "off"),
            "bolumler": [{"ad": b["ad"], "bas": round(b["bas"] + mo, 3), "bit": round(b["bit"] + mo, 3),
                          "renk": b.get("renk") or BOLUM_RENK.get((b.get("etiket") or "").split(" ")[0], "")}
                         for b in data.get("bolumler", [])]}


def cue_hedefi(data, serit_id, t):
    """Timeline'da bir şeridin t anındaki vuruşu MA3'te hangi sequence / cue? (efekt kutusu cue'ya bırakılınca)
    -> {"seq", "cue", "ad", "seq_ad"} ya da None. Go+ vuruşu sırayla gelen cue'ya (döngü) denk gelir."""
    spec = ma3_spec(data, ofsetli=False)
    sq = next((s for s in spec["sequenceler"] if s.get("id") == serit_id), None)
    if not sq or not sq["cues"]:
        return None
    ev = sorted([q for q in sq["olaylar"] if q[0] != "off"], key=lambda q: q[1])
    if not ev:
        return None
    i = min(range(len(ev)), key=lambda k: abs(ev[k][1] - t))
    if ev[i][1] > t + 0.05 and i > 0 and ev[i - 1][1] <= t:  # bırakılan yer bir vuruşun içi: o vuruşun cue'su
        i -= 1
    q = ev[i]
    if q[0] == "go+":
        once = [k for k in range(i + 1) if ev[k][0] == "go+"]
        son_goto = max((k for k in range(i) if ev[k][2] is not None), default=None)
        if son_goto is not None:  # Goto'dan sonra Go+ o cue'dan devam eder
            nos = [c["no"] for c in sq["cues"]]
            j0 = nos.index(ev[son_goto][2]) if ev[son_goto][2] in nos else 0
            c = sq["cues"][(j0 + sum(1 for k in once if k > son_goto)) % len(sq["cues"])]
        else:
            c = sq["cues"][(len(once) - 1) % len(sq["cues"])]
    else:
        no = q[2] if q[2] is not None else sq["cues"][0]["no"]
        c = next((x for x in sq["cues"] if x["no"] == no), {"no": no, "ad": q[3] if len(q) > 3 else ""})
    return {"seq": sq["no"], "cue": c["no"], "ad": c.get("ad") or "", "seq_ad": sq["ad"], "zaman": round(q[1], 3)}
