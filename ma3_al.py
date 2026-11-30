"""MA3'ten TC al: grandMA3'ün dışa aktardığı timecode XML'ini (Export Timecode N) okur ve şeritlere çevirir.

XML (DataVersion 2.5): Timecode > TrackGroup > MarkerTrack > Marker (bölümler) ve Track'ler. Müzik track'i
(Target ...MediaPools.Sounds...) içinde mp3 Base64 parçalar halinde durur. Sequence track'lerinde
CmdEvent Name=Goto|Go+|Temp|Flash|Swap|Toggle|Top|Off, Time, CueDestination (cue adı) ve RealtimeCmd
ValCueDestination="0.6.0.3000" (son sayı / 1000 = cue numarası).
"""
import base64
import collections
import re
import xml.etree.ElementTree as ET

BASIS = ("Temp", "Flash", "Swap", "Toggle")  # basılıp bırakılan tuşlar: ardından gelen Off bırakma anı


def zaman(s):
    """'1h00m00.00', '2m09.601', '15.15' -> saniye."""
    s = str(s or "").strip()
    if not s:
        return 0.0
    t = 0.0
    m = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?([\d.]+)?(?:s)?", s)
    if not m:
        try:
            return float(s)
        except ValueError:
            return 0.0
    d, h, mi, sn = m.groups()
    t += int(d or 0) * 86400 + int(h or 0) * 3600 + int(mi or 0) * 60 + float(sn or 0)
    return round(t, 3)


def _renk(e):
    """Appearance (Dependency içinde) BackR/G/B -> '#rrggbb'."""
    for a in e.iter("Appearance"):
        try:
            return "#%02x%02x%02x" % (int(a.get("BackR")), int(a.get("BackG")), int(a.get("BackB")))
        except (TypeError, ValueError):
            continue
    return None


def _cue_no(ev):
    rc = ev.find("RealtimeCmd")
    v = rc.get("ValCueDestination") if rc is not None else None
    if v:
        try:
            n = int(v.split(".")[-1])
            return n // 1000 if n >= 1000 and n % 1000 == 0 else n / 1000.0
        except ValueError:
            pass
    return None


def oku(yol):
    """XML -> {ad, sure, markerlar, ses: {ad, dosya, veri}, trackler: [{ad, seq, renk, olaylar: [(t, tus, cue_ad, cue_no)]}]}"""
    kok = ET.parse(yol).getroot()
    tc = kok.find("Timecode") if kok.tag != "Timecode" else kok
    if tc is None:
        raise ValueError("dosyada timecode yok")
    out = {"ad": tc.get("Name") or "", "sure": zaman(tc.get("Duration")), "markerlar": [], "ses": None, "trackler": []}
    for tg in tc.iter("TrackGroup"):
        for mt in tg.findall("MarkerTrack"):
            for m in mt.findall("Marker"):
                bas = zaman(m.get("Start"))
                out["markerlar"].append({"ad": m.get("Name") or "", "bas": bas, "bit": round(bas + zaman(m.get("Duration")), 3),
                                         "renk": _renk(m)})
        for tr in tg.findall("Track"):
            hedef = tr.get("Target") or ""
            snd = tr.find(".//Sound")
            if snd is not None or ".MediaPools.Sounds." in hedef:
                if out["ses"] is None and snd is not None:
                    parcalar = [b.get("Base64") or b.text or "" for b in snd.iter("Block")]
                    veri = b"".join(base64.b64decode(re.sub(r"\s+", "", p)) for p in parcalar if p.strip())
                    out["ses"] = {"ad": snd.get("Name") or "", "dosya": snd.get("FileName") or "muzik.mp3", "veri": veri}
                continue
            seq = hedef.split("Sequences.", 1)[1] if "Sequences." in hedef else (tr.get("Appearance") or tr.get("Name") or "")
            olaylar = []
            for ev in tr.iter("CmdEvent"):
                rc = ev.find("RealtimeCmd")
                if rc is not None and rc.get("Status") == "Off":
                    tus = "Off"
                else:
                    tus = ev.get("Name") or ""
                olaylar.append((zaman(ev.get("Time")), tus, ev.get("CueDestination"), _cue_no(ev)))
            olaylar.sort(key=lambda x: x[0])
            out["trackler"].append({"ad": tr.get("Name") or seq, "seq": seq, "renk": _renk(tr), "olaylar": olaylar})
    return out


def _basislar(olaylar):
    """Olayları basışlara çevirir: [(tus, bas, bit, cue_ad, cue_no)]. Temp / Flash / Swap / Toggle ve Off'u
    takip eden Goto (cue cue) bir sonraki Off'a kadar sürer; Goto / Go+ / Top nokta."""
    out = []
    for i, (t, tus, cad, cno) in enumerate(olaylar):
        if tus == "Off":
            continue
        bit = t
        if tus in BASIS or tus == "Goto":
            for t2, tus2, *_ in olaylar[i + 1:]:
                if tus2 == "Off":
                    bit = t2
                    break
                if tus2 != "Off" and t2 > t:
                    break
            if tus in BASIS and tus == "Toggle" and bit == t:  # toggle: bir sonraki toggle kapatır
                bit = next((t2 for t2, tus2, *_ in olaylar[i + 1:] if tus2 == "Toggle"), t)
        out.append((tus, t, bit, cad, cno))
    return out


TUR = {"Temp": "temp", "Flash": "flash", "Swap": "swap", "Toggle": "toggle", "Go+": "gop", "Top": "top"}


def seritlere(tc):
    """Track'ler -> exe şeritleri (MA3'E GİDEN katı). Her şerit konsoldaki sequence adını (ma3_ad) taşır:
    Update aynı sequence'leri bulur, yenisini açmaz."""
    import serit
    import ma3
    seritler, adlar = [], set()
    for tr in tc["trackler"]:
        bs = _basislar(tr["olaylar"])
        if not bs:
            continue
        tur_say = collections.Counter()
        for tus, bas, bit, cad, cno in bs:
            tur_say["cuecue" if tus == "Goto" and bit > bas else ("go" if tus == "Goto" else TUR.get(tus, "go"))] += 1
        tur = tur_say.most_common(1)[0][0]
        # cue numaraları: ValCueDestination, yoksa adın ilk görüldüğü sıra
        nolar = {}
        for tus, bas, bit, cad, cno in bs:
            if cad and cad not in nolar:
                nolar[cad] = (int(cno) if float(cno).is_integer() else round(float(cno), 3)) if isinstance(cno, (int, float)) and cno else None  # 1.5 gibi ara cue'lar korunur
        dolu = {v for v in nolar.values() if v}
        k = 0
        for cad in nolar:
            if not nolar[cad]:
                k += 1
                while k in dolu:
                    k += 1
                nolar[cad] = k
                dolu.add(k)
        olaylar = []
        for tus, bas, bit, cad, cno in bs:
            kendi = ("cuecue" if tus == "Goto" and bit > bas else ("go" if tus == "Goto" else TUR.get(tus, "go"))) == tur
            e = serit.olay(bas, bit, ad=(cad or "") if tur in ("go", "cuecue") else "", cue=nolar.get(cad) or 1)
            if tur in ("go", "cuecue"):
                e["cue_sabit"] = True
            if not kendi:  # şeridin türünden farklı basış: cue başına mod (düzenleyicideki gibi)
                ek = {"g": "MA3", "k": nolar.get(cad) or 1, "ad": cad or tr["ad"], "tus": {"Goto": "Goto"}.get(tus, tus)}
                if cad and tus not in ("Go+", "Top"):
                    ek["no"] = nolar[cad]
                e["ek"] = ek
            olaylar.append(e)
        ad = ma3.clean(tr["ad"], 24) or "SERIT"
        k = 2
        while ad in adlar:
            ad = f"{ma3.clean(tr['ad'], 21)} {k}"
            k += 1
        adlar.add(ad)
        L = {"id": serit._id(), "ad": ad, "tur": tur, "renk": tr.get("renk") or "#e9c46a",
             "aciklama": f"MA3'ten: {tr['seq']}", "acik": True, "olaylar": olaylar, "bulgu": False, "ma3_ad": tr["seq"]}
        if tur == "gop":
            L["cue_sayisi"] = max(1, len({cad for _, _, _, cad, _ in bs if cad}))
        seritler.append(L)
    return seritler


def bolumler(tc, data):
    """Marker'lar -> bölümler. Enerji, varsa analizin aynı yere düşen bölümünden; ölçü numarası ölçü başlarından."""
    import bisect
    import serit
    eski = data.get("bolumler") or []
    bars = data.get("olcu_baslari") or []
    out = []
    for m in sorted(tc["markerlar"], key=lambda m: m["bas"]):
        ilk = (m["ad"].split() or ["bolum"])[0].lower()
        etiket = ilk if ilk in serit.BOLUM_RENK else "groove"
        orta = (m["bas"] + m["bit"]) / 2
        en = next((b.get("enerji", 5) for b in eski if b["bas"] <= orta < b["bit"]), 5)
        b = {"ad": m["ad"], "etiket": etiket, "bas": m["bas"], "bit": m["bit"], "enerji": en,
             "ilk_olcu": max(1, bisect.bisect_right(bars, m["bas"] + 0.05)) if bars else 1}
        if m.get("renk"):
            b["renk"] = m["renk"]
        out.append(b)
    return out


def uygula(data, tc, tc_no=None, sadece_seritler=False):
    """MA3'ten gelenleri şarkıya yazar: MA3'E GİDEN şeritleri konsoldakilerle değişir (exe'nin buldukları kalır),
    marker varsa bölümler onlardan gelir. Kaç şerit / olay / bölüm geldiğini döner."""
    yeni = seritlere(tc)
    data["seritler"] = [L for L in data.get("seritler", []) if L.get("bulgu")] + yeni
    if tc["markerlar"] and not sadece_seritler:
        data["bolumler"] = bolumler(tc, data)
    cfg = data.setdefault("ma3", {})
    if tc_no:
        cfg["tc_no"] = int(tc_no)
    cfg["sira_ad"] = {}
    for k, L in enumerate(yeni):
        L["ma3_sira"] = k
        cfg["sira_ad"][L["ad"]] = k
    return {"serit": len(yeni), "olay": sum(len(L["olaylar"]) for L in yeni), "bolum": len(tc["markerlar"])}
